"""The Screen Registry's reader: how many of Armarius 5's places, and the
parts inside them, are still waiting for each moment.

    uv run python tools/screen_registry.py

Pattern: Registry, as plain data. Each place (tests/screen_registry.json: a
page, tab or dialog) and each part of one (tests/screen_parts.json) has one of
`on_screen`, `moment` (1-9 or "hosting", with the card that owns it once that
moment starts) or `left` (the reason).
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import NotRequired, TypedDict

TESTS = Path(__file__).resolve().parent.parent / "tests"
REGISTRY = TESTS / "screen_registry.json"
PARTS = TESTS / "screen_parts.json"

#: Every moment a place can wait for, in build order.
MOMENTS = (*(str(n) for n in range(1, 10)), "hosting")


class Status(TypedDict):
    on_screen: NotRequired[bool]
    moment: NotRequired[int | str]
    card: NotRequired[str]
    left: NotRequired[str]
    #: For an on-screen entry, the test that sees it, as "tests/x.py::test_y".
    test: NotRequired[str]


class Screen(Status):
    #: 5.x's kind and key, such as "tab/covenant/Library".
    screen: str
    #: 5.x's Help topic for it.
    help: str


class Part(Status):
    #: The place it is on, as the screen list names it.
    screen: str
    #: Its name there; no two parts of a place share one.
    part: str
    #: "section", "action" (in 5.x's More menu), "button" (any other control),
    #: "dialog-part" or "inspector" (a gap in what the Inspector shows).
    kind: str
    #: 5.x's id for a section or action.
    id: NotRequired[str]
    #: Which of 5.x's add, edit, remove and restore arrive with a section.
    verbs: NotRequired[list[str]]


def load(path: Path = REGISTRY) -> list[Screen]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_parts(path: Path = PARTS) -> list[Part]:
    return json.loads(path.read_text(encoding="utf-8"))


def waiting_by_moment(entries: Sequence[Status]) -> dict[str, int]:
    """Each moment's waiting count, a drained moment as zero."""
    counts = Counter(str(s["moment"]) for s in entries if "moment" in s)
    return {moment: counts[moment] for moment in MOMENTS}


def totals(entries: Sequence[Status]) -> str:
    waiting = sum(waiting_by_moment(entries).values())
    on_screen = sum("on_screen" in s for s in entries)
    left = sum("left" in s for s in entries)
    return f"{waiting} waiting, {on_screen} on screen, {left} left"


def main() -> int:
    screens, parts = load(), load_parts()
    of_parts = waiting_by_moment(parts)
    for moment, count in waiting_by_moment(screens).items():
        name = "hosting a player" if moment == "hosting" else f"moment {moment}"
        print(f"{name}: {count} screens and {of_parts[moment]} parts waiting")
    print(f"screens: {totals(screens)}")
    print(f"parts: {totals(parts)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
