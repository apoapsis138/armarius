"""The body's named changes (rules.body): the only code that changes a
character's wounds, a disease's place among them, bruises and the crisis
of an Incapacitating wound (DE pp. 404-407)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

import pytest

from ars_magica_manager import sheet_text, storage
from ars_magica_manager.models import Character, Disease, Saga, Wounds, WoundState
from ars_magica_manager.models.character import WoundSeverity
from ars_magica_manager.rules import body


def test_a_wound_taken_then_healed_leaves_the_body_as_it_was():
    wounds = Wounds(light=1, states=[WoundState("light", "disease", 3)])
    body.add_wound(wounds, body.Dealt("heavy", "poison", crushing=False))
    assert wounds.heavy == 1
    assert [(s.severity, s.source) for s in body.states(wounds)] == [
        ("light", "disease"),
        ("heavy", "poison"),
    ]
    body.heal_wound(wounds, "heavy")
    assert wounds.heavy == 0
    assert [(s.severity, s.bonus) for s in body.states(wounds)] == [("light", 3)]


def test_healing_takes_a_plain_wound_before_one_whose_recovery_is_under_way():
    wounds = Wounds(light=2, states=[WoundState("light", "disease", 3)])
    body.heal_wound(wounds, "light")
    assert [(s.source, s.bonus) for s in body.states(wounds)] == [("disease", 3)]


def _plain(severity: WoundSeverity) -> WoundState:
    return WoundState(severity)


@pytest.mark.parametrize(
    "wounds, severity, left",
    [
        # The last plain one of the severity goes, whatever its place.
        (
            [_plain("light"), WoundState("light", bonus=3), _plain("light")],
            "light",
            [_plain("light"), WoundState("light", bonus=3)],
        ),
        # Anything Recovery counts keeps a wound from being plain.
        (
            [
                _plain("light"),
                WoundState("light", "poison"),
                WoundState("light", days=1),
            ],
            "light",
            [WoundState("light", "poison"), WoundState("light", days=1)],
        ),
        (
            [_plain("light"), WoundState("light", first_aid=2), _plain("medium")],
            "light",
            [WoundState("light", first_aid=2), _plain("medium")],
        ),
        (
            [
                WoundState("heavy", bonus=3),
                WoundState("heavy", bonus=6),
                _plain("light"),
            ],
            "heavy",
            [WoundState("heavy", bonus=3), _plain("light")],
        ),
        ([_plain("light")], "medium", [_plain("light")]),
        ([], "light", []),
    ],
)
def test_one_wound_less_takes_the_last_plain_one_else_the_most_recent(
    wounds: list[WoundState], severity: WoundSeverity, left: list[WoundState]
) -> None:
    """The book doesn't say which wound heals; the app keeps those that
    matter for Recovery."""
    assert body.without_one(wounds, severity) == left


def test_incapacitating_wound_states_survive_a_save_round_trip() -> None:
    """A character may have any combination of wounds (DE pp. 404–405)."""
    wounds = Wounds.from_dict({"incapacitated": True, "crisis": 2})
    before = body.states(wounds)
    assert wounds.incapacitating == 1 and before[0].severity == "incapacitating"
    body.set_states(wounds, [*before, WoundState("incapacitating", "poison")])
    patient = Character(id="patient", name="Patient", type="grog", wounds=wounds)
    saga = Saga(id="saga", name="Saga", characters=[patient])
    storage.save_saga(saga)

    saved = storage.load_saga(saga.id).characters[0].wounds
    assert [(w.severity, w.source) for w in body.states(saved)] == [
        ("incapacitating", "injury"),
        ("incapacitating", "poison"),
    ]
    assert (saved.incapacitating, saved.incapacitated, saved.crisis) == (2, True, 2)
    assert "Incapacitated: 2" in sheet_text.wounds_text(saved)


@pytest.mark.parametrize(
    "fields, count", [({"incapacitated": True}, 1), ({"incapacitating": 2}, 2)]
)
def test_constructed_incapacitating_wounds_round_trip(
    fields: dict[str, Any], count: int
) -> None:
    wounds = Wounds(**fields)
    assert (wounds.incapacitating, wounds.incapacitated) == (count, True)
    assert Wounds.from_dict(asdict(wounds)) == wounds


def test_no_wound_of_a_severity_or_source_the_book_lacks():
    with pytest.raises(ValueError):
        body.add_wound(Wounds(), body.Dealt._make(("grievous", "injury", None)))
    with pytest.raises(ValueError):
        body.add_wound(Wounds(), body.Dealt._make(("light", "boredom", None)))
    with pytest.raises(ValueError):
        body.add_wound(Wounds(), body.Dealt("light", "recovery", crushing=False))


def test_the_crisis_of_an_incapacitating_wound_worsens_then_ends():
    """Each roll that neither kills nor improves: a further -1 (DE p. 405)."""
    wounds = Wounds(incapacitated=True)
    body.worsen_crisis(wounds)
    body.worsen_crisis(wounds)
    assert wounds.crisis == 2
    body.end_crisis(wounds)
    assert wounds.crisis == 0
    body.set_crisis(wounds, 4)
    assert wounds.crisis == 4


def test_death_marked_then_cleared_and_a_surgeon_bringing_them_back():
    """A successful surgical intervention: back to an Incapacitating wound
    at its crisis so far (Art & Academe p. 62)."""
    patient = Character(id="p", name="P", type="grog")
    wounds = patient.wounds = Wounds(incapacitated=True, crisis=1)
    body.die(wounds)
    assert wounds.dead
    body.clear_death(wounds)
    assert not wounds.dead
    body.die(wounds)
    body.revive(patient, crisis=3)
    assert not wounds.dead and wounds.crisis == 3


def test_heavy_and_incapacitating_wounds_from_twilight() -> None:
    """Characters can keep several Incapacitating wounds (DE pp. 404–405)."""
    wounds = Wounds(heavy=1)
    body.add_wounds(wounds, heavy=2, incapacitating=1)
    assert (wounds.heavy, wounds.incapacitating) == (3, 1)
    body.worsen_crisis(wounds)
    body.add_wounds(wounds, heavy=0, incapacitating=1)
    assert (wounds.heavy, wounds.incapacitating, wounds.crisis) == (3, 2, 1)


def test_a_disease_is_caught_and_dropped_once_cured():
    wounds = Wounds()
    cough = Disease("Coryza", "Minor")
    fever = Disease("Ague", "Serious")
    body.add_disease(wounds, cough)
    body.add_disease(wounds, fever)
    cough.level = ""
    body.drop_cured(wounds)
    assert wounds.diseases == [fever]


def test_a_bruise_taken_spent_and_taken_back():
    """Bruises and the count of those whose residual wound is already left
    (Lords of Men pp. 131-132)."""
    wounds = Wounds()
    body.add_bruise(wounds, "heavy")
    body.add_bruise(wounds, "heavy", spent=True)
    assert wounds.bruises == {"heavy": 2} and wounds.spent_bruises == {"heavy": 1}
    body.take_bruise(wounds, "heavy", spent=True)
    assert wounds.bruises == {"heavy": 1} and wounds.spent_bruises == {}
    body.take_bruise(wounds, "heavy")
    assert wounds.bruises == {}


def test_bruises_clear_away_with_what_they_spent():
    """Bruises heal within hours (Lords of Men pp. 131-132)."""
    wounds = Wounds(bruises={"light": 2}, spent_bruises={"light": 1})
    body.clear_bruises(wounds)
    assert wounds.bruises == {} and wounds.spent_bruises == {}


def test_magical_aid_is_set_then_changed_for_the_recovery_rolls():
    """Magical aid to every Recovery roll (DE p. 405)."""
    wounds = Wounds()
    body.set_aid(wounds, 9)
    assert wounds.aid == 9
    body.set_aid(wounds, 0)
    assert wounds.aid == 0


def test_a_disease_holds_worsens_then_improves_a_stage_at_a_time():
    """At or over the Stable Ease Factor +3, cumulative; short of it a stage
    worse; at or over Improvement a stage better, the +3s lost (A&A p.
    46)."""
    fever = Disease("Bloody Flux", "Serious", first_level="Serious", days=3)
    body.hold_disease(fever)
    body.hold_disease(fever)
    assert (fever.level, fever.bonus) == ("Serious", 6)
    body.worsen_disease(fever)
    assert (fever.level, fever.bonus) == ("Major", 0)
    body.hold_disease(fever)
    body.improve_disease(fever)
    assert (fever.level, fever.bonus) == ("Serious", 0)


def test_a_minor_disease_that_improves_is_cured():
    """A Minor disease with an Improvement result is cured (A&A p. 46)."""
    wounds = Wounds()
    cough = Disease("Coryza", "Minor", bonus=3)
    body.add_disease(wounds, cough)
    body.improve_disease(cough)
    assert cough.level == ""
    body.drop_cured(wounds)
    assert wounds.diseases == []


def test_a_disease_crisis_worsens_then_passes_to_major():
    """In a Crisis each roll short of the Stable Ease Factor is a cumulative
    -1; one at or over it makes it Major (A&A p. 47)."""
    plague = Disease("Apoplexy", "Critical", first_level="Critical")
    body.worsen_disease_crisis(plague)
    body.worsen_disease_crisis(plague)
    assert plague.crisis == 2
    body.pass_disease_crisis(plague)
    assert (plague.level, plague.crisis) == ("Major", 0)


def test_surgery_returns_a_worsened_disease_then_its_bonus_is_spent():
    """On a success the disease returns to its starting Severity (if it had
    worsened), clearing stale bonus/crisis, and +3 to its next Disease
    Recovery roll (A&A p. 61)."""
    stones = Disease(
        "Stones", "Critical", first_level="Serious", bonus=6, crisis=2, days=4
    )
    assert body.operate(stones) is True
    assert (stones.level, stones.bonus, stones.crisis, stones.surgery, stones.days) == (
        "Serious",
        0,
        0,
        3,
        0,
    )
    body.spend_surgery(stones)
    assert stones.surgery == 0


def test_surgery_leaves_a_disease_that_had_improved_where_it_is():
    """Only a disease that had worsened returns to its starting Severity
    (A&A p. 61)."""
    tumor = Disease("Tumor, consumptive", "Minor", first_level="Serious", days=4)
    assert body.operate(tumor) is False
    assert (tumor.level, tumor.surgery, tumor.days) == ("Minor", 3, 4)


def test_first_aid_given_then_spent_on_the_next_recovery_roll():
    """Half the chirurgeon's Chirurgy to the subsequent Wound Recovery roll
    (A&A p. 61): kept until that roll, then gone."""
    cut = WoundState("medium")
    body.give_first_aid(cut, 5)
    assert cut.first_aid == 5
    body.spend_first_aid(cut)
    assert cut.first_aid == 0


def test_holding_or_resetting_a_wound_restarts_its_recovery_time():
    held = WoundState("medium", days=20)
    body.hold_wound(held)
    assert (held.bonus, held.days) == (body.STABLE_BONUS, 0)
    timed = WoundState("light", days=3)
    body.reset_recovery_time(timed)
    assert timed.days == 0


def test_an_incapacitating_wound_worsens_no_further():
    state = WoundState("incapacitating")
    body.worsen_wound(state)
    assert state.severity == "incapacitating"


def test_a_disease_worsens_to_critical_and_no_further():
    major = Disease("Ague", "Major")
    body.worsen_disease(major)
    assert major.level == "Critical"
    body.worsen_disease(major)
    assert major.level == "Critical"


def test_with_counts_keeps_the_soak_unless_given():
    wounds = Wounds(soak=2)
    kept = body.with_counts(wounds, light=0, medium=0, heavy=0, incapacitating=0)
    assert kept.soak == 2
    given = body.with_counts(
        wounds, light=0, medium=0, heavy=0, incapacitating=0, soak=5
    )
    assert given.soak == 5


def test_with_counts_drops_states_past_the_old_counts():
    stale = WoundState("light", bonus=3)
    wounds = Wounds(light=0, states=[stale])
    kept = body.with_counts(wounds, light=1, medium=0, heavy=0, incapacitating=0)
    assert body.states(kept) == [WoundState("light")]


def test_with_counts_drops_plain_wounds_first():
    held = WoundState("medium", bonus=3)
    wounds = Wounds(medium=2, states=[WoundState("medium"), held])
    kept = body.with_counts(wounds, light=0, medium=1, heavy=0, incapacitating=0)
    assert kept.states == [held]
