"""The Screen Registry: every page, tab and dialog of Armarius 5, and every
part of one, is on screen, waiting for a moment, or left for later with the
reason (tests/screen_registry.json and tests/screen_parts.json)."""

from __future__ import annotations

import ast
from collections import Counter
from pathlib import Path

from screen_registry import (
    MOMENTS,
    Part,
    Screen,
    Status,
    load,
    load_parts,
    waiting_by_moment,
)
from test_import_contracts import QUARANTINED

#: How many places 5.x had of each kind, so none can drop out of the list.
KINDS = {"page": 18, "tab": 219, "dialog": 169}

#: Waiting places for each moment. A port lowers its moment's number; no new
#: place may start waiting, so the sum never rises.
WAITING = {
    "1": 0,
    "2": 16,
    "3": 34,
    "4": 17,
    "5": 20,
    "6": 28,
    "7": 41,
    "8": 21,
    "9": 4,
    "hosting": 5,
}

#: How many parts of each kind are listed, so none can drop out. A part split
#: off another, or one found missing, raises its kind's number.
PART_KINDS = {
    "section": 651,
    "action": 251,
    "control": 757,
    "dialog-part": 95,
    "inspector": 99,
}

#: How many of 5.x's add, edit, remove and restore buttons the sections carry.
#: One moved to a part of its own lowers this and raises "control".
VERBS = 1521

#: Waiting parts for each moment, lowered as WAITING is.
WAITING_PARTS = {
    "1": 0,
    "2": 84,
    "3": 90,
    "4": 56,
    "5": 146,
    "6": 153,
    "7": 174,
    "8": 193,
    "9": 29,
    "hosting": 29,
}

REPO = Path(__file__).resolve().parent.parent

#: The desktop module that draws each 5.x page. Once it leaves the quarantine,
#: the page is ported and can't be waiting.
PAGE_MODULES = {
    "armarium": "stores",
    "character": "character_sheet",
    "content": "content_page",
    "covenant": "covenant",
    "creature": "bestiary",
    "custodia": "stores",
    "familiar": "familiar",
    "fight": "conflicts",
    "help": "help",
    "laboratory": "laboratory",
    "neighbour": "region",
    "saga": "saga_page",
    "seasons": "seasons",
    "session": "session_page",
    "shelf": "pages",
    "siege": "conflicts",
    "tribunal": "tribunal",
    "worksheet": "worksheet",
}


def status_violations(name: str, entry: Status) -> list[str]:
    statuses = [k for k in ("on_screen", "moment", "left") if k in entry]
    if len(statuses) != 1:
        return [f"{name} needs one of on_screen, moment or left"]
    if "moment" in entry and str(entry["moment"]) not in MOMENTS:
        return [f"{name} waits for no such moment: {entry['moment']!r}"]
    if "left" in entry and not entry["left"].strip():
        return [f"{name} is left for later with no reason"]
    if "on_screen" in entry and entry["on_screen"] is not True:
        return [f"{name} has on_screen set to something else than true"]
    return []


def marked_shows(node: ast.expr) -> str | None:
    """The place or part a `@pytest.mark.shows("...")` decorator names."""
    match node:
        case ast.Call(
            func=ast.Attribute(attr="shows"), args=[ast.Constant(value=str(name))]
        ):
            return name
        case _:
            return None


def claims_of_tests() -> dict[str, set[str]]:
    """What each test says it sees, by "tests/x.py::test_y"."""
    claims: dict[str, set[str]] = {}
    for path in sorted((REPO / "tests").glob("test_*.py")):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.FunctionDef):
                names = {marked_shows(d) for d in node.decorator_list} - {None}
                if names:
                    claims[f"tests/{path.name}::{node.name}"] = {str(n) for n in names}
    return claims


def claim_violations(
    screens: list[Screen], parts: list[Part], claims: dict[str, set[str]]
) -> list[str]:
    """An on-screen entry names a test marked as showing it, and a test is
    marked as showing only what is on screen."""
    entries: dict[str, Status] = {s["screen"]: s for s in screens}
    entries |= {f"{p['screen']} | {p['part']}": p for p in parts}
    bad = [
        f"{name} is on screen but its test isn't marked as showing it"
        for name, entry in entries.items()
        if "on_screen" in entry and name not in claims.get(entry.get("test", ""), ())
    ]
    bad += [
        f"{test} is marked as showing {name}, which isn't on screen in the list"
        for test, names in claims.items()
        for name in sorted(names)
        if "on_screen" not in entries.get(name, {})
    ]
    return bad


def part_violations(parts: list[Part], screens: list[Screen]) -> list[str]:
    bad: list[str] = []
    by_name = {s["screen"]: s for s in screens}
    keys = Counter((p["screen"], p["part"]) for p in parts)
    bad += [f"{s}: {p} is listed twice" for (s, p), times in keys.items() if times > 1]
    kinds = dict(Counter(p["kind"] for p in parts))
    if kinds != PART_KINDS:
        bad.append(f"the parts were {PART_KINDS}, the list has {kinds}")
    verbs = sum(len(p.get("verbs", [])) for p in parts)
    if verbs != VERBS:
        bad.append(f"the sections carried {VERBS} buttons, the list has {verbs}")
    for part in parts:
        name = f"{part['screen']}: {part['part']}"
        bad += status_violations(name, part)
        screen = by_name.get(part["screen"])
        if screen is None:
            bad.append(f"{name} is on no place of the screen list")
        elif "left" in screen and "left" not in part:
            bad.append(f"{name} is on a place left for later, so is left too")
    return bad


def violations(screens: list[Screen], quarantined: frozenset[str]) -> list[str]:
    bad: list[str] = []
    names = [s["screen"] for s in screens]
    bad += [f"{n} is listed twice" for n, times in Counter(names).items() if times > 1]
    kinds = Counter(n.split("/")[0] for n in names)
    if kinds != KINDS:
        bad.append(f"5.x had {KINDS}, the list has {dict(kinds)}")
    for screen in screens:
        name = screen["screen"]
        bad += status_violations(name, screen)
        kind, _, page = name.partition("/")
        module = PAGE_MODULES.get(page) if kind == "page" else None
        if kind == "page" and not module:
            bad.append(f"{name} has no module in PAGE_MODULES")
        ported = module and f"armarius/gui/{module}.py" not in quarantined
        if ported and "moment" in screen:
            bad.append(f"{name} is ported (gui/{module}.py) but still waiting")
    return bad


def test_every_screen_has_one_status():
    assert violations(load(), QUARANTINED) == []


def test_every_part_has_one_status():
    assert part_violations(load_parts(), load()) == []


def test_on_screen_entries_and_marked_tests_match():
    assert claim_violations(load(), load_parts(), claims_of_tests()) == []


def test_the_claim_check_catches_what_it_looks_for():
    screens, parts, claims = load(), load_parts(), claims_of_tests()
    seen = next(p for p in parts if "on_screen" in p)
    name = f"{seen['screen']} | {seen['part']}"
    unmarked = {test: names - {name} for test, names in claims.items()}
    assert claim_violations(screens, parts, unmarked) == [
        f"{name} is on screen but its test isn't marked as showing it"
    ]
    for wrong in ("page/shelf | No such part", "page/armarium"):
        assert claim_violations(
            screens, parts, {**claims, "tests/test_docs.py::test_no": {wrong}}
        ) == [
            f"tests/test_docs.py::test_no is marked as showing {wrong}, "
            "which isn't on screen in the list"
        ]


def test_the_waiting_parts_only_go_down():
    assert waiting_by_moment(load_parts()) == WAITING_PARTS, (
        "lower WAITING_PARTS to match what was ported; never raise the sum"
    )


def test_the_part_checks_catch_what_they_look_for():
    screens, parts = load(), load_parts()
    first, *rest = parts
    name = f"{first['screen']}: {first['part']}"
    assert part_violations(parts[1:], screens)
    assert f"{name} is listed twice" in part_violations([*parts, first], screens)
    bare: Part = {"screen": first["screen"], "part": first["part"], "kind": "section"}
    assert f"{name} needs one of on_screen, moment or left" in part_violations(
        [bare, *rest], screens
    )
    lost: Part = {**bare, "screen": "page/new", "moment": 1}
    assert f"page/new: {first['part']} is on no place of the screen list" in (
        part_violations([lost, *rest], screens)
    )
    revived: Part = {**bare, "screen": "page/siege", "moment": 1}
    assert any("is left too" in b for b in part_violations([revived, *rest], screens))
    holder = next(p for p in parts if p.get("verbs"))
    without = [{**p, "verbs": []} if p is holder else p for p in parts]
    assert any("buttons, the list has" in b for b in part_violations(without, screens))


def test_the_waiting_count_only_goes_down():
    assert waiting_by_moment(load()) == WAITING, (
        "lower WAITING to match what was ported; never raise the sum"
    )


def test_the_checks_catch_what_they_look_for():
    screens = load()
    first, *rest = screens
    assert violations(screens[1:], QUARANTINED)
    assert violations([*screens, first], QUARANTINED)
    name = first["screen"]
    for wrong in (
        {},
        {"on_screen": True, "moment": 1},
        {"on_screen": False},
        {"moment": 12},
        {"left": " "},
    ):
        broken: Screen = {"screen": name, "help": "", **wrong}
        assert violations([broken, *rest], QUARANTINED), wrong
    for module, page in (("covenant", "covenant"), ("stores", "armarium")):
        ported = QUARANTINED - {f"armarius/gui/{module}.py"}
        assert f"page/{page} is ported (gui/{module}.py) but still waiting" in (
            violations(screens, ported)
        )
    unmapped: Screen = {"screen": "page/new", "help": "", "moment": 1}
    assert "page/new has no module in PAGE_MODULES" in violations(
        [unmapped, *rest], QUARANTINED
    )
    one_more = waiting_by_moment([*screens, {"screen": "x", "help": "", "moment": 1}])
    assert one_more["1"] == WAITING["1"] + 1
    drained = waiting_by_moment([s for s in screens if s.get("moment") != 9])
    assert drained["9"] == 0
