"""Hive stock, world rendering, and the player hive menu."""

import math

import pyray as rl

from battle import DEFAULT_MIX, Health, HiveHealth, Team, split_bugs
from common import Camera, CameraFollow, Position
from swarm_renderer import BUG_TYPES, swarm_radius
from world import Entity, System, World


class Hive:
    """Home base that stores newly generated bugs for future swarms."""

    RADIUS = 32

    def __init__(self):
        self.bug_stock = {kind: 0 for kind in BUG_TYPES}

    def generate(self, round_number: int, growth_level: int = 0):
        amount = (4 + 2 * growth_level) * round_number
        generated = split_bugs(amount, DEFAULT_MIX)
        for kind, count in generated.items():
            self.bug_stock[kind] += count


class HiveRenderSystem(System):
    def draw(self, world: World):
        hive_query = world.query(Position, Team, Hive, HiveHealth)
        if hive_query is None:
            return
        for position, team, _, health in hive_query:
            color = rl.SKYBLUE if team.name == Team.PLAYER else rl.ORANGE
            rl.draw_circle(int(position.x), int(position.y), Hive.RADIUS, rl.DARKBROWN)
            rl.draw_circle_lines(
                int(position.x), int(position.y), Hive.RADIUS, color
            )
            rl.draw_circle(int(position.x), int(position.y), 8, color)
            rl.draw_text(
                "HIVE",
                int(position.x - 19),
                int(position.y + Hive.RADIUS + 5),
                14,
                color,
            )
            bar_width = 46
            bar_height = 6
            bar = rl.Rectangle(
                position.x - bar_width / 2,
                position.y - Hive.RADIUS - 14,
                bar_width,
                bar_height,
            )
            ratio = max(0.0, min(1.0, health.current / health.max_hp))
            health_bar = rl.Rectangle(
                bar.x,
                bar.y,
                bar_width * ratio,
                bar_height,
            )
            health_color = rl.Color(
                round(255 * (1 - ratio)),
                round(255 * ratio),
                0,
                255,
            )
            rl.draw_rectangle_rec(bar, rl.DARKGRAY)
            rl.draw_rectangle_rec(health_bar, health_color)


class HiveManagementSystem(System):
    """Opens the player hive menu and spawns swarms from selected stock."""

    PANEL_WIDTH = 440
    PANEL_HEIGHT = 420
    ROW_HEIGHT = 48
    MENU_BUTTON = rl.MouseButton.MOUSE_BUTTON_LEFT

    def __init__(self, wallet=None, screen_stack=None):
        if wallet is None:
            from food import wallet as game_wallet
            wallet = game_wallet
        self.wallet = wallet
        self.screen_stack = screen_stack
        self.open_hive: Entity | None = None
        self.selection: dict[str, int] = {}
        self.stock: dict[str, int] = {}
        self._held_button: tuple[str, str] | None = None
        self._held_time = 0.0
        self._repeat_timer = 0.0
        self._near_hives: set[Entity] = set()

    def handle_input(self, world: World, dt: float):
        hive_query = world.query(Entity, Position, Team, Hive, HiveHealth)
        player_hives = {
            Entity(entity): (position, hive, health)
            for entity, position, team, hive, health in hive_query
            if team.name == Team.PLAYER
            and health.current > 0
        } if hive_query is not None else {}
        if self.open_hive not in player_hives:
            self._close()

        nearby_hives = set()
        swarm_query = world.query(Entity, Position, Team, Health)
        if swarm_query is not None:
            for _, swarm_position, team, health in swarm_query:
                if team.name != Team.PLAYER or health.bugs <= 0:
                    continue
                for hive_entity, (hive_position, _, _) in player_hives.items():
                    distance = math.hypot(
                        swarm_position.x - hive_position.x,
                        swarm_position.y - hive_position.y,
                    )
                    if distance <= Hive.RADIUS + swarm_radius(health.bugs):
                        nearby_hives.add(hive_entity)
        newly_approached = nearby_hives - self._near_hives
        self._near_hives = nearby_hives

        mouse = rl.get_mouse_position()
        if self.open_hive is not None:
            self._update_menu_input(world, mouse, dt)
            return

        for entity in nearby_hives:
            if entity in newly_approached:
                self._open(entity, player_hives[entity][1])
                return

        if not rl.is_mouse_button_pressed(self.MENU_BUTTON):
            return

        world_mouse = mouse
        camera_query = world.query(Camera)
        if camera_query is not None:
            for (camera,) in camera_query:
                world_mouse = rl.get_screen_to_world_2d(mouse, camera.camera)
                break
        for entity, (position, hive, _) in player_hives.items():
            if math.hypot(world_mouse.x - position.x,
                          world_mouse.y - position.y) <= Hive.RADIUS:
                self._open(entity, hive)
                break

    def _open(self, entity: Entity, hive: Hive):
        self.open_hive = entity
        self.selection = {kind: 0 for kind in hive.bug_stock}
        self.stock = dict(hive.bug_stock)

    def _update_menu_input(self, world: World, mouse, dt: float):
        panel = self._panel()
        pressed = rl.is_mouse_button_pressed(self.MENU_BUTTON)
        down = rl.is_mouse_button_down(self.MENU_BUTTON)
        button = self._counter_button(mouse, panel)

        if pressed and button is not None:
            self._adjust(button)
            self._held_button = button
            self._held_time = 0.0
            self._repeat_timer = 0.32
            return

        if down and button is not None and button == self._held_button:
            self._held_time += dt
            self._repeat_timer -= dt
            if self._repeat_timer <= 0:
                self._adjust(button)
                interval = max(0.05, 0.32 / (1 + self._held_time * 2))
                self._repeat_timer += interval
            return

        self._held_button = None
        if not pressed:
            return

        if rl.check_collision_point_rec(mouse, panel):
            close = self._close_button(panel)
            if rl.check_collision_point_rec(mouse, close):
                self._close()
                return
            upgrade = self._upgrade_button(panel)
            if (
                self.screen_stack is not None
                and rl.check_collision_point_rec(mouse, upgrade)
            ):
                from stack_screen import UpgradeScreen

                self.screen_stack.push(
                    UpgradeScreen(self.screen_stack, return_to_previous=True)
                )
                return
            confirm = self._confirm_button(panel)
            if rl.check_collision_point_rec(mouse, confirm):
                self._finalize(world)
            return

        self._close()

    def _adjust(self, button: tuple[str, str]):
        if self.open_hive is None:
            return
        direction, kind = button
        if direction == "max":
            self.selection[kind] = self.stock.get(kind, 0)
        elif direction == "increase":
            self.selection[kind] = min(
                self.stock.get(kind, 0), self.selection.get(kind, 0) + 1
            )
        else:
            self.selection[kind] = max(0, self.selection[kind] - 1)

    def _finalize(self, world: World):
        if self.open_hive is None or sum(self.selection.values()) == 0:
            return
        position = world.get(self.open_hive, Position)
        team = world.get(self.open_hive, Team)
        hive = world.get(self.open_hive, Hive)
        health = world.get(self.open_hive, HiveHealth)
        if not isinstance(position, Position) or not isinstance(team, Team):
            self._close()
            return
        if not isinstance(hive, Hive) or not isinstance(health, HiveHealth):
            self._close()
            return
        if health.current <= 0:
            self._close()
            return

        counts = {
            kind: min(count, hive.bug_stock.get(kind, 0))
            for kind, count in self.selection.items()
        }
        total = sum(counts.values())
        if total == 0:
            self._close()
            return

        for kind, count in counts.items():
            hive.bug_stock[kind] -= count

        from swarm_behavior import SwarmBehaviorType
        from swarm_management import spawn_swarm

        spawn_direction = 1 if team.name == Team.PLAYER else -1
        spawn_swarm(
            world,
            position.x + spawn_direction * (Hive.RADIUS + 20),
            position.y,
            team.name,
            behavior=SwarmBehaviorType.IDLE,
            mix=counts,
            bugs=total,
        )
        self._close()

    def _close(self):
        self.open_hive = None
        self.selection = {}
        self.stock = {}
        self._held_button = None
        self._held_time = 0.0
        self._repeat_timer = 0.0

    def _panel(self):
        return rl.Rectangle(
            (rl.get_screen_width() - self.PANEL_WIDTH) / 2,
            (rl.get_screen_height() - self.PANEL_HEIGHT) / 2,
            self.PANEL_WIDTH,
            self.PANEL_HEIGHT,
        )

    @staticmethod
    def _close_button(panel):
        return rl.Rectangle(panel.x + panel.width - 44, panel.y + 12, 30, 30)

    @staticmethod
    def _confirm_button(panel):
        return rl.Rectangle(panel.x + 130, panel.y + 300, 180, 42)

    @staticmethod
    def _upgrade_button(panel):
        return rl.Rectangle(panel.x + 130, panel.y + 352, 180, 42)

    def _counter_button(self, mouse, panel):
        for index, kind in enumerate(BUG_TYPES):
            y = panel.y + 104 + index * self.ROW_HEIGHT
            minus = rl.Rectangle(panel.x + 278, y, 34, 32)
            maximum = rl.Rectangle(panel.x + 318, y, 44, 32)
            plus = rl.Rectangle(panel.x + 368, y, 34, 32)
            if rl.check_collision_point_rec(mouse, minus):
                return ("decrease", kind)
            if rl.check_collision_point_rec(mouse, maximum):
                return ("max", kind)
            if rl.check_collision_point_rec(mouse, plus):
                return ("increase", kind)
        return None

    def draw(self, world: World):
        self._draw_hive_indicator(world)
        if self.open_hive is None:
            return

        hive = world.get(self.open_hive, Hive)
        if not isinstance(hive, Hive):
            return
        panel = self._panel()
        rl.draw_rectangle(0, 0, rl.get_screen_width(), rl.get_screen_height(),
                          rl.Color(0, 0, 0, 130))
        rl.draw_rectangle_rec(panel, rl.Color(42, 42, 42, 250))
        rl.draw_rectangle_lines_ex(panel, 2, rl.LIGHTGRAY)
        rl.draw_text("Hive", int(panel.x + 28), int(panel.y + 18), 24, rl.WHITE)
        close = self._close_button(panel)
        rl.draw_rectangle_rec(close, rl.DARKGRAY)
        rl.draw_text("X", int(close.x + 9), int(close.y + 5), 20, rl.WHITE)
        rl.draw_text(
            f"Collected Food: {self.wallet.collected_food}",
            int(panel.x + 28),
            int(panel.y + 50),
            16,
            rl.YELLOW,
        )
        rl.draw_text(
            f"Stored Food: {self.wallet.stored_food}",
            int(panel.x + 28),
            int(panel.y + 76),
            16,
            rl.YELLOW,
        )

        for index, kind in enumerate(BUG_TYPES):
            y = panel.y + 104 + index * self.ROW_HEIGHT
            available = hive.bug_stock.get(kind, 0)
            selected = self.selection.get(kind, 0)
            rl.draw_text(
                f"{kind.capitalize()}: {selected} / {available}",
                int(panel.x + 28),
                int(y + 7),
                18,
                rl.WHITE,
            )
            for x, width, label in (
                (panel.x + 278, 34, "-"),
                (panel.x + 318, 44, "Max"),
                (panel.x + 368, 34, "+"),
            ):
                button = rl.Rectangle(x, y, width, 32)
                rl.draw_rectangle_rec(button, rl.LIGHTGRAY)
                font_size = 14 if label == "Max" else 22
                label_width = rl.measure_text(label, font_size)
                rl.draw_text(
                    label,
                    int(x + (width - label_width) / 2),
                    int(y + 4),
                    font_size,
                    rl.BLACK,
                )

        confirm = self._confirm_button(panel)
        rl.draw_rectangle_rec(confirm, rl.DARKGREEN)
        rl.draw_text(
            "Create swarm",
            int(confirm.x + 29),
            int(confirm.y + 10),
            20,
            rl.WHITE,
        )
        if self.screen_stack is not None:
            upgrade = self._upgrade_button(panel)
            rl.draw_rectangle_rec(upgrade, rl.DARKBLUE)
            rl.draw_text(
                "Upgrades",
                int(upgrade.x + 47),
                int(upgrade.y + 10),
                20,
                rl.WHITE,
            )

    def _draw_hive_indicator(self, world: World):
        hive_query = world.query(Position, Team, Hive, HiveHealth)
        hives = (
            [
                position
                for position, team, _, health in hive_query
                if team.name == Team.PLAYER and health.current > 0
            ]
            if hive_query is not None
            else []
        )
        if not hives:
            return

        camera_query = world.query(Camera)
        if camera_query is None:
            return
        camera = next((camera for (camera,) in camera_query), None)
        if camera is None:
            return

        player_position = camera.camera.target
        follow_query = world.query(Position, Team, Health, CameraFollow)
        if follow_query is not None:
            for position, team, _, _ in follow_query:
                if team.name == Team.PLAYER:
                    player_position = rl.Vector2(position.x, position.y)
                    break
        target = min(
            hives,
            key=lambda hive: math.hypot(
                hive.x - player_position.x,
                hive.y - player_position.y,
            ),
        )
        screen_target = rl.get_world_to_screen_2d(
            rl.Vector2(target.x, target.y), camera.camera
        )
        center = rl.Vector2(rl.get_screen_width() / 2, rl.get_screen_height() / 2)
        dx = screen_target.x - center.x
        dy = screen_target.y - center.y
        length = math.hypot(dx, dy)
        if length == 0:
            dx, dy, length = 0, -1, 1
        dx /= length
        dy /= length

        half_width = max(1, center.x - 32)
        half_height = max(1, center.y - 64)
        scale = min(
            half_width / abs(dx) if dx else math.inf,
            half_height / abs(dy) if dy else math.inf,
        )
        point = rl.Vector2(center.x + dx * scale, center.y + dy * scale)
        perpendicular = rl.Vector2(-dy, dx)
        rl.draw_circle(
            int(point.x),
            int(point.y),
            15,
            rl.Color(0, 0, 0, 190),
        )
        tip = rl.Vector2(point.x + dx * 18, point.y + dy * 18)
        left = rl.Vector2(
            point.x - dx * 12 + perpendicular.x * 11,
            point.y - dy * 12 + perpendicular.y * 11,
        )
        right = rl.Vector2(
            point.x - dx * 12 - perpendicular.x * 11,
            point.y - dy * 12 - perpendicular.y * 11,
        )
        rl.draw_triangle(tip, left, right, rl.SKYBLUE)
