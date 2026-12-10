'''
Name: swarm_behavior.py
Description: Components and systems for resolving swarm interactions.
Author: Anthony Tran, Gaven Behrends, Sakthi 
Created: 11.10.2026
Revised: 12.8.2026
Last update: Use spatial grids
'''
import math
from enum import Enum

import numpy as np
import pyray as rl

from battle import FoodDrop, Health, HiveHealth, Team
from bug_stats import engagement_range, swarm_speed_multiplier
from common import CameraFollow, Position, Velocity
from difficulty import difficulty_settings
from food import CarryingFood, Food
from hive import Hive
from spatial_grid import hive_grids, swarm_grids
from swarm_renderer import SwarmParticles, swarm_radius
from upgrade_tree import get_upgrade_tree
from world import Entity, System, World

IDLE_MERGE_RANGE = 120.0
HOLD_ATTACK_RANGE = 240.0
GATHER_RETURN_THRESH = 1
PLAYER_SPEED = 200


def swarm_speed(team, health):
    """Movement speed from team, difficulty, upgrades and bug composition"""
    if team.name == Team.PLAYER:
        base = PLAYER_SPEED * get_upgrade_tree().swarm_speed_multiplier()
    else:
        base = difficulty_settings.enemy_speed
    return base * swarm_speed_multiplier(health.counts)


MOVE_KEYS = {
    rl.KeyboardKey.KEY_A: (-1, 0),
    rl.KeyboardKey.KEY_D: (1, 0),
    rl.KeyboardKey.KEY_W: (0, -1),
    rl.KeyboardKey.KEY_S: (0, 1),
    rl.KeyboardKey.KEY_LEFT: (-1, 0),
    rl.KeyboardKey.KEY_RIGHT: (1, 0),
    rl.KeyboardKey.KEY_UP: (0, -1),
    rl.KeyboardKey.KEY_DOWN: (0, 1),
}


def movement_key_down():
    """Whether any movement key is held"""
    return any(rl.is_key_down(key) for key in MOVE_KEYS)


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


class GrowTarget:
    """Hive a GROW swarm is travelling to."""
    def __init__(self, hive):
        self.hive = hive


def _grow_score(hive, dist, speed):
    """Bugs gained per second of travel, counting growth on the way."""
    travel = dist / speed + 1.0
    expected = (sum(hive.bug_stock.values())
                + hive.size * Hive.BASE_GENERATION_RATE * travel)
    return expected / travel


class PostHoldBehavior:
    """A behavior to swap to after reaching the hold point. For split swarms"""
    def __init__(self, behavior: SwarmBehaviorType):
        self.behavior = behavior


class SwarmBehaviorSystem(System):
    def run(self, world, dt):
        self._swarm_grids = swarm_grids(world)
        self._hive_grids = hive_grids(world)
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
        merged: set[Entity] = set()
        for (
            id, position, velocity,
            team, behavior, health
        ) in world.query(
            Entity, Position, Velocity,
            Team, SwarmBehaviorType, Health
        ):
            if (
                behavior != SwarmBehaviorType.IDLE
                and not (behavior == SwarmBehaviorType.CHASE and team.name == Team.AI)
            ):
                continue
            # Wait by default
            velocity.x = 0
            velocity.y = 0
            # Look for nearest friendly swarm
            nearest, target_distance = self._swarm_grids[team.name].nearest(
                position.x,
                position.y,
                accept=lambda item, me=id: item[0] != me and item[0] not in merged
            )
            if nearest is None:
                continue
            target, _, (target_id, target_health) = nearest
            target_behavior = world.get(target_id, SwarmBehaviorType)
            if (
                behavior == SwarmBehaviorType.CHASE
                and target_behavior != SwarmBehaviorType.CHASE
            ):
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
                merged.add(id)
                merged.add(target_id)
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
        for id, position, velocity, team, behavior, health in swarms:
            if behavior != SwarmBehaviorType.CHASE:
                continue
            # Wait by default
            velocity.x = 0
            velocity.y = 0

            # Get the nearest swarm or hive
            enemy = Team.AI if team.name == Team.PLAYER else Team.PLAYER
            nearest, target_distance = self._swarm_grids[enemy].nearest(position.x, position.y)
            nearest_hive, hive_dist = self._hive_grids[enemy].nearest(position.x, position.y)
            if nearest is None or hive_dist < target_distance:
                nearest = nearest_hive
                target_distance = hive_dist
            if nearest is None:
                continue
            target, _, item = nearest
            target_health = item[-1]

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
        for (e, position, velocity, behavior, team, health) in world.query(
            Entity, Position, Velocity, SwarmBehaviorType, Team, Health
        ):
            if behavior != SwarmBehaviorType.HOLD:
                if behavior != SwarmBehaviorType.KEYBOARD_CONTROL:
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
            enemy = Team.AI if team.name == Team.PLAYER else Team.PLAYER
            for o_pos, o_radius, (_, o_hp) in self._swarm_grids[enemy].near(position.x, position.y, notice):
                distance = math.hypot(o_pos.x - position.x,
                                      o_pos.y - position.y)
                edge = distance - o_radius
                if edge < notice and distance < target_distance:
                    target_distance = distance
                    target = o_pos
                    target_health = o_hp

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

        # Mark already carried food
        for carry, in world.query(CarryingFood):
            p = world.get(carry.food_entity, Position)
            targeted_food[Team.PLAYER].add(p)
            targeted_food[Team.AI].add(p)
        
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
        hives = {
            e: (pos, team.name, hive) for e, pos, team, hive, hp
            in world.query(Entity, Position, Team, Hive, HiveHealth)
            if hp.current > 0
        }
        growers = [
            row for row in world.query(
                Entity, Position, Velocity, SwarmBehaviorType, Health, Team
            )
            if row[3] == SwarmBehaviorType.GROW
        ]
        # Hives other GROW swarms are already heading to
        claimed: set[Entity] = set()
        for row in growers:
            target = world.get(row[0], GrowTarget)
            if isinstance(target, GrowTarget) and target.hive in hives:
                claimed.add(target.hive)

        for (id, position, velocity, _, health, team) in growers:
            velocity.x = 0
            velocity.y = 0
            speed = swarm_speed(team, health)

            # Keep the current target while its hive is alive
            target = world.get(id, GrowTarget)
            if isinstance(target, GrowTarget) and target.hive in hives:
                h_id = target.hive
            else:
                h_id = self._pick_grow_hive(position, team.name, speed,
                                            hives, claimed)
                if h_id is None:
                    continue
                claimed.add(h_id)
                world.add(id, GrowTarget(h_id))

            h_pos, _, hive = hives[h_id]
            dist = math.hypot(h_pos.x - position.x, h_pos.y - position.y)
            # If touching the hive, recruit its bugs and pick a new target
            if dist <= hive.radius + swarm_radius(health.bugs):
                for kind, n in hive.bug_stock.items():
                    if n > 0:
                        health.counts[kind] = health.counts.get(kind, 0) + n
                        hive.bug_stock[kind] = 0
                world.remove(id, GrowTarget)
                claimed.discard(h_id)
                continue
            # Otherwise set velocity towards it
            velocity.x = (h_pos.x - position.x) * speed / dist
            velocity.y = (h_pos.y - position.y) * speed / dist

    def _pick_grow_hive(self, position, team_name, speed, hives, claimed):
        """Best scoring friendly hive, preferring ones nobody else claimed."""
        def score(h_id):
            h_pos, _, hive = hives[h_id]
            dist = math.hypot(h_pos.x - position.x, h_pos.y - position.y)
            return _grow_score(hive, dist, speed)

        friendly = [h_id for h_id, (_, name, _) in hives.items()
                    if name == team_name]
        free = [h_id for h_id in friendly if h_id not in claimed]
        candidates = free or friendly
        if not candidates:
            return None
        return max(candidates, key=score)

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
            for key, (kx, ky) in MOVE_KEYS.items():
                if rl.is_key_down(key):
                    dx += kx
                    dy += ky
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
    if world.get(merging_swarm, CameraFollow) is not None:
        world.add(main_swarm, CameraFollow())
    world.delete_entity(merging_swarm)
