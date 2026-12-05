"""Display scaling: auto scale, fit rect, mouse mapping, aim, presenting the canvas, config."""
import ctypes
import math
import sys

import pygame
import pytest

from game import display as disp
from game.config import load
from game.display import (Display, aim_angle, auto_scale, display_settings, enable_dpi_awareness, fit_rect,
                          initial_window_size, present, scaled_size, window_to_logical)
from game.render import Renderer
from game.world import Phase

LOGICAL = (960, 800)            # the real 4x4 layout: 960 x (648 + 152)


# -- auto_scale ------------------------------------------------------------------------------
def fits(desktop, scale, logical=LOGICAL):
    w, h = scaled_size(logical, scale)
    return w <= desktop[0] * 0.95 and h <= desktop[1] - 120


def test_auto_scale_2560x1440():
    s = auto_scale(LOGICAL, (2560, 1440))
    assert s == pytest.approx(1.65)
    assert scaled_size(LOGICAL, s) == (1584, 1320)
    assert fits((2560, 1440), s)                      # whole window incl. the 120 px reserve


def test_auto_scale_1920x1080_fits():
    s = auto_scale(LOGICAL, (1920, 1080))
    assert s == pytest.approx(1.2) and fits((1920, 1080), s)


def test_auto_scale_tiny_desktop_is_one():
    assert auto_scale(LOGICAL, (1024, 768)) == 1.0
    assert auto_scale(LOGICAL, (640, 480)) == 1.0


@pytest.mark.parametrize("desktop", [(2560, 1440), (1920, 1080), (3840, 2160), (1366, 768), (2560, 1600),
                                     (3440, 1440), (1280, 1024), (5120, 2880), (2736, 1824)])
def test_auto_scale_is_a_multiple_of_005_and_the_largest_that_fits(desktop):
    s = auto_scale(LOGICAL, desktop)
    assert abs(s * 20 - round(s * 20)) < 1e-9
    assert s >= 1.0
    if s > 1.0:
        assert fits(desktop, s)
        assert not fits(desktop, s + 0.05)


# -- fit_rect -----------------------------------------------------------------------------------
def test_fit_rect_same_aspect_has_no_bars():
    assert fit_rect(LOGICAL, (960, 800)) == (0, 0, 960, 800)
    assert fit_rect(LOGICAL, (1584, 1320)) == (0, 0, 1584, 1320)


def test_fit_rect_wider_window_has_side_bars():
    x, y, w, h = fit_rect(LOGICAL, (2560, 1440))      # fullscreen on 2560x1440
    assert (w, h) == (1728, 1440) and y == 0
    assert x == (2560 - 1728) // 2 == 416


def test_fit_rect_taller_window_has_top_and_bottom_bars():
    x, y, w, h = fit_rect(LOGICAL, (960, 1200))
    assert (x, w, h) == (0, 960, 800) and y == 200


def test_fit_rect_is_centred_and_keeps_the_aspect():
    for window in ((1000, 500), (700, 1300), (1600, 1333), (321, 987)):
        x, y, w, h = fit_rect(LOGICAL, window)
        assert w <= window[0] and h <= window[1]
        assert abs((window[0] - w) - 2 * x) <= 1 and abs((window[1] - h) - 2 * y) <= 1
        assert w / h == pytest.approx(960 / 800, rel=0.01)
        assert w == window[0] or h == window[1]          # largest fit: touches one side
    assert fit_rect(LOGICAL, (0, 0)) == (0, 0, 0, 0)


# -- window_to_logical ------------------------------------------------------------------------------
def test_window_to_logical_identity_at_scale_one():
    for p in ((0, 0), (123, 456), (959, 799)):
        assert window_to_logical(p, LOGICAL, LOGICAL) == pytest.approx(p)


def test_window_to_logical_at_165():
    assert window_to_logical((825, 165), LOGICAL, (1584, 1320)) == pytest.approx((500, 100))
    assert window_to_logical((1584, 1320), LOGICAL, (1584, 1320)) == pytest.approx((960, 800))


def test_window_to_logical_with_side_and_top_bars():
    assert window_to_logical((416 + 900, 180), LOGICAL, (2560, 1440)) == pytest.approx((500, 100))
    assert window_to_logical((480, 200 + 400), LOGICAL, (960, 1200)) == pytest.approx((480, 400))


def test_window_to_logical_clamps_on_the_bars():
    assert window_to_logical((10, 720), LOGICAL, (2560, 1440)) == pytest.approx((0, 400))       # left bar
    assert window_to_logical((2550, 720), LOGICAL, (2560, 1440)) == pytest.approx((960, 400))   # right bar
    assert window_to_logical((480, 50), LOGICAL, (960, 1200)) == pytest.approx((480, 0))        # top bar
    assert window_to_logical((480, 1190), LOGICAL, (960, 1200)) == pytest.approx((480, 800))    # bottom bar
    assert window_to_logical((-50, 5000), LOGICAL, (1584, 1320)) == pytest.approx((0, 800))     # outside


@pytest.mark.parametrize("window", [(960, 800), (1584, 1320), (2560, 1440), (960, 1200), (1000, 500), (777, 1111)])
def test_window_to_logical_round_trips_with_fit_rect(window):
    x, y, w, h = fit_rect(LOGICAL, window)
    for lx, ly in ((0, 0), (480, 400), (123.5, 700.25), (960, 800), (17, 799)):
        wx, wy = x + lx * w / LOGICAL[0], y + ly * h / LOGICAL[1]
        assert window_to_logical((wx, wy), LOGICAL, window) == pytest.approx((lx, ly))


# -- aim ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("window", [(1584, 1320), (2560, 1440), (960, 1200), (1300, 700)])
def test_aim_matches_scale_one(window):
    player = (300.0, 200.0)
    x, y, w, h = fit_rect(LOGICAL, window)
    for target in ((500, 100), (100, 400), (300, 640), (900, 20), (20, 20)):
        ref = aim_angle(target, player, LOGICAL, LOGICAL)
        assert ref == pytest.approx(math.atan2(target[1] - player[1], target[0] - player[0]))
        mouse = (round(x + target[0] * w / LOGICAL[0]), round(y + target[1] * h / LOGICAL[1]))   # integer pixels
        got = aim_angle(mouse, player, LOGICAL, window)
        assert abs(math.remainder(got - ref, math.tau)) < 0.01


# -- renderer canvas and presenting ---------------------------------------------------------------------
def test_renderer_draws_logical_canvas_in_every_phase_and_presents(cfgs):
    from game.world import Game
    cfg, layout = load()
    g = Game(cfg, layout, seed=3)
    pygame.init()
    pygame.display.set_mode((1584, 1320))
    r = Renderer(g)
    assert r.canvas.get_size() == r.logical_size == LOGICAL
    r.intro = True
    r.draw()
    assert r.canvas.get_size() == LOGICAL
    r.intro = False
    for phase in (Phase.PLAYING, Phase.FINAL, Phase.WON, Phase.LOST):
        g.phase = phase
        r.draw()
        assert r.canvas.get_size() == LOGICAL

    cache = {}
    for size in ((1584, 1320), (960, 800), (1200, 600), (700, 1000), (2560, 1440)):
        window = pygame.display.set_mode(size, pygame.RESIZABLE)
        r.draw()
        rect = present(r.canvas, window, cache)
        assert tuple(rect) == fit_rect(LOGICAL, size)
        assert window.get_rect().contains(rect)
        if rect.x > 0:                                         # side bars are black
            assert window.get_at((0, size[1] // 2))[:3] == (0, 0, 0)
            assert window.get_at((size[0] - 1, size[1] // 2))[:3] == (0, 0, 0)
        if rect.y > 0:                                         # top / bottom bars are black
            assert window.get_at((size[0] // 2, 0))[:3] == (0, 0, 0)
            assert window.get_at((size[0] // 2, size[1] - 1))[:3] == (0, 0, 0)
        # nearest neighbour: the window pixel shows exactly the canvas pixel it maps to
        lx, ly = 480, 700
        wx, wy = rect.x + int(lx * rect.w / LOGICAL[0]), rect.y + int(ly * rect.h / LOGICAL[1])
        sx, sy = (int(v) for v in window_to_logical((wx, wy), LOGICAL, size))
        assert window.get_at((wx, wy))[:3] in {r.canvas.get_at((sx + dx, sy + dy))[:3]
                                              for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    present(r.canvas, pygame.display.set_mode((1, 1)), cache)  # tiny window: no error


def test_display_window_resize_and_f11(monkeypatch):
    pygame.init()
    monkeypatch.setattr(disp, "desktop_size", lambda: (2560, 1440))
    d = Display(LOGICAL, "auto", False)
    assert d.window_size() == (1584, 1320) and not d.fullscreen
    d2 = Display(LOGICAL, 1.5, False)
    assert d2.window_size() == (1440, 1200)
    assert d2.handle_event(pygame.event.Event(pygame.VIDEORESIZE, size=(1000, 500), w=1000, h=500))
    assert d2.windowed_size == (1000, 500)
    pygame.display.set_mode((1000, 500), pygame.RESIZABLE)    # what SDL does on a real resize
    assert d2.to_logical((500, 250)) == pytest.approx((480, 400))
    assert d2.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11, mod=0, unicode="", scancode=0))
    assert d2.fullscreen
    canvas = pygame.Surface(LOGICAL)
    d2.present(canvas)
    d2.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11, mod=0, unicode="", scancode=0))
    assert not d2.fullscreen and d2.window_size() == (1000, 500)
    assert not d2.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode="", scancode=0))
    d3 = Display(LOGICAL, "auto", True)                    # display.fullscreen: true
    assert d3.fullscreen and d3.windowed_size == (1584, 1320)
    d3.toggle_fullscreen()
    assert d3.window_size() == (1584, 1320)


def test_initial_window_size():
    assert initial_window_size(LOGICAL, "auto", (2560, 1440)) == (1584, 1320)
    assert initial_window_size(LOGICAL, "auto", None) == LOGICAL          # desktop unknown
    assert initial_window_size(LOGICAL, 1.5, (800, 600)) == (1440, 1200)   # a fixed number is used as given


# -- config and DPI -------------------------------------------------------------------------------------
def test_config_without_display_key_uses_defaults(cfgs):
    cfg, _ = cfgs
    assert "display" not in cfg                             # tests/data/config.json
    assert display_settings(cfg) == ("auto", False)
    assert display_settings(load()[0]) == ("auto", False)   # data/config.json
    assert display_settings({"display": {"scale": 1.5, "fullscreen": True}}) == (1.5, True)
    assert display_settings({"display": {"scale": 2}}) == (2.0, False)
    for bad in ("big", 0, -1, True, None, float("nan")):
        assert display_settings({"display": {"scale": bad}})[0] == "auto"
    assert display_settings({"display": None}) == ("auto", False)


def test_dpi_awareness_never_raises(monkeypatch):
    if sys.platform != "win32":
        assert enable_dpi_awareness() is False
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delattr(ctypes, "windll", raising=False)
    assert enable_dpi_awareness() is False                   # no windll at all

    calls = []

    class Shcore:
        def SetProcessDpiAwareness(self, level):
            raise OSError("old Windows")

    class User32:
        def SetProcessDPIAware(self):
            calls.append("user32")

    class Windll:
        shcore, user32 = Shcore(), User32()

    monkeypatch.setattr(ctypes, "windll", Windll(), raising=False)
    assert enable_dpi_awareness() is True and calls == ["user32"]
