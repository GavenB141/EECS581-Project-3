"""Hive stock, health, food banking, and the player hive menu."""
import math

import pyray as rl

from battle import Health, HiveHealth, Team
from bug_stats import BUG_COLORS,BUG_STATS,recruitment_cost
from common import Camera, CameraFollow, Position
from food import carried_food
from difficulty import difficulty_settings
from swarm_renderer import swarm_radius
from upgrade_tree import get_upgrade_tree
from world import Entity, System, World

BUG_TYPES = tuple(BUG_COLORS)
EVOLUTION_COSTS = {
    "burner": 3,
    "chiller": 4,
    "spitter": 5,
}


class Hive:
    """Home base that stores newly generated bugs for future swarms."""

    RADIUS = 32
    BASE_GENERATION_RATE = 0.5

    def __init__(self, kind="biter", radius=RADIUS):
        self.kind = kind
        self.radius = radius
        self.bug_stock = {kind: 0 for kind in BUG_TYPES}
        self.progress = 0.0

    def grow(self, dt, rate):
        self.progress += rate * dt
        whole = int(self.progress)
        self.progress -= whole
        self.bug_stock[self.kind] += whole

    def can_evolve(self, kind, wallet, reserved_biters=0):
        """Check whether a biter can evolve."""
        return (
            kind in EVOLUTION_COSTS
            and self.bug_stock["biter"] > reserved_biters
            and wallet.stored_food >= EVOLUTION_COSTS[kind]
        )

    def evolve(self, kind, wallet, reserved_biters=0):
        """Convert one biter into a specialized bug."""
        if not self.can_evolve(kind, wallet, reserved_biters):
            return False

        if not wallet.spend(EVOLUTION_COSTS[kind]):
            return False

        self.bug_stock["biter"] -= 1
        self.bug_stock[kind] += 1

        return True

    


def hive_gen_rate(team, round_number):
    rate = Hive.BASE_GENERATION_RATE * (1 + 0.25 * (round_number - 1))
    if team == Team.PLAYER:
        growth = get_upgrade_tree().hive_growth
        rate *= 1 + 0.25 * (growth.level if growth is not None else 0)
    else:
        rate = difficulty_settings.scale_generation(rate)
    return rate


def spawn_hive(world, x, y, radius=Hive.RADIUS, team=Team.PLAYER):
    entity = world.create_entity()
    world.add(entity, Position(x, y))
    world.add(entity, Team(team))
    world.add(entity, Hive(radius))
    world.add(entity, HiveHealth())
    return entity


class HiveRenderSystem(System):
    def draw(self, world):
        for position, team, hive, health in world.query(
            Position, Team, Hive, HiveHealth
        ):
            color = rl.SKYBLUE if team.name == Team.PLAYER else rl.ORANGE
            rl.draw_circle(
                int(position.x), int(position.y), hive.radius, rl.DARKBROWN
            )
            rl.draw_circle_lines(
                int(position.x), int(position.y), hive.radius, BUG_COLORS[hive.kind]
            )
            rl.draw_circle(int(position.x), int(position.y), 8, color)
            rl.draw_text(
                "HIVE",
                int(position.x - 19),
                int(position.y + hive.radius + 5),
                14,
                color,
            )
            bar = rl.Rectangle(
                position.x - 23, position.y - hive.radius - 14, 46, 6
            )
            ratio = max(0.0, min(1.0, health.current / health.max_hp))
            health_bar = rl.Rectangle(bar.x, bar.y, bar.width * ratio, bar.height)
            rl.draw_rectangle_rec(bar, rl.DARKGRAY)
            rl.draw_rectangle_rec(
                health_bar,
                rl.Color(round(255 * (1 - ratio)), round(255 * ratio), 0, 255),
            )


class HiveSystem(System):
    """Deposit carried player food at a friendly hive and show a brief notice."""

    POPUP_TIME = 1.2

    def __init__(self, wallet, round_number):
        self.wallet = wallet
        self.round_number = round_number
        self.popup_amount = 0
        self.popup_pos = (0, 0)
        self.popup_timer = 0.0
        self._last_stored = wallet.run_stored

    def run(self, world, dt):
        self.popup_timer = max(0.0, self.popup_timer - dt)
        hives = list(world.query(Position, Team, Hive, HiveHealth))
        # Generate bugs
        for (_, team, hive, _) in hives:
            assert isinstance(hive, Hive)
            hive.grow(dt, hive_gen_rate(team, self.round_number))
        for entity, position, team, health in world.query(
            Entity, Position, Team, Health
        ):
            if team.name != Team.PLAYER or health.bugs <= 0:
                continue
            for hive_position, hive_team, hive, hive_health in hives:
                if hive_team.name != Team.PLAYER or hive_health.current <= 0:
                    continue
                reach = hive.radius + swarm_radius(health.bugs)
                if math.hypot(
                    position.x - hive_position.x,
                    position.y - hive_position.y,
                ) <= reach:
                    amount = self.wallet.deposit(world, entity)
                    if amount:
                        self.popup_amount = amount
                        self.popup_pos = (hive_position.x, hive_position.y)
                        self.popup_timer = self.POPUP_TIME
                    break
        if self.wallet.run_stored > self._last_stored:
            self.popup_amount = self.wallet.run_stored - self._last_stored
            player_hive = next(
                (
                    position
                    for position, team, _, health in hives
                    if team.name == Team.PLAYER and health.current > 0
                ),
                None,
            )
            if player_hive is not None:
                self.popup_pos = (player_hive.x, player_hive.y)
            self.popup_timer = self.POPUP_TIME
        self._last_stored = self.wallet.run_stored

    def draw(self, world):
        if self.popup_timer <= 0:
            return
        progress = 1 - self.popup_timer / self.POPUP_TIME
        text = f"+{self.popup_amount} stored"
        width = rl.measure_text(text, 22)
        x, y = self.popup_pos
        rl.draw_text(
            text,
            int(x - width / 2),
            int(y - 100 - progress * 40),
            22,
            rl.Color(255, 230, 80, int(255 * (1 - progress))),
        )


class HiveManagementSystem(System):
    """Opens the player hive menu and spawns swarms from selected stock."""

    PANEL_WIDTH = 440
    PANEL_HEIGHT = 480
    ROW_HEIGHT = 48
    MENU_BUTTON = rl.MouseButton.MOUSE_BUTTON_LEFT

    def __init__(self, wallet=None, screen_stack=None):
        if wallet is None:
            from food import wallet as game_wallet
            wallet = game_wallet
        self.wallet = wallet
        self.screen_stack = screen_stack
        self.open_hive = None
        self.selection = {}
        self.stock = {}
        self._near_hives = set()
        self._held_button = None
        self._held_time = 0.0
        self._repeat_timer = 0.0

    def handle_input(self, world, dt):
        hives = {
            Entity(entity): (position, hive)
            for entity, position, team, hive, health in world.query(
                Entity, Position, Team, Hive, HiveHealth
            )
            if team.name == Team.PLAYER and health.current > 0
        }
        if self.open_hive not in hives:
            self._close()

        nearby = set()

        from swarm_behavior import SwarmBehaviorType  # local import
        for _, position, team, health, behavior in world.query(
            Entity, Position, Team, Health, SwarmBehaviorType
        ):
            if (
                team.name != Team.PLAYER or health.bugs <= 0
                or behavior != SwarmBehaviorType.KEYBOARD_CONTROL
            ):
                continue
            for entity, (hive_position, hive) in hives.items():
                if math.hypot(
                    position.x - hive_position.x, position.y - hive_position.y
                ) <= hive.radius + swarm_radius(health.bugs):
                    nearby.add(entity)
        newly_nearby = nearby - self._near_hives
        self._near_hives = nearby

        mouse = rl.get_mouse_position()
        if self.open_hive is not None:
            self._update_menu_input(world, mouse, dt)
            return
        if newly_nearby:
            entity = next(iter(newly_nearby))
            self._open(entity, hives[entity][1])
            return
        if not rl.is_mouse_button_pressed(self.MENU_BUTTON):
            return
        world_mouse = mouse
        camera = next((camera for (camera,) in world.query(Camera)), None)
        if camera is not None:
            world_mouse = rl.get_screen_to_world_2d(mouse, camera.camera)
        for entity, (position, hive) in hives.items():
            if math.hypot(world_mouse.x - position.x, world_mouse.y - position.y) <= hive.radius:
                self._open(entity, hive)
                break

    def _open(self, entity, hive):
        self.open_hive = entity
        self.selection = {kind: 0 for kind in hive.bug_stock}
        self.stock = dict(hive.bug_stock)

    def _close(self):
        self.open_hive = None
        self.selection = {}
        self.stock = {}
        self._held_button = None
        self._held_time = 0.0
        self._repeat_timer = 0.0

    def _adjust(self, button):
        if self.open_hive is None:
            return
        direction, kind = button
        if direction == "max":
            # As many as stock and food allow, after the other selections
            others = {k: n for k, n in self.selection.items() if k != kind}
            budget = self.wallet.stored_food - recruitment_cost(others)
            cost = BUG_STATS[kind].cost
            affordable = budget // cost if cost > 0 else self.stock.get(kind, 0)
            self.selection[kind] = max(0, min(self.stock.get(kind, 0), affordable))
        elif direction == "increase":
            self.selection[kind] = min(
                self.stock.get(kind, 0), self.selection.get(kind, 0) + 1
            )
        else:
            self.selection[kind] = max(0, self.selection.get(kind, 0) - 1)

    def _update_menu_input(self, world, mouse, dt):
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
                self._repeat_timer += max(0.05, 0.32 / (1 + self._held_time * 2))
            return
        self._held_button = None
        if not pressed:
            return

        # Handle evolution button clicks.
        for kind, rect in self._evolution_buttons(panel):
            if rl.check_collision_point_rec(mouse, rect):
                self._evolve(world, kind)
                return

        if rl.check_collision_point_rec(mouse, panel):
            if rl.check_collision_point_rec(mouse, self._close_button(panel)):
                self._close()
            elif (
                self.screen_stack is not None
                and rl.check_collision_point_rec(mouse, self._upgrade_button(panel))
            ):
                from stack_screen import UpgradeScreen
                self.screen_stack.push(
                    UpgradeScreen(self.screen_stack, return_to_previous=True)
                )
            elif rl.check_collision_point_rec(mouse, self._confirm_button(panel)):
                self._finalize(world)
            return
        self._close()

    def _finalize(self, world):
        if self.open_hive is None or sum(self.selection.values()) == 0:
            return
        position = world.get(self.open_hive, Position)
        team = world.get(self.open_hive, Team)
        hive = world.get(self.open_hive, Hive)
        health = world.get(self.open_hive, HiveHealth)
        if (
            not isinstance(position, Position)
            or not isinstance(team, Team)
            or not isinstance(hive, Hive)
            or not isinstance(health, HiveHealth)
            or health.current <= 0
        ):
            self._close()
            return
        counts = {
            kind: min(count, hive.bug_stock.get(kind, 0))
            for kind, count in self.selection.items()
        }
        total = sum(counts.values())
        if total <= 0:
            self._close()
            return

        # calculate and charge the recruitment cost.
        cost = recruitment_cost(counts)

        if not self.wallet.spend(cost):
            return

        for kind, count in counts.items():
            hive.bug_stock[kind] -= count
        from swarm_behavior import SwarmBehaviorType
        from swarm_management import spawn_swarm
        direction = 1 if team.name == Team.PLAYER else -1
        spawn_swarm(
            world,
            position.x + direction * (Hive.RADIUS + 20),
            position.y,
            team.name,
            behavior=SwarmBehaviorType.IDLE,
            mix=counts,
            bugs=total,
        )
        self._close()
    def _unlocked_evolutions(self, world):
        """Find specialized variants unlocked through conquest."""
        return {
            hive.kind
            for team, hive, health in world.query(
                Team, Hive, HiveHealth
            )
            if team.name == Team.PLAYER
            and health.current > 0
        }

    def _evolution_buttons(self, panel):
        """Generate buttons for each specialized bug."""
        for index, kind in enumerate(EVOLUTION_COSTS):
            rect = rl.Rectangle(
                panel.x + 28 + index * 128,
                panel.y + 425,
                122,
                34
            )
            yield kind, rect

    def _evolve(self, world, kind):
        """Evolve a bug in the currently opened hive."""
        hive = world.get(self.open_hive, Hive)

        if not isinstance(hive, Hive):
            return

        if kind not in self._unlocked_evolutions(world):
            return

        reserved = self.selection.get("biter", 0)

        if hive.evolve(kind, self.wallet, reserved):
            self.stock = dict(hive.bug_stock)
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
            for direction, rect in (
                ("decrease", rl.Rectangle(panel.x + 278, y, 34, 32)),
                ("max", rl.Rectangle(panel.x + 318, y, 44, 32)),
                ("increase", rl.Rectangle(panel.x + 368, y, 34, 32)),
            ):
                if rl.check_collision_point_rec(mouse, rect):
                    return direction, kind
        return None

    def draw(self, world):
        self._draw_hive_indicator(world)
        if self.open_hive is None:
            return
        hive = world.get(self.open_hive, Hive)
        if not isinstance(hive, Hive):
            return
        panel = self._panel()
        rl.draw_rectangle(
            0, 0, rl.get_screen_width(), rl.get_screen_height(),
            rl.Color(0, 0, 0, 130),
        )
        rl.draw_rectangle_rec(panel, rl.Color(42, 42, 42, 250))
        rl.draw_rectangle_lines_ex(panel, 2, rl.LIGHTGRAY)
        rl.draw_text("Hive", int(panel.x + 28), int(panel.y + 18), 24, rl.WHITE)
        close = self._close_button(panel)
        rl.draw_rectangle_rec(close, rl.DARKGRAY)
        rl.draw_text("X", int(close.x + 9), int(close.y + 5), 20, rl.WHITE)
        rl.draw_text(
            f"Carried Food: {carried_food(world)}",
            int(panel.x + 28), int(panel.y + 50), 16, rl.YELLOW,
        )
        rl.draw_text(
            f"Stored Food: {self.wallet.stored_food}",
            int(panel.x + 28), int(panel.y + 76), 16, rl.YELLOW,
        )
        for index, kind in enumerate(BUG_TYPES):
            if hive.bug_stock.get(kind, 0) == 0 and kind != hive.kind:
                continue
            y = panel.y + 104 + index * self.ROW_HEIGHT
            rl.draw_text(
                f"{kind.capitalize()}: {self.selection.get(kind, 0)} / "
                f"{hive.bug_stock.get(kind)} "
                f"({BUG_STATS[kind].cost} food)",
                int(panel.x + 28), int(y + 7), 16, BUG_COLORS[kind],
            )
            for x, width, label in (
                (panel.x + 278, 34, "-"),
                (panel.x + 318, 44, "Max"),
                (panel.x + 368, 34, "+"),
            ):
                button = rl.Rectangle(x, y, width, 32)
                rl.draw_rectangle_rec(button, rl.LIGHTGRAY)
                size = 14 if label == "Max" else 22
                label_width = rl.measure_text(label, size)
                rl.draw_text(
                    label, int(x + (width - label_width) / 2),
                    int(y + 4), size, rl.BLACK,
                )
        # display recruitment cost.
        cost = recruitment_cost(self.selection)
        affordable = self.wallet.stored_food >= cost

        cost_text = f"Total cost: {cost} food"

        if not affordable:
            cost_text += " (Not enough food)"

        rl.draw_text(
            cost_text,
            int(panel.x + 28),
            int(panel.y + 282),
            16,
            rl.YELLOW if affordable else rl.RED
        )

        confirm = self._confirm_button(panel)

        rl.draw_rectangle_rec(
            confirm,
            rl.DARKGREEN if affordable and cost > 0 else rl.DARKGRAY
        )
        rl.draw_text(
            "Create swarm", int(confirm.x + 29), int(confirm.y + 10), 20, rl.WHITE
        )
        if self.screen_stack is not None:
            upgrade = self._upgrade_button(panel)
            rl.draw_rectangle_rec(upgrade, rl.DARKBLUE)
            rl.draw_text(
                "Upgrades", int(upgrade.x + 47), int(upgrade.y + 10), 20, rl.WHITE
            )
        # Display evolution controls.
        rl.draw_text(
            "Evolve 1 unselected biter (food)",
            int(panel.x + 28),
            int(panel.y + 402),
            16,
            rl.WHITE
        )

        unlocked = self._unlocked_evolutions(world)
        reserved = self.selection.get("biter", 0)

        for kind, rect in self._evolution_buttons(panel):
            available = (
                kind in unlocked
                and hive.can_evolve(
                    kind, self.wallet, reserved
                )
            )

            rl.draw_rectangle_rec(
                rect,
                rl.DARKGREEN if available else rl.DARKGRAY
            )

            if kind not in unlocked:
                label = f"{kind.capitalize()}: Locked"
            else:
                label = (
                    f"{kind.capitalize()} "
                    f"({EVOLUTION_COSTS[kind]})"
                )

            width = rl.measure_text(label, 14)

            rl.draw_text(
                label,
                int(rect.x + (rect.width - width) / 2),
                int(rect.y + 10),
                14,
                rl.WHITE
            )

    def _draw_hive_indicator(self, world):
        hives = [
            position for position, team, _, health in world.query(
                Position, Team, Hive, HiveHealth
            )
            if team.name == Team.PLAYER and health.current > 0
        ]
        camera = next((camera for (camera,) in world.query(Camera)), None)
        if not hives or camera is None:
            return
        player_position = camera.camera.target
        for position, team, _, _ in world.query(
            Position, Team, Health, CameraFollow
        ):
            if team.name == Team.PLAYER:
                player_position = rl.Vector2(position.x, position.y)
                break
        target = min(
            hives,
            key=lambda hive: math.hypot(
                hive.x - player_position.x, hive.y - player_position.y
            ),
        )
        screen_target = rl.get_world_to_screen_2d(
            rl.Vector2(target.x, target.y), camera.camera
        )
        center = rl.Vector2(
            rl.get_screen_width() / 2, rl.get_screen_height() / 2
        )
        dx, dy = screen_target.x - center.x, screen_target.y - center.y
        length = math.hypot(dx, dy)
        if length == 0:
            dx, dy, length = 0, -1, 1
        dx, dy = dx / length, dy / length
        scale = min(
            max(1, center.x - 32) / abs(dx) if dx else math.inf,
            max(1, center.y - 64) / abs(dy) if dy else math.inf,
        )
        point = rl.Vector2(center.x + dx * scale, center.y + dy * scale)
        perpendicular = rl.Vector2(-dy, dx)
        rl.draw_circle(int(point.x), int(point.y), 15, rl.Color(0, 0, 0, 190))
        rl.draw_triangle(
            rl.Vector2(point.x + dx * 18, point.y + dy * 18),
            rl.Vector2(
                point.x - dx * 12 + perpendicular.x * 11,
                point.y - dy * 12 + perpendicular.y * 11,
            ),
            rl.Vector2(
                point.x - dx * 12 - perpendicular.x * 11,
                point.y - dy * 12 - perpendicular.y * 11,
            ),
            rl.SKYBLUE,
        )
