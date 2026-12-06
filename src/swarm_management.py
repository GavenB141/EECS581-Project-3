'''
Name: swarm_management.py
Description: System for managing multiple player swarms
Author: Gaven Behrends
Created: 12.3.2026
Revised: 12.5.2026
Last update: Refinements to split/merge
'''
import copy
import math

import pyray as rl

from battle import Attack, FoodDrop, Health, Team
from common import TRAVERSABLE, Camera, CameraFollow, Position, Velocity
from swarm_behavior import HoldPoint, Movement, PostHoldBehavior, SwarmBehaviorType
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
            if (self.selected_swarm < 0):
                self.selected_swarm = e
            self.player_swarms.append(e)
        if (len(self.player_swarms) == 0):
            return
        if self.selected_swarm not in self.player_swarms:
            self._select_swarm(world, self.player_swarms[0])
        self._cycle_selection(world)
        if rl.is_key_pressed(rl.KeyboardKey.KEY_Q):
            self._split_swarm(world)
        self._select_behavior()
        self._click_select_swarm(world)

    def _select_behavior(self):
        if rl.is_key_pressed(rl.KeyboardKey.KEY_ONE):
            self.ordered_behavior = SwarmBehaviorType.IDLE
        elif rl.is_key_pressed(rl.KeyboardKey.KEY_TWO):
            self.ordered_behavior = SwarmBehaviorType.CHASE
        elif rl.is_key_pressed(rl.KeyboardKey.KEY_THREE):
            self.ordered_behavior = SwarmBehaviorType.HOLD
        elif rl.is_key_pressed(rl.KeyboardKey.KEY_FOUR):
            self.ordered_behavior = SwarmBehaviorType.GATHER

    def _click_select_swarm(self, world: World):
        if not rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_LEFT):
            return
        camera = next((c for (c,) in world.query(Camera)), None)
        clicked = rl.get_mouse_position()
        if isinstance(camera, Camera):
            clicked = rl.get_screen_to_world_2d(clicked, camera.camera)
        nearest_swarm: Entity | None = None
        nearest_dist = math.inf
        for id, position, health, team in world.query(Entity, Position, Health, Team):
            if team.name != Team.PLAYER:
                continue
            dist = math.hypot(position.x - clicked.x, position.y - clicked.y)
            if dist < swarm_radius(health.bugs) and dist < nearest_dist:
                nearest_swarm = id
                nearest_dist = dist
        if nearest_swarm is not None:
            self._select_swarm(world, nearest_swarm)
            
    def _cycle_selection(self, world: World):
        """Switch to the next swarm when tab is pressed"""
        if (rl.is_key_pressed(rl.KeyboardKey.KEY_TAB)):
            index = self.player_swarms.index(self.selected_swarm)
            if rl.is_key_down(rl.KeyboardKey.KEY_LEFT_SHIFT):
                index -= 1
            else:
                index += 1
            swarm = self.player_swarms[index % len(self.player_swarms)]
            self._select_swarm(world, swarm)

    def _split_swarm(self, world: World):
        swarm = self.selected_swarm
        h = world.get(swarm, Health)
        assert isinstance(h, Health)
        # Biggest kinds first
        kinds = sorted(
            (k for k, n in h.counts.items() if n > 0),
            key=lambda k: h.counts[k], reverse = True
        )
        if len(kinds) < 2:
            return

        # Get components
        pos = world.get(swarm, Position)
        team = world.get(swarm, Team)
        movement = world.get(swarm, Movement)
        attack = world.get(swarm, Attack)
        parts = world.get(swarm, SwarmParticles)
        drop = world.get(swarm, FoodDrop)
        assert isinstance(pos, Position) and isinstance(team, Team)
        assert isinstance(movement, Movement) and isinstance(attack, Attack)

        held_food = 0
        if isinstance(drop, FoodDrop):
            held_food = drop.amount

        total = h.bugs
        ring = 100 + swarm_radius(total)

        for i, kind in enumerate(kinds):
            n = h.counts[kind]
            angle = 2 * math.pi * (i - 1) / (len(kinds) - 1)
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
            world.add(sub_swarm, Movement(movement.speed))
            food_share = held_food // len(kinds)
            if i == 0:
                food_share += held_food % len(kinds)
            world.add(sub_swarm, FoodDrop(food_share))
            new_health = Health(bugs=n, mix={kind: 1})
            new_health.state = h.state
            new_health.tick_timer = h.tick_timer
            new_health.dot_damage = h.dot_damage
            world.add(sub_swarm, new_health)
            world.add(sub_swarm, copy.copy(attack))
            if isinstance(parts, SwarmParticles):
                mask = parts.kind == TYPE_INDEX[kind]
                world.add(sub_swarm, SwarmParticles.from_dots(parts.pos[mask], parts.kind[mask]))
            if i == 0:
                world.add(sub_swarm, self.ordered_behavior)
                self._select_swarm(world, sub_swarm)
            else:
                world.add(sub_swarm, SwarmBehaviorType.HOLD)
                if self.ordered_behavior != SwarmBehaviorType.IDLE:
                    world.add(sub_swarm, PostHoldBehavior(self.ordered_behavior))
                world.add(sub_swarm, HoldPoint(spot_x, spot_y))
                
        world.delete_entity(swarm)
    
    def _select_swarm(self, world: World, swarm: Entity):
        if self.selected_swarm in self.player_swarms:
            world.add(self.selected_swarm, self.ordered_behavior) # Overrides
        self.selected_swarm = swarm
        current = world.get(self.selected_swarm, SwarmBehaviorType)
        self.ordered_behavior = current if isinstance(current, SwarmBehaviorType) else SwarmBehaviorType.IDLE
        world.add(self.selected_swarm, SwarmBehaviorType.KEYBOARD_CONTROL)
        world.add(self.selected_swarm, CameraFollow())

    def draw(self, world: World):
        """Draw HUD with player swarm info"""
        rl.draw_rectangle(0, 0, rl.get_screen_width(), 40, rl.BLACK)
        draw_x = 5
        # Draw behavior tabs
        for behavior in SwarmBehaviorType:
            if behavior == SwarmBehaviorType.KEYBOARD_CONTROL:
                continue
            text = "[" + str(behavior.value) + "] " + behavior.name
            width = rl.measure_text(text, 20) + 20
            if behavior == self.ordered_behavior:
                text_color = rl.BLACK
                BEHAVIOR_COLORS = {
                    SwarmBehaviorType.IDLE: rl.LIGHTGRAY,
                    SwarmBehaviorType.CHASE: rl.ORANGE,
                    SwarmBehaviorType.HOLD: rl.YELLOW,
                    SwarmBehaviorType.GATHER: rl.GREEN
                }
                rl.draw_rectangle(draw_x, 0, width, 40, BEHAVIOR_COLORS[behavior])
            else:
                text_color = rl.WHITE
            rl.draw_text(text, draw_x + 10, 10, 20, text_color)
            draw_x += width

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
        

def spawn_swarm(world: World, x, y, team, speed=200,
                attack=None, behavior=SwarmBehaviorType.IDLE):
    entity = world.create_entity()
    world.add(entity, Position(x, y))
    world.add(entity, Velocity())
    world.add(entity, Team(team))
    world.add(entity, Movement(speed))
    world.add(entity, Health())
    world.add(entity, Attack() if attack is None else attack)
    world.add(entity, behavior)
    # only enemies give food when they die
    if team == Team.AI:
        world.add(entity, FoodDrop(5))
    return entity
