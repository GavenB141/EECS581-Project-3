# Architecture Breakdown

## Goal: Discuss the purpose of each file, class, and associated function to clarify how the program works

---

## main.py

Runs the Raylib application and creates the top-level screen stack.

* `main` - Initializes the configured game window and target frame rate, creates the first `Stack`, pushes the title screen, and loops through input, update, drawing, and cleanup until the window closes or the stack empties. It applies mouse scaling to keep input aligned with the selected window preset and closes Raylib when the loop ends.
* `BattleGameScreen` - A compatibility alias for `GameScreen`, preserving the previous game-screen name for callers.

---

## world.py

Provides the entity-component-system (ECS) container used by the game.

* `Entity` - An integer-like alias that identifies an entity and allows a component table to store and retrieve that entity's components.

* `System`
  * `run` - Default update hook for systems that process components.
  * `draw` - Default rendering hook for systems that draw components.

* `World`
  * `__init__` - Initializes component storage, the next entity width, reusable deleted entity IDs, and the ordered system list.
  * `register_system` - Appends a system to the update/render schedule.
  * `update` - Calls every registered system's `run` method in registration order.
  * `render` - Calls every registered system's `draw` method in registration order.
  * `create_entity` - Reuses a deleted entity ID when available or allocates a new entity ID and extends component arrays.
  * `delete_entity` - Removes every component belonging to an entity and makes its ID reusable.
  * `add` - Adds or replaces a component of a specific type for a valid entity.
  * `remove` - Removes a component type from an entity.
  * `get` - Retrieves one component type from an entity, or `None` when it is absent.
  * `query` - Yields component tuples for entities containing every requested component type. Passing `Entity` includes that entity ID in the tuple.

---

## common.py

Contains general-purpose movement and camera components and systems shared across the game.

* `Position`
  * `__init__` - Stores an entity's x and y world coordinates.

* `Velocity`
  * `__init__` - Stores an entity's x and y velocity values.

* `MovementSystem`
  * `__init__` - Stores the arena movement bounds.
  * `run` - Applies velocity to positions and clamps each position to the arena bounds.

* `Camera`
  * `__init__` - Creates a `Camera2D`, sets its zoom, and supplies the shared state used for world-to-screen rendering.

* `CameraFollow`
  * `__init__` - Stores a timestamp used to determine which requested camera target is newest.

* `CameraSetupSystem`
  * `run` - Centers the camera on the screen and smoothly moves its target toward the newest player swarm marked with `CameraFollow`.
  * `draw` - Begins Raylib's 2D camera mode for later world-space drawing.
  * `_follow` - Finds and resolves competing `CameraFollow` components, removes stale follow targets, and returns the newest swarm position.

* `CameraFinishSystem`
  * `draw` - Ends Raylib's 2D camera mode after world-space systems have rendered.

* `view_rect` - Calculates and returns the world-coordinate rectangle currently visible to the camera.

---

## battle.py

Defines combat data, team identity, swarm and hive health, attack properties, status effects, and combat resolution.

* `Team`
  * `__init__` - Stores a team's name, using the module constants for player or AI.

* `split_bugs` - Divides a total bug count across weighted bug types, assigns whole bug counts, and distributes remainder bugs by weighted precision.

* `Health`
  * `__init__` - Stores maximum bugs, the default mix, initial bug counts, status state, and damage-over-time timers.
  * `bugs` getter/setter - Computes the live bug total from per-type counts and replaces counts with a zero-bounded bug total.
  * `max_hp` getter/setter - Exposes `max_bugs` through the health interface.
  * `current` getter/setter - Provides a generic current-health alias backed by `bugs`.

* `HiveHealth`
  * `__init__` - Stores maximum and current hive durability.

* `Attack`
  * `__init__` - Stores direct hive damage, attack range, and cooldown state.

* `FoodDrop`
  * `__init__` - Stores the collected-food reward an enemy swarm gives when defeated.

* `BattleSystem`
  * `__init__` - Stores the optional projectile renderer and active shots.
  * `run` - Advances status effects and projectile timers, attacks opposing swarms and hives, drops carried food on defeat, and deletes defeated swarms.
  * `draw` - Draws configured attack ranges.
  * `_hit` - Applies a direct hit, difficulty-scaled enemy damage, elemental effects, curing, and fire or poison state changes.
  * `_apply` - Initializes or updates a swarm's status effect and damage-over-time timer.

---

## swarm_behavior.py

Implements swarm movement behaviors, targeting, merging, and food carrying.

* `Movement`
  * `__init__` - Stores the swarm's base movement speed.

* `HoldPoint`
  * `__init__` - Stores the world position where a hold behavior waits.

* `SwarmBehaviorType` - Enumerates idle, chase, hold, keyboard-control, and gather behavior modes.

* `SwarmBehaviorSystem`
  * `run` - Resolves idle, chase, hold, gather, and keyboard behaviors for matching swarms.
  * `_idle` - Keeps idle swarms still or moving toward nearby friendly swarms and merges overlapping idle swarms.
  * `_chase` - Prioritizes opposing live swarms, then opposing live hives, and assigns a safe chase velocity.
  * `_hold` - Creates or retrieves a hold point and moves toward it unless an enemy enters the hold notice range.
  * `_gather` - Finds nearby food, carries it with the swarm, and returns it to a hive.
  * `_keyboard` - Converts current keyboard direction keys into normalized player movement velocity.

* `merge_swarms` - Copies bug counts and particles from a merging swarm into a destination swarm, increases maximum bug count, and deletes the merged entity.

---

## swarm_management.py

Manages player-swarm selection, splitting, behavior controls, HUD controls, and swarm creation.

* `SwarmManagementSystem`
  * `__init__` - Initializes the remembered behavior, selected swarm, and selected-swarm list.
  * `run` - Refreshes player swarms, repairs selection, handles Tab cycling and split input, and updates the ordered behavior.
  * `_select_behavior` - Maps number-key presses to idle, chase, hold, or carry-food behavior.
  * `_cycle_selection` - Moves selection forward or backward with Tab and Shift+Tab.
  * `_split_swarm` - Splits the selected swarm into separate bug-type swarms around a target ring and selects the first resulting swarm.
  * `_select_swarm` - Saves the previous selected swarm's behavior, marks a new swarm as keyboard-controlled, and assigns it camera-follow state.
  * `draw` - Draws behavior tabs and keyboard-control hints for the player HUD.

* `spawn_swarm` - Creates a swarm entity with position, velocity, team, movement, health, attack, behavior, and optional enemy-food-drop components.

---

## swarm_renderer.py

Renders swarms as animated bug particles and draws their health and attack-range HUDs.

* `SwarmRenderSystem`
  * `__init__` - Stores screen dimensions, creates a NumPy pixel canvas, initializes random particles, and prepares a lazy GPU texture slot.
  * `run` - Creates or rebuilds a swarm-particle component after bug counts change and advances particle movement.
  * `draw` - Clears and fills the particle canvas, uploads it to the GPU, draws it in camera space, and renders swarm HUD data.
  * `_paint` - Writes a bug-type color over nearby canvas pixels for an array of particle positions.
  * `_step` - Applies wobble and movement toward each particle's swarm-home position.

* `SwarmParticles`
  * `__init__` - Initializes particle arrays and rebuilds them from bug counts and the swarm center.
  * `rebuild` - Keeps existing bug particles for unchanged bug types, adds new particles, and generates random home offsets and movement properties.
  * `from_dots` - Builds a particle component from existing split-swarm positions and bug-type arrays.

* `make_homes` - Generates random bug positions inside a circular swarm radius.
* `swarm_radius` - Calculates the visible and collision radius for a bug count.
* `draw_swarm_hud` - Draws attack-range circles, health bars, and status-effect text above swarms.

---

## food.py

Handles food pickups, carried food, persistent food balances, deposits, and random food spawning.

* `Wallet`
  * `__init__` - Initializes separate Collected Food and Stored Food balances and a per-run stored-food total.
  * `stored` and `food` getter/setters - Expose Stored Food through compatible property names.
  * `add` - Adds a reward to Collected Food.
  * `collect` - Increases Collected Food.
  * `store` - Increases Stored Food directly.
  * `deposit` - Banks a swarm's carried `FoodDrop` or moves an explicit amount from Collected Food into Stored Food.
  * `spend` - Subtracts Stored Food only when the balance is sufficient.

* `Food`
  * `__init__` - Stores a pickup's value and whether it has already been collected.

* `CarryingFood`
  * `__init__` - Stores the entity ID of the food pickup being carried.

* `spawn_food` - Creates a food entity with a position and `Food` component.

* `FoodSystem`
  * `__init__` - Stores the wallet, arena bounds, spawn interval, map-food limit, and spawn timer.
  * `run` - Moves carried food beside its swarm, collects touching player-swarm food, deposits food at player hives, removes consumed entities, deposits all nearby unbanked food, and randomly spawns map food under the configured limit.
  * `draw` - Draws each map food pickup as a green circle.

---

## hive.py

Defines hive components, hive rendering, hive stock, popup controls, hive capture indicators, and nearby-hive interactions.

* `Hive`
  * `__init__` - Sets hive radius and initializes an empty stock counter for each bug type.
  * `generate` - Adds two bugs of each type per round number, plus any Hive Growth bonus.

* `HiveSystem`
  * `run` - Deposits carried food from living player swarms that reach a living player hive.
  * `draw` - Displays a temporary stored-food notification.

* `HiveRenderSystem`
  * `draw` - Renders hive bodies, team outlines, labels, and separate hive-health bars.

* `HiveManagementSystem`
  * `__init__` - Stores wallet and screen-stack references, menu state, counters, held-button timing, and recently approached hives.
  * `handle_input` - Finds player hives and nearby player swarms, opens the popup on approach or click, updates menu input, and prevents repeated reopening.
  * `_open` - Opens a specific hive and snapshots its stock and zeroed selections.
  * `_update_menu_input` - Processes held plus/minus/max buttons, close behavior, swarm creation, and the upgrades shortcut.
  * `_adjust` - Increases, decreases, or maxes a bug-type selection within the hive's available stock.
  * `_finalize` - Validates and subtracts selected stock, then spawns an IDLE swarm outside the hive.
  * `_close` - Clears open-hive and counter state.
  * `_panel` - Builds the centered hive-popup rectangle.
  * `_close_button` - Builds the popup close control.
  * `_confirm_button` - Builds the Create Swarm button.
  * `_upgrade_button` - Builds the popup Upgrades button.
  * `_counter_button` - Converts popup mouse position into a minus, Max, or plus counter action.
  * `draw` - Renders the popup, food balances, bug counters, held-adjustment controls, Create Swarm button, and upgrades shortcut.
  * `_draw_hive_indicator` - Points an edge-mounted triangle toward the nearest living player hive relative to the selected player's position.

---

## game_screen.py

Builds and updates the main arena, rounds, captures defeated hives, and renders the gameplay HUD.

* `HIVE_CAPTURE_FOOD_REWARD` - Constant equal to 25, the amount of Collected Food awarded for capturing an enemy hive.
* `HIVE_RESPAWN_MIN_DISTANCE` - Minimum attempted separation used when placing replacement enemy hives.

* `GameScreen`
  * `__init__` - Creates the pause button and builds the initial gameplay world.
  * `_build_world` - Initializes arena, round, wallet baseline, world, camera, hives, swarms, enemy forces, and all registered gameplay systems.
  * `_spawn_enemy` - Creates an AI chase swarm with enemy attack, health, and food-drop properties.
  * `_start_next_round` - Adds one or two enemy swarms, heals and generates stock for player hives, and selects positions for the new wave.
  * `_spawn_hive` - Creates a hive entity with position, team, stock, and hive-health components.
  * `_generate_hive_stock` - Adds two bugs of each type per round number to each living player hive, plus any Hive Growth bonus.
  * `_capture_destroyed_enemy_hives` - Converts each zero-health AI hive into a full-health player hive, generates captured-hive stock, awards 25 Collected Food, and creates a separated replacement AI hive.
  * `_random_enemy_hive_position` - Randomly searches the arena for a replacement hive position that stays separated from existing hives.
  * `_heal_player_for_round` - Heals player swarms by the Round Recovery percentage and restores their normal status.
  * `handle_input` - Processes shared screen buttons, the restart key, and the pause-key shortcut.
  * `update` - Processes hive popup input, pauses simulation while it is open, runs the ECS, handles hive capture, and advances or ends the match.
  * `_end` - Stores the final match result and pushes a game-over screen.
  * `_end_round` - A compatibility wrapper that ends the match.
  * `render` - Clears the frame, renders the world, draws round and food HUD text, displays difficulty, and renders shared controls.

* `ArenaSystem`
  * `__init__` - Stores the arena rectangle.
  * `draw` - Draws the visible arena area and 64-pixel grid over the current camera viewport.

---

## stack_screen.py

Manages the screen stack and all menu, pause, game-over, and upgrade overlays.

* `start_game` - Lazily imports `GameScreen` to avoid a circular import and pushes a game screen onto the stack.

* `Stack`
  * `__init__` - Initializes the screen list.
  * `is_empty` - Reports whether no screen remains.
  * `reset_to` - Replaces the whole stack with one screen.
  * `__len__` - Reports the number of stacked screens.
  * `push` - Adds a screen as the active top overlay.
  * `peek` - Returns the active top screen or `None`.
  * `pop` - Removes and returns the active top screen.
  * `__str__` - Returns a readable string representation of the stack.

* `Screen`
  * `__init__` - Stores the stack and a shared button list.
  * `handle_input` - Sends input to every shared button.
  * `update` - Provides a default no-op update hook.
  * `render` - Draws every shared button.

* `Button`
  * `__init__` - Stores label, callback, and 800x600 design-coordinates.
  * `draw` - Updates layout and draws the button and centered text.
  * `update_layout` - Scales the design rectangle to the current screen dimensions.
  * `is_clicked` - Updates layout and invokes the callback when the button is left-clicked.

* `TitleScreen`
  * `__init__` - Creates start, upgrades, options, and quit buttons.
  * `render` - Draws the title gradient, title text, and shared buttons.

* `PauseScreen`
  * `__init__` - Creates resume, main-menu, and upgrades buttons.
  * `render` - Renders the game beneath a dark overlay and draws the scaled pause panel and title.

* `GameOverScreen`
  * `__init__` - Stores result data and creates Play Again and Return to Menu buttons.
  * `handle_input` - Supports R to restart and otherwise processes shared buttons.
  * `render` - Draws the game-over background, result, rounds survived, food collected, and shared buttons.

* `UpgradeScreen`
  * `__init__` - Creates a return button appropriate for menu or in-game use and purchase buttons for available upgrades.
  * `_purchase_round_recovery` - Purchases Round Recovery using Stored Food.
  * `_purchase_hive_growth` - Purchases Hive Growth using Stored Food.
  * `render` - Draws upgrade statuses, costs, round-heal data, stored food, and shared buttons.

---

## options.py

Defines window-size presets and the options screen.

* `WindowSettings`
  * `__init__` - Selects the middle 1200x900 preset as the default.
  * `size` - Returns the width and height for the current preset index.
  * `decrease` - Moves to the previous preset without going below the minimum.
  * `increase` - Moves to the next preset without exceeding the maximum.
  * `set_index` - Clamps and stores a selected preset index.

* `resize_window` - Applies a window preset index and resizes the Raylib window.

* `OptionsScreen`
  * `__init__` - Creates return, easy, normal, and hard controls and initializes slider state.
  * `handle_input` - Processes menu buttons and drags the custom window-size slider.
  * `update` - Provides a no-op update hook.
  * `render` - Draws the options background, title, selected window size, size slider, and difficulty text.

---

## difficulty.py

Maps difficulty modes to damage multipliers.

* `DifficultySettings`
  * `__init__` - Initializes Normal difficulty.
  * `set_mode` - Validates and stores the selected difficulty.
  * `multiplier` - Returns the damage multiplier associated with the current mode.
  * `scale_damage` - Multiplies damage and rounds it to a whole bug or hive-damage value.

---

## upgrade_tree.py

Stores upgrade nodes and the active upgrade tree.

* `upgrade`
  * `__init__` - Initializes name, maximum level, cost formula, parent, and child state.
  * `add_child` - Assigns a parent and appends a child upgrade.
  * `is_maxed` - Reports whether the upgrade has reached maximum level.
  * `is_unlocked` - Reports whether the root is reachable or the parent upgrade is above level zero.
  * `get_cost` - Calculates the cost for the current level.
  * `can_purchase` - Checks unlock state, maximum level, and sufficient currency.
  * `purchase` - Spends currency and raises the level when purchase conditions pass.

* `upgrade_tree`
  * `__init__` - Initializes root and gameplay-effect references.
  * `build_tree` - Creates attack, health, recovery, swarm, and hive-growth upgrades and their relationships.
  * `round_heal_percent` - Calculates round-heal percentage from Round Recovery level.
  * `get_round_heal_percent` - Compatibility wrapper around `round_heal_percent`.

* `get_upgrade_tree` - Returns the module's active upgrade-tree instance.

---

## test_game_screen.py

Tests game-screen construction, controls, rounds, pause behavior, options, rendering, and game-over state.

* `GameScreenTest`
  * `setUp` - Creates a mocked 800x600 screen, starts the title screen, and selects Start Game.
  * `test_start_game_spawns_both_swarms` - Checks initial player and AI swarm counts.
  * `test_keyboard_controls` - Checks WASD and arrow-key movement directions.
  * `test_e_opens_pause_menu_and_stops_movement` - Checks pause-screen navigation and movement cancellation.
  * `test_idle_player_loses_and_can_restart` - Checks direct player defeat, game-over state, and restart reconstruction.
  * `test_game_over_shows_rounds_survived_and_food_collected` - Checks game-over summary text.
  * `test_game_screen_displays_both_food_balances` - Checks the Collected Food and Stored Food HUD labels.
  * `test_pause_button_is_below_food_counters` - Checks pause-button placement beneath the food counters.
  * `test_hive_menu_pauses_world_logic_until_closed` - Checks that ECS updates stop while the hive popup owns input.
  * `test_defeating_enemy_advances_round_without_game_over` - Checks round progression after AI swarm defeat.
  * `test_round_recovery_heals_and_upgrades` - Checks recovery healing and upgrade values.
  * `test_options_slider_changes_window_size` - Checks slider-driven Raylib resizing.
  * `test_default_window_presets_are_fifty_percent_larger` - Checks the updated preset list and default size.
  * `test_buttons_reposition_when_window_is_resized` - Checks button coordinate scaling.
  * `test_render_shows_health_bars_above_entities` - Checks swarm health-bar rendering.
  * `test_render_shows_each_entity_attack_range` - Checks swarm attack-range rendering.
  * `test_pause_resumes_the_same_match` - Checks that resume restores the existing game world.
  * `test_pause_renders_previous_screen_behind_compact_overlay` - Checks pause-screen backdrop behavior.
  * `test_pause_main_menu_clears_the_match` - Checks that Main Menu replaces the stacked gameplay state.
  * `survivors` - Collects live swarm bug counts by team for test assertions.

---

## test_hive.py

Tests hive production, health, food, popup controls, upgrades, capture, positioning, and pause behavior.

* `HiveTest`
  * `setUp` - Creates a test world containing a player hive and its stock and health components.
  * `test_hive_stock_grows_linearly_with_round` - Checks accumulated hive stock across rounds.
  * `test_hive_growth_upgrade_increases_round_production` - Checks Hive Growth stock additions.
  * `test_hive_growth_can_be_purchased_with_food` - Checks that Stored Food purchases Hive Growth.
  * `test_collected_food_cannot_fund_upgrade_purchase` - Checks that Collected Food is not upgrade currency.
  * `test_food_is_collected_when_it_touches_a_hive` - Checks direct hive deposits.
  * `test_food_is_collected_on_contact_in_every_swarm_behavior` - Checks player-swarm food contact in every behavior.
  * `test_collected_food_deposits_when_a_player_swarm_returns_to_hive` - Checks banked collected food after hive return.
  * `test_food_system_runs_before_any_food_has_spawned` - Checks safe empty-world food-system updates.
  * `test_carry_food_behavior_delivers_to_matching_hive` - Checks carry-mode pickup and delivery.
  * `test_hive_menu_spawns_only_selected_stock_as_an_idle_swarm` - Checks popup stock subtraction and swarm creation.
  * `test_counter_adjustment_cannot_exceed_available_stock` - Checks counter limits.
  * `test_clicking_player_hive_opens_menu_and_counter_repeats_while_held` - Checks hive clicks and held-counter acceleration.
  * `test_max_button_selects_all_available_bugs_of_each_type` - Checks Max counter behavior.
  * `test_hive_popup_displays_collected_and_stored_food` - Checks popup food labels and Max controls.
  * `test_hive_popup_opens_upgrades_and_returns_to_game` - Checks popup upgrade navigation.
  * `test_key_four_selects_carry_food_behavior` - Checks carry-food keyboard selection.
  * `test_game_screen_starts_with_player_and_ai_hives` - Checks initial hives and stock.
  * `test_next_round_adds_two_bugs_per_type_for_each_round` - Checks per-type stock generation at round transitions.
  * `test_destroyed_enemy_hive_is_captured_and_rewards_food` - Checks capture, stock, replacement position, health, and 25-food reward.
  * `test_hive_indicator_draws_an_arrow_toward_player_hive` - Checks hive-direction rendering.
  * `test_moving_a_player_swarm_over_hive_opens_its_menu` - Checks proximity-triggered popup behavior.
  * `test_enemy_attack_reduces_hive_health_and_draws_meter` - Checks hive damage and health-bar rendering.
  * `test_pause_buttons_align_with_scaled_pause_panel` - Checks pause control alignment at a resized scale.
