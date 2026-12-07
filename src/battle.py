'''
Name: battle.py
Description: Battle system
Author: Cooper Fish, Gaven Behrends
Created: 11.10.2026
Updated: 12.6.2026
latest update: add npc modes
'''

import math
import random
from dataclasses import dataclass

from bug_stats import BUG_STATS, FIRE, ICE, NORMAL, POISON, attack_reach, kind_range, swarm_radius
from common import Position
from difficulty import difficulty_settings
from projectile_renderer import ProjectileRenderSystem
from upgrade_tree import (
    DAMAGE_INCREASE_PER_LEVEL,
    HEALTH_REGENERATION_PER_LEVEL,
    STATUS_DURATION_INCREASE_PER_LEVEL,
    get_upgrade_tree,
)
from world import Entity, System

# Projectiles
BUGS_PER_PROJECTILE = 15 # Render an extra projectile for every 15 bugs in a swarm
PROJECTILE_DELAY_SPREAD = 0.3


# Statuses
ON_FIRE, FREEZING, POISONED = "on_fire", "freezing", "poisoned"

TICK_TIME = 2.0
FIRE_DOT = 5
POISON_DOT = 3
FREEZE_SLOW = 0.5
STATUS_BASE_DURATION = 5.0

DEFAULT_MIX = {"biter": 50, "burner": 20, "chiller": 20, "spitter": 10}
FORMATIONS = {
    "Standard": (1.0, 1.0),
    "Offensive": (1.2, 1.1),
    "Defensive": (0.9, 0.8),
}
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

def range_bonus_for(team_name):
    """Attack Range upgrade bonus; only the player benefits."""
    if team_name != Team.PLAYER:
        return 0.0
    return get_upgrade_tree().range_bonus()

def max_bugs_for(team_name, hp):
    """Swarm size cap, including the player's Max Health upgrade."""
    if team_name != Team.PLAYER:
        return hp.max_bugs
    return max(hp.max_bugs,
               round(hp.max_bugs * get_upgrade_tree().max_health_multiplier()))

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
        self.status_time_left = 5.0
        self.regeneration_progress = 0.0
        self.formation = "Standard"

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
        # Tick status
        for (hp,) in world.query(Health):
            # Negative DOT time means unlimited
            hp.status_time_left = max(0, hp.status_time_left - dt)
            if hp.state in (ON_FIRE, POISONED):
                hp.tick_timer -= dt
                if hp.tick_timer <= 0:
                    hp.bugs = max(0, hp.bugs - hp.dot_damage)
                    hp.tick_timer += TICK_TIME
                    # Let DOT states get one last tick in before removing
                    if hp.status_time_left == 0:
                        hp.state = NORMAL
            elif hp.status_time_left == 0:
                hp.state = NORMAL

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
            if team.name == Team.PLAYER:
                # Attack Speed upgrade: cooldowns tick down faster
                slow *= get_upgrade_tree().attack_speed_multiplier()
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

        # Drop food for dead swarms before they are deleted.
        from food import CarryingFood, spawn_food
        for entity, pos, team, hp, drop in world.query(
            Entity, Position, Team, Health, FoodDrop
        ):
            if hp.bugs <= 0 and drop.amount > 0:
                carrying = world.get(entity, CarryingFood)
                if team.name == Team.PLAYER:
                    if isinstance(carrying, CarryingFood):
                        continue
                spawn_food(world, pos.x, pos.y, drop.amount)

        self._regenerate_player_swarms(world, dt)

        dead = [e for e, hp in world.query(Entity, Health) if hp.bugs <= 0]
        for e in dead:
            world.delete_entity(Entity(e))

    def _regenerate_player_swarms(self, world, dt):
        regeneration_rate = (
            get_upgrade_tree().health_regeneration.level
            * HEALTH_REGENERATION_PER_LEVEL
        )
        if regeneration_rate <= 0:
            return

        for team, hp in world.query(Team, Health):
            if team.name != Team.PLAYER or hp.bugs <= 0:
                hp.regeneration_progress = 0.0
                continue
            cap = max_bugs_for(team.name, hp)
            if hp.bugs >= cap:
                hp.regeneration_progress = 0.0

            hp.regeneration_progress += dt * regeneration_rate
            recovered = int(hp.regeneration_progress)
            if recovered <= 0:
                continue

            previous_bugs = hp.bugs
            hp.bugs = min(cap, previous_bugs + recovered)
            hp.regeneration_progress -= hp.bugs - previous_bugs

    def _find_target(self, world, pos, team, hp, kind):
        """Nearest enemy within the reach of this bug kind"""
        bonus = range_bonus_for(team.name)
        nearest = None
        nearest_dist = math.inf
        smart = team.name == Team.AI and difficulty_settings.smart_npcs
        for o_pos, o_team, o_hp in world.query(Position, Team, Health):
            if o_team.name == team.name or o_hp.bugs <= 0:
                continue
            if smart and BUG_STATS[kind].effect not in SAFE_AGAINST[o_hp.state]:
                continue
            dist = math.hypot(o_pos.x - pos.x, o_pos.y - pos.y)
            if (dist <= attack_reach(kind, hp.bugs, o_hp.bugs, bonus) and dist < nearest_dist):
                nearest = (o_pos, o_hp, False)
                nearest_dist = dist
        from hive import Hive  # local import
        for o_pos, o_team, hive, o_hp in world.query(Position, Team, Hive, HiveHealth):
            if o_team.name == team.name or o_hp.current <= 0:
                continue
            dist = math.hypot(o_pos.x - pos.x, o_pos.y - pos.y)
            # attack_reach assumes two swarms for computing radii.
            # compute using the hive radius directly instead
            hive_reach = (swarm_radius(hp.bugs) + hive.radius + kind_range(kind, bonus))
            if dist <= hive_reach and dist < nearest_dist:
                nearest = (o_pos, o_hp, True)
                nearest_dist = dist
        return nearest

    def _launch_attack(self, pos, hp, kind, is_enemy, o_pos, o_hp, is_hive=False):
        """Fire an attack by one bug kind"""
        stats = BUG_STATS[kind]
        n = hp.counts[kind]
        damage = self.get_attack_damage(hp, kind, is_enemy)
        if isinstance(o_hp, Health):
            defense_multiplier = FORMATIONS[o_hp.formation][1]
            damage = max(1, round(damage * defense_multiplier))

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

    @staticmethod
    def _hit_hive(health, damage):
        health.current = max(0, health.current - damage)

    def get_attack_damage(self, hp, kind, is_enemy=False):
        bug_count = hp.counts[kind]

        if bug_count <= 0:
            return 0

        # Apply the outgoing damage formation multiplier.
        formation_multiplier = FORMATIONS[hp.formation][0]

        damage = max(
            1,
            round(
                bug_count
                * BUG_STATS[kind].damage
                * self._damage_multiplier(kind, is_enemy)
                * formation_multiplier
            ),
        )

        return (
            difficulty_settings.scale_damage(damage)
            if is_enemy
            else damage
        )

    def get_effect_stats(self, effect, is_enemy=False):
        if effect not in (FIRE, ICE, POISON):
            return 0, 0.0

        dot_damage = FIRE_DOT if effect == FIRE else POISON_DOT
        if effect == ICE:
            dot_damage = 0
        elif is_enemy:
            dot_damage = difficulty_settings.scale_damage(dot_damage)
        elif effect == FIRE:
            dot_damage = max(
                1,
                round(
                    dot_damage
                    * self._damage_multiplier("burner", False)
                ),
            )
        else:
            dot_damage = max(
                1,
                round(
                    dot_damage
                    * self._damage_multiplier("spitter", False)
                ),
            )

        duration = STATUS_BASE_DURATION
        if not is_enemy:
            duration_upgrade = get_upgrade_tree().status_duration_upgrades[
                effect
            ]
            duration += (
                duration_upgrade.level * STATUS_DURATION_INCREASE_PER_LEVEL
            )
        return dot_damage, duration

    @staticmethod
    def _damage_multiplier(kind, is_enemy):
        if is_enemy:
            return 1.0
        tree = get_upgrade_tree()
        bonus = tree.damage_upgrades[kind].level * DAMAGE_INCREASE_PER_LEVEL
        bonus += tree.general_damage_bonus()
        return 1.0 + bonus

    def _hit(self, hp, damage, effect, is_enemy=False):
        """Land an attack on a target"""
        dot_damage, duration = self.get_effect_stats(effect, is_enemy)

        # apply direct attack damage
        hp.bugs = max(0, hp.bugs - damage)

        # poison applies damage over time
        if effect == POISON:
            self._apply(hp, POISONED, dot_damage, duration)
            return

        if hp.state == POISONED:
            return

        # apply fire effects or remove freezing
        if effect == FIRE:
            if hp.state == FREEZING:
                hp.state = NORMAL
            else:
                self._apply(hp, ON_FIRE, dot_damage, duration)

        # apply freezing effects or remove fire
        elif effect == ICE:
            if hp.state == ON_FIRE:
                hp.state = NORMAL
            else:
                self._apply(hp, FREEZING, 0, duration)

    def _apply(self, hp, state, dot, duration=-1):
        if hp.state == state:
            hp.dot_damage = max(hp.dot_damage, dot)
            hp.status_time_left = duration
            return
        hp.tick_timer = TICK_TIME
        hp.state = state
        hp.dot_damage = dot
        hp.status_time_left = duration
