# Buggy Game Codebase Architecture

## 1. Module layers

Arrows point from a module to modules that it imports. Dashed arrows
are function-local imports, which are used when an import is briefly needed
but would create a dependency cycle.

```mermaid
flowchart TD
    subgraph App["App and screens"]
        main --> stack_screen
        main --> game_screen
        main --> options
        options --> stack_screen
    end

    subgraph Game["Game systems"]
        game_screen --> enemy_colonies
        game_screen --> swarm_management
        game_screen --> hive
        game_screen --> food
        game_screen --> battle
        game_screen --> projectile_renderer
        enemy_colonies --> swarm_management
        enemy_colonies --> swarm_behavior
        enemy_colonies --> hive
        swarm_management --> swarm_behavior
        swarm_management --> hive
        swarm_behavior --> hive
        swarm_behavior --> food
        hive --> food
        food --> battle
        hive --> battle
        battle --> projectile_renderer
        swarm_renderer --> battle
        food --> swarm_renderer
        hive --> swarm_renderer
        swarm_behavior --> swarm_renderer
    end

    subgraph Leaf["Leaf modules: data and settings"]
        bug_stats
        difficulty
        upgrade_tree
        common
        world
    end

    battle --> bug_stats
    battle --> difficulty
    battle --> upgrade_tree
    hive --> upgrade_tree
    hive --> difficulty
    projectile_renderer --> bug_stats
    swarm_renderer --> bug_stats
    common --> world
    battle --> common
    battle --> world

    battle -.-> food
    battle -.-> hive
    food -.-> hive
    food -.-> swarm_behavior
    hive -.-> swarm_behavior
    hive -.-> swarm_management
    stack_screen -.-> game_screen
    stack_screen -.-> food
    stack_screen -.-> upgrade_tree
```

## 2. Screen stack

The screen stack (`Stack`) handles transitions between the different screens
of the game. The screen on top is rendered and updated each frame. When the
screen is finished, it is popped, returning control to the previous screen.
Some transitions terminate the whole stack to reset to a single screen.
(`reset_to`)

```mermaid
stateDiagram-v2
    [*] --> TitleScreen: main pushes
    TitleScreen --> GameScreen: Start Game (push)
    TitleScreen --> UpgradeScreen: Upgrades (push)
    TitleScreen --> OptionsScreen: Options (push)
    OptionsScreen --> TitleScreen: Return (reset_to)
    UpgradeScreen --> TitleScreen: Return to Menu (reset_to)
    GameScreen --> PauseScreen: E or pause button (push)
    PauseScreen --> GameScreen: Resume (pop)
    PauseScreen --> TitleScreen: Main menu (reset_to)
    GameScreen --> UpgradeScreen: hive menu Upgrades (push)
    UpgradeScreen --> GameScreen: Return to Game (pop)
    GameScreen --> GameOverScreen: last player hive dies (push)
    GameOverScreen --> GameScreen: Play Again (pop, rebuild world)
    GameOverScreen --> TitleScreen: Return to Menu (reset_to)
```

## 3. GameScreen frame cycle

`GameScreen` is the most complicated of the screens. It uses `World` to manage
various entities and gameplay systems. `System`s are registered to the `World`
in the order they should occur each frame. `System`s may include a `run`
method and/or a `draw` method. All `run` methods run before the `draw` methods.

```mermaid
flowchart TD
    A["GameScreen.update"] --> B{"hive menu open?"}
    B -- "HiveManagementSystem.handle_input" --> B
    B -- yes --> Z["world paused (skip update)"]
    B -- no --> R

    subgraph R["World.update: run in order"]
        direction TB
        r1["CameraSetupSystem: move camera"]
        r2["ColonySystem: coordinate enemy swarms"]
        r3["SwarmBehaviorSystem: move swarms based on set behavior"]
        r4["MovementSystem: update all Position components according to Velocity"]
        r5["BattleSystem: resolve combat interactions"]
        r6["FoodSystem: handle food pickups"]
        r7["HiveSystem: handle hive growth and food storage"]
        r8["SwarmRenderSystem: move individual bugs within swarms"]
        r9["ProjectileRenderSystem: move active projectiles"]
        r10["SwarmManagementSystem: coordinate player swarms"]
        r1 --> r2 --> r3 --> r4 --> r5 --> r6 --> r7 --> r8 --> r9 --> r10
    end

    R --> C["advance round if an enemy hive was destroyed"]
    C --> D{"any player hives?"}
    D -- no --> E["push GameOverScreen"]
    D -- yes --> F

    subgraph F["World.render: draw in order"]
        direction TB
        d1["CameraSetupSystem: activate camera (following systems use world coordinates)"]
        d2["ArenaSystem: floor and grid"]
        d3["HiveRenderSystem: hives"]
        d4["FoodSystem: food pickups"]
        d5["HiveSystem: stored food popup"]
        d6["SwarmRenderSystem: bug particles and highlights"]
        d7["ProjectileRenderSystem: ranged attacks"]
        d8["CameraFinishSystem: deactivate camera (following systems use screen coordinates)"]
        d9["HiveManagementSystem: hive menu, pointer to hive"]
        d10["SwarmManagementSystem: behavior tabs, controls HUD"]
        d1 --> d2 --> d3 --> d4 --> d5 --> d6 --> d7 --> d8 --> d9 --> d10
    end
```

## 4. Entities and components

The ECS (`World`) composes "entities" as sets of "components." Components are
plain Python classes representing properties which any entity may or may not
possess. The different types of entities in the game are identified by the
combinations of components they have.

```mermaid
flowchart LR
    subgraph Swarm["Swarm entity"]
        s1["Position, Velocity, Movement"]
        s2["Team"]
        s3["Health: counts per bug kind, status"]
        s4["AttackTimers: attack cooldowns"]
        s5["SwarmBehaviorType"]
        s6["FoodDrop: carried food"]
        s7["SwarmParticles: particles managed by the renderer"]
        s8["[HoldPoint, PostHoldBehavior]"]
        s9["[CameraFollow]: camera follows the swarm with this component."]
        s10["[CarryingFood]: gathering"]
        s11["[Home]: enemy swarms only"]
    end

    subgraph HiveE["Hive entity"]
        h1["Position, Team"]
        h2["Hive: includes the bugs stored inside"]
        h3["HiveHealth"]
        h4["[CameraFollow]: moves to hive when no swarms"]
    end

    subgraph FoodE["Food entity"]
        f1["Position, Food: pickup value"]
    end

    subgraph CamE["Camera entity"]
        c1["Camera"]
    end

    s11 -- "home Hive component" --> h2
    s10 -- "food_entity" --> FoodE
```

## 5. Enemy colonies

`ColonySystem` examines the state of an enemy hive, player hive, and their swarms every 2 seconds and coordinates the `SwarmBehaviorType` of the enemy swarms.

```mermaid
stateDiagram-v2
    [*] --> Patrol: hive stock reaches spawn_threshold, swarm spawns
    Patrol: HOLD at a random point in territory
    Defend: HOLD point of the intruding swarm
    Attack: CHASE nearest player swarm
    Orphan: CHASE forever, Home removed

    Patrol --> Defend: player swarm within territory radius
    Defend --> Patrol: intruder leaves
    Patrol --> Attack: hive's swarms outnumber player above a ratio of 1.3
    Defend --> Attack: hive's swarms outnumber player above a ratio of 1.3
    Attack --> Patrol: hive's swarms outnumbered by player below a ratio of 0.8
    Patrol --> Orphan: home hive captured
    Defend --> Orphan: home hive captured
    Attack --> Orphan: home hive captured
```

When an enemy hive reaches a certain number of swarms, it selects a pair of
swarms to merge with one another.
