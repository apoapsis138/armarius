"""Every roll and total reads an Ability through scores.effective_ability,
which counts Puissant (DE p. 105) and the no-score rule (DE p. 157).

The plain score is scores.learned_level, for what the books keep to it
(learning, teaching and writing about the Ability, prerequisites, creation
and level counts). Nothing in the app, its tools or its tests may name
`ability_level`, so a new total can't quietly leave Puissant out.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ROOTS = (REPO / "ars_magica_manager", REPO / "tests", REPO / "tools")
ALIAS = "ability_level"

DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def _names(node: ast.AST) -> Iterator[str | None]:
    """The names a node gives or reads."""
    if isinstance(node, ast.Name):
        yield node.id
    elif isinstance(node, ast.Attribute):
        yield node.attr
    elif isinstance(node, ast.alias):
        yield node.name
        yield node.asname
    elif isinstance(node, DEFINITIONS):
        yield node.name
    elif isinstance(node, (ast.arg, ast.keyword)):
        yield node.arg


def uses_alias(source: str) -> bool:
    """Whether the code names the alias (a call, an import, a reference, a
    definition, a parameter or a keyword), docstrings, comments and strings
    aside."""
    return any(ALIAS in _names(node) for node in ast.walk(ast.parse(source)))


def _sources() -> Iterator[Path]:
    yield from REPO.glob("*.py")
    for root in ROOTS:
        yield from root.rglob("*.py")


def test_nothing_reads_the_plain_score_under_its_old_name():
    offenders = sorted(
        path.relative_to(REPO).as_posix()
        for path in _sources()
        if uses_alias(path.read_text(encoding="utf-8"))
    )
    assert not offenders, (
        f"{offenders} name scores.{ALIAS}: a roll or total uses "
        "scores.effective_ability (Puissant, DE p. 105); learning, teaching, "
        "writing and prerequisites use scores.learned_level."
    )


def test_the_guard_sees_every_form_of_the_name():
    assert uses_alias("from .scores import ability_level")
    assert uses_alias("x = scores.ability_level(c, 'Bargain')")
    assert uses_alias("x = ability_level(c, 'Bargain')")
    assert uses_alias("def ability_level(c, name):\n    return 0\n")
    assert uses_alias("async def ability_level(c, name):\n    return 0\n")
    assert uses_alias("class ability_level:\n    pass\n")
    assert uses_alias("def f(ability_level):\n    return 0\n")
    assert uses_alias("f(ability_level=3)")
    assert not uses_alias('"""ability_level is old."""\n# ability_level\n')
    assert not uses_alias("x = learned_level(c, 'Bargain')")
