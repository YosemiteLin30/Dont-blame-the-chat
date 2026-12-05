# 2026-12-05: `!swap`, `!move`, movable player room, and the stream viewer page

Branch `feature/swap-move-viewer` (from `main` at `c2959df`).

Not changed (as required): blackout values and behaviour, the digit-collection / exit-unlock flow (no code puzzle), the Angel base speed (`angels.speed = 31`).

## What changed, by file

| File | Change |
|---|---|
| `game/world.py` | New `Game.apply_room_mapping(mapping)`: one path for shuffle, chaos and swap. Moves the player, Angels, untaken digits (updates `Digit.room`) and locks (`events.locked` keys), each keeping its offset inside its room. Rejects non-permutations (`ValueError`). Stores `Game.last_mapping`. `shuffle_rooms()` now permutes ALL rooms (the player's too), never the identity, and returns the mapping. New `swap_rooms(a, b)`. Softlock fix `_unstick_player()`. New `static_walls()`, `lock_seals()`, `light_walls()`; `is_lit()` uses `light_walls()`; `_move_player()` refuses to move while the player overlaps a lock seal. New `viewer_snapshot(intro=False)`, `reveal_active()`, `next_reveal_in()`. `snapshot()` (panel) also gives `move_uses_left`. |
| `game/events.py` | `COMMANDS` = lock, shuffle, swap, move, blackout, chaos, speed. `!swap A B` (`_swap`) and `!move B` (`_move`); `move_uses_left` / `move_max_uses` (reset with every new `EventSystem`, i.e. `Game.reset()`). |
| `game/render.py` | Light polygon uses `light_walls()`. HUD minimap uses `layout.n` (was a hard-coded 3x3: `% 3`, `// 3`) and sizes the cells to the panel. "CHAT CAN" lists all 7 commands with syntax (`!lock [n]`, `!swap A B`, `!move B`), `!move` shows "(2/3 left)" and "used" when spent. Locked rooms are tinted red in the minimap. Intro text mentions `!swap` / `!move` and that the player's room can move. `Renderer.hud_layout` records the drawn rects (for tests). |
| `chat/commands.py` | `make_arg(name, values)` shared by chat and panel; `parse_chat` gives `("swap", (A, B))` and `("move", B)`, ignores malformed lines; `format_command(name, arg)` for logs. `!lock` parsing unchanged. |
| `chat/sim.py` | `random_line(rng, n_rooms)` also sends `!swap a b` (two different rooms) and `!move b`; rooms are `1..n*n` from the layout (passed in from `main.py`, or read from `data/layout.json`). |
| `server/bridge.py` | List args are normalised to tuples (per-user cooldown and repeat limit compare `(name, arg)`, tuples work). Separate viewer store: `set_viewer_snapshot()` / `viewer_state()` (no log, no panel data). |
| `server/panel.py` | `POST /api/command/{name}` takes an optional JSON body `{"args": [...]}`; the panel `/ws` accepts `{"cmd": "swap", "args": [A, B]}`. New `GET /viewer` and the read-only `WebSocket /ws/viewer` (pushes `viewer_state()` at ~10 Hz, discards every incoming text or binary message). |
| `server/panel.html` | Room-number inputs next to `!lock` (optional), `!swap` (A, B) and `!move` (B); `!move` uses left; a note that the panel is streamer-only. |
| `server/viewer.html` | New stream page (canvas map + side panel, fixed 1280x720, no external resources). |
| `server/services.py`, `main.py` | Pass the room count to the sim chat; push `viewer_snapshot()` every 0.1 s (`intro=True` on the start screen); log commands with their args (`!swap 3 7`); print the viewer URL. |
| `data/config.json`, `tests/data/config.json` | New keys (below). |
| `data/layout.json`, `tests/data/layout.json` | `hud_h` 112 -> 152 (7 command lines fit). |
| `tests/` | `test_game.py`: shuffle test rewritten (the player's room now moves). New `test_room_mapping.py`, `test_viewer_and_chat.py`. |
| `README.md` | Command table with swap / move, uses and cooldowns; moving-room rules; stream page + OBS; reveal timing; limitations. |

## Config keys added

| Key | Value | Meaning |
|---|---|---|
| `events.swap.cooldown` | 10 | seconds, shared by all of chat |
| `events.move.cooldown` | 15 | seconds |
| `events.move.max_uses` | 3 | successful `!move` per round, shared by all of chat |
| `viewer.reveal_interval` | 5 | seconds of game time between reveals of the player's room |
| `viewer.reveal_duration` | 2 | seconds each reveal lasts |

## Design decisions and edge cases

- **One mapping path.** Shuffle, chaos and swap all call `apply_room_mapping`; rooms missing from a mapping stay put (so `{A: B, B: A}` is a swap). Each object's source room is taken from its own position before it moves, so every object moves exactly once.
- **Offset clamp.** In the final blackout the player can be slightly outside the maze (in the open exit doorway). The offset is clamped to strictly inside the room (`rw - 0.01`) so `room_of()` still gives the target room; without this the player landed exactly on the boundary and counted as the neighbouring room (caught by a test).
- **Softlock fix.** Only when the player's room actually moved: if the player's circle overlaps a static wall (current phase, so the open exit counts as open in FINAL), the player steps along the line toward the room centre (1 px steps) to the first free spot. Lock seals are ignored here on purpose.
- **Stuck in a seal.** While the player's circle overlaps any lock seal, `_move_player` does nothing at all (strict, so the player cannot wriggle out over several frames). Normal play cannot cause this: `!lock` still refuses the player's room and doors next to the player, and walking into a seal is blocked; only a moved lock can do it. `light_walls()` drops exactly the seals that overlap the player, so the beam leaves the seal; the walls drawn and the Angel paths still use `walls()`.
- **Locks cannot land on the player's room.** The player and a lock move with their rooms; the player's room is never locked before a move (the lock rule), so it is not locked after it either.
- **`!move`.** Order of checks: uses left, valid room, keys left, B already holds a key, B is the player's room. The player-room failure says "Cannot move a key to room B right now." instead of "that is the player's room" so even a log never reveals the player's room. In the final blackout every key is taken, so `!move` fails with "No keys left".
- **`!swap`.** Needs a 2-tuple of real `int` room numbers (bools and floats are rejected), A != B; the player's room is allowed; unlimited uses. `!swap 4 4` is parsed but rejected by the game (no cooldown), malformed lines (`!swap 3`, `!swap a b`) are ignored by the parser.
- **Viewer privacy.** Filtering is server-side: `viewer_snapshot()` builds a new dict with no player key except `player_reveal` (room number or `null`); `/ws/viewer` sends only `bridge.viewer_state()`, which never contains the panel state or the event log (the log can contain command results). The viewer socket never calls `submit` or `restart`.
- **Reveal timing.** Windows are `[5k, 5k + 2)` seconds of `Game.elapsed` for k >= 1 (first reveal at 5 s). `elapsed` only advances in `Game.update()` while the round runs, so the intro screen never counts and there is no reveal on it (`viewer_snapshot(intro=True)` also forces `null`). On WON / LOST `player_reveal` is `null` and the page shows the result. `reveal_in` (seconds to the next reveal) is sent for the "Next sighting in Ns" countdown.
- **Interpolation.** The page glides Angels between snapshots over the measured snapshot interval; jumps larger than 8 % of the map (shuffle / swap teleports) snap instead of gliding.

## Test results

`SDL_VIDEODRIVER=dummy python -m pytest -q` -> **60 passed** (before: 27). Python 3.11.18, pygame 2.6.1, fastapi, httpx, twitchio 2.x from `requirements.txt` in a fresh venv.

New tests (33 including 9 parametrized cases):
- `tests/test_game.py::test_shuffle_moves_objects_with_their_rooms` (rewritten: player, Angels and digits keep offsets; the player's room moves)
- `tests/test_room_mapping.py`: `test_shuffle_is_never_identity_and_can_move_the_players_room`, `test_player_room_moves_in_final_phase`, `test_apply_room_mapping_rejects_non_permutations`, `test_locks_follow_shuffle_swap_and_chaos`, `test_swap_moves_everything_including_the_player`, `test_swap_invalid_args_cost_no_cooldown` (x9), `test_swap_has_unlimited_uses`, `test_move_teleports_a_random_key`, `test_move_failures_consume_nothing`, `test_move_player_room_failure_does_not_reveal_the_player`, `test_move_is_limited_to_three_uses_and_reset_restores_them`, `test_player_in_doorway_moved_to_outer_wall_is_pushed_free`, `test_player_in_open_exit_is_pushed_free_after_shuffle`, `test_player_stuck_in_moved_seal_until_lock_expires_but_light_works`, `test_renderer_light_polygon_ignores_seal_the_player_is_stuck_in`
- `tests/test_viewer_and_chat.py`: `test_parse_chat_swap_and_move`, `test_format_command`, `test_bridge_repeat_limit_and_cooldown_with_tuple_args`, `test_sim_chat_uses_layout_room_count`, `test_panel_accepts_room_args_over_http_and_websocket`, `test_viewer_snapshot_never_contains_player_position`, `test_viewer_reveal_timing`, `test_viewer_reveal_follows_a_moved_player_room`, `test_viewer_page_and_read_only_socket`, `test_hud_draws_all_minimap_cells_inside_the_hud`

Other checks done before committing:
- Headless Pygame frame of the real 4x4 map (`docs/img/2026-12-05-hud.png`): 16 minimap cells inside the HUD panel, 7 command lines inside "CHAT CAN", `!move ... (2/3 left)`.
- `/viewer` rendered by headless Chrome against a running server (`docs/img/2026-12-05-viewer.png`: between reveals; `docs/img/2026-12-05-viewer-reveal.png`: during a reveal), no console errors; the LOST overlay was also checked.
- grep: the only player reference in `viewer_snapshot()` is `"player_reveal": self.player_room() if reveal else None`; the `/ws/viewer` handler only sends `bridge.viewer_state()`.

Note: with Python 3.14 two tests of the ORIGINAL suite already fail on `main` (pygame 2.6.1 font module missing, twitchio 2 needs an event loop at construction); use Python 3.10-3.12.

## How to try it

```
pip install -r requirements.txt
python main.py --sim-chat
```
Open http://127.0.0.1:8000/viewer (the stream page) and http://127.0.0.1:8000/ (the streamer's panel, with room inputs for `!lock`, `!swap`, `!move`). Press Enter in the game window to start; the fake chat sends `!swap a b` and `!move b` among the other commands, and the viewer shows the player's room for 2 s every 5 s.

## Known limitations

- The stream page shows the Angels live and hunting Angels walk toward the player, and a key that disappears shows where the player just was, so attentive viewers can still guess the player's area between reveals. This follows the requested page content.
- The per-user and repeat limits treat `!swap 3 4` and `!swap 4 3` as different commands.
- Being stuck in a moved seal is strict: the player cannot move at all until that lock expires (at most `events.lock.duration`, 2 s).
- The viewer page was checked in headless Chrome only, not in OBS itself; OBS's Browser Source is Chromium-based, so it should behave the same.
- The TwitchIO bot is still untested against a live channel (unchanged from before).
