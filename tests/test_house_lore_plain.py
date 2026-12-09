"""A House's Lore threshold is a prerequisite, so it takes the plain score:
Puissant's +2 counts in totals, not in what a magus must have (DE p. 105).
The Initiation Total lines keep the score Puissant raises."""

from __future__ import annotations

from ars_magica_manager.models import Ability, Character, Saga, VirtueFlawInstance
from ars_magica_manager.rules import bjornaer, merinita, verditius
from ars_magica_manager.rules.xp import ability_xp


def _puissant(ability: str) -> VirtueFlawInstance:
    return VirtueFlawInstance("vf_puissant_ability", {"ability": ability})


def _magus(lore: str, level: int, *virtues: str, puissant: bool = True) -> Character:
    magus = Character(id="m", name="Clara", type="magus")
    magus.abilities = [Ability(lore, xp=ability_xp(level))] if level else []
    magus.virtues_flaws = [VirtueFlawInstance(vf) for vf in virtues]
    if puissant:
        magus.virtues_flaws.append(_puissant(lore))
    return magus


def test_bjornaer_lore_plain_and_in_use():
    magus = _magus(bjornaer.CULT_LORE, 4, bjornaer.HEARTBEAST)
    assert bjornaer.cult_lore(magus) == 6
    assert bjornaer.learned_lore(magus) == 4


def test_puissant_doesnt_meet_the_inner_heartbeast_s_lore():
    # HoH:MC p. 28: Lore 5 to seek the Inner Heartbeast.
    magus = _magus(bjornaer.CULT_LORE, 4, bjornaer.HEARTBEAST)
    saga = Saga(id="s", name="S", characters=[magus])
    said = bjornaer.mystery_problem(saga, magus, bjornaer.EPITOME, "")
    assert f"needs {bjornaer.CULT_LORE} {bjornaer.INNER_LORE_LEAST}" in said
    magus.abilities = [Ability(bjornaer.CULT_LORE, xp=ability_xp(5))]
    assert bjornaer.mystery_problem(saga, magus, bjornaer.EPITOME, "") == ""


def _merinita_studying() -> Character:
    """Some experience in the Lore, short of a score of 1: Puissant's +2
    applies to a known Ability."""
    magus = _magus(merinita.CULT_LORE, 0, merinita.FAERIE_MAGIC)
    magus.abilities = [Ability(merinita.CULT_LORE, xp=2)]
    return magus


def test_merinita_lore_plain_and_in_use():
    magus = _merinita_studying()
    assert merinita.cult_lore(magus) == 2
    assert merinita.learned_lore(magus) == 0


def test_puissant_doesnt_meet_merinita_s_inner_lore():
    # HoH:MC p. 79: House Merinita Lore 1 for the Inner Mysteries.
    magus = _merinita_studying()
    said = merinita.inner_mystery_problem(magus, "vf_spell_timing")
    assert f"needs House Merinita Lore {merinita.LORE_FOR_INNER}" in said
    magus.abilities = [Ability(merinita.CULT_LORE, xp=ability_xp(1))]
    assert merinita.inner_mystery_problem(magus, "vf_spell_timing") == ""


def test_verditius_lore_plain_and_in_use():
    magus = _magus(verditius.CULT_LORE, 2, verditius.VERDITIUS_MAGIC)
    assert verditius.cult_lore(magus) == 4
    assert verditius.learned_lore(magus) == 2


def test_puissant_doesnt_meet_verditius_s_inner_lore():
    # HoH:MC p. 118: Verditius Cult Lore 3 to receive an Inner Mystery.
    magus = _magus(verditius.CULT_LORE, 2, verditius.VERDITIUS_MAGIC)
    said = verditius.inner_mystery_problem(magus, "vf_items_of_quality")
    assert f"needs Verditius Cult Lore {verditius.LORE_FOR_INNER}" in said
    magus.abilities = [Ability(verditius.CULT_LORE, xp=ability_xp(3))]
    assert verditius.inner_mystery_problem(magus, "vf_items_of_quality") == ""


def test_puissant_doesnt_meet_the_lore_to_open_arts():
    # HoH:MC p. 118: the Mystagogue needs the Lore at 2 to open the Arts.
    master = _magus(verditius.CULT_LORE, 1, verditius.VERDITIUS_MAGIC)
    master.characteristics.presence = 3
    said = verditius.outer_mystery_problem(master)
    assert f"needs Verditius Cult Lore {verditius.LORE_TO_OPEN_ARTS}" in said


def test_puissant_doesnt_meet_the_advised_lore_for_a_major_mystery():
    # HoH:MC p. 118: the Lore "should" be 5 before a Major Inner Mystery.
    magus = _magus(verditius.CULT_LORE, 4, verditius.VERDITIUS_MAGIC)
    said = verditius.inner_mystery_advice(magus, "vf_automata")
    assert said and "(they have 4)" in said[0]


def test_the_initiation_total_keeps_puissant():
    master = _magus(verditius.CULT_LORE, 2, verditius.VERDITIUS_MAGIC)
    lore_line = verditius.outer_initiation_total(master).lines[1]
    assert lore_line.amount == 4
