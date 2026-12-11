"""A closed set's words are named by word, never by place, and a tuple of
them keeps its alias's type (CONTRIBUTING, "A closed set of words"):
`tuple[str, ...]` hides a stray word from pyright and the shape check, and
`WOUND_LEVELS[:-1]` changes meaning when the set gains a word. A place
worked out from a word (`SEASONS.index(season) + 1`) is the set's order, and
fine. The models are checked; the sets are gathered from the whole package."""

from __future__ import annotations

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PACKAGE = REPO / "ars_magica_manager"
MODELS = PACKAGE / "models"


def _literal_words(tree: ast.Module) -> list[set[str]]:
    """The words of each module-level `Alias = Literal[...]` in `tree`."""
    found: list[set[str]] = []
    for node in tree.body:
        value = node.value if isinstance(node, (ast.Assign, ast.AnnAssign)) else None
        if not (
            isinstance(value, ast.Subscript)
            and isinstance(value.value, ast.Name)
            and value.value.id == "Literal"
        ):
            continue
        items = (
            value.slice.elts if isinstance(value.slice, ast.Tuple) else [value.slice]
        )
        words = {i.value for i in items if isinstance(i, ast.Constant)}
        if words and all(isinstance(w, str) for w in words):
            found.append({str(w) for w in words})
    return found


def _closed_tuples(tree: ast.Module) -> set[str]:
    """The names given `get_args(Alias)` in `tree`."""
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target, value = node.target.id, node.value
        elif (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
        ):
            target, value = node.targets[0].id, node.value
        else:
            continue
        if (
            isinstance(value, ast.Call)
            and isinstance(value.func, ast.Name)
            and value.func.id == "get_args"
        ):
            names.add(target)
    return names


def _named(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _plain_text_tuple(annotation: ast.expr) -> bool:
    """Is `annotation` `tuple[str, ...]`?"""
    return (
        isinstance(annotation, ast.Subscript)
        and _named(annotation.value) == "tuple"
        and isinstance(annotation.slice, ast.Tuple)
        and len(annotation.slice.elts) == 2
        and _named(annotation.slice.elts[0]) == "str"
    )


def _whole_number(node: ast.expr | None) -> bool:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        node = node.operand
    return isinstance(node, ast.Constant) and type(node.value) is int


def _fixed_place(index: ast.expr) -> bool:
    """Is `index` a place written out (`[0]`, `[-1]`, `[1:]`), not one
    worked out (`[SEASONS.index(s) + 1]`)?"""
    if isinstance(index, ast.Slice):
        bounds = [b for b in (index.lower, index.upper) if b is not None]
        return bool(bounds) and all(_whole_number(b) for b in bounds)
    return _whole_number(index)


def misuses(
    source: str, closed: set[str], words: list[set[str]]
) -> list[tuple[int, str]]:
    """Where `source` slices or indexes a closed set's tuple (one of
    `closed`) by place, or types a tuple of a set's words (all inside one of
    `words`, or built from a closed tuple) as plain text."""
    found: list[tuple[int, str]] = []
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Subscript)
            and _named(node.value) in closed
            and _fixed_place(node.slice)
        ):
            found.append((node.lineno, f"{_named(node.value)} taken by place"))
    for node in tree.body:
        if not (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.value is not None
            and _plain_text_tuple(node.annotation)
        ):
            continue
        value = node.value
        from_closed = any(
            isinstance(n, ast.expr) and _named(n) in closed for n in ast.walk(value)
        )
        literal = (
            {e.value for e in value.elts if isinstance(e, ast.Constant)}
            if isinstance(value, ast.Tuple)
            and all(isinstance(e, ast.Constant) for e in value.elts)
            else set()
        )
        of_a_set = bool(literal) and any(literal <= w for w in words)
        if from_closed or of_a_set:
            found.append((node.lineno, f"{node.target.id} typed as plain text"))
    return found


def _package() -> dict[Path, ast.Module]:
    return {
        path: ast.parse(path.read_text(encoding="utf-8"))
        for path in sorted(PACKAGE.rglob("*.py"))
    }


def test_the_guard_catches_the_past_mistakes():
    """Both shapes it guards against were in the models until STORY-3140."""
    words = [{"Supernatural", "Hedge Art", "General", "Academic"}]
    past = (
        'SUPERNATURAL_CATEGORIES: tuple[str, ...] = ("Supernatural", "Hedge Art")\n'
        "HEALABLE: tuple[str, ...] = WOUND_LEVELS[:-1]\n"
    )
    assert misuses(past, {"WOUND_LEVELS"}, words) == [
        (2, "WOUND_LEVELS taken by place"),
        (1, "SUPERNATURAL_CATEGORIES typed as plain text"),
        (2, "HEALABLE typed as plain text"),
    ]


def test_naming_words_and_keeping_the_alias_passes():
    words = [{"Supernatural", "Hedge Art", "General"}]
    fine = (
        "SUPERNATURAL_CATEGORIES: tuple[AbilityCategory, ...] = ("
        '"Supernatural", "Hedge Art")\n'
        "HEALABLE: tuple[WoundLevel, ...] = tuple("
        'w for w in WOUND_LEVELS if w != "dead")\n'
        "FIRST = WOUND_LEVELS.index(level)\n"
    )
    assert misuses(fine, {"WOUND_LEVELS"}, words) == []


def test_no_model_takes_a_closed_set_by_place_or_types_it_as_plain_text():
    trees = _package()
    closed = set().union(*(_closed_tuples(t) for t in trees.values()))
    words = [w for t in trees.values() for w in _literal_words(t)]
    found = [
        f"{path.relative_to(REPO)}:{line}: {why}"
        for path in trees
        if path.is_relative_to(MODELS)
        for line, why in misuses(path.read_text(encoding="utf-8"), closed, words)
    ]
    assert not found, "\n".join(found)
