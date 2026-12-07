import pyray as rl
from stack_screen import Button, Screen, TitleScreen
from difficulty import difficulty_settings

# Window presets keep the game layout predictable instead of allowing arbitrary sizes.
WINDOW_SIZES = (
    (640, 480),
    (800, 600),
    (960, 720),
    (1200, 900),
    (1440, 1080),
    (1680, 1260),
    (1920, 1440),
)


class WindowSettings:
    def __init__(self):
        # Default to 800x600
        self.index = 1

    @property
    def size(self):
        # Return the width and height for the currently selected preset.
        return WINDOW_SIZES[self.index]

    def decrease(self):
        # Move one preset lower without going below the smallest size.
        self.index = max(0, self.index - 1)
        return self.size

    def increase(self):
        # Move one preset higher without going above the largest size.
        self.index = min(len(WINDOW_SIZES) - 1, self.index + 1)
        return self.size

    def set_index(self, index):
        # Clamp slider values so they always select a valid window preset.
        self.index = max(0, min(len(WINDOW_SIZES) - 1, round(index)))
        return self.size


window_settings = WindowSettings()


class DisplaySettings:
    def __init__(self):
        self.show_player_stats = True


display_settings = DisplaySettings()


def resize_window(index):
    """Apply a selected preset and update the actual Raylib window."""
    width, height = window_settings.set_index(index)
    rl.set_window_size(width, height)


class OptionsScreen(Screen):
    def __init__(self, screen_stack):
        # Call the shared Screen base so standard button rendering and input work.
        super().__init__(screen_stack)

        # Build the menu controls relative to the center of the current window.
        screen_width = rl.get_screen_width()
        screen_height = rl.get_screen_height()
        center_x = (screen_width - 220) // 2
        menu_btn = Button(
            "Return to Menu",
            lambda: screen_stack.reset_to(TitleScreen(screen_stack)),
            290,
            520,
            220,
            50,
        )
        easy_btn = Button(
            "Easy",
            lambda: difficulty_settings.set_mode("Easy"),
            170,400,140,45
        )

        normal_btn = Button(
            "Normal",
            lambda: difficulty_settings.set_mode("Normal"),
            330,400,140,45
        )

        hard_btn = Button(
            "Hard",
            lambda: difficulty_settings.set_mode("Hard"),
            490,400,140,45
        )
        self.player_stats_button = Button(
            self._player_stats_button_text(),
            self._toggle_player_stats,
            290,
            460,
            220,
            40,
        )

        self.buttons = [
            menu_btn,
            easy_btn,
            normal_btn,
            hard_btn,
            self.player_stats_button,
        ]

        self._selected_index: int = window_settings.index 
        
        # Track whether the player is dragging the custom window-size slider.
        self.dragging_slider = False
        self.slider_rect = None

    @staticmethod
    def _player_stats_button_text():
        state = "On" if display_settings.show_player_stats else "Off"
        return f"Player Stats: {state}"

    def _toggle_player_stats(self):
        display_settings.show_player_stats = not display_settings.show_player_stats
        self.player_stats_button.text = self._player_stats_button_text()

    def handle_input(self):
        # Process the menu button and slider interaction each frame.
        super().handle_input()
        mouse = rl.get_mouse_position()

        if self.slider_rect is not None:
            if rl.is_mouse_button_pressed(rl.MOUSE_BUTTON_LEFT):
                if rl.check_collision_point_rec(mouse, self.slider_rect):
                    self.dragging_slider = True
            if rl.is_mouse_button_down(rl.MOUSE_BUTTON_LEFT) and self.dragging_slider:
                left = self.slider_rect.x
                width = self.slider_rect.width
                fraction = max(0.0, min(1.0, (mouse.x - left) / width))
                # Wait until release to apply the change
                self._selected_index = round(fraction * (len(WINDOW_SIZES) - 1))
            if rl.is_mouse_button_released(rl.MOUSE_BUTTON_LEFT):
                self.dragging_slider = False
                resize_window(self._selected_index)

    def update(self):
        pass

    def render(self):
        # Draw the options background and center its content responsively.
        screen_width = rl.get_screen_width()
        screen_height = rl.get_screen_height()
        rl.draw_rectangle_gradient_v(
            0,
            0,
            screen_width,
            screen_height,
            rl.DARKGREEN,
            rl.BROWN,
        )

        title = "Options"
        title_width = rl.measure_text(title, 30)
        rl.draw_text(
            title,
            (screen_width - title_width) // 2,
            100,
            30,
            rl.GREEN,
        )

        width, height = WINDOW_SIZES[self._selected_index]
        size_text = f"Window Size: {width} x {height}"
        size_width = rl.measure_text(size_text, 20)
        rl.draw_text(
            size_text,
            (screen_width - size_width) // 2,
            screen_height // 2 - 70,
            20,
            rl.WHITE,
        )

        # Draw a custom slider with one stop for each supported window preset.
        slider_width = min(400, screen_width - 80)
        slider_x = (screen_width - slider_width) // 2
        slider_y = screen_height // 2
        self.slider_rect = rl.Rectangle(slider_x, slider_y, slider_width, 24)

        rl.draw_rectangle_rec(self.slider_rect, rl.LIGHTGRAY)
        rl.draw_rectangle_lines_ex(self.slider_rect, 2, rl.DARKGRAY)

        fraction = self._selected_index / (len(WINDOW_SIZES) - 1)
        knob_x = slider_x + fraction * slider_width
        rl.draw_circle(int(knob_x), int(slider_y + 12), 14, rl.WHITE)
        rl.draw_circle_lines(int(knob_x), int(slider_y + 12), 14, rl.DARKGREEN)

        # display the currently selected difficulty
        difficulty_text = f"Difficulty = {difficulty_settings.mode}" 
        text_width = rl.measure_text(difficulty_text, 20)   
        rl.draw_text(
            difficulty_text,
            (screen_width - text_width) // 2,
            int(screen_height * 0.59),
            20,
            rl.WHITE
        )
        super().render()
