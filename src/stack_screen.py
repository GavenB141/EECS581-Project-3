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
        options_btn = Button("Options", lambda: screen_stack.push(OptionsScreen(screen_stack)), 300, 350, 200, 50)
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
        rl.draw_text("Bug Game", 280, 100, 30, rl.GREEN)
        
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
    def __init__(self, screen_stack, return_to_previous=False):
        super().__init__(screen_stack) # Enables inheritence from Screen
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
        purchase_btn = Button(
            "Buy Round Recovery",
            self._purchase_round_recovery,
            300, 180, 200, 50
        )
        hive_growth_btn = Button(
            "Buy Hive Growth",
            self._purchase_hive_growth,
            300, 240, 200, 50
        )
        self.buttons = [purchase_btn, hive_growth_btn, menu_btn]

    def _purchase_round_recovery(self):
        from food import wallet
        from upgrade_tree import get_upgrade_tree

        recovery = get_upgrade_tree().round_recovery
        purchased, remaining = recovery.purchase(wallet.stored_food)
        if purchased:
            wallet.stored_food = remaining

    def _purchase_hive_growth(self):
        from food import wallet
        from upgrade_tree import get_upgrade_tree

        growth = get_upgrade_tree().hive_growth
        purchased, remaining = growth.purchase(wallet.stored_food)
        if purchased:
            wallet.stored_food = remaining


    def render(self):
        # 1. Draw vertical gradient background from Green to Light Green
        rl.draw_rectangle_gradient_v(
            0, 0, 
            rl.get_screen_width(), rl.get_screen_height(), 
            rl.DARKGREEN, rl.BROWN
        )
        
        # 2. Draw title text on top of the background
        rl.draw_text("Upgrades", 280, 100, 30, rl.GREEN)

        from upgrade_tree import get_upgrade_tree
        from food import wallet
        recovery = get_upgrade_tree().round_recovery
        growth = get_upgrade_tree().hive_growth
        if recovery.is_maxed():
            status = "Round Recovery: Max level"
        else:
            status = (
                f"Round Recovery: Lv. {recovery.level}/{recovery.max_level} "
                f"(Cost: {recovery.get_cost()})"
            )
        rl.draw_text(status, 220, 320, 20, rl.WHITE)
        rl.draw_text(
            f"Round heal: {get_upgrade_tree().round_heal_percent():g}%",
            220, 350, 20, rl.WHITE
        )
        growth_status = (
            "Hive Growth: Max level"
            if growth.is_maxed()
            else (
                f"Hive Growth: Lv. {growth.level}/{growth.max_level} "
                f"(Cost: {growth.get_cost()})"
            )
        )
        rl.draw_text(growth_status, 220, 380, 20, rl.WHITE)
        rl.draw_text(
            f"Stored Food: {wallet.stored_food}", 220, 410, 20, rl.YELLOW
        )

        # 3. Call super().render() to draw the buttons on top of everything else
        super().render()

    # Add method for implimenting upgrade tree and buttons here


# Import the separately organized Options screen after stack classes are defined.
# This avoids a circular module dependency while keeping Options available to menus.
from options import OptionsScreen
