"""
Name: enemy_colonies.py
Description: High-level enemy AI. Like swarm_management.py for enemies.
Author: Gaven Behrends
Created: 12.6.2026
Updated: Never
"""
import math
import random

from battle import Health, HiveHealth, Team
from bug_stats import BUG_STATS
from common import TRAVERSABLE, Position
from hive import Hive
from swarm_behavior import HoldPoint, SwarmBehaviorType, merge_swarms
from swarm_management import spawn_swarm
from world import Entity, System, World

TERRITORY = 400
SPAWN_AT = 15  # Stock needed before a swarm leaves the hive
THINK_TIME = 2.0
ATTACK_RATIO = 1.3  # Ratio to outnumber by before aggression
RETREAT_RATIO = 0.8  # Enemies run away below this ratio


def spawn_threshold(hive: Hive):
    """Threshold at which enemy hives choose to output their bugs"""
    cost = sum(BUG_STATS[k].cost * n for k, n in hive.kinds.items()) / hive.size
    return max(1, round(SPAWN_AT * hive.size / cost))


class Home:
    """Holds the Hive that an enemy swarm belongs to."""
    def __init__(self, hive: Hive):
        self.hive = hive
        self.attacking = False


class ColonySystem(System):
    def __init__(self):
        self.think_timer = 0.0

    def run(self, world, dt):
        hives = [
            (pos, hive) for pos, team, hive, hp
            in world.query(Position, Team, Hive, HiveHealth)
            if team.name == Team.AI and hp.current > 0
        ]

        # Bugs who lose their hives default to CHASE
        live = [h for _, h in hives]
        for e, home in world.query(Entity, Home):
            if home.hive not in live:
                world.add(e, SwarmBehaviorType.CHASE)
                world.remove(e, Home)

        # Spawn bugs
        for pos, hive in hives:
            self._spawn(world, pos, hive)

        # Spend time "thinking"
        self.think_timer -= dt
        if self.think_timer > 0:
            return
        self.think_timer = THINK_TIME

        # Each hive potentially adjusts its strategy
        for pos, hive in hives:
            self._think(world, pos, hive)
        self._merge_hives(world)

    def _spawn(self, world, hive_pos, hive):
        """Empty the hive into a new swarm"""
        total = sum(hive.bug_stock.values())
        if total < spawn_threshold(hive):
            return
        mix = {k: n for k, n, in hive.bug_stock.items() if n > 0}
        for k in mix:
            hive.bug_stock[k] = 0
        e = spawn_swarm(world, hive_pos.x, hive_pos.y, Team.AI,
                        SwarmBehaviorType.HOLD, mix=mix, bugs=total)
        world.add(e, Home(hive))
        world.add(e, HoldPoint(*_patrol_point(hive_pos)))
        self._merge(world, hive)

    def _think(self, world, hive_pos, hive):
        
        owned_swarms = [
            (e, home, hp) for e, home, hp in world.query(Entity, Home, Health)
            if home.hive is hive
        ]
        if not owned_swarms:
            return
        army_size = sum(hp.bugs for _, _, hp in owned_swarms)

        player_swarms = [
            (pos, hp) for pos, team, hp in world.query(Position, Team, Health)
            if team.name == Team.PLAYER
        ]
        if not player_swarms:
            return
        target_pos, target_hp = min(
            player_swarms,
            key=lambda p: math.hypot(p[0].x - hive_pos.x, p[0].y - hive_pos.y)
        )
        intruder = math.hypot(target_pos.x - hive_pos.x,
                              target_pos.y - hive_pos.y) < TERRITORY
        ratio = army_size / max(1, target_hp.bugs)

        for e, home, _ in owned_swarms:
            if home.attacking and ratio < RETREAT_RATIO:
                home.attacking = False
            elif not home.attacking and ratio >= ATTACK_RATIO:
                home.attacking = True

            if home.attacking:
                world.add(e, SwarmBehaviorType.CHASE)
            elif intruder:
                # Defend: HOLD intruder point
                world.add(e, SwarmBehaviorType.HOLD)
                world.add(e, HoldPoint(target_pos.x, target_pos.y))
            elif world.get(e, SwarmBehaviorType) != SwarmBehaviorType.HOLD:
                # Default: HOLD at the hive
                world.add(e, SwarmBehaviorType.HOLD)
                world.add(e, HoldPoint(*_patrol_point(hive_pos)))

        if not intruder:
            self._merge(world, hive)

    def _merge(self, world, hive):
        """Merge swarms"""
        idle = [
            (e, pos) for e, pos, hp, home
            in world.query(Entity, Position, Health, Home)
            if home.hive is hive and not home.attacking
        ]
        if len(idle) >= 4:
            a, pa = random.choice(idle)
            b, _ = min((s for s in idle if s[0] != a),
                        key=lambda s: math.hypot(s[1].x - pa.x, s[1].y - pa.y))
            merge_swarms(world, a, b)

    def _merge_hives(self, world):
        """Find a hive pair to merge. Applies to player hives too."""
        HIVE_MERGE_RANGE = 300
        hives = [
            (e, pos, team.name) for e, pos, team, hive, hp
            in world.query(Entity, Position, Team, Hive, HiveHealth)
            if hp.current > 0
        ]
        gone = set()
        for i, (a, pos_a, team_a) in enumerate(hives):
            if a in gone:
                continue
            for b, pos_b, team_b in hives[i + 1:]:
                if (
                    b in gone or
                    team_a != team_b or
                    math.hypot(pos_a.x - pos_b.x, pos_a.y - pos_b.y)
                    > HIVE_MERGE_RANGE
                ):
                    continue
                _combine_hives(world, a, b)
                gone.add(b)


def _combine_hives(world: World, a: Entity, b: Entity):
    hive_a = world.get(a, Hive)
    hive_b = world.get(b, Hive)
    assert isinstance(hive_a, Hive) and isinstance(hive_b, Hive)
    hp_a = world.get(a, HiveHealth)
    hp_b = world.get(b, HiveHealth)
    assert isinstance(hp_a, HiveHealth) and isinstance(hp_b, HiveHealth)
    for kind, n in hive_b.kinds.items():
        hive_a.kinds[kind] = hive_a.kinds.get(kind, 0) + n
        hive_a.progress.setdefault(kind, 0.0)
    hive_a.radius = Hive.RADIUS * math.sqrt(hive_a.size)
    fraction = (hp_a.current + hp_b.current) / (hp_a.max_hp + hp_b.max_hp)
    hp_a.max_hp = math.hypot(hp_a.max_hp, hp_b.max_hp)
    hp_a.current = fraction * hp_a.max_hp
    for kind, n in hive_b.bug_stock.items():
        hive_a.bug_stock[kind] += n
    if getattr(world.get(a, Team), "name", "") == Team.AI:
        for home, in world.query(Home):
            if home.hive is hive_b:
                home.hive = hive_a
    world.delete_entity(b)
        

def _patrol_point(hive_pos):
    """Choose a point around the hive to guard"""
    angle = random.uniform(0, 2 * math.pi)
    r = random.uniform(0.3, 0.8) * TERRITORY
    x, y = hive_pos.x + r * math.cos(angle), hive_pos.y + r * math.sin(angle)
    left, top, right, bottom = TRAVERSABLE
    x = max(left, min(x, right))
    y = max(top, min(y, bottom))
    return x, y
