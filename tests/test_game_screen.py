import unittest
from unittest.mock import patch

import pyray as rl

from battle import ON_FIRE, FoodDrop, Health, Position, Team, HiveHealth
from bug_stats import NORMAL
from common import CameraFollow
from food import FoodSystem, wallet
from hive import Hive
from main import GameScreen
from options import WINDOW_SIZES, OptionsScreen, WindowSettings, window_settings
from stack_screen import Button, PauseScreen, Stack, TitleScreen
from swarm_behavior import SwarmBehaviorType
from upgrade_tree import get_upgrade_tree
from world import Entity


class GameScreenTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(rl, "get_screen_width", return_value=800))
        self.enterContext(patch.object(rl, "get_screen_height", return_value=600))
        self.enterContext(patch.object(rl, "get_frame_time", return_value=1 / 60))
        self.enterContext(patch.object(Button, "is_clicked", return_value=False))
        self.stack = Stack()
        self.stack.push(TitleScreen(self.stack))
        self.stack.peek().buttons[0].action()
        self.game = self.stack.peek()

    def test_start_game_spawns_two_hives(self):
        self.assertIsInstance(self.game, GameScreen)
        hives = list(self.game.world.query(Hive))
        self.assertEqual(len(hives), 2)
        self.assertEqual(self.game.round, 1)

    def test_e_opens_pause_menu(self):
        with patch.object(rl, "is_key_pressed", side_effect=lambda key: key == rl.KEY_E):
            self.game.handle_input()

        self.assertIsInstance(self.stack.peek(), PauseScreen)
        self.assertIs(self.stack.stack[-2], self.game)

    def test_losing_player_hive_ends_game_and_can_restart(self):
        for team, health in self.game.world.query(Team, HiveHealth):
            if team.name == Team.PLAYER:
                health.current = 0

        with (
            patch.object(rl, "is_key_down", return_value=False),
            patch.object(rl, "is_key_pressed", return_value=False),
            patch.object(rl, "get_mouse_position", return_value=rl.Vector2(0, 0)),
            patch.object(rl, "is_mouse_button_pressed", return_value=False),
        ):
            self.game.update()

        self.assertEqual(self.game.result, "Game over")

        with patch.object(rl, "is_key_pressed", side_effect=lambda key: key == rl.KEY_R):
            self.game.handle_input()
        self.assertIsNone(self.game.result)
        self.assertTrue(Team.PLAYER in self.survivors())

    def test_losing_all_swarms_is_not_game_over_while_a_hive_lives(self):
        for team, health in self.game.world.query(Team, Health):
            if team.name == Team.PLAYER:
                health.bugs = 0

        with (
            patch.object(rl, "is_key_down", return_value=False),
            patch.object(rl, "is_key_pressed", return_value=False),
            patch.object(rl, "get_mouse_position", return_value=rl.Vector2(0, 0)),
            patch.object(rl, "is_mouse_button_pressed", return_value=False),
        ):
            self.game.update()

        self.assertIsNone(self.game.result)
        self.assertNotIn(Team.PLAYER, self.survivors())

    def test_game_over_shows_rounds_survived_and_food_collected(self):
        starting_food = wallet.food
        self.addCleanup(setattr, wallet, "food", starting_food)
        wallet.food += 9
        self.game.round = 3
        self.game._end_round("Game over")
        game_over = self.stack.peek()

        with (
            patch.object(rl, "draw_rectangle_gradient_v"),
            patch.object(rl, "draw_rectangle_rec"),
            patch.object(rl, "draw_rectangle_lines_ex"),
            patch.object(rl, "draw_text") as draw_text,
            patch.object(rl, "measure_text", return_value=100),
        ):
            game_over.render()

        displayed_text = [call.args[0] for call in draw_text.call_args_list]
        self.assertIn("Rounds survived: 2", displayed_text)
        self.assertIn("Food collected: 9", displayed_text)

    def test_game_screen_displays_carried_and_stored_food(self):
        controlled_swarm = next(
            entity
            for entity, behavior in self.game.world.query(
                Entity, SwarmBehaviorType
            )
            if behavior == SwarmBehaviorType.KEYBOARD_CONTROL
        )
        self.game.world.add(controlled_swarm, FoodDrop(7))

        with (
            patch.object(self.game.world, "render"),
            patch.object(rl, "clear_background"),
            patch.object(rl, "draw_text") as draw_text,
            patch.object(rl, "draw_rectangle_rec"),
            patch.object(rl, "draw_rectangle_lines_ex"),
            patch.object(rl, "draw_circle_lines"),
        ):
            self.game.render()

        displayed_text = [call.args[0] for call in draw_text.call_args_list]
        self.assertIn("Carried: 7", displayed_text)
        self.assertIn(f"Stored Food: {wallet.stored_food}", displayed_text)

    def test_pause_button_is_below_food_counters(self):
        pause_button = self.game.buttons[0]
        pause_button.update_layout()

        self.assertGreaterEqual(pause_button.rec.y, 130)

    def test_hive_menu_pauses_world_logic_until_closed(self):
        player_hive = next(
            entity
            for entity, team, _ in self.game.world.query(Entity, Team, Hive)
            if team.name == Team.PLAYER
        )
        self.game.hive_management.open_hive = player_hive
        food_system = next(
            system
            for system in self.game.world._systems
            if isinstance(system, FoodSystem)
        )
        food_system.timer = 2
        with (
            patch.object(rl, "get_mouse_position", return_value=rl.Vector2(0, 0)),
            patch.object(rl, "is_mouse_button_pressed", return_value=False),
            patch.object(rl, "is_mouse_button_down", return_value=False),
            patch.object(rl, "is_key_down", return_value=False),
            patch.object(rl, "is_key_pressed", return_value=False),
        ):
            self.game.update()
        self.assertEqual(food_system.timer, 2)

        with (
            patch.object(rl, "get_mouse_position", return_value=rl.Vector2(0, 0)),
            patch.object(rl, "is_mouse_button_pressed", return_value=True),
            patch.object(rl, "is_mouse_button_down", return_value=False),
            patch.object(rl, "is_key_down", return_value=False),
            patch.object(rl, "is_key_pressed", return_value=False),
        ):
            self.game.update()
        # The click that closes the menu must not reach the world
        self.assertIsNone(self.game.hive_management.open_hive)
        self.assertEqual(food_system.timer, 2)

        with (
            patch.object(rl, "get_mouse_position", return_value=rl.Vector2(0, 0)),
            patch.object(rl, "is_mouse_button_pressed", return_value=False),
            patch.object(rl, "is_mouse_button_down", return_value=False),
            patch.object(rl, "is_key_down", return_value=False),
            patch.object(rl, "is_key_pressed", return_value=False),
        ):
            self.game.update()
        self.assertLess(food_system.timer, 2)

    def test_defeating_enemy_advances_round_without_game_over(self):
        player_health = next(
            health for team, health in self.game.world.query(Team, Health)
            if team.name == Team.PLAYER
        )
        player_health.bugs = 75
        enemy_health = next(
            health for team, health in self.game.world.query(Team, HiveHealth)
            if team.name == Team.AI
        )
        enemy_health.current = 0

        with patch("game_screen.random.randint", return_value=2):
            self.game.update()

        self.assertEqual(self.game.round, 2)
        self.assertIsNone(self.game.result)
        self.assertIs(self.stack.peek(), self.game)

    def _hive_health(self, team_name):
        return next(
            health for team, health in self.game.world.query(Team, HiveHealth)
            if team.name == team_name
        )

    def test_round_recovery_heals_living_player_hives_only(self):
        player_health = self._hive_health(Team.PLAYER)
        enemy_health = self._hive_health(Team.AI)
        self.game._spawn_hive(400, 300, Team.PLAYER)
        dead_health = next(
            health for team, health in self.game.world.query(Team, HiveHealth)
            if team.name == Team.PLAYER and health is not player_health
        )

        tree = get_upgrade_tree()
        previous = (tree.round_recovery.level, tree.max_health.level)
        try:
            tree.max_health.level = 0
            tree.round_recovery.level = 0
            player_health.current = 100
            enemy_health.current = 100
            dead_health.current = 0
            self.game._heal_player_for_round()
            self.assertEqual(player_health.current, 125)  # 5% of 500
            self.assertEqual(enemy_health.current, 100)
            self.assertEqual(dead_health.current, 0)

            tree.round_recovery.level = 1
            player_health.current = 100
            self.game._heal_player_for_round()
            self.assertEqual(player_health.current, 135)  # 7% of 500

            player_health.current = 499
            self.game._heal_player_for_round()
            self.assertEqual(player_health.current, 500)
        finally:
            tree.round_recovery.level, tree.max_health.level = previous

    def test_round_recovery_clears_swarm_status(self):
        swarm_health = next(
            health for team, health in self.game.world.query(Team, Health)
            if team.name == Team.PLAYER
        )
        swarm_health.bugs = 10
        swarm_health.state = ON_FIRE

        self.game._heal_player_for_round()

        self.assertEqual(swarm_health.state, NORMAL)
        self.assertEqual(swarm_health.bugs, 10)  # swarms never regrow

    def test_destroyed_player_hive_is_deleted(self):
        self.game._spawn_hive(400, 300, Team.PLAYER)  # survivor, so no game over
        lost = next(
            entity for entity, team, _ in self.game.world.query(Entity, Team, Hive)
            if team.name == Team.PLAYER
        )
        self.game.world.add(lost, CameraFollow())
        self.game.world.get(lost, HiveHealth).current = 0
        enemy_hives = sum(
            1 for team, _ in self.game.world.query(Team, Hive)
            if team.name == Team.AI
        )
        stored = wallet.stored_food

        self.game._capture_destroyed_hives()

        hives = [e for e, _ in self.game.world.query(Entity, Hive)]
        self.assertNotIn(lost, hives)
        self.assertEqual(
            sum(1 for team, _ in self.game.world.query(Team, Hive)
                if team.name == Team.AI),
            enemy_hives,
        )
        self.assertEqual(self.game.round, 1)
        self.assertEqual(wallet.stored_food, stored)

    def test_buttons_reposition_when_window_is_resized(self):
        title_button = self.game.buttons[0]
        title_button.base_x = 300
        title_button.base_y = 200
        title_button.base_width = 200
        title_button.base_height = 50

        title_button.update_layout()
        original_position = (title_button.rec.x, title_button.rec.y)

        with (
            patch.object(rl, "get_screen_width", return_value=1280),
            patch.object(rl, "get_screen_height", return_value=960),
        ):
            title_button.update_layout()

        self.assertEqual(original_position, (300.0, 200.0))
        self.assertGreater(title_button.rec.x, original_position[0])
        self.assertGreater(title_button.rec.y, original_position[1])

    def test_pause_resumes_the_same_match(self):
        self.game.buttons[0].action()
        self.assertIsInstance(self.stack.peek(), PauseScreen)
        self.stack.peek().buttons[0].action()
        self.assertIs(self.stack.peek(), self.game)

    def test_pause_renders_previous_screen_behind_compact_overlay(self):
        self.game.buttons[0].action()
        pause_screen = self.stack.peek()
        events = []

        with (
            patch.object(
                self.game,
                "render",
                side_effect=lambda: events.append("background"),
            ) as render_background,
            patch.object(
                rl,
                "draw_rectangle",
                side_effect=lambda *args: events.append("overlay"),
            ) as draw_overlay,
            patch.object(rl, "draw_rectangle_rec"),
            patch.object(rl, "draw_rectangle_lines_ex"),
            patch.object(rl, "draw_rectangle_gradient_v") as draw_gradient,
            patch.object(rl, "draw_text"),
            patch.object(rl, "measure_text", return_value=90),
        ):
            pause_screen.render()

        render_background.assert_called_once()
        self.assertEqual(events[:2], ["background", "overlay"])
        self.assertEqual(draw_overlay.call_args.args[:4], (0, 0, 800, 600))
        draw_gradient.assert_not_called()

    def test_pause_main_menu_clears_the_match(self):
        self.game.buttons[0].action()
        self.stack.peek().buttons[1].action()
        self.assertIsInstance(self.stack.peek(), TitleScreen)
        self.assertEqual(len(self.stack), 1)

    def survivors(self):
        return {team.name: health.current for team, health in self.game.world.query(Team, Health)}
