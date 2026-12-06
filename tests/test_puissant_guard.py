"""Every roll and total reads an Ability through scores.effective_ability,
which counts Puissant (DE p. 105) and the no-score rule (DE p. 157).

The plain score is scores.learned_level, for what the books keep to it
(learning, teaching and writing about the Ability, prerequisites, creation
and level counts). Its old name, ability_level, is a deprecated alias left
only in the modules frozen below, whose totals still leave Puissant out.
No new module may call it; the list only shrinks, and goes
once the last of them has moved.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "ars_magica_manager"
ALIAS = "ability_level"

#: The modules that still call the alias, frozen: never add to it.
FROZEN: frozenset[str] = frozenset(
    {
        "battle_muster.py",
        "combat_options_form.py",
        "forms/acclaim.py",
        "forms/agents.py",
        "forms/covers.py",
        "forms/hunting.py",
        "forms/tunnel.py",
        "hermetic_projects.py",
        "lab_texts.py",
        "labor.py",
        "manors.py",
        "menagerie.py",
        "mystery_cults.py",
        "rules/agents.py",
        "rules/apothecary.py",
        "rules/artistry.py",
        "rules/baraka.py",
        "rules/book_seasons.py",
        "rules/clergy.py",
        "rules/criamon.py",
        "rules/devotion.py",
        "rules/faerie_blood.py",
        "rules/faerie_rites.py",
        "rules/fight.py",
        "rules/font_of_knowledge.py",
        "rules/gauntlet.py",
        "rules/gods_aid.py",
        "rules/hermetic_projects.py",
        "rules/holy_influence.py",
        "rules/house_magic.py",
        "rules/hunting.py",
        "rules/infernalists.py",
        "rules/learned_magic.py",
        "rules/maleficia.py",
        "rules/menagerie.py",
        "rules/merchants.py",
        "rules/mysticism.py",
        "rules/realm_warping.py",
        "rules/scholarship.py",
        "rules/season_work/academe.py",
        "rules/season_work/city_guild.py",
        "rules/season_work/covenants.py",
        "rules/season_work/definitive.py",
        "rules/season_work/initiation.py",
        "rules/selling.py",
        "rules/siege.py",
        "rules/sin.py",
        "rules/tamed.py",
        "rules/theban_customs.py",
        "rules/tournament.py",
        "rules/travel.py",
        "rules/turbulence.py",
        "rules/warping.py",
        "selling.py",
        "sheet_text.py",
        "staged_projects.py",
        "town_court.py",
    }
)


def uses_alias(source: str) -> bool:
    """Whether the code names the alias (a call, an import or a reference),
    docstrings and comments aside."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Name) and node.id == ALIAS:
            return True
        if isinstance(node, ast.Attribute) and node.attr == ALIAS:
            return True
        if isinstance(node, ast.alias) and node.name == ALIAS:
            return True
    return False


def test_no_new_module_reads_the_plain_score_under_its_old_name():
    offenders = sorted(
        rel
        for path in ROOT.rglob("*.py")
        if (rel := path.relative_to(ROOT).as_posix()) not in FROZEN
        and rel != "rules/scores.py"
        and uses_alias(path.read_text(encoding="utf-8"))
    )
    assert not offenders, (
        f"{offenders} call scores.{ALIAS}: a roll or total uses "
        "scores.effective_ability (Puissant, DE p. 105); learning, teaching, "
        "writing and prerequisites use scores.learned_level."
    )


def test_the_guard_sees_every_form_of_the_name():
    assert uses_alias("from .scores import ability_level")
    assert uses_alias("x = scores.ability_level(c, 'Bargain')")
    assert uses_alias("x = ability_level(c, 'Bargain')")
    assert not uses_alias('"""ability_level is old."""\n# ability_level\n')
    assert not uses_alias("x = learned_level(c, 'Bargain')")
