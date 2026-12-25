"""The Screen Registry's reader: how many of Armarius 5's places are still
waiting for each moment.

    uv run python tools/screen_registry.py

Pattern: Registry, as plain data (tests/screen_registry.json). Each place is a
page, tab or dialog with one of `on_screen`, `moment` (1-9 or "hosting", with
the card that owns it once that moment starts) or `left` (the reason).
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import NotRequired, TypedDict

REGISTRY = Path(__file__).resolve().parent.parent / "tests" / "screen_registry.json"

#: Every moment a place can wait for, in build order.
MOMENTS = (*(str(n) for n in range(1, 10)), "hosting")


class Screen(TypedDict):
    #: 5.x's kind and key, such as "tab/covenant/Library".
    screen: str
    #: 5.x's Help topic for it.
    help: str
    on_screen: NotRequired[bool]
    moment: NotRequired[int | str]
    card: NotRequired[str]
    left: NotRequired[str]


def load(path: Path = REGISTRY) -> list[Screen]:
    return json.loads(path.read_text(encoding="utf-8"))


def waiting_by_moment(screens: list[Screen]) -> dict[str, int]:
    """Each moment's waiting count, a drained moment as zero."""
    counts = Counter(str(s["moment"]) for s in screens if "moment" in s)
    return {moment: counts[moment] for moment in MOMENTS}


def main() -> int:
    screens = load()
    waiting = waiting_by_moment(screens)
    for moment, count in waiting.items():
        name = "hosting a player" if moment == "hosting" else f"moment {moment}"
        print(f"{name}: {count} waiting")
    on_screen = sum("on_screen" in s for s in screens)
    left = sum("left" in s for s in screens)
    print(f"{sum(waiting.values())} waiting, {on_screen} on screen, {left} left")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
