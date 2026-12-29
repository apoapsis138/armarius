"""Where `Any` is written, for the guard in `test_import_contracts.py`."""

from __future__ import annotations

import ast
from pathlib import Path

from ast_kit import parsed

#: Subpackages that never write `Any`.
ANY_FREE = frozenset({"rules", "port", "commands", "style", "gui"})

#: How often each edge or hook module may write `Any`: what Pydantic,
#: dataclasses, asyncio and SQLite hand over, or ask for.
ANY_CAPS: dict[str, int] = {
    "armarius/catalog/conditions.py": 6,
    "armarius/catalog/pack_file.py": 1,
    "armarius/catalog/shapes.py": 7,
    "armarius/catalog/sources.py": 12,
    "armarius/records.py": 2,
    "armarius/remote/client.py": 9,
    "armarius/remote/host.py": 2,
    "armarius/remote/protocol.py": 6,
    "armarius/store/boundary.py": 4,
    "armarius/store/repository.py": 3,
    "armarius/store/schema.py": 7,
    "armarius/store/sources.py": 1,
}


def _any_uses(tree: ast.Module) -> int:
    """How often `tree` writes `Any`, in code or in a quoted type."""
    names = {"Any"} | {
        alias.asname
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "typing"
        for alias in node.names
        if alias.name == "Any" and alias.asname
    }

    def uses(node: ast.AST) -> int:
        return sum(
            (isinstance(each, ast.Name) and each.id in names)
            or (isinstance(each, ast.Attribute) and each.attr == "Any")
            for each in ast.walk(node)
        )

    types: list[ast.expr | None] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.arg | ast.AnnAssign):
            types.append(node.annotation)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            types.append(node.returns)
        elif isinstance(node, ast.TypeAlias):
            types.append(node.value)
        elif isinstance(node, ast.Call) and ast.unparse(node.func).endswith("cast"):
            types.extend(node.args[:1])
    quoted = {
        id(each): each.value
        for found in types
        if found is not None
        for each in ast.walk(found)
        if isinstance(each, ast.Constant) and isinstance(each.value, str)
    }
    total = uses(tree)
    for text in quoted.values():
        try:
            total += uses(ast.parse(text, mode="eval"))
        except SyntaxError:
            continue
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
        if found > allowed:
            bad.append(
                f"{name} writes Any {found} times, {allowed} allowed: name the "
                "type (a TypedDict, a Protocol, a union, or object with a check); "
                "only an edge or hook module may be raised in ANY_CAPS"
            )
    return bad
