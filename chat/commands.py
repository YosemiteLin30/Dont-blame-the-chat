"""Parse Twitch chat lines (and control-panel arguments) into game commands."""
from game.events import COMMANDS


def _to_int(value):
    """A non-negative integer from an int or a plain ASCII digit string, else ValueError."""
    if isinstance(value, bool):
        raise ValueError(value)
    if isinstance(value, int):
        return value
    text = str(value).strip()
    if not (text.isascii() and text.isdigit()):
        raise ValueError(value)
    return int(text)


def make_arg(name, values=()):
    """The game argument for `name` built from raw values (chat tokens or panel inputs).

    lock: optional room (anything that is not a number means a random room)
    swap: two rooms (A, B), both required
    move: one room B, required
    Raises ValueError when a required number is missing or malformed.
    """
    values = [v for v in (values or []) if str(v).strip() != ""]
    if name == "lock":
        try:
            return _to_int(values[0]) if values else None
        except ValueError:
            return None
    if name == "swap":
        if len(values) < 2:
            raise ValueError("!swap needs two room numbers")
        return _to_int(values[0]), _to_int(values[1])
    if name == "move":
        if not values:
            raise ValueError("!move needs a room number")
        return _to_int(values[0])
    return None


def format_command(name, arg=None):
    """Chat-style text for a command, e.g. '!swap 3 7'."""
    if arg is None:
        return f"!{name}"
    if isinstance(arg, (tuple, list)):
        return f"!{name} " + " ".join(str(v) for v in arg)
    return f"!{name} {arg}"


def parse_chat(text):
    """Return (command, arg) for '!lock', '!lock 4', '!swap 3 7', '!move 5', '!shuffle' ..., else None."""
    parts = str(text).strip().split()
    if not parts or not parts[0].startswith("!"):
        return None
    name = parts[0][1:].lower()
    if name not in COMMANDS:
        return None
    try:
        return name, make_arg(name, parts[1:])
    except ValueError:
        return None
