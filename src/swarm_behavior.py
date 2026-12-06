'''
Name: swarm_behavior.py
Description: Components and systems for resolving swarm interactions.
Author: Anthony Tran, Gaven Behrends
Created: 11.10.2026
Revised: 12.2.2026
Last update: Idle swarm merging behavior
'''

import math
from enum import Enum

import numpy as np
import pyray as rl

from battle import Attack, Health, HiveHealth, Team
from common import Position, Velocity
from food import CarryingFood, Food
from hive import Hive
from swarm_renderer import SwarmParticles, swarm_radius
from world import Entity, System, World

IDLE_MERGE_RANGE = 120.0
HOLD_ATTACK_RANGE = 240.0


class Movement:
    def __init__(self, speed):
        self.speed = speed


class HoldPoint:
    """Position to hold when following the HOLD behavior."""
    def __init__(self, x, y):
        self.x = x
        self.y = y


class SwarmBehaviorType(Enum):
    KEYBOARD_CONTROL = 0
    IDLE = 1
    CHASE = 2
    HOLD = 3
    CARRY_FOOD = 4


class SwarmBehaviorSystem(System):
    def run(self, world, dt):
        self._idle(world, dt)
        self._chase(world, dt)
        self._hold(world, dt)
        self._carry_food(world)
        self._keyboard(world, dt)

    def _idle(self, world, dt):
        for (
            id, position, velocity, movement,
            team, behavior, health
        ) in world.query(
            Entity, Position, Velocity, Movement,
            Team, SwarmBehaviorType, Health
        ):
            if behavior != SwarmBehaviorType.IDLE:
                continue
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
            elif target_distance - touch_distance < IDLE_MERGE_RANGE:
                # Move closer
                dx = target.x - position.x
                dy = target.y - position.y
                velocity.x = dx * movement.speed / target_distance
                velocity.y = dy * movement.speed / target_distance

    def _chase(self, world, dt):
        for (
            id, position, velocity, movement,
            team, behavior, attack, health
        ) in world.query(
            Entity, Position, Velocity, Movement,
            Team, SwarmBehaviorType, Attack, Health
        ):
            if behavior != SwarmBehaviorType.CHASE:
                continue
            # Wait by default
            velocity.x = 0
            velocity.y = 0
            # Prefer opposing swarms, then attack a hive if none remain.
            target = None
            target_distance = math.inf
            for other_position, other_team, other_health in world.query(
                Position, Team, Health
            ):
                if other_team.name == team.name or other_health.bugs <= 0:
                    continue
                distance = math.hypot(other_position.x - position.x, other_position.y - position.y)
                if distance < target_distance:
                    target_distance = distance
                    target = other_position
            if target is None:
                for other_position, other_team, other_health in world.query(
                    Position, Team, HiveHealth
                ):
                    if (
                        other_team.name == team.name
                        or other_health.current <= 0
                    ):
                        continue
                    distance = math.hypot(
                        other_position.x - position.x,
                        other_position.y - position.y,
                    )
                    if distance < target_distance:
                        target_distance = distance
                        target = other_position
            if target is None:
                continue
            # Set velocity to chase
            stop_distance = attack.range * 0.8
            dx = target.x - position.x
            dy = target.y - position.y
            if target_distance > 1e-6:
                step = max(0.0, min(movement.speed, target_distance - stop_distance))
                velocity.x = dx * step / target_distance
                velocity.y = dy * step / target_distance

    def _hold(self, world, dt):
        for (e, position, velocity, movement, behavior, attack, team, health) in world.query(
            Entity, Position, Velocity, Movement, SwarmBehaviorType, Attack, Team, Health
        ):
            if behavior != SwarmBehaviorType.HOLD:
                if world.get(e, HoldPoint) is not None:
                    world.remove(e, HoldPoint)
                continue
            # Find hold point
            p = world.get(e, HoldPoint)
            if not isinstance(p, HoldPoint):
                p = HoldPoint(position.x, position.y)
                world.add(e, p)
            # Search for nearby enemies
            target = None
            target_distance = math.inf
            notice = HOLD_ATTACK_RANGE + swarm_radius(health.bugs)
            for other_position, other_team, other_health in world.query(Position, Team, Health):
                if other_team.name == team.name:
                    continue
                distance = math.hypot(other_position.x - position.x,
                                      other_position.y - position.y)
                edge = distance - swarm_radius(other_health.bugs)
                if edge < notice and distance < target_distance:
                    target_distance = distance
                    target = other_position
            # Default to hold point
            if target is None:
                target = p
                target_distance = math.hypot(p.x - position.x, p.y - position.y)
                stop_distance = 0
            else:
                stop_distance = attack.range * 0.8
            if (target_distance < 1e-6):
                velocity.x = 0
                velocity.y = 0
                continue
            # Set velocity to chase
            dx = target.x - position.x
            dy = target.y - position.y
            step = max(0.0, target_distance - stop_distance)
            velocity.x = dx * step / target_distance
            velocity.y = dy * step / target_distance

    def _carry_food(self, world):
        food_query = world.query(Entity, Position, Food)
        foods = {
            Entity(entity): position
            for entity, position, _ in food_query
        } if food_query is not None else {}
        carrying_query = world.query(CarryingFood)
        reserved = (
            {carrying.food_entity for (carrying,) in carrying_query}
            if carrying_query is not None
            else set()
        )
        hives_by_team = {}
        hive_query = world.query(Position, Team, Hive, HiveHealth)
        if hive_query is not None:
            for position, team, _, health in hive_query:
                if health.current > 0:
                    hives_by_team.setdefault(team.name, []).append(position)

        for entity, position, velocity, movement, team, behavior, health in world.query(
            Entity, Position, Velocity, Movement, Team, SwarmBehaviorType, Health
        ):
            if behavior != SwarmBehaviorType.CARRY_FOOD:
                if world.get(entity, CarryingFood) is not None:
                    world.remove(entity, CarryingFood)
                continue

            velocity.x = 0
            velocity.y = 0
            matching_hives = hives_by_team.get(team.name, [])
            if not matching_hives:
                continue
            hive = min(
                matching_hives,
                key=lambda target: math.hypot(
                    target.x - position.x, target.y - position.y
                ),
            )

            carrying = world.get(entity, CarryingFood)
            food_position = (
                foods.get(carrying.food_entity)
                if isinstance(carrying, CarryingFood)
                else None
            )
            if isinstance(carrying, CarryingFood) and food_position is None:
                world.remove(entity, CarryingFood)
                carrying = None

            if carrying is None:
                target_id = None
                target_distance = math.inf
                for food_id, candidate in foods.items():
                    if food_id in reserved:
                        continue
                    distance = math.hypot(
                        candidate.x - position.x, candidate.y - position.y
                    )
                    if distance < target_distance:
                        target_id = food_id
                        target_distance = distance
                        food_position = candidate
                if target_id is None or food_position is None:
                    continue
                if target_distance <= swarm_radius(health.bugs) + 7:
                    world.add(entity, CarryingFood(target_id))
                    reserved.add(target_id)
                    carrying = CarryingFood(target_id)
                else:
                    hive = food_position
            else:
                food_position = foods.get(carrying.food_entity)

            if food_position is None:
                continue
            dx = hive.x - position.x
            dy = hive.y - position.y
            distance = math.hypot(dx, dy)
            if distance > 1e-6:
                speed = movement.speed * 0.5
                velocity.x = dx * speed / distance
                velocity.y = dy * speed / distance
            
    def _keyboard(self, world, dt):
        for (velocity, movement, behavior, health) in world.query(
            Velocity, Movement, SwarmBehaviorType, Health
        ):
            if behavior != SwarmBehaviorType.KEYBOARD_CONTROL:
                continue
            dx = 0
            dy = 0
            if rl.is_key_down(rl.KeyboardKey.KEY_A) or rl.is_key_down(rl.KeyboardKey.KEY_LEFT):
                dx -= 1
            if rl.is_key_down(rl.KeyboardKey.KEY_D) or rl.is_key_down(rl.KeyboardKey.KEY_RIGHT):
                dx += 1
            if rl.is_key_down(rl.KeyboardKey.KEY_W) or rl.is_key_down(rl.KeyboardKey.KEY_UP):
                dy -= 1
            if rl.is_key_down(rl.KeyboardKey.KEY_S) or rl.is_key_down(rl.KeyboardKey.KEY_DOWN):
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
    if not isinstance(parts_a, SwarmParticles) or not isinstance(parts_b, SwarmParticles):
        return

    swarm_a = world.get(main_swarm, Health)
    swarm_b = world.get(merging_swarm, Health)
    if not isinstance(swarm_a, Health) or not isinstance(swarm_b, Health):
        return
    
    for kind, n in swarm_b.counts.items():
        swarm_a.counts[kind] = swarm_a.counts.get(kind, 0) + n
    swarm_a.max_bugs += swarm_b.max_bugs
    parts_a.pos = np.concatenate([parts_a.pos, parts_b.pos])
    parts_a.kind = np.concatenate([parts_a.kind, parts_b.kind])
    world.delete_entity(merging_swarm)
