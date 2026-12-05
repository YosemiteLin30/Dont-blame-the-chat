"""Fake chat for demos without Twitch: random viewers send random commands."""
import asyncio
import random

from game.events import COMMANDS

VIEWERS = ["ghost", "zed", "nina", "kiwi", "bolt", "mara", "oni", "pax"]


def random_line(rng, n_rooms):
    """One random chat line; room numbers are drawn from 1..n_rooms."""
    name = rng.choice(COMMANDS)
    if name == "lock" and rng.random() < 0.5:
        return f"!lock {rng.randint(1, n_rooms)}"
    if name == "swap":
        a, b = rng.sample(range(1, n_rooms + 1), 2)
        return f"!swap {a} {b}"
    if name == "move":
        return f"!move {rng.randint(1, n_rooms)}"
    return f"!{name}"


def _layout_rooms():
    from game.config import load
    grid = load()[1]["grid"]
    return grid * grid


async def run_sim_chat(bridge, rng=None, n_rooms=None):
    rng = rng or random.Random()
    n_rooms = n_rooms or _layout_rooms()
    while True:
        await asyncio.sleep(rng.uniform(2.0, 6.0))
        bridge.submit_text("sim", rng.choice(VIEWERS), random_line(rng, n_rooms))
