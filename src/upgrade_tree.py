'''
Name: upgrade_tree.py
Description: Upgrade Tree
Author: Ashton Spencer
Last Modified: 11.15.2026
'''

DAMAGE_INCREASE_PER_LEVEL = 0.1
STATUS_DURATION_INCREASE_PER_LEVEL = 1.0
UPGRADE_COST_REDUCTION = 0.25
HEALTH_REGENERATION_PER_LEVEL = 1.0
ATTACK_SPEED_INCREASE_PER_LEVEL = 0.10  
GENERAL_DAMAGE_INCREASE_PER_LEVEL = 0.05  
ATTACK_RANGE_INCREASE_PER_LEVEL = 10.0  
SWARM_SPEED_INCREASE_PER_LEVEL = 0.10   
MAX_HEALTH_INCREASE_PER_LEVEL = 0.10


class upgrade:
    def __init__(self, name, max_level, base_cost, cost_multiplier, parent):
        self.name = name
        self.max_level = max_level
        self.base_cost = base_cost
        self.cost_multiplier = cost_multiplier
        self.parent = parent
        self.children = []
        self.level = 0

    def add_child(self, child):
        child.parent = self
        self.children.append(child)
        return child

    def is_maxed(self):
        return self.level >= self.max_level

    def is_unlocked(self):
        return (
            self.parent is None
            or (
                self.parent.is_unlocked()
                and self.parent.level > 0
            )
        )

    def get_cost(self):
        current_cost = int(
            round(self.base_cost * self.cost_multiplier ** self.level)
        )
        return int(round(current_cost * (1.0 - UPGRADE_COST_REDUCTION)))

    def can_purchase(self, currency):
        return self.is_unlocked() and not self.is_maxed() and currency >= self.get_cost()

    def purchase(self, currency):
        if not self.can_purchase(currency):
            return False, currency
        cost = self.get_cost()
        self.level += 1
        return True, currency - cost

    
class upgrade_tree:
    def __init__(self):
        self.root = None
        self.round_recovery = None
        self.health_regeneration = None
        self.hive_growth = None
        self.attack_speed = None
        self.damage = None
        self.attack_range = None
        self.swarm_speed = None
        self.max_health = None
        self.damage_upgrades = {}
        self.status_duration_upgrades = {}

    def build_tree(self):
        root = upgrade("Attack Speed", 3, 10, 1.2, None)
        self.root = root
        damage = root.add_child(upgrade("Damage", 5, 15, 1.3, root))
        self.attack_range = damage.add_child(
            upgrade("Attack Range", 3, 20, 1.3, damage)
        )
        swarm_speed = root.add_child(upgrade("Swarm Speed", 3, 15, 1.2, root))
        self.hive_growth = swarm_speed.add_child(
            upgrade("Hive Growth", 5, 25, 1.5, swarm_speed)
        )
        max_health = root.add_child(upgrade("Max Health", 5, 12, 1.25, root))
        self.health_regeneration = max_health.add_child(
            upgrade("Health Regeneration", 5, 18, 1.35, max_health)
        )
        self.round_recovery = self.health_regeneration.add_child(
            upgrade("Round Recovery", 5, 20, 1.35, self.health_regeneration)
        )
        self.damage_upgrades = {
            "biter": self.hive_growth.add_child(
                upgrade("Biter Damage", 5, 20, 1.3, self.hive_growth)
            ),
            "burner": damage.add_child(
                upgrade("Burner Damage", 5, 20, 1.3, damage)
            ),
            "chiller": damage.add_child(
                upgrade("Chiller Damage", 5, 20, 1.3, damage)
            ),
            "spitter": self.round_recovery.add_child(
                upgrade("Spitter Damage", 5, 20, 1.3, self.round_recovery)
            ),
        }
        self.status_duration_upgrades = {
            "fire": self.damage_upgrades["burner"].add_child(
                upgrade(
                    "Burn Duration",
                    5,
                    25,
                    1.35,
                    self.damage_upgrades["burner"],
                )
            ),
            "ice": self.damage_upgrades["chiller"].add_child(
                upgrade(
                    "Freeze Duration",
                    5,
                    25,
                    1.35,
                    self.damage_upgrades["chiller"],
                )
            ),
            "poison": self.damage_upgrades["spitter"].add_child(
                upgrade(
                    "Poison Duration",
                    5,
                    25,
                    1.35,
                    self.damage_upgrades["spitter"],
                )
            ),
        }
        self.attack_speed = root
        self.damage = damage
        self.swarm_speed = swarm_speed
        self.max_health = max_health
        self.round_heal = self.round_recovery
        return self

    def round_heal_percent(self):
        if self.round_recovery is None:
            return 5.0
        return 5.0 + self.round_recovery.level * 2.0

    def get_round_heal_percent(self):
        return self.round_heal_percent()

    @staticmethod
    def _level(node):
        return node.level if node is not None else 0

    def attack_speed_multiplier(self):
        return 1.0 + (self._level(self.attack_speed)
                      * ATTACK_SPEED_INCREASE_PER_LEVEL)

    def general_damage_bonus(self):
        return self._level(self.damage) * GENERAL_DAMAGE_INCREASE_PER_LEVEL

    def range_bonus(self):
        return (self._level(self.attack_range)
                * ATTACK_RANGE_INCREASE_PER_LEVEL)

    def swarm_speed_multiplier(self):
        return 1.0 + (self._level(self.swarm_speed)
                      * SWARM_SPEED_INCREASE_PER_LEVEL)

    def max_health_multiplier(self):
        return 1.0 + (self._level(self.max_health)
                      * MAX_HEALTH_INCREASE_PER_LEVEL)


active_upgrade_tree = upgrade_tree().build_tree()


def get_upgrade_tree():
    return active_upgrade_tree
