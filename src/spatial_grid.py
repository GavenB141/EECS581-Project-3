"""
Name: spatial_grid.py
Description: Sorts elements by approximate position to eliminate the need for
             exhaustive searches every time the nearest element is needed.
Author: Gaven Behrends
Created: 12.8.2026
Updated: Never
"""
import math
from collections import defaultdict

CELL = 256


class SpatialGrid:
    """Sort items into cells based on position, allowing fast nearest-item lookups"""

    def __init__(self):
        self.cells = defaultdict(list)
        self.max_radius = 0.0
        self.count = 0
        self.min_cx = self.min_cy = math.inf
        self.max_cx = self.max_cy = -math.inf

    def add(self, pos, radius, item):
        cx, cy = int(pos.x // CELL), int(pos.y // CELL)
        self.cells[(cx, cy)].append((pos, radius, item))
        self.max_radius = max(self.max_radius, radius)
        self.count += 1
        self.min_cx = min(self.min_cx, cx)
        self.max_cx = max(self.max_cx, cx)
        self.min_cy = min(self.min_cy, cy)
        self.max_cy = max(self.max_cy, cy)

    def near(self, x, y, reach):
        """Get everything in an approximate region. Not necessarily touching."""
        reach += self.max_radius
        for cx in range(int((x - reach) // CELL), int((x + reach) // CELL) + 1):
            for cy in range(int((y - reach) // CELL), int((y + reach) // CELL) + 1):
                yield from self.cells.get((cx, cy), ())

    def nearest(self, x, y, accept=lambda item: True):
        """Get the nearest accepted item"""
        if not self.cells:
            return None, math.inf
        ox = int(x // CELL)
        oy = int(y // CELL)
        max_ring = int(max(ox - self.min_cx, self.max_cx - ox,
                           oy - self.min_cy, self.max_cy - oy))
        # Searching rings would visit more cells than there are items
        if (2 * max_ring + 1) ** 2 > self.count:
            return self._scan_all(x, y, accept)
        nearest = None
        nearest_dist = math.inf
        for i in range(max_ring + 1):
            for key in _ring(ox, oy, i):
                for pos, radius, item in self.cells.get(key, ()):
                    if not accept(item):
                        continue
                    dist = math.hypot(pos.x - x, pos.y - y)
                    if dist < nearest_dist:
                        nearest = (pos, radius, item)
                        nearest_dist = dist
            # If a match was found at this point it is correct, finish early
            if nearest is not None and nearest_dist < i * CELL:
                break
        return nearest, nearest_dist

    def _scan_all(self, x, y, accept):
        """Check every item. Faster when the grid is sparse."""
        nearest = None
        nearest_dist = math.inf
        for cell in self.cells.values():
            for pos, radius, item in cell:
                if not accept(item):
                    continue
                dist = math.hypot(pos.x - x, pos.y - y)
                if dist < nearest_dist:
                    nearest = (pos, radius, item)
                    nearest_dist = dist
        return nearest, nearest_dist


def _ring(ox, oy, i):
    """Cells on the edge of the square i cells out from (ox, oy)"""
    if i == 0:
        yield (ox, oy)
        return
    for cx in range(ox - i, ox + i + 1):
        yield (cx, oy - i)
        yield (cx, oy + i)
    for cy in range(oy - i + 1, oy + i):
        yield (ox - i, cy)
        yield (ox + i, cy)


def swarm_grids(world):
    """Build grids of swarms for each team"""
    from battle import Health, Team
    from bug_stats import swarm_radius
    from common import Position
    from world import Entity

    grids = {Team.PLAYER: SpatialGrid(), Team.AI: SpatialGrid()}
    for e, pos, team, hp in world.query(Entity, Position, Team, Health):
        bugs = hp.bugs
        if bugs > 0:
            grids[team.name].add(pos, swarm_radius(bugs), (e, hp))
    return grids

def hive_grids(world):
    """Build grids of hives for each team"""
    from battle import Team
    from common import Position
    from hive import Hive, HiveHealth
    from world import Entity

    grids = {Team.PLAYER: SpatialGrid(), Team.AI: SpatialGrid()}
    for e, pos, team, hive, hp in world.query(
        Entity, Position, Team, Hive, HiveHealth
    ):
        if hp.current > 0:
            grids[team.name].add(pos, hive.radius, (e, hive, hp))
    return grids
