"""Exception comments say why a rule is broken in one place, and the next
change tends to copy them. Each kind is counted here and pinned: a count may
fall (lower its pin), but rising above it fails, so a new one is a deliberate
edit to this file rather than a copied line."""

import io
import re
import tokenize
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FOLDERS = ("ars_magica_manager", "tools")

# The most of each kind allowed. Lower a pin whenever its count falls; raise
# one only when the rule can't be met another way, and say why in the change.
PINS = {"cycle": 3, "start-up": 19, "noqa": 10, "type-ignore": 8}

# Each kind, and how it shows in a comment token (from its "#" to the line end).
KINDS = {
    "cycle": re.compile(r"^# cycle:"),
    "start-up": re.compile(r"^# start-up:"),
    "noqa": re.compile(r"#\s*noqa\b"),
    "type-ignore": re.compile(r"#\s*(pyright|type):\s*ignore\b"),
}


def _comment_counts(source: str) -> dict[str, int]:
    """How many comments of each kind the source holds (strings don't count)."""
    counts = {kind: 0 for kind in KINDS}
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.COMMENT:
            continue
        for kind, pattern in KINDS.items():
            if pattern.search(token.string):
                counts[kind] += 1
    return counts


def _over_pins(counts: dict[str, int], pins: dict[str, int]) -> list[str]:
    """A line for each kind whose count has risen above its pin."""
    return [
        f"{kind}: {counts[kind]} comments, pinned at {pin}"
        for kind, pin in pins.items()
        if counts[kind] > pin
    ]


def test_exception_comments_do_not_grow():
    counts = {kind: 0 for kind in KINDS}
    for folder in FOLDERS:
        for path in sorted((REPO / folder).rglob("*.py")):
            for kind, count in _comment_counts(path.read_text("utf-8")).items():
                counts[kind] += count
    over = _over_pins(counts, PINS)
    assert not over, (
        "more exception comments than pinned ("
        + "; ".join(over)
        + "): fix the cause instead of adding another, or, if one was "
        "removed elsewhere, lower that pin in this file"
    )


def test_only_a_count_above_its_pin_is_reported():
    pins = {"cycle": 3, "start-up": 19, "noqa": 10, "type-ignore": 8}
    counts = {"cycle": 4, "start-up": 19, "noqa": 2, "type-ignore": 8}
    assert _over_pins(counts, pins) == ["cycle: 4 comments, pinned at 3"]


def test_comments_of_each_kind_are_counted_and_strings_are_not():
    source = (
        "def f():\n"
        "    # cycle: b imports a.\n"
        "    from . import b  # start-up: as above\n"
        "    # start-up: Qt loads late.\n"
        "    x = g()  # noqa: BLE001\n"
        "    y = h()  # pyright: ignore[reportUnknownVariableType]\n"
        "    z = k()  # type: ignore[arg-type]\n"
        "    return '# cycle: not a comment  # noqa'\n"
    )
    assert _comment_counts(source) == {
        "cycle": 1,
        "start-up": 2,
        "noqa": 1,
        "type-ignore": 2,
    }
