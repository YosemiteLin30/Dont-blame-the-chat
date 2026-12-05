"""Display scaling: the game draws on a fixed logical canvas that is scaled to the window.

Gameplay always runs in logical pixels (layout.width x (layout.height + layout.hud_h)).
The window may be any size: the canvas is scaled uniformly (aspect ratio kept, nearest
neighbour) to the largest size that fits, centred, with black bars around it. Mouse
positions are mapped back to logical pixels with `window_to_logical()`.

The math lives in pure functions so it can be tested without a display.
"""
import math
import os
import sys

import pygame

SCALE_STEP = 0.05           # "auto" scale is rounded down to a multiple of this
WIDTH_MARGIN = 0.95         # the window uses at most 95 % of the desktop width
HEIGHT_RESERVE = 120        # pixels kept free for the title bar and the Windows taskbar
DEFAULT_DISPLAY = {"scale": "auto", "fullscreen": False}


def display_settings(cfg):
    """Return (scale, fullscreen) from cfg["display"] with safe defaults.

    scale is "auto" or a positive float; anything missing or invalid becomes "auto".
    """
    d = cfg.get("display") or {}
    scale = d.get("scale", "auto")
    if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not math.isfinite(scale) or scale <= 0:
        scale = "auto"
    else:
        scale = float(scale)
    return scale, bool(d.get("fullscreen", False))


def auto_scale(logical_size, desktop_size):
    """Largest scale (multiple of 0.05, at least 1.0) whose window fits on the desktop.

    The window may use 95 % of the desktop width and the desktop height minus 120 px
    (title bar + taskbar). 960x800 on 2560x1440 gives 1.65 (window 1584x1320).
    """
    lw, lh = logical_size
    dw, dh = desktop_size
    fit = min(dw * WIDTH_MARGIN / lw, (dh - HEIGHT_RESERVE) / lh)
    steps = math.floor(fit / SCALE_STEP + 1e-6)          # epsilon: 1.65 / 0.05 is 32.999...
    return max(1.0, round(steps * SCALE_STEP, 2))


def scaled_size(logical_size, scale):
    """Window size in pixels for a logical size and a scale factor."""
    return max(1, int(round(logical_size[0] * scale))), max(1, int(round(logical_size[1] * scale)))


def fit_rect(logical_size, window_size):
    """(x, y, w, h) of the largest centred rect with the logical aspect ratio inside the window."""
    lw, lh = logical_size
    ww, wh = window_size
    if ww <= 0 or wh <= 0:
        return 0, 0, 0, 0
    scale = min(ww / lw, wh / lh)
    w = min(ww, int(round(lw * scale)))
    h = min(wh, int(round(lh * scale)))
    return (ww - w) // 2, (wh - h) // 2, w, h


def window_to_logical(pos, logical_size, window_size):
    """Map a window pixel position to logical canvas coordinates (floats).

    A position on a black bar (or outside the window) is clamped to the canvas edge.
    """
    lw, lh = logical_size
    x, y, w, h = fit_rect(logical_size, window_size)
    if w <= 0 or h <= 0:
        return lw / 2, lh / 2
    lx = (pos[0] - x) * lw / w
    ly = (pos[1] - y) * lh / h
    return min(max(lx, 0.0), float(lw)), min(max(ly, 0.0), float(lh))


def aim_angle(mouse_pos, player_pos, logical_size, window_size):
    """Flashlight angle from the player to the mouse, both in logical coordinates."""
    mx, my = window_to_logical(mouse_pos, logical_size, window_size)
    return math.atan2(my - player_pos[1], mx - player_pos[0])


def present(canvas, window, cache=None):
    """Scale `canvas` into `window` (aspect kept, nearest neighbour, black bars).

    `cache` is an optional dict that keeps the scaled surface between frames so no new
    surface is allocated while the window size stays the same. Returns the target rect.
    """
    window.fill((0, 0, 0))
    x, y, w, h = fit_rect(canvas.get_size(), window.get_size())
    if w <= 0 or h <= 0:
        return pygame.Rect(0, 0, 0, 0)
    if (w, h) == canvas.get_size():
        window.blit(canvas, (x, y))
    else:
        scaled = None if cache is None else cache.get("scaled")
        if scaled is None or scaled.get_size() != (w, h):
            scaled = pygame.Surface((w, h))
            if cache is not None:
                cache["scaled"] = scaled
        pygame.transform.scale(canvas, (w, h), scaled)     # nearest neighbour: sharp pixels
        window.blit(scaled, (x, y))
    return pygame.Rect(x, y, w, h)


# -- window setup -------------------------------------------------------------------------
def enable_dpi_awareness():
    """On Windows, stop the OS from stretching (and blurring) the window a second time.

    Must run before pygame.init(). Returns True if a DPI call succeeded; never raises.
    """
    if sys.platform != "win32":
        return False
    try:
        import ctypes
    except Exception:
        return False
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)      # per-monitor aware (Windows 8.1+)
        return True
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()           # system aware (Vista+)
        return True
    except Exception:
        return False


def desktop_size():
    """Size of the first desktop, or None if the video driver cannot tell."""
    try:
        sizes = pygame.display.get_desktop_sizes()
    except Exception:
        return None
    return tuple(sizes[0]) if sizes else None


def initial_window_size(logical_size, scale_setting, desktop=None):
    """Windowed size for the config scale ("auto" uses the desktop size, if known)."""
    if scale_setting == "auto":
        scale = auto_scale(logical_size, desktop) if desktop else 1.0
    else:
        scale = float(scale_setting)
    return scaled_size(logical_size, scale)


def center_window():
    """Centre the existing window on its display (best effort, never raises)."""
    try:
        from pygame._sdl2.video import WINDOWPOS_CENTERED, Window
        Window.from_display_module().position = (WINDOWPOS_CENTERED, WINDOWPOS_CENTERED)
    except Exception:
        pass


class Display:
    """The game window: windowed (resizable, centred) or fullscreen, toggled with F11."""

    def __init__(self, logical_size, scale_setting="auto", fullscreen=False,
                 caption="Don't Blame the Chat, Blame the Game"):
        self.logical_size = tuple(logical_size)
        os.environ["SDL_VIDEO_CENTERED"] = "1"          # centred, so the title bar is on screen
        self.windowed_size = initial_window_size(self.logical_size, scale_setting, desktop_size())
        self.fullscreen = False
        self.opened = False             # True once this object has opened the window
        self.cache = {}
        pygame.display.set_caption(caption)
        if fullscreen:
            self.set_fullscreen(True)
        else:
            self._open_windowed()

    def _open_windowed(self):
        surf = pygame.display.set_mode(self.windowed_size, pygame.RESIZABLE)
        if surf.get_size() != tuple(self.windowed_size):
            # leaving fullscreen, SDL may keep the desktop size on the first call: ask again
            pygame.display.set_mode(self.windowed_size, pygame.RESIZABLE)
        self.opened = True
        center_window()

    @property
    def window(self):
        return pygame.display.get_surface()

    def window_size(self):
        surf = self.window
        return surf.get_size() if surf is not None else self.windowed_size

    def set_fullscreen(self, on):
        if self.opened and on == self.fullscreen:
            return
        if on:
            if self.opened and self.window is not None:
                self.windowed_size = self.window.get_size()     # remember the size to go back to
            pygame.display.set_mode((0, 0), pygame.FULLSCREEN)   # desktop resolution
            self.fullscreen = self.opened = True
        else:
            self.fullscreen = False
            self._open_windowed()

    def toggle_fullscreen(self):
        self.set_fullscreen(not self.fullscreen)

    def handle_event(self, event):
        """Track resizes and F11. Returns True if the event was used."""
        if event.type == pygame.VIDEORESIZE and not self.fullscreen:
            self.windowed_size = tuple(event.size)
            return True
        if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
            self.toggle_fullscreen()
            return True
        return False

    def to_logical(self, pos):
        return window_to_logical(pos, self.logical_size, self.window_size())

    def aim(self, mouse_pos, player_pos):
        return aim_angle(mouse_pos, player_pos, self.logical_size, self.window_size())

    def present(self, canvas):
        rect = present(canvas, self.window, self.cache)
        pygame.display.flip()
        return rect
