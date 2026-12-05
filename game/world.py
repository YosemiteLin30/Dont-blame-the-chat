"""Game rules (no graphics, no network): player, flashlight, angels, digits and win/lose."""
import math
import random
from enum import Enum

from .angel import Angel
from .events import EventSystem
from .geometry import angle_diff, circle_hits_rect, segment_blocked
from .layout import Layout


class Phase(Enum):
    PLAYING = "playing"
    FINAL = "final"        # exit unlocked: no flashlight, run through the exit
    WON = "won"
    LOST = "lost"


class Player:
    def __init__(self, x, y):
        self.x, self.y, self.facing = x, y, 0.0


class Digit:
    def __init__(self, value, room, x, y):
        self.value, self.room, self.x, self.y = value, room, x, y
        self.taken = False


class Game:
    def __init__(self, cfg, layout_data, seed=None):
        self.cfg = cfg
        self.layout = Layout(layout_data)
        self.rng = random.Random(seed)
        self.reset()

    def reset(self):
        L, cfg = self.layout, self.cfg
        self.events = EventSystem(self)
        self.phase = Phase.PLAYING
        self.elapsed = 0.0
        cx, cy = L.center(L.start_room)
        self.player = Player(cx, cy)
        spawns = self.rng.sample(L.angel_spawn_rooms, cfg["angels"]["count"])
        self.angels = []
        for i, room in enumerate(spawns):
            ox, oy = L.origin(room)
            fx, fy = self.rng.choice(L.digit_spawns)
            self.angels.append(Angel(i + 1, ox + fx * L.rw, oy + fy * L.rh))
        rooms = self.rng.sample(L.digit_rooms, cfg["digits"]["count"])
        values = self.rng.sample(range(10), cfg["digits"]["count"])
        self.digits = []
        for room, value in zip(rooms, values):
            ox, oy = L.origin(room)
            fx, fy = self.rng.choice(L.digit_spawns)
            self.digits.append(Digit(value, room, ox + fx * L.rw, oy + fy * L.rh))
        self.collected = []
        self.message = ""
        self.message_left = 0.0
        self.last_mapping = {}

    # -- queries ----------------------------------------------------------------
    def running(self):
        return self.phase in (Phase.PLAYING, Phase.FINAL)

    def player_room(self):
        return self.layout.room_of(self.player.x, self.player.y)

    def all_digits(self):
        return len(self.collected) >= self.cfg["digits"]["count"]

    def static_walls(self):
        return self.layout.static_walls(exit_open=self.phase is Phase.FINAL)

    def lock_seals(self):
        """Rectangles sealing every doorway of every locked room."""
        L = self.layout
        return [L.door_rect(room, n) for room in self.events.locked for n in L.neighbors(room)]

    def walls(self):
        """Everything that blocks movement: static walls plus lock seals."""
        return self.static_walls() + self.lock_seals()

    def _seals_on_player(self):
        p, r = self.player, self.cfg["player"]["radius"]
        return [s for s in self.lock_seals() if circle_hits_rect(p.x, p.y, r, s)]

    def light_walls(self):
        """Walls that block the flashlight: walls() minus seals the player is stuck in.

        A moved lock can seal a doorway the player is standing in. The player then cannot
        move until the lock expires, but the beam still leaves from inside the seal.
        """
        stuck = self._seals_on_player()
        return self.static_walls() + [s for s in self.lock_seals() if s not in stuck]

    def light_possible(self):
        return self.phase is Phase.PLAYING and self.events.blackout_left <= 0

    def beam_angle(self):
        f = self.cfg["flashlight"]
        return math.radians(f["narrow_angle_deg"] if self.all_digits() else f["angle_deg"])

    def is_lit(self, x, y):
        """True when the flashlight beam reaches (x, y) with a clear line of sight."""
        if not self.light_possible():
            return False
        p = self.player
        dx, dy = x - p.x, y - p.y
        if math.hypot(dx, dy) > self.cfg["flashlight"]["range"]:
            return False
        if angle_diff(math.atan2(dy, dx), p.facing) > self.beam_angle() / 2:
            return False
        return not segment_blocked((p.x, p.y), (x, y), self.light_walls())

    def angel_speed(self):
        a = self.cfg["angels"]
        speed = a["speed"]
        if self.all_digits():
            speed *= a["speed_boost"]
        if self.events.speed_left > 0:
            speed *= a["speed_boost"]
        return speed

    # -- update -------------------------------------------------------------------
    def say(self, text, seconds=3.0):
        self.message, self.message_left = text, seconds

    def update(self, dt, move=(0.0, 0.0), aim=None):
        if not self.running():
            return
        self.elapsed += dt
        self.message_left = max(0.0, self.message_left - dt)
        self.events.update(dt)
        if aim is not None:
            self.player.facing = aim
        self._move_player(dt, move)
        for angel in self.angels:
            angel.update(self, dt)
        radius = self.cfg["angels"]["touch_dist"]
        if any(math.hypot(a.x - self.player.x, a.y - self.player.y) < radius for a in self.angels):
            self.phase = Phase.LOST
            return
        if self.phase is Phase.PLAYING and self.all_digits():
            ex, ey = self.layout.exit_point()
            if math.hypot(ex - self.player.x, ey - self.player.y) <= self.cfg["exit"]["interact_dist"]:
                self.phase = Phase.FINAL
                self.say("The digits unlock the door! Blackout! RUN!", 4.0)
        if self.phase is Phase.FINAL:
            radius = self.cfg["player"]["radius"]
            exit_y = self.layout.center(self.layout.exit_room)[1]
            if (self.player.x >= self.layout.width + radius
                    and abs(self.player.y - exit_y) <= self.layout.door_w / 2 - radius):
                self.phase = Phase.WON

    def _move_player(self, dt, move):
        mx, my = move
        norm = math.hypot(mx, my)
        if norm == 0:
            return
        if self._seals_on_player():
            return                              # stuck in a moved lock seal until it expires
        step = self.cfg["player"]["speed"] * dt / norm
        r, p, walls = self.cfg["player"]["radius"], self.player, self.walls()
        nx = p.x + mx * step
        if not any(circle_hits_rect(nx, p.y, r, w) for w in walls):
            p.x = nx
        ny = p.y + my * step
        if not any(circle_hits_rect(p.x, ny, r, w) for w in walls):
            p.y = ny

    # -- interaction ----------------------------------------------------------------
    def interact(self):
        """E key: pick up a nearby digit."""
        if self.phase is not Phase.PLAYING:
            return
        p = self.player
        for d in self.digits:
            if not d.taken and math.hypot(d.x - p.x, d.y - p.y) <= self.cfg["digits"]["pickup_dist"]:
                d.taken = True
                self.collected.append(d.value)
                self.say(f"Picked up a {d.value}")
                if self.all_digits():
                    self.say("All digits found! The Angels are faster and your light is narrower.", 4.0)
                return
        ex, ey = self.layout.exit_point()
        if not self.all_digits() and math.hypot(ex - p.x, ey - p.y) <= self.cfg["exit"]["interact_dist"]:
            self.say("Find all digits to unlock the exit.")

    # -- room mapping (shuffle, chaos, swap) ------------------------------------------
    def apply_room_mapping(self, mapping):
        """Move the contents of rooms: mapping[room] -> room its contents go to (a permutation).

        Walls and doors never move. The player, Angels, untaken digits and locks move with
        their room and keep their offset inside it. Rooms missing from the mapping stay put.
        """
        L = self.layout
        mapping = {int(a): int(b) for a, b in mapping.items()}
        if sorted(mapping) != sorted(mapping.values()) or any(r not in L.rooms for r in mapping):
            raise ValueError(f"not a permutation of rooms: {mapping}")

        def moved(x, y):
            room = L.room_of(x, y)
            target = mapping.get(room, room)
            if target == room:
                return x, y
            ox, oy = L.origin(room)
            nx, ny = L.origin(target)
            # clamp: a player running out through the open exit can be slightly outside the maze
            # (keep the offset strictly inside the room so room_of() still gives the target room)
            dx, dy = min(max(x - ox, 0.0), L.rw - 0.01), min(max(y - oy, 0.0), L.rh - 0.01)
            return nx + dx, ny + dy

        p = self.player
        player_moved = mapping.get(self.player_room(), self.player_room()) != self.player_room()
        p.x, p.y = moved(p.x, p.y)
        for a in self.angels:
            a.x, a.y = moved(a.x, a.y)
        for d in self.digits:
            if not d.taken:
                d.x, d.y = moved(d.x, d.y)
                d.room = L.room_of(d.x, d.y)
        self.events.locked = {mapping.get(r, r): t for r, t in self.events.locked.items()}
        if player_moved:
            self._unstick_player()
        self.last_mapping = {r: mapping.get(r, r) for r in L.rooms}
        return self.last_mapping

    def _unstick_player(self):
        """Softlock fix: if the player now overlaps a static wall (e.g. stood in a doorway and
        landed on an outer-wall side), step toward the room centre until free.
        Lock seals are deliberately ignored here: being stuck in a seal is intended."""
        p, r, walls = self.player, self.cfg["player"]["radius"], self.static_walls()

        def hits(x, y):
            return any(circle_hits_rect(x, y, r, w) for w in walls)

        if not hits(p.x, p.y):
            return False
        cx, cy = self.layout.center(self.player_room())
        steps = max(1, int(math.ceil(math.hypot(cx - p.x, cy - p.y))))
        x0, y0 = p.x, p.y
        for i in range(1, steps + 1):
            t = i / steps
            x, y = x0 + (cx - x0) * t, y0 + (cy - y0) * t
            if not hits(x, y):
                p.x, p.y = x, y
                return True
        p.x, p.y = cx, cy
        return True

    def shuffle_rooms(self):
        """Permute the contents of ALL rooms (the player's too); never the identity.

        Returns the mapping used, or None when there is only one room."""
        rooms = list(self.layout.rooms)
        if len(rooms) < 2:
            return None
        perm = rooms[:]
        for _ in range(100):
            self.rng.shuffle(perm)
            if perm != rooms:
                break
        else:
            perm = rooms[1:] + rooms[:1]
        return self.apply_room_mapping(dict(zip(rooms, perm)))

    def swap_rooms(self, a, b):
        return self.apply_room_mapping({a: b, b: a})

    # -- viewer reveal ----------------------------------------------------------------------
    def reveal_active(self):
        """True during the windows in which the stream may see the player's room."""
        if not self.running():
            return False
        v = self.cfg.get("viewer", {})
        interval, duration = v.get("reveal_interval", 5), v.get("reveal_duration", 2)
        k = math.floor(self.elapsed / interval)
        return k >= 1 and self.elapsed - k * interval < duration

    def next_reveal_in(self):
        if not self.running():
            return None
        interval = self.cfg.get("viewer", {}).get("reveal_interval", 5)
        k = math.floor(self.elapsed / interval)
        return round((k + 1) * interval - self.elapsed, 1)

    # -- panel snapshot -------------------------------------------------------------------
    def snapshot(self):
        return {
            "phase": self.phase.value,
            "elapsed": round(self.elapsed, 1),
            "player_room": self.player_room(),
            "digits_found": len(self.collected),
            "digits_total": self.cfg["digits"]["count"],
            "angels": [{"id": a.id, "room": self.layout.room_of(a.x, a.y), "state": a.state.value}
                       for a in self.angels],
            "cooldowns": {k: round(v, 1) for k, v in self.events.cooldown.items()},
            "effects": [{"name": n, "left": round(t, 1)} for n, t in self.events.active()],
            "locked": sorted(self.events.locked),
            "move_uses_left": self.events.move_uses_left,
        }

    def viewer_snapshot(self, intro=False):
        """Public state for the stream page. NEVER contains player coordinates or facing;
        the player's room only appears as `player_reveal` during a reveal window."""
        L = self.layout

        def norm(x, y):
            return (round(min(max(x / L.width, 0.0), 1.0), 4),
                    round(min(max(y / L.height, 0.0), 1.0), 4))

        angels = []
        for a in self.angels:
            nx, ny = norm(a.x, a.y)
            angels.append({"id": a.id, "room": L.room_of(a.x, a.y), "state": a.state.value, "x": nx, "y": ny})
        digits = []
        for d in self.digits:
            if not d.taken:
                nx, ny = norm(d.x, d.y)
                digits.append({"room": d.room, "x": nx, "y": ny})
        ev = self.events
        reveal = (not intro) and self.reveal_active()
        return {
            "n": L.n,
            "aspect": round(L.width / L.height, 4),
            "exit_room": L.exit_room,
            "door": [round(L.door_w / L.rw, 4), round(L.door_w / L.rh, 4)],   # doorway size per room side
            "phase": "intro" if intro else self.phase.value,
            "elapsed": round(self.elapsed, 1),
            "angels": angels,
            "digits": digits,
            "digits_found": len(self.collected),
            "digits_total": self.cfg["digits"]["count"],
            "locked": [{"room": r, "left": round(t, 1)} for r, t in sorted(ev.locked.items())],
            "effects": [{"name": n, "left": round(t, 1)} for n, t in ev.active()],
            "cooldowns": {k: round(v, 1) for k, v in ev.cooldown.items()},
            "cooldown_total": {k: self.cfg["events"][k]["cooldown"] for k in ev.cooldown},
            "move_uses_left": ev.move_uses_left,
            "move_max_uses": ev.move_max_uses,
            "player_reveal": self.player_room() if reveal else None,
            "reveal_in": None if intro else self.next_reveal_in(),
        }
