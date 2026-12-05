'''
Author: Max Toney
KUID: 3127420
Class Name: Wallet, Food, FoodDrop, FoodSystem
Last Modified: 12.3.26
Purpose: Runs the functionaility of the food system, including gaining/dropping and storing food.
Last update: Wallet split into carried/stored for the hive
'''
import math
import random

import pyray as rl

from battle import Health, Team
from common import Position
from swarm_renderer import swarm_radius
from world import Entity, System


class Wallet:
    """Persistent currency. Lives outside the World so it survives round restarts.

    carried: food held by the swarms this run; LOST if the player dies.
    stored:  food banked at the hive; persistent, spent on upgrades.
    """
    def __init__(self):
        self.carried = 0
        self.stored = 0
        self.run_stored = 0      # food banked at the hive this run (for game-over screen)

    def start_run(self):
        self.carried = 0
        self.run_stored = 0

    def add(self, amount):
        """Gain food from the map or kills (goes to carried)."""
        self.carried += amount

    def deposit(self):
        """Move all carried food into storage. Returns the amount moved."""
        amount = self.carried
        self.stored += amount
        self.run_stored += amount
        self.carried = 0
        return amount

    def lose_carried(self):
        """Player died: carried food is gone. Returns the amount lost."""
        lost = self.carried
        self.carried = 0
        return lost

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
    def __init__(self, wallet, bounds, pickup_radius=24,
                 spawn_interval=4.0, max_on_map=6):
        self.wallet = wallet
        self.bounds = bounds              # (left, top, right, bottom)
        self.spawn_interval = spawn_interval
        self.max_on_map = max_on_map
        self.timer = spawn_interval

    def run(self, world, dt):
        # Pickup: only the player collects food
        for (player, team, health) in world.query(Position, Team, Health):
            if team.name != Team.PLAYER:
                continue
            eaten = []
            for e, pos, food in world.query(Entity, Position, Food):
                if math.hypot(pos.x - player.x, pos.y - player.y) <= swarm_radius(health.bugs):
                    self.wallet.add(food.value)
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
