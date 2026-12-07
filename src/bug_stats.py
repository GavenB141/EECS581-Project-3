'''
Name: bug_stats.py
Description: Bug stats by swarm composition
Author: Gaven Behrends and Sakthi 
Created: 12.5.2026
Updated: december 9 
'''

import math
from dataclasses import dataclass

NORMAL = "normal"
FIRE, ICE, POISON = "fire", "ice", "poison"

@dataclass(frozen=True)
class BugStats:
    damage: float
    range: float
    cooldown: float
    effect: str
    shot_speed: float
    speed_multiplier: float = 1.0
    cost: int = 1 # Hives generate this kind 1/cost as fast


BUG_STATS = {
    "biter": BugStats(
        0.20, 0, 0.5, NORMAL, 0, 1.00, 1
    ),
    "burner": BugStats(
        0.12, 120, 0.7, FIRE, 300, 1.10, 2
    ),
    "chiller": BugStats(
        0.10, 160, 0.7, ICE, 300, 0.85, 3
    ),
    "spitter": BugStats(
        0.08, 240, 0.9, POISON, 400, 1.20, 4
    ),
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

def kind_range(kind: str, range_bonus: float = 0.0) -> float:
    """Range of a bug kind. The bonus only helps ranged bugs, not biters."""
    base = BUG_STATS[kind].range
    return base + range_bonus if base > 0 else base

def attack_reach(kind: str, attacking_bugs: int, defending_bugs: int,
                 range_bonus: float = 0.0):
    """Effective attack range accounting for swarm radius"""
    reach = swarm_radius(attacking_bugs)
    reach += swarm_radius(defending_bugs)
    reach += kind_range(kind, range_bonus)
    return reach

def engagement_range(swarm, defending_bugs: int, range_bonus: float = 0.0):
    """How close to get to an enemy so all bug types in the swarm attack"""
    return min(attack_reach(
        k, swarm.bugs, defending_bugs, range_bonus
    ) for k, n in swarm.counts.items() if n > 0)

def max_range(swarm):
    """Longest range possessed by a bug type in the swarm"""
    return max((BUG_STATS[k].range for k, n in swarm.counts.items() if n > 0),
               default=0)
def swarm_speed_multiplier(counts):
    """calculate movement speed based on swarm composition."""
    total = sum(counts.values())

    if total <= 0:
        return 1.0

    return sum(
        BUG_STATS[kind].speed_multiplier * count
        for kind, count in counts.items()
    ) / total