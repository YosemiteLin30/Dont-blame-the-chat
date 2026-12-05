"""Thread-safe hand-off between the services thread (chat, panel) and the Pygame loop."""
import queue
import threading
import time
from collections import deque

from chat.commands import parse_chat


class GameBridge:
    def __init__(self, per_user_cooldown=3.0, global_cooldown=0.0,
                 repeat_limit=0, repeat_window=5.0):
        self.commands = queue.Queue()        # (source, user, name, arg)
        self.controls = queue.Queue()        # "restart"
        self.per_user_cooldown = per_user_cooldown
        self.global_cooldown = global_cooldown
        self.repeat_limit = repeat_limit
        self.repeat_window = repeat_window
        self._last_by_user = {}
        self._last_chat_at = -1e9
        self._recent_by_user = {}
        self._lock = threading.Lock()
        self._snapshot = {"phase": "starting"}
        self._viewer = {"phase": "starting"}      # public stream data, kept apart from the panel state
        self.log = deque(maxlen=40)

    # -- from chat / panel ------------------------------------------------------
    def submit_text(self, source, user, text):
        """A raw chat line. Returns True if it was queued as a command."""
        parsed = parse_chat(text)
        if parsed is None:
            return False
        return self.submit(source, user, *parsed)

    def submit(self, source, user, name, arg=None):
        if isinstance(arg, list):               # JSON gives lists; keep args hashable and comparable
            arg = tuple(arg)
        now = time.monotonic()
        if source != "panel":
            identity = str(user).strip().lower()
            key = f"{source}:{identity}"
            with self._lock:
                if now - self._last_by_user.get(key, -1e9) < self.per_user_cooldown:
                    return False
                if now - self._last_chat_at < self.global_cooldown:
                    return False

                if self.repeat_limit > 0:
                    signature = (name, arg)
                    recent = self._recent_by_user.setdefault(key, deque())
                    cutoff = now - self.repeat_window
                    while recent and recent[0][0] < cutoff:
                        recent.popleft()
                    matching = sum(1 for _, old_signature in recent if old_signature == signature)
                    if matching >= self.repeat_limit:
                        return False
                    recent.append((now, signature))

                self._last_by_user[key] = now
                self._last_chat_at = now
        self.commands.put((source, user, name, arg))
        return True

    def restart(self):
        self.controls.put("restart")

    # -- game thread ----------------------------------------------------------------
    def drain_commands(self):
        out = []
        while True:
            try:
                out.append(self.commands.get_nowait())
            except queue.Empty:
                return out

    def drain_controls(self):
        out = []
        while True:
            try:
                out.append(self.controls.get_nowait())
            except queue.Empty:
                return out

    def set_snapshot(self, snap):
        with self._lock:
            self._snapshot = snap

    def set_viewer_snapshot(self, snap):
        with self._lock:
            self._viewer = snap

    def add_log(self, text, accepted=True):
        with self._lock:
            self.log.appendleft({"t": time.strftime("%H:%M:%S"), "text": text, "ok": accepted})

    # -- panel ------------------------------------------------------------------------
    def state(self):
        with self._lock:
            return dict(self._snapshot, log=list(self.log)[:15])

    def viewer_state(self):
        """Only the game's viewer_snapshot(): no log, no player position."""
        with self._lock:
            return dict(self._viewer)
