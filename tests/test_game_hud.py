import unittest
from unittest.mock import patch

import pyray as rl

from battle import Health, Team
from game_screen import GameScreen
from options import OptionsScreen, display_settings
from stack_screen import Stack
from upgrade_tree import HEALTH_REGENERATION_PER_LEVEL, get_upgrade_tree


class GameHudTest(unittest.TestCase):
    def _render_game_text(self, game, width=800, height=600):
        with (
            patch.object(rl, "get_screen_width", return_value=width),
            patch.object(rl, "get_screen_height", return_value=height),
            patch.object(rl, "is_window_ready", return_value=True),
            patch.object(rl, "clear_background"),
            patch.object(game.world, "render"),
            patch.object(rl, "draw_text") as draw_text,
            patch.object(rl, "measure_text", return_value=100),
            patch.object(rl, "draw_rectangle_rec"),
            patch.object(rl, "draw_rectangle_lines_ex"),
        ):
            game.render()
        return [call.args[0] for call in draw_text.call_args_list]

    def test_hud_stays_compact_and_aligned_at_all_window_sizes(self):
        for width, height in (
            (800, 600),
            (960, 720),
            (1200, 900),
            (1920, 1440),
        ):
            with self.subTest(window=(width, height)):
                with (
                    patch.object(rl, "get_screen_width", return_value=width),
                    patch.object(rl, "get_screen_height", return_value=height),
                ):
                    game = GameScreen(Stack())

                with (
                    patch.object(rl, "get_screen_width", return_value=width),
                    patch.object(rl, "get_screen_height", return_value=height),
                    patch.object(rl, "is_window_ready", return_value=True),
                    patch.object(rl, "clear_background"),
                    patch.object(game.world, "render"),
                    patch.object(rl, "draw_text") as draw_text,
                    patch.object(rl, "measure_text", return_value=100),
                    patch.object(rl, "draw_rectangle_rec"),
                    patch.object(rl, "draw_rectangle_lines_ex"),
                ):
                    game.render()

                stored_food_call = next(
                    call
                    for call in draw_text.call_args_list
                    if call.args[0].startswith("Stored Food:")
                )
                pause_button = game.buttons[0]
                scale_x = width / 800
                mode_call = next(
                    call
                    for call in draw_text.call_args_list
                    if call.args[0].startswith("Difficulty:")
                )
                round_call = next(
                    call
                    for call in draw_text.call_args_list
                    if call.args[0].startswith("Round:")
                )

                self.assertAlmostEqual(
                    pause_button.rec.x + pause_button.rec.width,
                    stored_food_call.args[1] + 100,
                    delta=1,
                )
                self.assertAlmostEqual(
                    round_call.args[2] - mode_call.args[2] - mode_call.args[3],
                    6,
                    delta=1,
                )
                self.assertEqual(stored_food_call.args[3], 20)
                self.assertAlmostEqual(
                    pause_button.rec.y
                    - stored_food_call.args[2]
                    - stored_food_call.args[3],
                    8,
                    delta=1,
                )

    def test_player_stats_update_with_upgrades_and_can_be_toggled(self):
        tree = get_upgrade_tree()
        upgrades = (
            tree.damage_upgrades["spitter"],
            tree.status_duration_upgrades["poison"],
            tree.health_regeneration,
            tree.round_recovery,
            tree.hive_growth,
        )
        previous_levels = [upgrade.level for upgrade in upgrades]
        previous_setting = display_settings.show_player_stats
        try:
            for upgrade in upgrades:
                upgrade.level = 0
            tree.damage_upgrades["spitter"].level = 2
            tree.status_duration_upgrades["poison"].level = 1
            tree.health_regeneration.level = 1
            tree.round_recovery.level = 1
            tree.hive_growth.level = 2
            display_settings.show_player_stats = True

            game = GameScreen(Stack())
            player_health = next(
                health
                for team, health in game.world.query(Team, Health)
                if team.name == Team.PLAYER
            )
            player_health.counts["biter"] = 70
            player_health.counts["spitter"] = 50

            rendered_text = self._render_game_text(game)
            self.assertIn("Spitter damage: 5 per attack", rendered_text)
            self.assertIn("Poison: 4 damage/s for 6s", rendered_text)
            self.assertIn(f"Hive health regeneration: {HEALTH_REGENERATION_PER_LEVEL:g}/s", rendered_text)
            self.assertIn("Hive round heal: 7% max health", rendered_text)
            self.assertIn("Hive growth: +0.75 bugs/s", rendered_text)

            options = OptionsScreen(Stack())
            self.assertEqual(options.player_stats_button.text, "Player Stats: On")
            options.player_stats_button.action()
            self.assertEqual(
                options.player_stats_button.text, "Player Stats: Off"
            )
            self.assertNotIn("Spitter damage", self._render_game_text(game))
        finally:
            for upgrade, level in zip(upgrades, previous_levels):
                upgrade.level = level
            display_settings.show_player_stats = previous_setting
