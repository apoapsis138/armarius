"""A House's Lore threshold is a prerequisite, and Puissant counts in it as
in every use of the score but learning, teaching or writing (DE p. 105)."""

from __future__ import annotations

from ars_magica_manager.models import Ability, Character, Saga, VirtueFlawInstance
from ars_magica_manager.rules import bjornaer, merinita, scores, verditius
from ars_magica_manager.rules.xp import ability_xp


def _magus(lore: str, xp: int, *virtues: str) -> Character:
    """A magus with `xp` in `lore`, and Puissant in it."""
    magus = Character(id="m", name="Clara", type="magus")
    magus.abilities = [Ability(lore, xp=xp)]
    magus.virtues_flaws = [VirtueFlawInstance(vf) for vf in virtues]
    magus.virtues_flaws.append(
        VirtueFlawInstance("vf_puissant_ability", {"ability": lore})
    )
    return magus


def test_the_best_score_of_several_names_counts_puissant():
    # Errata p. 54: a Lore may be held under more than one name.
    first, second = verditius.LORE_NAMES[0], verditius.LORE_NAMES[1]
    magus = _magus(first, ability_xp(2), verditius.VERDITIUS_MAGIC)
    magus.abilities.append(Ability(second, xp=ability_xp(3)))
    assert scores.best_prerequisite(magus, verditius.LORE_NAMES) == 4


def test_bjornaer_lore_counts_puissant_as_a_prerequisite():
    magus = _magus(bjornaer.CULT_LORE, ability_xp(4), bjornaer.HEARTBEAST)
    assert bjornaer.prerequisite_lore(magus) == 6


def test_puissant_meets_the_inner_heartbeast_s_lore():
    # HoH:MC p. 28: Lore 5 to seek the Inner Heartbeast; 3 + Puissant's 2.
    magus = _magus(bjornaer.CULT_LORE, ability_xp(3), bjornaer.HEARTBEAST)
    saga = Saga(id="s", name="S", characters=[magus])
    assert bjornaer.mystery_problem(saga, magus, bjornaer.EPITOME, "") == ""
    magus.virtues_flaws.pop()  # Puissant
    said = bjornaer.mystery_problem(saga, magus, bjornaer.EPITOME, "")
    assert f"needs {bjornaer.CULT_LORE} {bjornaer.INNER_LORE_LEAST}" in said


def test_a_clan_mystagogue_s_presence_and_lore_count_puissant():
    # HoH:MC p. 25: Presence + Lore 8 is a sum, which Puissant counts in.
    initiate = _magus(bjornaer.CULT_LORE, ability_xp(1), bjornaer.HEARTBEAST)
    mystagogue = _magus(
        bjornaer.CULT_LORE, ability_xp(5), bjornaer.HEARTBEAST, bjornaer.CLAN_ILFETU
    )
    mystagogue.id = "g"
    mystagogue.characteristics.presence = 1
    script = f"{bjornaer.CULT_TRADITION}/{bjornaer.CLAN_SCRIPTS[0]}"
    assert bjornaer.mystagogue_problem(initiate, mystagogue, script) == ""
    mystagogue.virtues_flaws.pop()  # Puissant
    said = bjornaer.mystagogue_problem(initiate, mystagogue, script)
    assert "can't Initiate a Clan Mystery" in said


def test_puissant_meets_merinita_s_inner_lore():
    # HoH:MC p. 79: House Merinita Lore 1 for the Inner Mysteries; some
    # experience short of a score of 1, and Puissant's 2.
    magus = _magus(merinita.CULT_LORE, 2, merinita.FAERIE_MAGIC)
    assert merinita.prerequisite_lore(magus) == 2
    assert merinita.inner_mystery_problem(magus, "vf_spell_timing") == ""
    magus.virtues_flaws.pop()  # Puissant
    said = merinita.inner_mystery_problem(magus, "vf_spell_timing")
    assert f"needs House Merinita Lore {merinita.LORE_FOR_INNER}" in said
    assert "p. 79" in said


def test_puissant_meets_verditius_s_inner_lore():
    # HoH:MC p. 118: Verditius Cult Lore 3 to receive an Inner Mystery.
    magus = _magus(verditius.CULT_LORE, ability_xp(1), verditius.VERDITIUS_MAGIC)
    assert verditius.prerequisite_lore(magus) == 3
    assert verditius.inner_mystery_problem(magus, "vf_items_of_quality") == ""
    magus.virtues_flaws.pop()  # Puissant
    said = verditius.inner_mystery_problem(magus, "vf_items_of_quality")
    assert f"needs Verditius Cult Lore {verditius.LORE_FOR_INNER}" in said


def test_puissant_meets_the_lore_to_open_arts():
    # HoH:MC p. 118: the Mystagogue needs the Lore at 2 to open the Arts.
    master = _magus(verditius.CULT_LORE, 0, verditius.VERDITIUS_MAGIC)
    master.characteristics.presence = 3
    assert verditius.outer_mystery_problem(master) == ""
    master.virtues_flaws.pop()  # Puissant
    master.characteristics.presence = 5
    said = verditius.outer_mystery_problem(master)
    assert f"needs Verditius Cult Lore {verditius.LORE_TO_OPEN_ARTS}" in said


def test_the_advised_lore_for_a_major_mystery_counts_puissant():
    # HoH:MC p. 118: the Lore "should" be 5 before a Major Inner Mystery.
    magus = _magus(verditius.CULT_LORE, ability_xp(2), verditius.VERDITIUS_MAGIC)
    said = verditius.inner_mystery_advice(magus, "vf_automata")
    assert said and "(they have 4)" in said[0]
    magus.abilities = [Ability(verditius.CULT_LORE, xp=ability_xp(3))]
    assert verditius.inner_mystery_advice(magus, "vf_automata") == []


def test_the_initiation_total_keeps_puissant():
    master = _magus(verditius.CULT_LORE, ability_xp(2), verditius.VERDITIUS_MAGIC)
    lines = verditius.outer_initiation_total(master).lines
    lore_line = next(line for line in lines if line.label == "Verditius Cult Lore")
    assert lore_line.amount == 4
