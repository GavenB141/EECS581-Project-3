'''
Name: projectile_renderer.py
Description: Renders projectiles fired by bugs as particles
Author: Gaven Behrends
Created: 12.5.2026
Updated: Never
'''
from bug_stats import BUG_COLORS
import numpy as np
import pyray as rl

from world import System


class ProjectileRenderSystem(System):
    def __init__(self):
        # Beginning locations of all projectiles
        self.start = np.empty((0, 2))
        # Target locations of all projectiles
        self.end = np.empty((0, 2))
        # Seconds since each projectile was fired
        self.t = np.empty(0)
        # How long the projectile takes to reach target
        self.dur = np.empty(0)
        # The kind of each projectile
        self.kind = np.empty(0, dtype="<U16")

    def fire(self, start, end, duration, kind, delay=0.0):
        self.start = np.vstack([self.start, start])
        self.end = np.vstack([self.end, end])
        self.t = np.append(self.t, -delay)
        self.dur = np.append(self.dur, max(duration, 1e-6))
        self.kind = np.append(self.kind, kind)

    def run(self, world, dt):
        self.t += dt
        alive = self.t < self.dur
        self.start, self.end = self.start[alive], self.end[alive]
        self.t, self.dur , self.kind = (
            self.t[alive], self.dur[alive], self.kind[alive])

    def draw(self, world):
        mask = self._visible()
        kind = self.kind[mask]
        pos = self._positions()[mask]
        for i in range(len(pos)):
            rl.draw_circle_v(rl.Vector2(float(pos[i][0]), float(pos[i][1])),
                             3, rl.color_alpha(BUG_COLORS[kind[i]], 0.7))

    def _visible(self):
        """Mask of dots that have launched"""
        return self.t >= 0

    def _positions(self):
        f = np.clip(self.t / self.dur, 0.0, 1.0)[:, None]
        return self.start + (self.end - self.start) * f
