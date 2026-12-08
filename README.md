# EECS581-Project-3: Buggy Game

Buggy Game is a desktop game with player and AI swarms.

## Controls

- **WASD** or **Arrow Keys**: Move your selected swarm
- **E**: Pause the game.
- **Tab**: Switch control to your next swarm. Hold **Left Shift** to go to the previous swarm instead.
- **Q**: Split your swarm into smaller swarms based on type. If your swarm only has one type, it splits in half instead.
- **F**: Swap between formations, which influence your swarm's performance in combat.
- **Number Keys 1-4**: Change your selected swarm's behavior as indicated on the top-left of the screen. This is the behavior the swarm performs when unselected. It is also the behavior that is passed on to the smaller swarms after you split.
- **Left-click**: Select a swarm directly by clicking it, or click on a hive you control to open its menu.
- **T**: Toggle your stats display panel.
- **R**: Resets the game after a game over.

## Swarm behaviors

- **IDLE**: Holds still until it sees a friendly swarm nearby and moves to join it. This is the default behavior of swarms you create at your hives.
- **CHASE**: Move towards the nearest enemy swarm to attack.
- **HOLD**: Remain in place, only moving to attack enemies who come near.
- **GATHER**: Search the map for food and carry it to the hive.
- **GROW**: Travel to recruit bugs from friendly hives.

## Gameplay

Rounds advance when you capture enemy hives. To start, there will be one enemy hive.
Your hives will generate bugs over time. To use these bugs, you must withdraw them
from your hive. Food you bring back to your hive can be spent on upgrades. You can
find upgrades from the pause screen or the hive menu.

Swarms will battle automatically when near an opponent.
Each round, new enemy hives appear which may produce new bug types. Enemy hives
also produce new bugs continuously. You must figure out how to grow your
swarms efficiently enough to prevent your hives from being overwhelmed. Consider
splitting up your swarms to carry out tasks automatically. The game ends when your
last hive is destroyed.

## Run the game

Use Python 3.11 through 3.14 and run the commands from the project folder.
The examples use 3.14. Replace it with your installed version if needed.
The game needs a graphical desktop and a keyboard.

**Windows (PowerShell)**

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe src/main.py
```

**macOS or Linux**

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python src/main.py
```

The [Raylib package](https://pypi.org/project/raylib/6.2.0.0/) lists the available
desktop binaries and system requirements. On Ubuntu, install `libgl1` and
`libx11-6` if Raylib reports that those libraries are missing.

## Run the tests

On macOS or Linux, run `PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v`.
On Windows, set `$env:PYTHONPATH = 'src'` in PowerShell and run
`.\.venv\Scripts\python.exe -m unittest discover -s tests -v`.

The [project submission documents](/docs) are also in this repository.
