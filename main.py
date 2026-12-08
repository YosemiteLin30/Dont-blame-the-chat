"""Don't Blame the Chat, Blame the Game - run the game, control panel and Twitch bot.

  python main.py                       # game + control panel at http://127.0.0.1:8000
  python main.py --channel mychannel   # also read Twitch chat (needs TWITCH_TOKEN=oauth:...)
  python main.py --sim-chat            # fake chat commands for testing without Twitch

Controls: WASD move, mouse aims the flashlight, E interact / pick up, H help/pause, R restart, Esc quit.
"""
import argparse
import math
import threading
import time
from pathlib import Path

import pygame

from game.audio import Audio
from game.config import DATA_DIR, load
from game.db import SessionDB
from game.render import Renderer
from game.world import Game, Phase
from server.bridge import GameBridge
from server.services import run_services

FPS = 60
SNAPSHOT_EVERY = 0.2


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


def apply_commands(game, bridge, db, session, audio=None):
    for source, user, name, arg in bridge.drain_commands():
        ok, msg = game.events.trigger(name, arg)
        if ok and audio is not None:
            audio.chat_event(name)
        db.log_event(session.id, source, user, name, ok, msg)
        bridge.add_log(f"{user}: !{name} -> {msg}", ok)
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
        channel=args.channel, sim_chat=args.sim_chat)).start()

    pygame.mixer.pre_init(22050, -16, 2, 512)
    pygame.init()
    L = game.layout
    screen = pygame.display.set_mode((L.width, L.height + L.hud_h))
    pygame.display.set_caption("Don't Blame the Chat, Blame the Game")
    renderer = Renderer(game, screen)
    audio = Audio(game)
    clock, last_snap, running = pygame.time.Clock(), 0.0, True
    started = False
    print(f"Control panel: http://{args.host}:{args.port}/")
    renderer.intro = True

    while running:
        dt = min(clock.tick(FPS) / 1000, 0.05)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.MOUSEBUTTONDOWN and renderer.choosing:
                picked = renderer.character_at(event.pos)
                if picked is not None:               # clicking a character picks it and starts
                    renderer.character = picked
                    renderer.choosing = False
                    started = True
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif renderer.intro and event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_h):
                    renderer.intro = False           # close the help page
                    renderer.choosing = not started  # first time: pick a character next
                elif renderer.choosing and event.key in (pygame.K_LEFT, pygame.K_a):
                    renderer.choose(-1)
                elif renderer.choosing and event.key in (pygame.K_RIGHT, pygame.K_d):
                    renderer.choose(1)
                elif renderer.choosing and event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    renderer.choosing = False
                    started = True
                elif started and event.key == pygame.K_h and game.running():
                    renderer.intro = True            # reopen help; the game pauses meanwhile
                    audio.stop()
                elif started and event.key == pygame.K_r and not game.running():
                    bridge.restart()
                else:
                    if started:
                        handle_key(game, event)
        if renderer.intro or renderer.choosing:      # menus open: nothing moves, chat is ignored
            bridge.drain_commands()
            bridge.drain_controls()
            renderer.draw(dt)
            pygame.display.flip()
            continue
        if "restart" in bridge.drain_controls():
            game.reset()
            audio.stop()
            session = Session(db, game)
            bridge.add_log("New game started")
        apply_commands(game, bridge, db, session, audio)

        keys = pygame.key.get_pressed()
        move = (keys[pygame.K_d] - keys[pygame.K_a], keys[pygame.K_s] - keys[pygame.K_w])
        mx, my = pygame.mouse.get_pos()
        aim = math.atan2(my - game.player.y, mx - game.player.x)
        was_running = game.running()
        game.update(dt, move, aim)
        if was_running and game.phase is Phase.LOST:
            audio.death()
        session.close_if_over()
        audio.update(dt)

        renderer.draw(dt)
        pygame.display.flip()
        if time.monotonic() - last_snap > SNAPSHOT_EVERY:
            bridge.set_snapshot(game.snapshot())
            last_snap = time.monotonic()
    session.close_if_over()
    db.close()
    pygame.quit()


if __name__ == "__main__":
    main()
