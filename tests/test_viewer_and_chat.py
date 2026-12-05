"""Chat parsing for !swap / !move, the bridge with tuple args, the panel with room args,
the read-only viewer page / WebSocket, the viewer snapshot and the 4x4 HUD."""
import json
import random

import pygame
import pytest
from fastapi.testclient import TestClient

from chat.commands import format_command, parse_chat
from chat.sim import random_line
from game.config import load
from game.events import COMMANDS
from game.render import Renderer
from game.world import Game, Phase
from server.bridge import GameBridge
from server.panel import create_app

FORBIDDEN_KEYS = {"facing", "player", "player_x", "player_y", "player_room", "player_pos", "player_position"}


def all_keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from all_keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from all_keys(v)


# -- parsing -------------------------------------------------------------------------------------
def test_parse_chat_swap_and_move():
    assert parse_chat("!swap 3 7") == ("swap", (3, 7))
    assert parse_chat("  !SWAP 12 1 please") == ("swap", (12, 1))
    assert parse_chat("!swap 4 4") == ("swap", (4, 4))           # parsed; the game rejects it
    assert parse_chat("!move 5") == ("move", 5) and parse_chat("!Move 16 now") == ("move", 16)
    for bad in ("!swap", "!swap 3", "!swap a b", "!swap 3 x", "!swap -1 2", "!swap 3.0 4",
                "!swap ３ 4", "!move", "!move x", "!move 5.5", "!move -2", "!move ²"):
        assert parse_chat(bad) is None, bad
    assert parse_chat("!lock x") == ("lock", None)                 # unchanged lock behaviour


def test_format_command():
    assert format_command("swap", (3, 7)) == "!swap 3 7"
    assert format_command("move", 5) == "!move 5" and format_command("chaos") == "!chaos"


def test_bridge_repeat_limit_and_cooldown_with_tuple_args():
    b = GameBridge(per_user_cooldown=0, global_cooldown=0, repeat_limit=2, repeat_window=60)
    assert b.submit_text("twitch", "ann", "!swap 1 2")
    assert b.submit_text("twitch", "ann", "!swap 1 2")
    assert not b.submit_text("twitch", "ann", "!swap 1 2")           # same (name, tuple) signature
    assert not b.submit("twitch", "ann", "swap", [1, 2])             # a list counts as the same tuple
    assert b.submit_text("twitch", "ann", "!swap 2 1")               # different signature
    assert b.submit_text("twitch", "ann", "!move 3")
    cmds = b.drain_commands()
    assert [c[3] for c in cmds] == [(1, 2), (1, 2), (2, 1), 3]
    c = GameBridge(per_user_cooldown=60)
    assert c.submit_text("twitch", "bob", "!swap 1 2") and not c.submit_text("twitch", "bob", "!move 4")


def test_sim_chat_uses_layout_room_count():
    rng = random.Random(3)
    seen = set()
    for n_rooms in (16, 4):
        for _ in range(400):
            parsed = parse_chat(random_line(rng, n_rooms))
            assert parsed is not None
            name, arg = parsed
            seen.add(name)
            rooms = arg if isinstance(arg, tuple) else (arg,) if arg is not None else ()
            assert all(1 <= r <= n_rooms for r in rooms)
            if name == "swap":
                assert arg[0] != arg[1]
    assert seen == set(COMMANDS)


# -- panel -------------------------------------------------------------------------------------------
def test_panel_accepts_room_args_over_http_and_websocket(tmp_path):
    bridge = GameBridge()
    with TestClient(create_app(bridge, tmp_path / "p.db")) as client:
        assert client.post("/api/command/swap", json={"args": [3, 4]}).json() == {"ok": True}
        assert client.post("/api/command/move", json={"args": ["7"]}).json() == {"ok": True}
        assert client.post("/api/command/lock", json={"args": [2]}).json() == {"ok": True}
        assert client.post("/api/command/lock").json() == {"ok": True}
        assert client.post("/api/command/swap").json()["ok"] is False
        assert client.post("/api/command/swap", json={"args": [3]}).json()["ok"] is False
        assert client.post("/api/command/move", json={"args": ["x"]}).json()["ok"] is False
        with client.websocket_connect("/ws") as ws:
            assert "phase" in ws.receive_json()
            ws.send_json({"cmd": "swap", "args": [1, 2]})
            ws.send_json({"cmd": "move", "args": [9]})
            ws.send_json({"cmd": "move"})                               # missing room: ignored
            ws.receive_json()
            ws.receive_json()
    cmds = [(c[2], c[3]) for c in bridge.drain_commands()]
    assert cmds == [("swap", (3, 4)), ("move", 7), ("lock", 2), ("lock", None), ("swap", (1, 2)), ("move", 9)]


# -- viewer snapshot -----------------------------------------------------------------------------------
def test_viewer_snapshot_never_contains_player_position(game):
    L = game.layout
    for a, room in zip(game.angels, (1, 3, 7)):
        a.x, a.y = L.origin(room)[0] + 20, L.origin(room)[1] + 20
    for t in (0.0, 5.5, 7.5):
        game.elapsed = t
        snap = game.viewer_snapshot()
        keys = set(all_keys(snap))
        assert not keys & FORBIDDEN_KEYS
        assert [k for k in keys if "player" in k] == ["player_reveal"]
        assert "facing" not in json.dumps(snap)
        assert "x" not in snap and "y" not in snap
        px, py = round(game.player.x / L.width, 4), round(game.player.y / L.height, 4)
        for item in snap["angels"] + snap["digits"]:
            assert (item["x"], item["y"]) != (px, py)
    assert snap["n"] == 3 and len(snap["angels"]) == 3 and snap["move_uses_left"] == 3
    assert set(snap["cooldowns"]) == set(COMMANDS)


def test_viewer_reveal_timing(game):
    room = game.player_room()
    cases = [(0.0, None), (1.9, None), (4.99, None), (5.0, room), (6.9, room), (7.01, None),
             (9.9, None), (10.0, room), (11.99, room), (12.0, None), (15.5, room)]
    for t, expected in cases:
        game.elapsed = t
        assert game.viewer_snapshot()["player_reveal"] == expected, t
    game.elapsed = 0.0
    for _ in range(55):                                   # real game time accumulates through update()
        game.update(0.1, (0, 0), 0.0)
        if game.phase is not Phase.PLAYING:
            break
    if game.phase is Phase.PLAYING:
        assert game.viewer_snapshot()["player_reveal"] == game.player_room()
    game.elapsed = 5.5
    assert game.viewer_snapshot(intro=True)["player_reveal"] is None    # intro screen: never
    assert game.viewer_snapshot(intro=True)["phase"] == "intro"
    game.phase = Phase.WON
    snap = game.viewer_snapshot()
    assert snap["player_reveal"] is None and snap["phase"] == "won"


def test_viewer_reveal_follows_a_moved_player_room(game):
    game.elapsed = 5.2
    before = game.player_room()
    game.swap_rooms(before, 1)
    assert game.viewer_snapshot()["player_reveal"] == 1 != before


# -- viewer page and read-only socket ---------------------------------------------------------------------
def test_viewer_page_and_read_only_socket(game, tmp_path):
    bridge = GameBridge()
    bridge.set_snapshot(game.snapshot())
    bridge.set_viewer_snapshot(game.viewer_snapshot())
    bridge.add_log("ann: !move 5 -> secret")
    before = game.viewer_snapshot()
    with TestClient(create_app(bridge, tmp_path / "v.db")) as client:
        page = client.get("/viewer")
        assert page.status_code == 200 and "text/html" in page.headers["content-type"]
        assert "/ws/viewer" in page.text and "<canvas" in page.text
        assert "cdn" not in page.text.lower() and "http://" not in page.text and "https://" not in page.text
        assert "player_room" in client.get("/api/state").json()           # the panel still has it
        with client.websocket_connect("/ws/viewer") as ws:
            data = ws.receive_json()
            assert data["n"] == 3 and "player_reveal" in data
            assert "log" not in data and not set(all_keys(data)) & FORBIDDEN_KEYS
            ws.send_json({"cmd": "lock"})
            ws.send_json({"cmd": "restart"})
            ws.send_json({"cmd": "swap", "args": [1, 2]})
            ws.send_text("!chaos")
            ws.send_bytes(b"\x00\x01")
            ws.receive_json()
            ws.receive_json()
    assert bridge.drain_commands() == [] and bridge.drain_controls() == []
    assert game.viewer_snapshot() == before


# -- HUD on the real 4x4 map ----------------------------------------------------------------------------
def test_hud_draws_all_minimap_cells_inside_the_hud(tmp_path):
    cfg, layout = load()
    g = Game(cfg, layout, seed=2)
    L = g.layout
    assert L.n == 4
    pygame.init()
    pygame.display.set_mode((L.width, L.height + L.hud_h))
    r = Renderer(g)
    screen = r.canvas
    g.events.trigger("lock")
    g.events.trigger("move", next(rm for rm in L.rooms if rm != g.player_room()
                                  and rm not in {d.room for d in g.digits}))
    g.collected = [4]
    r.intro = True
    r.draw()
    r.intro = False
    for phase in (Phase.PLAYING, Phase.FINAL, Phase.WON, Phase.LOST):
        g.phase = phase
        r.draw()
        hud, panel = r.hud_layout["hud"], r.hud_layout["digits_panel"]
        cells = r.hud_layout["minimap"]
        assert len(cells) == 16 and len({(c.x, c.y) for c in cells}) == 16
        for c in cells:
            assert hud.contains(c) and panel.contains(c) and c.w >= 18 and c.h >= 18
        rows, cmd_panel = r.hud_layout["commands"], r.hud_layout["commands_panel"]
        assert len(rows) == len(COMMANDS)
        assert all(cmd_panel.contains(row) for row in rows)
        assert hud.bottom <= screen.get_height()
    pygame.image.save(screen, tmp_path / "hud.png")
