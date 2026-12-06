'''
Max Toney
Name: hive.py
Description: A hive on the map where player swarms bank carried food. Banked food survives death and can be spent in the upgrade tree.
'''

import pyray as rl

from battle import Team, Health
from common import Position
from swarm_renderer import swarm_radius
from world import System, Entity

class Hive:
    """Marks an entity as a hive (needs a Position too)."""
    def __init__(self, radius=70):
        self.radius = radius

def spawn_hive(world, x, y, radius=70):
    e = world.create_entity()
    world.add(e, Position(x, y))
    world.add(e, Hive(radius))
    return e

class HiveSystem(System):
    """Deposits carried food when any player swarm touches a hive.
    Register after FoodSystem so food picked up this frame can be banked."""
    POPUP_TIME = 1.2
    def __init__(self, wallet):
        self.wallet = wallet
        self.popup_amount = 0
        self.popup_pos = (0, 0)
        self.popup_timer = 0.0
    def run(self, world, dt):
        self.popup_timer = max(0.0, self.popup_timer - dt)
        for h_pos, hive in world.query(Position, Hive):
            for e, pos, team, health in world.query(Entity, Position, Team, Health):
                if team.name != Team.PLAYER or health.bugs <= 0:
                    continue
                reach = hive.radius + swarm_radius(health.bugs)
                if (pos.x - h_pos.x) ** 2 + (pos.y - h_pos.y) ** 2 <= reach ** 2:
                    amount = self.wallet.deposit(world, e)
                    if amount > 0:
                        self.popup_amount = amount
                        self.popup_pos = (h_pos.x, h_pos.y)
                        self.popup_timer = self.POPUP_TIME
    def draw(self, world):
        for pos, hive in world.query(Position, Hive):
            center = rl.Vector2(pos.x, pos.y)
            rl.draw_poly(center, 6, hive.radius, 0, rl.Color(200, 150, 30, 255))
            rl.draw_poly(center, 6, hive.radius * 0.65, 0, rl.Color(235, 190, 60, 255))
            rl.draw_poly_lines_ex(center, 6, hive.radius, 0, 4, rl.Color(120, 80, 10, 255))
            label = "HIVE"
            w = rl.measure_text(label, 20)
            rl.draw_text(label, int(pos.x - w / 2), int(pos.y - 10), 20, rl.BLACK)
        if self.popup_timer > 0:
            progress = 1 - self.popup_timer / self.POPUP_TIME
            alpha = int(255 * (1 - progress))
            text = f"+{self.popup_amount} stored"
            w = rl.measure_text(text, 22)
            x, y = self.popup_pos
            rl.draw_text(text, int(x - w / 2), int(y - 100 - progress * 40), 22,
                         rl.Color(255, 230, 80, alpha))
