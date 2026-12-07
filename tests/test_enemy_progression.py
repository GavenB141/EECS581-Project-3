import math
import unittest
from unittest.mock import patch

import pyray as rl

from battle import Health, HiveHealth, Team
from common import Position
from game_screen import ENEMY_SPAWN_OFFSET, GameScreen
from hive import Hive
from stack_screen import Stack


class EnemyProgressionTest(unittest.TestCase):
    def _create_game(self):
        with (
            patch.object(rl, "get_screen_width", return_value=800),
            patch.object(rl, "get_screen_height", return_value=600),
        ):
            return GameScreen(Stack())

    def test_enemy_swarm_spawns_next_to_an_enemy_hive(self):
        with (
            patch.object(rl, "get_screen_width", return_value=800),
            patch.object(rl, "get_screen_height", return_value=600),
            patch("game_screen.random.choice", side_effect=lambda values: values[0]),
            patch("game_screen.random.uniform", return_value=0),
        ):
            game = GameScreen(Stack())

        enemy_hive_position, enemy_hive = next(
            (position, hive)
            for position, team, hive, _ in game.world.query(
                Position, Team, Hive, HiveHealth
            )
            if team.name == Team.AI
        )
        enemy_swarm_position = next(
            position
            for position, team, _ in game.world.query(Position, Team, Health)
            if team.name == Team.AI
        )
        spawn_distance = math.hypot(
            enemy_swarm_position.x - enemy_hive_position.x,
            enemy_swarm_position.y - enemy_hive_position.y,
        )

        self.assertAlmostEqual(
            spawn_distance,
            enemy_hive.radius + ENEMY_SPAWN_OFFSET,
        )

    def test_wave_size_increases_by_one_or_two_every_ten_rounds(self):
        game = self._create_game()

        game.round = 10
        with (
            patch("game_screen.random.randint", return_value=2),
            patch.object(game, "_spawn_enemy") as spawn_enemy,
        ):
            game._start_next_round()

        self.assertEqual(game.enemy_swarm_count, 3)
        self.assertEqual(spawn_enemy.call_count, 3)

        game.round = 20
        with (
            patch("game_screen.random.randint", return_value=1),
            patch.object(game, "_spawn_enemy") as spawn_enemy,
        ):
            game._start_next_round()

        self.assertEqual(game.enemy_swarm_count, 4)
        self.assertEqual(spawn_enemy.call_count, 4)

    def test_enemy_hive_count_increases_every_twenty_five_rounds(self):
        game = self._create_game()

        for round_number, expected_count, position in (
            (25, 2, (1500, 500)),
            (50, 3, (1000, 700)),
        ):
            game.round = round_number
            with (
                patch("game_screen.random.randint", return_value=1),
                patch.object(
                    game,
                    "_random_enemy_hive_position",
                    return_value=position,
                ),
                patch.object(game, "_spawn_enemy"),
            ):
                game._start_next_round()

            active_enemy_hives = sum(
                1
                for team, health in game.world.query(Team, HiveHealth)
                if team.name == Team.AI and health.current > 0
            )
            self.assertEqual(game.enemy_hive_spawn_count, expected_count)
            self.assertEqual(active_enemy_hives, expected_count)
