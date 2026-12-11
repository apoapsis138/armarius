"""Roll code reads a score through the score layer (scores.effective_art,
effective_ability and friends), which counts the Virtues and Conditions
that change it. A raw read (scores.art_score or ability_score, or an Art's
or Ability's `.level`) skips the Conditions, so no module outside the
score layer makes a new one. The reads already there are listed below
(some rightly raw: a sheet's own figure, a prerequisite); that list only
shrinks."""

from __future__ import annotations

import ast
import functools
from collections import Counter
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parent.parent / "ars_magica_manager"
RULES = PACKAGE / "rules"
#: The score layer itself, the one place a raw read belongs.
SCORE_LAYER = {"scores.py"}
RAW_CALLS = {"art_score", "ability_score"}
SCORE_LISTS = {"arts", "abilities"}


def _names(target: ast.AST) -> set[str]:
    return {n.id for n in ast.walk(target) if isinstance(n, ast.Name)}


def _mentions_scores(node: ast.AST) -> bool:
    """Whether an expression reads a character's Arts or Abilities."""
    return any(
        isinstance(n, ast.Attribute) and n.attr in SCORE_LISTS for n in ast.walk(node)
    )


def _score_names(scope: ast.AST) -> set[str]:
    """The names a scope binds to an Art or Ability: a loop over the Arts or
    Abilities, or a value taken from them."""
    bound: set[str] = set()
    for node in ast.walk(scope):
        if isinstance(node, (ast.For, ast.comprehension)) and _mentions_scores(
            node.iter
        ):
            bound |= _names(node.target)
        elif isinstance(node, ast.Assign) and _mentions_scores(node.value):
            for target in node.targets:
                bound |= _names(target)
        elif isinstance(node, ast.NamedExpr) and _mentions_scores(node.value):
            bound.add(node.target.id)
    return bound


def _is_score(node: ast.AST, bound: set[str]) -> bool:
    if isinstance(node, ast.Name):
        return node.id in bound
    return _mentions_scores(node)


def _call_name(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr
    return func.id if isinstance(func, ast.Name) else ""


def raw_reads(source: str) -> list[tuple[int, str, str]]:
    """The raw score reads in a module's source: (line, enclosing function,
    what was read), one for each."""
    found: list[tuple[int, str, str]] = []

    def visit(scope: ast.AST, where: str, bound: set[str]) -> None:
        bound = bound | _score_names(scope)
        for node in ast.iter_child_nodes(scope):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                visit(node, node.name, bound)
                continue
            for inner in _own_nodes(node):
                if isinstance(inner, ast.Call) and _call_name(inner) in RAW_CALLS:
                    found.append((inner.lineno, where, _call_name(inner)))
                elif (
                    isinstance(inner, ast.Attribute)
                    and inner.attr == "level"
                    and _is_score(inner.value, bound)
                ):
                    found.append((inner.lineno, where, ".level"))

    visit(ast.parse(source), "<module>", set())
    return sorted(found)


def _own_nodes(node: ast.AST):
    """A node and everything under it, bar nested functions (visited as
    scopes of their own)."""
    yield node
    for child in ast.iter_child_nodes(node):
        if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield from _own_nodes(child)


SAMPLE = """
from ars_magica_manager.rules import scores
from ars_magica_manager.rules.scores import ability_score

def total(magus, art):
    level, bonus = scores.art_score(magus, art)
    return level + ability_score(magus, "Finesse")[0]

def best(magus):
    return max(a.level for a in magus.abilities)

def held(magus, art):
    score = magus.arts.get(art)
    return score.level + magus.arts[art].level

def fine(magus, spell):
    return spell.level + scores.effective_art(magus, "Ignem")
"""


def test_the_finder_names_each_raw_read_and_its_function():
    assert [(where, what) for _, where, what in raw_reads(SAMPLE)] == [
        ("total", "art_score"),
        ("total", "ability_score"),
        ("best", ".level"),
        ("held", ".level"),
        ("held", ".level"),
    ]


def test_a_spells_level_and_the_score_layer_are_not_raw_reads():
    assert not [r for r in raw_reads(SAMPLE) if r[1] == "fine"]


@functools.cache
def _package_reads() -> Counter[str]:
    reads: Counter[str] = Counter()
    for path in sorted(PACKAGE.rglob("*.py")):
        if path.name in SCORE_LAYER and path.parent == RULES:
            continue
        source = path.read_text(encoding="utf-8")
        # Parse only a module that could hold a raw read.
        if ".level" not in source and not any(call in source for call in RAW_CALLS):
            continue
        rel = path.relative_to(PACKAGE).as_posix()
        for _, where, what in raw_reads(source):
            reads[f"{rel}:{where}:{what}"] += 1
    return reads


#: The raw reads the package held when this guard came in, each with
#: how many times it is made. A read gone from the code goes from here too.
KNOWN: dict[str, int] = {
    "book_packs/alps/stats_magi.py:_art:art_score": 1,
    "book_packs/alps/stats_magi.py:_crucifixo:ability_score": 1,
    "book_packs/levant/stats_magi.py:_ability:ability_score": 1,
    "book_packs/levant/stats_magi.py:_art:art_score": 1,
    "chronicle.py:sheet_terms:ability_score": 1,
    "combat_options_form.py:_charge:ability_score": 1,
    "forms/character.py:score:art_score": 1,
    "forms/sheet_roll.py:ability_options:ability_score": 1,
    "manors.py:husbandry:ability_score": 1,
    "menagerie.py:unplanned_points:ability_score": 3,
    "places.py:roll_total:ability_score": 1,
    "rules/activities.py:spoken:.level": 1,
    "rules/animal_grogs.py:language_lines:.level": 3,
    "rules/apprentice_seasons.py:master_score:.level": 1,
    "rules/artistry.py:base_quality:ability_score": 1,
    "rules/artistry.py:instill_total:ability_score": 1,
    "rules/artistry.py:legendary:.level": 1,
    "rules/artistry.py:magical_quality:ability_score": 1,
    "rules/artistry.py:performance_total:ability_score": 1,
    "rules/artistry.py:scout_total:ability_score": 1,
    "rules/artistry.py:sponsor_total:ability_score": 1,
    "rules/bjornaer.py:cult_lore:ability_score": 1,
    "rules/bjornaer.py:heartbeast_score:ability_score": 1,
    "rules/book_seasons.py:language_score:.level": 1,
    "rules/book_seasons.py:subject_score:.level": 1,
    "rules/creation_animal.py:animal_later_life:.level": 1,
    "rules/creation_covenant.py:lab_setup_checks:.level": 1,
    "rules/creation_later.py:_cap_checks:.level": 1,
    "rules/creation_rest.py:_score:.level": 1,
    "rules/creation_rest.py:rest_checks:.level": 1,
    "rules/creation_tradition.py:training_checks:.level": 2,
    "rules/divine_build.py:illumination_penetration:.level": 1,
    "rules/faerie_dealings.py:bargain_total:ability_score": 1,
    "rules/faerie_dealings.py:deflect_total:ability_score": 1,
    "rules/faerie_dealings.py:offer_total:ability_score": 1,
    "rules/faerie_dealings.py:power_total:ability_score": 1,
    "rules/faerie_dealings.py:wants_total:ability_score": 1,
    "rules/fight.py:_battle_concentration:ability_score": 1,
    "rules/great_library.py:durenmar_lore:ability_score": 1,
    "rules/hedge_casting.py:score:ability_score": 1,
    "rules/house_discoveries.py:fold_resistance:art_score": 1,
    "rules/hunting.py:creature_quarry:.level": 1,
    "rules/hybrid_magic.py:attuned:.level": 1,
    "rules/hyperborean.py:hymn_levels:ability_score": 1,
    "rules/hyperborean.py:levels_lines:ability_score": 1,
    "rules/lab.py:_art_lines:art_score": 1,
    "rules/lab.py:_magus_lines:ability_score": 1,
    "rules/lab.py:_theory_lines:ability_score": 1,
    "rules/laboratory_seasons.py:_move_by_spell:.level": 1,
    "rules/laboratory_seasons.py:magic_theory:ability_score": 1,
    "rules/languages.py:understanding_score:.level": 1,
    "rules/learned_magic.py:supernatural_modifier:.level": 1,
    "rules/magic_build.py:_ability:.level": 1,
    "rules/magic_combat.py:_level:.level": 1,
    "rules/menagerie.py:breeding_modifiers:ability_score": 1,
    "rules/merchants.py:area_lore:.level": 1,
    "rules/merinita.py:_score:ability_score": 1,
    "rules/merinita.py:mind_level:.level": 1,
    "rules/merinita.py:spirit_level:.level": 1,
    "rules/mysticism.py:holy_abilities:.level": 1,
    "rules/mythic_locations.py:_art:.level": 1,
    "rules/mythic_locations.py:can_read:ability_score": 2,
    "rules/penetration.py:penetration_bonus:ability_score": 1,
    "rules/philosophy.py:lab_total:ability_score": 1,
    "rules/realm_warping.py:holy:.level": 1,
    "rules/recovery.py:medic:ability_score": 1,
    "rules/season_work/covenants.py:_inspeximus:.level": 1,
    "rules/ships.py:profession:ability_score": 1,
    "rules/study.py:has_parma:ability_score": 1,
    "rules/study.py:supernatural_penalty:.level": 2,
    "rules/theban_customs.py:lores:.level": 1,
    "rules/tme_books.py:library_score:art_score": 5,
    "rules/tmre_spirits.py:_ability:ability_score": 1,
    "rules/tmre_spirits.py:art_total:art_score": 1,
    "rules/tradition_seasons.py:supernatural_scores:.level": 1,
    "rules/verditius.py:_score:ability_score": 1,
    "rules/viresculture.py:score:ability_score": 1,
    "rules/vis_kinds.py:enrichment_total:ability_score": 1,
    "sheets/character.py:animal_facts:.level": 4,
    "sheets/character.py:art_row:.level": 1,
    "sheets/character.py:statblock:.level": 1,
    "study_path.py:score:.level": 1,
    "theban_customs.py:live:.level": 1,
    "tombs.py:roll_score:ability_score": 1,
    "town_guilds.py:_matching:.level": 1,
    "town_guilds.py:guild_lore:.level": 1,
    "what_changed.py:_abilities:.level": 2,
}


def test_no_module_reads_a_score_raw_beyond_the_known_ones():
    reads = _package_reads()
    new = {k: n for k, n in reads.items() if n > KNOWN.get(k, 0)}
    assert not new, (
        "Read these scores through the score layer (scores.effective_art, "
        f"effective_ability), which counts Conditions: {sorted(new)}"
    )


def test_the_known_list_only_shrinks():
    reads = _package_reads()
    stale = {k: n for k, n in KNOWN.items() if reads.get(k, 0) < n}
    assert not stale, f"These raw reads are gone: lower or drop them in KNOWN: {stale}"


@pytest.mark.parametrize("name", sorted(SCORE_LAYER))
def test_the_score_layer_is_a_real_module(name: str):
    assert (RULES / name).exists()
