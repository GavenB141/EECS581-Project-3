'''
name - difficulty.py
description - oversees game difficulty and damage multipliers 
first created - 12.3.2026
updated - 12.3.2026
name(s) - sakthi,... 
'''
DIFFICULTIES = {
    "Easy": 0.75,
    "Normal": 1.0,
    "Hard": 1.5
}


class DifficultySettings:

    def __init__(self):
        self.mode = "Normal"

    def set_mode(self, mode):
        # validate the selected difficulty.
        if mode not in DIFFICULTIES:
            raise ValueError("invalid difficulty mode")

        self.mode = mode

    @property
    def multiplier(self):
        # teturn the damage for the current mode.
        return DIFFICULTIES[self.mode]

    def scale_damage(self, damage):
        # convert scaled damage into a whole number of bugs.
        return int(round(damage * self.multiplier))


difficulty_settings = DifficultySettings() 