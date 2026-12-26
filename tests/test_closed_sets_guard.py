"""Closed vocabularies in `armarius/` stay strictly typed and single-sourced.

Scans every non-quarantined module under `armarius/`:
- Closed sets declared as `Literal`, `type X = Literal[...]`, or `StrEnum` are
  derived via `get_args` / `ordered`, never re-typed as `tuple[str, ...]` or
  sliced/indexed by a fixed position.
- Tables keyed by a closed set's words (bare dicts, `MappingProxyType`,
  `dict.fromkeys`, `zip`, comprehensions) are typed by that alias.
- Validation checks and error messages derive their allowed words from the
  alias (`get_args` / `choices_text`) instead of listing them by hand.
"""

from __future__ import annotations

import ast
from enum import StrEnum
from pathlib import Path
from typing import Literal

import pytest
from test_import_contracts import QUARANTINED

from armarius.records import choices_text, ordered

REPO = Path(__file__).resolve().parent.parent
PACKAGE = REPO / "armarius"
QUARANTINED_PATHS = frozenset(REPO / path for path in QUARANTINED)

#: A list or table of one word is no set.
FEWEST_WORDS = 2
REASONS = ("a pack or the user can add words", "display only")
SUBSET = "a subset of "

#: Saved-record fixed word lists that stay plain text, by name and reason.
EXEMPT: dict[str, str] = {}
#: Tables keyed by a closed set's words that stay plain text, by `<module>.<NAME>`.
TABLE_EXEMPT: dict[str, str] = {}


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
    """A module-level assignment, annotated assignment, or `type` alias."""
    if isinstance(node, ast.TypeAlias):
        return node.name.id, None, node.value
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


def _class_kind_tags(tree: ast.Module) -> set[str]:
    """Discriminated-union `kind` string tags declared on classes in `tree`."""
    tags: set[str] = set()
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        for stmt in node.body:
            if (
                isinstance(stmt, ast.AnnAssign)
                and isinstance(stmt.target, ast.Name)
                and stmt.target.id == "kind"
                and isinstance(stmt.value, ast.Constant)
                and isinstance(stmt.value.value, str)
            ):
                tags.add(stmt.value.value)
    return tags if len(tags) >= FEWEST_WORDS else set()


def _every_alias(
    trees: dict[Path, ast.Module], imported: dict[Path, dict[str, set[str]]]
) -> dict[str, set[str]]:
    found = {
        f"{_module(path).removeprefix('armarius.')}.{name}": words
        for path, tree in trees.items()
        for name, words in own_aliases(tree, imported[path]).items()
        if name not in imported[path]
    }
    for path, tree in trees.items():
        if tags := _class_kind_tags(tree):
            found[f"{_module(path).removeprefix('armarius.')}.kind"] = tags
    return found


def _written_words(value: ast.expr | None) -> list[str] | None:
    if (
        isinstance(value, ast.Call)
        and _named(value.func) in ("tuple", "frozenset", "set")
        and len(value.args) == 1
        and not value.keywords
    ):
        value = value.args[0]
    if not isinstance(value, (ast.Tuple, ast.Set, ast.List)) or not value.elts:
        return None
    words = [
        e.value
        for e in value.elts
        if isinstance(e, ast.Constant) and isinstance(e.value, str)
    ]
    return words if len(words) == len(value.elts) else None


def _list_words(tree: ast.Module, known: dict[str, set[str]]) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for node in tree.body:
        assigned = _assigned(node)
        if assigned is None:
            continue
        name, value = assigned[0], assigned[2]
        if isinstance(value, ast.Call) and _named(value.func) in ("tuple", "frozenset"):
            value = value.args[0] if value.args else value
        if isinstance(value, ast.Call) and _named(value.func) == "get_args":
            words = _alias_words(value.args[0], known) if value.args else None
        elif (
            isinstance(value, ast.Call)
            and _named(value.func) == "ordered"
            and value.args
        ):
            words = _alias_words(value.args[0], known)
        else:
            listed = _written_words(value)
            words = set(listed) if listed is not None else None
        if words is not None:
            found[name] = words
    return found


def module_lists(
    trees: dict[Path, ast.Module], aliases: dict[Path, dict[str, set[str]]]
) -> dict[Path, dict[str, set[str]]]:
    own = {_module(p): _list_words(t, aliases.get(p, {})) for p, t in trees.items()}
    found = {_module(path): dict(own[_module(path)]) for path in trees}
    changed = True
    while changed:
        changed = False
        for path, tree in trees.items():
            module = _module(path)
            for node in _top_imports(tree):
                source = _imported(node, module, path.stem == "__init__")
                there = found.get(source, {})
                for name in node.names:
                    used = name.asname or name.name
                    if name.name in there and used not in found[module]:
                        found[module][used] = there[name.name]
                        changed = True
    return {path: found[_module(path)] for path in trees}


def _closed_tuples(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in tree.body:
        assigned = _assigned(node)
        if assigned is None:
            continue
        target, _, value = assigned
        if isinstance(value, ast.Call) and _named(value.func) in (
            "tuple",
            "frozenset",
            "set",
        ):
            value = value.args[0] if value.args else value
        if isinstance(value, ast.Call) and _named(value.func) in (
            "get_args",
            "ordered",
        ):
            names.add(target)
    return names


def _own_names(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in tree.body:
        assigned = _assigned(node)
        if assigned is not None:
            names.add(assigned[0])
    return names


def _unwrap_annotation(annotation: ast.expr | None) -> ast.expr | None:
    while isinstance(annotation, ast.Subscript) and _named(annotation.value) in (
        "Final",
        "ClassVar",
        "Annotated",
    ):
        inner = annotation.slice
        annotation = inner.elts[0] if isinstance(inner, ast.Tuple) else inner
    return annotation


def _element_alias(annotation: ast.expr | None) -> str | None:
    annotation = _unwrap_annotation(annotation)
    if not isinstance(annotation, ast.Subscript):
        return None
    container = _named(annotation.value)
    inner = annotation.slice
    if container == "tuple" and isinstance(inner, ast.Tuple) and len(inner.elts) == 2:
        return _named(inner.elts[0])
    if container in ("frozenset", "set"):
        return _named(inner)
    return None


def _whole_number(node: ast.expr | None) -> bool:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        node = node.operand
    return isinstance(node, ast.Constant) and type(node.value) is int


def _fixed_place(index: ast.expr) -> bool:
    if isinstance(index, ast.Slice):
        bounds = [b for b in (index.lower, index.upper) if b is not None]
        return bool(bounds) and all(_whole_number(b) for b in bounds)
    return _whole_number(index)


def _picked_from(value: ast.expr, closed: set[str]) -> bool:
    if isinstance(value, ast.Subscript):
        return _named(value.value) in closed
    if not (
        isinstance(value, ast.Call)
        and _named(value.func) in ("tuple", "frozenset", "set")
        and len(value.args) == 1
        and isinstance(value.args[0], ast.GeneratorExp)
    ):
        return False
    picked = value.args[0]
    loop = picked.generators[0]
    return (
        len(picked.generators) == 1
        and _named(loop.iter) in closed
        and isinstance(picked.elt, ast.Name)
        and isinstance(loop.target, ast.Name)
        and picked.elt.id == loop.target.id
    )


def misuses(
    source: str, closed: set[str], words: list[set[str]]
) -> list[tuple[int, str]]:
    """Where `source` slices/indexes a closed tuple by fixed place, or types a
    collection of a closed set's words as plain `str`."""
    found: list[tuple[int, str]] = []
    tree = ast.parse(source)
    closed = (closed - _own_names(tree)) | _closed_tuples(tree)
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Subscript)
            and _named(node.value) in closed
            and _fixed_place(node.slice)
        ):
            found.append(
                (
                    node.lineno,
                    f"{_named(node.value)} taken by fixed place; name its words instead",
                )
            )
    for node in tree.body:
        assigned = _assigned(node)
        if assigned is None or assigned[2] is None:
            continue
        name, annotation, value = assigned
        if _element_alias(annotation) != "str":
            continue
        from_closed = _picked_from(value, closed)
        written = _written_words(value)
        of_a_set = bool(written) and any(set(written) <= w for w in words)
        if from_closed or of_a_set:
            found.append(
                (
                    node.lineno,
                    f"{name} is typed with plain str; use its closed-set alias",
                )
            )
    return found


def unclosed(
    source: str,
    aliases: dict[str, set[str]],
    exempt: dict[str, str] | None = None,
    *,
    saved: bool = False,
) -> list[tuple[int, str]]:
    """Module-level word lists that duplicate an alias by hand instead of
    deriving with `get_args` / `ordered`, plus fixed word lists in `records.py`."""
    tree = ast.parse(source)
    known = own_aliases(tree, aliases)
    found: list[tuple[int, str]] = []
    for node in tree.body:
        assigned = _assigned(node)
        if assigned is None:
            continue
        name, annotation, value = assigned
        words = _written_words(value)
        if words is None:
            continue
        alias = _element_alias(annotation)
        if alias in known and set(words) == known[alias]:
            found.append(
                (
                    node.lineno,
                    f"{name} lists {alias}'s words by hand; derive with get_args({alias}) or ordered({alias}, ...)",
                )
            )
        elif saved and len(words) >= FEWEST_WORDS and name not in (exempt or {}):
            found.append(
                (
                    node.lineno,
                    f"{name} is a fixed word list in records; declare a Literal/StrEnum and derive with get_args",
                )
            )
    return found


def _collection_words(
    over: ast.expr, known: dict[str, set[str]], lists: dict[str, set[str]]
) -> set[str] | None:
    if isinstance(over, ast.Call) and _named(over.func) == "get_args":
        return _alias_words(over.args[0], known) if over.args else None
    return lists.get(_dotted(over) or "")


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


def _key_words(
    value: ast.expr | None, known: dict[str, set[str]], lists: dict[str, set[str]]
) -> set[str] | None:
    if isinstance(value, ast.DictComp):
        loop = value.generators[0]
        if not (
            len(value.generators) == 1
            and isinstance(value.key, ast.Name)
            and isinstance(loop.target, ast.Name)
            and value.key.id == loop.target.id
        ):
            return None
        return _collection_words(loop.iter, known, lists)
    if not isinstance(value, ast.Call):
        return _written_keys(value)
    called = _dotted(value.func)
    if called == "dict.fromkeys" and value.args:
        return _collection_words(value.args[0], known, lists)
    if called not in ("dict", "MappingProxyType", "types.MappingProxyType"):
        return None
    if value.args and not value.keywords and len(value.args) == 1:
        only = value.args[0]
        if isinstance(only, ast.Call) and _named(only.func) == "zip" and only.args:
            return _collection_words(only.args[0], known, lists)
        return _key_words(only, known, lists)
    if called == "dict" and not value.args:
        named = {k.arg for k in value.keywords if k.arg is not None}
        return (
            named
            if len(named) >= FEWEST_WORDS and len(named) == len(value.keywords)
            else None
        )
    return None


def _key_annotation(annotation: ast.expr | None) -> ast.expr | None:
    annotation = _unwrap_annotation(annotation)
    if (
        isinstance(annotation, ast.Subscript)
        and _named(annotation.value) in ("dict", "Mapping", "MappingProxyType")
        and isinstance(annotation.slice, ast.Tuple)
        and len(annotation.slice.elts) == 2
    ):
        return annotation.slice.elts[0]
    return None


def _matching_alias(
    keys: set[str], every: dict[str, set[str]]
) -> tuple[str, bool] | None:
    """Best-matching alias for `keys`, plus whether `keys` drifted outside it."""
    subsets = sorted(
        (len(words), alias) for alias, words in every.items() if keys <= words
    )
    if subsets:
        return subsets[0][1], False
    drifted = sorted(
        (-len(keys & words), len(words), alias)
        for alias, words in every.items()
        if len(keys & words) >= FEWEST_WORDS
        and len(keys & words) * 2 >= len(keys)
        and len(keys & words) * 2 >= len(words)
    )
    if drifted:
        return drifted[0][2], True
    return None


def untyped_tables(
    source: str,
    aliases: dict[str, set[str]],
    lists: dict[str, set[str]] | None = None,
    exempt: dict[str, str] | None = None,
    *,
    sets: dict[str, set[str]] | None = None,
) -> list[tuple[int, str]]:
    """Module-level tables keyed by a closed set's words without typing keys by
    that alias (including drifted tables that share a majority of its words)."""
    tree = ast.parse(source)
    known = own_aliases(tree, aliases)
    every = (sets or {}) | known
    found: list[tuple[int, str]] = []
    for node in tree.body:
        assigned = _assigned(node)
        if assigned is None or assigned[0] in (exempt or {}):
            continue
        name, annotation, value = assigned
        keys = _key_words(value, known, lists or {})
        if keys is None:
            continue
        matched = _matching_alias(keys, every)
        if matched is None:
            continue
        alias, drifted = matched
        key_type = _alias_words(_key_annotation(annotation), known)
        if not drifted and key_type is not None and keys <= key_type:
            continue
        if drifted:
            found.append(
                (
                    node.lineno,
                    f"{name} looks drifted from {alias}; type its keys with {alias}",
                )
            )
        else:
            found.append(
                (
                    node.lineno,
                    f"{name} is keyed by {alias}'s words; type its keys with {alias}",
                )
            )
    return found


def _quoted_words_in(text: str, words: set[str]) -> list[str]:
    return [w for w in words if f"'{w}'" in text or f'"{w}"' in text]


def hand_kept_error_lists(
    source: str, sets: dict[str, set[str]]
) -> list[tuple[int, str]]:
    """String error lists and inline `in (...)` checks that repeat a closed
    set's words by hand instead of deriving them with `get_args` / `choices_text`."""
    tree = ast.parse(source)
    found: list[tuple[int, str]] = []
    seen_lines: set[int] = set()
    aliases = sorted(
        ((len(w), name, w) for name, w in sets.items() if len(w) >= FEWEST_WORDS)
    )
    for node in ast.walk(tree):
        if isinstance(node, ast.Raise) and node.exc is not None:
            for sub in ast.walk(node.exc):
                if (
                    isinstance(sub, ast.Constant)
                    and isinstance(sub.value, str)
                    and sub.lineno not in seen_lines
                ):
                    for size, alias, words in aliases:
                        quoted = _quoted_words_in(sub.value, words)
                        if (size == FEWEST_WORDS and len(quoted) == size) or len(
                            quoted
                        ) >= 3:
                            seen_lines.add(sub.lineno)
                            found.append(
                                (
                                    sub.lineno,
                                    f"error message lists {alias}'s words by hand; derive with choices_text({alias})",
                                )
                            )
                            break
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and node.lineno not in seen_lines
            and "CREATE TABLE" not in node.value
            and "ALTER TABLE" not in node.value
            and (" or " in node.value or ", " in node.value)
        ):
            for _, alias, words in aliases:
                if len(_quoted_words_in(node.value, words)) >= 3:
                    seen_lines.add(node.lineno)
                    found.append(
                        (
                            node.lineno,
                            f"string lists {alias}'s words by hand; derive with choices_text({alias}) or get_args({alias})",
                        )
                    )
                    break
        elif isinstance(node, ast.Compare):
            for op, comp in zip(node.ops, node.comparators, strict=True):
                if not isinstance(op, (ast.In, ast.NotIn)):
                    continue
                written = _written_words(comp)
                if written is None or len(written) < FEWEST_WORDS:
                    continue
                word_set = set(written)
                for _, alias, words in aliases:
                    if word_set == words:
                        found.append(
                            (
                                comp.lineno,
                                f"membership check repeats {alias}'s words by hand; use get_args({alias})",
                            )
                        )
                        break
    return sorted(found)


def _table_exempt(path: Path) -> dict[str, str]:
    module = _module(path).removeprefix("armarius.")
    return {
        key.removeprefix(f"{module}."): reason
        for key, reason in TABLE_EXEMPT.items()
        if key.rsplit(".", 1)[0] == module
    }


def test_ordered_and_choices_text_enforce_single_source() -> None:
    Kind = Literal["alpha", "beta", "gamma"]
    Left = Literal["alpha", "beta"]
    Right = Literal["beta", "gamma"]
    Overlap = Left | Right
    type Aliased = Literal["east", "west"]

    class Color(StrEnum):
        RED = "red"
        BLUE = "blue"

    assert ordered(Kind, ("gamma", "alpha", "beta")) == ("gamma", "alpha", "beta")
    assert ordered(Overlap, ("gamma", "alpha", "beta")) == ("gamma", "alpha", "beta")
    assert ordered(Color, ("blue", "red")) == ("blue", "red")
    assert ordered(Aliased, ("west", "east")) == ("west", "east")
    with pytest.raises(ValueError, match="does not match"):
        ordered(Kind, ("alpha", "beta"))
    with pytest.raises(ValueError, match="does not match"):
        ordered(Kind, ("alpha", "alpha", "beta"))
    assert choices_text(Literal["only"]) == "'only'"
    assert choices_text(Literal["simple", "stress"]) == "'simple' or 'stress'"
    assert choices_text(Kind) == "'alpha', 'beta' or 'gamma'"
    assert choices_text(Overlap) == "'alpha', 'beta' or 'gamma'"
    assert choices_text(Color) == "'red' or 'blue'"
    assert choices_text(Aliased) == "'east' or 'west'"


def test_no_closed_set_taken_by_place_or_typed_as_str() -> None:
    trees = _package()
    imported = package_aliases(trees)
    closed = set().union(*(_closed_tuples(t) for t in trees.values()))
    words = list(_every_alias(trees, imported).values())
    found = [
        f"{path.relative_to(REPO).as_posix()}:{line}: {why}"
        for path in trees
        for line, why in misuses(path.read_text(encoding="utf-8"), closed, words)
    ]
    assert not found, "\n".join(found)


def test_every_closed_word_list_is_derived_from_its_alias() -> None:
    trees = _package()
    aliases = package_aliases(trees)
    found = [
        f"{path.relative_to(REPO).as_posix()}:{line}: {why}"
        for path in trees
        for line, why in unclosed(
            path.read_text(encoding="utf-8"),
            aliases[path],
            EXEMPT if path == PACKAGE / "records.py" else None,
            saved=path == PACKAGE / "records.py",
        )
    ]
    assert not found, "\n".join(found)


def test_every_table_keyed_by_a_closed_set_is_typed_by_it() -> None:
    trees = _package()
    sets = _every_alias(trees, package_aliases(trees))
    reach = aliases_in_reach(trees)
    lists = module_lists(trees, reach)
    found = [
        f"{path.relative_to(REPO).as_posix()}:{line}: {why}"
        for path in trees
        for line, why in untyped_tables(
            path.read_text(encoding="utf-8"),
            reach[path],
            lists[path],
            _table_exempt(path),
            sets=sets,
        )
    ]
    assert not found, "\n".join(found)


def test_no_hand_kept_closed_set_error_or_validation_lists() -> None:
    trees = _package()
    sets = _every_alias(trees, package_aliases(trees))
    found = [
        f"{path.relative_to(REPO).as_posix()}:{line}: {why}"
        for path in trees
        for line, why in hand_kept_error_lists(path.read_text(encoding="utf-8"), sets)
    ]
    assert not found, "\n".join(found)


def test_exemptions_are_valid_and_live() -> None:
    trees = _package()
    record_names = {
        assigned[0]
        for node in trees[PACKAGE / "records.py"].body
        if (assigned := _assigned(node)) is not None
    }
    table_names = {
        f"{_module(path).removeprefix('armarius.')}.{assigned[0]}"
        for path, tree in trees.items()
        for node in tree.body
        if (assigned := _assigned(node)) is not None
    }
    faults = [
        f"EXEMPT[{key}]: missing or invalid reason"
        for key, reason in EXEMPT.items()
        if key not in record_names
        or (reason not in REASONS and not reason.startswith(SUBSET))
    ] + [
        f"TABLE_EXEMPT[{key}]: missing or invalid reason"
        for key, reason in TABLE_EXEMPT.items()
        if key not in table_names or reason not in REASONS
    ]
    assert not faults, "\n".join(faults)


def test_guard_catches_past_mistakes_and_drifted_lists() -> None:
    seasons = {"records.Season": {"Spring", "Summer", "Autumn", "Winter"}}
    answer_kind = {
        "port.forms.AnswerKind": {"text", "number", "yes_no", "pick", "several"}
    }
    entry_kind = {
        "EntryKind": {
            "ability",
            "allowance",
            "characteristic",
            "creation_stage",
            "flaw",
            "house",
            "mythic_companion_kind",
            "spell",
            "table",
            "virtue",
        }
    }
    # Plain-str closed set and fixed-place slicing.
    assert misuses(
        '_SEASONS: frozenset[str] = frozenset({"Spring", "Summer", "Autumn", "Winter"})\n'
        "FIRST = SEASONS[0]\n",
        {"SEASONS"},
        list(seasons.values()),
    ) == [
        (2, "SEASONS taken by fixed place; name its words instead"),
        (1, "_SEASONS is typed with plain str; use its closed-set alias"),
    ]
    assert misuses("IDX = SEASONS.index(s) + 1\n", {"SEASONS"}, []) == []

    # Hand-kept duplicate list vs derived list.
    assert unclosed(
        'Mark = Literal["a", "b"]\n_WORST: tuple[Mark, ...] = ("a", "b")\n', {}
    ) == [
        (
            2,
            "_WORST lists Mark's words by hand; derive with get_args(Mark) or ordered(Mark, ...)",
        )
    ]
    assert (
        unclosed(
            'Mark = Literal["a", "b"]\n_WORST: tuple[Mark, ...] = ordered(Mark, ("b", "a"))\n',
            {},
        )
        == []
    )

    # Untyped tables: bare dict, MappingProxyType, drifted table, type alias, StrEnum.
    assert [
        line
        for line, _ in untyped_tables(
            '_FIELDS: dict[str, object] = {"text": 1, "number": 2, "yes_no": 3, "pick": 4}\n'
            'PROXY: Mapping[str, int] = MappingProxyType({"text": 1, "number": 2})\n'
            'DRIFTED: dict[str, int] = {"text": 1, "number": 2, "yes_no": 3, "gone": 4}\n'
            'GOOD: Mapping[AnswerKind, int] = MappingProxyType({"text": 1, "number": 2})\n',
            {"AnswerKind": answer_kind["port.forms.AnswerKind"]},
            sets=answer_kind,
        )
    ] == [1, 2, 3]
    assert [
        line
        for line, _ in untyped_tables(
            'type Mode = Literal["simple", "stress"]\n'
            'MODES: dict[str, int] = {"simple": 1, "stress": 2}\n'
            'class Role(StrEnum):\n    A = "player"\n    B = "storyguide"\n'
            'ROLES: dict[str, int] = {"player": 1, "storyguide": 2}\n',
            {},
        )
    ] == [2, 6]

    # Hand-kept error list (both raise and tag-invalid string) and inline `not in`.
    assert [
        line
        for line, _ in hand_kept_error_lists(
            "def check(x: str) -> None:\n"
            '    if x not in ("simple", "stress"):\n'
            "        raise ValueError(\"mode must be 'simple' or 'stress'\")\n"
            "MSG = \"kind should be 'ability', 'allowance', 'characteristic' or 'virtue'\"\n",
            {"DieMode": {"simple", "stress"}, **entry_kind},
        )
    ] == [2, 3, 4]
    assert (
        hand_kept_error_lists(
            "def check(x: str) -> None:\n"
            "    if x not in get_args(DieMode):\n"
            '        raise ValueError(f"mode must be {choices_text(DieMode)}")\n',
            {"DieMode": {"simple", "stress"}},
        )
        == []
    )
