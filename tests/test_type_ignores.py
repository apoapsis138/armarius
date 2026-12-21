"""`# type: ignore` hides an error from pyright. The few left in the app each
carry a reason; a new one is a deliberate change to this list, not a
convenience. In the tests, each file's count of comments that switch
pyright off (tests/type_ignores_known.py) only comes down: type a
fixture's keywords instead of silencing it."""

import re
from pathlib import Path

import test_exception_comments
import type_ignores_known

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent / "ars_magica_manager"

#: The ignores kept, as "path:count": Qt's stub asks for a QGraphicsEffect
#: where setGraphicsEffect(None) removes one.
ALLOWED = {"gui/title.py": 1}


def test_type_ignores_are_only_the_listed_ones() -> None:
    found: dict[str, int] = {}
    for path in ROOT.rglob("*.py"):
        count = len(re.findall(r"#\s*type:\s*ignore", path.read_text("utf-8")))
        if count:
            found[path.relative_to(ROOT).as_posix()] = count
    assert found == ALLOWED, f"type: ignore found {found}, allowed {ALLOWED}"


def ignores(source: str) -> int:
    """The comments in `source` that switch pyright off (strings don't count)."""
    return len(test_exception_comments._exception_lines(source)["type-ignore"])


def changed(found: dict[str, int], known: dict[str, int]) -> list[str]:
    """What breaks the shrink-only list: a file with more ignores than
    listed (or any, unlisted), and one with fewer, whose count must come
    down to match."""
    lines: list[str] = []
    for name in sorted(found.keys() | known.keys()):
        now, kept = found.get(name, 0), known.get(name, 0)
        if now > kept:
            lines.append(f"{name}: {now} ignores, {kept} allowed: type it instead")
        elif now < kept:
            lines.append(f"{name}: {now} ignores, listed {kept}: lower the list")
    return lines


def test_a_new_ignore_in_a_test_fails_and_a_removed_one_lowers_the_list() -> None:
    known = {"test_a.py": 2, "test_b.py": 1}
    assert changed({"test_a.py": 2, "test_b.py": 1}, known) == []
    assert changed({"test_a.py": 3, "test_b.py": 1, "test_c.py": 1}, known) == [
        "test_a.py: 3 ignores, 2 allowed: type it instead",
        "test_c.py: 1 ignores, 0 allowed: type it instead",
    ]
    assert changed({"test_a.py": 1}, known) == [
        "test_a.py: 1 ignores, listed 2: lower the list",
        "test_b.py: 0 ignores, listed 1: lower the list",
    ]


def test_only_comments_that_switch_pyright_off_are_counted() -> None:
    source = (
        '"""A docstring may name `# type: ignore`."""\n'
        'SAMPLE = "x = 1  # type: ignore"\n'
        "y = f()  # type: ignore[arg-type]\n"
        "z = g()  # pyright: ignore[reportArgumentType]\n"
    )
    assert ignores(source) == 2


def test_the_tests_ignores_only_shrink() -> None:
    found = {
        path.relative_to(TESTS).as_posix(): count
        for path in TESTS.rglob("*.py")
        if (count := ignores(path.read_text("utf-8")))
    }
    problems = changed(found, type_ignores_known.KNOWN)
    assert not problems, "\n".join(problems)
