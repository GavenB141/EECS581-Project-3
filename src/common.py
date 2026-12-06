'''
Name: common.py
Description: Highly generalizable components and systems
Author: Gaven Behrends
Created: 11.27.2026
Revised: 12.3.2026
Last update: Camera system
'''

import pyray as rl

from world import Entity, System, World

ARENA = rl.Rectangle(0, 0, 3000, 2000)
WALL_MARGIN = 24
TRAVERSABLE = (ARENA.x + WALL_MARGIN, ARENA.y + WALL_MARGIN,
               ARENA.x + ARENA.width - WALL_MARGIN,
               ARENA.y + ARENA.height - WALL_MARGIN)


class Position:
    def __init__(self, x, y):
        self.x = x
        self.y = y


class Velocity:
    def __init__(self, x=0, y=0):
        self.x = x
        self.y = y


class MovementSystem(System):
    """
    Update the position of anything with a velocity.
    """
    def __init__(self, bounds):
        self.bounds = bounds
    
    def run(self, world: World, dt: float):
        for position, velocity in world.query(Position, Velocity):
            dx = velocity.x * dt
            dy = velocity.y * dt
            left, top, right, bottom = self.bounds
            position.x = min(right, max(left, position.x + dx))
            position.y = min(bottom, max(top, position.y + dy))


class Camera:
    """
    Component to mark the Camera entity. There should only ever be one.
    It is only necessary to put this component on the camera entity, others
    will be handled.
    """
    def __init__(self):
        self.camera = rl.Camera2D()
        self.camera.zoom = 1.0


class CameraFollow:
    """
    Marks an entity for the camera to follow. Old CameraFollow components
    are automatically removed when a new one is detected.
    """
    def __init__(self):
        self.since = rl.get_time()


class CameraSetupSystem(System):
    """
    Handles camera state changes and activates the camera,
    should occur before rendering systems affected by the camera.
    """
    
    def run(self, world: World, dt: float):
        # Handle movement of the camera
        follow = self._follow(world)
        for (c,) in world.query(Camera):
            c.camera.offset = rl.Vector2(
                rl.get_screen_width() / 2,
                rl.get_screen_height() / 2
            )
            if follow is not None:
                follow_vec = rl.Vector2(follow.x, follow.y)
                c.camera.target = rl.vector2_lerp(c.camera.target, follow_vec, min(1.0, dt * 10))
    
    def draw(self, world: World):
        for (c,) in world.query(Camera):
            rl.begin_mode_2d(c.camera)
            return # Only one Camera is expected

    def _follow(self, world: World) -> Position | None:
        remove_list = []
        follow_id = Entity(-1)
        follow_pos: Position | None = None
        follow_cmp = None
        for (e, pos, follow) in world.query(Entity, Position, CameraFollow):
            if follow_cmp is not None:
                # Keep the newest follow component
                if follow.since >= follow_cmp.since:
                    remove_list.append(follow_id)
                else:
                    remove_list.append(e)
                    continue
            follow_id = e
            follow_pos = pos
            follow_cmp = follow
        # Remove any older ones
        for e in remove_list:
            world.remove(e, CameraFollow)
        return follow_pos


class CameraFinishSystem(System):
    """
    Deactivates the camera. Should run after render systems that obey the camera
    and before render systems that don't (e.g. HUD)
    """
    def draw(self, world: World):
        for (_,) in world.query(Camera):
            rl.end_mode_2d()
            return


def view_rect(world: World) -> rl.Rectangle:
    """
    Get the visible portion of the screen in world coordinates 
    """
    x = 0
    y = 0
    w = rl.get_screen_width()
    h = rl.get_screen_height()
    for (c,) in world.query(Camera):
        x = c.camera.target.x - c.camera.offset.x / c.camera.zoom
        y = c.camera.target.y - c.camera.offset.y / c.camera.zoom
        w /= c.camera.zoom
        h /= c.camera.zoom
        break
    return rl.Rectangle(x, y, w, h)
