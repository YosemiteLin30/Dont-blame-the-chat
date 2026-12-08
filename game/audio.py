"""Horror sound, synthesised with numpy at start-up (no audio files).

- Stone grinding whenever an Angel moves while it is not in your light. Each Angel has its
  own channel, panned left/right and quieter with distance, so you can hear where it is.
- A heartbeat that gets faster and louder as the nearest Angel closes in.
- A sound for every chat command (lock, shuffle, blackout, chaos, speed).
- A shriek when an Angel catches you.

If no audio device is available, Audio quietly does nothing.
"""
import math

import numpy as np
import pygame

GRIND_RANGE = 650.0      # Angels further away than this are not heard
HEART_RANGE = 450.0      # the heartbeat starts when an Angel is this close


class Audio:
    def __init__(self, game):
        self.game = game
        self.ok = False
        self.heart_timer = 0.0
        self.rng = np.random.default_rng(3)
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(22050, -16, 2, 512)
            self.rate, _, self.channels = pygame.mixer.get_init()
            count = game.cfg["angels"]["count"]
            pygame.mixer.set_num_channels(max(8, count + 4))
            pygame.mixer.set_reserved(count)                  # one grinding channel per Angel
            self.angel_channels = [pygame.mixer.Channel(i) for i in range(count)]
            self.grind = self._make(self._grind_wave(), 0.8)
            self.heart = self._make(self._heart_wave(), 0.9)
            self.sounds = {
                "lock": self._make(self._lock_wave(), 0.8),
                "shuffle": self._make(self._shuffle_wave(), 0.9),
                "blackout": self._make(self._blackout_wave(), 0.7),
                "speed": self._make(self._speed_wave(), 0.6),
                "shriek": self._make(self._shriek_wave(), 1.0),
            }
            self.ok = True
        except Exception as exc:                              # no device, dummy driver, ...
            print(f"Audio disabled: {exc}")

    # -- synthesis -------------------------------------------------------------------
    def _t(self, seconds):
        return np.arange(int(self.rate * seconds)) / self.rate

    def _noise(self, seconds):
        return self.rng.uniform(-1, 1, int(self.rate * seconds))

    @staticmethod
    def _smooth(x, width):
        width = max(1, int(width))
        return np.convolve(x, np.ones(width) / width, mode="same")

    def _grind_wave(self):
        """1.2 s loop: rough low rumble with irregular scrapes, faded at the seams."""
        n = self._noise(1.2)
        rough = (self._smooth(n, 6) - self._smooth(n, 400)) + 4.8 * self._smooth(n, 60)
        wobble = 1 + 10 * self._smooth(self._noise(1.2), 2000)
        scrape = 0.5 + 0.5 * np.abs(np.sin(self._t(1.2) * 2 * np.pi * 2.3)) * wobble
        wave = rough * scrape
        fade = int(0.05 * self.rate)
        wave[:fade] *= np.linspace(0, 1, fade)
        wave[-fade:] *= np.linspace(1, 0, fade)
        return wave

    def _heart_wave(self):
        """Lub-dub: two low decaying thumps."""
        t = self._t(0.5)

        def thump(start, freq):
            u = t - start
            return np.where(u >= 0, np.sin(2 * np.pi * freq * u) * np.exp(-u / 0.06), 0.0)

        return thump(0.0, 52) + 0.7 * thump(0.19, 46)

    def _echo(self, wave, taps=((0.21, 0.4), (0.43, 0.2), (0.7, 0.1))):
        out = wave.copy()
        for delay, gain in taps:
            k = int(delay * self.rate)
            if k < len(out):
                out[k:] += wave[:-k] * gain
        return out

    def _lock_wave(self):
        """A heavy door slamming shut, then the metal clunk of a bolt."""
        t = self._t(1.4)
        slam = np.sin(2 * np.pi * 70 * t) * np.exp(-t / 0.12) + 3 * self._smooth(self._noise(1.4), 8) * np.exp(-t / 0.05)
        u = t - 0.28
        bolt = np.where(u >= 0, sum(np.sin(2 * np.pi * f * u) for f in (820, 1270, 1910)) * np.exp(-u / 0.06), 0)
        return self._echo(self._smooth(slam, 6) + 0.35 * bolt)

    def _shuffle_wave(self):
        """The whole maze grinding: a deep groaning rumble that swells and settles."""
        t = self._t(1.8)
        n = self._noise(1.8)
        rumble = 6 * self._smooth(n, 90) + (self._smooth(n, 8) - self._smooth(n, 200))
        groan = np.sin(2 * np.pi * (55 - 15 * t) * t) * 0.6
        swell = np.sin(np.pi * t / 1.8) ** 1.5
        return (rumble + groan) * swell * (1 + 0.4 * np.sin(2 * np.pi * 7 * t))

    def _blackout_wave(self):
        """The flashlight dying: a click, then an electric hum that sinks and buzzes out."""
        t = self._t(1.0)
        freq = 380 * np.exp(-t * 2.6) + 40
        phase = 2 * np.pi * np.cumsum(freq) / self.rate
        hum = (np.sign(np.sin(phase)) * 0.35 + np.sin(phase)) * np.exp(-t / 0.45)
        click = np.zeros_like(t)
        click[: int(0.008 * self.rate)] = self._noise(0.008) * 2
        return hum + click

    def _speed_wave(self):
        """A rushing breath that rises in pitch: they are hurrying."""
        t = self._t(0.9)
        n = self._noise(0.9)
        rush = (self._smooth(n, 3) - self._smooth(n, 30)) * np.sin(np.pi * t / 0.9) ** 2
        rise = np.sin(2 * np.pi * np.cumsum(200 + 900 * t / 0.9) / self.rate) * 0.25 * t / 0.9
        return rush + rise

    def _shriek_wave(self):
        """The Angel's shriek: a harsh, wavering, falling scream with grit, slightly distorted."""
        t = self._t(1.5)
        base = 1700 - 700 * t / 1.5
        vibrato = 120 * np.sin(2 * np.pi * 31 * t)
        phase = 2 * np.pi * np.cumsum(base + vibrato) / self.rate
        voice = np.sin(phase) + 0.6 * np.sin(2.01 * phase) + 0.4 * np.sin(3.03 * phase)
        grit = (self._smooth(self._noise(1.5), 2) - self._smooth(self._noise(1.5), 12)) * 1.2
        env = np.minimum(1, t / 0.02) * np.exp(-t / 0.7)
        return np.tanh((voice + grit) * env * 2.5)

    def _make(self, wave, volume):
        peak = np.max(np.abs(wave)) or 1.0
        data = (wave / peak * volume * 32767 * 0.9).astype(np.int16)
        if self.channels > 1:
            data = np.repeat(data[:, None], self.channels, axis=1)
        return pygame.sndarray.make_sound(np.ascontiguousarray(data))

    # -- playback --------------------------------------------------------------------
    def play(self, name, volume=1.0):
        if self.ok:
            ch = self.sounds[name].play()
            if ch is not None:
                ch.set_volume(volume)

    def chat_event(self, name):
        """A chat command just took effect."""
        if name == "chaos":
            self.play("blackout", 0.8)
            self.play("shuffle", 0.9)
        elif name in self.sounds:
            self.play(name, 0.8)

    def death(self):
        """An Angel caught the player."""
        self.stop()
        self.play("shriek", 1.0)

    def stop(self):
        if self.ok:
            for ch in self.angel_channels:
                ch.stop()

    def update(self, dt):
        if not self.ok:
            return
        g = self.game
        if not g.running():
            self.stop()
            return
        p = g.player
        for angel, ch in zip(g.angels, self.angel_channels):
            dist = math.hypot(angel.x - p.x, angel.y - p.y)
            unseen = not g.is_lit(angel.x, angel.y)
            if angel.moving and unseen and dist < GRIND_RANGE:
                if not ch.get_busy():
                    ch.play(self.grind, loops=-1, fade_ms=120)
                volume = (1 - dist / GRIND_RANGE) ** 1.5 * 0.7
                ch.set_volume(*stereo(volume, (angel.x - p.x) / 300))
            elif ch.get_busy():
                ch.fadeout(160)
        near = g.nearest_angel_distance()
        if near < HEART_RANGE:
            closeness = 1 - near / HEART_RANGE
            self.heart_timer -= dt
            if self.heart_timer <= 0:
                ch = self.heart.play()
                if ch is not None:
                    ch.set_volume(0.25 + 0.75 * closeness)
                self.heart_timer = 1.25 - 0.9 * closeness     # 48 bpm far away, ~170 bpm up close
        else:
            self.heart_timer = 0.0


def stereo(volume, pan):
    """(left, right) channel volumes; pan -1 is fully left, +1 fully right."""
    pan = max(-1.0, min(1.0, pan))
    volume = max(0.0, min(1.0, volume))
    return volume * min(1.0, 1 - pan), volume * min(1.0, 1 + pan)
