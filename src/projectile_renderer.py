'''
Name: projectile_renderer.py
Description: Renders projectiles fired by bugs as particles
Author: Gaven Behrends
Created: 12.5.2026
Updated: 12.8.2026
Last update: Optimize projectiles
'''
import numpy as np

from swarm_renderer import TYPE_INDEX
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
        self.kind = np.empty(0, dtype=int)
        self._pending = []

    def fire(self, start, end, duration, kind, delay=0.0):
        self._pending.append((start, end, -delay,
                             max(duration, 1e-6), TYPE_INDEX[kind]))

    def run(self, world, dt):
        if self._pending:
            start, end, t, dur, kind = zip(*self._pending)
            self.start = np.concatenate([self.start,
                                        np.array(start, float).reshape(-1, 2)])
            self.end = np.concatenate([self.end,
                                      np.array(end, float).reshape(-1, 2)])
            self.t = np.concatenate([self.t, t])
            self.dur = np.concatenate([self.dur, dur])
            self.kind = np.concatenate([self.kind, kind])
            self._pending.clear()
        self.t += dt
        alive = self.t < self.dur
        self.start, self.end = self.start[alive], self.end[alive]
        self.t, self.dur , self.kind = (
            self.t[alive], self.dur[alive], self.kind[alive])

    def dots(self):
        launched = self.t >= 0
        return self._positions()[launched], self.kind[launched]

    def _positions(self):
        f = np.clip(self.t / self.dur, 0.0, 1.0)[:, None]
        return self.start + (self.end - self.start) * f
