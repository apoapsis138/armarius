"""A healing spell's magical aid (DE p. 406): a Condition that counts on
each Recovery roll its Duration lasts through (Purification of the
Festering Wounds, DE p. 332; the Soothing Balm of Telesphorus, Dies Irae
p. 95), the better of it and the aid entered by hand, never both."""

from __future__ import annotations

import random

import pytest
from support import everything_saga

from ars_magica_manager import catalog
from ars_magica_manager.models import (
    Character,
    Characteristics,
    Condition,
    Disease,
    Modifier,
    Saga,
    Wounds,
    WoundState,
)
from ars_magica_manager.models.traits import HEALING
from ars_magica_manager.rules import chirurgy, conditions, dice, disease, recovery
from ars_magica_manager.rules.spell_effects import AID_CONDITION
from ars_magica_manager.seasons.healing import season_healing


def _held(duration: str, amount: int = 9, **kw) -> Condition:
    return Condition(
        AID_CONDITION,
        spell_id="s",
        spell_name="Purification of the Festering Wounds",
        duration=duration,
        modifiers=[Modifier("magical_aid", amount=amount)],
        **kw,
    )


def _patient(*held: Condition, stamina: int = 0, **wounds) -> Character:
    return Character(
        id="p",
        name="Patient",
        type="grog",
        covenant_id="cov1",
        characteristics=Characteristics(stamina=stamina),
        wounds=Wounds(**wounds),
        conditions=list(held),
    )


def _aid(character: Character, severity: str, days: float | None = None) -> int:
    lines = recovery.total(None, character, WoundState(severity), days=days).lines
    return int({line.label: line.amount for line in lines}.get("Magical aid") or 0)


def test_the_catalogs_healing_spells_give_their_aid():
    """Purification +9 for a Moon (DE p. 332); the Soothing Balm +15 for a
    Sun (Dies Irae p. 95), for wounds as well as disease (errata p. 87)."""
    found = {
        s.name: [(e.kind, e.amount, e.wound) for e in s.effects]
        for s in catalog.load_spell_catalog()
    }
    assert found["Purification of the Festering Wounds"] == [(HEALING, 9, "")]
    assert found["The Soothing Balm of Telesphorus"] == [(HEALING, 15, "")]


def test_moon_aid_counts_on_a_light_wounds_roll_not_a_medium_ones():
    patient = _patient(_held("Moon"))
    assert _aid(patient, "light") == 9  # a week's interval
    assert _aid(patient, "medium") == 0  # a month outlasts the Moon


def test_aid_counts_on_the_rolls_its_duration_lasts_through():
    assert [_aid(_patient(_held("Moon")), "light", days) for days in (14, 21)] == [
        9,
        0,
    ]
    assert _aid(_patient(_held("Year")), "heavy", recovery.DAYS) == 9
    assert _aid(_patient(_held("Sun")), "light") == 0
    # Twice a day, a Sun spell recast at each sunrise and sunset counts.
    assert _aid(_patient(_held("Sun")), "incapacitating") == 9
    assert _aid(_patient(_held("Sun", kept_up=True)), "heavy", recovery.DAYS) == 9
    assert _aid(_patient(_held("Diameter")), "incapacitating") == 0
    assert _aid(_patient(_held("Momentary")), "incapacitating") == 0


def test_the_better_aid_counts_not_both():
    patient = _patient(_held("Moon", 9), _held("Year", 6))
    patient.wounds.aid = 3
    assert _aid(patient, "light") == 9
    patient.wounds.aid = 12  # a Zenodochium's, entered by hand
    assert _aid(patient, "light") == 12


def test_disease_and_first_aid_count_the_spells_aid():
    patient = _patient(_held("Moon"))
    weekly = Disease("Coryza", level="Minor", interval="week")
    monthly = Disease("Ague", level="Minor", interval="month")

    def aid(found) -> int:
        return int(
            {line.label: line.amount for line in found.lines}.get("Magical aid") or 0
        )

    assert aid(disease.recovery_total(None, patient, weekly, 0)) == 9
    assert aid(disease.recovery_total(None, patient, monthly, 0)) == 0
    medic = Character(id="m", name="Medicus", type="companion", covenant_id="cov1")
    assert aid(chirurgy.first_aid_total(None, patient, medic)) == 9


def _shows(*values: int):
    shown = list(values)

    def stress(rng, botch_dice=1, *, saga=None):
        value = shown.pop(0)
        return dice.DieResult(value, (value % 10,))

    return stress


def test_a_season_counts_moon_aid_through_the_fourth_week(monkeypatch):
    # The spell holds on days 7 through 28, then ends before the next roll.
    patient = _patient(_held("Moon"), stamina=-9, light=1)
    monkeypatch.setattr(dice, "stress_die", _shows(4, 4, 2, 2, 2, 5, 5))
    played = recovery.season(None, patient, random.Random())
    assert played.rolls[:4] == [
        "Day 7: Light wound holds (+3 to its next rolls) (4)",
        "Day 14: Light wound holds (+3 to its next rolls) (7)",
        "Day 21: Light wound holds (+3 to its next rolls) (8)",
        "Day 28: Light wound heals (11)",
    ]


def test_moon_aid_holds_until_its_elapsed_duration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Moon Duration ends after 28 days on the recovery clock (DE p. 304)."""
    moon = _held("Moon")
    patient = _patient(moon, stamina=-9, light=1)
    ring = Condition("Ring ward", duration="Ring")
    patient.conditions.append(ring)
    saga = everything_saga()
    saga.characters = [patient]
    monkeypatch.setattr(dice, "stress_die", _shows(5, 5, 2, 5))

    recovery.advance_recovery(saga, patient, 21, random.Random())
    assert moon.days == 21 and patient.conditions == [moon, ring]
    saga.season_day = 21
    played = recovery.advance_recovery(saga, patient, 7, random.Random())
    assert patient.conditions == [ring]
    assert played.rolls[-1] == f"Day 28: {moon.name} ends (Moon)."


def test_aid_cast_partway_through_an_interval_misses_that_roll(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The spell must hold for the whole interval (DE p. 406)."""
    patient = _patient(stamina=-9, light=1)
    saga = Saga(id="s", name="S", characters=[patient])
    monkeypatch.setattr(dice, "stress_die", _shows(5))

    recovery.advance_recovery(saga, patient, 3, random.Random())
    patient.conditions.append(_held("Moon"))
    saga.season_day = 3
    played = recovery.advance_recovery(saga, patient, 4, random.Random())

    assert played.rolls == ["Day 7: Light wound worsens (-4)"]


def test_a_diseases_roll_on_the_clock_counts_only_aid_held_its_interval():
    moon = _held("Moon")
    patient = _patient(moon)
    weekly = Disease("Coryza", level="Minor", interval="week")

    def aid() -> int:
        found = disease.recovery_total(None, patient, weekly, 0, elapsed=True)
        return int(
            {line.label: line.amount for line in found.lines}.get("Magical aid") or 0
        )

    moon.days = 4
    assert aid() == 0
    moon.days = 7
    assert aid() == 9


def test_the_balm_counts_all_season_only_when_kept_up(monkeypatch):
    """The Soothing Balm (Sun, +15) reapplied at each sunrise and sunset
    (Dies Irae p. 95): kept up, it counts on every weekly roll; cast once,
    it is gone before the first."""
    for kept_up, worsens in ((True, False), (False, True)):
        patient = _patient(_held("Sun", 15, kept_up=kept_up), stamina=-15, light=1)
        monkeypatch.setattr(dice, "stress_die", _shows(*[5] * 13))
        played = recovery.season(None, patient, random.Random())
        verdict = next(line for line in played.rolls if "Light wound" in line)
        assert ("worsens" in verdict) is worsens
        if kept_up:
            assert not any("worsens" in roll for roll in played.rolls[:3])


def test_any_aid_holding_now_counts_on_first_aid():
    """First aid is rolled at once, so a spell's aid of any Duration that
    still holds counts on it."""
    patient = _patient(_held("Concentration", 6))
    assert conditions.magical_aid(patient, 0) == 6
    assert conditions.magical_aid(patient, recovery.HALF_DAY) == 0


def test_casting_the_spell_again_keeps_its_aid_kept_up():
    """Recasting is what Kept up stands for: the new casting stays kept up."""
    patient = _patient(_held("Moon", kept_up=True))
    again = _held("Moon")
    conditions.refresh(patient, again)
    assert patient.conditions == [again] and again.kept_up


def test_the_seasons_end_ends_short_durations_and_counts_a_years_seasons():
    saga = everything_saga()
    patient = saga.characters[0]
    patient.wounds = Wounds()
    sun, moon, kept = _held("Sun"), _held("Moon"), _held("Moon", kept_up=True)
    year, last = _held("Year"), _held("Year", seasons_held=3)
    virtue = Condition("Ríastradh", virtue_id="vf", duration="Sun")
    diameter = _held("Diameter")
    patient.conditions = [sun, moon, kept, year, last, virtue, diameter]
    season_healing(saga, random.Random(2))
    assert patient.conditions == [kept, year, virtue]
    assert year.seasons_held == 1
    entry = patient.diary[-1]
    assert entry.activity == "Recovery"
    assert entry.details.count(f"{AID_CONDITION} ends") == 4
    assert "(Moon)" in entry.details and "(Year)" in entry.details
    assert conditions.AID_SOURCE in entry.details  # Durations, DE p. 304
