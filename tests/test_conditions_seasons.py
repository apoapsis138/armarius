"""A character's Conditions count on their lab, study, recovery, aging and
Warping totals where the book gives them, each on its own named line
(ADR 0002: every holder feeds rules.scores.sources)."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from ars_magica_manager import catalog, lab_planning
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Characteristics,
    Condition,
    Covenant,
    Laboratory,
    Modifier,
    Saga,
    WoundState,
)
from ars_magica_manager.rules import (
    activities,
    aging,
    book_seasons,
    conditions,
    experiment,
    grog_aging,
    lab,
    recovery,
    scores,
    study,
    theban_customs,
    warping,
)
from ars_magica_manager.rules.xp import ability_xp, art_xp


def _held(name: str, *modifiers: Modifier) -> Condition:
    return Condition(name, modifiers=list(modifiers))


def _catalog_condition(spell_id: str) -> Condition:
    effect = next(
        e
        for e in catalog.load_spell_catalog_by_id()[spell_id].effects
        if e.kind == "condition"
    )
    assert effect.condition is not None
    return _held(effect.condition, *effect.modifiers)


def _lab_saga() -> tuple[Saga, Character, Laboratory]:
    magus = Character(
        id="m",
        name="Mira",
        type="magus",
        characteristics=Characteristics(intelligence=3),
        arts={"creo": ArtScore(xp=art_xp(10)), "ignem": ArtScore(xp=art_xp(6))},
        abilities=[Ability("Magic Theory", xp=ability_xp(5))],
    )
    laboratory = Laboratory(id="l", covenant_id="c", name="Lab", owner_id="m")
    covenant = Covenant(id="c", saga_id="s", name="C", aura=3, aura_realm="Magic")
    saga = Saga(
        id="s",
        name="S",
        covenants=[covenant],
        characters=[magus],
        laboratories=[laboratory],
    )
    return saga, magus, laboratory


def _lab_terms(
    saga: Saga, magus: Character, laboratory: Laboratory
) -> list[tuple[str, float | None]]:
    total = lab.lab_total(saga, magus, "Creo", "Ignem", laboratory)
    return [(line.label, line.amount) for line in total.lines]


def _lab(saga: Saga, magus: Character, laboratory: Laboratory) -> int:
    return int(lab.lab_total(saga, magus, "Creo", "Ignem", laboratory).total)


def test_no_conditions_leave_the_lab_total_as_it_was() -> None:
    saga, magus, laboratory = _lab_saga()
    assert _lab(saga, magus, laboratory) == 10 + 6 + 3 + 5 + 3


def test_a_lab_total_condition_counts_on_its_own_line() -> None:
    saga, magus, laboratory = _lab_saga()
    magus.conditions.append(
        _held("Blessing of Mercury", Modifier("lab_total", amount=3))
    )
    assert _lab(saga, magus, laboratory) == 27 + 3
    assert ("Blessing of Mercury", 3) in _lab_terms(saga, magus, laboratory)


def test_a_condition_on_an_art_counts_in_the_lab_on_its_own_line() -> None:
    saga, magus, laboratory = _lab_saga()
    magus.conditions.append(
        _held(
            "Fiery Blessing", Modifier("art_score_effective", amount=2, target="Ignem")
        )
    )
    assert _lab(saga, magus, laboratory) == 27 + 2
    assert _lab_terms(saga, magus, laboratory)[:3] == [
        ("Creo", 10),
        ("Ignem", 6),
        ("Fiery Blessing", 2),
    ]


def test_a_condition_on_magic_theory_counts_in_the_lab_on_its_own_line() -> None:
    saga, magus, laboratory = _lab_saga()
    magus.conditions.append(
        _held(
            "Clear Mind",
            Modifier("ability_score_effective", amount=1, target="Magic Theory"),
        )
    )
    assert _lab(saga, magus, laboratory) == 27 + 1
    terms = _lab_terms(saga, magus, laboratory)
    assert terms[3:5] == [("Magic Theory", 5), ("Clear Mind", 1)]


def test_a_condition_doesnt_give_magic_theory_to_one_without_it() -> None:
    # Magic Theory can't be used without experience (DE p. 157).
    saga, magus, laboratory = _lab_saga()
    magus.abilities = []
    before = _lab(saga, magus, laboratory)
    clear_mind = _held(
        "Clear Mind",
        Modifier("ability_score_effective", amount=2, target="Magic Theory"),
    )
    magus.conditions.append(clear_mind)
    assert _lab(saga, magus, laboratory) == before
    assert ("Magic Theory", 0) in _lab_terms(saga, magus, laboratory)
    aide = Character(id="a", name="Aldo", type="magus")
    aide.conditions.append(clear_mind)
    total = lab.lab_total(saga, magus, "Creo", "Ignem", laboratory, assistants=[aide])
    assert "Aldo: Clear Mind" not in [line.label for line in total.lines]


def test_a_helpers_conditions_count_on_the_lab_total_under_their_name() -> None:
    helper = Character(
        id="a",
        name="Aldo",
        type="magus",
        characteristics=Characteristics(intelligence=2),
        abilities=[Ability("Magic Theory", xp=ability_xp(3))],
    )
    helper.conditions += [
        _held("Blessing of Mercury", Modifier("lab_total", amount=3)),
        _held(
            "Clear Mind",
            Modifier("ability_score_effective", amount=1, target="Magic Theory"),
        ),
    ]
    lines = [
        (line.label, line.amount)
        for line in lab.helper_lines(helper, "Creo", "Ignem", None)
    ]
    assert lines == [
        ("Aldo (assistant)", 2 + 3),
        ("Aldo: Clear Mind", 1),
        ("Aldo: Blessing of Mercury", 3),
    ]


def test_an_assistants_condition_on_magic_theory_counts_in_the_lab_total() -> None:
    saga, magus, laboratory = _lab_saga()
    aide = Character(
        id="a",
        name="Aldo",
        type="magus",
        characteristics=Characteristics(intelligence=2),
        abilities=[Ability("Magic Theory", xp=ability_xp(3))],
    )
    aide.conditions.append(
        _held(
            "Clear Mind",
            Modifier("ability_score_effective", amount=1, target="Magic Theory"),
        )
    )
    total = lab.lab_total(saga, magus, "Creo", "Ignem", laboratory, assistants=[aide])
    assert int(total.total) == 27 + 5 + 1
    assert ("Aldo: Clear Mind", 1) in [
        (line.label, line.amount) for line in total.lines
    ]


def test_a_conditions_botch_dice_count_on_lab_rolls() -> None:
    _, magus, _ = _lab_saga()
    plain = experiment.botch_dice(magus, 1, 3)
    unsafe = experiment.accident_dice(magus, -2)
    fire = theban_customs.greek_fire_botch_dice(magus, 2, 0)
    magus.conditions.append(_held("Hornet Fire", Modifier("botch_dice", amount=2)))
    assert experiment.botch_dice(magus, 1, 3) == plain + 2
    assert experiment.accident_dice(magus, -2) == unsafe + 2
    assert theban_customs.greek_fire_botch_dice(magus, 2, 0) == fire + 2


def test_blessing_of_mercury_from_the_catalog_raises_every_lab_total() -> None:
    # "+3 to all Casting and Laboratory totals" (Mythic Locations p. 99).
    saga, magus, laboratory = _lab_saga()
    before = _lab(saga, magus, laboratory)
    magus.conditions.append(_catalog_condition("spell_blessing_of_mercury"))
    assert _lab(saga, magus, laboratory) == before + 3
    extracting = lab.lab_total(
        saga, magus, "Creo", "Vim", laboratory, activity="extract_vis"
    )
    assert ("Blessing of Mercury", 3) in [
        (line.label, line.amount) for line in extracting.lines
    ]


def test_the_lab_tab_names_a_condition_that_multiplies_every_lab_total() -> None:
    saga, magus, laboratory = _lab_saga()
    magus.conditions.append(_held("Dimmed", Modifier("lab_total", multiplier=0.5)))
    base = lab_planning.base_lab_total_text(saga, laboratory, magus)
    assert "Dimmed" in base.split("Multiplied")[1]


def test_a_study_condition_counts_on_the_source_quality_on_its_own_line() -> None:
    _, magus, _ = _lab_saga()
    plain = study.season_of_study(magus, "Creo", 10, activity="reading", is_art=True)
    magus.conditions.append(_held("Keen Eyes", Modifier("study_total", amount=2)))
    found = study.season_of_study(magus, "Creo", 10, activity="reading", is_art=True)
    assert found.advancement_total == plain.advancement_total + 2
    assert ("Keen Eyes", 2) in [(line.label, line.amount) for line in found.lines]
    assert study.season_bonus(magus, "reading") == 2


def test_a_condition_multiplying_xp_gain_counts_in_study() -> None:
    _, magus, _ = _lab_saga()
    magus.conditions.append(
        _held("Fire's Ear", Modifier("art_xp_gain", multiplier=1.5, target="Creo"))
    )
    found = study.season_of_study(magus, "Creo", 10, activity="reading", is_art=True)
    assert found.xp == 15
    assert "Fire's Ear" in [line.label for line in found.lines]


def test_a_teachers_condition_counts_on_their_teaching() -> None:
    _, magus, _ = _lab_saga()
    plain = study.teacher_bonus(magus)
    magus.conditions.append(
        _held("Patient", Modifier("teaching_source_quality", amount=3))
    )
    assert study.teacher_bonus(magus) == plain + 3


def test_the_lab_tab_keeps_an_art_condition_out_of_the_shared_terms() -> None:
    saga, magus, laboratory = _lab_saga()
    magus.conditions += [
        _held("Bright Hands", Modifier("art_score_effective", amount=2, target="Creo")),
        _held("Blessing of Mercury", Modifier("lab_total", amount=3)),
    ]
    base = lab_planning.base_lab_total_text(saga, laboratory, magus)
    assert base.splitlines()[0].startswith("Int ")
    assert "Bright Hands" not in base
    assert "Blessing of Mercury" in base


def test_an_aging_condition_counts_on_the_aging_total_by_name() -> None:
    character = Character(id="a", name="Aldo", type="companion")
    plain = aging.roll(character, 50, 0, 0, random.Random(3))
    character.conditions.append(
        _held("Weight of Years", Modifier("aging_roll", amount=2))
    )
    aged = aging.roll(character, 50, 0, 0, random.Random(3))
    assert aged.total == plain.total + 2
    assert "+ Weight of Years 2" in aged.notes[0]


def test_a_condition_can_make_a_character_immune_to_warping() -> None:
    character = Character(id="a", name="Aldo", type="companion")
    assert not warping.immune(character)
    character.conditions.append(_held("Touched by Faerie", Modifier("warping_immune")))
    assert warping.immune(character)


def test_an_authors_condition_counts_on_the_quality_of_their_books() -> None:
    character = Character(id="a", name="Aldo", type="companion")
    character.conditions.append(_held("Muse", Modifier("book_quality", amount=2)))
    assert book_seasons.quality_bonus(character) == 2


def test_a_condition_counts_on_the_working_seasons_owed() -> None:
    character = Character(id="a", name="Aldo", type="companion")
    character.conditions.append(_held("Geas", Modifier("working_seasons", amount=1)))
    assert (
        activities.working_seasons(character) == activities.WORKING_SEASONS_PER_YEAR + 1
    )


def _recovering(condition: Condition) -> tuple[Character, WoundState]:
    character = Character(id="a", name="Aldo", type="companion")
    character.conditions.append(condition)
    return character, WoundState("Medium")


def test_a_recovery_condition_lasting_the_interval_counts_by_name() -> None:
    held = _held("Healing Rest", Modifier("recovery", amount=2))
    held.duration = "Moon"
    character, state = _recovering(held)
    lines = recovery.total(None, character, state, days=7).lines
    assert ("Healing Rest", 2) in [(line.label, line.amount) for line in lines]


def test_a_recovery_condition_ending_before_the_interval_does_not_count() -> None:
    held = _held("Healing Rest", Modifier("recovery", amount=2))
    held.duration = "Sun"
    character, state = _recovering(held)
    plain = Character(id="b", name="Bea", type="companion")
    assert (
        recovery.total(None, character, state, days=7).total
        == recovery.total(None, plain, state, days=7).total
    )


def test_an_aging_condition_counts_on_a_grogs_aging_score() -> None:
    character = Character(id="g", name="Gunn", type="grog")
    plain = grog_aging.aging_score(character, 50, 0)
    character.conditions.append(
        _held("Weight of Years", Modifier("aging_roll", amount=2))
    )
    assert grog_aging.aging_score(character, 50, 0) == plain + 2


#: The files that may still read a character's Virtues without their
#: Conditions, how many times, and why. Every other total goes through
#: rules.scores.sources, so a Condition counts on it.
_VIRTUES_ALONE = {
    "rules/scores.py": (3, "defines the source, builds sources() from it, Puissant"),
    "rules/bjornaer.py": (1, "a heartbeast's Size Virtues, taken back off"),
    "rules/derived.py": (2, "pairs it with the Conditions; a heartbeast's Soak"),
    "rules/casting.py": (1, "fatigue_levels takes a bare Virtue list"),
    "rules/certamen.py": (1, "an Art Deficiency's halving, a Virtue's alone"),
    "rules/childhood.py": (1, "Size from Virtues as a child grows"),
    "rules/covenfolk.py": (1, "the Gift's loyalty, from Gift Virtues"),
}


def test_no_total_reads_virtues_without_conditions_unless_listed() -> None:
    package = Path(scores.__file__).parent.parent
    found = {
        path.relative_to(package).as_posix(): path.read_text(encoding="utf-8").count(
            "character_source("
        )
        for path in package.rglob("*.py")
    }
    assert {name: count for name, count in found.items() if count} == {
        name: count for name, (count, _why) in _VIRTUES_ALONE.items()
    }


def test_a_troupes_condition_can_change_the_season_totals() -> None:
    from ars_magica_manager.forms.spell_effects import CONDITION_TOTALS

    assert {"lab_total", "study_total", "recovery", "aging_roll"} <= set(
        CONDITION_TOTALS
    )


def _passing(name: str, modifier: Modifier, duration: str) -> Condition:
    held = _held(name, modifier)
    held.duration = duration
    return held


@pytest.mark.parametrize(
    "duration", ["Momentary", "Concentration", "Diameter", "Sun", "Moon"]
)
def test_a_condition_that_cannot_last_the_season_stays_off_its_totals(
    duration: str,
) -> None:
    saga, magus, laboratory = _lab_saga()
    plain_study = study.season_of_study(
        magus, "Creo", 10, activity="reading", is_art=True
    )
    plain_botch = experiment.botch_dice(magus, 1, 3)
    magus.conditions += [
        _passing("Blessing", Modifier("lab_total", amount=3), duration),
        _passing(
            "Fiery", Modifier("art_score_effective", amount=2, target="Ignem"), duration
        ),
        _passing(
            "Clear",
            Modifier("ability_score_effective", amount=1, target="Magic Theory"),
            duration,
        ),
        _passing("Hornet Fire", Modifier("botch_dice", amount=2), duration),
        _passing("Keen Eyes", Modifier("study_total", amount=2), duration),
    ]
    assert _lab(saga, magus, laboratory) == 27
    assert experiment.botch_dice(magus, 1, 3) == plain_botch
    found = study.season_of_study(magus, "Creo", 10, activity="reading", is_art=True)
    assert found.advancement_total == plain_study.advancement_total


def test_a_short_condition_kept_up_counts_on_the_season() -> None:
    saga, magus, laboratory = _lab_saga()
    held = _passing("Blessing", Modifier("lab_total", amount=3), "Sun")
    held.kept_up = True
    magus.conditions.append(held)
    assert _lab(saga, magus, laboratory) == 27 + 3


def test_a_condition_on_magic_theory_raises_the_shape_and_material_cap() -> None:
    _, magus, _ = _lab_saga()
    magus.conditions.append(
        _held(
            "Clear Mind",
            Modifier("ability_score_effective", amount=3, target="Magic Theory"),
        )
    )
    assert lab.shape_material_cap(magus, saga=None) == 5 + 3


def test_a_study_condition_line_is_marked_as_a_condition() -> None:
    _, magus, _ = _lab_saga()
    magus.conditions.append(_held("Keen Eyes", Modifier("study_total", amount=2)))
    found = study.season_of_study(magus, "Creo", 10, activity="reading", is_art=True)
    assert next(line for line in found.lines if line.label == "Keen Eyes").source == (
        conditions.KIND
    )


def test_the_lab_tab_finds_the_shared_terms_past_a_condition_named_intelligence() -> (
    None
):
    saga, magus, laboratory = _lab_saga()
    magus.conditions.append(
        _held("Intelligence", Modifier("art_score_effective", amount=2, target="Creo"))
    )
    base = lab_planning.base_lab_total_text(saga, laboratory, magus)
    assert base.splitlines()[0].startswith("Int ")
    assert len([line for line in base.splitlines() if line.startswith("Int ")]) == 1
