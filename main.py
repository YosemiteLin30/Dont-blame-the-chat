"""Don't Blame the Chat, Blame the Game - run the game, control panel and Twitch bot.

  python main.py                       # game + control panel at http://127.0.0.1:8000
  python main.py --channel mychannel   # also read Twitch chat (needs TWITCH_TOKEN=oauth:...)
  python main.py --sim-chat            # fake chat commands for testing without Twitch

Stream page for OBS (never shows the player's position): http://127.0.0.1:8000/viewer

Controls: WASD move, mouse aims the flashlight, E interact / pick up, R restart,
F11 fullscreen on / off, Esc quit. The window can be resized (the picture keeps its aspect ratio).
"""
import argparse
import threading
import time
from pathlib import Path

import pygame

from chat.commands import format_command
from game.config import DATA_DIR, load
from game.db import SessionDB
from game.display import Display, display_settings, enable_dpi_awareness
from game.render import Renderer
from game.world import Game, Phase
from server.bridge import GameBridge
from server.services import run_services

FPS = 60
SNAPSHOT_EVERY = 0.2
VIEWER_EVERY = 0.1      # viewer_snapshot() for the stream page, ~10 Hz


class Session:
    """Keeps one DB session row per round."""

    def __init__(self, db, game):
        self.db, self.game = db, game
        self.id = db.start_session()
        self.closed = False

    def close_if_over(self):
        if not self.closed and not self.game.running():
            self.db.end_session(self.id, self.game.phase.value, len(self.game.collected), self.game.elapsed)
            self.closed = True


def apply_commands(game, bridge, db, session):
    for source, user, name, arg in bridge.drain_commands():
        ok, msg = game.events.trigger(name, arg)
        db.log_event(session.id, source, user, name, ok, msg)
        bridge.add_log(f"{user}: {format_command(name, arg)} -> {msg}", ok)
        if ok:
            game.say(f"{user}: {msg}", 2.5)


def handle_key(game, event):
    if event.key == pygame.K_e:
        game.interact()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--channel", help="Twitch channel to read (needs TWITCH_TOKEN env var)")
    ap.add_argument("--sim-chat", action="store_true", help="simulate random chat commands")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000, help="control panel port")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--db", default=str(DATA_DIR / "sessions.db"))
    args = ap.parse_args(argv)

    cfg, layout_data = load()
    game = Game(cfg, layout_data, seed=args.seed)
    chat_cfg = cfg["chat"]
    bridge = GameBridge(
        chat_cfg["per_user_cooldown"],
        chat_cfg.get("global_cooldown", 0.0),
        chat_cfg.get("repeat_limit", 0),
        chat_cfg.get("repeat_window", 5.0),
    )
    db = SessionDB(args.db)
    session = Session(db, game)
    threading.Thread(target=run_services, daemon=True, kwargs=dict(
        bridge=bridge, host=args.host, port=args.port, db_path=args.db,
        channel=args.channel, sim_chat=args.sim_chat, n_rooms=len(game.layout.rooms))).start()

    enable_dpi_awareness()              # Windows: no second (blurry) stretch by display scaling
    pygame.init()
    renderer = Renderer(game)           # draws on a fixed logical canvas
    scale, fullscreen = display_settings(cfg)
    display = Display(renderer.logical_size, scale, fullscreen)
    clock, last_snap, last_viewer, running = pygame.time.Clock(), 0.0, 0.0, True
    started = False
    print(f"Control panel (streamer only): http://{args.host}:{args.port}/")
    print(f"Stream page (OBS Browser Source): http://{args.host}:{args.port}/viewer")
    renderer.intro = True

    while running:
        dt = min(clock.tick(FPS) / 1000, 0.05)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif display.handle_event(event):       # window resize, F11
                pass
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif not started and event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    started = True
                    renderer.intro = False
                elif started and event.key == pygame.K_r and not game.running():
                    bridge.restart()
                else:
                    if started:
                        handle_key(game, event)
        if not started:
            bridge.drain_commands()
            bridge.drain_controls()
            if time.monotonic() - last_viewer > VIEWER_EVERY:
                bridge.set_viewer_snapshot(game.viewer_snapshot(intro=True))
                last_viewer = time.monotonic()
            renderer.draw()
            display.present(renderer.canvas)
            continue
        if "restart" in bridge.drain_controls():
            game.reset()
            session = Session(db, game)
            bridge.add_log("New game started")
        apply_commands(game, bridge, db, session)

        keys = pygame.key.get_pressed()
        move = (keys[pygame.K_d] - keys[pygame.K_a], keys[pygame.K_s] - keys[pygame.K_w])
        # the mouse is in window pixels: map it to the logical canvas before aiming
        aim = display.aim(pygame.mouse.get_pos(), (game.player.x, game.player.y))
        game.update(dt, move, aim)
        session.close_if_over()

        renderer.draw()
        display.present(renderer.canvas)
        if time.monotonic() - last_snap > SNAPSHOT_EVERY:
            bridge.set_snapshot(game.snapshot())
            last_snap = time.monotonic()
        if time.monotonic() - last_viewer > VIEWER_EVERY:
            bridge.set_viewer_snapshot(game.viewer_snapshot())
            last_viewer = time.monotonic()
    session.close_if_over()
    db.close()
    pygame.quit()


if __name__ == "__main__":
    main()
