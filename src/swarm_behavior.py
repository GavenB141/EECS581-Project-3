'''
Name: swarm_behavior.py
Description: Components and systems for resolving swarm interactions.
Author: Anthony Tran, Gaven Behrends, Sakthi 
Created: 11.10.2026
Revised: 12.7.2026
Last update: GROW behavior
'''
import math
from enum import Enum

import numpy as np
import pyray as rl

from battle import FoodDrop, Health, HiveHealth, Team
from bug_stats import engagement_range, swarm_speed_multiplier
from common import Position, Velocity
from difficulty import difficulty_settings
from food import CarryingFood, Food
from hive import Hive
from swarm_renderer import SwarmParticles, swarm_radius
from upgrade_tree import get_upgrade_tree
from world import Entity, System, World

IDLE_MERGE_RANGE = 120.0
HOLD_ATTACK_RANGE = 240.0
GATHER_RETURN_THRESH = 1
GROW_MIN_RATIO = 0.01
PLAYER_SPEED = 200


def swarm_speed(team, health):
    """Movement speed from team, difficulty, upgrades and bug composition"""
    if team.name == Team.PLAYER:
        base = PLAYER_SPEED * get_upgrade_tree().swarm_speed_multiplier()
    else:
        base = difficulty_settings.enemy_speed
    return base * swarm_speed_multiplier(health.counts)


class SwarmBehaviorType(Enum):
    KEYBOARD_CONTROL = 0
    IDLE = 1
    CHASE = 2
    HOLD = 3
    GATHER = 4
    GROW = 5


class HoldPoint:
    """Position to hold when following the HOLD behavior."""
    def __init__(self, x, y):
        self.x = x
        self.y = y

class PostHoldBehavior:
    """A behavior to swap to after reaching the hold point. For split swarms"""
    def __init__(self, behavior: SwarmBehaviorType):
        self.behavior = behavior


class SwarmBehaviorSystem(System):
    def run(self, world, dt):
        self._idle(world)
        self._chase(world, dt)
        self._hold(world, dt)
        self._gather(world)
        self._grow(world)
        self._keyboard(world)

    def _idle(self, world):
        """
        Swarms with IDLE behavior wait for friendly swarms to approach and join them.
        """
        for (
            id, position, velocity,
            team, behavior, health
        ) in world.query(
            Entity, Position, Velocity,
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
                speed = swarm_speed(team, health)
                velocity.x = dx * speed / target_distance
                velocity.y = dy * speed / target_distance

    def _chase(self, world, dt):
        """
        Swarms with CHASE behavior continually seek out enemies to attack.
        """
        swarms = [
            (id, position, velocity, team, behavior, health)
            for (id, position, velocity, team, behavior, health)
            in world.query(Entity, Position, Velocity,
                           Team, SwarmBehaviorType, Health)
            if health.bugs > 0
        ]
        hives = [
            (position, team, health) for position, team, health
            in world.query(Position, Team, HiveHealth)
            if health.current > 0
        ]
        for id, position, velocity, team, behavior, health in swarms:
            if behavior != SwarmBehaviorType.CHASE:
                continue
            # Wait by default
            velocity.x = 0
            velocity.y = 0
            # Prefer opposing swarms, then attack a hive if none remain.
            target = None
            target_distance = math.inf
            target_health = None
            for _, other_position, _, other_team, _, other_health in swarms:
                if other_team.name == team.name:
                    continue
                distance = math.hypot(other_position.x - position.x, other_position.y - position.y)
                if distance < target_distance:
                    target_distance = distance
                    target = other_position
                    target_health = other_health
            if target is None:
                for other_position, other_team, other_health in hives:
                    if other_team.name == team.name:
                        continue
                    distance = math.hypot(
                        other_position.x - position.x,
                        other_position.y - position.y,
                    )
                    if distance < target_distance:
                        target_distance = distance
                        target = other_position
                        target_health = other_health
            if target is None:
                continue
            # Set velocity to chase
            if isinstance(target_health, Health):
                stop_distance = engagement_range(health, target_health.bugs) * 0.8
            else:
                stop_distance = Hive.RADIUS
            dx = target.x - position.x
            dy = target.y - position.y
            if target_distance > 1e-6:
                gap = max(0.0, target_distance - stop_distance)
                step = min(swarm_speed(team, health), gap / dt) if dt > 0 else 0.0
                velocity.x = dx * step / target_distance
                velocity.y = dy * step / target_distance

    def _hold(self, world, dt):
        """
        Swarms with HOLD behavior remain still and attack enemies within a radius
        """
        others = [
            (o_pos, o_team.name, o_hp, swarm_radius(o_hp.bugs))
            for o_pos, o_team, o_hp in world.query(Position, Team, Health)
        ]
        for (e, position, velocity, behavior, team, health) in world.query(
            Entity, Position, Velocity, SwarmBehaviorType, Team, Health
        ):
            if behavior != SwarmBehaviorType.HOLD:
                world.remove(e, HoldPoint)
                world.remove(e, PostHoldBehavior)
                continue
            # Find hold point
            p = world.get(e, HoldPoint)
            if not isinstance(p, HoldPoint):
                p = HoldPoint(position.x, position.y)
                world.add(e, p)
            # Search for nearby enemies
            target = None
            target_distance = math.inf
            target_health: Health | None = None
            notice = HOLD_ATTACK_RANGE + swarm_radius(health.bugs)
            for other_position, other_team, other_health, other_radius in others:
                if other_team == team.name:
                    continue
                distance = math.hypot(other_position.x - position.x,
                                      other_position.y - position.y)
                edge = distance - other_radius
                if edge < notice and distance < target_distance:
                    target_distance = distance
                    target = other_position
                    target_health = other_health

            # Default to hold point
            if target is None:
                target = p
                target_distance = math.hypot(p.x - position.x, p.y - position.y)
                if target_distance < 8.0:
                    post_hold = world.get(e, PostHoldBehavior)
                    if isinstance(post_hold, PostHoldBehavior):
                        world.add(e, post_hold.behavior)
                        world.remove(e, HoldPoint)
                        world.remove(e, PostHoldBehavior)
                stop_distance = 0
            else:
                assert target_health is not None
                stop_distance = engagement_range(health, target_health.bugs) * 0.8
            if (target_distance < 1e-6):
                velocity.x = 0
                velocity.y = 0
                continue
            # Set velocity to chase
            dx = target.x - position.x
            dy = target.y - position.y
            gap = max(0.0, target_distance - stop_distance)
            step = min(swarm_speed(team, health), gap / dt) if dt > 0 else 0.0
            velocity.x = dx * step / target_distance
            velocity.y = dy * step / target_distance

    def _gather(self, world):
        """
        Swarms with GATHER behavior search for food pickups
        and, if player-aligned, return them to the hive.
        """
        # Food already targeted this frame by team name
        targeted_food: dict[str, set[Position]] = {
            Team.PLAYER: set(),
            Team.AI: set()
        }
        for (
            id, position, velocity, behavior, health, team
        ) in world.query(
            Entity, Position, Velocity, SwarmBehaviorType, Health, Team
        ):
            if behavior != SwarmBehaviorType.GATHER:
                continue
            drop = world.get(id, FoodDrop)
            if not isinstance(drop, FoodDrop):
                drop = FoodDrop(0)
                world.add(id, drop)

            target_dist = math.inf
            target = None
            if team.name == Team.PLAYER and drop.amount >= GATHER_RETURN_THRESH:
                search_for = Hive
            else:
                search_for = Food
            # Find nearest
            for (o_id, pos, _) in world.query(Entity, Position, search_for):
                if (search_for == Food and pos in targeted_food[team.name]
                ) or search_for == Hive and world.get(o_id, Team).name != team.name:
                    continue
                dist = math.hypot(pos.x - position.x, pos.y - position.y)
                if dist < target_dist:
                    target_dist = dist
                    target = pos
            if search_for == Food and isinstance(target, Position):
                targeted_food[team.name].add(target)
            # Set velocity
            if target is None or target_dist < 1e-6:
                velocity.x = 0
                velocity.y = 0
                continue
            dx = target.x - position.x
            dy = target.y - position.y
            speed = swarm_speed(team, health)
            velocity.x = dx * speed / target_dist
            velocity.y = dy * speed / target_dist

    def _grow(self, world):
        """
        Swarms with GROW behavior visit friendly hives
        and recruit their entire stock
        """
        hives = [
            (e, pos, team.name, hive) for e, pos, team, hive, hp
            in world.query(Entity, Position, Team, Hive, HiveHealth)
            if hp.current > 0
        ]
        # Hives already targeted this frame
        claimed: set[Entity] = set()
        for (id, position, velocity, behavior, health, team) in world.query(
            Entity, Position, Velocity, SwarmBehaviorType, Health, Team
        ):
            if behavior != SwarmBehaviorType.GROW:
                continue
            velocity.x = 0
            velocity.y = 0
            # Choose a hive with a good stock/distance ratio
            best = None
            best_ratio = GROW_MIN_RATIO
            best_dist = math.inf
            for h_id, h_pos, h_team, hive in hives:
                stock = sum(hive.bug_stock.values())
                dist = math.hypot(h_pos.x - position.x, h_pos.y - position.y)
                ratio = stock / (dist + 200)
                if h_team != team.name or h_id in claimed or ratio < best_ratio:
                    continue
                best = (h_id, h_pos, hive)
                best_ratio = ratio
                best_dist = dist
            if best is None:
                continue
            h_id, h_pos, hive = best
            claimed.add(h_id)
            # If touching the hive, recruit its bugs
            if best_dist <= hive.radius + swarm_radius(health.bugs):
                for kind, n in hive.bug_stock.items():
                    if n > 0:
                        health.counts[kind] = health.counts.get(kind, 0) + n
                        hive.bug_stock[kind] = 0
                continue
            # Otherwise set velocity towards it
            speed = swarm_speed(team, health)
            velocity.x = (h_pos.x - position.x) * speed / best_dist
            velocity.y = (h_pos.y - position.y) * speed / best_dist

    def _keyboard(self, world):
        """
        Swarms with KEYBOARD_CONTROL behavior respond to keys
        """
        for (velocity, team, behavior, health) in world.query(
            Velocity, Team, SwarmBehaviorType, Health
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
                speed = swarm_speed(team, health)
                dx = (dx / magnitude) * speed
                dy = (dy / magnitude) * speed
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

    carry_b = world.get(merging_swarm, CarryingFood)
    if isinstance(carry_b, CarryingFood):
        world.delete_entity(carry_b.food_entity)
    
    for kind, n in swarm_b.counts.items():
        swarm_a.counts[kind] = swarm_a.counts.get(kind, 0) + n
    parts_a.pos = np.concatenate([parts_a.pos, parts_b.pos])
    parts_a.kind = np.concatenate([parts_a.kind, parts_b.kind])

    # Combine carried food
    drop_a = world.get(main_swarm, FoodDrop)
    drop_b = world.get(merging_swarm, FoodDrop)
    total = 0
    if isinstance(drop_a, FoodDrop):
        total += drop_a.amount
    if isinstance(drop_b, FoodDrop):
        total += drop_b.amount
    world.add(main_swarm, FoodDrop(total))

    world.delete_entity(merging_swarm)
