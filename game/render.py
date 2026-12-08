"""Pygame renderer: dark maze, flashlight cone, statues, digits and the HUD."""
import math
import random

import pygame

from .angel import AngelState
from .events import COMMANDS
from .geometry import ray_distance
from .world import Phase

TILE = 32
FLOOR_A, FLOOR_B = (54, 47, 68), (62, 54, 78)
WALL, WALL_LINE = (122, 98, 102), (82, 64, 70)
ACCENT, TEXT, DIM = (167, 139, 250), (225, 222, 255), (140, 134, 180)
ORANGE, RED, GREEN = (232, 150, 70), (230, 80, 90), (110, 231, 168)
COMMAND_HELP = {"lock": "Lock a room for 2s", "shuffle": "Shuffle the rooms", "blackout": "Light out for 3s",
                "chaos": "Shuffle + blackout", "speed": "Angels 30% faster"}

# Angel poses, 16x18 pixels. S stone, H highlight, D shadow, W wing, E eye, M mouth.
POSE_ART = (
    (  # 0: covering its face
        "................", "......HHHH......", ".....HSSSSH.....", "..W.SSSSSSSS.W..",
        ".WW.HSHSSHSH.WW.", ".WWSSSSSSSSSSWW.", ".WWDSSSSSSSSDWW.", ".WW.DSSSSSSD.WW.",
        ".WW..SSSSSS..WW.", ".WW.SSSSSSSS.WW.", "..W.SSDSSDSS.W..", "....SSDSSDSS....",
        "....SSDSSDSS....", "...SSSDSSDSSS...", "...SSDSSSSDSS...", "..SSSDSSSSDSSS..",
        "..DDDDDDDDDDDD..", "................"),
    (  # 1: standing, head bowed
        "................", "......HHHH......", ".....HSSSSH.....", "..W..SESSES..W..",
        ".WW..SSSSSS..WW.", ".WW...SDDS...WW.", ".WWW.SSSSSS.WWW.", ".WWSSSSSSSSSSWW.",
        ".WWS.SSSSSS.SWW.", ".WWS.SSSSSS.SWW.", "..WS.SSDDSS.SW..", "...H.SSDDSS.H...",
        ".....SSDDSS.....", "....SSSDDSSS....", "....SSDSSDSS....", "...SSSDSSDSSS...",
        "..DDDDDDDDDDDD..", "................"),
    (  # 2: one arm reaching
        "................", "......HHHH......", ".....HSSSSH.....", "..W..SESSES..W..",
        ".WW..SSMMSS..WW.", ".WW...SSSS...WW.", ".WWW.SSSSSSSSSSH", ".WWSSSSSSSSSSSHH",
        ".WWS.SSSSSS..WW.", ".WWS.SSSSSS..WW.", "..WS.SSDDSS..W..", "...H.SSDDSS.....",
        ".....SSDDSS.....", "....SSSDDSSS....", "....SSDSSDSS....", "...SSSDSSDSSS...",
        "..DDDDDDDDDDDD..", "................"),
    (  # 3: both arms reaching, wings open
        "................", "W.....HHHH.....W", "WW...HSSSSH...WW", "WWW..SESSES..WWW",
        ".WWW.SSMMSS.WWW.", "HSWW.SSMMSS.WWSH", "HSSS..SSSS..SSSH", ".HSSSSSSSSSSSSH.",
        "..WW.SSSSSS.WW..", "..WW.SSSSSS.WW..", "...W.SSDDSS.W...", ".....SSDDSS.....",
        ".....SSDDSS.....", "....SSSDDSSS....", "....SSDSSDSS....", "...SSSDSSDSSS...",
        "..DDDDDDDDDDDD..", "................"),
    (  # 4: lunging, fangs bared
        "H..............H", "HS...HHHH....SH.", ".HS.HSSSSH..SH..", "..SSSEESEESSS...",
        "WW.SSSMMMMSSS.WW", "WWW..SMEEMS..WWW", "WWWW..SSSS..WWWW", ".WWWSSSSSSSSWWW.",
        "..WWSSSSSSSSWW..", "...W.SSSSSS.W...", ".....SSDDSS.....", ".....SSDDSS.....",
        "....SSDDDDSS....", "....SSDSSDSS....", "...SSDSSSSDSS...", "..SSSDSSSSDSSS..",
        "..DDDDDDDDDDDD..", "................"),
)
STONE = {"S": (150, 150, 160), "H": (188, 188, 198), "D": (96, 96, 110), "W": (122, 122, 134),
         "E": (22, 20, 28), "M": (36, 28, 36)}
SPRITE_SCALE = 2

# The player, 12x16 pixels, scaled x2. K outline, h hair, s skin, e eye, g headphones, c cap,
# r hoodie, R hoodie shade, p trousers, b shoes. Each look has two frames (frame B is the walking step).
_HEADS = {
    "short": {
        "front": ["...KKKKKK...", "..KhhhhhhK..", ".gKhhsshhKg.", ".gKsessesKg.", "..KssssssK..", "...KKssKK..."],
        "back": ["...KKKKKK...", "..KhhhhhhK..", ".gKhhhhhhKg.", ".gKhhhhhhKg.", "..KhhhhhhK..", "...KKhhKK..."],
        "side": ["...KKKKK....", "..KhhhhhK...", ".gKhhhhssK..", ".gKhhhsesK..", "..KhhsssssK.", "...KKsssK..."],
    },
    "long": {
        "front": ["...KKKKKK...", "..KhhhhhhK..", ".gKhhsshhKg.", ".ghsesseshg.", ".KhsssssshK.", ".KhKKssKKhK."],
        "back": ["...KKKKKK...", "..KhhhhhhK..", ".gKhhhhhhKg.", ".gKhhhhhhKg.", ".KhhhhhhhhK.", ".KhhhhhhhhK."],
        "side": ["...KKKKK....", "..KhhhhhK...", ".gKhhhhssK..", ".gKhhhsesK..", ".KhhhsssssK.", ".KhhKsssK..."],
    },
    "cap": {
        "front": ["...KKKKKK...", "..KccccccK..", ".gKccccccKg.", ".gKsessesKg.", "..KssssssK..", "...KKssKK..."],
        "back": ["...KKKKKK...", "..KccccccK..", ".gKccccccKg.", ".gKhhhhhhKg.", "..KhhhhhhK..", "...KKhhKK..."],
        "side": ["...KKKKK....", "..KcccccK...", ".gKccccccK..", ".gKhhhsesK..", "..KhhsssssK.", "...KKsssK..."],
    },
}
_BODY_FRONT = ["..KrrrrrrK..", ".KrrRrrRrrK.", ".KrrRrrRrrK.", ".KsrrrrrrsK.", "..KRRRRRRK..", "..KppppppK.."]
_LEGS_A = ["..KppKKppK..", "..KpK..KpK..", "..KbK..KbK..", "..KKK..KKK.."]
_LEGS_B = ["...KppppK...", "...KpKKpK...", "...KbKKbK...", "...KKKKKK..."]
_BODY_SIDE = ["...KrrrrK...", "..KrrrRrrK..", "..KrrrRrrK..", "..KrrrrrsK..", "..KRRRRRRK..", "...KppppK..."]
_SIDE_LEGS_A = ["...KppppK...", "...KpKKpK...", "...KbKKbK...", "...KKKKKK..."]
_SIDE_LEGS_B = ["..KppKKppK..", "..KpK..KpK..", ".KbK....KbK.", ".KK......KK."]
PLAYER_ART = {                     # style -> direction -> (frame A, frame B)
    style: {
        "down": (h["front"] + _BODY_FRONT + _LEGS_A, h["front"] + _BODY_FRONT + _LEGS_B),
        "up": (h["back"] + _BODY_FRONT + _LEGS_A, h["back"] + _BODY_FRONT + _LEGS_B),
        "right": (h["side"] + _BODY_SIDE + _SIDE_LEGS_A, h["side"] + _BODY_SIDE + _SIDE_LEGS_B),
    }
    for style, h in _HEADS.items()
}
_BASE_COLORS = {"K": (28, 22, 38), "e": (30, 28, 44), "b": (40, 34, 48)}
CHARACTERS = (     # the looks a player can choose before the game starts
    {"name": "Riley", "style": "short", "colors": {
        "h": (92, 58, 44), "s": (238, 198, 162), "g": (120, 230, 200),
        "r": (214, 74, 92), "R": (160, 52, 72), "p": (64, 66, 118)}},
    {"name": "Sam", "style": "long", "colors": {
        "h": (236, 196, 102), "s": (246, 212, 184), "g": (250, 140, 200),
        "r": (70, 130, 220), "R": (48, 92, 168), "p": (52, 52, 70)}},
    {"name": "Kai", "style": "short", "colors": {
        "h": (26, 22, 30), "s": (150, 98, 68), "g": (250, 170, 70),
        "r": (82, 170, 108), "R": (52, 122, 78), "p": (80, 64, 52)}},
    {"name": "Mo", "style": "cap", "colors": {
        "h": (196, 92, 48), "s": (226, 180, 140), "c": (240, 210, 80), "g": (160, 160, 255),
        "r": (150, 92, 200), "R": (108, 62, 156), "p": (40, 48, 64)}},
)
PLAYER_SCALE = 2
LIGHTNING_FRAME = 1 / 60                    # a lightning flash lasts one frame


class Renderer:
    def __init__(self, game, screen):
        self.game, self.screen = game, screen
        self.L = game.layout
        self.font = pygame.font.Font(None, 22)
        self.small = pygame.font.Font(None, 18)
        self.big = pygame.font.Font(None, 56)
        self.body_font = pygame.font.Font(None, 24)
        self.intro = False
        self.choosing = False                         # character select screen is open
        self.character = 0                            # index into CHARACTERS
        self.card_rects = []
        self.dark = pygame.Surface((self.L.width, self.L.height), pygame.SRCALPHA)
        self.rng = random.Random(11)
        self._sprites = {}
        self.lightning_left = 0.0
        self.lightning_timer = 1.0
        self._last_player = None
        self._walk = 0.0
        self.shadow = pygame.Surface((26, 8), pygame.SRCALPHA)
        pygame.draw.ellipse(self.shadow, (0, 0, 0, 90), self.shadow.get_rect())
        self.floor = self._build_floor()

    def _build_floor(self):
        surf = pygame.Surface((self.L.width, self.L.height))
        for ty in range(0, self.L.height, TILE):
            for tx in range(0, self.L.width, TILE):
                surf.fill(FLOOR_A if (tx // TILE + ty // TILE) % 2 == 0 else FLOOR_B, (tx, ty, TILE, TILE))
        return surf

    # -- frame ------------------------------------------------------------------
    def draw(self, dt=1 / 60):
        g = self.game
        self.screen.fill((8, 7, 14))
        if self.intro:
            self._draw_intro()
            return
        if self.choosing:
            self._draw_character_select()
            return
        self._tick_lightning(dt)
        self.screen.blit(self.floor, (0, 0))
        self._draw_rooms()
        self._draw_walls()
        self._draw_exit()
        for d in g.digits:
            if not d.taken:
                self._text(self.big, str(d.value), (d.x, d.y), ORANGE, center=True)
        for a in g.angels:
            self._draw_angel(a)
        self._draw_player(update=True)
        self._draw_darkness()
        self._draw_hud()
        self._draw_overlays()

    def _text(self, font, text, pos, color=TEXT, center=False):
        img = font.render(text, True, color)
        rect = img.get_rect(center=pos) if center else img.get_rect(topleft=pos)
        self.screen.blit(img, rect)

    def choose(self, step):
        self.character = (self.character + step) % len(CHARACTERS)

    def character_at(self, pos):
        """Index of the character card under the mouse, or None."""
        for i, rect in enumerate(self.card_rects):
            if rect.collidepoint(pos):
                return i
        return None

    def _draw_character_select(self):
        s, W = self.screen, self.L.width
        box = pygame.Rect(40, 24, W - 80, self.L.height + self.L.hud_h - 48)
        pygame.draw.rect(s, (16, 14, 28), box)
        pygame.draw.rect(s, ACCENT, box, 3)
        self._text(self.big, "CHOOSE YOUR CHARACTER", (W // 2, box.y + 46), ACCENT, center=True)
        count, gap = len(CHARACTERS), 24
        card_w = min(190, (box.width - 60 - gap * (count - 1)) // count)
        left = W // 2 - (count * card_w + (count - 1) * gap) // 2
        ticks = pygame.time.get_ticks()
        self.card_rects = []
        for i, look in enumerate(CHARACTERS):
            card = pygame.Rect(left + i * (card_w + gap), box.y + 110, card_w, 330)
            self.card_rects.append(card)
            chosen = i == self.character
            pygame.draw.rect(s, (40, 34, 72) if chosen else (26, 22, 44), card, border_radius=6)
            pygame.draw.rect(s, ORANGE if chosen else (70, 62, 120), card, 4 if chosen else 2, border_radius=6)
            # the chosen one walks and turns around; the others stand still facing you
            direction = ("down", "right", "up", "left")[(ticks // 900) % 4] if chosen else "down"
            frame = (ticks // 160) % 2 if chosen else 0
            art = pygame.transform.scale(self._player_sprite(direction, frame, i), (12 * 8, 16 * 8))
            s.blit(art, art.get_rect(midbottom=(card.centerx, card.y + 220)))
            self._text(self.big, look["name"], (card.centerx, card.y + 268), ORANGE if chosen else TEXT, center=True)
            if chosen:
                self._text(self.font, "selected", (card.centerx, card.y + 304), GREEN, center=True)
                tip = (card.centerx, card.bottom + 14)
                pygame.draw.polygon(s, ORANGE, [(tip[0] - 10, tip[1] + 12), (tip[0] + 10, tip[1] + 12), tip])
        self._text(self.font, "LEFT / RIGHT (or A / D) to choose, or click a character",
                   (W // 2, box.y + 500), TEXT, center=True)
        if (ticks // 500) % 2 == 0:
            self._text(self.font, "Press ENTER or SPACE to start", (W // 2, box.y + 540), GREEN, center=True)

    def _wrap(self, font, text, width):
        lines, line = [], ""
        for word in text.split():
            trial = f"{line} {word}".strip()
            if font.size(trial)[0] > width and line:
                lines.append(line)
                line = word
            else:
                line = trial
        return lines + [line] if line else lines

    def _angel_picture(self, scale=7):
        """The Angel as drawn in the game, enlarged for the help page."""
        return pygame.transform.scale(self._angel_sprite(1, True), (16 * scale, 18 * scale))

    def _draw_intro(self):
        """The help page: shown before the first round and whenever H is pressed (the game pauses)."""
        s, W = self.screen, self.L.width
        box = pygame.Rect(40, 24, W - 80, self.L.height + self.L.hud_h - 48)
        pygame.draw.rect(s, (16, 14, 28), box)
        pygame.draw.rect(s, ACCENT, box, 3)
        self._text(self.big, "HOW TO PLAY", (W // 2, box.y + 38), ACCENT, center=True)
        # left: what an Angel looks like
        card = pygame.Rect(box.x + 30, box.y + 80, 200, 250)
        pygame.draw.rect(s, (28, 24, 48), card)
        art = self._angel_picture()
        s.blit(art, art.get_rect(midtop=(card.centerx, card.y + 14)))
        self._text(self.font, "This is an Angel.", (card.centerx, card.y + 170), TEXT, center=True)
        for i, line in enumerate(self._wrap(self.small, "It hides in the dark. Find it with your flashlight.", 180)):
            self._text(self.small, line, (card.centerx, card.y + 196 + i * 18), DIM, center=True)
        # right: the rules, in plain words
        x, y, width = card.right + 30, box.y + 80, box.right - card.right - 60
        sections = (
            ("GOAL", ORANGE, "Find the 3 orange digits hidden in the corners of rooms. "
                             "Then go to the exit door on the right edge of the maze and run out."),
            ("ANGELS", RED, "Angels can only move while your flashlight is NOT on them. "
                            "Keep them in your beam and they freeze. If one touches you, you lose."),
            ("FINAL ESCAPE", GREEN, "With all 3 digits, the Angels get faster and your beam gets narrower. "
                                    "Reaching the exit turns the light off: run through the door!"),
            ("CHAT", ACCENT, "Twitch viewers sabotage you: !lock seals a room, !shuffle moves the rooms, "
                             "!blackout turns off your light, !chaos does both, !speed makes Angels faster."),
        )
        for title, color, body in sections:
            self._text(self.font, title, (x, y), color)
            y += 4
            for line in self._wrap(self.body_font, body, width):
                y += 23
                self._text(self.body_font, line, (x, y), TEXT)
            y += 36
        # controls as key caps
        keys = (("W A S D", "move"), ("MOUSE", "aim light"), ("E", "pick up"),
                ("H", "help / pause"), ("R", "restart after a round"), ("ESC", "quit"))
        kx, ky = box.x + 30, box.bottom - 128
        self._text(self.font, "CONTROLS", (kx, ky - 28), ACCENT)
        for i, (cap, label) in enumerate(keys):
            col, row = i % 3, i // 3
            px, py = kx + col * 280, ky + row * 40
            img = self.font.render(cap, True, (20, 18, 30))
            cap_rect = pygame.Rect(px, py, max(34, img.get_width() + 16), 28)
            pygame.draw.rect(s, (210, 205, 235), cap_rect, border_radius=4)
            s.blit(img, img.get_rect(center=cap_rect.center))
            self._text(self.font, label, (cap_rect.right + 10, py + 6), TEXT)
        prompt = "Press ENTER or SPACE to start" if not self.game.elapsed else "Press H or ENTER to continue"
        if (pygame.time.get_ticks() // 500) % 2 == 0:
            self._text(self.font, prompt, (W // 2, box.bottom - 30), GREEN, center=True)

    # -- world ----------------------------------------------------------------------
    def _draw_rooms(self):
        for room in self.L.rooms:
            ox, oy = self.L.origin(room)
            self._text(self.small, str(room), (ox + 14, oy + 12), (70, 64, 96), center=True)
        for room in self.game.events.locked:
            ox, oy = self.L.origin(room)
            veil = pygame.Surface((self.L.rw, self.L.rh), pygame.SRCALPHA)
            veil.fill((200, 60, 70, 60))
            self.screen.blit(veil, (ox, oy))

    def _draw_walls(self):
        for rect in self.game.walls():
            r = pygame.Rect(rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1])
            pygame.draw.rect(self.screen, WALL, r)
            pygame.draw.rect(self.screen, WALL_LINE, r, 1)

    def _draw_exit(self):
        ex, ey = self.L.exit_point()
        open_ = self.game.phase in (Phase.FINAL, Phase.WON)
        door = pygame.Rect(ex - 10, ey - 26, 14, 52)
        pygame.draw.rect(self.screen, (20, 20, 20) if open_ else (110, 70, 40), door)
        pygame.draw.rect(self.screen, (200, 160, 90), door, 2)
        if not open_:
            pygame.draw.circle(self.screen, (230, 200, 90), (door.x + 4, door.centery), 3)

    def _angel_sprite(self, pose, lit):
        """Pixel-art statue for one pose; unlit statues are a little darker."""
        key = (pose, lit)
        if key not in self._sprites:
            surf = pygame.Surface((16, 18), pygame.SRCALPHA)
            k = 1.0 if lit else 0.78
            for y, row in enumerate(POSE_ART[pose]):
                for x, ch in enumerate(row):
                    if ch in STONE:
                        surf.set_at((x, y), tuple(int(v * k) for v in STONE[ch]))
            self._sprites[key] = pygame.transform.scale(surf, (16 * SPRITE_SCALE, 18 * SPRITE_SCALE))
        return self._sprites[key]

    def _draw_angel(self, a):
        sprite = self._angel_sprite(a.pose, a.state is AngelState.FROZEN)
        self.screen.blit(sprite, sprite.get_rect(midbottom=(int(a.x), int(a.y) + 16)))

    def _player_sprite(self, direction, frame, character=None):
        character = self.character if character is None else character
        key = ("player", direction, frame, character)
        if key not in self._sprites:
            look = CHARACTERS[character]
            colors = dict(_BASE_COLORS, **look["colors"])
            art = PLAYER_ART[look["style"]]["right" if direction == "left" else direction][frame]
            surf = pygame.Surface((12, 16), pygame.SRCALPHA)
            for y, row in enumerate(art):
                for x, ch in enumerate(row):
                    if ch in colors:
                        surf.set_at((x, y), colors[ch])
            if direction == "left":
                surf = pygame.transform.flip(surf, True, False)
            self._sprites[key] = pygame.transform.scale(surf, (12 * PLAYER_SCALE, 16 * PLAYER_SCALE))
        return self._sprites[key]

    def _draw_player(self, update=False):
        """A little pixel person holding the flashlight, facing where the mouse aims."""
        s, p = self.screen, self.game.player
        if update:                                            # walking animation, once per frame
            last = self._last_player
            moved = last is not None and math.hypot(p.x - last[0], p.y - last[1]) > 0.1
            self._walk = self._walk + 1 / 60 if moved else 0.0
            self._last_player = (p.x, p.y)
        x, y = int(p.x), int(p.y)
        fx, fy = math.cos(p.facing), math.sin(p.facing)
        if abs(fx) > abs(fy):
            direction = "right" if fx > 0 else "left"
        else:
            direction = "down" if fy > 0 else "up"
        frame = int(self._walk * 8) % 2
        sprite = self._player_sprite(direction, frame)
        rect = sprite.get_rect(midbottom=(x, y + 14 - frame))
        hand = (x + int(fx * 7), y + 3 + int(fy * 4))          # flashlight held in front
        tip = (hand[0] + int(fx * 10), hand[1] + int(fy * 10))
        behind = direction == "up"
        if behind:
            self._draw_flashlight(hand, tip)
        s.blit(self.shadow, self.shadow.get_rect(center=(x, y + 13)))
        s.blit(sprite, rect)
        if not behind:
            self._draw_flashlight(hand, tip)

    def _draw_flashlight(self, hand, tip):
        pygame.draw.line(self.screen, (24, 22, 30), hand, tip, 6)        # outline
        pygame.draw.line(self.screen, (150, 152, 168), hand, tip, 4)     # metal body
        lit = self.game.light_possible()
        self.screen.fill((255, 240, 160) if lit else (90, 88, 80), (tip[0] - 2, tip[1] - 2, 5, 5))

    # -- light ----------------------------------------------------------------------------
    def light_polygon(self, scale=1.0, rays=36):
        g, p = self.game, self.game.player
        rng = g.cfg["flashlight"]["range"] * scale
        half = g.beam_angle() / 2
        walls = g.walls()
        pts = [(p.x, p.y)]
        for i in range(rays + 1):
            ang = p.facing - half + (2 * half) * i / rays
            d = min(ray_distance((p.x, p.y), ang, g.cfg["flashlight"]["range"], walls) + 6, rng)   # +6 lights the wall face
            pts.append((p.x + math.cos(ang) * d, p.y + math.sin(ang) * d))
        return pts

    def _tick_lightning(self, dt):
        """During blackouts, lightning lights the whole maze for one frame every few seconds."""
        g = self.game
        self.lightning_left = max(0.0, self.lightning_left - dt)
        if g.running() and (g.events.blackout_left > 0 or g.phase is Phase.FINAL):
            self.lightning_timer -= dt
            if self.lightning_timer <= 0:
                self.lightning_left = LIGHTNING_FRAME
                self.lightning_timer = self.rng.uniform(1.8, 3.2)
        else:
            self.lightning_timer = self.rng.uniform(0.6, 1.2)   # first flash soon after the lights die

    def _draw_darkness(self):
        g, p = self.game, self.game.player
        if self.lightning_left > 0:
            self.dark.fill((20, 28, 60, 70))                   # cold flash: everything is visible
            self.screen.blit(self.dark, (0, 0))
            self._draw_player()
            return
        self.dark.fill((0, 0, 0, 250))
        if g.light_possible():
            for scale, alpha in ((1.0, 175), (0.8, 110), (0.6, 50), (0.4, 0)):
                pygame.draw.polygon(self.dark, (0, 0, 0, alpha), self.light_polygon(scale))
        amb = g.cfg["flashlight"]["ambient"]
        for r, alpha in ((amb, 150), (amb * 0.7, 90), (amb * 0.4, 30)):
            pygame.draw.circle(self.dark, (0, 0, 0, int(alpha)), (int(p.x), int(p.y)), int(r))
        self.screen.blit(self.dark, (0, 0))
        self._draw_player()                       # keep the player visible inside the dark

    # -- HUD ---------------------------------------------------------------------------------
    def _panel(self, rect, title):
        pygame.draw.rect(self.screen, (16, 14, 28), rect)
        pygame.draw.rect(self.screen, (60, 52, 110), rect, 2)
        self._text(self.small, title, (rect[0] + 10, rect[1] + 8), ACCENT)

    def _draw_hud(self):
        g, L = self.game, self.L
        y0, h = L.height, L.hud_h
        pygame.draw.rect(self.screen, (8, 7, 14), (0, y0, L.width, h))
        # digits and mini map
        self._panel((8, y0 + 6, 292, h - 12), "DIGITS / ROOM")
        for i in range(g.cfg["digits"]["count"]):
            box = pygame.Rect(20 + i * 52, y0 + 34, 44, 52)
            pygame.draw.rect(self.screen, (28, 24, 48), box)
            pygame.draw.rect(self.screen, (90, 80, 150), box, 2)
            text = str(g.collected[i]) if i < len(g.collected) else "_"
            self._text(self.big, text, box.center, ORANGE, center=True)
        here, n = g.player_room(), L.n
        cw, ch = 96 // n, (h - 38) // n                  # fit any grid size into the same 96 x 74 area
        for room in L.rooms:
            col, row = (room - 1) % n, (room - 1) // n
            cell = pygame.Rect(196 + col * cw, y0 + 26 + row * ch, cw - 2, ch - 2)
            pygame.draw.rect(self.screen, (70, 56, 160) if room == here else (26, 22, 44), cell)
            pygame.draw.rect(self.screen, (90, 80, 150), cell, 1)
            self._text(self.small, str(room), cell.center, TEXT if room == here else DIM, center=True)
        # chat commands
        self._panel((308, y0 + 6, 350, h - 12), "CHAT CAN")
        for i, name in enumerate(COMMANDS):
            cd = g.events.cooldown[name]
            line_y = y0 + 26 + i * 16
            self._text(self.small, f"!{name}", (320, line_y), TEXT)
            self._text(self.small, COMMAND_HELP[name], (400, line_y), DIM)
            self._text(self.small, "ready" if cd <= 0 else f"{cd:.0f}s", (610, line_y), GREEN if cd <= 0 else RED)
        # effects and message
        self._panel((666, y0 + 6, 286, h - 12), "ACTIVE EFFECTS")
        effects = g.events.active() or [("none", 0)]
        for i, (name, left) in enumerate(effects[:3]):
            label = name if left <= 0 else f"{name}  0:{int(math.ceil(left)):02d}"
            self._text(self.font, label, (678, y0 + 28 + i * 20), RED if left > 0 else DIM)
        if g.message_left > 0:
            self._text(self.small, g.message[:44], (678, y0 + 90), TEXT)

    # -- overlays -------------------------------------------------------------------------------
    def _draw_overlays(self):
        g, L = self.game, self.L
        cx, cy = L.width // 2, L.height // 2
        if g.phase is Phase.FINAL:
            self._text(self.font, "FINAL BLACKOUT - RUN THROUGH THE EXIT", (cx, 18), RED, center=True)
        if g.phase in (Phase.WON, Phase.LOST):
            veil = pygame.Surface((L.width, L.height), pygame.SRCALPHA)
            veil.fill((0, 0, 0, 170))
            self.screen.blit(veil, (0, 0))
            won = g.phase is Phase.WON
            self._text(self.big, "YOU ESCAPED" if won else "THEY GOT YOU", (cx, cy - 20), GREEN if won else RED, center=True)
            self._text(self.font, f"Time {g.elapsed:.0f}s   Digits {len(g.collected)}/{g.cfg['digits']['count']}"
                       "   Press R for a new game", (cx, cy + 24), TEXT, center=True)
