# Don't Blame the Chat, Blame the Game

A 2D pixel-art horror puzzle. A streamer is trapped in a dark 4x4 maze and must find three digits to unlock the exit, while Twitch chat plays the enemy: viewers lock rooms, shuffle the maze and cut the lights.

## Run
```
pip install -r requirements.txt
python main.py --sim-chat            # no Twitch needed: fake chat sends random commands
python main.py --channel yourchannel # read a real Twitch chat
```
- Control panel (streamer only, it shows your room): http://127.0.0.1:8000/ (live state, cooldowns, event log, and buttons with room-number inputs to trigger events by hand).
- Stream page for viewers: http://127.0.0.1:8000/viewer (see "Stream page (OBS)" below). Put this page on stream, not the Pygame window or the control panel.
- Reading Twitch chat needs the environment variable `TWITCH_TOKEN=oauth:xxxx` (a token for your account or a bot account). Without it the game and panel still work. Never commit the token to the repository.
- Options: `--host --port --seed --db`.

## Controls
WASD to move, mouse to aim the flashlight (about 60 degrees), E to pick up a nearby digit, R to restart, F11 to switch fullscreen on and off, Esc to quit. After collecting all three digits, approach the exit to unlock it automatically.

The window can be resized by dragging its edge. The picture keeps its aspect ratio, with black bars where the window shape differs.

When the game opens, a short “How to Play” screen appears. Press Enter or Space to start.

## Rules
- Three Angels hunt you in the dark along the shortest path through the room graph. They freeze while your flashlight beam hits them with a clear line of sight.
- Digits (keys) are hidden in the corners of different rooms; press E next to one to pick it up.
- Once all three digits are found, the Angels move 30% faster and the beam narrows. Approach the exit to unlock it and start the final blackout automatically: the flashlight is off, the Angels move freely, and the exit doorway opens. Move through the doorway and out of the maze before they catch you.
- Chat commands (cooldowns are shared by all viewers; a failed command costs no cooldown and no use):

| Command | Effect | Cooldown | Uses |
|---|---|---|---|
| `!lock` / `!lock 4` | Seal a room for 2 seconds (random room without a number) | 10 s | unlimited |
| `!shuffle` | Shuffle the contents of ALL rooms, the player's room included | 20 s | unlimited |
| `!swap A B` | Swap the contents of rooms A and B (player, Angels, keys and locks) | 10 s | unlimited |
| `!move B` | Teleport a random remaining key to room B | 15 s | 3 per round, shared by all of chat |
| `!blackout` | Flashlight off for 3 seconds | 5 s | unlimited |
| `!chaos` | Blackout plus shuffle | 30 s | unlimited |
| `!speed` | Angels 30% faster for 8 seconds | 20 s | unlimited |

`!swap` needs two different existing room numbers (the player's room is allowed). `!move B` fails when B is not a room, B is the player's current room, B already holds a key, no keys are left, or the 3 uses are spent. Malformed commands (`!swap 3`, `!move x`) are ignored.

Each viewer also has a personal 3-second cooldown to stop spam. All numbers live in `data/config.json` (`events.swap.cooldown`, `events.move.cooldown`, `events.move.max_uses`, `viewer.reveal_interval`, `viewer.reveal_duration`), and the room layout in `data/layout.json`.

### Moving rooms
Walls and doors never move; only the contents of rooms move. Shuffle, chaos and swap all use one room mapping:
- Everything keeps its position inside its room: the player (in every phase, also the final blackout), Angels, untaken keys, and locks (a locked room stays locked, with the same time left, at its new place).
- Shuffle never leaves every room in place.
- If the player stood in a doorway and lands where that side is an outer wall, they are pushed toward the room centre until they are free, so they can never be stuck in a wall.
- If a moved lock seals the doorway the player is standing in, the player cannot move until that lock expires (on purpose). The flashlight still works from inside the seal and still freezes Angels.

Other choices (change them in the code or config): `!lock` never locks the player's room or a doorway right next to the player; blackout lasts 3 seconds; `!speed` lasts 8 seconds; during the final blackout chat can still use lock, shuffle, swap and speed.

## Window size and scaling
The game always runs at the same logical size, 960x800 pixels (the map plus the HUD). That picture is scaled to the window, so a bigger window changes nothing in the gameplay. Room sizes, speeds, the flashlight and every distance stay the same. Scaling uses nearest neighbour, so pixels stay sharp. The mouse position is converted back to logical pixels before the flashlight aims, so aiming is exact at any size and in fullscreen.

`data/config.json` has a `display` section (if it is missing, the defaults below are used):

| Key | Default | Meaning |
|---|---|---|
| `display.scale` | `"auto"` | `"auto"` picks the largest scale (a multiple of 0.05, at least 1.0) at which the whole window fits on the desktop: at most 95 % of the desktop width, and the desktop height minus 120 px for the title bar and the taskbar. On a 2560x1440 monitor this is 1.65, a 1584x1320 window. A number such as `1.5` sets a fixed scale. |
| `display.fullscreen` | `false` | `true` starts in fullscreen (desktop resolution, black bars at the sides). F11 still switches back to the window. |

The window opens centred on the screen. On Windows the game marks itself as DPI-aware, so Windows display scaling (125 % / 150 %) does not stretch and blur the window a second time. The window size is in real screen pixels.

## Stream page (OBS)
The stream should show only `http://127.0.0.1:8000/viewer`: the 4x4 map with large room numbers (for `!swap`, `!move`, `!lock`), the Angels coloured by state, the keys, locked rooms with their timers, the command list with syntax, cooldowns and `!move` uses left. It never receives the player's position: the server filters the data (`Game.viewer_snapshot()`) and sends it over a separate read-only WebSocket (`/ws/viewer`) that ignores everything the page sends.
- Every 5 seconds of game time the player's ROOM NUMBER is revealed for 2 seconds (`viewer.reveal_interval` / `viewer.reveal_duration`). Nothing is revealed on the intro screen; after a round the page shows the result.
- In OBS: Sources -> + -> Browser. URL `http://127.0.0.1:8000/viewer`, width 1280, height 720 (the page is a fixed 1280x720 stage). Leave "Shutdown source when not visible" off so it stays connected. If OBS runs on another PC, start the game with `--host 0.0.0.0` and use the game PC's address; note that this also opens the control panel (`/`, no password) to your local network, and keep that panel off stream.
- Opened in a normal browser window, the page scales itself to fit.

## Project structure
| File | Contents |
|---|---|
| `game/world.py` | Game rules (player, flashlight, digits, win/lose); no graphics or network code |
| `game/angel.py` | Angel state machine: HUNT / FROZEN / BLOCKED |
| `game/pathfinding.py` | Breadth-first shortest path over the room graph |
| `game/events.py` | Chat events, cooldowns and durations |
| `game/render.py` | Pygame rendering and HUD, drawn on a fixed logical canvas |
| `game/display.py` | Window: scaling the canvas to the window, mouse mapping, auto scale, F11 fullscreen, Windows DPI awareness |
| `game/db.py` | SQLite: one record per round, plus an event log |
| `chat/` | Command parsing, TwitchIO bot, fake chat |
| `server/` | FastAPI control panel (`panel.html`, streamer only), stream page (`viewer.html`), WebSockets and the bridge to the game loop |
| `data/` | `config.json`, `layout.json`, and `sessions.db` (created at run time) |
| `main.py` | Starts the game, the panel and the bot |

## Tests
```
python -m pytest
```
95 tests (run with `SDL_VIDEODRIVER=dummy` on a machine without a display) cover geometry and pathfinding; Angel freezing, hunting, doorway crossing and locked rooms; digit pickup and the exit unlock; win and lose; every event and its cooldown; room mapping (shuffle, chaos, swap) incl. the player's room, locks moving with rooms, the softlock push-out and being stuck in a moved seal; `!move` uses and failures; the database; chat parsing; the panel API and WebSocket with room arguments; the viewer snapshot (no player position, reveal timing) and the read-only viewer WebSocket; drawing every game phase and the 4x4 HUD; and the window scaling (auto scale, fit rect, mouse mapping and aim at any window size, presenting the canvas, F11, `display` config defaults, DPI setup).

## Known limitations
- The TwitchIO bot has not been tested against a live channel. Only bot construction and command handling are tested, so try it on your own channel first.
- The bot only reads chat and never replies; results appear on the game screen and the control panel.
- Graphics are simple shapes drawn in code, with no art assets.
- The stream page shows the Angels live, and hunting Angels walk toward the player, so attentive viewers can still guess the player's area between reveals; a key vanishing from the map also shows where the player just was.
