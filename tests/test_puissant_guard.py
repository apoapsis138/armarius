"""Every roll and total reads an Ability through scores.effective_ability,
which counts Puissant (DE p. 105) and the no-score rule (DE p. 157).

The plain score is scores.learned_level, for what the books keep to it
(learning, teaching and writing about the Ability, prerequisites, creation
and level counts). Its old name, ability_level, is gone: nothing in the
app or its tests may name it again, so a new total can't quietly leave
Puissant out.
"""

from __future__ import annotations

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ROOTS = (REPO / "ars_magica_manager", REPO / "tests")
ALIAS = "ability_level"


def uses_alias(source: str) -> bool:
    """Whether the code names the alias (a call, an import, a reference or
    a definition), docstrings, comments and strings aside."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Name) and node.id == ALIAS:
            return True
        if isinstance(node, ast.Attribute) and node.attr == ALIAS:
            return True
        if isinstance(node, ast.alias) and node.name == ALIAS:
            return True
        if isinstance(node, ast.FunctionDef) and node.name == ALIAS:
            return True
    return False


def test_nothing_reads_the_plain_score_under_its_old_name():
    offenders = sorted(
        path.relative_to(REPO).as_posix()
        for root in ROOTS
        for path in root.rglob("*.py")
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
    assert not uses_alias('"""ability_level is old."""\n# ability_level\n')
    assert not uses_alias("x = learned_level(c, 'Bargain')")
