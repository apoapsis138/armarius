"""A saved record is read through its type, not as `int(entry.get("k") or
0)` (CONTRIBUTING, "A saved dict gets a type"): its values are checked once,
when the saga is loaded, so a bad one is named there instead of breaking a
tab. The reads still written the old way are counted per file in
saved_reads_ratchet.txt, and a count may only go down.

A dialog's own values (`values`, `ask.values`, `result`) aren't counted:
their fields have checked them, and no save holds them."""

from __future__ import annotations

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PACKAGE = REPO / "ars_magica_manager"
RATCHET_FILE = Path(__file__).with_name("saved_reads_ratchet.txt")
#: What a dialog hands its apply and problem functions.
FORM_VALUES = frozenset({"values", "result"})


def _receiver(get: ast.expr) -> ast.expr | None:
    """What `x.get(...)` is called on, or None for any other call."""
    if (
        isinstance(get, ast.Call)
        and isinstance(get.func, ast.Attribute)
        and get.func.attr == "get"
    ):
        return get.func.value
    return None


def _form_values(receiver: ast.expr) -> bool:
    if isinstance(receiver, ast.Name):
        return receiver.id in FORM_VALUES
    return isinstance(receiver, ast.Attribute) and receiver.attr in FORM_VALUES


def saved_reads(source: str) -> int:
    """How many reads in `source` convert a saved value where it is used:
    `int(...)` or `float(...)` around `x.get(...) or 0`."""
    found = 0
    for node in ast.walk(ast.parse(source)):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in ("int", "float")
            and len(node.args) == 1
        ):
            continue
        read = node.args[0]
        if not (
            isinstance(read, ast.BoolOp)
            and isinstance(read.op, ast.Or)
            and isinstance(read.values[-1], ast.Constant)
            and read.values[-1].value == 0
        ):
            continue
        receiver = _receiver(read.values[0])
        if receiver is not None and not _form_values(receiver):
            found += 1
    return found


def _counted() -> dict[str, int]:
    """Each module's saved reads, by its path in the repo."""
    counts: dict[str, int] = {}
    for path in sorted(PACKAGE.rglob("*.py")):
        found = saved_reads(path.read_text(encoding="utf-8"))
        if found:
            counts[path.relative_to(REPO).as_posix()] = found
    return counts


def _listed() -> dict[str, int]:
    lines = RATCHET_FILE.read_text(encoding="utf-8-sig").splitlines()
    return {path: int(count) for path, count in (line.split() for line in lines)}


FIX = (
    'Read a saved record through its type, not int(x.get("k") or 0): give the '
    "record a TypedDict, checked and filled in once when the saga is loaded "
    '(CONTRIBUTING, "A saved dict gets a type"), and read x["k"].'
)


def test_saved_reads_only_go_down():
    counted, listed = _counted(), _listed()
    over = [
        f"{path}: {found} (allowed {listed.get(path, 0)})"
        for path, found in counted.items()
        if found > listed.get(path, 0)
    ]
    assert not over, "new saved reads:\n" + "\n".join(over) + "\n" + FIX
    stale = lowered(counted, listed)
    assert not stale, f"fewer reads now, in {RATCHET_FILE.name}:\n" + "\n".join(stale)


def lowered(counted: dict[str, int], listed: dict[str, int]) -> list[str]:
    """What to change in the ratchet for each file with fewer reads than it
    allows: the new count, or the line removed once none is left."""
    return [
        f"write {path} {counted[path]}"
        if counted.get(path, 0)
        else f"remove the line {path} {allowed}"
        for path, allowed in listed.items()
        if counted.get(path, 0) < allowed
    ]


def test_a_file_with_fewer_reads_says_how_to_lower_its_line():
    assert lowered({"a.py": 1}, {"a.py": 3, "b.py": 2, "c.py": 1}) == [
        "write a.py 1",
        "remove the line b.py 2",
        "remove the line c.py 1",
    ]


def test_the_ratchet_is_sorted_one_a_line():
    lines = RATCHET_FILE.read_text(encoding="utf-8-sig").splitlines()
    assert lines == sorted(set(lines)), f"keep {RATCHET_FILE.name} sorted"
    assert all(len(line.split()) == 2 and int(line.split()[1]) > 0 for line in lines)


def test_the_guard_counts_a_saved_read():
    assert saved_reads('n = int(entry.get("points") or 0)') == 1
    assert saved_reads('n = float(entry.get("pounds") or 0)') == 1
    assert saved_reads('n = int(tribunal.ledger.get("used") or 0)') == 1
    assert (
        saved_reads('n = int(\n    entry.get(\n        "points"\n    )\n    or 0\n)')
        == 1
    )


def test_the_guard_leaves_a_form_value_and_other_reads_alone():
    assert saved_reads('n = int(values.get("init") or 0)') == 0
    assert saved_reads('n = int(ask.values.get("pounds") or 0)') == 0
    assert saved_reads('n = int(result.get("faith") or 0)') == 0
    assert saved_reads('n = str(entry.get("name") or 0)') == 0
    assert saved_reads('n = int(entry.get("points", 0))') == 0
    assert saved_reads('n = int(entry["points"])') == 0
    assert saved_reads('n = int(entry.get("year") or saga.current_year)') == 0


def test_the_guard_counts_only_the_saved_reads_in_a_file_with_both():
    source = (
        'n = int(values.get("init") or 0)\n'
        'm = int(entry.get("points") or 0)\n'
        'k = int(result.get("faith") or 0)\n'
    )
    assert saved_reads(source) == 1
