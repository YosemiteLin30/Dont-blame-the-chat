"""Room mapping (shuffle / chaos / swap), !move, the softlock fix and lock seals on the player.

Uses the fixed 3x3 test layout: rooms 320x216, start room 5, exit room 6, player radius 9.
"""
import math

import pytest

from game.angel import AngelState
from game.geometry import circle_hits_rect, segment_blocked
from game.world import Game, Phase


def park_angels(game, rooms=(3, 9, 7)):
    """Put the angels in far room corners so they do not interfere."""
    L = game.layout
    for a, room in zip(game.angels, rooms):
        ox, oy = L.origin(room)
        a.x, a.y = ox + 20, oy + 20


def offset(game, x, y):
    L = game.layout
    ox, oy = L.origin(L.room_of(x, y))
    return x - ox, y - oy


def overlaps_static(game):
    p, r = game.player, game.cfg["player"]["radius"]
    return any(circle_hits_rect(p.x, p.y, r, w) for w in game.static_walls())


# -- shuffle -------------------------------------------------------------------------------------
def test_shuffle_is_never_identity_and_can_move_the_players_room(cfgs):
    cfg, layout = cfgs
    moved_player = 0
    for seed in range(40):
        g = Game(cfg, layout, seed=seed)
        before = g.player_room()
        mapping = g.shuffle_rooms()
        assert sorted(mapping) == sorted(mapping.values()) == g.layout.rooms
        assert any(mapping[r] != r for r in mapping)                 # never the identity
        assert g.player_room() == mapping[before]
        moved_player += mapping[before] != before
    assert moved_player > 0


def test_player_room_moves_in_final_phase(game):
    park_angels(game)
    game.phase = Phase.FINAL
    before = game.player_room()
    off = offset(game, game.player.x, game.player.y)
    game.swap_rooms(before, 1)
    assert game.player_room() == 1 and offset(game, game.player.x, game.player.y) == pytest.approx(off)


def test_apply_room_mapping_rejects_non_permutations(game):
    with pytest.raises(ValueError):
        game.apply_room_mapping({1: 2, 2: 2})
    with pytest.raises(ValueError):
        game.apply_room_mapping({1: 42, 42: 1})


# -- locks follow their room -------------------------------------------------------------------------
def test_locks_follow_shuffle_swap_and_chaos(game):
    park_angels(game)
    game.events.locked = {2: 1.5}
    mapping = game.shuffle_rooms()
    assert game.events.locked == {mapping[2]: 1.5}

    game.events.locked = {2: 1.2, 9: 0.7}
    assert game.events.trigger("swap", (2, 4))[0]
    assert game.events.locked == {4: 1.2, 9: 0.7}

    game.events.locked = {3: 1.0}
    assert game.events.trigger("chaos")[0]
    assert game.events.locked == {game.last_mapping[3]: 1.0}


# -- !swap ---------------------------------------------------------------------------------------------
def test_swap_moves_everything_including_the_player(game):
    L = game.layout
    park_angels(game, rooms=(1, 9, 7))
    angel = game.angels[0]                                            # in room 1
    a_off = offset(game, angel.x, angel.y)
    p_off = offset(game, game.player.x, game.player.y)
    ok, msg = game.events.trigger("swap", (5, 1))                     # 5 = the player's room
    assert ok and "swapped" in msg
    assert game.player_room() == 1 and offset(game, game.player.x, game.player.y) == pytest.approx(p_off)
    assert L.room_of(angel.x, angel.y) == 5 and offset(game, angel.x, angel.y) == pytest.approx(a_off)
    assert game.events.cooldown["swap"] == game.cfg["events"]["swap"]["cooldown"] == 10
    ok, msg = game.events.trigger("swap", (2, 3))
    assert not ok and "cooldown" in msg


@pytest.mark.parametrize("arg", [(5, 5), (0, 1), (1, 99), None, (1,), (1, 2, 3), "12", (True, 2), (1.0, 2)])
def test_swap_invalid_args_cost_no_cooldown(game, arg):
    before = (game.player.x, game.player.y)
    ok, _ = game.events.trigger("swap", arg)
    assert not ok and game.events.cooldown["swap"] == 0
    assert (game.player.x, game.player.y) == before


def test_swap_has_unlimited_uses(game):
    park_angels(game)
    for _ in range(5):
        assert game.events.trigger("swap", (1, 2))[0]
        game.events.cooldown["swap"] = 0


# -- !move ---------------------------------------------------------------------------------------------
def free_room(game):
    taken = {d.room for d in game.digits if not d.taken}
    return next(r for r in game.layout.rooms if r != game.player_room() and r not in taken)


def test_move_teleports_a_random_key(game):
    L = game.layout
    target = free_room(game)
    ok, msg = game.events.trigger("move", target)
    assert ok and f"room {target}" in msg
    moved = [d for d in game.digits if d.room == target]
    assert len(moved) == 1
    d = moved[0]
    ox, oy = L.origin(target)
    assert L.room_of(d.x, d.y) == target
    assert any(math.isclose(d.x, ox + fx * L.rw) and math.isclose(d.y, oy + fy * L.rh) for fx, fy in L.digit_spawns)
    assert game.events.move_uses_left == 2
    assert game.events.cooldown["move"] == game.cfg["events"]["move"]["cooldown"] == 15


def test_move_failures_consume_nothing(game):
    ev = game.events
    holder = next(d.room for d in game.digits if not d.taken)
    for arg in (None, 0, 10, "3", True, holder, game.player_room()):
        ok, _ = ev.trigger("move", arg)
        assert not ok, arg
        assert ev.move_uses_left == 3 and ev.cooldown["move"] == 0
    for d in game.digits:
        d.taken = True
    ok, msg = ev.trigger("move", free_room(game))
    assert not ok and "No keys" in msg and ev.move_uses_left == 3 and ev.cooldown["move"] == 0


def test_move_player_room_failure_does_not_reveal_the_player(game):
    ok, msg = game.events.trigger("move", game.player_room())
    assert not ok and "player" not in msg.lower()


def test_move_is_limited_to_three_uses_and_reset_restores_them(game):
    ev = game.events
    for left in (2, 1, 0):
        assert ev.trigger("move", free_room(game))[0]
        assert ev.move_uses_left == left
        ev.cooldown["move"] = 0
    ok, msg = ev.trigger("move", free_room(game))
    assert not ok and "used up" in msg and ev.cooldown["move"] == 0
    game.reset()
    assert game.events.move_uses_left == 3


# -- softlock fix --------------------------------------------------------------------------------------
def test_player_in_doorway_moved_to_outer_wall_is_pushed_free(game):
    L = game.layout
    park_angels(game)
    p = game.player
    p.x, p.y = 2 * L.rw - 3, L.center(5)[1]              # room 5, in the doorway to room 6
    assert not overlaps_static(game)
    assert game.events.trigger("swap", (5, 6))[0]       # room 6 is on the right edge: outer wall there
    assert game.player_room() == 6
    assert not overlaps_static(game)
    assert not any(circle_hits_rect(p.x, p.y, game.cfg["player"]["radius"], w) for w in game.walls())
    x0 = p.x
    for _ in range(10):
        game.update(1 / 60, (-1, 0), math.pi)
    assert p.x < x0
    y0 = p.y
    for _ in range(10):
        game.update(1 / 60, (0, -1), math.pi)
    assert p.y < y0


def test_player_in_open_exit_is_pushed_free_after_shuffle(cfgs):
    cfg, layout = cfgs
    moved = 0
    for seed in range(20):
        g = Game(cfg, layout, seed=seed)
        park_angels(g)
        g.phase = Phase.FINAL
        L = g.layout
        start = (L.width + 3, L.center(L.exit_room)[1])                  # running out of the exit
        g.player.x, g.player.y = start
        mapping = g.shuffle_rooms()
        assert not overlaps_static(g)
        if mapping[L.exit_room] == L.exit_room:
            assert (g.player.x, g.player.y) == start                     # room did not move: untouched
        else:
            moved += 1
            assert 0 <= g.player.x <= L.width and g.player_room() == mapping[L.exit_room]
    assert moved > 0


# -- stuck in a moved lock seal ------------------------------------------------------------------------
def test_player_stuck_in_moved_seal_until_lock_expires_but_light_works(game):
    L = game.layout
    park_angels(game, rooms=(3, 9, 8))
    p = game.player
    p.x, p.y = 2 * L.rw - 3, L.center(5)[1]              # room 5, right doorway: far from room 4's seals
    assert game.events.trigger("lock", 4)[0]            # lock rules unchanged
    assert game.events.trigger("swap", (4, 5))[0]       # player -> room 4 (doorway 4-5), lock -> room 5
    assert game.player_room() == 4 and game.events.locked.keys() == {5}
    assert not overlaps_static(game)                     # not pushed: the seal is not a static wall
    seal = L.door_rect(5, 4)
    assert circle_hits_rect(p.x, p.y, game.cfg["player"]["radius"], seal)

    angel = game.angels[0]
    angel.x, angel.y = p.x - 120, p.y                    # in front of the beam, inside room 4
    p.facing = math.pi
    assert segment_blocked((p.x, p.y), (angel.x, angel.y), game.walls())    # the seal itself would block
    assert game.is_lit(angel.x, angel.y)                                    # ...but the flashlight still works
    start = (p.x, p.y)
    t = 0.0
    while game.events.locked:
        for move in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1)):
            game.update(1 / 60, move, math.pi)
            t += 1 / 60
            if game.events.locked:
                assert (p.x, p.y) == start
        assert angel.state is AngelState.FROZEN
        assert t < 5
    assert game.phase is Phase.PLAYING
    for _ in range(10):
        game.update(1 / 60, (-1, 0), math.pi)
    assert p.x < start[0]                                # free again once the lock expired


def test_renderer_light_polygon_ignores_seal_the_player_is_stuck_in(game):
    import pygame
    from game.render import Renderer
    L = game.layout
    park_angels(game)
    pygame.init()
    screen = pygame.display.set_mode((L.width, L.height + L.hud_h))
    r = Renderer(game, screen)
    p = game.player
    p.x, p.y, p.facing = 2 * L.rw - 3, L.center(5)[1], math.pi
    game.events.trigger("lock", 4)
    game.events.trigger("swap", (4, 5))
    poly = r.light_polygon()
    reach = max(math.hypot(x - p.x, y - p.y) for x, y in poly[1:])
    assert reach > 100                                    # the beam leaves the seal
