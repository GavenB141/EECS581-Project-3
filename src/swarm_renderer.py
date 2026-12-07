'''
Name: swarm_renderer.py
Description: Module for drawing large swarms of bugs.
Author: Gaven Behrends, Cooper Fish
Created: 11.22.2026
Revised: 12.3.2026
Last update: Adapt to camera system
'''

import numpy as np
import pyray as rl

from battle import NORMAL, Health, Team
from bug_stats import BUG_COLORS, swarm_radius
from common import CameraFollow, Position, view_rect
from world import Entity, System, World

TYPE_INDEX = {name: i for i, name in enumerate(BUG_COLORS)}
TEAM_COLORS = {
    Team.PLAYER: (60, 120, 255),
    Team.AI: (230, 50, 50)
}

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
    def __init__(self, width: int, height: int):
        self.width: int = width
        self.height: int = height
        # Pixel buffer; indexed (y, x, color channel)
        self.canvas = np.zeros((height, width, 4), dtype=np.uint8)
        self._pixels = rl.ffi.cast("void *", self.canvas.ctypes.data)
        self.rng = np.random.default_rng()
        self.texture = None

    def run(self, world: World, dt: float):
        """System.run implementation"""
        for entity, position, health in world.query(Entity, Position, Health):
            particles = world.get(entity, SwarmParticles)
            center = np.array([position.x, position.y], dtype=float)
            counts = health.counts
            if not isinstance(particles, SwarmParticles):
                particles = SwarmParticles(counts, center, self.rng)
                world.add(entity, particles)
            elif sum(counts.values()) != len(particles.home):
                particles.rebuild(counts, center, self.rng)

            from swarm_behavior import Movement  # local import
            movement = world.get(entity, Movement)
            speed = movement.speed if isinstance(movement, Movement) else 200.0
            self._step(particles, center, speed, dt, health.formation)

    def draw(self, world: World):
        """System.draw implementation"""
        view = view_rect(world)
        origin = np.floor([view.x, view.y])
        self.canvas[...] = 0
        for (particles,) in world.query(SwarmParticles):
            for name, color in BUG_COLORS.items():
                mask = particles.kind == TYPE_INDEX[name]
                self._paint(particles.pos[mask] - origin, color)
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
                self.canvas[y[ok], x[ok]] = color

    def _step(self, state: "SwarmParticles",
              center: np.ndarray, speed, dt: float,
              formation="Standard"):
        
        # Helps bugs keep up more visually while keeping a bit of movement lag
        FOLLOW = 0.5
        if state.last_center is not None:
            state.pos += (center - state.last_center) * FOLLOW
        state.last_center = center.copy()
        state.phase += state.wobble_speed * dt
            
        state.phase += state.wobble_speed * dt
        wobble = np.stack([np.sin(state.phase), np.cos(state.phase * 1.3)], axis=1) * 3.0
        # adjust particle positions based on swarm formation.
        home = state.home.copy()
        radius = swarm_radius(len(home))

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
        dist = np.linalg.norm(step, axis=1)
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
        self.home = make_homes(n, swarm_radius(n), rng)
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
        # health_ratio = (
        #     max(0.0, min(1.0, health.bugs / health.max_bugs))
        #     if health.max_bugs > 0
        #     else 0.0
        # )
        # bar_width = 36
        # bar_height = 5
        # bar = rl.Rectangle(
        #     position.x - bar_width / 2,
        #     position.y - 25,
        #     bar_width,
        #     bar_height,
        # )
        # rl.draw_rectangle_rec(bar, rl.DARKGRAY)
        # health_bar = rl.Rectangle(
        #     bar.x,
        #     bar.y,
        #     bar_width * health_ratio,
        #     bar_height,
        # )
        # health_color = rl.Color(
        #     round(255 * (1 - health_ratio)),
        #     round(255 * health_ratio),
        #     0,
        #     255,
        # )
        # rl.draw_rectangle_rec(health_bar, health_color)
        if health.state != NORMAL:
            rl.draw_text(
                health.state,
                int(position.x - 18), int(position.y - 42), 14, rl.WHITE,
            )
