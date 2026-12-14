import unittest
from unittest.mock import patch

import pyray as rl

from battle import AttackTimers, BattleSystem, FoodDrop, Health, HiveHealth, Team
from bug_stats import BUG_STATS
from common import Camera, CameraFollow, MovementSystem, Position, Velocity
from difficulty import difficulty_settings
from food import CarryingFood, Food, FoodSystem, Wallet, spawn_food
from food import wallet as game_wallet
from game_screen import GameScreen
from hive import (
    Hive,
    HiveManagementSystem,
    HiveRenderSystem,
    HiveSystem,
    hive_gen_rate,
)
from stack_screen import PauseScreen, Screen, Stack, UpgradeScreen
from swarm_behavior import (
    GrowTarget,
    HoldPoint,
    PostHoldBehavior,
    SwarmBehaviorSystem,
    SwarmBehaviorType,
)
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

    def test_hive_growth_upgrade_increases_production(self):
        get_upgrade_tree().hive_growth.level = 0
        base_player = hive_gen_rate(Team.PLAYER, 1)
        base_ai = hive_gen_rate(Team.AI, 1)
        get_upgrade_tree().hive_growth.level = 1
        upgraded_player = hive_gen_rate(Team.PLAYER, 1)
        upgraded_ai = hive_gen_rate(Team.AI, 1)
        self.assertGreater(upgraded_player, base_player)
        self.assertEqual(base_ai, upgraded_ai)
        self.assertEqual(hive_gen_rate(Team.PLAYER, 3), upgraded_player * 1.5)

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

    def test_upgrade_purchase_requires_stored_food(self):
        tree = get_upgrade_tree()
        growth = tree.hive_growth
        root = tree.root
        swarm_speed = root.children[1]
        previous_level = growth.level
        previous_root_level = root.level
        previous_speed_level = swarm_speed.level
        previous_stored = game_wallet.stored_food
        try:
            root.level = 1
            swarm_speed.level = 1
            growth.level = 0
            game_wallet.stored_food = 0
            UpgradeScreen(Stack())._purchase_hive_growth()

            self.assertEqual(growth.level, 0)
            self.assertEqual(game_wallet.stored_food, 0)
        finally:
            growth.level = previous_level
            root.level = previous_root_level
            swarm_speed.level = previous_speed_level
            game_wallet.stored_food = previous_stored

    def test_food_is_collected_when_it_touches_a_hive(self):
        wallet = Wallet()
        spawn_food(self.world, 130, 0, value=3)
        system = FoodSystem(wallet, (-100, -100, 200, 100), spawn_interval=100)

        system.run(self.world, 0)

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

                self.assertEqual(self.world.get(swarm, FoodDrop).amount, 1)
                self.assertEqual(wallet.stored_food, 0)
                if behavior == SwarmBehaviorType.GATHER:
                    self.assertTrue(any(self.world.query(Entity, Food)))
                    self.assertIsInstance(
                        self.world.get(swarm, CarryingFood), CarryingFood
                    )
                else:
                    self.assertFalse(any(self.world.query(Entity, Food)))
                for entity, _ in list(self.world.query(Entity, Food)):
                    self.world.delete_entity(entity)
                self.world.delete_entity(swarm)

    def test_carried_food_deposits_when_a_player_swarm_returns_to_hive(self):
        wallet = Wallet()
        swarm = self.world.create_entity()
        swarm_position = Position(0, 0)
        self.world.add(swarm, swarm_position)
        self.world.add(swarm, Team(Team.PLAYER))
        self.world.add(swarm, Health(bugs=10))
        spawn_food(self.world, 15, 0)
        system = FoodSystem(wallet, (-100, -100, 200, 100), spawn_interval=100)

        system.run(self.world, 0)

        self.assertEqual(self.world.get(swarm, FoodDrop).amount, 1)
        self.assertEqual(wallet.stored_food, 0)

        # Banking at the hive is HiveSystem's job
        swarm_position.x = self.hive_position.x
        swarm_position.y = self.hive_position.y
        HiveSystem(wallet, 1).run(self.world, 0)

        self.assertEqual(self.world.get(swarm, FoodDrop).amount, 0)
        self.assertEqual(wallet.stored_food, 1)

    def test_food_system_runs_before_any_food_has_spawned(self):
        system = FoodSystem(Wallet(), (-100, -100, 200, 100), spawn_interval=100)

        system.run(self.world, 1 / 60)

        self.assertFalse(any(self.world.query(Entity, Food)))

    def test_gather_behavior_delivers_to_matching_hive(self):
        wallet = Wallet()
        swarm = self.world.create_entity()
        self.world.add(swarm, Position(0, 0))
        self.world.add(swarm, Velocity())
        self.world.add(swarm, Team(Team.PLAYER))
        self.world.add(swarm, Health(bugs=10))
        self.world.add(swarm, SwarmBehaviorType.GATHER)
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

        self.assertEqual(self.world.get(swarm, FoodDrop).amount, 0)
        self.assertEqual(wallet.stored_food, 1)
        self.assertFalse(any(self.world.query(Entity, Food)))
        self.assertIsNone(self.world.get(swarm, CarryingFood))
        self.assertNotIn(
            food_entity,
            [entity for (entity,) in self.world.query(Entity, Food)],
        )

    def _grow_swarm(self, x, y):
        swarm = self.world.create_entity()
        self.world.add(swarm, Position(x, y))
        self.world.add(swarm, Velocity())
        self.world.add(swarm, Team(Team.PLAYER))
        self.world.add(swarm, Health(bugs=10))
        self.world.add(swarm, SwarmBehaviorType.GROW)
        return swarm

    def _second_hive(self, x, y):
        entity = self.world.create_entity()
        hive = Hive()
        self.world.add(entity, Position(x, y))
        self.world.add(entity, Team(Team.PLAYER))
        self.world.add(entity, hive)
        self.world.add(entity, HiveHealth())
        return entity, hive

    def test_grow_swarm_leaves_drained_hive_for_stocked_one(self):
        far, far_hive = self._second_hive(900, 0)
        far_hive.bug_stock["biter"] = 20
        self.hive.bug_stock["biter"] = 1
        swarm = self._grow_swarm(100, 0)
        behavior = SwarmBehaviorSystem()
        movement = MovementSystem((-1000, -1000, 2000, 2000))

        for _ in range(100):
            self.hive.bug_stock["biter"] += 1
            behavior.run(self.world, 0.1)
            movement.run(self.world, 0.1)

        self.assertEqual(far_hive.bug_stock["biter"], 0)
        self.assertGreaterEqual(self.world.get(swarm, Health).counts["biter"], 20)

    def test_grow_swarm_keeps_target_mid_trip(self):
        far, far_hive = self._second_hive(900, 0)
        far_hive.bug_stock["biter"] = 20
        swarm = self._grow_swarm(500, 0)
        behavior = SwarmBehaviorSystem()

        behavior.run(self.world, 0.1)
        self.assertGreater(self.world.get(swarm, Velocity).x, 0)

        self.hive.bug_stock["biter"] = 40
        behavior.run(self.world, 0.1)
        self.assertGreater(self.world.get(swarm, Velocity).x, 0)

    def test_two_grow_swarms_pick_different_hives(self):
        far, far_hive = self._second_hive(900, 0)
        far_hive.bug_stock["biter"] = 20
        self.hive.bug_stock["biter"] = 5
        a = self._grow_swarm(500, 0)
        b = self._grow_swarm(500, 0)
        behavior = SwarmBehaviorSystem()

        behavior.run(self.world, 0.1)

        targets = {self.world.get(a, GrowTarget).hive,
                   self.world.get(b, GrowTarget).hive}
        self.assertEqual(targets, {far, self.hive_entity})

    def test_hive_menu_spawns_only_selected_stock_as_an_idle_swarm(self):
        self.hive.bug_stock = {"biter": 2, "burner": 2, "chiller": 0, "spitter": 0}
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
        self.hive.bug_stock = {"biter": 2}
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
        manager = HiveManagementSystem(Wallet())  # recruiting costs no food
        manager.open_hive = self.hive_entity
        manager.stock = {kind: index + 1 for index, kind in enumerate(self.hive.bug_stock)}
        manager.selection = {kind: 0 for kind in self.hive.bug_stock}

        for kind, count in manager.stock.items():
            manager._adjust(("max", kind))
            self.assertEqual(manager.selection[kind], count)

    def test_costlier_kinds_generate_slower(self):
        for kind in BUG_STATS:
            with self.subTest(kind=kind):
                hive = Hive(kind=kind)
                hive.grow(12, 1.0)
                self.assertEqual(hive.bug_stock[kind], 12 // BUG_STATS[kind].cost)

    def test_hive_popup_displays_carried_and_stored_food(self):
        wallet = Wallet()
        swarm = self.world.create_entity()
        self.world.add(swarm, CameraFollow())
        self.world.add(swarm, FoodDrop(7))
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
        self.assertIn("Carried Food: 7", displayed_text)
        self.assertIn("Stored Food: 11", displayed_text)
        self.assertEqual(displayed_text.count("Max"), 1)  # only the hive kind; no other stock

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
    def test_key_four_selects_gather_behavior(self):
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

        self.assertEqual(manager.ordered_behavior, SwarmBehaviorType.GATHER)

    def test_game_screen_starts_with_player_and_ai_hives(self):
        with (
            patch.object(rl, "get_screen_width", return_value=800),
            patch.object(rl, "get_screen_height", return_value=600),
        ):
            game = GameScreen(Stack())

        hives = list(game.world.query(Team, Hive))
        self.assertEqual(len(hives), 2)
        player_hive = next(hive for team, hive in hives if team.name == Team.PLAYER)
        self.assertEqual(sum(player_hive.bug_stock.values()), 0)
        self.assertEqual(player_hive.kind, "biter")

    def test_destroyed_enemy_hive_is_captured_and_rewards_food(self):
        previous_stored = game_wallet.stored_food
        self.addCleanup(setattr, game_wallet, "stored_food", previous_stored)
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
            patch.object(difficulty_settings, "mode", "Easy"),  # 2 player hives -> 1 new enemy hive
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
            0,
        )
        self.assertEqual(captured_hive.kind, enemy_hive.kind)

        hives = list(game.world.query(Entity, Position, Team, Hive, HiveHealth))
        self.assertEqual(len(hives), 3)
        new_enemy = next(
            (position, health)
            for _, position, team, _, health in hives
            if team.name == Team.AI
        )
        self.assertEqual((new_enemy[0].x, new_enemy[0].y), (1500, 500))
        self.assertEqual(new_enemy[1].current, new_enemy[1].max_hp)
        self.assertEqual(game_wallet.stored_food, 25)

        game._capture_destroyed_hives()
        self.assertEqual(game_wallet.stored_food, 25)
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

    def test_moving_a_player_swarm_over_hive_does_not_open_menu(self):
        swarm = self.world.create_entity()
        self.world.add(swarm, Position(60, 0))
        self.world.add(swarm, Team(Team.PLAYER))
        self.world.add(swarm, Health(bugs=10))
        self.world.add(swarm, SwarmBehaviorType.KEYBOARD_CONTROL)
        manager = HiveManagementSystem()

        with patch.object(rl, "get_mouse_position", return_value=rl.Vector2(0, 0)):
            manager.handle_input(self.world, 1 / 60)

        self.assertIsNone(manager.open_hive)

    def test_hovered_player_hive_is_highlighted(self):
        manager = HiveManagementSystem()
        with (
            patch.object(rl, "get_mouse_position", return_value=rl.Vector2(100, 0)),
            patch.object(rl, "is_mouse_button_pressed", return_value=False),
        ):
            manager.handle_input(self.world, 1 / 60)
        with (
            patch.object(rl, "get_screen_width", return_value=800),
            patch.object(rl, "get_screen_height", return_value=600),
            patch.object(rl, "draw_ring") as draw_ring,
        ):
            manager.draw(self.world)
        draw_ring.assert_called_once()

        with patch.object(rl, "get_mouse_position", return_value=rl.Vector2(400, 0)):
            manager.handle_input(self.world, 1 / 60)
        with (
            patch.object(rl, "get_screen_width", return_value=800),
            patch.object(rl, "get_screen_height", return_value=600),
            patch.object(rl, "draw_ring") as draw_ring,
        ):
            manager.draw(self.world)
        draw_ring.assert_not_called()

    def test_tab_selection_restores_swarm_behavior(self):
        swarms = []
        for behavior in (SwarmBehaviorType.CHASE, SwarmBehaviorType.HOLD):
            swarm = self.world.create_entity()
            self.world.add(swarm, Position(0, 0))
            self.world.add(swarm, Team(Team.PLAYER))
            self.world.add(swarm, Health())
            self.world.add(swarm, behavior)
            swarms.append(swarm)
        manager = SwarmManagementSystem()

        with patch.object(rl, "is_key_pressed", return_value=False):
            manager.run(self.world, 1 / 60)
        self.assertEqual(manager.ordered_behavior, SwarmBehaviorType.CHASE)

        with (
            patch.object(rl, "is_key_pressed",
                         side_effect=lambda key: key == rl.KeyboardKey.KEY_TAB),
            patch.object(rl, "is_key_down", return_value=False),
        ):
            manager.run(self.world, 1 / 60)
        self.assertEqual(manager.ordered_behavior, SwarmBehaviorType.HOLD)
        self.assertEqual(self.world.get(swarms[0], SwarmBehaviorType),
                         SwarmBehaviorType.CHASE)

    def test_split_after_selecting_walking_piece_keeps_real_order(self):
        selected = self.world.create_entity()
        self.world.add(selected, Position(0, 0))
        self.world.add(selected, Team(Team.PLAYER))
        self.world.add(selected, Health())
        self.world.add(selected, SwarmBehaviorType.CHASE)
        walking = self.world.create_entity()
        self.world.add(walking, Position(0, 0))
        self.world.add(walking, Team(Team.PLAYER))
        self.world.add(walking, Health(bugs=10, mix={"biter": 10}))
        self.world.add(walking, SwarmBehaviorType.HOLD)
        self.world.add(walking, PostHoldBehavior(SwarmBehaviorType.CHASE))
        self.world.add(walking, HoldPoint(300, 0))
        manager = SwarmManagementSystem()

        def run(pressed=None):
            with (
                patch.object(rl, "is_key_pressed", side_effect=lambda k: k == pressed),
                patch.object(rl, "is_key_down", return_value=False),
            ):
                manager.run(self.world, 1 / 60)

        run()
        run(rl.KeyboardKey.KEY_TAB)
        self.assertEqual(manager.selected_swarm, walking)
        self.assertEqual(manager.ordered_behavior, SwarmBehaviorType.CHASE)

        run(rl.KeyboardKey.KEY_Q)
        pieces = [
            e for e, team, _ in self.world.query(Entity, Team, Health)
            if team.name == Team.PLAYER and e != selected
        ]
        self.assertEqual(len(pieces), 2)
        self.assertEqual(self.world.get(manager.selected_swarm, SwarmBehaviorType),
                         SwarmBehaviorType.CHASE)
        other = next(e for e in pieces if e != manager.selected_swarm)
        self.assertEqual(self.world.get(other, PostHoldBehavior).behavior,
                         SwarmBehaviorType.CHASE)

    def test_movement_keys_switch_to_keyboard_until_new_order_or_deselect(self):
        swarms = []
        for _ in range(2):
            swarm = self.world.create_entity()
            self.world.add(swarm, Position(0, 0))
            self.world.add(swarm, Team(Team.PLAYER))
            self.world.add(swarm, Health())
            self.world.add(swarm, SwarmBehaviorType.CHASE)
            swarms.append(swarm)
        manager = SwarmManagementSystem()

        def run(pressed=None, down=None):
            with (
                patch.object(rl, "is_key_pressed", side_effect=lambda k: k == pressed),
                patch.object(rl, "is_key_down", side_effect=lambda k: k == down),
            ):
                manager.run(self.world, 1 / 60)

        def behavior():
            return self.world.get(swarms[0], SwarmBehaviorType)

        run()
        self.assertEqual(behavior(), SwarmBehaviorType.CHASE)
        run(down=rl.KeyboardKey.KEY_W)
        self.assertEqual(behavior(), SwarmBehaviorType.KEYBOARD_CONTROL)
        run()
        self.assertEqual(behavior(), SwarmBehaviorType.KEYBOARD_CONTROL)
        run(pressed=rl.KeyboardKey.KEY_THREE)
        self.assertEqual(behavior(), SwarmBehaviorType.HOLD)
        run(down=rl.KeyboardKey.KEY_LEFT)
        self.assertEqual(behavior(), SwarmBehaviorType.KEYBOARD_CONTROL)
        run(pressed=rl.KeyboardKey.KEY_TAB)
        self.assertEqual(behavior(), SwarmBehaviorType.HOLD)
        self.assertEqual(self.world.get(swarms[1], SwarmBehaviorType),
                         SwarmBehaviorType.CHASE)

    def test_uncontrolled_swarm_over_hive_does_not_open_menu(self):
        swarm = self.world.create_entity()
        self.world.add(swarm, Position(60, 0))
        self.world.add(swarm, Team(Team.PLAYER))
        self.world.add(swarm, Health(bugs=10))
        self.world.add(swarm, SwarmBehaviorType.IDLE)
        manager = HiveManagementSystem()

        with patch.object(rl, "get_mouse_position", return_value=rl.Vector2(0, 0)):
            manager.handle_input(self.world, 1 / 60)

        self.assertIsNone(manager.open_hive)

    def test_enemy_attack_reduces_hive_health_and_draws_meter(self):
        attacker = self.world.create_entity()
        self.world.add(attacker, Position(50, 0))
        self.world.add(attacker, Team(Team.AI))
        self.world.add(attacker, Health(bugs=100, mix={"biter": 1}))
        self.world.add(attacker, AttackTimers())
        BattleSystem().run(self.world, 0.5)

        self.assertEqual(self.hive_health.current, 480)

        with (
            patch.object(rl, "draw_circle"),
            patch.object(rl, "draw_ring"),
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
