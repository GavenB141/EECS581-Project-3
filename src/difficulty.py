'''
Name: difficulty.py
Description: oversees game difficulty and damage multipliers
Author: Sakthi, Gaven Behrends, Cooper Fish
Created: 12.3.2026
Updated: 12.6.2026
Last update: Add NPC modes to difficulty settings
'''
DIFFICULTIES = {
    "Easy": 0.75,
    "Normal": 1.0,
    "Hard": 1.5
}

GENERATION_MULTIPLIERS = {
    "Easy": 0.7,
    "Normal": 1.0,
    "Hard": 1.4
}

NPC_MODES = ("Normal", "Smart")


class DifficultySettings:

    def __init__(self):
        self.mode = "Normal"
        self.npc_mode = "Normal"

    def set_mode(self, mode):
        # validate the selected difficulty.
        if mode not in DIFFICULTIES:
            raise ValueError("invalid difficulty mode")

        self.mode = mode

    @property
    def smart_npcs(self):
        return self.mode in NPC_MODES

    @property
    def multiplier(self):
        # return the damage for the current mode.
        return DIFFICULTIES[self.mode]

    def scale_damage(self, damage):
        # convert scaled damage into a whole number of bugs.
        return int(round(damage * self.multiplier))

    def scale_generation(self, rate):
        # scale the generation rate for enemy bugs
        return rate * GENERATION_MULTIPLIERS[self.mode]


difficulty_settings = DifficultySettings() 
