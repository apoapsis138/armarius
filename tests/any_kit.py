"""Where `Any` is written, for the guard in `test_import_contracts.py`."""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

from ast_kit import Scope, parsed, walk_scopes

#: Subpackages that never write `Any`.
ANY_FREE = frozenset({"rules", "port", "commands", "style", "gui"})

#: How often each edge or hook module may write `Any`: what Pydantic,
#: dataclasses, asyncio and SQLite hand over, or ask for.
ANY_CAPS: dict[str, int] = {
    "armarius/catalog/fact_reading.py": 7,
    "armarius/catalog/pack_file.py": 1,
    "armarius/catalog/shapes.py": 7,
    "armarius/catalog/sources.py": 12,
    "armarius/records.py": 2,
    "armarius/remote/client.py": 9,
    "armarius/remote/host.py": 2,
    "armarius/remote/protocol.py": 6,
    "armarius/store/boundary.py": 4,
    "armarius/store/repository.py": 3,
    "armarius/store/schema.py": 4,
    "armarius/store/sources.py": 1,
}


_ANY = frozenset({"typing.Any", "typing_extensions.Any"})
_CAST = frozenset({"typing.cast", "typing_extensions.cast"})
_TYPE_VAR = frozenset({"typing.TypeVar", "typing_extensions.TypeVar"})


def _type_positions(node: ast.AST, scope: Scope) -> list[ast.expr]:
    """The parts of `node` read as types, where a quoted one is still a type."""
    match node:
        case ast.arg(annotation=ast.expr() as found):
            return [found]
        case ast.AnnAssign(annotation=found) | ast.TypeAlias(value=found):
            return [found]
        case (
            ast.FunctionDef(returns=ast.expr() as found)
            | ast.AsyncFunctionDef(returns=ast.expr() as found)
        ):
            return [found]
        case ast.TypeVar(bound=ast.expr() as found):
            return [found]
        case ast.ClassDef(bases=bases):
            return bases
        case ast.Call(func=func, args=args, keywords=keywords):
            called = scope.resolve_names(func)
            if called & _CAST:
                return [*args[:1], *(kw.value for kw in keywords if kw.arg == "typ")]
            if called & _TYPE_VAR:
                return [kw.value for kw in keywords if kw.arg == "bound"]
            return []
        case _:
            return []


def _quoted(expr: ast.expr, scope: Scope) -> Iterator[ast.expr]:
    """The quoted types within the type `expr`, parsed. A `Literal`'s values
    and what `Annotated` adds to a type are no types."""
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        try:
            inner = ast.parse(expr.value, mode="eval").body
        except SyntaxError:
            return
        yield inner
        yield from _quoted(inner, scope)
        return
    if isinstance(expr, ast.Subscript):
        names = {name.rsplit(".", 1)[-1] for name in scope.resolve_names(expr.value)}
        if "Literal" in names:
            return
        if "Annotated" in names and isinstance(expr.slice, ast.Tuple):
            yield from _quoted(expr.slice.elts[0], scope)
            return
    for child in ast.iter_child_nodes(expr):
        if isinstance(child, ast.expr):
            yield from _quoted(child, scope)


def _any_uses(tree: ast.Module) -> int:
    """How often `tree` writes `typing.Any`, in code or in a quoted type."""
    total = 0
    for node, scope in walk_scopes(tree):
        # A name being bound to `Any` writes nothing of its own.
        if isinstance(node, ast.Name | ast.Attribute) and isinstance(
            node.ctx, ast.Load
        ):
            total += bool(scope.resolve_names(node) & _ANY)
        for place in _type_positions(node, scope):
            for text in _quoted(place, scope):
                total += sum(
                    bool(scope.resolve_names(each) & _ANY)
                    for each in ast.walk(text)
                    if isinstance(each, ast.Name | ast.Attribute)
                )
    return total


def any_violations(
    root: Path, caps: dict[str, int], skipped: frozenset[str]
) -> list[str]:
    """Live modules that write `Any` more often than they may, and caps that
    allow what may not be."""
    bad = [
        f"{name}: ANY_CAPS may not list a module of {name.split('/')[1]}/ or one "
        "that is gone"
        for name in sorted(caps)
        if name.split("/")[1] in ANY_FREE or not (root.parent / name).is_file()
    ]
    for path in sorted(root.rglob("*.py")):
        name = path.relative_to(root.parent).as_posix()
        if name in skipped:
            continue
        found, allowed = _any_uses(parsed(path)), caps.get(name, 0)
        if name in caps and not found:
            bad.append(f"{name} writes no Any: remove its ANY_CAPS entry")
        elif found < allowed:
            bad.append(
                f"{name} writes Any {found} times: lower its ANY_CAPS entry from "
                f"{allowed}"
            )
        elif found > allowed:
            bad.append(
                f"{name} writes Any {found} times, {allowed} allowed: name the "
                "type (a TypedDict, a Protocol, a union, or object with a check); "
                "only an edge or hook module may be raised in ANY_CAPS"
            )
    return bad
