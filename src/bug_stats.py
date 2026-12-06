'''
Name: bug_stats.py
Description: Bug stats by swarm composition
Author: Gaven Behrends
Created: 12.5.2026
Updated: Never
'''

import math
from dataclasses import dataclass

NORMAL = "normal"
FIRE, ICE, POISON = "fire", "ice", "poison"

@dataclass(frozen=True)
class BugStats:
    damage: float # per bug
    range: float # 0 = melee, otherwise appears as a projectile
    cooldown: float
    effect: str # NORMAL / FIRE / ICE / POISON
    shot_speed: float

BUG_STATS = {
    "biter":   BugStats(0.20, 0, 0.5, NORMAL, 0),
    "burner":  BugStats(0.12, 120, 0.7, FIRE, 300),
    "chiller": BugStats(0.10, 160, 0.7, ICE, 300),
    "spitter": BugStats(0.08, 240, 0.9, POISON, 400),
}

BUG_COLORS = {
    "biter": (235, 235, 235, 255),
    "burner": (255, 140, 0, 255),
    "chiller": (120, 200, 255, 255),
    "spitter": (60, 180, 80, 255)
}

def swarm_radius(n: int) -> float:
    """Decide swarm radius based on size"""
    return 4.0 + 2.5 * math.sqrt(n)

def attack_reach(kind: str, attacking_bugs: int, defending_bugs: int):
    """Effective attack range accounting for swarm radius"""
    reach = swarm_radius(attacking_bugs)
    reach += swarm_radius(defending_bugs)
    reach += BUG_STATS[kind].range
    return reach

def engagement_range(swarm, defending_bugs: int):
    """How close to get to an enemy so all bug types in the swarm attack"""
    return min(attack_reach(
        k, swarm.bugs, defending_bugs
    ) for k, n in swarm.counts.items() if n > 0)

def max_range(swarm):
    """Longest range possessed by a bug type in the swarm"""
    return max((BUG_STATS[k].range for k, n in swarm.counts.items() if n > 0),
               default=0)
