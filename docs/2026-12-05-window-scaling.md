# 2026-12-05: bigger window by pure display scaling

Branch `feature/swap-move-viewer` (PR #1), on top of `6e294f3`.

Goal: a bigger Pygame window on a 2560x1440 Windows monitor, with no gameplay change. The game still runs at its logical size of 960x800 (`layout.width` x (`layout.height` + `layout.hud_h`) = 960 x (648 + 152)). Only the presentation of that picture is scaled.

Not changed: `data/layout.json` (room sizes), speeds, flashlight range and angle, pickup / touch distances, event timings, the E-key digit pickup, the viewer page (`/viewer`), and chat / panel behaviour. `game/world.py`, `game/events.py`, `chat/` and `server/` are not touched by this change.

## What changed, by file

| File | Change |
|---|---|
| `game/display.py` (new) | Pure functions `display_settings(cfg)`, `auto_scale(logical, desktop)`, `scaled_size()`, `fit_rect(logical, window)`, `window_to_logical(pos, logical, window)`, `aim_angle(mouse, player, logical, window)`, `present(canvas, window, cache)`. Window helpers `enable_dpi_awareness()`, `desktop_size()`, `initial_window_size()`, `center_window()`. Class `Display`: opens the window (resizable, centred, or fullscreen), tracks resizes, toggles F11, maps the mouse, and presents the canvas each frame. |
| `game/render.py` | `Renderer(game)` (the screen argument was removed) draws everything (intro, maze, light, HUD, overlays) on `self.canvas`, an off-screen Surface of the logical size, and never on the window. `renderer.logical_size` gives that size. The intro screen has a new line: "KEYS: F11 toggles fullscreen. Drag the window edge to resize. Esc quits." (line spacing 44 -> 38 px so it fits). |
| `main.py` | Calls `enable_dpi_awareness()` before `pygame.init()`, then `Display(renderer.logical_size, *display_settings(cfg))`. Window events (resize, F11) go to `display.handle_event()` first. Each frame calls `display.present(renderer.canvas)` instead of `pygame.display.flip()`. The aim is `display.aim(pygame.mouse.get_pos(), player)`, so the mouse is mapped to logical pixels before `atan2`. The `math` import is gone. |
| `data/config.json` | `"display": {"scale": "auto", "fullscreen": false}`. `tests/data/config.json` is unchanged and has no `display` key; the defaults apply. |
| `tests/test_services.py`, `tests/test_viewer_and_chat.py`, `tests/test_room_mapping.py` | Use `Renderer(game)`. The frame and HUD checks read `r.canvas`. |
| `tests/test_display.py` (new) | 35 tests (below). |
| `README.md` | Controls: F11 and resizing. New section "Window size and scaling" (the `display` keys, how auto works, DPI). `game/display.py` added to the project table. The test count is now 95. |

The grep for code that assumed window == logical size (`get_surface`, `get_size`, `set_mode`, `mouse`, `display.`) found only `main.py` (window creation, `flip`, the raw mouse aim) and the three test call sites. All of them now go through the canvas or `Display`. No other module read the window size or the mouse.

## Design

- **One logical canvas.** `Renderer.canvas` is a `pygame.Surface(logical_size)`, and all `_draw_*` methods draw on it. Gameplay code never sees the window.
- **Presentation.** `fit_rect` uses `scale = min(ww / lw, wh / lh)` and rounds `w = lw * scale`, `h = lh * scale`. The canvas is centred with integer-floored offsets, and the rest of the window is filled black. `present()` scales with `pygame.transform.scale` (nearest neighbour, sharp pixels) into a cached surface that is reused while the window size stays the same. At scale 1 it blits directly. A 0-sized window is skipped.
- **Mouse mapping.** `window_to_logical` computes `((px - x) * lw / w, (py - y) * lh / h)`, clamped to `[0, lw] x [0, lh]`. A mouse on a black bar (or outside the window) therefore aims at the nearest canvas edge. It is the exact inverse of the mapping that `fit_rect` uses (round-trip tested). `Display` reads the current window size from `pygame.display.get_surface()` every frame, so it is correct after a resize and in fullscreen.
- **Auto scale.** `scale = min(desktop_w * 0.95 / 960, (desktop_h - 120) / 800)`, floored to a multiple of 0.05 (with a 1e-6 epsilon, because 1.65 / 0.05 = 32.999... in floating point), and never below 1.0. 2560x1440 -> 1.65 (1584x1320 window, 120 px left for the title bar and taskbar). 1920x1080 -> 1.2 (1152x960). If the desktop size cannot be read, the scale is 1.0. A number in `display.scale` is used as given.
- **Window.** `SDL_VIDEO_CENTERED=1` is set before `set_mode`, and after every windowed `set_mode` the window is re-centred through `pygame._sdl2.video.Window` (best effort, try/except), so the title bar stays on screen. The window is `RESIZABLE`. `VIDEORESIZE` updates the remembered windowed size.
- **F11.** Fullscreen = `set_mode((0, 0), FULLSCREEN)` (desktop resolution; on 2560x1440 the canvas is 1728x1440 with 416 px bars at the sides). Going back restores the last windowed size. SDL keeps the desktop size on the first windowed `set_mode` after fullscreen (seen with the dummy driver), so `_open_windowed()` calls `set_mode` a second time when the size is wrong. `display.fullscreen: true` starts in fullscreen, and F11 then opens the auto-sized window. Esc still quits.
- **DPI.** On `sys.platform == "win32"` only, before `pygame.init()`: `ctypes.windll.shcore.SetProcessDpiAwareness(2)` (per-monitor), falling back to `ctypes.windll.user32.SetProcessDPIAware()`. Every step is in try/except, so it never raises. With DPI awareness the desktop size and the window are in physical pixels. That is why auto scale gives 1.65 on 2560x1440 even with 150 % Windows scaling.

## Config keys added

| Key | Value | Meaning |
|---|---|---|
| `display.scale` | `"auto"` | `"auto"` or a positive number (fixed scale). A missing key, an invalid value, `true`, 0, a negative number or NaN all mean `"auto"`. |
| `display.fullscreen` | `false` | start in fullscreen |

## Test results

`SDL_VIDEODRIVER=dummy python -m pytest -q` -> **95 passed** (before: 60). Python 3.11.18, pygame 2.6.1 (SDL 2.28.4).

New tests in `tests/test_display.py` (35, including 19 parametrized cases):
- `test_auto_scale_2560x1440` (1.65, window 1584x1320, fits incl. the 120 px reserve)
- `test_auto_scale_1920x1080_fits` (1.2)
- `test_auto_scale_tiny_desktop_is_one` (1024x768 and 640x480 -> 1.0)
- `test_auto_scale_is_a_multiple_of_005_and_the_largest_that_fits` (x9 desktops: a multiple of 0.05, the window fits, and +0.05 would not fit)
- `test_fit_rect_same_aspect_has_no_bars`, `test_fit_rect_wider_window_has_side_bars` (2560x1440 -> x = 416, 1728x1440), `test_fit_rect_taller_window_has_top_and_bottom_bars`, `test_fit_rect_is_centred_and_keeps_the_aspect`
- `test_window_to_logical_identity_at_scale_one`, `test_window_to_logical_at_165`, `test_window_to_logical_with_side_and_top_bars`, `test_window_to_logical_clamps_on_the_bars`, `test_window_to_logical_round_trips_with_fit_rect` (x6 window sizes)
- `test_aim_matches_scale_one` (x4 windows: the mouse on the scaled pixel of a logical point gives the scale-1 angle within 0.01 rad, integer mouse pixels)
- `test_renderer_draws_logical_canvas_in_every_phase_and_presents` (canvas = 960x800 in intro, PLAYING, FINAL, WON and LOST; presented to 1584x1320, 960x800, 1200x600, 700x1000, 2560x1440 and 1x1; bars are black; a window pixel equals the canvas pixel it maps to)
- `test_display_window_resize_and_f11` (auto -> 1584x1320 with a 2560x1440 desktop, scale 1.5 -> 1440x1200, VIDEORESIZE, mouse mapping after a resize, F11 on / off back to the resized size, Esc not swallowed, start in fullscreen then F11 -> the auto size)
- `test_initial_window_size`, `test_config_without_display_key_uses_defaults` (tests/data/config.json has no `display` key -> ("auto", False); invalid values), `test_dpi_awareness_never_raises` (non-Windows -> False; "win32" without windll -> False; shcore failing -> user32 fallback)

Other checks:
- Headless frame presented at the 2560x1440 auto scale: **`docs/img/2026-12-05-scaled-window.png`** (1584x1320, gameplay frame on the 4x4 map, room 10 locked). The mouse points 150 px left and 60 px up of the player in logical pixels, and the beam points there. The pixel edges are sharp (nearest neighbour).
- Intro screen with the new KEYS line, rendered headless. All 7 lines fit inside the box above "Press ENTER or SPACE to start".
- `main.py` run headless for 4 s (dummy driver, desktop 1024x768 -> scale 1.0): it starts without errors.
- grep: `main.py` has no `atan2` or `mouse.get_pos()` aim any more. The only mouse use is `display.aim(pygame.mouse.get_pos(), (game.player.x, game.player.y))`, which maps the mouse to logical pixels first.

## MANUAL CHECK on Windows (not possible here)

All checks above ran on Linux with the dummy video driver. Please check on the 2560x1440 Windows PC:
1. `python main.py`: the window opens at about 1584x1320, centred, with the title bar fully visible and the bottom edge above the taskbar.
2. With Windows display scaling at 125 % and at 150 %, the image is sharp and not blurry, and the window is still about 1584x1320 real pixels (not 1.5x larger or cut off).
3. The flashlight follows the mouse exactly: at the default size, after dragging the window edge (wider and taller, so black bars appear), and in fullscreen. With the mouse on a black bar, the beam points toward the nearest edge.
4. F11 switches to fullscreen (black bars at the sides) and back to the previous window size, several times in a row. Esc still quits. Setting `"fullscreen": true` starts in fullscreen.
5. Optional: `"scale": 1.0` gives the old 960x800 window, and `"scale": 1.5` gives 1440x1200.

## Known limitations

- On a monitor with a different aspect ratio than 6:5 (960:800), fullscreen always has black bars. This is intended: the picture is never stretched.
- Non-integer scales (1.65) make some logical pixels 1 window pixel wider than others (nearest neighbour). Text and lines stay sharp but are slightly uneven. A scale like 1.5 or 2.0 (`display.scale`) avoids this where the screen allows.
- Re-centring the window uses `pygame._sdl2.video` (a semi-private pygame module, available in pygame 2.x). If it is missing, the window opens centred anyway (`SDL_VIDEO_CENTERED`). Only the re-centring after leaving fullscreen is skipped.
- There is no minimum window size. A very small window simply shows a very small picture.
- Mixed-DPI multi-monitor setups (moving the window to a screen with a different scaling) were not tested.
