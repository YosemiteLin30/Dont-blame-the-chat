# Don't Blame the Chat, Blame the Game

A 2D pixel-art horror puzzle. A streamer is trapped in a dark 4x4 maze and must find three digits to unlock the exit, while Twitch chat plays the enemy: viewers lock rooms, shuffle the maze and cut the lights.

## Run
```
pip install -r requirements.txt
python main.py --sim-chat            # no Twitch needed: fake chat sends random commands
python main.py --channel yourchannel # read a real Twitch chat
```
- Control panel: http://127.0.0.1:8000/ (live state, cooldowns, event log, and buttons to trigger events by hand).
- Reading Twitch chat needs the environment variable `TWITCH_TOKEN=oauth:xxxx` (a token for your account or a bot account). Without it the game and panel still work. Never commit the token to the repository.
- Options: `--host --port --seed --db`.

## Controls
WASD to move, mouse to aim the flashlight (about 60 degrees), E to pick up a nearby digit, H for help (pauses the game), R to restart, Esc to quit. After collecting all three digits, approach the exit to unlock it automatically.

When the game opens, a “How to Play” page explains the goal, the Angels, the final escape, the chat commands and the controls. Press Enter or Space to continue to the character select screen, pick one of four pixel characters (Riley, Sam, Kai or Mo) with Left/Right or A/D, and press Enter (or just click a character) to start. Press H at any time to see the rules again (the game pauses while they are open). Your character stays the same when you restart with R.

## Rules
- Three Angels hunt you in the dark along the shortest path through the room graph. They freeze while your flashlight beam hits them with a clear line of sight.
- Every time an Angel leaves your light it takes a new pose (5 poses, from covering its face to lunging). The closer it is to you, the more aggressive the pose.
- During blackouts (chat's `!blackout` or `!chaos`, and the final escape), lightning lights the whole maze for one frame every 2-3 seconds, so each flash shows the Angels closer than before.
- Sound: you hear stone grinding, panned left or right and quieter with distance, whenever an Angel you cannot see is moving, and a heartbeat that speeds up as the nearest Angel gets close. Every chat command has its own sound (`!lock` a door slam and bolt, `!shuffle` a grinding rumble, `!blackout` the flashlight buzzing out, `!speed` a rising rush, `!chaos` blackout and rumble together), and an Angel that catches you shrieks. All sound is generated in code; with no audio device the game runs silently.
- Digits are hidden in the corners of different rooms; press E next to one to pick it up.
- Once all three digits are found, the Angels move 30% faster and the beam narrows. Approach the exit to unlock it and start the final blackout automatically: the flashlight is off, the Angels move freely, and the exit doorway opens. Move through the doorway and out of the maze before they catch you.
- Chat commands (cooldowns are shared by all viewers):

| Command | Effect | Cooldown |
|---|---|---|
| `!lock` / `!lock 4` | Seal a room for 2 seconds | 10 s |
| `!shuffle` | Shuffle the rooms (objects and Angels move with their room) | 20 s |
| `!blackout` | Flashlight off for 3 seconds | 5 s |
| `!chaos` | Blackout plus shuffle | 30 s |
| `!speed` | Angels 30% faster for 8 seconds | 20 s |

Each viewer also has a personal 3-second cooldown to stop spam. All numbers live in `data/config.json`, and the room layout in `data/layout.json`.

Where the design document is silent, these choices were made (change them in the code or config): shuffling never moves the player's own room; `!lock` never locks the player's room or a doorway right next to the player; blackout lasts 3 seconds; `!speed` lasts 8 seconds; during the final blackout chat can still use lock, shuffle and speed.

## Project structure
| File | Contents |
|---|---|
| `game/world.py` | Game rules (player, flashlight, digits, win/lose); no graphics or network code |
| `game/angel.py` | Angel state machine: HUNT / FROZEN / BLOCKED, and pose changes |
| `game/pathfinding.py` | Breadth-first shortest path over the room graph |
| `game/events.py` | Chat events, cooldowns and durations |
| `game/render.py` | Pygame rendering and HUD, Angel pose sprites, blackout lightning |
| `game/audio.py` | Synthesised sound: positional stone grinding and heartbeat |
| `game/db.py` | SQLite: one record per round, plus an event log |
| `chat/` | Command parsing, TwitchIO bot, fake chat |
| `server/` | FastAPI control panel (WebSockets) and the bridge to the game loop |
| `data/` | `config.json`, `layout.json`, and `sessions.db` (created at run time) |
| `main.py` | Starts the game, the panel and the bot |

## Tests
```
python -m pytest
```
25 tests cover geometry and pathfinding; Angel freezing, hunting, doorway crossing and locked rooms; code ordering; digit pickup and code entry; win and lose; every event and its cooldown; the database; chat parsing; the panel API and WebSocket; and drawing every game phase.

## Known limitations
- The TwitchIO bot has not been tested against a live channel. Only bot construction and command handling are tested, so try it on your own channel first.
- The bot only reads chat and never replies; results appear on the game screen and the control panel.
- Graphics and sound are generated in code, with no art or audio assets. You play a pixel-art person holding a flashlight, who faces where you aim and walks when moving.
