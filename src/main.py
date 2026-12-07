'''
Author: Jocelyn Miller, Cooper Fish, Gaven Behrends
Last Modified: 11.27.26
Modification: Move game screen out to own file
Purpose: Run the screen stack
'''

import pyray as rl
import stack_screen
from stack_screen import Stack, TitleScreen
from options import window_settings

from game_screen import GameScreen

BattleGameScreen = GameScreen

def main():
    # Initialize Raylib window
    window_width, window_height = window_settings.size
    rl.init_window(window_width, window_height, "Buggy Game")
    rl.set_target_fps(60)

    # Instantiate the stack and seed it with the Title Screen
    stack = Stack()
    stack.push(TitleScreen(stack))

    try:
        while not rl.window_should_close() and not stack.is_empty():
            # rl.get_screen_width/height is not reliable for all display
            # configs. Mouse scale should be based on configured size rather
            # than what raylib reports.
            rl.set_mouse_scale(
                rl.get_render_width() / window_settings.size[0],
                rl.get_render_height() / window_settings.size[1]
            )
            stack.peek().handle_input()
            # A button can change the active screen before this frame is drawn.
            current_screen = stack.peek()
            if current_screen is None:
                break
            current_screen.update()

            rl.begin_drawing()
            rl.clear_background(rl.RAYWHITE)
            current_screen.render()
            rl.end_drawing()
    finally:
        rl.close_window()

if __name__ == "__main__":
    main()
