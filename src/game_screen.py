'''
Name: game_screen.py
Description: Main gameplay loop. The GameScreen class in this file is a
    consolidation of the earlier GameScreen (written by Jocelyn Miller)
    and BattleGameScreen (written by Cooper Fish)
Authors: Gaven Behrends, Sakthi
Created: 10.27.2026
Revised: 12.6.2026
Last update: Hive-based progression and toggle stats window
'''
import math
import random

import pyray as rl

from battle import (
    FREEZE_SLOW,
    NORMAL,
    BattleSystem,
    Health,
    HiveHealth,
    Team,
    hive_max_hp,
)
from bug_stats import FIRE, ICE, POISON
from common import (
    ARENA,
    TRAVERSABLE,
    Camera,
    CameraFinishSystem,
    CameraFollow,
    CameraSetupSystem,
    MovementSystem,
    Position,
    view_rect,
)
from difficulty import difficulty_settings
from enemy_colonies import TERRITORY, ColonySystem
from food import FoodSystem, carried_food, wallet
from hive import (
    BUG_TYPES,
    Hive,
    HiveManagementSystem,
    HiveRenderSystem,
    HiveSystem,
    hive_gen_rate,
)
from options import display_settings
from projectile_renderer import ProjectileRenderSystem
from stack_screen import Button, GameOverScreen, PauseScreen, Screen
from swarm_behavior import SwarmBehaviorSystem, SwarmBehaviorType
from swarm_management import SwarmManagementSystem, spawn_swarm
from swarm_renderer import SwarmRenderSystem, draw_swarm_hud
from upgrade_tree import HEALTH_REGENERATION_PER_LEVEL, get_upgrade_tree
from world import Entity, System, World

HIVE_CAPTURE_FOOD_REWARD = 25
HIVE_RESPAWN_MIN_DISTANCE = Hive.RADIUS * 4
ENEMY_SPAWN_OFFSET = 64
HUD_TEXT_MARGIN = 16
HUD_MODE_Y = 60
HUD_COUNTER_Y = (86, 112, 138)
HUD_FONT_SIZE = 20
HUD_PAUSE_GAP = 8
HUD_PAUSE_Y = HUD_COUNTER_Y[-1] + HUD_FONT_SIZE + HUD_PAUSE_GAP
HUD_PAUSE_BUTTON_WIDTH = 50
HUD_PAUSE_BUTTON_HEIGHT = 40


class GameScreen(Screen):
    def __init__(self, screen_stack):
        super().__init__(screen_stack)

        # Add pause button to the screen's menu
        pause_btn = Button(
            "||",
            lambda: screen_stack.push(PauseScreen(screen_stack)),
            800 - HUD_TEXT_MARGIN - HUD_PAUSE_BUTTON_WIDTH,
            HUD_PAUSE_Y,
            HUD_PAUSE_BUTTON_WIDTH,
            HUD_PAUSE_BUTTON_HEIGHT,
        )
        self.pause_button = pause_btn
        self.buttons = [pause_btn]
        self.show_stats = True

        self._build_world()

    def _update_pause_button_layout(self):
        scale_y = rl.get_screen_height() / 600
        self.pause_button.base_y = HUD_PAUSE_Y / scale_y

    def _player_stats_lines(self):
        selected_health = next(
            (
                health
                for team, health, _ in self.world.query(
                    Team, Health, CameraFollow
                )
                if team.name == Team.PLAYER
            ),
            None,
        )
        if selected_health is None:
            selected_health = next(
                (
                    health
                    for team, health in self.world.query(Team, Health)
                    if team.name == Team.PLAYER
                ),
                None,
            )
        if selected_health is None:
            return ["Player Stats", "No active player swarm"]

        tree = get_upgrade_tree()
        damage_types = (
            ("biter", "Biter"),
            ("burner", "Burner"),
            ("chiller", "Chiller"),
            ("spitter", "Spitter"),
        )
        lines = ["Player Stats | [T] to toggle"]
        if rl.is_key_pressed(rl.KeyboardKey.KEY_T):
            self.show_stats = not self.show_stats
        if not self.show_stats:
            return lines

        lines.extend(
            (
                f"{name} damage: "
                f"{self.battle_system.get_attack_damage(selected_health, kind)} "
                "per attack"
            )
            for kind, name in damage_types
            if kind in selected_health.counts and selected_health.counts[kind] > 0
        )

        burn_damage, burn_duration = self.battle_system.get_effect_stats(FIRE)
        _, freeze_duration = self.battle_system.get_effect_stats(ICE)
        poison_damage, poison_duration = self.battle_system.get_effect_stats(
            POISON
        )

        if ("burner" in selected_health.counts and
                selected_health.counts["burner"] > 0):
            lines.append(f"Burn: {burn_damage} damage/s for {burn_duration:g}s")
        if ("chiller" in selected_health.counts and
                selected_health.counts["chiller"] > 0):
            lines.append(f"Freeze: {(1 - FREEZE_SLOW) * 100:g}% attack slow "
                     f"for {freeze_duration:g}s")
        if ("spitter" in selected_health.counts and
                selected_health.counts["spitter"] > 0):
            lines.append(f"Poison: {poison_damage} damage/s "
                         f"for {poison_duration:g}s")
        lines.extend(
            (
                f"Swarm size: {selected_health.bugs}",
                ("Hive health regeneration: "
                f"{tree.health_regeneration.level * HEALTH_REGENERATION_PER_LEVEL:g}"
                "/s"),
                f"Hive round heal: {tree.round_heal_percent():g}% max health",
                f"Hive growth: +{hive_gen_rate(Team.PLAYER, self.round)} bugs/s",
            )
        )
        return lines

    def _draw_player_stats(self):
        if not display_settings.show_player_stats:
            return

        lines = self._player_stats_lines()
        panel = rl.Rectangle(8, 48, 360, 40 + 18 * (len(lines) - 1))
        rl.draw_rectangle_rec(panel, rl.Color(0, 0, 0, 190))
        rl.draw_text(lines[0], 16, 56, 18, rl.WHITE)
        for index, line in enumerate(lines[1:]):
            rl.draw_text(line, 16, 80 + index * 18, 14, rl.LIGHTGRAY)

    def _build_world(self):
        # Build world
        self.arena = ARENA
        self.round = 1
        self.result = None
        self.food_starting_balance = wallet.stored_food
        wallet.start_run()
        self.world = World()
        
        self.world.register_system(CameraSetupSystem())
        self.world.register_system(ArenaSystem(ARENA))
        self.world.register_system(HiveRenderSystem())
        # ColonySystem determines enemy behaviors
        self.world.register_system(ColonySystem())
        # SwarmBehaviorSystem determines how the swarms are going to move
        self.world.register_system(SwarmBehaviorSystem())
        # Move everything next so battle/food logic uses updated positions
        self.world.register_system(MovementSystem(TRAVERSABLE))
        projectiles = ProjectileRenderSystem()
        self.battle_system = BattleSystem(projectiles)
        self.world.register_system(self.battle_system)
        self.world.register_system(FoodSystem(TRAVERSABLE))
        # Hive banks carried food; draws under the swarms
        self.hive_system = HiveSystem(wallet, self.round)
        self.world.register_system(self.hive_system)
        # Finally draw the swarms
        self.world.register_system(SwarmRenderSystem(rl.get_screen_width(),
                                                     rl.get_screen_height(),
                                                     projectiles))
        self.world.register_system(projectiles)
        self.world.register_system(CameraFinishSystem())
        self.hive_management = HiveManagementSystem(wallet, self.screen_stack)
        self.world.register_system(self.hive_management)
        # SwarmManagementSystem draws UI so it goes after camera finishes
        self.world.register_system(SwarmManagementSystem())

        camera_e = self.world.create_entity()
        self.world.add(camera_e, Camera())
        center_y = ARENA.y + ARENA.height / 2
        self._spawn_hive(
            ARENA.x + ARENA.width / 4, center_y, Team.PLAYER
        )
        self._spawn_hive(
            ARENA.x + ARENA.width * 3 / 4, center_y, Team.AI
        )
        # Spawn initial bugs
        main_swarm = spawn_swarm(
            self.world,
            ARENA.x + ARENA.width / 4,
            ARENA.y + 10,
            Team.PLAYER,
            behavior = SwarmBehaviorType.KEYBOARD_CONTROL,
            mix={"biter": 15},
            bugs=15
        )
        self.world.add(main_swarm, CameraFollow())
                
    def _start_next_round(self, advance=1):
        """Set up the next round."""
        self.round += advance
        self.hive_system.round_number = self.round
        self._heal_player_for_round()

        allowed_types = min(len(BUG_TYPES), self.round // 2 + 1)

        # Choose how many enemy hives to spawn
        # Ratio of enemy/player hives
        HIVE_RATIO = {"Easy": 0.5, "Normal": 0.75, "Hard": 1.0}
        hives = [
            (team.name, hive.size)
            for team, hive, hp in self.world.query(Team, Hive, HiveHealth)
            if hp.current > 0
        ]
        player_hive_count = sum(s for n, s in hives if n == Team.PLAYER)
        enemy_hive_count = sum(s for n, s in hives if n == Team.AI)
        target = max(1, math.floor(0.5 + player_hive_count *
                                   HIVE_RATIO[difficulty_settings.mode]))
        # Spawn hives
        for _ in range(target - enemy_hive_count):
            kind = BUG_TYPES[random.randint(0, allowed_types - 1)]
            enemy_position = self._random_enemy_hive_position()
            self._spawn_hive(enemy_position[0], enemy_position[1], Team.AI, kind=kind)

    def _spawn_hive(self, x, y, team, kind="biter"):
        entity = self.world.create_entity()
        self.world.add(entity, Position(x, y))
        self.world.add(entity, Team(team))
        self.world.add(entity, Hive(kind=kind))
        self.world.add(entity, HiveHealth(500 + 150 * (self.round - 1)))

    def _capture_destroyed_hives(self):
        destroyed_hives = [
            (entity, team, hive)
            for entity, _, team, hive, health in self.world.query(
                Entity, Position, Team, Hive, HiveHealth
            )
            if health.current <= 0
        ]
        if not destroyed_hives:
            return

        for entity, team, hive in destroyed_hives:
            player_victory = team.name == Team.AI
            team.name = Team.PLAYER if player_victory else Team.AI

            # advance rounds when a hive is captured
            if player_victory:
                self.world.add(entity, Hive(radius=hive.radius, kinds=hive.kinds))
                self.world.add(entity,
                           HiveHealth((500 + 150 * (self.round - 1))
                                      * math.sqrt(hive.size)))
                wallet.bank(HIVE_CAPTURE_FOOD_REWARD * hive.size)
                self._start_next_round(hive.size)
            # enemies destroy hives (capturing makes small losses snowball)
            else:
                self.world.delete_entity(entity)

    def _random_enemy_hive_position(self):
        left = self.arena.x + Hive.RADIUS + 16
        right = self.arena.x + self.arena.width - Hive.RADIUS - 16
        top = self.arena.y + Hive.RADIUS + 16
        bottom = self.arena.y + self.arena.height - Hive.RADIUS - 16
        existing_hives = [
            (position, team)
            for position, team, _, _ in self.world.query(
                Position, Team, Hive, HiveHealth
            )
        ]

        for _ in range(100):
            x = random.uniform(left, right)
            y = random.uniform(top, bottom)
            if all(
                math.hypot(x - hive.x, y - hive.y)
                >= (HIVE_RESPAWN_MIN_DISTANCE if team.name == Team.AI
                    else TERRITORY * 1.5)
                for (hive, team) in existing_hives
            ):
                return x, y

        return x, y # Just return whatever, this should rarely happen and it's
                    # better to just let the map become more cramped when it does

    def _heal_player_for_round(self):
        heal_percent = get_upgrade_tree().round_heal_percent()
        for team, health in self.world.query(Team, HiveHealth):
            if team.name == Team.PLAYER and health.current > 0:
                cap = hive_max_hp(team.name, health)
                health.current = min(cap, health.current + round(cap * heal_percent / 100))
        for team, health in self.world.query(Team, Health):
            if team.name == Team.PLAYER:
                health.state = NORMAL

    def handle_input(self):
        # Screen-level inputs (in-game controls are handled in ECS)
        self._update_pause_button_layout()
        super().handle_input()
        if self.result is not None:
            if rl.is_key_pressed(rl.KeyboardKey.KEY_R):
                self._build_world() # Reset
            return
        if rl.is_key_pressed(rl.KeyboardKey.KEY_E):
            self.screen_stack.push(PauseScreen(self.screen_stack))

    def update(self):
        if self.result is not None:
            return

        dt = rl.get_frame_time()
        hive_menu_was_open = self.hive_management.open_hive is not None
        self.hive_management.handle_input(self.world, dt)
        if hive_menu_was_open or self.hive_management.open_hive is not None:
            return

        self.world.update(dt)
        self._capture_destroyed_hives()

        # Game over when no player hives exist
        alive = any(
            team.name == Team.PLAYER and hp.current > 0
            for team, _, hp in self.world.query(Team, Hive, HiveHealth)
        )
        if not alive:
            self._end("Game over")
       
    def _end(self, message):
        self.result = message
        rounds_survived = max(0, self.round - 1)
        food_collected = max(
            wallet.run_stored,
            wallet.stored_food - self.food_starting_balance,
        )
        self.screen_stack.push(
            GameOverScreen(
                self.screen_stack,
                message,
                self._build_world,
                rounds_survived,
                food_collected
            )
        )

    def _end_round(self, message):
        self._end(message)

    def render(self):
        if rl.is_window_ready():
            rl.clear_background(rl.BLACK)
        # rl.draw_rectangle_gradient_v(
        #     0, 0,
        #     rl.get_screen_width(),
        #     rl.get_screen_height(),
        #     rl.DARKGREEN,
        #     rl.BROWN
        # )

        if rl.is_window_ready():
            self.world.render()
        else:
            draw_swarm_hud(self.world)
            self.battle_system.draw(self.world)

        carried = carried_food(self.world)

        screen_width = rl.get_screen_width()
        scale_x = screen_width / 800
        margin = HUD_TEXT_MARGIN * scale_x

        # Display the selected difficulty during gameplay.
        difficulty_text = f"Difficulty: {difficulty_settings.mode}"
        difficulty_x = (
            screen_width
            - rl.measure_text(difficulty_text, HUD_FONT_SIZE)
            - margin
        )
        rl.draw_text(
            difficulty_text,
            int(difficulty_x),
            HUD_MODE_Y,
            HUD_FONT_SIZE,
            rl.WHITE,
        )
        counters = (
            (f"Round: {self.round}", HUD_COUNTER_Y[0], rl.YELLOW),
            (f"Carried: {carried}", HUD_COUNTER_Y[1], rl.YELLOW),
            (f"Stored Food: {wallet.stored_food}", HUD_COUNTER_Y[2], rl.GOLD),
        )
        for text, y, color in counters:
            x = screen_width - rl.measure_text(text, HUD_FONT_SIZE) - margin
            rl.draw_text(text, int(x), y, HUD_FONT_SIZE, color)

        self._draw_player_stats()
        self._update_pause_button_layout()
        super().render()

class ArenaSystem(System):
    GRID = 64

    def __init__(self, TRAVERSABLE: rl.Rectangle):
        self.TRAVERSABLE = TRAVERSABLE

    def draw(self, world):
        r = self.TRAVERSABLE
        v = view_rect(world)
        rl.draw_rectangle_rec(r, rl.DARKGRAY)
        # Draw grid
        left, right = max(v.x, r.x), min(v.x + v.width, r.x + r.width)
        top, bottom = max(v.y, r.y), min(v.y + v.height, r.y + r.height)
        x = left - (left - r.x) % self.GRID
        while x <= right:
            rl.draw_line(int(x), int(top), int(x), int(bottom), rl.LIGHTGRAY)
            x += self.GRID
        y = top - (top - r.y) % self.GRID
        while y <= bottom:
            rl.draw_line(int(left), int(y), int(right), int(y), rl.LIGHTGRAY)
            y += self.GRID
        rl.draw_rectangle_lines_ex(r, 4, rl.WHITE)
