'''
Author: Jocelyn Miller, Gaven Behrends
Class Name: Stack, Screen, TitleScreen, OptionsScreen, UpgradeScreen, PauseScreen, and Button
Last Modified: 11.27.26
Modification: Move game screen to its own file
To Do: Upgrades functionality
       Options implimentation/functionality
       Fix `Return to Menu` buttons (they don't work and I'm not sure why)
'''

import pyray as rl
import sys

# Importing GameScreen at file-scope creates circular dependency.
# This function lazily imports it so it can be opened from screens in here.
def start_game(screen_stack):
    from game_screen import GameScreen
    screen_stack.push(GameScreen(screen_stack))

def open_options(screen_stack):
    from options import OptionsScreen
    screen_stack.push(OptionsScreen(screen_stack))

class Stack: # Basic stack implementation using a list as the underlying data structure
  def __init__(self): 
    self.stack = []

  def is_empty(self):
      return self.stack == []

  def reset_to(self, screen):
      self.stack = [screen]  # Replaces the whole stack with just this screen

  def __len__(self): 
    return len(self.stack) 

  def push(self,item): 
    self.stack.append(item)

  def peek(self):
        if self.stack:
            return self.stack[-1]
        return None

  def pop(self): 
    if len(self) == 0: 
      raise Exception("pop() called on empty stack.") 
    return self.stack.pop()

  def __str__(self): 
    return str(self.stack) 

class Screen: # Basic screen class to hold basic screen information that can be overwritten by subclasses
  def __init__(self, screen_stack):
    self.screen_stack = screen_stack # Reference to push/pop other screens
    self.buttons = [] # Shared button container

  def handle_input(self):
  # Default input handling for buttons
    for button in self.buttons:
      button.is_clicked()

  def update(self):
  # Overridden by subclasses if they need active logic.
    pass

  def render(self):
  # Render shared UI elements or base background
    for button in self.buttons:
      button.draw()

class Button: # Basic reusable button class
    def __init__(self, text, action, x, y, width, height):
        self.text = text
        self.action = action  # This is the lambda function!
        self.base_x = x
        self.base_y = y
        self.base_width = width
        self.base_height = height
        self.rec = rl.Rectangle(x, y, width, height)
        
    def draw(self):
        # Scale and re-center button layouts when the window dimensions change.
        self.update_layout()
        # Draw the button rectangle using Raylib
        rl.draw_rectangle_rec(self.rec, rl.LIGHTGRAY)
        rl.draw_rectangle_lines_ex(self.rec, 2, rl.DARKGRAY)
        
        # Draw the text centered on the button
        rl.draw_text(self.text, int(self.rec.x + 20), int(self.rec.y + 15), 20, rl.BLACK)

    def update_layout(self):
        scale_x = rl.get_screen_width() / 800
        scale_y = rl.get_screen_height() / 600
        width = self.base_width * scale_x
        height = self.base_height * scale_y
        x = ((self.base_x + self.base_width / 2) * scale_x) - width / 2
        y = ((self.base_y + self.base_height / 2) * scale_y) - height / 2
        self.rec = rl.Rectangle(x, y, width, height)
        
    def is_clicked(self):
        # Update placement before hit testing so resized screens behave correctly.
        self.update_layout()
        # Check if the mouse is hovering and the left click is pressed
        mouse_pos = rl.get_mouse_position()
        if rl.check_collision_point_rec(mouse_pos, self.rec):
            if rl.is_mouse_button_pressed(rl.MOUSE_BUTTON_LEFT):
                self.action()  # Run the lambda action!
                return True
        return False

class TitleScreen(Screen):
    def __init__(self, screen_stack):
        super().__init__(screen_stack) # Enables inheritence from Screen
        start_btn = Button("Start Game", lambda: start_game(screen_stack), 300, 200, 200, 50)
        upgrade_btn = Button("Upgrades", lambda: screen_stack.push(UpgradeScreen(screen_stack)), 300, 275, 200, 50)
        options_btn = Button("Options", lambda: open_options(screen_stack), 300, 350, 200, 50)
        quit_btn = Button("Quit Game", lambda: exit(), 300, 425, 200, 50)
        
        
        self.buttons = [start_btn, quit_btn, upgrade_btn, options_btn]


    def render(self):
        # 1. Draw vertical gradient background from Green to Light Green
        rl.draw_rectangle_gradient_v(
            0, 0, 
            rl.get_screen_width(), rl.get_screen_height(), 
            rl.DARKGREEN, rl.BROWN
        )
        
        # 2. Draw title text on top of the background
        width = rl.measure_text("Buggy Game", 30)
        x = rl.get_screen_width() // 2 - width // 2
        rl.draw_text("Buggy Game", x, 100, 30, rl.GREEN)
        
        # 3. Call super().render() to draw the buttons on top of everything else
        super().render()
class PauseScreen(Screen):
    def __init__(self, screen_stack):
        super().__init__(screen_stack)
        button_width = 220
        button_x = (800 - button_width) // 2
        panel_y = (600 - 300) // 2
        button_y = panel_y + 85
        resume_btn = Button("Resume Game", screen_stack.pop, button_x, button_y, button_width, 46)
        menu_btn = Button(
            "Main Menu",
            lambda: screen_stack.reset_to(TitleScreen(screen_stack)),
            button_x,
            button_y + 60,
            button_width,
            46,
        )
        upgrade_btn = Button(
            "Upgrades",
            lambda: screen_stack.push(
                UpgradeScreen(screen_stack, return_to_previous=True)
            ),
            button_x,
            button_y + 120,
            button_width,
            46,
        )

        self.buttons = [resume_btn, menu_btn, upgrade_btn]

    def render(self):
        if len(self.screen_stack) > 1:
            self.screen_stack.stack[-2].render()

        screen_width = rl.get_screen_width()
        screen_height = rl.get_screen_height()
        scale_x = screen_width / 800
        scale_y = screen_height / 600
        rl.draw_rectangle(
            0,
            0,
            screen_width,
            screen_height,
            rl.Color(0, 0, 0, 160),
        )

        panel = rl.Rectangle(
            (screen_width - 300 * scale_x) / 2,
            (screen_height - 300 * scale_y) / 2,
            300 * scale_x,
            300 * scale_y,
        )
        rl.draw_rectangle_rec(panel, rl.Color(45, 45, 45, 245))
        rl.draw_rectangle_lines_ex(panel, 2, rl.LIGHTGRAY)

        title = "Paused"
        title_size = round(30 * min(scale_x, scale_y))
        title_x = (screen_width - rl.measure_text(title, title_size)) // 2
        rl.draw_text(
            title,
            title_x,
            int(panel.y + 26 * scale_y),
            title_size,
            rl.WHITE,
        )
        super().render()

class GameOverScreen(Screen):
    def __init__(
        self, screen_stack, message, on_restart, rounds_survived, food_collected
    ):
        super().__init__(screen_stack)

        self.message = message
        self.rounds_survived = rounds_survived
        self.food_collected = food_collected

        def play_again():
            # remove the game-over screen
            screen_stack.pop()

            # restart the existing game
            on_restart()

        self.play_again = play_again 

        self.buttons = [
            Button(
                "Play Again",
                self.play_again,
                300, 250, 200, 50
            ),
            Button(
                "Return to Menu",
                lambda: screen_stack.reset_to(
                    TitleScreen(screen_stack)
                ),
                300, 325, 200, 50
            )
        ]

    def handle_input(self):
        # restart when the player presses r
        if rl.is_key_pressed(rl.KEY_R):
            self.play_again()
            return

        # handle normal button clicks
        super().handle_input()

    def render(self):
        rl.draw_rectangle_gradient_v(
            0, 0,
            rl.get_screen_width(),
            rl.get_screen_height(),
            rl.DARKGREEN,
            rl.BROWN
        )
        width = rl.measure_text(self.message, 40)
        rl.draw_text(self.message, 400 - width // 2, 140, 40, rl.WHITE)
        rounds_text = f"Rounds survived: {self.rounds_survived}"
        rounds_width = rl.measure_text(rounds_text, 24)
        rl.draw_text(rounds_text, 400 - rounds_width // 2, 190, 24, rl.WHITE)
        food_text = f"Food collected: {self.food_collected}"
        food_width = rl.measure_text(food_text, 24)
        rl.draw_text(food_text, 400 - food_width // 2, 220, 24, rl.YELLOW)
        super().render()

class UpgradeScreen(Screen):
    NODE_POSITIONS = {
        "Attack Speed": (400, 310),
        "Damage": (220, 310),
        "Attack Range": (78, 120),
        "Biter Damage": (720, 220),
        "Burner Damage": (78, 320),
        "Burn Duration": (220, 220),
        "Chiller Damage": (78, 420),
        "Freeze Duration": (220, 420),
        "Spitter Damage": (580, 520),
        "Poison Duration": (400, 420),
        "Swarm Speed": (580, 180),
        "Hive Growth": (720, 120),
        "Max Health": (580, 420),
        "Health Regeneration": (720, 400),
        "Round Recovery": (720, 500),
    }
    NODE_WIDTH = 132
    NODE_HEIGHT = 84
    NODE_EFFECTS = {
        "Biter Damage": "+10% damage/level",
        "Burner Damage": "+10% damage/level",
        "Burn Duration": "+1s status/level",
        "Chiller Damage": "+10% damage/level",
        "Freeze Duration": "+1s status/level",
        "Spitter Damage": "+10% damage/level",
        "Poison Duration": "+1s status/level",
        "Health Regeneration": "+1 bug/s per level",
    }

    def __init__(self, screen_stack, return_to_previous=False):
        super().__init__(screen_stack)
        if return_to_previous:
            menu_btn = Button(
                "Return to Game",
                screen_stack.pop,
                300, 500, 200, 50
            )
        else:
            menu_btn = Button(
                "Return to Menu",
                lambda: screen_stack.reset_to(TitleScreen(screen_stack)),
                300, 500, 200, 50
            )
        self.buttons = [menu_btn]

    def _purchase_upgrade(self, upgrade):
        from food import wallet

        purchased, remaining = upgrade.purchase(wallet.stored)
        if purchased:
            wallet.stored = remaining

    def _purchase_round_recovery(self):
        from upgrade_tree import get_upgrade_tree

        self._purchase_upgrade(get_upgrade_tree().round_recovery)

    def _purchase_hive_growth(self):
        from upgrade_tree import get_upgrade_tree

        self._purchase_upgrade(get_upgrade_tree().hive_growth)

    def _get_nodes(self):
        from upgrade_tree import get_upgrade_tree

        nodes = []

        def visit(upgrade):
            nodes.append(upgrade)
            for child in upgrade.children:
                visit(child)

        tree = get_upgrade_tree()
        visit(tree.root)
        return nodes

    def _node_rect(self, upgrade):
        screen_width = rl.get_screen_width()
        screen_height = rl.get_screen_height()
        scale_x = screen_width / 800
        scale_y = screen_height / 600
        center_x, center_y = self.NODE_POSITIONS[upgrade.name]
        width = self.NODE_WIDTH * scale_x
        height = self.NODE_HEIGHT * scale_y
        return rl.Rectangle(
            center_x * scale_x - width / 2,
            center_y * scale_y - height / 2,
            width,
            height,
        )

    def handle_input(self):
        super().handle_input()

        if not rl.is_mouse_button_pressed(rl.MOUSE_BUTTON_LEFT):
            return

        mouse = rl.get_mouse_position()
        for upgrade in self._get_nodes():
            if rl.check_collision_point_rec(mouse, self._node_rect(upgrade)):
                self._purchase_upgrade(upgrade)
                return

    def _draw_node(self, upgrade, rect, stored_food):
        if upgrade.is_maxed():
            fill = rl.Color(48, 64, 87, 245)
            border = rl.SKYBLUE
            status = "Max level"
        elif not upgrade.is_unlocked():
            fill = rl.Color(43, 48, 53, 245)
            border = rl.GRAY
            status = f"Locked: buy {upgrade.parent.name}"
        elif upgrade.can_purchase(stored_food):
            fill = rl.Color(38, 95, 66, 245)
            border = rl.LIME
            status = f"Click to buy: {upgrade.get_cost()}"
        else:
            fill = rl.Color(70, 68, 43, 245)
            border = rl.GOLD
            status = f"Cost: {upgrade.get_cost()} food"

        rl.draw_rectangle_rec(rect, fill)
        rl.draw_rectangle_lines_ex(rect, 2, border)

        scale = min(
            rl.get_screen_width() / 800,
            rl.get_screen_height() / 600,
        )
        text_x = int(rect.x + 7 * scale)
        rl.draw_text(
            upgrade.name,
            text_x,
            int(rect.y + 5 * scale),
            max(1, round(13 * scale)),
            rl.WHITE,
        )
        rl.draw_text(
            f"Lv. {upgrade.level}/{upgrade.max_level}",
            text_x,
            int(rect.y + 23 * scale),
            max(1, round(10 * scale)),
            rl.LIGHTGRAY,
        )
        rl.draw_text(
            self.NODE_EFFECTS.get(upgrade.name, ""),
            text_x,
            int(rect.y + 40 * scale),
            max(1, round(9 * scale)),
            rl.LIGHTGRAY,
        )
        rl.draw_text(
            status,
            text_x,
            int(rect.y + 64 * scale),
            max(1, round(8 * scale)),
            rl.WHITE,
        )

    def render(self):
        rl.draw_rectangle_gradient_v(
            0, 0,
            rl.get_screen_width(), rl.get_screen_height(),
            rl.DARKGREEN, rl.BROWN
        )
        from upgrade_tree import get_upgrade_tree
        from food import wallet

        screen_width = rl.get_screen_width()
        screen_height = rl.get_screen_height()
        scale = min(screen_width / 800, screen_height / 600)
        title = "Upgrade Web"
        title_size = max(1, round(30 * scale))
        rl.draw_text(
            title,
            (screen_width - rl.measure_text(title, title_size)) // 2,
            int(12 * scale),
            title_size,
            rl.GREEN,
        )
        rl.draw_text(
            f"Stored Food: {wallet.stored_food}",
            int(18 * scale),
            int(45 * scale),
            max(1, round(16 * scale)),
            rl.YELLOW,
        )

        tree = get_upgrade_tree()
        nodes = self._get_nodes()
        for upgrade in nodes:
            if upgrade.parent is None:
                continue
            parent_rect = self._node_rect(upgrade.parent)
            rect = self._node_rect(upgrade)
            rl.draw_line(
                int(parent_rect.x + parent_rect.width / 2),
                int(parent_rect.y + parent_rect.height / 2),
                int(rect.x + rect.width / 2),
                int(rect.y + rect.height / 2),
                rl.Color(210, 220, 185, 210),
            )

        for upgrade in nodes:
            self._draw_node(upgrade, self._node_rect(upgrade), wallet.stored_food)

        recovery = tree.round_recovery
        if recovery.is_unlocked():
            heal_status = f"Round heal: {tree.round_heal_percent():g}%"
        else:
            heal_status = "Round heal: unlock Round Recovery"
        rl.draw_text(
            heal_status,
            int(18 * scale),
            int(474 * scale),
            max(1, round(14 * scale)),
            rl.WHITE,
        )
        super().render()
