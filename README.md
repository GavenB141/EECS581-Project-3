# EECS581-Project-3

Bug Game is a desktop game with player and AI swarms. Use WASD or the arrow keys
to move the selected swarm. Press 1-4 to choose its behavior after it is
deselected with Tab: idle, chase, hold, or carry food. Your swarms attack
automatically when enemies get close. Defeat each wave to advance the round;
the game ends when your swarms lose all their health. Press R after a loss to
restart.

Player hives generate 4 bugs per round number, distributed across bug types;
each Hive Growth upgrade level adds 2 bugs per round number. Click a player hive
or move a swarm over it to choose bugs from its stock and create an idle swarm;
hold a counter button to adjust it faster, or use Max to select all available
bugs of a type. The hive menu pauses game simulation while it is open. Player
swarms collect food on contact in any behavior; returning a swarm to a player
hive deposits unbanked food, while carrying swarms can deliver food directly.
Collected Food and Stored Food are shown on the game screen and in the hive
menu. The hive menu provides a shortcut to upgrades and returns to the game
when closed. The upgrades menu shows the upgrade tree as a web; a child becomes
available after buying at least one level of its unlocked parent. Damage
upgrades branch by bug type, with Burn, Freeze, and Poison duration upgrades
under their corresponding damage upgrades. Hive Growth follows Swarm Speed,
Biter Damage follows Hive Growth, and Spitter Damage follows Round Recovery.
Health Regeneration follows Max Health, restores 1 bug per second per level
during combat, and unlocks Round Recovery. Stored Food funds upgrades. Hives
can be damaged; their health bars show remaining durability.
Destroying an enemy hive captures it for the player, awards 25 Collected Food,
and creates a replacement enemy hive at a separated random location.

The default window is 1200 x 900. The Screen Size option offers five presets
from 960 x 720 to 1920 x 1440.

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
