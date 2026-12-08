"""Weeping Angel poses, blackout lightning and the horror sound."""
import math

import pygame

from game.angel import POSE_TIERS
from game.audio import Audio, stereo
from game.render import POSE_ART, Renderer
from game.world import Phase
from tests.test_game import far_angels, place


def poses_seen(game, angel, distance):
    place(game, angel, game.player.x + distance, game.player.y)
    seen = set()
    for _ in range(40):
        game.update(0.0, (0, 0), 0.0)               # lit: frozen
        game.update(0.0, (0, 0), math.pi)           # look away: it changes pose
        seen.add(angel.pose)
        place(game, angel, game.player.x + distance, game.player.y)
    return seen


def test_angels_change_pose_when_you_look_away_and_closer_is_more_aggressive(game):
    far_angels(game)
    a = game.angels[0]
    assert poses_seen(game, a, 50) == {3, 4}        # up close: reaching or lunging
    assert poses_seen(game, a, 200) == {1, 2}
    assert all(len(art) == 18 and all(len(row) == 16 for row in art) for art in POSE_ART)
    assert max(p for _, poses in POSE_TIERS for p in poses) < len(POSE_ART)


def test_pose_stays_while_the_angel_is_lit(game):
    far_angels(game)
    a = game.angels[0]
    place(game, a, game.player.x + 120, game.player.y)
    a.pose = 2
    for _ in range(10):
        game.update(0.01, (0, 0), 0.0)
    assert a.pose == 2


def test_lightning_flashes_for_one_frame_during_blackouts(game):
    pygame.init()
    L = game.layout
    r = Renderer(game, pygame.display.set_mode((L.width, L.height + L.hud_h)))
    far_angels(game)
    r.draw(1 / 60)
    assert r.lightning_left == 0
    game.events.trigger("blackout")
    flashes = 0
    for _ in range(60 * 3):
        r.draw(1 / 60)
        flashes += r.lightning_left > 0
    assert 1 <= flashes <= 2                         # one-frame flashes, a few seconds apart
    game.events.blackout_left = 0
    game.phase = Phase.WON
    for _ in range(60 * 4):
        r.draw(1 / 60)
        assert r.lightning_left == 0


def test_angels_report_movement_for_the_grinding_sound(game):
    far_angels(game)
    a = game.angels[0]
    place(game, a, game.player.x + 120, game.player.y)
    game.update(0.1, (0, 0), 0.0)
    assert not a.moving                              # frozen in the beam
    game.update(0.1, (0, 0), math.pi)
    game.update(0.1, (0, 0), math.pi)
    assert a.moving


def test_audio_pans_and_is_safe_without_a_sound_device(game):
    left, right = stereo(1.0, 1.0)
    assert left == 0 and right == 1
    assert stereo(0.5, 0.0) == (0.5, 0.5)
    audio = Audio(game)
    place(game, game.angels[0], game.player.x + 100, game.player.y)
    for _ in range(5):
        game.update(0.05, (0, 0), math.pi)
        audio.update(0.05)
    audio.stop()


def test_every_chat_command_and_death_has_a_sound(game):
    from game.events import COMMANDS
    audio = Audio(game)
    if not audio.ok:                                  # no mixer available on this machine
        return
    for name in ("lock", "shuffle", "blackout", "speed", "shriek"):
        assert audio.sounds[name].get_length() > 0.3
    for name in COMMANDS:
        audio.chat_event(name)
    audio.death()


def test_player_is_a_person_facing_where_the_light_points(game):
    from game.render import PLAYER_ART
    pygame.init()
    L = game.layout
    r = Renderer(game, pygame.display.set_mode((L.width, L.height + L.hud_h)))
    for directions in PLAYER_ART.values():
        for frames in directions.values():
            assert all(len(f) == 16 and all(len(row) == 12 for row in f) for f in frames)
    for facing in (0.0, math.pi / 2, math.pi, -math.pi / 2):
        game.player.facing = facing
        r.draw()
    assert {k[1] for k in r._sprites if k[0] == "player"} == {"right", "down", "left", "up"}


def test_character_select_changes_the_player_look(game):
    from game.render import CHARACTERS
    pygame.init()
    L = game.layout
    r = Renderer(game, pygame.display.set_mode((L.width, L.height + L.hud_h)))
    assert len(CHARACTERS) >= 4
    r.choosing = True
    r.draw()
    assert len(r.card_rects) == len(CHARACTERS)
    assert r.character_at(r.card_rects[2].center) == 2 and r.character_at((0, 0)) is None
    r.choose(-1)
    assert r.character == len(CHARACTERS) - 1
    r.choose(1)
    assert r.character == 0
    looks = set()
    for i in range(len(CHARACTERS)):
        sprite = r._player_sprite("down", 0, i)
        looks.add(pygame.image.tostring(sprite, "RGBA"))
    assert len(looks) == len(CHARACTERS)                 # every character looks different
    r.choosing, r.character = False, 3
    r.draw()
    assert any(k[0] == "player" and k[3] == 3 for k in r._sprites)
