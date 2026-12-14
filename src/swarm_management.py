'''
Name: swarm_management.py
Description: System for managing multiple player swarms
Author: Gaven Behrends
Created: 12.3.2026
Revised: 12.8.2026
Last update: Control changes
'''
import math

import numpy as np
import pyray as rl

from battle import FORMATIONS, AttackTimers, FoodDrop, Health, HiveHealth, Team
from common import TRAVERSABLE, CameraFollow, Position, Velocity
from food import CarryingFood
from hive import Hive
from swarm_behavior import (
    HoldPoint,
    PostHoldBehavior,
    SwarmBehaviorType,
    movement_key_down,
)
from swarm_renderer import TYPE_INDEX, SwarmParticles, swarm_radius
from world import Entity, System, World


class SwarmManagementSystem(System):
    def __init__(self):
        # This is the behavior the selected swarm should return to when deselected
        self.ordered_behavior: SwarmBehaviorType = SwarmBehaviorType.IDLE
        # The currently selected swarm
        self.selected_swarm: Entity = Entity(-1)
        # A list of player swarm entities rebuilt each run
        self.player_swarms: list[Entity] = []
        
    def run(self, world: World, dt: float):
        self.player_swarms = []
        for (e, team, _) in world.query(Entity, Team, Health):
            if (team.name != Team.PLAYER):
                continue
            self.player_swarms.append(e)
        if (len(self.player_swarms) == 0):
            self.selected_swarm = Entity(-1)
            hives = self._player_hives(world)
            if hives and not any(world.get(e, CameraFollow) for e in hives):
                world.add(hives[0], CameraFollow())
            self._cycle_hives(world, hives)
            return
        if self.selected_swarm not in self.player_swarms:
            followed = next(
                (e for e in self.player_swarms if world.get(e, CameraFollow)),
                self.player_swarms[0]
            )
            self._select_swarm(world, followed)
        self._cycle_swarms(world)
        if rl.is_key_pressed(rl.KeyboardKey.KEY_Q):
            self._split_swarm(world)
        self._select_behavior(world)
        if movement_key_down():
            world.add(self.selected_swarm, SwarmBehaviorType.KEYBOARD_CONTROL)

        if rl.is_key_pressed(rl.KeyboardKey.KEY_F):
            self._cycle_formation(world)
    def _cycle_formation(self, world):
        """Cycle through available swarm formations."""
        health = world.get(self.selected_swarm, Health)

        if not isinstance(health, Health):
            return

        formations = list(FORMATIONS)
        index = formations.index(health.formation)

        health.formation = formations[
            (index + 1) % len(formations)
        ]
    def _player_hives(self, world):
        return [
            e for e, team, _, hp in world.query(Entity, Team, Hive, HiveHealth)
            if team.name == Team.PLAYER and hp.current > 0
        ]

    def _select_behavior(self, world: World):
        keys = {
            rl.KeyboardKey.KEY_ONE: SwarmBehaviorType.IDLE,
            rl.KeyboardKey.KEY_TWO: SwarmBehaviorType.CHASE,
            rl.KeyboardKey.KEY_THREE: SwarmBehaviorType.HOLD,
            rl.KeyboardKey.KEY_FOUR: SwarmBehaviorType.GATHER,
            rl.KeyboardKey.KEY_FIVE: SwarmBehaviorType.GROW,
        }
        for key, behavior in keys.items():
            if rl.is_key_pressed(key):
                self.ordered_behavior = behavior
                if behavior == SwarmBehaviorType.HOLD:
                    world.remove(self.selected_swarm, HoldPoint)
                world.add(self.selected_swarm, behavior)
                return

    def _cycle_swarms(self, world: World):
        if rl.is_key_pressed(rl.KeyboardKey.KEY_TAB):
            index = self.player_swarms.index(self.selected_swarm)
            if rl.is_key_down(rl.KeyboardKey.KEY_LEFT_SHIFT):
                index -= 1
            else:
                index += 1
            swarm = self.player_swarms[index % len(self.player_swarms)]
            self._select_swarm(world, swarm)

    def _cycle_hives(self, world: World, hives: list):
        """Switch to the next hive when tab is pressed, run when no player swarms"""
        if rl.is_key_pressed(rl.KeyboardKey.KEY_TAB):
            index = -1
            for i in range(len(hives)):
                if world.get(hives[i], CameraFollow):
                    index = i
                    break
            if index < 0:
                return
            if rl.is_key_down(rl.KeyboardKey.KEY_LEFT_SHIFT):
                index -= 1
            else:
                index += 1
            world.add(hives[index % len(hives)], CameraFollow())
           
    def _split_swarm(self, world: World):
        swarm = self.selected_swarm
        h = world.get(swarm, Health)
        assert isinstance(h, Health)
        # Biggest kinds first
        kinds = sorted(
            (k for k, n in h.counts.items() if n > 0),
            key=lambda k: h.counts[k], reverse = True
        )

        # New swarm makeups
        if len(kinds) >= 2:
            groups = [{k: h.counts[k]} for k in kinds]
        elif kinds and h.counts[kinds[0]] >= 2:
            # Homogenous swarms just split in half
            k = kinds[0]
            n = h.counts[k]
            groups = [{k: n - n // 2}, {k: n // 2}]
        else:
            return

        # Get components
        pos = world.get(swarm, Position)
        team = world.get(swarm, Team)
        parts = world.get(swarm, SwarmParticles)
        drop = world.get(swarm, FoodDrop)
        assert isinstance(pos, Position) and isinstance(team, Team)

        held_food = 0
        if isinstance(drop, FoodDrop):
            held_food = drop.amount

        carrying = world.get(swarm, CarryingFood)
        if isinstance(carrying, CarryingFood):
            world.delete_entity(carrying.food_entity)

        post_hold = world.get(swarm, PostHoldBehavior)
        if isinstance(post_hold, PostHoldBehavior):
            parent_behavior = post_hold.behavior
        else:
            parent_behavior = (world.get(swarm, SwarmBehaviorType)
                               or self.ordered_behavior)

        total = h.bugs
        ring = 100 + swarm_radius(total)

        if isinstance(parts, SwarmParticles):
            if len(kinds) >= 2:
                picks = [parts.kind == TYPE_INDEX[k] for k in kinds]
            else:
                picks = np.array_split(np.arange(len(parts.kind)), 2)

        for i, group in enumerate(groups):
            n = sum(group.values())
            angle = 2 * math.pi * (i - 1) / (len(groups) - 1)
            spot_x = pos.x + ring * math.cos(angle) if i > 0 else pos.x
            spot_y = pos.y + ring * math.sin(angle) if i > 0 else pos.y
            left, top, right, bottom = TRAVERSABLE
            spot_x = min(right, max(left, spot_x))
            spot_y = min(bottom, max(top, spot_y))

            # Create new swarm
            sub_swarm = world.create_entity()
            world.add(sub_swarm, Position(pos.x, pos.y))
            world.add(sub_swarm, Velocity())
            world.add(sub_swarm, Team(team.name))
            food_share = held_food // len(groups)
            if i == 0:
                food_share += held_food % len(groups)
            world.add(sub_swarm, FoodDrop(food_share))
            new_health = Health(bugs=n, mix=group)
            new_health.state = h.state
            new_health.tick_timer = h.tick_timer
            new_health.dot_damage = h.dot_damage
            new_health.formation = h.formation
            world.add(sub_swarm, new_health)
            world.add(sub_swarm, AttackTimers())
            if isinstance(parts, SwarmParticles):
                mask = picks[i]
                world.add(sub_swarm, SwarmParticles.from_dots(parts.pos[mask], parts.kind[mask]))
            if i == 0:
                world.add(sub_swarm, parent_behavior)
                self._select_swarm(world, sub_swarm)
            else:
                world.add(sub_swarm, SwarmBehaviorType.HOLD)
                world.add(sub_swarm, PostHoldBehavior(self.ordered_behavior))
                world.add(sub_swarm, HoldPoint(spot_x, spot_y))

        world.delete_entity(swarm)
    
    def _select_swarm(self, world: World, swarm: Entity):
        # A deselected swarm leaves keyboard control for its ordered behavior
        if (
            self.selected_swarm in self.player_swarms
            and world.get(self.selected_swarm, SwarmBehaviorType)
            == SwarmBehaviorType.KEYBOARD_CONTROL
        ):
            world.add(self.selected_swarm, self.ordered_behavior)
        self.selected_swarm = swarm
        current = world.get(self.selected_swarm, SwarmBehaviorType)
        if not isinstance(current, SwarmBehaviorType):
            current = SwarmBehaviorType.IDLE
            world.add(self.selected_swarm, current)
        # Swarms walking to a split point keep the order they will switch to
        post_hold = world.get(self.selected_swarm, PostHoldBehavior)
        if isinstance(post_hold, PostHoldBehavior):
            self.ordered_behavior = post_hold.behavior
        # Keyboard swarms keep the old order to return to
        elif current != SwarmBehaviorType.KEYBOARD_CONTROL:
            self.ordered_behavior = current
        world.add(self.selected_swarm, CameraFollow())

    def draw(self, world: World):
        """Draw HUD with player swarm info"""
        rl.draw_rectangle(0, 0, rl.get_screen_width(), 40, rl.BLACK)
        
        # Measure behavior tabs
        total_width = 0
        widths = []
        text = []
        for behavior in SwarmBehaviorType:
            if behavior == SwarmBehaviorType.KEYBOARD_CONTROL:
                continue
            text.append("[" + str(behavior.value) + "] " + behavior.name)
            widths.append(rl.measure_text(text[-1], 20) + 20)
            total_width += widths[-1]

        # Draw behavior tabs
        draw_x = rl.get_screen_width() // 2 - total_width // 2
        draw_y = rl.get_screen_height() - 40
        rl.draw_rectangle(draw_x, draw_y, total_width, 40, rl.BLACK)
        i = 0
        for behavior in SwarmBehaviorType:
            if behavior == SwarmBehaviorType.KEYBOARD_CONTROL:
                continue
            if behavior == self.ordered_behavior:
                text_color = rl.BLACK
                BEHAVIOR_COLORS = {
                    SwarmBehaviorType.IDLE: rl.LIGHTGRAY,
                    SwarmBehaviorType.CHASE: rl.ORANGE,
                    SwarmBehaviorType.HOLD: rl.YELLOW,
                    SwarmBehaviorType.GATHER: rl.GREEN,
                    SwarmBehaviorType.GROW: rl.PURPLE
                }
                rl.draw_rectangle(draw_x, draw_y, widths[i], 40, BEHAVIOR_COLORS[behavior])
            else:
                text_color = rl.WHITE
            rl.draw_text(text[i], draw_x + 10, draw_y + 10, 20, text_color)
            draw_x += widths[i]
            i += 1

        # Control indicators
        CONTROLS = [
            "[E] Pause",
            "[Q] Split",
            "[Tab] Switch",
            "[WASD] Move"
        ]
        draw_x = rl.get_screen_width() - 5
        for control in CONTROLS:
            draw_x -= 10 + rl.measure_text_ex(rl.get_font_default(),
                                              control, 17, 1).x
            rl.draw_text_ex(rl.get_font_default(), control,
                            rl.Vector2(draw_x + 5, 10), 17, 1, rl.WHITE)

        health = world.get(self.selected_swarm, Health)
        if isinstance(health, Health):
            text = f"[F] Formation: {health.formation}"

            rl.draw_text(
                text,
                15,
                10,
                20,
                rl.WHITE
            )
        

def spawn_swarm(world: World, x, y, team,
                behavior=SwarmBehaviorType.IDLE, mix=None, bugs=100):
    entity = world.create_entity()
    world.add(entity, Position(x, y))
    world.add(entity, Velocity())
    world.add(entity, Team(team))
    world.add(entity, Health(bugs=bugs, mix=mix))
    world.add(entity, AttackTimers())
    world.add(entity, behavior)
    # only enemies give food when they die
    if team == Team.AI:
        world.add(entity, FoodDrop(5))
    return entity
