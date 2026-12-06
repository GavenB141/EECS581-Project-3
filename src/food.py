'''
Author: Max Toney
KUID: 3127420
Class Name: Wallet, Food, FoodDrop, FoodSystem
Last Modified: 12.3.26
Purpose: Runs the functionaility of the food system, including gaining/dropping and storing food.
Last update: Allow multiple player swarms to pick up food
'''
import math
import random

import pyray as rl

from battle import Health, HiveHealth, Team
from common import Position, Velocity
from hive import Hive
from swarm_renderer import swarm_radius
from world import Entity, System


class Wallet:
    """Persistent food balances. Lives outside the World across round restarts."""
    def __init__(self):
        self.collected_food = 0
        self.stored_food = 0

    @property
    def food(self):
        """Compatibility alias for food stored at the hive."""
        return self.stored_food

    @food.setter
    def food(self, amount):
        self.stored_food = amount

    def add(self, amount):
        self.collect(amount)

    def collect(self, amount):
        self.collected_food += amount

    def store(self, amount):
        self.stored_food += amount

    def deposit(self, amount=None):
        if amount is None:
            amount = self.collected_food
        amount = min(max(0, amount), self.collected_food)
        self.collected_food -= amount
        self.stored_food += amount
        return amount

    def spend(self, amount):
        if self.stored_food < amount:
            return False
        self.stored_food -= amount
        return True

class Food:
    """A pickup sitting on the map."""
    def __init__(self, value=1):
        self.value = value
        self.collected = False


class CarryingFood:
    """The food entity currently being dragged by a swarm."""
    def __init__(self, food_entity: Entity):
        self.food_entity = food_entity


def spawn_food(world, x, y, value=1):
    e = world.create_entity()
    world.add(e, Position(x, y))
    world.add(e, Food(value))
    return e

class FoodSystem(System):
    """Handles pickups and random spawning. Register AFTER BattleSystem."""
    def __init__(self, wallet, bounds, spawn_interval=4.0, max_on_map=6):
        self.wallet = wallet
        self.bounds = bounds              # (left, top, right, bottom)
        self.spawn_interval = spawn_interval
        self.max_on_map = max_on_map
        self.timer = spawn_interval

    def run(self, world, dt):
        from swarm_behavior import SwarmBehaviorType

        food_query = world.query(Entity, Position, Food)
        food_by_id = {
            Entity(entity): (position, food)
            for entity, position, food in food_query
        } if food_query is not None else {}
        hive_query = world.query(Position, Team, Hive, HiveHealth)
        hives = (
            [
                (position, team, hive, health)
                for position, team, hive, health in hive_query
                if health.current > 0
            ]
            if hive_query is not None
            else []
        )
        swarm_query = world.query(Entity, Position, Team, Health)
        player_swarms = (
            [
                (Entity(entity), position, health)
                for entity, position, team, health in swarm_query
                if team.name == Team.PLAYER and health.bugs > 0
            ]
            if swarm_query is not None
            else []
        )
        behavior_query = world.query(Entity, SwarmBehaviorType)
        behaviors = (
            {Entity(entity): behavior for entity, behavior in behavior_query}
            if behavior_query is not None
            else {}
        )
        carrier_query = world.query(
            Entity, Position, Velocity, Team, CarryingFood
        )
        carriers = {
            Entity(entity): (position, velocity, team, carrying)
            for entity, position, velocity, team, carrying in carrier_query
        } if carrier_query is not None else {}
        carrier_by_food = {}
        for carrier_id, (position, velocity, team, carrying) in carriers.items():
            food_id = carrying.food_entity
            if food_id not in food_by_id or not any(
                hive_team.name == team.name
                for _, hive_team, _, _ in hives
            ):
                world.remove(carrier_id, CarryingFood)
                continue
            carrier_by_food[food_id] = (
                carrier_id, position, velocity, team, carrying
            )
            food_position, food = food_by_id[food_id]
            if team.name == Team.PLAYER and not food.collected:
                self.wallet.collect(food.value)
                food.collected = True
            speed = math.hypot(velocity.x, velocity.y)
            if speed > 0:
                food_position.x = position.x - velocity.x / speed * 14
                food_position.y = position.y - velocity.y / speed * 14
            else:
                food_position.x = position.x
                food_position.y = position.y

        collected = []
        for entity, (food_position, food) in food_by_id.items():
            carrier = carrier_by_food.get(entity)
            if carrier is not None:
                _, carrier_position, _, carrier_team, _ = carrier
                matching_hives = (
                    (hive_position, hive_team)
                    for hive_position, hive_team, _, _ in hives
                    if hive_team.name == carrier_team.name
                )
                destination = min(
                    matching_hives,
                    key=lambda item: math.hypot(
                        item[0].x - carrier_position.x,
                        item[0].y - carrier_position.y,
                    ),
                    default=None,
                )
                if destination is None:
                    continue
                hive_position, hive_team = destination
            else:
                touching_swarm = next(
                    (
                        swarm_entity
                        for swarm_entity, swarm_position, health in player_swarms
                        if math.hypot(
                            swarm_position.x - food_position.x,
                            swarm_position.y - food_position.y,
                        ) <= swarm_radius(health.bugs) + 7
                    ),
                    None,
                )
                if touching_swarm is not None:
                    if not food.collected:
                        self.wallet.collect(food.value)
                        food.collected = True
                    if (
                        behaviors.get(touching_swarm)
                        == SwarmBehaviorType.CARRY_FOOD
                        and world.get(touching_swarm, CarryingFood) is None
                    ):
                        world.add(touching_swarm, CarryingFood(entity))
                        continue
                    collected.append(entity)
                    continue
                destination = next(
                    (
                        (hive_position, hive_team)
                        for hive_position, hive_team, _, _ in hives
                        if math.hypot(
                            hive_position.x - food_position.x,
                            hive_position.y - food_position.y,
                        ) <= Hive.RADIUS + 7
                    ),
                    None,
                )
                if destination is None:
                    continue
                hive_position, hive_team = destination

            if math.hypot(
                hive_position.x - food_position.x,
                hive_position.y - food_position.y,
            ) <= Hive.RADIUS + 7:
                if hive_team.name == Team.PLAYER:
                    if food.collected:
                        self.wallet.deposit(food.value)
                    else:
                        self.wallet.store(food.value)
                collected.append(entity)

        for entity in collected:
            world.delete_entity(entity)

        for carrier_id, (_, _, _, carrying) in carriers.items():
            if carrying.food_entity in collected:
                world.remove(carrier_id, CarryingFood)

        if self.wallet.collected_food:
            player_hive_positions = [
                position
                for position, team, _, _ in hives
                if team.name == Team.PLAYER
            ]
            if any(
                math.hypot(
                    swarm_position.x - hive_position.x,
                    swarm_position.y - hive_position.y,
                ) <= Hive.RADIUS + swarm_radius(health.bugs)
                for _, swarm_position, health in player_swarms
                for hive_position in player_hive_positions
            ):
                self.wallet.deposit()

        # Random spawning, capped so the map doesn't flood
        food_query = world.query(Food)
        count = sum(1 for _ in food_query) if food_query is not None else 0
        self.timer -= dt
        if self.timer <= 0 and count < self.max_on_map:
            self.timer = self.spawn_interval
            l, t, r, b = self.bounds
            spawn_food(world, random.uniform(l, r), random.uniform(t, b))

    def draw(self, world):
        food_query = world.query(Position, Food)
        if food_query is not None:
            for position, _ in food_query:
                rl.draw_circle(int(position.x), int(position.y), 7, rl.GREEN)

wallet = Wallet()
