"""Exception comments say why a rule is broken in one place, and the next
change tends to copy them. Each kind is counted across the tracked code
(not the tests) and pinned at its count: a new one fails until it is fixed
or its pin is raised on purpose, and a removed one fails until its pin is
lowered, so the pins only ever come down by themselves.

`test_type_ignores.py` still pins `# type: ignore` in the app per file;
this test counts it together with the other ways of switching a check off."""

import io
import re
import subprocess
import tokenize
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# Each kind's count. Lower a pin when its count falls; raise one only when
# the rule can't be met another way, and say why in the change.
PINS = {"cycle": 3, "start-up": 19, "noqa": 10, "type-ignore": 8}

# Each kind, and how it shows inside a comment token.
KINDS = {
    "cycle": re.compile(r"#\s*cycle:"),
    "start-up": re.compile(r"#\s*start-up:"),
    "noqa": re.compile(r"\bnoqa\b", re.IGNORECASE),
    "type-ignore": re.compile(
        r"#\s*(pyright|type):\s*(ignore\b|basic\b|report\w+\s*=\s*false)"
    ),
}


def _exception_lines(source: str) -> dict[str, list[int]]:
    """The line of each comment of each kind (strings don't count)."""
    lines: dict[str, list[int]] = {kind: [] for kind in KINDS}
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.COMMENT:
            continue
        for kind, pattern in KINDS.items():
            if pattern.search(token.string):
                lines[kind].append(token.start[0])
    return lines


def _off_pins(found: dict[str, list[str]], pins: dict[str, int]) -> list[str]:
    """A line for each kind whose count differs from its pin, saying what to do."""
    problems = []
    for kind, pin in pins.items():
        count = len(found[kind])
        if count > pin:
            problems.append(
                f"{kind}: {count} comments, pinned at {pin}; fix the cause "
                f"instead of adding another ({', '.join(found[kind])})"
            )
        elif count < pin:
            problems.append(f"{kind}: {count} comments; lower its pin to {count}")
    return problems


def _tracked_code() -> list[Path]:
    """Every tracked Python file outside the tests."""
    names = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.py"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split("\0")
    return [REPO / name for name in names if name and not name.startswith("tests/")]


def test_exception_comments_match_their_pins():
    found: dict[str, list[str]] = {kind: [] for kind in KINDS}
    for path in _tracked_code():
        where = path.relative_to(REPO).as_posix()
        for kind, lines in _exception_lines(path.read_text("utf-8")).items():
            found[kind] += [f"{where}:{line}" for line in lines]
    problems = _off_pins(found, PINS)
    assert not problems, "exception comments: " + "; ".join(problems)


def test_a_count_above_its_pin_names_where_and_one_below_asks_to_lower_it():
    found = {
        "cycle": ["a.py:1", "b.py:2"],
        "start-up": ["c.py:3"],
        "noqa": [],
        "type-ignore": ["d.py:4"],
    }
    pins = {"cycle": 1, "start-up": 1, "noqa": 1, "type-ignore": 1}
    assert _off_pins(found, pins) == [
        "cycle: 2 comments, pinned at 1; fix the cause instead of adding "
        "another (a.py:1, b.py:2)",
        "noqa: 0 comments; lower its pin to 0",
    ]


def test_comments_of_each_kind_are_found_and_strings_are_not():
    source = (
        "# pyright: reportUnknownMemberType=false\n"
        "def f():\n"
        "    # cycle: b imports a.\n"
        "    from . import b  # noqa: F401  #start-up: as above\n"
        "    #  cycle: c too.\n"
        "    x = g()  # NOQA\n"
        "    y = h()  # pyright: ignore[reportUnknownVariableType]\n"
        "    z = k()  # type: ignore[arg-type]\n"
        "    return '# cycle: not a comment  # noqa'\n"
    )
    assert _exception_lines(source) == {
        "cycle": [3, 5],
        "start-up": [4],
        "noqa": [4, 6],
        "type-ignore": [1, 7, 8],
    }


def test_a_file_wide_noqa_is_found():
    source = "# ruff: noqa: F401\nimport os\n"
    assert _exception_lines(source)["noqa"] == [1]
