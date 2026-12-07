import unittest
from unittest.mock import patch

import pyray as rl
from battle import Attack, BattleSystem, Health, HiveHealth, Team
from common import Camera, MovementSystem, Position, Velocity
from food import CarryingFood, Food, FoodSystem, Wallet, spawn_food
from food import wallet as game_wallet
from hive import Hive, HiveManagementSystem, HiveRenderSystem
from game_screen import GameScreen
from stack_screen import PauseScreen, Screen, Stack, UpgradeScreen
from swarm_behavior import Movement, SwarmBehaviorSystem, SwarmBehaviorType
from swarm_management import SwarmManagementSystem
from upgrade_tree import get_upgrade_tree
from world import Entity, World


class HiveTest(unittest.TestCase):
    def setUp(self):
        self.world = World()
        self.hive_entity = self.world.create_entity()
        self.hive_position = Position(100, 0)
        self.hive = Hive()
        self.world.add(self.hive_entity, self.hive_position)
        self.world.add(self.hive_entity, Team(Team.PLAYER))
        self.world.add(self.hive_entity, self.hive)
        self.hive_health = HiveHealth()
        self.world.add(self.hive_entity, self.hive_health)

    def test_hive_stock_grows_linearly_with_round(self):
        self.hive.generate(1)
        first_round_stock = sum(self.hive.bug_stock.values())
        self.hive.generate(2)

        self.assertEqual(first_round_stock, 8)
        self.assertEqual(sum(self.hive.bug_stock.values()), 24)
        self.assertEqual(
            self.hive.bug_stock,
            {"biter": 6, "burner": 6, "chiller": 6, "spitter": 6},
        )

    def test_hive_growth_upgrade_increases_round_production(self):
        self.hive.generate(1, growth_level=1)

        self.assertEqual(sum(self.hive.bug_stock.values()), 10)

    def test_hive_growth_can_be_purchased_with_food(self):
        tree = get_upgrade_tree()
        growth = tree.hive_growth
        root = tree.root
        swarm_speed = root.children[1]
        previous_level = growth.level
        previous_root_level = root.level
        previous_speed_level = swarm_speed.level
        previous_food = game_wallet.food
        try:
            root.level = 1
            swarm_speed.level = 1
            growth.level = 0
            game_wallet.food = growth.get_cost()
            UpgradeScreen(Stack())._purchase_hive_growth()

            self.assertEqual(growth.level, 1)
            self.assertEqual(game_wallet.food, 0)
        finally:
            growth.level = previous_level
            root.level = previous_root_level
            swarm_speed.level = previous_speed_level
            game_wallet.food = previous_food

    def test_collected_food_cannot_fund_upgrade_purchase(self):
        tree = get_upgrade_tree()
        growth = tree.hive_growth
        root = tree.root
        swarm_speed = root.children[1]
        previous_level = growth.level
        previous_root_level = root.level
        previous_speed_level = swarm_speed.level
        previous_collected = game_wallet.collected_food
        previous_stored = game_wallet.stored_food
        try:
            root.level = 1
            swarm_speed.level = 1
            growth.level = 0
            game_wallet.collected_food = growth.get_cost()
            game_wallet.stored_food = 0
            UpgradeScreen(Stack())._purchase_hive_growth()

            self.assertEqual(growth.level, 0)
            self.assertEqual(game_wallet.collected_food, growth.get_cost())
            self.assertEqual(game_wallet.stored_food, 0)
        finally:
            growth.level = previous_level
            root.level = previous_root_level
            swarm_speed.level = previous_speed_level
            game_wallet.collected_food = previous_collected
            game_wallet.stored_food = previous_stored

    def test_food_is_collected_when_it_touches_a_hive(self):
        wallet = Wallet()
        spawn_food(self.world, 130, 0, value=3)
        system = FoodSystem(wallet, (-100, -100, 200, 100), spawn_interval=100)

        system.run(self.world, 0)

        self.assertEqual(wallet.collected_food, 0)
        self.assertEqual(wallet.stored_food, 3)
        self.assertFalse(any(self.world.query(Entity, Food)))

    def test_food_is_collected_on_contact_in_every_swarm_behavior(self):
        for behavior in SwarmBehaviorType:
            with self.subTest(behavior=behavior):
                swarm = self.world.create_entity()
                self.world.add(swarm, Position(0, 0))
                self.world.add(swarm, Team(Team.PLAYER))
                self.world.add(swarm, Health(bugs=10))
                self.world.add(swarm, behavior)
                spawn_food(self.world, 15, 0)
                wallet = Wallet()
                FoodSystem(
                    wallet, (-100, -100, 200, 100), spawn_interval=100
                ).run(self.world, 0)

                self.assertEqual(wallet.collected_food, 1)
                self.assertEqual(wallet.stored_food, 0)
                if behavior == SwarmBehaviorType.CARRY_FOOD:
                    self.assertTrue(any(self.world.query(Entity, Food)))
                    self.assertIsInstance(
                        self.world.get(swarm, CarryingFood), CarryingFood
                    )
                else:
                    self.assertFalse(any(self.world.query(Entity, Food)))
                for entity, _ in list(self.world.query(Entity, Food)):
                    self.world.delete_entity(entity)
                self.world.delete_entity(swarm)

    def test_collected_food_deposits_when_a_player_swarm_returns_to_hive(self):
        wallet = Wallet()
        swarm = self.world.create_entity()
        swarm_position = Position(0, 0)
        self.world.add(swarm, swarm_position)
        self.world.add(swarm, Team(Team.PLAYER))
        self.world.add(swarm, Health(bugs=10))
        spawn_food(self.world, 15, 0)
        system = FoodSystem(wallet, (-100, -100, 200, 100), spawn_interval=100)

        system.run(self.world, 0)

        self.assertEqual(wallet.collected_food, 1)
        self.assertEqual(wallet.stored_food, 0)

        swarm_position.x = self.hive_position.x
        swarm_position.y = self.hive_position.y
        system.run(self.world, 0)

        self.assertEqual(wallet.collected_food, 0)
        self.assertEqual(wallet.stored_food, 1)

    def test_food_system_runs_before_any_food_has_spawned(self):
        system = FoodSystem(Wallet(), (-100, -100, 200, 100), spawn_interval=100)

        system.run(self.world, 1 / 60)

        self.assertFalse(any(self.world.query(Entity, Food)))

    def test_carry_food_behavior_delivers_to_matching_hive(self):
        wallet = Wallet()
        swarm = self.world.create_entity()
        self.world.add(swarm, Position(0, 0))
        self.world.add(swarm, Velocity())
        self.world.add(swarm, Team(Team.PLAYER))
        self.world.add(swarm, Movement(80))
        self.world.add(swarm, Health(bugs=10))
        self.world.add(swarm, SwarmBehaviorType.CARRY_FOOD)
        food_entity = spawn_food(self.world, 25, 0)
        behavior = SwarmBehaviorSystem()
        movement = MovementSystem((-100, -100, 200, 100))
        food = FoodSystem(wallet, (-100, -100, 200, 100), spawn_interval=100)

        for _ in range(50):
            behavior.run(self.world, 0.1)
            movement.run(self.world, 0.1)
            food.run(self.world, 0.1)
            if not any(self.world.query(Entity, Food)):
                break

        self.assertEqual(wallet.collected_food, 0)
        self.assertEqual(wallet.stored_food, 1)
        self.assertFalse(any(self.world.query(Entity, Food)))
        self.assertIsNone(self.world.get(swarm, CarryingFood))
        self.assertNotIn(
            food_entity,
            [entity for (entity,) in self.world.query(Entity, Food)],
        )

    def test_hive_menu_spawns_only_selected_stock_as_an_idle_swarm(self):
        self.hive.generate(1)
        manager = HiveManagementSystem()
        manager.open_hive = self.hive_entity
        manager.stock = dict(self.hive.bug_stock)
        manager.selection = {"biter": 1, "burner": 1, "chiller": 0, "spitter": 0}
        manager._finalize(self.world)

        swarms = list(
            self.world.query(Entity, Team, Health, SwarmBehaviorType)
        )
        self.assertEqual(len(swarms), 1)
        _, team, health, behavior = swarms[0]
        self.assertEqual(team.name, Team.PLAYER)
        self.assertEqual(health.bugs, 2)
        self.assertEqual(health.counts["biter"], 1)
        self.assertEqual(health.counts["burner"], 1)
        self.assertEqual(behavior, SwarmBehaviorType.IDLE)
        self.assertEqual(self.hive.bug_stock["biter"], 1)
        self.assertEqual(self.hive.bug_stock["burner"], 1)
        self.assertIsNone(manager.open_hive)

    def test_counter_adjustment_cannot_exceed_available_stock(self):
        manager = HiveManagementSystem()
        manager.open_hive = self.hive_entity
        manager.stock = {"biter": 2}
        manager.selection = {"biter": 0}

        manager._adjust(("increase", "biter"))
        manager._adjust(("increase", "biter"))
        manager._adjust(("increase", "biter"))

        self.assertEqual(manager.selection["biter"], 2)

    def test_clicking_player_hive_opens_menu_and_counter_repeats_while_held(self):
        self.hive.generate(1)
        manager = HiveManagementSystem()
        with (
            patch.object(rl, "get_mouse_position", return_value=rl.Vector2(100, 0)),
            patch.object(rl, "is_mouse_button_pressed", return_value=True),
        ):
            manager.handle_input(self.world, 1 / 60)
        self.assertEqual(manager.open_hive, self.hive_entity)

        with (
            patch.object(rl, "get_screen_width", return_value=800),
            patch.object(rl, "get_screen_height", return_value=600),
        ):
            panel = manager._panel()
            plus = rl.Vector2(panel.x + 385, panel.y + 120)
            with (
                patch.object(rl, "get_mouse_position", return_value=plus),
                patch.object(rl, "is_mouse_button_pressed", return_value=True),
                patch.object(rl, "is_mouse_button_down", return_value=True),
            ):
                manager.handle_input(self.world, 1 / 60)
            with (
                patch.object(rl, "get_mouse_position", return_value=plus),
                patch.object(rl, "is_mouse_button_pressed", return_value=False),
                patch.object(rl, "is_mouse_button_down", return_value=True),
            ):
                manager.handle_input(self.world, 0.4)

        self.assertEqual(manager.selection["biter"], 2)

    def test_max_button_selects_all_available_bugs_of_each_type(self):
        manager = HiveManagementSystem(Wallet())
        manager.open_hive = self.hive_entity
        manager.stock = {kind: index + 1 for index, kind in enumerate(self.hive.bug_stock)}
        manager.selection = {kind: 0 for kind in self.hive.bug_stock}

        for kind, count in manager.stock.items():
            manager._adjust(("max", kind))
            self.assertEqual(manager.selection[kind], count)

    def test_hive_popup_displays_collected_and_stored_food(self):
        wallet = Wallet()
        wallet.collected_food = 7
        wallet.stored_food = 11
        manager = HiveManagementSystem(wallet)
        manager.open_hive = self.hive_entity
        manager.selection = {kind: 0 for kind in self.hive.bug_stock}

        with (
            patch.object(rl, "get_screen_width", return_value=800),
            patch.object(rl, "get_screen_height", return_value=600),
            patch.object(rl, "draw_rectangle"),
            patch.object(rl, "draw_rectangle_rec"),
            patch.object(rl, "draw_rectangle_lines_ex"),
            patch.object(rl, "draw_text") as draw_text,
            patch.object(rl, "measure_text", return_value=20),
        ):
            manager.draw(self.world)

        displayed_text = [call.args[0] for call in draw_text.call_args_list]
        self.assertIn("Collected Food: 7", displayed_text)
        self.assertIn("Stored Food: 11", displayed_text)
        self.assertEqual(displayed_text.count("Max"), len(self.hive.bug_stock))

    def test_hive_popup_opens_upgrades_and_returns_to_game(self):
        screen_stack = Stack()
        game_screen = Screen(screen_stack)
        screen_stack.push(game_screen)
        manager = HiveManagementSystem(Wallet(), screen_stack)
        manager._open(self.hive_entity, self.hive)

        with (
            patch.object(rl, "get_screen_width", return_value=800),
            patch.object(rl, "get_screen_height", return_value=600),
        ):
            upgrade_button = manager._upgrade_button(manager._panel())
            mouse = rl.Vector2(
                upgrade_button.x + upgrade_button.width / 2,
                upgrade_button.y + upgrade_button.height / 2,
            )
            with (
                patch.object(rl, "get_mouse_position", return_value=mouse),
                patch.object(rl, "is_mouse_button_pressed", return_value=True),
                patch.object(rl, "is_mouse_button_down", return_value=False),
            ):
                manager.handle_input(self.world, 1 / 60)

        upgrade_screen = screen_stack.peek()
        self.assertIsInstance(upgrade_screen, UpgradeScreen)
        self.assertEqual(upgrade_screen.buttons[-1].text, "Return to Game")
        self.assertEqual(manager.open_hive, self.hive_entity)

        upgrade_screen.buttons[-1].action()
        self.assertIs(screen_stack.peek(), game_screen)
    def test_key_four_selects_carry_food_behavior(self):
        swarm = self.world.create_entity()
        self.world.add(swarm, Team(Team.PLAYER))
        self.world.add(swarm, Health())
        self.world.add(swarm, SwarmBehaviorType.IDLE)
        manager = SwarmManagementSystem()

        with patch.object(
            rl,
            "is_key_pressed",
            side_effect=lambda key: key == rl.KeyboardKey.KEY_FOUR,
        ):
            manager.run(self.world, 1 / 60)

        self.assertEqual(manager.ordered_behavior, SwarmBehaviorType.CARRY_FOOD)

    def test_game_screen_starts_with_player_and_ai_hives(self):
        with (
            patch.object(rl, "get_screen_width", return_value=800),
            patch.object(rl, "get_screen_height", return_value=600),
        ):
            game = GameScreen(Stack())

        hives = list(game.world.query(Team, Hive))
        self.assertEqual(len(hives), 2)
        player_hive = next(hive for team, hive in hives if team.name == Team.PLAYER)
        self.assertEqual(
            player_hive.bug_stock,
            {"biter": 2, "burner": 2, "chiller": 2, "spitter": 2},
        )

    def test_next_round_adds_two_bugs_per_type_for_each_round(self):
        growth = get_upgrade_tree().hive_growth
        previous_level = growth.level
        try:
            growth.level = 0
            with (
                patch.object(rl, "get_screen_width", return_value=800),
                patch.object(rl, "get_screen_height", return_value=600),
            ):
                game = GameScreen(Stack())
            player_hive = next(
                hive
                for team, hive in game.world.query(Team, Hive)
                if team.name == Team.PLAYER
            )
            previous_stock = dict(player_hive.bug_stock)
            game.round = 2

            with patch("game_screen.random.randint", return_value=1):
                game._start_next_round()

            self.assertEqual(
                {
                    kind: count - previous_stock[kind]
                    for kind, count in player_hive.bug_stock.items()
                },
                {"biter": 4, "burner": 4, "chiller": 4, "spitter": 4},
            )
        finally:
            growth.level = previous_level

    def test_destroyed_enemy_hive_is_captured_and_rewards_food(self):
        previous_collected = game_wallet.collected_food
        previous_stored = game_wallet.stored_food
        self.addCleanup(setattr, game_wallet, "collected_food", previous_collected)
        self.addCleanup(setattr, game_wallet, "stored_food", previous_stored)
        game_wallet.collected_food = 0
        game_wallet.stored_food = 0

        with (
            patch.object(rl, "get_screen_width", return_value=800),
            patch.object(rl, "get_screen_height", return_value=600),
        ):
            game = GameScreen(Stack())

        enemy_entity, enemy_position, _, enemy_hive, enemy_health = next(
            (entity, position, team, hive, health)
            for entity, position, team, hive, health in game.world.query(
                Entity, Position, Team, Hive, HiveHealth
            )
            if team.name == Team.AI
        )
        original_position = (enemy_position.x, enemy_position.y)
        enemy_health.current = 0

        with (
            patch.object(rl, "get_frame_time", return_value=1 / 60),
            patch.object(rl, "get_mouse_position", return_value=rl.Vector2(0, 0)),
            patch.object(rl, "is_mouse_button_pressed", return_value=False),
            patch.object(rl, "is_mouse_button_down", return_value=False),
            patch.object(rl, "is_key_down", return_value=False),
            patch.object(rl, "is_key_pressed", return_value=False),
            patch("game_screen.random.uniform", side_effect=[1500, 500]),
        ):
            game.update()

        captured_team = game.world.get(enemy_entity, Team)
        captured_hive = game.world.get(enemy_entity, Hive)
        captured_health = game.world.get(enemy_entity, HiveHealth)
        self.assertEqual(captured_team.name, Team.PLAYER)
        self.assertEqual((enemy_position.x, enemy_position.y), original_position)
        self.assertEqual(captured_health.current, captured_health.max_hp)
        self.assertEqual(
            sum(captured_hive.bug_stock.values()),
            8 + 2 * get_upgrade_tree().hive_growth.level,
        )

        hives = list(game.world.query(Entity, Position, Team, Hive, HiveHealth))
        self.assertEqual(len(hives), 3)
        new_enemy = next(
            (position, health)
            for _, position, team, _, health in hives
            if team.name == Team.AI
        )
        self.assertEqual((new_enemy[0].x, new_enemy[0].y), (1500, 500))
        self.assertEqual(new_enemy[1].current, new_enemy[1].max_hp)
        self.assertEqual(game_wallet.collected_food, 25)
        self.assertEqual(game_wallet.stored_food, 0)

        game._capture_destroyed_enemy_hives()
        self.assertEqual(game_wallet.collected_food, 25)
        self.assertEqual(
            len(list(game.world.query(Entity, Position, Team, Hive, HiveHealth))),
            3,
        )

    def test_hive_indicator_draws_an_arrow_toward_player_hive(self):
        camera_entity = self.world.create_entity()
        self.world.add(camera_entity, Camera())
        manager = HiveManagementSystem()

        with (
            patch.object(rl, "get_screen_width", return_value=800),
            patch.object(rl, "get_screen_height", return_value=600),
            patch.object(
                rl,
                "get_world_to_screen_2d",
                return_value=rl.Vector2(100, 0),
            ),
            patch.object(rl, "draw_circle"),
            patch.object(rl, "draw_triangle") as draw_triangle,
        ):
            manager.draw(self.world)

        draw_triangle.assert_called_once()

    def test_moving_a_player_swarm_over_hive_opens_its_menu(self):
        swarm = self.world.create_entity()
        self.world.add(swarm, Position(60, 0))
        self.world.add(swarm, Team(Team.PLAYER))
        self.world.add(swarm, Health(bugs=10))
        manager = HiveManagementSystem()

        with patch.object(rl, "get_mouse_position", return_value=rl.Vector2(0, 0)):
            manager.handle_input(self.world, 1 / 60)

        self.assertEqual(manager.open_hive, self.hive_entity)

    def test_enemy_attack_reduces_hive_health_and_draws_meter(self):
        attacker = self.world.create_entity()
        self.world.add(attacker, Position(50, 0))
        self.world.add(attacker, Team(Team.AI))
        self.world.add(attacker, Health())
        self.world.add(attacker, Attack(damage=20, attack_range=70))
        BattleSystem().run(self.world, 0)

        self.assertEqual(self.hive_health.current, 480)

        with (
            patch.object(rl, "draw_circle"),
            patch.object(rl, "draw_circle_lines"),
            patch.object(rl, "draw_text"),
            patch.object(rl, "draw_rectangle_rec") as draw_rect,
        ):
            HiveRenderSystem().draw(self.world)

        health_bars = [
            call.args[0]
            for call in draw_rect.call_args_list
            if call.args[0].height == 6
        ]
        self.assertEqual(len(health_bars), 2)
        self.assertAlmostEqual(health_bars[1].width, 46 * 480 / 500, places=5)

    def test_pause_buttons_align_with_scaled_pause_panel(self):
        with (
            patch.object(rl, "get_screen_width", return_value=1280),
            patch.object(rl, "get_screen_height", return_value=960),
        ):
            pause = PauseScreen(Stack())
            for button in pause.buttons:
                button.update_layout()

        panel = rl.Rectangle(400, 240, 480, 480)
        for button in pause.buttons:
            self.assertGreaterEqual(button.rec.x, panel.x)
            self.assertLessEqual(button.rec.x + button.rec.width, panel.x + panel.width)
            self.assertGreaterEqual(button.rec.y, panel.y)
            self.assertLessEqual(button.rec.y + button.rec.height, panel.y + panel.height)


if __name__ == "__main__":
    unittest.main()
