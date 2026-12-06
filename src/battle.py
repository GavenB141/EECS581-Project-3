'''
Name: battle.py
Description: Battle system
Author: Cooper Fish
Created: 11.10.2026
Updated: 11.30.2026
latest update: Reworked health, attack, and battlesystem classes as well as added choose_attack_type
'''

import math
import random
from world import Entity, System
from common import Position
from difficulty import difficulty_settings
NORMAL = "normal"
FIRE, ICE, POISON = "fire", "ice", "poison"
ON_FIRE, FREEZING, POISONED = "on_fire", "freezing", "poisoned"

TICK_TIME = 5.0
FIRE_DOT = 5
POISON_DOT = 3
FREEZE_SLOW = 0.5

DEFAULT_MIX = {"biter": 50, "burner": 20, "chiller": 20, "spitter": 10}

BUG_ATTACK = {
    "biter": NORMAL,
    "burner": FIRE,
    "chiller": ICE,
    "spitter": POISON,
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
    """Durability for a hive, separate from a swarm's bug-count health."""
    def __init__(self, max_hp=500):
        self.max_hp = max_hp
        self.current = max_hp

    def damage(self, amount):
        self.current = max(0, self.current - amount)


class Attack:
    def __init__(self, damage=10, type=NORMAL, attack_range=70, cooldown=0.5,
                 smart=True):
        self.damage = damage
        self.type = type
        self.range = attack_range
        self.cooldown = cooldown
        self.timer = 0.0
        self.smart = smart

def choose_attack_type(attacker, target, smart):
    kinds = [kind for kind, n in attacker.counts.items() if n > 0]
    if smart:
        cure = CURE.get(attacker.state)
        if cure in [BUG_ATTACK[k] for k in kinds]:
            return cure
        kinds = [k for k in kinds if BUG_ATTACK[k] in SAFE_AGAINST[target.state]]
        if not kinds:
            return NORMAL
    weights = [attacker.counts[k] for k in kinds]
    return BUG_ATTACK[random.choices(kinds, weights)[0]]

class FoodDrop:
    """Put on enemies: how much food the player earns when they die."""
    def __init__(self, amount=5):
        self.amount = amount

class BattleSystem(System):
    def __init__(self, wallet=None):
        # The wallet lives outside the World so food survives round restarts.
        self.wallet = wallet

    def run(self, world, dt):
        for (hp,) in world.query(Health):
            if hp.state in (ON_FIRE, POISONED):
                hp.tick_timer -= dt
                if hp.tick_timer <= 0:
                    hp.bugs = max(0, hp.bugs - hp.dot_damage)
                    hp.tick_timer += TICK_TIME

        for pos, team, hp, atk in world.query(Position, Team, Health, Attack):
            speed = FREEZE_SLOW if hp.state == FREEZING else 1.0
            atk.timer = max(0.0, atk.timer - dt * speed)
            if hp.bugs <= 0 or atk.timer > 0:
                continue
            attacked_swarm = False
            for o_pos, o_team, o_hp in world.query(Position, Team, Health):
                if o_team.name != team.name and o_hp.bugs > 0:
                    if math.hypot(o_pos.x - pos.x, o_pos.y - pos.y) <= atk.range:
                        atk.type = choose_attack_type(hp, o_hp, atk.smart)
                        if CURE.get(hp.state) == atk.type:
                            hp.state = NORMAL
                        # difficulty only modifies damage inflicted by enemies
                        is_enemy = team.name == Team.AI
                        self._hit(o_hp,atk,is_enemy) 
                        atk.timer = atk.cooldown
                        attacked_swarm = True
                        break
            if attacked_swarm:
                continue
            for hive_pos, hive_team, hive_health in world.query(
                Position, Team, HiveHealth
            ):
                if hive_team.name == team.name or hive_health.current <= 0:
                    continue
                if math.hypot(
                    hive_pos.x - pos.x, hive_pos.y - pos.y
                ) > atk.range:
                    continue
                damage = atk.damage
                if team.name == Team.AI:
                    damage = difficulty_settings.scale_damage(damage)
                hive_health.damage(damage)
                atk.timer = atk.cooldown
                break

        # Pay out food for dead enemies before they are deleted.
        if self.wallet is not None:
            for team, hp, drop in world.query(Team, Health, FoodDrop):
                if team.name == Team.AI and hp.bugs <= 0:
                    self.wallet.add(drop.amount)

        dead = [e for e, hp in world.query(Entity, Health) if hp.bugs <= 0]
        for e in dead:
            world.delete_entity(Entity(e))

    def _hit(self, hp, atk, is_enemy=False): 
        # preserve the original attack values
        damage = atk.damage
        fire_dot = FIRE_DOT
        poison_dot = POISON_DOT

        # scale enemy damage based on the selected difficulty
        if is_enemy:
            damage = difficulty_settings.scale_damage(damage)
            fire_dot = difficulty_settings.scale_damage(fire_dot)
            poison_dot = difficulty_settings.scale_damage(poison_dot)

        # poison applies damage over time
        if atk.type == POISON:
            self._apply(hp, POISONED, poison_dot)
            return

        # apply direct attack damage
        hp.bugs = max(0, hp.bugs - damage)

        if hp.state == POISONED:
            return

        # apply fire effects or remove freezing
        if atk.type == FIRE:
            if hp.state == FREEZING:
                hp.state = NORMAL
            else:
                self._apply(hp, ON_FIRE, fire_dot)

        # apply freezing effects or remove fire
        elif atk.type == ICE:
            if hp.state == ON_FIRE:
                hp.state = NORMAL
            else:
                self._apply(hp, FREEZING, 0) 

    def _apply(self, hp, state, dot):
        if hp.state != state:
            hp.tick_timer = TICK_TIME
            hp.state = state
            hp.dot_damage = dot
