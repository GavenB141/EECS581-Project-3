"""Food pickups, carried food, and persistent hive-banked currency."""

import math
import random

import pyray as rl

from battle import FoodDrop, Health, Team
from common import Position
from swarm_renderer import swarm_radius
from world import Entity, System


class Wallet:
    """Persistent banked food. Carried food lives on each swarm's FoodDrop."""

    def __init__(self):
        self.stored_food = 0
        self.run_stored = 0

    @property
    def stored(self):
        return self.stored_food

    @stored.setter
    def stored(self, amount):
        self.stored_food = amount

    @property
    def food(self):
        return self.stored_food

    @food.setter
    def food(self, amount):
        self.stored_food = amount

    def start_run(self):
        self.run_stored = 0

    def bank(self, amount):
        """Add food straight to storage. Returns the amount banked."""
        if amount <= 0:
            return 0
        self.stored_food += amount
        self.run_stored += amount
        return amount

    def deposit(self, world, entity):
        """Move a swarm's carried FoodDrop into storage. Returns the amount moved."""
        carried = world.get(entity, FoodDrop)
        if not isinstance(carried, FoodDrop):
            return 0
        amount = carried.amount
        carried.amount = 0
        return self.bank(amount)

    def spend(self, amount):
        if self.stored_food < amount:
            return False
        self.stored_food -= amount
        return True


def carried_food(world):
    """Food carried by the controlled swarm. For display only;
    banking goes through each swarm's own FoodDrop."""
    from swarm_behavior import SwarmBehaviorType

    for behavior, drop in world.query(SwarmBehaviorType, FoodDrop):
        if behavior == SwarmBehaviorType.KEYBOARD_CONTROL:
            return drop.amount
    return 0


class Food:
    def __init__(self, value=1):
        self.value = value


class CarryingFood:
    """The food entity currently being carried by a gathering swarm."""

    def __init__(self, food_entity):
        self.food_entity = food_entity


def spawn_food(world, x, y, value=1):
    entity = world.create_entity()
    world.add(entity, Position(x, y))
    world.add(entity, Food(value))
    return entity


class FoodSystem(System):
    """Handle food pickup, carried drops, and spawning."""

    def __init__(
        self,
        bounds,
        legacy_bounds=None,
        spawn_interval=4.0,
        max_on_map=6,
        wallet=None,
    ):
        if legacy_bounds is not None:
            wallet, bounds = bounds, legacy_bounds
        self.wallet = wallet if wallet is not None else globals()["wallet"]
        self.bounds = bounds
        self.spawn_interval = spawn_interval
        self.max_on_map = max_on_map
        self.timer = spawn_interval

    def run(self, world, dt):
        from hive import Hive
        from swarm_behavior import SwarmBehaviorType

        hives = list(world.query(Position, Team, Hive))
        attached_food = set()
        for entity, position, team, health, carrying in world.query(
            Entity, Position, Team, Health, CarryingFood
        ):
            food_position = world.get(carrying.food_entity, Position)
            if isinstance(food_position, Position):
                food_position.x = position.x
                food_position.y = position.y
                attached_food.add(carrying.food_entity)
            if team.name != Team.PLAYER or health.bugs <= 0:
                continue
            if any(
                hive_team.name == team.name
                and math.hypot(position.x - hive_pos.x, position.y - hive_pos.y)
                <= Hive.RADIUS + swarm_radius(health.bugs)
                for hive_pos, hive_team, _ in hives
            ):
                self.wallet.deposit(world, entity)
                world.delete_entity(carrying.food_entity)
                world.remove(entity, CarryingFood)

        swarms = [
            (e, pos, team, hp) for e, pos, team, hp
            in world.query(Entity, Position, Team, Health)
            if hp.bugs > 0
        ]
        for food_entity, food_position, food in list(
            world.query(Entity, Position, Food)
        ):
            if food_entity in attached_food:
                continue
            touching = None
            for swarm_entity, position, team, health in swarms:
                if (
                    health.bugs > 0
                    and math.hypot(
                        position.x - food_position.x,
                        position.y - food_position.y,
                    ) <= swarm_radius(health.bugs) + 7
                ):
                    touching = (
                        swarm_entity,
                        position,
                        team,
                        health,
                        world.get(swarm_entity, SwarmBehaviorType),
                    )
                    break
            if touching is not None:
                swarm_entity, _, team, _, behavior = touching
                drop = world.get(swarm_entity, FoodDrop)
                if not isinstance(drop, FoodDrop):
                    drop = FoodDrop(0)
                    world.add(swarm_entity, drop)
                drop.amount += food.value
                carrying = world.get(swarm_entity, CarryingFood)
                if behavior == SwarmBehaviorType.GATHER and carrying is None:
                    world.add(swarm_entity, CarryingFood(food_entity))
                else:
                    world.delete_entity(food_entity)
                continue

            for hive_position, hive_team, _ in hives:
                if (
                    hive_team.name == Team.PLAYER
                    and math.hypot(
                        hive_position.x - food_position.x,
                        hive_position.y - food_position.y,
                    ) <= Hive.RADIUS + 7
                ):
                    self.wallet.bank(food.value)
                    world.delete_entity(food_entity)
                    break

        self._deposit_nearby(world, hives)
        count = sum(1 for _ in world.query(Food))
        self.timer -= dt
        if self.timer <= 0 and count < self.max_on_map:
            self.timer = self.spawn_interval
            left, top, right, bottom = self.bounds
            spawn_food(
                world,
                random.uniform(left, right),
                random.uniform(top, bottom),
            )

    def _deposit_nearby(self, world, hives):
        from hive import Hive

        for entity, position, team, health in world.query(
            Entity, Position, Team, Health
        ):
            if team.name != Team.PLAYER or health.bugs <= 0:
                continue
            for hive_position, hive_team, hive in hives:
                if (
                    hive_team.name == team.name
                    and math.hypot(
                        position.x - hive_position.x,
                        position.y - hive_position.y,
                    ) <= hive.radius + swarm_radius(health.bugs)
                ):
                    self.wallet.deposit(world, entity)
                    break

    def draw(self, world):
        for position, _ in world.query(Position, Food):
            rl.draw_circle(int(position.x), int(position.y), 7, rl.GREEN)


wallet = Wallet()
