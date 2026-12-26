"""Closed vocabularies in `armarius/` stay strictly typed and single-sourced.

Scans every non-quarantined module under `armarius/` so closed sets declared as
`Literal` or `StrEnum` are derived with `get_args` / `ordered`, tables keyed by
their words are typed with the alias, and validation/error lists never drift by
hand.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Literal

import pytest
from test_import_contracts import QUARANTINED

from armarius.records import choices_text, ordered

REPO = Path(__file__).resolve().parent.parent
PACKAGE = REPO / "armarius"
QUARANTINED_PATHS = frozenset(REPO / path for path in QUARANTINED)
FEWEST_WORDS = 2


def _named(node: ast.expr | None) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _dotted(node: ast.expr | None) -> str | None:
    if isinstance(node, ast.Attribute):
        head = _dotted(node.value)
        return f"{head}.{node.attr}" if head else None
    return node.id if isinstance(node, ast.Name) else None


def _assigned(node: ast.stmt) -> tuple[str, ast.expr | None, ast.expr | None] | None:
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id, node.annotation, node.value
    if (
        isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
    ):
        return node.targets[0].id, None, node.value
    return None


def _strenum_words(node: ast.ClassDef) -> set[str] | None:
    if not any(_named(base) == "StrEnum" for base in node.bases):
        return None
    words: set[str] = set()
    for stmt in node.body:
        if (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
            and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str)
        ):
            words.add(stmt.value.value)
    return words or None


def _alias_words(value: ast.expr | None, known: dict[str, set[str]]) -> set[str] | None:
    if isinstance(value, ast.BinOp) and isinstance(value.op, ast.BitOr):
        left = _alias_words(value.left, known)
        right = _alias_words(value.right, known)
        return left | right if left is not None and right is not None else None
    if isinstance(value, (ast.Name, ast.Attribute)):
        return known.get(_dotted(value) or "")
    if not (
        isinstance(value, ast.Subscript) and _named(value.value) in ("Literal", "Union")
    ):
        return None
    items = value.slice.elts if isinstance(value.slice, ast.Tuple) else [value.slice]
    words: set[str] = set()
    for item in items:
        if isinstance(item, ast.Constant) and isinstance(item.value, str):
            words.add(item.value)
        elif (inner := _alias_words(item, known)) is not None:
            words |= inner
        else:
            return None
    return words


def own_aliases(tree: ast.Module, known: dict[str, set[str]]) -> dict[str, set[str]]:
    found = dict(known)
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            words = _strenum_words(node)
            if words is not None:
                found[node.name] = words
            continue
        assigned = _assigned(node)
        if assigned is None:
            continue
        words = _alias_words(assigned[2], found)
        if words is not None:
            found[assigned[0]] = words
    return found


def _module(path: Path) -> str:
    parts = path.relative_to(REPO).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _imported(node: ast.ImportFrom, module: str, is_package: bool) -> str:
    if not node.level:
        return node.module or ""
    base = module.split(".") if is_package else module.split(".")[:-1]
    base = base[: len(base) - (node.level - 1)]
    return ".".join([*base, *([node.module] if node.module else [])])


def _top_imports(tree: ast.Module) -> list[ast.ImportFrom]:
    found: list[ast.ImportFrom] = []
    for node in tree.body:
        found += [
            n
            for n in (node.body if isinstance(node, ast.If) else [node])
            if isinstance(n, ast.ImportFrom)
        ]
    return found


def _package() -> dict[Path, ast.Module]:
    return {
        path: ast.parse(path.read_text(encoding="utf-8"))
        for path in sorted(PACKAGE.rglob("*.py"))
        if path not in QUARANTINED_PATHS
    }


def package_aliases(trees: dict[Path, ast.Module]) -> dict[Path, dict[str, set[str]]]:
    defined: dict[str, dict[str, set[str]]] = {_module(p): {} for p in trees}
    imports: dict[Path, dict[str, set[str]]] = {p: {} for p in trees}
    changed = True
    while changed:
        changed = False
        for path, tree in trees.items():
            module = _module(path)
            seen = imports[path]
            for node in _top_imports(tree):
                source = defined.get(_imported(node, module, path.stem == "__init__"))
                for name in node.names:
                    words = (source or {}).get(name.name)
                    used = name.asname or name.name
                    if words is not None and used not in seen:
                        seen[used] = words
                        changed = True
            own = own_aliases(tree, seen)
            if own != defined[module]:
                defined[module] = own
                changed = True
    return imports


def aliases_in_reach(
    trees: dict[Path, ast.Module],
) -> dict[Path, dict[str, set[str]]]:
    imported = package_aliases(trees)
    defined = {
        _module(path): own_aliases(tree, imported[path]) for path, tree in trees.items()
    }
    reach: dict[Path, dict[str, set[str]]] = {}
    for path, tree in trees.items():
        module = _module(path)
        known = dict(defined[module])
        for node in _top_imports(tree):
            source = _imported(node, module, path.stem == "__init__")
            for name in node.names:
                inside = defined.get(f"{source}.{name.name}", {})
                used = name.asname or name.name
                known |= {f"{used}.{alias}": words for alias, words in inside.items()}
        reach[path] = known
    return reach


def _every_alias(
    trees: dict[Path, ast.Module], imported: dict[Path, dict[str, set[str]]]
) -> dict[str, set[str]]:
    return {
        f"{_module(path).removeprefix('armarius.')}.{name}": words
        for path, tree in trees.items()
        for name, words in own_aliases(tree, imported[path]).items()
    }


def _written_keys(value: ast.expr | None) -> set[str] | None:
    if not isinstance(value, ast.Dict):
        return None
    words = {
        k.value
        for k in value.keys
        if isinstance(k, ast.Constant) and isinstance(k.value, str)
    }
    return (
        words if len(words) >= FEWEST_WORDS and len(words) == len(value.keys) else None
    )


def _key_annotation(annotation: ast.expr | None) -> ast.expr | None:
    while isinstance(annotation, ast.Subscript) and _named(annotation.value) in (
        "Final",
        "ClassVar",
        "Annotated",
    ):
        inner = annotation.slice
        annotation = inner.elts[0] if isinstance(inner, ast.Tuple) else inner
    if (
        isinstance(annotation, ast.Subscript)
        and _named(annotation.value) in ("dict", "Mapping", "MappingProxyType")
        and isinstance(annotation.slice, ast.Tuple)
        and len(annotation.slice.elts) == 2
    ):
        return annotation.slice.elts[0]
    return None


def untyped_tables(
    source: str,
    aliases: dict[str, set[str]],
    *,
    sets: dict[str, set[str]] | None = None,
) -> list[tuple[int, str]]:
    tree = ast.parse(source)
    known = own_aliases(tree, aliases)
    every = (sets or {}) | known
    found: list[tuple[int, str]] = []
    for node in tree.body:
        assigned = _assigned(node)
        if assigned is None:
            continue
        name, annotation, value = assigned
        keys = _written_keys(value)
        if keys is None:
            continue
        holders = sorted(
            (len(words), alias) for alias, words in every.items() if keys <= words
        )
        if not holders:
            continue
        key_type = _alias_words(_key_annotation(annotation), known)
        if key_type is not None and keys <= key_type:
            continue
        found.append(
            (
                node.lineno,
                f"{name} is keyed by {holders[0][1]}'s words; type its keys with {holders[0][1]}",
            )
        )
    return found


def test_ordered_and_choices_text_enforce_single_source() -> None:
    Kind = Literal["alpha", "beta", "gamma"]
    assert ordered(Kind, ("gamma", "alpha", "beta")) == ("gamma", "alpha", "beta")
    with pytest.raises(ValueError, match="does not match"):
        ordered(Kind, ("alpha", "beta"))
    with pytest.raises(ValueError, match="does not match"):
        ordered(Kind, ("alpha", "alpha", "beta"))
    assert choices_text(Literal["only"]) == "'only'"
    assert choices_text(Literal["simple", "stress"]) == "'simple' or 'stress'"
    assert choices_text(Kind) == "'alpha', 'beta' or 'gamma'"


def test_every_table_keyed_by_a_closed_set_is_typed_by_it() -> None:
    trees = _package()
    sets = _every_alias(trees, package_aliases(trees))
    reach = aliases_in_reach(trees)
    found = [
        f"{path.relative_to(REPO).as_posix()}:{line}: {why}"
        for path in trees
        for line, why in untyped_tables(
            path.read_text(encoding="utf-8"), reach[path], sets=sets
        )
    ]
    assert not found, "\n".join(found)
