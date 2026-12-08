import unittest
from unittest.mock import patch

import pyray as rl

from battle import (
    BattleSystem, FREEZING, Health, HiveHealth, ON_FIRE, POISONED, Team,
    hive_max_hp,
)
from bug_stats import BUG_STATS, FIRE, ICE, POISON, swarm_speed_multiplier
from common import Position
from difficulty import ENEMY_SPEEDS, difficulty_settings
from food import Wallet, wallet
from hive import Hive, HiveSystem
from stack_screen import Button, Stack, UpgradeScreen
from swarm_behavior import swarm_speed
from upgrade_tree import (
    HEALTH_REGENERATION_PER_LEVEL,
    SWARM_SPEED_INCREASE_PER_LEVEL,
    get_upgrade_tree,
)
from world import Entity, World


class UpgradeTreeTest(unittest.TestCase):
    def test_upgrade_prices_are_reduced_by_25_percent(self):
        tree = get_upgrade_tree()
        root = tree.root
        damage = root.children[0]
        fire_duration = tree.status_duration_upgrades["fire"]
        previous_root_level = root.level
        try:
            root.level = 0
            self.assertEqual(root.get_cost(), 8)
            self.assertEqual(damage.get_cost(), 11)
            self.assertEqual(fire_duration.get_cost(), 19)

            root.level = 1
            self.assertEqual(root.get_cost(), 9)
        finally:
            root.level = previous_root_level

    def test_upgrades_require_unlocked_purchased_predecessors(self):
        tree = get_upgrade_tree()
        damage = tree.root.children[0]
        attack_range = damage.children[0]
        swarm_speed = tree.root.children[1]
        max_health = tree.root.children[2]
        health_regeneration = tree.health_regeneration
        upgrades = (
            tree.root,
            damage,
            attack_range,
            swarm_speed,
            tree.hive_growth,
            max_health,
            health_regeneration,
            tree.round_recovery,
            *tree.damage_upgrades.values(),
            *tree.status_duration_upgrades.values(),
        )
        previous_levels = [upgrade.level for upgrade in upgrades]
        try:
            for upgrade in upgrades:
                upgrade.level = 0

            self.assertTrue(tree.root.is_unlocked())
            self.assertFalse(damage.is_unlocked())
            self.assertFalse(tree.hive_growth.is_unlocked())
            self.assertFalse(tree.hive_growth.can_purchase(1000))
            self.assertFalse(tree.round_recovery.is_unlocked())

            tree.root.level = 1
            self.assertTrue(damage.is_unlocked())
            self.assertTrue(swarm_speed.is_unlocked())
            self.assertFalse(tree.hive_growth.is_unlocked())
            self.assertFalse(tree.hive_growth.can_purchase(1000))
            self.assertFalse(tree.damage_upgrades["biter"].is_unlocked())
            self.assertFalse(tree.damage_upgrades["spitter"].is_unlocked())
            self.assertFalse(attack_range.is_unlocked())
            self.assertTrue(max_health.is_unlocked())
            self.assertFalse(health_regeneration.is_unlocked())
            self.assertFalse(tree.round_recovery.is_unlocked())

            swarm_speed.level = 1
            self.assertTrue(tree.hive_growth.is_unlocked())
            self.assertTrue(tree.hive_growth.can_purchase(1000))
            self.assertFalse(tree.damage_upgrades["biter"].is_unlocked())

            tree.hive_growth.level = 1
            self.assertTrue(tree.damage_upgrades["biter"].is_unlocked())
            tree.damage_upgrades["biter"].level = 1

            damage.level = 1
            self.assertTrue(attack_range.is_unlocked())
            for kind in ("burner", "chiller"):
                damage_upgrade = tree.damage_upgrades[kind]
                self.assertTrue(damage_upgrade.is_unlocked())
                damage_upgrade.level = 1
            self.assertTrue(tree.status_duration_upgrades["fire"].is_unlocked())
            self.assertTrue(tree.status_duration_upgrades["ice"].is_unlocked())
            self.assertFalse(tree.status_duration_upgrades["poison"].is_unlocked())

            max_health.level = 1
            self.assertTrue(health_regeneration.is_unlocked())
            self.assertFalse(tree.round_recovery.is_unlocked())
            health_regeneration.level = 1
            self.assertTrue(tree.round_recovery.is_unlocked())
            self.assertFalse(tree.damage_upgrades["spitter"].is_unlocked())
            tree.round_recovery.level = 1
            self.assertTrue(tree.damage_upgrades["spitter"].is_unlocked())
            tree.damage_upgrades["spitter"].level = 1
            self.assertTrue(tree.status_duration_upgrades["poison"].is_unlocked())
        finally:
            for upgrade, level in zip(upgrades, previous_levels):
                upgrade.level = level

    def test_damage_upgrades_increase_only_player_attacks(self):
        tree = get_upgrade_tree()
        root = tree.root
        damage = root.children[0]
        swarm_speed = root.children[1]
        max_health = root.children[2]
        health_regeneration = tree.health_regeneration
        upgrades = (
            root,
            damage,
            swarm_speed,
            tree.hive_growth,
            max_health,
            health_regeneration,
            tree.round_recovery,
            *tree.damage_upgrades.values(),
        )
        previous_levels = [upgrade.level for upgrade in upgrades]
        try:
            root.level = 1
            damage.level = 1
            swarm_speed.level = 1
            tree.hive_growth.level = 1
            max_health.level = 1
            health_regeneration.level = 1
            tree.round_recovery.level = 1
            for kind, damage_upgrade in tree.damage_upgrades.items():
                attacker = Health(bugs=100, mix={kind: 100})
                damage_upgrade.level = 0
                base_battle = BattleSystem()
                base_target = Health(bugs=100)
                base_battle._launch_attack(
                    Position(0, 0),
                    attacker,
                    kind,
                    False,
                    Position(100, 0),
                    base_target,
                )
                base_damage = (
                    100 - base_target.bugs
                    if BUG_STATS[kind].shot_speed <= 0
                    else sum(shot.damage for shot in base_battle.shots)
                )

                damage_upgrade.level = 1
                upgraded_battle = BattleSystem()
                upgraded_target = Health(bugs=100)
                upgraded_battle._launch_attack(
                    Position(0, 0),
                    attacker,
                    kind,
                    False,
                    Position(100, 0),
                    upgraded_target,
                )
                upgraded_damage = (
                    100 - upgraded_target.bugs
                    if BUG_STATS[kind].shot_speed <= 0
                    else sum(
                        shot.damage for shot in upgraded_battle.shots
                    )
                )
                self.assertGreater(upgraded_damage, base_damage, kind)

            biter_damage = tree.damage_upgrades["biter"]
            enemy_target = Health(bugs=100)
            with patch(
                "battle.difficulty_settings.scale_damage",
                side_effect=lambda damage_amount: damage_amount,
            ):
                BattleSystem()._launch_attack(
                    Position(0, 0),
                    Health(bugs=100, mix={"biter": 100}),
                    "biter",
                    True,
                    Position(100, 0),
                    enemy_target,
                )
            self.assertEqual(enemy_target.bugs, 80)
        finally:
            for upgrade, level in zip(upgrades, previous_levels):
                upgrade.level = level

    def test_duration_upgrades_extend_their_status_effects(self):
        tree = get_upgrade_tree()
        root = tree.root
        damage = root.children[0]
        swarm_speed = root.children[1]
        max_health = root.children[2]
        health_regeneration = tree.health_regeneration
        upgrades = (
            root,
            damage,
            swarm_speed,
            tree.hive_growth,
            max_health,
            health_regeneration,
            tree.round_recovery,
            *tree.damage_upgrades.values(),
            *tree.status_duration_upgrades.values(),
        )
        previous_levels = [upgrade.level for upgrade in upgrades]
        try:
            root.level = 1
            damage.level = 1
            swarm_speed.level = 1
            tree.hive_growth.level = 1
            max_health.level = 1
            health_regeneration.level = 1
            tree.round_recovery.level = 1
            battle = BattleSystem()
            effects = (
                ("burner", "fire", FIRE, ON_FIRE),
                ("chiller", "ice", ICE, FREEZING),
                ("spitter", "poison", POISON, POISONED),
            )
            for kind, effect_name, effect, expected_state in effects:
                tree.damage_upgrades[kind].level = (
                    2 if effect_name == "poison" else 1
                )
                tree.status_duration_upgrades[effect_name].level = 2
                target = Health(bugs=100)
                battle._hit(target, 1, effect)
                self.assertEqual(target.state, expected_state)
                self.assertEqual(target.status_time_left, 7.0)

                if effect_name == "fire":
                    self.assertEqual(target.dot_damage, 6)
                    battle._hit(target, 1, effect)
                    self.assertEqual(target.status_time_left, 7.0)
                elif effect_name == "poison":
                    self.assertEqual(target.dot_damage, 4)

            enemy_target = Health(bugs=100)
            battle._hit(enemy_target, 1, FIRE, is_enemy=True)
            self.assertEqual(enemy_target.status_time_left, 5.0)
        finally:
            for upgrade, level in zip(upgrades, previous_levels):
                upgrade.level = level

    def _add_hive(self, world, team_name, current):
        entity = world.create_entity()
        world.add(entity, Position(0, 0))
        world.add(entity, Team(team_name))
        world.add(entity, Hive())
        health = HiveHealth(500)
        health.current = current
        world.add(entity, health)
        return health

    def test_hive_regeneration_heals_living_player_hives(self):
        tree = get_upgrade_tree()
        previous = (tree.health_regeneration.level, tree.max_health.level)
        world = World()
        try:
            tree.health_regeneration.level = 1
            tree.max_health.level = 0
            player = self._add_hive(world, Team.PLAYER, 400)
            full = self._add_hive(world, Team.PLAYER, 500)
            enemy = self._add_hive(world, Team.AI, 400)
            dead = self._add_hive(world, Team.PLAYER, 0)

            HiveSystem(Wallet(), 1).run(world, 2.0)

            rate = HEALTH_REGENERATION_PER_LEVEL
            self.assertAlmostEqual(player.current, 400 + 2 * rate)
            self.assertEqual(full.current, 500)
            self.assertEqual(enemy.current, 400)
            self.assertEqual(dead.current, 0)  # left for capture
        finally:
            tree.health_regeneration.level, tree.max_health.level = previous

    def test_hive_health_upgrade_raises_player_cap_only(self):
        tree = get_upgrade_tree()
        previous = tree.max_health.level
        try:
            tree.max_health.level = 0
            base = HiveHealth(500)
            self.assertEqual(hive_max_hp(Team.PLAYER, base), 500)

            tree.max_health.level = 1
            self.assertGreater(hive_max_hp(Team.PLAYER, base), 500)
            self.assertEqual(hive_max_hp(Team.AI, base), 500)
        finally:
            tree.max_health.level = previous

    def test_swarms_never_regrow(self):
        tree = get_upgrade_tree()
        previous = tree.health_regeneration.level
        world = World()
        try:
            tree.health_regeneration.level = 5
            player = world.create_entity()
            player_health = Health(bugs=10)
            player_health.bugs = 9
            world.add(player, Team(Team.PLAYER))
            world.add(player, player_health)

            BattleSystem().run(world, 10.0)

            self.assertEqual(player_health.bugs, 9)
        finally:
            tree.health_regeneration.level = previous

    def test_upgrade_screen_renders_and_purchases_tree_nodes(self):
        tree = get_upgrade_tree()
        root = tree.root
        previous_root_level = root.level
        previous_food = wallet.stored_food
        try:
            root.level = 0
            wallet.stored_food = root.get_cost()
            screen = UpgradeScreen(Stack())

            with (
                patch.object(rl, "get_screen_width", return_value=800),
                patch.object(rl, "get_screen_height", return_value=600),
                patch.object(rl, "draw_rectangle_gradient_v"),
                patch.object(rl, "draw_rectangle_rec"),
                patch.object(rl, "draw_rectangle_lines_ex"),
                patch.object(rl, "draw_line"),
                patch.object(rl, "draw_text") as draw_text,
                patch.object(rl, "measure_text", return_value=100),
            ):
                screen.render()
                rendered_text = [
                    call.args[0] for call in draw_text.call_args_list
                ]
                for name in (
                    "Attack Speed",
                    "Attack Range",
                    "Burner Damage",
                    "Freeze Duration",
                    "Hive Regeneration",
                    "Hive Recovery",
                    "Hive Growth",
                ):
                    self.assertIn(name, rendered_text)

                with (
                    patch.object(Button, "is_clicked", return_value=False),
                    patch.object(
                        rl,
                        "get_mouse_position",
                        return_value=rl.Vector2(400, 310),
                    ),
                    patch.object(
                        rl, "is_mouse_button_pressed", return_value=True
                    ),
                ):
                    screen.handle_input()

            self.assertEqual(root.level, 1)
            self.assertEqual(wallet.stored_food, 0)
        finally:
            root.level = previous_root_level
            wallet.stored_food = previous_food


class SwarmSpeedTest(unittest.TestCase):
    def setUp(self):
        self.tree = get_upgrade_tree()
        self.previous_level = self.tree.swarm_speed.level
        self.previous_mode = difficulty_settings.mode
        self.health = Health(bugs=10, mix={"biter": 1})
        self.mix_multiplier = swarm_speed_multiplier(self.health.counts)

    def tearDown(self):
        self.tree.swarm_speed.level = self.previous_level
        difficulty_settings.set_mode(self.previous_mode)

    def test_speed_upgrade_applies_to_player_only(self):
        difficulty_settings.set_mode("Normal")
        self.tree.swarm_speed.level = 0
        player = swarm_speed(Team(Team.PLAYER), self.health)
        enemy = swarm_speed(Team(Team.AI), self.health)

        self.tree.swarm_speed.level = 1
        self.assertAlmostEqual(
            swarm_speed(Team(Team.PLAYER), self.health),
            player * (1 + SWARM_SPEED_INCREASE_PER_LEVEL),
        )
        self.assertEqual(swarm_speed(Team(Team.AI), self.health), enemy)

    def test_enemy_speed_follows_difficulty(self):
        for mode, base in ENEMY_SPEEDS.items():
            difficulty_settings.set_mode(mode)
            self.assertAlmostEqual(
                swarm_speed(Team(Team.AI), self.health),
                base * self.mix_multiplier,
            )
