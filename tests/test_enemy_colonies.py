import math
import unittest
from unittest.mock import patch

import numpy as np
import pyray as rl

from battle import Health, HiveHealth, Team
from common import Position
from difficulty import difficulty_settings
from enemy_colonies import (
    ATTACK_RATIO,
    SPAWN_AT,
    TERRITORY,
    ColonySystem,
    Home,
    spawn_threshold,
)
from game_screen import GameScreen
from hive import BUG_TYPES, Hive
from stack_screen import Stack
from swarm_behavior import HoldPoint, SwarmBehaviorType
from swarm_management import spawn_swarm
from swarm_renderer import SwarmParticles
from world import Entity, World

HIVE_X, HIVE_Y = 1500, 1000


class ColonyTest(unittest.TestCase):
    def setUp(self):
        self.world = World()
        self.hive = Hive(kind="biter")
        self.hive_pos = Position(HIVE_X, HIVE_Y)
        hive_entity = self.world.create_entity()
        self.world.add(hive_entity, self.hive_pos)
        self.world.add(hive_entity, Team(Team.AI))
        self.world.add(hive_entity, self.hive)
        self.world.add(hive_entity, HiveHealth())
        self.colony = ColonySystem()

    def _enemy(self, x, y, bugs=20):
        e = spawn_swarm(self.world, x, y, Team.AI,
                        SwarmBehaviorType.HOLD, mix={"biter": 1}, bugs=bugs)
        self.world.add(e, Home(self.hive))
        health = self.world.get(e, Health)
        self.world.add(e, SwarmParticles(
            health.counts, np.array([x, y], dtype=float),
            np.random.default_rng(0),
        ))
        return e

    def _player(self, x, y, bugs):
        return spawn_swarm(self.world, x, y, Team.PLAYER,
                           mix={"biter": 1}, bugs=bugs)

    def _home_swarms(self):
        return [e for e, _ in self.world.query(Entity, Home)]

    def test_full_stock_spawns_a_guarding_swarm(self):
        self.hive.bug_stock["biter"] = SPAWN_AT
        self.colony._spawn(self.world, self.hive_pos, self.hive)

        swarms = self._home_swarms()
        self.assertEqual(len(swarms), 1)
        e = swarms[0]
        self.assertIs(self.world.get(e, Home).hive, self.hive)
        self.assertEqual(self.world.get(e, SwarmBehaviorType),
                         SwarmBehaviorType.HOLD)
        point = self.world.get(e, HoldPoint)
        self.assertLessEqual(
            math.hypot(point.x - HIVE_X, point.y - HIVE_Y), TERRITORY
        )
        self.assertEqual(sum(self.hive.bug_stock.values()), 0)

    def test_costlier_hives_release_smaller_swarms(self):
        spitter_hive = Hive(kind="spitter")
        threshold = spawn_threshold(spitter_hive)
        self.assertLess(threshold, spawn_threshold(self.hive))

        spitter_hive.bug_stock["spitter"] = threshold
        self.colony._spawn(self.world, self.hive_pos, spitter_hive)

        swarms = self._home_swarms()
        self.assertEqual(len(swarms), 1)
        self.assertEqual(self.world.get(swarms[0], Health).bugs, threshold)

    def test_low_stock_spawns_nothing(self):
        self.hive.bug_stock["biter"] = SPAWN_AT - 1
        self.colony._spawn(self.world, self.hive_pos, self.hive)

        self.assertEqual(self._home_swarms(), [])
        self.assertEqual(self.hive.bug_stock["biter"], SPAWN_AT - 1)

    def test_intruder_in_territory_is_defended(self):
        e = self._enemy(HIVE_X + 50, HIVE_Y, bugs=20)
        self._player(HIVE_X + 200, HIVE_Y, bugs=100)

        self.colony._think(self.world, self.hive_pos, self.hive)

        self.assertEqual(self.world.get(e, SwarmBehaviorType),
                         SwarmBehaviorType.HOLD)
        point = self.world.get(e, HoldPoint)
        self.assertEqual((point.x, point.y), (HIVE_X + 200, HIVE_Y))
        self.assertFalse(self.world.get(e, Home).attacking)

    def test_outnumbering_army_attacks_then_retreats(self):
        e = self._enemy(HIVE_X, HIVE_Y, bugs=round(10 * ATTACK_RATIO))
        player = self._player(HIVE_X + 1000, HIVE_Y, bugs=10)

        self.colony._think(self.world, self.hive_pos, self.hive)
        self.assertTrue(self.world.get(e, Home).attacking)
        self.assertEqual(self.world.get(e, SwarmBehaviorType),
                         SwarmBehaviorType.CHASE)

        self.world.get(player, Health).bugs = 100
        self.colony._think(self.world, self.hive_pos, self.hive)
        self.assertFalse(self.world.get(e, Home).attacking)

    def test_ratios_between_thresholds_keep_current_state(self):
        e = self._enemy(HIVE_X, HIVE_Y, bugs=10)
        self._player(HIVE_X + 1000, HIVE_Y, bugs=10)
        home = self.world.get(e, Home)

        home.attacking = True
        self.colony._think(self.world, self.hive_pos, self.hive)
        self.assertTrue(home.attacking)

        home.attacking = False
        self.colony._think(self.world, self.hive_pos, self.hive)
        self.assertFalse(home.attacking)

    def test_orphaned_swarms_charge_and_lose_home(self):
        e = self._enemy(HIVE_X, HIVE_Y)
        self.world.get(e, Home).hive = Hive()  # hive no longer alive

        self.colony.run(self.world, 0)

        self.assertEqual(self.world.get(e, SwarmBehaviorType),
                         SwarmBehaviorType.CHASE)
        self.assertIsNone(self.world.get(e, Home))

    def test_nearby_garrison_swarms_merge(self):
        self._enemy(HIVE_X, HIVE_Y)
        self._enemy(HIVE_X + 50, HIVE_Y)
        for i in range(4):
            self._enemy(HIVE_X - 300 - 300 * i, HIVE_Y + 300)

        with patch("enemy_colonies.random.choice", side_effect=lambda seq: seq[0]):
            self.colony._merge(self.world, self.hive)

        self.assertEqual(len(self._home_swarms()), 5)
        total = sum(hp.bugs for hp, _ in self.world.query(Health, Home))
        self.assertEqual(total, 6 * 20)

    def test_distant_garrison_swarms_merge(self):
        for i in range(6):
            self._enemy(HIVE_X - 1200 + 400 * i, HIVE_Y)

        with patch("enemy_colonies.random.choice", side_effect=lambda seq: seq[0]):
            self.colony._merge(self.world, self.hive)

        self.assertEqual(len(self._home_swarms()), 5)

    def test_few_garrison_swarms_do_not_merge(self):
        for i in range(3):
            self._enemy(HIVE_X + 50 * i, HIVE_Y)

        self.colony._merge(self.world, self.hive)

        self.assertEqual(len(self._home_swarms()), 3)


class EnemyHiveRoundTest(unittest.TestCase):
    def setUp(self):
        with (
            patch.object(rl, "get_screen_width", return_value=800),
            patch.object(rl, "get_screen_height", return_value=600),
        ):
            self.game = GameScreen(Stack())

    def _ai_hives(self):
        return [
            hive for team, hive in self.game.world.query(Team, Hive)
            if team.name == Team.AI
        ]

    def _add_player_hives(self, count):
        for i in range(count):
            self.game._spawn_hive(400 + 200 * i, 300, Team.PLAYER)

    def _start_round(self, mode):
        with patch.object(difficulty_settings, "mode", mode):
            self.game._start_next_round()

    def test_round_start_matches_enemy_hives_to_player_hives(self):
        # 4 player hives; Easy 0.5, Normal 0.75, Hard 1.0
        for mode, expected in (("Easy", 2), ("Normal", 3), ("Hard", 4)):
            with self.subTest(mode=mode):
                self.setUp()
                self._add_player_hives(3)
                for hp, team in self.game.world.query(HiveHealth, Team):
                    if team.name == Team.AI:
                        hp.current = 0  # the enemy hive was just taken
                self._start_round(mode)
                live_ai = [
                    hp for hp, team in self.game.world.query(HiveHealth, Team)
                    if team.name == Team.AI and hp.current > 0
                ]
                self.assertEqual(len(live_ai), expected)

    def test_existing_enemy_hives_count_toward_target(self):
        self._add_player_hives(3)  # 4 player hives, 1 enemy hive alive
        self._start_round("Hard")

        self.assertEqual(len(self._ai_hives()), 4)  # only 3 new ones

    def test_at_least_one_enemy_hive_after_round_start(self):
        for hp, team in self.game.world.query(HiveHealth, Team):
            if team.name == Team.AI:
                hp.current = 0
        self._start_round("Easy")  # round(1 * 0.5) = 0

        live_ai = [
            hp for hp, team in self.game.world.query(HiveHealth, Team)
            if team.name == Team.AI and hp.current > 0
        ]
        self.assertEqual(len(live_ai), 1)

    def test_new_hive_kinds_unlock_by_round(self):
        for round_number in range(1, 8):
            self.game.round = round_number
            before = len(self._ai_hives())
            self.game._start_next_round()
            allowed = BUG_TYPES[:min(len(BUG_TYPES), self.game.round // 2 + 1)]
            for hive in self._ai_hives()[before:]:
                self.assertIn(hive.kind, allowed)


if __name__ == "__main__":
    unittest.main()
