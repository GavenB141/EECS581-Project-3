'''
Name: battle.py
Description: Battle system
Author: Cooper Fish, Gaven Behrends
Created: 11.10.2026
Updated: 12.5.2026
latest update: Projectile/derived stats implementation
'''

import math
import random
from dataclasses import dataclass, field

import pyray as rl

from bug_stats import BUG_STATS, FIRE, ICE, NORMAL, POISON, attack_reach, swarm_radius
from common import Position
from difficulty import difficulty_settings
from projectile_renderer import ProjectileRenderSystem
from world import Entity, System

# Projectiles
BUGS_PER_PROJECTILE = 15 # Render an extra projectile for every 15 bugs in a swarm
PROJECTILE_DELAY_SPREAD = 0.3


# Statuses
ON_FIRE, FREEZING, POISONED = "on_fire", "freezing", "poisoned"

TICK_TIME = 5.0
FIRE_DOT = 5
POISON_DOT = 3
FREEZE_SLOW = 0.5

DEFAULT_MIX = {"biter": 50, "burner": 20, "chiller": 20, "spitter": 10}

SAFE_AGAINST = {
    NORMAL: (NORMAL, FIRE, ICE, POISON),
    ON_FIRE: (NORMAL, FIRE),
    FREEZING: (NORMAL, ICE),
    POISONED: (NORMAL, FIRE, ICE),
}

CURE = {FREEZING: FIRE, ON_FIRE: ICE}

class Team:
    PLAYER = "player"
    AI = "ai"

    def __init__(self, name):
        self.name = name

def split_bugs(total, weights):
    weight_sum = sum(weights.values())
    exact = {kind: total * w / weight_sum for kind, w in weights.items()}
    counts = {kind: int(x) for kind, x in exact.items()}
    missing = total - sum(counts.values())
    by_remainder = sorted(exact, key=lambda k: exact[k] - counts[k], reverse=True)
    for kind in by_remainder[:missing]:
        counts[kind] += 1
    return counts

class Health:
    def __init__(self, bugs=100, mix=None):
        self.max_bugs = bugs
        self.mix = dict(mix or DEFAULT_MIX)
        self.counts = split_bugs(bugs, self.mix)
        self.state = NORMAL
        self.tick_timer = 0.0
        self.dot_damage = 0

    @property
    def bugs(self):
        return sum(self.counts.values())

    @bugs.setter
    def bugs(self, value):
        value = max(0, int(value))
        weights = self.counts if self.bugs > 0 else self.mix
        self.counts = split_bugs(value, weights)

    @property
    def max_hp(self):
        return self.max_bugs

    @max_hp.setter
    def max_hp(self, value):
        self.max_bugs = value

    @property
    def current(self):
        return self.bugs

    @current.setter
    def current(self, value):
        self.bugs = value

class HiveHealth:
    def __init__(self, max_hp=500):
        self.max_hp = max_hp
        self.current = max_hp

class Attack:
    def __init__(self, damage=10, attack_range=70, cooldown=1.0):
        self.damage = damage
        self.range = attack_range
        self.attack_range = attack_range
        self.cooldown = cooldown
        self.timer = 0.0

class AttackTimers:
    def __init__(self):
        self.left: dict[str, float] = {}

@dataclass
class Shot:
    target: Health | HiveHealth
    damage: int
    effect: str
    is_enemy: bool
    time_left: float
    is_hive: bool = False

class FoodDrop:
    """Put on enemies: how much food the player earns when they die."""
    def __init__(self, amount=5):
        self.amount = amount

class BattleSystem(System):
    def __init__(self, projectiles: ProjectileRenderSystem | None = None):
        # Hold a reference to the projectile system
        self.projectiles = projectiles
        self.shots: list[Shot] = []

    def run(self, world, dt):
        # Tick DOTs
        for (hp,) in world.query(Health):
            if hp.state in (ON_FIRE, POISONED):
                hp.tick_timer -= dt
                if hp.tick_timer <= 0:
                    hp.bugs = max(0, hp.bugs - hp.dot_damage)
                    hp.tick_timer += TICK_TIME

        # Land shots
        for shot in self.shots:
            shot.time_left -= dt
        landed = [s for s in self.shots if s.time_left <= 0]
        self.shots = [s for s in self.shots if s.time_left > 0]
        for s in landed:
            if s.is_hive:
                if s.target.current > 0:
                    self._hit_hive(s.target, s.damage)
            elif s.target.bugs > 0:
                self._hit(s.target, s.damage, s.effect, s.is_enemy)

        # Fire shots
        for pos, team, hp, timers in world.query(
            Position, Team, Health, AttackTimers
        ):
            if hp.bugs <= 0:
                continue
            slow = FREEZE_SLOW if hp.state == FREEZING else 1.0
            for kind, n in hp.counts.items():
                if n <= 0:
                    continue
                stats = BUG_STATS[kind]
                target = self._find_target(world, pos, team, hp, kind)
                if target is None:
                    continue
                left = timers.left.get(kind)
                if left is None: # First shot, set a random start delay
                    left = stats.cooldown * random.uniform(0, 1)
                left = max(0.0, left - dt * slow)
                timers.left[kind] = left
                if left > 0:
                    continue
                # Cooldown over; fire attack
                timers.left[kind] = stats.cooldown * random.uniform(0.8, 1.2)
                if CURE.get(hp.state) == stats.effect:
                    hp.state = NORMAL
                self._launch_attack(pos, hp, kind, team.name == Team.AI, *target)

        self._run_attacks(world, dt)

        # Drop food for dead swarms before they are deleted.
        from food import CarryingFood, spawn_food, wallet
        for entity, pos, team, hp, drop in world.query(
            Entity, Position, Team, Health, FoodDrop
        ):
            if hp.bugs <= 0 and drop.amount > 0:
                carrying = world.get(entity, CarryingFood)
                if team.name == Team.PLAYER:
                    wallet.uncollect(drop.amount)
                    if isinstance(carrying, CarryingFood):
                        continue
                spawn_food(world, pos.x, pos.y, drop.amount)

        dead = [e for e, hp in world.query(Entity, Health) if hp.bugs <= 0]
        for e in dead:
            world.delete_entity(Entity(e))

    def draw(self, world):
        for position, team, attack in world.query(Position, Team, Attack):
            color = rl.SKYBLUE if team.name == Team.PLAYER else rl.ORANGE
            rl.draw_circle_lines(
                int(position.x),
                int(position.y),
                attack.range,
                color,
            )

    def _find_target(self, world, pos, team, hp, kind):
        """Nearest enemy within the reach of this bug kind"""
        nearest = None
        nearest_dist = math.inf
        for o_pos, o_team, o_hp in world.query(Position, Team, Health):
            if o_team.name == team.name or o_hp.bugs <= 0:
                continue
            dist = math.hypot(o_pos.x - pos.x, o_pos.y - pos.y)
            if dist <= attack_reach(kind,hp.bugs,o_hp.bugs) and dist < nearest_dist:
                nearest = (o_pos, o_hp, False)
                nearest_dist = dist
        for o_pos, o_team, o_hp in world.query(Position, Team, HiveHealth):
            if o_team.name == team.name or o_hp.current <= 0:
                continue
            dist = math.hypot(o_pos.x - pos.x, o_pos.y - pos.y)
            if dist <= attack_reach(kind, hp.bugs, o_hp.current) and dist < nearest_dist:
                nearest = (o_pos, o_hp, True)
                nearest_dist = dist
        return nearest

    def _launch_attack(self, pos, hp, kind, is_enemy, o_pos, o_hp, is_hive=False):
        """Fire an attack by one bug kind"""
        stats = BUG_STATS[kind]
        n = hp.counts[kind]
        damage = max(1, round(n * stats.damage))

        # scale enemy hit damage here
        if is_enemy:
            damage = difficulty_settings.scale_damage(damage)

        if stats.shot_speed <= 0: # instant "melee" attack
            if is_hive:
                self._hit_hive(o_hp, damage)
            else:
                self._hit(o_hp, damage, stats.effect, is_enemy)
            return

        # Fire projectiles
        projectiles = 1 + n // BUGS_PER_PROJECTILE
        base = damage // projectiles
        extra = damage % projectiles
        r = swarm_radius(hp.bugs)
        for i in range(projectiles):
            # Choose a delay to spread out launch timing
            delay = 0 if i == 0 else random.uniform(
                0,
                stats.cooldown * PROJECTILE_DELAY_SPREAD
            )
            # Choose a random point in the swarm to launch from
            a = random.uniform(0, 2 * math.pi)
            d = r * math.sqrt(random.random())
            start = (pos.x + d * math.cos(a), pos.y + d * math.sin(a))
            end = (o_pos.x, o_pos.y)
            flight_time = math.dist(start, end) / stats.shot_speed
            # Damage is spread across projectiles for visual effect
            # Only the first one needs to apply status
            effect = stats.effect if i == 0 else NORMAL
            self.shots.append(Shot(
                o_hp, base + (i < extra), effect, is_enemy,
                delay + flight_time, is_hive,
            ))
            if self.projectiles is not None:
                # Visually fire projectile
                self.projectiles.fire(start, end, flight_time, kind, delay)

    def _run_attacks(self, world, dt):
        for position, team, health, attack in world.query(
            Position, Team, Health, Attack
        ):
            if health.bugs <= 0:
                continue
            attack.timer = max(0.0, attack.timer - dt)
            if attack.timer > 0:
                continue
            for hive_position, hive_team, hive_health in world.query(
                Position, Team, HiveHealth
            ):
                if hive_team.name == team.name or hive_health.current <= 0:
                    continue
                distance = math.hypot(
                    hive_position.x - position.x,
                    hive_position.y - position.y,
                )
                if distance <= attack.range:
                    damage = attack.damage
                    if team.name == Team.AI:
                        damage = difficulty_settings.scale_damage(damage)
                    self._hit_hive(hive_health, damage)
                    attack.timer = attack.cooldown
                    break

    @staticmethod
    def _hit_hive(health, damage):
        health.current = max(0, health.current - damage)

    def _hit(self, hp, damage, effect, is_enemy=False):
        """Land an attack on a target"""
        fire_dot = FIRE_DOT
        poison_dot = POISON_DOT

        # scale enemy DOTs here
        if is_enemy:
            fire_dot = difficulty_settings.scale_damage(fire_dot)
            poison_dot = difficulty_settings.scale_damage(poison_dot)

        # poison applies damage over time
        if effect == POISON:
            self._apply(hp, POISONED, poison_dot)
            return

        # apply direct attack damage
        hp.bugs = max(0, hp.bugs - damage)

        if hp.state == POISONED:
            return

        # apply fire effects or remove freezing
        if effect == FIRE:
            if hp.state == FREEZING:
                hp.state = NORMAL
            else:
                self._apply(hp, ON_FIRE, fire_dot)

        # apply freezing effects or remove fire
        elif effect == ICE:
            if hp.state == ON_FIRE:
                hp.state = NORMAL
            else:
                self._apply(hp, FREEZING, 0) 

    def _apply(self, hp, state, dot):
        if hp.state != state:
            hp.tick_timer = TICK_TIME
            hp.state = state
            hp.dot_damage = dot
