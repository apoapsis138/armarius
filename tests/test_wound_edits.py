"""Adding and healing one wound at a click, on a character, a familiar and
a creature: any number of wounds of any kind, no cap (DE pp. 404-405).
Healing takes a plain wound first and leaves no old state behind."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from ars_magica_manager import health_edits
from ars_magica_manager.commands import (
    CANCELLED,
    Act,
    Cancelled,
    Confirm,
    Finished,
    Form,
    Question,
    drive,
)
from ars_magica_manager.forms import character as character_forms
from ars_magica_manager.forms import creature as creature_forms
from ars_magica_manager.forms import familiar as familiar_forms
from ars_magica_manager.models import (
    Character,
    Creature,
    Familiar,
    Saga,
    Wounds,
    WoundState,
)
from ars_magica_manager.rules import body, derived

Record = Character | Familiar | Creature


def _character(wounds: Wounds) -> Record:
    return Character(id="c", name="Bjorn", type="grog", wounds=wounds)


def _familiar(wounds: Wounds) -> Record:
    return Familiar(id="f", character_id="c", name="Corax", wounds=wounds)


def _creature(wounds: Wounds) -> Record:
    return Creature("wolf", "Grey Wolf", wounds=wounds)


KINDS: list[Callable[[Wounds], Record]] = [_character, _familiar, _creature]


def _never_asked(question: Question) -> object:
    raise AssertionError(f"A wound click asks nothing, not {question!r}")


def _run(step: Act | None) -> None:
    assert isinstance(step, Act)
    assert isinstance(drive(step, _never_asked), Finished)


def _kept(record: Record) -> list[tuple[str, str, int]]:
    return [(s.severity, s.source, s.bonus) for s in body.states(record.wounds)]


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize(
    ("severity", "penalty"), [("light", -1), ("medium", -3), ("heavy", -5)]
)
def test_a_wound_added_then_healed(
    kind: Callable[[Wounds], Record], severity: str, penalty: int
) -> None:
    record = kind(Wounds())
    _run(health_edits.add_wound(record, severity))
    _run(health_edits.add_wound(record, severity))
    assert getattr(record.wounds, severity) == 2
    assert derived.wound_penalty(record.wounds) == 2 * penalty
    _run(health_edits.heal_wound(record, severity))
    assert getattr(record.wounds, severity) == 1
    assert derived.wound_penalty(record.wounds) == penalty
    assert _kept(record) == [(severity, "injury", 0)]


@pytest.mark.parametrize("kind", KINDS)
def test_healing_takes_a_plain_wound_before_a_recorded_one(
    kind: Callable[[Wounds], Record],
) -> None:
    record = kind(
        Wounds(
            light=3,
            states=[
                WoundState("light", "disease", 3),
                WoundState("light"),
                WoundState("light", "injury", 3),
            ],
        )
    )
    _run(health_edits.heal_wound(record, "light"))
    assert _kept(record) == [("light", "disease", 3), ("light", "injury", 3)]
    # With no plain wound left, the most recent goes.
    _run(health_edits.heal_wound(record, "light"))
    assert _kept(record) == [("light", "disease", 3)]


@pytest.mark.parametrize("kind", KINDS)
def test_a_healed_wound_leaves_no_state_for_the_next(
    kind: Callable[[Wounds], Record],
) -> None:
    record = kind(Wounds(medium=1, states=[WoundState("medium", "poison", 3)]))
    _run(health_edits.heal_wound(record, "medium"))
    _run(health_edits.add_wound(record, "medium"))
    assert _kept(record) == [("medium", "injury", 0)]


@pytest.mark.parametrize("kind", KINDS)
def test_healing_with_no_wound_of_that_kind_is_no_command(
    kind: Callable[[Wounds], Record],
) -> None:
    record = kind(Wounds(light=1))
    # Nothing to heal, so nothing to run or save.
    assert health_edits.heal_wound(record, "heavy") is None
    assert (record.wounds.light, record.wounds.heavy) == (1, 0)


def _wounds_form(record: Record) -> Form:
    if isinstance(record, Character):
        saga = Saga("s", "Saga", characters=[record])
        return character_forms.description_edits(saga, record)["Wounds"]
    if isinstance(record, Familiar):
        return familiar_forms.edits(record)["Wounds"]
    return creature_forms.health_form(record)


def _save(form: Form, **changed: object) -> None:
    values = {f.key: f.value for f in form.fields() if f.kind != "info"}
    form.apply({**values, **changed})


@pytest.mark.parametrize("kind", KINDS)
def test_the_wounds_form_lowering_a_count_drops_the_surplus_state(
    kind: Callable[[Wounds], Record],
) -> None:
    record = kind(
        Wounds(
            light=2,
            heavy=1,
            states=[
                WoundState("light", "disease", 3),
                WoundState("light"),
                WoundState("heavy", "poison", 3),
            ],
        )
    )
    # The plain Light wound goes first; the disease's stays.
    _save(_wounds_form(record), light=1, heavy=0)
    assert _kept(record) == [("light", "disease", 3)]
    # Raising the counts again brings back no old source or bonus.
    _save(_wounds_form(record), light=2, heavy=1)
    assert _kept(record) == [
        ("light", "disease", 3),
        ("light", "injury", 0),
        ("heavy", "injury", 0),
    ]


@pytest.mark.parametrize("kind", KINDS)
def test_the_wounds_form_takes_a_count_below_nothing_as_no_wounds(
    kind: Callable[[Wounds], Record],
) -> None:
    record = kind(Wounds(light=1, states=[WoundState("light", "disease", 3)]))
    _save(_wounds_form(record), light=-1)
    assert _kept(record) == []


@pytest.mark.parametrize("kind", KINDS)
def test_incapacitating_wounds_are_added_and_healed_one_at_a_time(
    kind: Callable[[Wounds], Record],
) -> None:
    record = kind(Wounds(light=1))
    record.fatigue_level = "winded"
    _run(health_edits.add_wound(record, "incapacitating"))
    assert record.wounds.incapacitated
    assert _kept(record) == [("light", "injury", 0), ("incapacitating", "injury", 0)]
    _run(health_edits.add_wound(record, "incapacitating"))
    record.wounds.crisis = 2
    _run(health_edits.heal_wound(record, "incapacitating"))
    assert (record.wounds.incapacitating, record.wounds.crisis) == (1, 2)
    _run(health_edits.heal_wound(record, "incapacitating"))
    assert not record.wounds.incapacitated
    assert record.wounds.crisis == 0
    # Not Unconscious, nor any other wound, nor the Diary (DE pp. 403-405).
    assert _kept(record) == [("light", "injury", 0)]
    assert (record.fatigue_level, record.wounds.dead) == ("winded", False)
    if isinstance(record, Character):
        assert record.diary == []


@pytest.mark.parametrize("kind", KINDS)
def test_marking_dead_asks_first(kind: Callable[[Wounds], Record]) -> None:
    record = kind(Wounds(heavy=1))
    record.fatigue_level = "weary"
    step = health_edits.toggle_dead(record, when=None)
    assert isinstance(step, Confirm)
    assert record.name in step.question
    assert step.yes_label == "Mark as Dead"
    # No: nothing changes.
    assert isinstance(drive(step, lambda _question: CANCELLED), Cancelled)
    assert not record.wounds.dead
    # Yes: Dead, and nothing else changes.
    assert isinstance(drive(step, lambda _question: True), Finished)
    assert record.wounds.dead
    assert (record.wounds.heavy, record.fatigue_level) == (1, "weary")
    if isinstance(record, Character):
        assert record.diary == []


@pytest.mark.parametrize("kind", KINDS)
def test_marking_dead_with_no_name_asks_without_one(
    kind: Callable[[Wounds], Record],
) -> None:
    record = kind(Wounds())
    record.name = ""
    step = health_edits.toggle_dead(record, when=None)
    assert isinstance(step, Confirm)
    assert step.question == "Mark as Dead?"


@pytest.mark.parametrize("kind", KINDS)
def test_clearing_dead_asks_nothing(kind: Callable[[Wounds], Record]) -> None:
    record = kind(Wounds(dead=True, incapacitated=True))
    _run(health_edits.toggle_dead(record, when=None))
    assert not record.wounds.dead
    assert record.wounds.incapacitated


@pytest.mark.parametrize("kind", KINDS)
def test_the_wounds_form_changes_the_count_and_ends_crisis_at_zero(
    kind: Callable[[Wounds], Record],
) -> None:
    record = kind(Wounds(incapacitated=True, crisis=2))
    _save(_wounds_form(record), incapacitating=3)
    assert (record.wounds.incapacitating, record.wounds.crisis) == (3, 2)
    _save(_wounds_form(record), incapacitating=1)
    assert (record.wounds.incapacitating, record.wounds.crisis) == (1, 2)
    _save(_wounds_form(record), incapacitating=0)
    assert (record.wounds.incapacitating, record.wounds.crisis) == (0, 0)
    assert not record.wounds.incapacitated
