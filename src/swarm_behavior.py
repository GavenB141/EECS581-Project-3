'''
Name: swarm_behavior.py
Description: Components and systems for resolving swarm interactions.
Author: Anthony Tran, Gaven Behrends
Created: 11.10.2026
Revised: 12.2.2026
Last update: Idle swarm merging behavior
'''

import math
import pyray as rl
import numpy as np
from enum import Enum
from battle import Attack, Team, Health
from common import Position, Velocity
from world import System, World, Entity
from swarm_renderer import SwarmParticles, swarm_radius


# The range at which idle swarms move to join others
IDLE_SWARM_MERGE_RANGE = 80.0


class Movement():
    def __init__(self, speed):
        self.speed = speed


class SwarmBehaviorType(Enum):
    IDLE = 0
    CHASE = 1
    KEYBOARD_CONTROL = 2


class SwarmBehaviorSystem(System):
    def run(self, world, dt):
        for (
            id, position, velocity, movement,
            team, behavior, attack, health
        ) in world.query(
            Entity, Position, Velocity, Movement,
            Team, SwarmBehaviorType, Attack, Health
        ):
            if behavior == SwarmBehaviorType.IDLE:
                # Wait by default
                velocity.x = 0
                velocity.y = 0
                # Look for nearest friendly swarm
                target = None
                target_distance = math.inf
                for (
                    other_id, other_position, other_team,
                    other_health, other_behavior
                ) in world.query(Entity, Position, Team, Health, SwarmBehaviorType):
                    if other_id == id or other_team.name != team.name:
                        continue
                    distance = math.hypot(other_position.x - position.x, other_position.y - position.y)
                    if distance < target_distance:
                        target_distance = distance
                        target = other_position
                        target_id = other_id
                        target_health = other_health
                        target_behavior = other_behavior
                if target is None:
                    continue
                # Merge if touching
                count_a = sum(health.counts.values())
                count_b = sum(target_health.counts.values())
                touch_distance = swarm_radius(count_a) + swarm_radius(count_b)
                if target_distance < touch_distance:
                    if target_behavior != SwarmBehaviorType.IDLE or count_a < count_b:
                        merge_swarms(world, target_id, id)
                    else:
                        merge_swarms(world, id, target_id)
                elif target_distance - touch_distance < IDLE_SWARM_MERGE_RANGE:
                    # Move closer
                    dx = target.x - position.x
                    dy = target.y - position.y
                    velocity.x = dx * movement.speed / target_distance
                    velocity.y = dy * movement.speed / target_distance
            elif behavior == SwarmBehaviorType.CHASE:
                # Wait by default
                velocity.x = 0
                velocity.y = 0
                # Look for nearest opposing swarm
                target = None
                target_distance = math.inf
                for other_position, other_team in world.query(Position, Team):
                    if other_team.name == team.name:
                        continue
                    distance = math.hypot(other_position.x - position.x, other_position.y - position.y)
                    if distance < target_distance:
                        target_distance = distance
                        target = other_position
                if target is None:
                    continue
                # Set velocity to chase
                stop_distance = attack.range * 0.8
                dx = target.x - position.x
                dy = target.y - position.y
                step = min(movement.speed, target_distance - stop_distance)
                velocity.x = dx * step / target_distance
                velocity.y = dy * step / target_distance
            if behavior == SwarmBehaviorType.KEYBOARD_CONTROL:
                dx = 0
                dy = 0
                if rl.is_key_down(rl.KEY_A) or rl.is_key_down(rl.KEY_LEFT):
                    dx -= 1
                if rl.is_key_down(rl.KEY_D) or rl.is_key_down(rl.KEY_RIGHT):
                    dx += 1
                if rl.is_key_down(rl.KEY_W) or rl.is_key_down(rl.KEY_UP):
                    dy -= 1
                if rl.is_key_down(rl.KEY_S) or rl.is_key_down(rl.KEY_DOWN):
                    dy += 1
                magnitude = math.hypot(dx, dy)
                if magnitude != 0:
                    dx = (dx / magnitude) * movement.speed
                    dy = (dy / magnitude) * movement.speed
                velocity.x = dx
                velocity.y = dy


def merge_swarms(world: World, main_swarm: Entity, merging_swarm: Entity):
    parts_a = world.get(main_swarm, SwarmParticles)
    parts_b = world.get(merging_swarm, SwarmParticles)
    if parts_a is None or parts_b is None:
        return

    swarm_a = world.get(main_swarm, Health)
    swarm_b = world.get(merging_swarm, Health)
    if swarm_a is None or swarm_b is None:
        return
    
    for kind, n in swarm_b.counts.items():
        swarm_a.counts[kind] = swarm_a.counts.get(kind, 0) + n
    swarm_a.max_bugs += swarm_b.max_bugs
    parts_a.pos = np.concatenate([parts_a.pos, parts_b.pos])
    parts_a.kind = np.concatenate([parts_a.kind, parts_b.kind])
    world.delete_entity(merging_swarm)
