'''
Name: swarm_renderer.py
Description: Module for drawing large swarms of bugs.
Author: Gaven Behrends, Cooper Fish
Created: 11.22.2026
Revised: 12.8.2026
Last update: Include projectiles for efficiency
'''
import math

import numpy as np
import pyray as rl

from battle import NORMAL, Health, Team, split_bugs
from bug_stats import BUG_COLORS, swarm_radius
from common import CameraFollow, Position, view_rect
from world import Entity, System, World

TYPE_INDEX = {name: i for i, name in enumerate(BUG_COLORS)}
PALETTE = np.array([BUG_COLORS[n] for n in TYPE_INDEX], dtype=np.uint8)
PROJECTILE_PALETTE = PALETTE.copy()
PROJECTILE_PALETTE[:, 3] = 178
TEAM_COLORS = {
    Team.PLAYER: (60, 120, 255),
    Team.AI: (230, 50, 50)
}

def particle_counts(counts):
    """Scale particles slower past a certain count"""
    SOFT_CAP = 800
    total = sum(counts.values())
    if total <= SOFT_CAP:
        return counts
    particles = round(SOFT_CAP * (1 + math.log(total / SOFT_CAP)))
    return split_bugs(particles, {k: n for k, n in counts.items() if n > 0})

def draw_auras(world):
    for e, pos, team, health in world.query(Entity, Position, Team, Health):
        r, g, b = TEAM_COLORS[team.name]
        alpha = 110 if world.get(e, CameraFollow) else 60 # Selected glows brighter
        radius = swarm_radius(health.bugs) * 1.2 + 12
        rl.draw_circle_gradient(
            (pos.x, pos.y), radius,
            (r, g, b, alpha), (r, g, b, 0)
        )

class SwarmRenderSystem(System):
    """Draws a particle layer for representing bugs."""
    def __init__(self, width: int, height: int, projectiles=None):
        self.width: int = width
        self.height: int = height
        # Pixel buffer; indexed (y, x, color channel)
        self.canvas = np.zeros((height, width, 4), dtype=np.uint8)
        self._pixels = rl.ffi.cast("void *", self.canvas.ctypes.data)
        self.rng = np.random.default_rng()
        self.texture = None
        self.projectiles = projectiles

    def run(self, world: World, dt: float):
        """System.run implementation"""

        view = view_rect(world)
        MARGIN = 150
        left, top = view.x - MARGIN, view.y - MARGIN
        right, bottom = view.x + view.width + MARGIN, view.y + view.height + MARGIN
        
        for entity, position, health in world.query(Entity, Position, Health):
            particles = world.get(entity, SwarmParticles)
            center = np.array([position.x, position.y], dtype=float)
            counts = particle_counts(health.counts)

            target = sum(counts.values())
            if not isinstance(particles, SwarmParticles):
                particles = SwarmParticles(counts, center, self.rng)
                world.add(entity, particles)
            elif target != len(particles.home) or len(particles.pos) != len(particles.home):
                particles.rebuild(counts, center, self.rng)

            # Offscreen: Move the bugs, skip the rest of animation
            if not (left < position.x < right and top < position.y < bottom):
                if particles.last_center is not None:
                    particles.pos += center - particles.last_center
                particles.last_center = center
                continue

            from swarm_behavior import PLAYER_SPEED, swarm_speed  # local import
            team = world.get(entity, Team)
            speed = swarm_speed(team, health) if isinstance(team, Team) else PLAYER_SPEED
            self._step(particles, center, speed, dt, health.bugs, health.formation)

    def draw(self, world: World):
        """System.draw implementation"""
        view = view_rect(world)
        origin = np.floor([view.x, view.y])
        self.canvas[...] = 0
        particles = [p for (p,) in world.query(SwarmParticles) if len(p.pos)]

        if self.projectiles is not None:
            p_pos, p_kind = self.projectiles.dots()
            if len(p_pos):
                self._paint(p_pos - origin, PROJECTILE_PALETTE[p_kind], size=2)
        if particles:
            pos = np.concatenate([p.pos for p in particles]) - origin
            colors = PALETTE[np.concatenate([p.kind for p in particles])]
            self._paint(pos, colors)
        
        # Lazily load particle buffer to GPU
        if self.texture is None:
            image = rl.Image(
                self._pixels, self.width, self.height, 1,
                rl.PixelFormat.PIXELFORMAT_UNCOMPRESSED_R8G8B8A8
            )
            self.texture = rl.load_texture_from_image(image)
        draw_auras(world)
        rl.update_texture(self.texture, self._pixels)
        rl.draw_texture(self.texture, int(origin[0]), int(origin[1]), rl.WHITE)
        draw_swarm_hud(world)
        
    def _paint(self, pos: np.ndarray, color, size: int = 3):
        """Draws particles at positions in `pos`"""
        xi = pos[:, 0].astype(np.int32)
        yi = pos[:, 1].astype(np.int32)
        for dx in range(size):
            for dy in range(size):
                x = xi + dx
                y = yi + dy
                ok = (x >= 0) & (x < self.width) & (y >= 0) & (y < self.height)
                self.canvas[y[ok], x[ok]] = color[ok]

    def _step(self, state: "SwarmParticles", center: np.ndarray, speed,
              dt: float, bugs: int, formation="Standard"):
        
        # Helps bugs keep up more visually while keeping a bit of movement lag
        FOLLOW = 0.5
        if state.last_center is not None:
            state.pos += (center - state.last_center) * FOLLOW
        state.last_center = center.copy()
        state.phase += state.wobble_speed * dt
        wobble = np.stack([np.sin(state.phase), np.cos(state.phase * 1.3)], axis=1) * 3.0
        # adjust particle positions based on swarm formation.
        radius = swarm_radius(bugs)
        home = state.home * radius

        if formation == "Offensive":
            # Create a wedge-shaped offensive formation.
            home[:, 1] *= np.clip(
                1.0 - home[:, 0] / radius,
                0.0,
                2.0
            )
            home[:, 0] *= 1.4

        elif formation == "Defensive":
            # Arrange bugs into a compact defensive ring.
            angles = np.arctan2(home[:, 1], home[:, 0])

            home = np.stack(
                [np.cos(angles), np.sin(angles)],
                axis=1
            ) * radius * 0.7

        target = center + home + wobble
        step = (target - state.pos) * min(1.0, 6.0 * dt)
        dist = np.hypot(step[:, 0], step[:, 1])
        limit = speed * dt
        scale = np.minimum(1.0, limit / np.maximum(dist, 1e-9))
        state.pos += step * scale[:, None]


class SwarmParticles:
    def __init__(self, counts: dict[str, int], center: np.ndarray, rng: np.random.Generator):
        self.pos = np.empty((0, 2))
        self.kind = np.empty(0, dtype=int)
        self.rebuild(counts, center, rng)
        self.last_center = None
        
    def rebuild(self, counts: dict[str, int], center: np.ndarray, rng: np.random.Generator):
        # Find out which bugs were already in the swarm and which are new arrivals
        keep = []
        fresh = []
        for name, n in counts.items():
            t = TYPE_INDEX[name]
            have = np.flatnonzero(self.kind == t)[:n]
            keep.append(have)
            fresh += [t] * (n - len(have))
        keep = np.concatenate(keep) if keep else np.empty(0, dtype=int)
        fresh = np.array(fresh, dtype=int)
        self.kind = np.concatenate([self.kind[keep], fresh])
        self.pos = np.concatenate([
            self.pos[keep],
            np.repeat(center[None, :], len(fresh), axis=0)     
        ])
        n = len(self.kind)
        # Base offsets of each bug from center
        self.home = make_homes(n, 1.0, rng)
        # Point of each bug in wobble cycle
        self.phase = rng.uniform(0, 2 * np.pi, n)
        # How fast each bug wobbles
        self.wobble_speed = rng.uniform(6.0, 12.0, n)
        # How fast each bug moves relative to move speed
        self.move_ratio = rng.uniform(0.9, 1.8, n)

    @classmethod
    def from_dots(cls, pos, kind):
        p = cls.__new__(cls)
        p.pos, p.kind = pos, kind
        p.home = np.empty((0, 2))
        p.last_center = None
        return p

def make_homes(n: int, radius: float, rng: np.random.Generator) -> np.ndarray:
    """Generate n random coordinates within the radius"""
    # Generate polar coordinates
    angle = rng.uniform(0, 2 * np.pi, n)
    dist = radius * np.sqrt(rng.uniform(0, 1, n))
    # Convert to Euclidian
    return np.stack([np.cos(angle) * dist, np.sin(angle) * dist], axis=1)

def draw_swarm_hud(world: World):
    for position, team, health in world.query(
        Position, Team, Health
    ):
        if health.state != NORMAL:
            rl.draw_text(
                health.state,
                int(position.x - 18), int(position.y - 42), 14, rl.WHITE,
            )
