"""Numeric checks in `armarius/` must reject `bool` (`isinstance(True, int)` is
True in Python).

Scans every non-quarantined module under `armarius/` for `isinstance(..., int)`
(including tuples and `|` unions) without an adjacent `bool` exclusion on the
same expression, steering callers to `is_whole_number`, `check_int`, or
`type(x) is int`.
"""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

from armarius.records import Character, check_int, is_whole_number
from armarius.seats.seat_view import as_seen

REPO = Path(__file__).resolve().parent.parent
ARMARIUS = REPO / "armarius"


def _quarantined() -> frozenset[Path]:
    pyproject = tomllib.loads((REPO / "pyproject.toml").read_text("utf-8"))
    return frozenset(REPO / path for path in pyproject["tool"]["pyright"]["exclude"])


def _mentions_type(node: ast.AST, name: str) -> bool:
    if isinstance(node, ast.Name) and node.id == name:
        return True
    if isinstance(node, ast.Tuple):
        return any(_mentions_type(elt, name) for elt in node.elts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _mentions_type(node.left, name) or _mentions_type(node.right, name)
    return False


def _is_isinstance_of(node: ast.AST, type_name: str) -> ast.expr | None:
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "isinstance"
        and len(node.args) >= 2
        and _mentions_type(node.args[1], type_name)
    ):
        return node.args[0]
    return None


def _is_not_isinstance_bool(node: ast.AST, target_dump: str) -> bool:
    if not (isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not)):
        return False
    target = _is_isinstance_of(node.operand, "bool")
    return target is not None and ast.dump(target) == target_dump


def _is_isinstance_bool(node: ast.AST, target_dump: str) -> bool:
    target = _is_isinstance_of(node, "bool")
    return target is not None and ast.dump(target) == target_dump


def _has_adjacent_bool_exclusion(
    call: ast.Call,
    parents: dict[ast.AST, ast.AST],
) -> bool:
    target_dump = ast.dump(call.args[0])
    parent = parents.get(call)
    # Positive form: `isinstance(x, int) and not isinstance(x, bool)`
    if isinstance(parent, ast.BoolOp) and isinstance(parent.op, ast.And):
        return any(_is_not_isinstance_bool(v, target_dump) for v in parent.values)
    # Negated form: `not isinstance(x, int) or isinstance(x, bool)`
    if isinstance(parent, ast.UnaryOp) and isinstance(parent.op, ast.Not):
        grandparent = parents.get(parent)
        if isinstance(grandparent, ast.BoolOp) and isinstance(grandparent.op, ast.Or):
            return any(_is_isinstance_bool(v, target_dump) for v in grandparent.values)
    return False


def _unguarded_int_checks(source: str, filename: str = "<string>") -> list[int]:
    tree = ast.parse(source, filename=filename)
    parents: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    lines: list[int] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and _is_isinstance_of(node, "int") is not None
            and not _has_adjacent_bool_exclusion(node, parents)
        ):
            lines.append(node.lineno)
    return sorted(lines)


def test_no_unguarded_isinstance_int_in_armarius() -> None:
    quarantined = _quarantined()
    offenders = [
        f"{path.relative_to(REPO).as_posix()}:{lineno}"
        for path in sorted(ARMARIUS.rglob("*.py"))
        if path not in quarantined
        for lineno in _unguarded_int_checks(path.read_text("utf-8"), str(path))
    ]
    assert not offenders, (
        "isinstance(..., int) without an adjacent bool exclusion "
        "(use `is_whole_number`, `check_int`, or `type(x) is int`): "
        + ", ".join(offenders)
    )


def test_guard_catches_past_mistake_and_variants() -> None:
    tuple_check = (
        "def on_value(value: object) -> None:\n"
        "    if isinstance(value, (int, float)):\n"
        "        step(float(value))\n"
    )
    assert _unguarded_int_checks(tuple_check) == [2]
    assert _unguarded_int_checks("isinstance(x, int)") == [1]
    assert _unguarded_int_checks("isinstance(x, int | float)") == [1]
    assert _unguarded_int_checks("isinstance(x, (str, (int, float)))") == [1]
    # Wrong polarity or different target must still be flagged:
    assert _unguarded_int_checks("isinstance(x, int) or isinstance(x, bool)") == [1]
    assert _unguarded_int_checks("isinstance(x, int) and not isinstance(y, bool)") == [
        1
    ]
    # Properly guarded forms pass:
    assert _unguarded_int_checks("isinstance(x, int) and not isinstance(x, bool)") == []
    assert (
        _unguarded_int_checks("not isinstance(x, bool) and isinstance(x, (int, float))")
        == []
    )
    assert _unguarded_int_checks("isinstance(x, bool) or not isinstance(x, int)") == []
    assert _unguarded_int_checks("type(x) is int") == []
    assert _unguarded_int_checks("is_whole_number(x)") == []


def test_is_whole_number_and_check_int_reject_bool() -> None:
    for good in (0, 1, -5, 10**20):
        assert is_whole_number(good) is True
        assert check_int(good, "value") == good
    for bad in (True, False, 1.0, 0.0, "1", None):
        assert is_whole_number(bad) is False
        try:
            check_int(bad, "value")
        except ValueError:
            pass
        else:
            raise AssertionError(f"check_int accepted {bad!r}")


def test_tightened_boundaries_handle_bool_correctly() -> None:
    character = Character(id="grog-1", name="Grog", height=175, weight=72.5, known=True)
    assert character.height == 175
    assert character.weight == 72.5
    for bad in (True, False):
        try:
            Character(id="grog-1", name="Grog", height=bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Character.height accepted {bad!r}")
    seen = as_seen(character, "storyguide", lambda _: True)
    assert seen.known is True
    assert seen.height == 175
