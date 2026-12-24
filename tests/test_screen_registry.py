"""The Screen Registry: every page, tab and dialog of Armarius 5 is on screen,
waiting for a moment, or left for later with the reason
(tests/screen_registry.json)."""

from __future__ import annotations

from collections import Counter

from screen_registry import Screen, load, waiting_by_moment
from test_import_contracts import QUARANTINED

#: How many places 5.x had of each kind, so none can drop out of the list.
KINDS = {"page": 18, "tab": 219, "dialog": 169}

#: Waiting places for each moment. A port lowers its moment's number; no new
#: place may start waiting, so the sum never rises.
WAITING = {
    "1": 23,
    "2": 19,
    "3": 34,
    "4": 20,
    "5": 22,
    "6": 30,
    "7": 42,
    "8": 21,
    "9": 2,
    "hosting": 4,
}

#: The desktop module that draws each 5.x page. Once it leaves the quarantine,
#: the page is ported and can't be waiting.
PAGE_MODULES = {
    "character": "character_sheet",
    "content": "saga_content",
    "covenant": "covenant",
    "creature": "bestiary",
    "familiar": "familiar",
    "fight": "conflicts",
    "help": "help",
    "laboratory": "laboratory",
    "neighbour": "region",
    "seasons": "seasons",
    "session": "session_page",
    "tribunal": "tribunal",
    "worksheet": "worksheet",
}


def violations(screens: list[Screen], quarantined: frozenset[str]) -> list[str]:
    bad: list[str] = []
    names = [s["screen"] for s in screens]
    bad += [f"{n} is listed twice" for n, times in Counter(names).items() if times > 1]
    kinds = Counter(n.split("/")[0] for n in names)
    if kinds != KINDS:
        bad.append(f"5.x had {KINDS}, the list has {dict(kinds)}")
    for screen in screens:
        name = screen["screen"]
        statuses = [k for k in ("on_screen", "moment", "left") if k in screen]
        if len(statuses) != 1:
            bad.append(f"{name} needs one of on_screen, moment or left")
        elif "moment" in screen and str(screen["moment"]) not in WAITING:
            bad.append(f"{name} waits for no such moment: {screen['moment']!r}")
        elif "left" in screen and not screen["left"].strip():
            bad.append(f"{name} is left for later with no reason")
        kind, _, page = name.partition("/")
        module = PAGE_MODULES.get(page) if kind == "page" else None
        ported = module and f"armarius/gui/{module}.py" not in quarantined
        if ported and "moment" in screen:
            bad.append(f"{name} is ported (gui/{module}.py) but still waiting")
    return bad


def test_every_screen_has_one_status():
    assert violations(load(), QUARANTINED) == []


def test_the_waiting_count_only_goes_down():
    assert waiting_by_moment(load()) == WAITING, (
        "lower WAITING to match what was ported; never raise the sum"
    )


def test_the_checks_catch_what_they_look_for():
    screens = load()
    first, *rest = screens
    assert violations(screens[1:], QUARANTINED)  # one dropped
    assert violations([*screens, first], QUARANTINED)  # one twice
    name = first["screen"]
    for wrong in (
        {},
        {"on_screen": True, "moment": 1},
        {"moment": 12},
        {"left": " "},
    ):
        broken: Screen = {"screen": name, "help": "", **wrong}
        assert violations([broken, *rest], QUARANTINED), wrong
    ported = QUARANTINED - {"armarius/gui/help.py"}
    assert violations(screens, ported) == [
        "page/help is ported (gui/help.py) but still waiting"
    ]
    one_more = waiting_by_moment([*screens, {"screen": "x", "help": "", "moment": 1}])
    assert one_more["1"] == WAITING["1"] + 1
