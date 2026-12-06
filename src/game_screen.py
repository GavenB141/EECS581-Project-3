'''
Name: game_screen.py
Description: Main gameplay loop. The GameScreen class in this file is a
    consolidation of the earlier GameScreen (written by Jocelyn Miller)
    and BattleGameScreen (written by Cooper Fish)
Authors: Gaven Behrends, Sakthi
Created: 10.27.2026
Revised: 12.5.2026
Last update: Add ProjectileRenderSystem
'''
import math
import random

import pyray as rl

from battle import (
    NORMAL,
    Attack,
    BattleSystem,
    FoodDrop,
    Health,
    HiveHealth,
    Team,
)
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
from food import FoodSystem, wallet
from hive import Hive, HiveManagementSystem, HiveRenderSystem, HiveSystem
from projectile_renderer import ProjectileRenderSystem
from stack_screen import Button, GameOverScreen, PauseScreen, Screen
from swarm_behavior import SwarmBehaviorSystem, SwarmBehaviorType
from swarm_management import SwarmManagementSystem, spawn_swarm
from swarm_renderer import SwarmRenderSystem, draw_swarm_hud
from upgrade_tree import get_upgrade_tree
from world import Entity, System, World


HIVE_CAPTURE_FOOD_REWARD = 25
HIVE_RESPAWN_MIN_DISTANCE = Hive.RADIUS * 4


class PlayerMovementInput:
    def __init__(self):
        self.player_direction = (0, 0)


class GameScreen(Screen):
    def __init__(self, screen_stack):
        super().__init__(screen_stack)

        # Add pause button to the screen's menu
        pause_btn = Button(
            "||",
            lambda: screen_stack.push(PauseScreen(screen_stack)),
            16, 140, 50, 40
        )
        self.buttons = [pause_btn]

        self._build_world()

    def _build_world(self):
        # Build world
        self.arena = ARENA
        self.round = 1
        self.enemy_swarm_count = 1
        self.round_heal_percent = get_upgrade_tree().round_heal_percent()
        self.result = None
        self.movement = PlayerMovementInput()
        self.food_starting_balance = wallet.collected_food + wallet.stored_food
        wallet.start_run()
        self.world = World()
        
        self.world.register_system(CameraSetupSystem())
        self.world.register_system(ArenaSystem(ARENA))
        self.world.register_system(HiveRenderSystem())
        # SwarmBehaviorSystem determines how the swarms are going to move
        self.world.register_system(SwarmBehaviorSystem())
        # Move everything next so battle/food logic uses updated positions
        self.world.register_system(MovementSystem(TRAVERSABLE))
        projectiles = ProjectileRenderSystem()
        self.battle_system = BattleSystem(projectiles)
        self.world.register_system(self.battle_system)
        self.world.register_system(FoodSystem(TRAVERSABLE))
        # Hive banks carried food; draws under the swarms
        self.world.register_system(HiveSystem(wallet))
        # Finally draw the swarms
        self.world.register_system(SwarmRenderSystem(rl.get_screen_width(),
                                                     rl.get_screen_height()))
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
        self._generate_hive_stock()
        # Spawn initial bugs
        main_swarm = spawn_swarm(
            self.world,
            ARENA.x + ARENA.width / 4,
            ARENA.y + 10,
            Team.PLAYER,
            200,
            behavior = SwarmBehaviorType.KEYBOARD_CONTROL
        )
        self.world.add(main_swarm, Attack())
        self.world.add(main_swarm, CameraFollow())
        self._spawn_enemy(center_y)
                
    def _spawn_enemy(self, y):
        enemy = spawn_swarm(
            self.world,
            ARENA.x + ARENA.width * 3 / 4,
            y,
            Team.AI,
            100,
            SwarmBehaviorType.CHASE
        )
        self.world.add(enemy, Attack())

    def _start_next_round(self):
        """Add 1-2 enemy swarms and place the new wave around the arena."""
        additional_enemies = random.randint(1, 2)
        self.enemy_swarm_count += additional_enemies
        self._heal_player_for_round()
        center_y = ARENA.y + ARENA.height / 2

        for index in range(additional_enemies):
            offset_index = index - (additional_enemies - 1) / 2
            y = center_y + offset_index * 90
            top = ARENA.y + 80
            bottom = ARENA.y + ARENA.height - 28
            y = min(bottom, max(top, y))
            self._spawn_enemy(y)

    def _spawn_hive(self, x, y, team):
        entity = self.world.create_entity()
        self.world.add(entity, Position(x, y))
        self.world.add(entity, Team(team))
        self.world.add(entity, Hive())
        self.world.add(entity, HiveHealth())

    def _generate_hive_stock(self):
        growth = get_upgrade_tree().hive_growth
        growth_level = growth.level if growth is not None else 0
        for team, hive, health in self.world.query(Team, Hive, HiveHealth):
            if team.name == Team.PLAYER and health.current > 0:
                hive.generate(self.round, growth_level)

    def _capture_destroyed_enemy_hives(self):
        destroyed_hives = [
            (entity, team)
            for entity, _, team, _, health in self.world.query(
                Entity, Position, Team, Hive, HiveHealth
            )
            if team.name == Team.AI and health.current <= 0
        ]
        if not destroyed_hives:
            return

        growth = get_upgrade_tree().hive_growth
        growth_level = growth.level if growth is not None else 0
        for entity, team in destroyed_hives:
            enemy_position = self._random_enemy_hive_position()
            team.name = Team.PLAYER

            captured_hive = Hive()
            captured_hive.generate(self.round, growth_level)
            self.world.add(entity, captured_hive)
            self.world.add(entity, HiveHealth())
            wallet.add(HIVE_CAPTURE_FOOD_REWARD)
            self._spawn_hive(enemy_position[0], enemy_position[1], Team.AI)

    def _random_enemy_hive_position(self):
        left = self.arena.x + Hive.RADIUS + 16
        right = self.arena.x + self.arena.width - Hive.RADIUS - 16
        top = self.arena.y + Hive.RADIUS + 16
        bottom = self.arena.y + self.arena.height - Hive.RADIUS - 16
        existing_hives = [
            position
            for position, _, _, _ in self.world.query(
                Position, Team, Hive, HiveHealth
            )
        ]

        for _ in range(100):
            x = random.uniform(left, right)
            y = random.uniform(top, bottom)
            if all(
                math.hypot(x - hive.x, y - hive.y)
                >= HIVE_RESPAWN_MIN_DISTANCE
                for hive in existing_hives
            ):
                return x, y

        raise RuntimeError("Could not find a separated location for an enemy hive")

    def _heal_player_for_round(self):
        heal_percent = get_upgrade_tree().round_heal_percent()
        self.round_heal_percent = heal_percent
        for team, health in self.world.query(Team, Health):
            if team.name == Team.PLAYER:
                heal_amount = round(health.max_hp * heal_percent / 100)
                health.bugs = min(health.max_hp, health.bugs + heal_amount)
                health.state = NORMAL

    def handle_input(self):
        # Screen-level inputs (in-game controls are handled in ECS)
        super().handle_input()
        dx = int(
            rl.is_key_down(rl.KeyboardKey.KEY_D)
            or rl.is_key_down(rl.KeyboardKey.KEY_RIGHT)
        ) - int(
            rl.is_key_down(rl.KeyboardKey.KEY_A)
            or rl.is_key_down(rl.KeyboardKey.KEY_LEFT)
        )
        dy = int(
            rl.is_key_down(rl.KeyboardKey.KEY_S)
            or rl.is_key_down(rl.KeyboardKey.KEY_DOWN)
        ) - int(
            rl.is_key_down(rl.KeyboardKey.KEY_W)
            or rl.is_key_down(rl.KeyboardKey.KEY_UP)
        )
        self.movement.player_direction = (dx, dy)
        if self.result is not None:
            if rl.is_key_pressed(rl.KeyboardKey.KEY_R):
                self._build_world() # Reset
            return
        if rl.is_key_pressed(rl.KeyboardKey.KEY_E):
            self.movement.player_direction = (0, 0)
            self.screen_stack.push(PauseScreen(self.screen_stack))

    def update(self):
        if self.result is not None:
            return

        dt = rl.get_frame_time()
        self.hive_management.handle_input(self.world, dt)
        if self.hive_management.open_hive is not None:
            return

        self.world.update(dt)
        self._capture_destroyed_enemy_hives()
        teams = {
            team.name
            for team, _ in self.world.query(Team, Health)
        }
        if Team.PLAYER not in teams:
            self._end("Game over")
        elif Team.AI not in teams:
            self.round += 1
            self._start_next_round()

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

        rl.draw_text(
            f"Round: {self.round}",
            16, 60, 20, rl.YELLOW,
        )

        rl.draw_text(
            f"Collected Food: {wallet.collected_food}",
            16, 86, 20, rl.YELLOW,
        )

        # Carried food amount is now represented by FoodDrop on the controlled swarm
        carried = 0
        for behavior, food_drop in self.world.query(SwarmBehaviorType, FoodDrop):
            if behavior == SwarmBehaviorType.KEYBOARD_CONTROL:
                carried = food_drop.amount
                break

        rl.draw_text(
            f"Carried: {carried}",
            16, 112, 20, rl.YELLOW,
        )
        rl.draw_text(
            f"Stored Food: {wallet.stored_food}",
            16, 138, 20, rl.GOLD,
        )

         # Display the selected difficulty during gameplay.
        difficulty_text = f"Difficulty: {difficulty_settings.mode}"
        rl.draw_text(
            difficulty_text,
            rl.get_screen_width() - rl.measure_text(difficulty_text, 20) - 16,
            60,
            20,
            rl.WHITE
        )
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
