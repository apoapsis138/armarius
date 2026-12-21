"""`# type: ignore` hides an error from pyright. The few left in the app each
carry a reason; a new one is a deliberate change to this list, not a
convenience. The tests hold hundreds, written before this guard: their
counts (tests/type_ignores_known.py) only shrink. Type a fixture's keywords
instead of silencing it."""

import re
from pathlib import Path

import type_ignores_known

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent / "ars_magica_manager"
IGNORE = re.compile(r"#\s*type:\s*ignore")
#: The guard's own files, which name the comment they look for.
GUARD = {"test_type_ignores.py", "type_ignores_known.py"}

#: The ignores kept, as "path:count": Qt's stub asks for a QGraphicsEffect
#: where setGraphicsEffect(None) removes one.
ALLOWED = {"gui/title.py": 1}


def _counts(root: Path, skip: set[str]) -> dict[str, int]:
    found: dict[str, int] = {}
    for path in root.rglob("*.py"):
        name = path.relative_to(root).as_posix()
        count = len(IGNORE.findall(path.read_text("utf-8")))
        if count and name not in skip:
            found[name] = count
    return found


def changed(found: dict[str, int], known: dict[str, int]) -> list[str]:
    """What breaks the shrink-only list: a file with more ignores than
    listed (or any, unlisted), and one with fewer, whose count must come
    down to match."""
    lines: list[str] = []
    for name in sorted(found.keys() | known.keys()):
        now, kept = found.get(name, 0), known.get(name, 0)
        if now > kept:
            lines.append(f"{name}: {now} type: ignore, {kept} allowed: type it instead")
        elif now < kept:
            lines.append(f"{name}: {now} type: ignore, listed {kept}: lower the list")
    return lines


def test_type_ignores_are_only_the_listed_ones() -> None:
    found = _counts(ROOT, set())
    assert found == ALLOWED, f"type: ignore found {found}, allowed {ALLOWED}"


def test_a_new_ignore_in_a_test_fails_and_a_removed_one_lowers_the_list() -> None:
    known = {"test_a.py": 2, "test_b.py": 1}
    assert changed({"test_a.py": 2, "test_b.py": 1}, known) == []
    assert changed({"test_a.py": 3, "test_b.py": 1, "test_c.py": 1}, known) == [
        "test_a.py: 3 type: ignore, 2 allowed: type it instead",
        "test_c.py: 1 type: ignore, 0 allowed: type it instead",
    ]
    assert changed({"test_a.py": 1}, known) == [
        "test_a.py: 1 type: ignore, listed 2: lower the list",
        "test_b.py: 0 type: ignore, listed 1: lower the list",
    ]


def test_the_tests_ignores_only_shrink() -> None:
    found = _counts(TESTS, GUARD)
    assert not changed(found, type_ignores_known.KNOWN), "\n".join(
        changed(found, type_ignores_known.KNOWN)
    )
