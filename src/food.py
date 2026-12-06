'''
Author: Max Toney
KUID: 3127420
Class Name: Wallet, Food, FoodDrop, FoodSystem
Last Modified: 12.5.26
Purpose: Runs the functionaility of the food system, including gaining/dropping and storing food.
Last update: Move 'carried' into player-swarm FoodDrop component
'''
import math
import random

import pyray as rl

from battle import Health, Team, FoodDrop
from common import Position
from swarm_renderer import swarm_radius
from world import Entity, System, World


class Wallet:
    """Persistent currency. Lives outside the World so it survives round restarts.

    stored:  food banked at the hive; persistent, spent on upgrades.
    """
    def __init__(self):
        self.stored = 0
        self.run_stored = 0      # food banked at the hive this run (for game-over screen)

    def start_run(self):
        self.run_stored = 0

    def deposit(self, world: World, entity: Entity):
        """Move all carried food into storage. Returns the amount moved."""
        carried = world.get(entity, FoodDrop)
        if not isinstance(carried, FoodDrop):
            return 0
        amount = carried.amount
        self.stored += amount
        self.run_stored += amount
        carried.amount = 0
        return amount

    def spend(self, amount):
        """Spend stored food only."""
        if self.stored < amount:
            return False
        self.stored -= amount
        return True

class Food:
    """A pickup sitting on the map."""
    def __init__(self, value=1):
        self.value = value

def spawn_food(world, x, y, value=1):
    e = world.create_entity()
    world.add(e, Position(x, y))
    world.add(e, Food(value))
    return e

class FoodSystem(System):
    """Handles pickups and random spawning. Register AFTER BattleSystem."""
    def __init__(self, bounds, spawn_interval=4.0, max_on_map=6):
        self.bounds = bounds              # (left, top, right, bottom)
        self.spawn_interval = spawn_interval
        self.max_on_map = max_on_map
        self.timer = spawn_interval

    def run(self, world, dt):
        # Pickup: any swarm can pick up food, which is dropped when it perishes
        for (s, player, team, health) in world.query(Entity, Position, Team, Health):
            eaten = []
            for e, pos, food in world.query(Entity, Position, Food):
                if math.hypot(pos.x - player.x, pos.y - player.y) <= swarm_radius(health.bugs):
                    food_drop = world.get(s, FoodDrop)
                    if food_drop is None:
                        world.add(s, FoodDrop(food.value))
                    else:
                        food_drop.amount += food.value
                    eaten.append(e)
            for e in eaten:
                world.delete_entity(Entity(e))

        # Random spawning, capped so the map doesn't flood
        count = sum(1 for _ in world.query(Food))
        self.timer -= dt
        if self.timer <= 0 and count < self.max_on_map:
            self.timer = self.spawn_interval
            l, t, r, b = self.bounds
            spawn_food(world, random.uniform(l, r), random.uniform(t, b))

    def draw(self, world):
        for position, _food in world.query(Position, Food):
            rl.draw_circle(int(position.x), int(position.y), 7, rl.GREEN)

wallet = Wallet()
