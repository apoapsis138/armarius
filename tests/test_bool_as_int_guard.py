"""Numeric checks in `armarius/` must reject `bool` (`isinstance(True, int)` is
True in Python).

Scans every non-quarantined module under `armarius/` for `isinstance(..., int)`
(including tuples, `|` unions, `Union[...]`, and simple type-alias bindings)
and `match`/`case int():` patterns without a `bool` exclusion or explicit
`bool` opt-in, steering callers to `is_whole_number`, `check_int`, or
`type(x) is int`.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from test_import_contracts import QUARANTINED

from armarius.records import check_int, is_whole_number

REPO = Path(__file__).resolve().parent.parent
ARMARIUS = REPO / "armarius"


def _type_aliases(tree: ast.AST) -> dict[str, ast.expr]:
    aliases: dict[str, ast.expr] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name):
                aliases[target.id] = node.value
        elif (
            isinstance(node, ast.AnnAssign)
            and node.value is not None
            and isinstance(node.target, ast.Name)
        ):
            aliases[node.target.id] = node.value
    return aliases


def _is_union_subscript(node: ast.Subscript) -> bool:
    if isinstance(node.value, ast.Name) and node.value.id == "Union":
        return True
    return isinstance(node.value, ast.Attribute) and node.value.attr == "Union"


def _mentions_type(
    node: ast.AST,
    name: str,
    aliases: dict[str, ast.expr],
    seen: frozenset[str] = frozenset(),
) -> bool:
    if isinstance(node, ast.Name):
        if node.id == name:
            return True
        if node.id in aliases and node.id not in seen:
            return _mentions_type(aliases[node.id], name, aliases, seen | {node.id})
        return False
    if isinstance(node, ast.Tuple):
        return any(_mentions_type(elt, name, aliases, seen) for elt in node.elts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _mentions_type(node.left, name, aliases, seen) or _mentions_type(
            node.right, name, aliases, seen
        )
    if isinstance(node, ast.Subscript) and _is_union_subscript(node):
        return _mentions_type(node.slice, name, aliases, seen)
    return False


def _is_isinstance_of(
    node: ast.AST,
    type_name: str,
    aliases: dict[str, ast.expr],
) -> ast.expr | None:
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "isinstance"
        and len(node.args) >= 2
        and _mentions_type(node.args[1], type_name, aliases)
    ):
        return node.args[0]
    return None


def _is_not_isinstance_bool(
    node: ast.AST,
    target_dump: str,
    aliases: dict[str, ast.expr],
) -> bool:
    if not (isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not)):
        return False
    target = _is_isinstance_of(node.operand, "bool", aliases)
    return target is not None and ast.dump(target) == target_dump


def _is_isinstance_bool(
    node: ast.AST,
    target_dump: str,
    aliases: dict[str, ast.expr],
) -> bool:
    target = _is_isinstance_of(node, "bool", aliases)
    return target is not None and ast.dump(target) == target_dump


def _has_adjacent_bool_exclusion(
    call: ast.Call,
    parents: dict[ast.AST, ast.AST],
    aliases: dict[str, ast.expr],
) -> bool:
    # Explicit `bool` in the same type list (e.g. `bool | int | str`) opts in.
    if _mentions_type(call.args[1], "bool", aliases):
        return True
    target_dump = ast.dump(call.args[0])
    parent = parents.get(call)
    # Positive form: `isinstance(x, int) and not isinstance(x, bool)`
    if isinstance(parent, ast.BoolOp) and isinstance(parent.op, ast.And):
        return any(
            _is_not_isinstance_bool(v, target_dump, aliases) for v in parent.values
        )
    # Negated form: `not isinstance(x, int) or isinstance(x, bool)`
    if isinstance(parent, ast.UnaryOp) and isinstance(parent.op, ast.Not):
        grandparent = parents.get(parent)
        if isinstance(grandparent, ast.BoolOp) and isinstance(grandparent.op, ast.Or):
            return any(
                _is_isinstance_bool(v, target_dump, aliases) for v in grandparent.values
            )
    return False


def _match_class_is(pattern: ast.AST, name: str) -> bool:
    return (
        isinstance(pattern, ast.MatchClass)
        and isinstance(pattern.cls, ast.Name)
        and pattern.cls.id == name
    )


def _pattern_int_targets(
    pattern: ast.AST,
    subject: ast.expr,
    *,
    top_level: bool = True,
    bound_name: str | None = None,
    skip_top_level: bool = False,
) -> list[tuple[int, str | None]]:
    """`(lineno, target_dump)` for each `int()` pattern not paired with `bool()`.

    `target_dump` is None when a nested `int()` is unbound and therefore cannot
    be excluded by a guard.
    """
    if isinstance(pattern, ast.MatchOr):
        if any(_match_class_is(alt, "bool") for alt in pattern.patterns):
            return []
        out: list[tuple[int, str | None]] = []
        for alt in pattern.patterns:
            out.extend(
                _pattern_int_targets(
                    alt,
                    subject,
                    top_level=top_level,
                    bound_name=bound_name,
                    skip_top_level=skip_top_level,
                )
            )
        return out
    if isinstance(pattern, ast.MatchAs):
        if pattern.pattern is None:
            return []
        return _pattern_int_targets(
            pattern.pattern,
            subject,
            top_level=top_level,
            bound_name=pattern.name or bound_name,
            skip_top_level=skip_top_level,
        )
    if _match_class_is(pattern, "int"):
        if top_level and skip_top_level:
            return []
        if bound_name is not None:
            target: str | None = ast.dump(ast.Name(id=bound_name, ctx=ast.Load()))
        elif top_level:
            target = ast.dump(subject)
        else:
            target = None
        return [(pattern.lineno, target)]
    out = []
    for child in ast.iter_child_nodes(pattern):
        out.extend(
            _pattern_int_targets(
                child,
                subject,
                top_level=False,
                bound_name=None,
                skip_top_level=skip_top_level,
            )
        )
    return out


def _positive_bool_targets(
    node: ast.AST,
    aliases: dict[str, ast.expr],
) -> set[str]:
    """Targets that are `bool` when `node` evaluates true (for `not (... or ...)`)."""
    if (target := _is_isinstance_of(node, "bool", aliases)) is not None:
        return {ast.dump(target)}
    if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
        out: set[str] = set()
        for value in node.values:
            out.update(_positive_bool_targets(value, aliases))
        return out
    return set()


def _excluded_bool_targets(
    guard: ast.expr | None,
    aliases: dict[str, ast.expr],
) -> set[str]:
    """Targets guaranteed not to be `bool` when `guard` evaluates true."""
    if guard is None:
        return set()
    if isinstance(guard, ast.BoolOp) and isinstance(guard.op, ast.And):
        out: set[str] = set()
        for value in guard.values:
            out.update(_excluded_bool_targets(value, aliases))
        return out
    if isinstance(guard, ast.UnaryOp) and isinstance(guard.op, ast.Not):
        return _positive_bool_targets(guard.operand, aliases)
    if (
        isinstance(guard, ast.Call)
        and isinstance(guard.func, ast.Name)
        and guard.func.id == "is_whole_number"
        and len(guard.args) == 1
    ):
        return {ast.dump(guard.args[0])}
    return set()


def _unguarded_match_int_checks(
    tree: ast.AST,
    aliases: dict[str, ast.expr],
) -> list[int]:
    lines: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Match):
            continue
        bool_caught = False
        for case in node.cases:
            if case.guard is None and _match_class_is(case.pattern, "bool"):
                bool_caught = True
                continue
            targets = _pattern_int_targets(
                case.pattern, node.subject, skip_top_level=bool_caught
            )
            if not targets:
                continue
            excluded = _excluded_bool_targets(case.guard, aliases)
            for lineno, target in targets:
                if target is None or target not in excluded:
                    lines.append(lineno)
    return lines


def _unguarded_int_checks(source: str, filename: str = "<string>") -> list[int]:
    tree = ast.parse(source, filename=filename)
    aliases = _type_aliases(tree)
    parents: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    lines: list[int] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and _is_isinstance_of(node, "int", aliases) is not None
            and not _has_adjacent_bool_exclusion(node, parents, aliases)
        ):
            lines.append(node.lineno)
    lines.extend(_unguarded_match_int_checks(tree, aliases))
    return sorted(set(lines))


def test_no_unguarded_isinstance_int_in_armarius() -> None:
    quarantined = frozenset(REPO / path for path in QUARANTINED)
    offenders = [
        f"{path.relative_to(REPO).as_posix()}:{lineno}"
        for path in sorted(ARMARIUS.rglob("*.py"))
        if path not in quarantined
        for lineno in _unguarded_int_checks(path.read_text("utf-8"), str(path))
    ]
    assert not offenders, (
        "int check without a bool exclusion "
        "(use `is_whole_number`, `check_int`, or `type(x) is int`): "
        + ", ".join(offenders)
    )


def test_guard_catches_past_mistake_and_variants() -> None:
    past_match_mistake = (
        "def _levels(saved: object):\n"
        "    match saved:\n"
        "        case [None | int() as low, None | int() as high]:\n"
        "            return low, high\n"
    )
    assert _unguarded_int_checks(past_match_mistake) == [3]
    # Guarded `match` passes:
    guarded_match = (
        "def _levels(saved: object):\n"
        "    match saved:\n"
        "        case [None | int() as low, None | int() as high] if not (\n"
        "            isinstance(low, bool) or isinstance(high, bool)\n"
        "        ):\n"
        "            return low, high\n"
    )
    assert _unguarded_int_checks(guarded_match) == []
    # Earlier unguarded `case bool():` clears top-level `case int():`,
    # but nested `int()` in a later sequence case is still flagged:
    bool_first_match = (
        "match x:\n    case bool():\n        pass\n    case int():\n        pass\n"
    )
    assert _unguarded_int_checks(bool_first_match) == []
    nested_after_bool = (
        "match s:\n"
        "    case bool():\n"
        "        pass\n"
        "    case [None | int() as a, None | int() as b]:\n"
        "        pass\n"
    )
    assert _unguarded_int_checks(nested_after_bool) == [4]
    # Half-guarded or wrong-polarity `match` guards are flagged:
    half_guarded = (
        "match s:\n"
        "    case [int() as a, int() as b] if not isinstance(a, bool):\n"
        "        pass\n"
    )
    assert _unguarded_int_checks(half_guarded) == [2]
    wrong_polarity_match = (
        "match s:\n    case int() if isinstance(s, bool):\n        pass\n"
    )
    assert _unguarded_int_checks(wrong_polarity_match) == [2]
    # `isinstance` variants caught:
    assert _unguarded_int_checks("isinstance(x, int)") == [1]
    assert _unguarded_int_checks("isinstance(x, (int, float))") == [1]
    assert _unguarded_int_checks("isinstance(x, int | float)") == [1]
    assert _unguarded_int_checks("isinstance(x, typing.Union[int, float])") == [1]
    assert _unguarded_int_checks("NUM = (int, float)\nisinstance(x, NUM)") == [2]
    # Wrong polarity or different target must still be flagged:
    assert _unguarded_int_checks("isinstance(x, int) or isinstance(x, bool)") == [1]
    assert _unguarded_int_checks("isinstance(x, int) and not isinstance(y, bool)") == [
        1
    ]
    # Properly guarded forms and explicit `bool` opt-in pass:
    assert _unguarded_int_checks("isinstance(x, int) and not isinstance(x, bool)") == []
    assert (
        _unguarded_int_checks("not isinstance(x, bool) and isinstance(x, (int, float))")
        == []
    )
    assert _unguarded_int_checks("isinstance(x, bool) or not isinstance(x, int)") == []
    assert _unguarded_int_checks("isinstance(x, bool | str | int | float)") == []
    assert _unguarded_int_checks("type(x) is int") == []
    assert _unguarded_int_checks("is_whole_number(x)") == []


def test_is_whole_number_and_check_int_reject_bool() -> None:
    for good in (0, 1, -5, 10**20):
        assert is_whole_number(good) is True
        assert check_int(good, "value") == good
    for bad in (True, False, 1.0, 0.0, "1", None):
        assert is_whole_number(bad) is False
        with pytest.raises(ValueError, match="must be an integer"):
            check_int(bad, "value")
