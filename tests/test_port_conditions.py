"""Conditions at the port: what a sheet says is so of a character, what may be
switched there, and the form that saves every one of them as one change.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Berserk: p. 72
- Death Prophecy: p. 75
- Reserves of Strength: p. 106
- Motion Sickness: p. 138
- Hard travel: p. 408
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, new_saga, writer_on
from rules_kit import wound
from seat_permissions_kit import ANAS, BENS, OPEN, UNSEEN
from sources_kit import answer

from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Applied,
    SetConditions,
    SetDeathProphecyMet,
    SingleWriter,
    StopDrawingOnReserves,
)
from armarius.port import Act, SectionView, SheetView, character_sheet
from armarius.port.almanac import full_date
from armarius.port.conditions import EditConditionsForm, StopReservesForm
from armarius.port.entered_dice import EnteredDiceForm
from armarius.port.forms import ActForm, Answer, Question, Ticked
from armarius.records import Character, Condition, TakenEntry
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA = Viewer(id="ana", role="player")
BEN = Viewer(id="ben", role="player")
GUNNAR = replace(
    ANAS,
    name="Gunnar",
    known=True,
    covenant_id=None,
    travelling_hard=True,
    virtues_and_flaws=tuple(
        TakenEntry(id=each, copy_id=f"c{at}")
        for at, each in enumerate(
            ("vf_berserk", "vf_reserves_of_strength", "vf_death_prophecy")
        )
    ),
    conditions=(
        Condition(
            id="blind",
            name="Blinded",
            note="A spell.",
            last_day=replace(INFO.date, month=4, day=28),
        ),
    ),
)
EDIT = EditConditionsForm(character_id="anas")


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, GUNNAR, BENS, OPEN, UNSEEN)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        single.admit("ana", "player")
        yield single


def _asked(path: Path, form: ActForm, viewer: Viewer = ANA) -> Any:
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, CATALOG)


def _made(path: Path, form: ActForm, viewer: Viewer = ANA, **given: Answer) -> Any:
    request = _asked(path, form, viewer)
    rest = {each.key: each.now for each in request.asked(given).questions}
    return request.command(rest | given)


def _who(path: Path) -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, "anas").record


def _section(path: Path, key: str, viewer: Viewer = ANA) -> SectionView:
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, viewer, "anas", CATALOG)
    assert sheet is not None
    return next(each for each in sheet.sections if each.key == key)


def _flip(path: Path, name: str, viewer: Viewer = ANA) -> Act:
    listed = _section(path, "toggles", viewer).entries
    return next(act for each in listed if each.cells[0] == name for act in each.acts)


def _own(path: Path) -> Question:
    questions = _asked(path, EDIT).asked().questions
    return next(each for each in questions if each.key == "own")


def test_a_sheet_says_what_is_so_of_them(path: Path):
    """DE pp. 72, 408."""
    shown = _section(path, "conditions")
    assert [each.cells for each in shown.entries] == [
        ("Travelling Hard",),
        ("Blinded",),
    ]
    hard, blind = (each.details for each in shown.entries)
    assert hard is not None and blind is not None
    assert hard.subtitle == "Rest and travel"
    assert hard.description == "Costs one Long-Term Fatigue level each day."
    assert (blind.subtitle, blind.description) == ("Until 28 April 1220", "A spell.")
    assert [each.label for each in shown.acts] == ["Edit Conditions"]
    switches = _section(path, "toggles")
    assert [each.cells for each in switches.entries] == [
        ("Not Resting", "Off"),
        ("Travelling Hard", "On"),
        ("Berserk", "Off"),
        ("Reserves of Strength", "Off"),
    ]
    berserk = switches.entries[2].details
    assert berserk is not None and berserk.subtitle == "Minor, General Virtue"
    # Another player reads it all and switches none of it.
    others = _section(path, "toggles", BEN)
    assert [each.cells for each in others.entries] == [
        each.cells for each in switches.entries
    ]
    assert not any(each.acts for each in others.entries)
    assert not _section(path, "conditions", BEN).acts
    assert _asked(path, EDIT, BEN) is None


def test_whether_their_death_may_come_is_the_storyguides_alone(
    path: Path, writer: SingleWriter
):
    """DE p. 75."""
    met = _section(path, "conditions", DESKTOP).acts[1]
    assert met.label == "Death Prophecy Met"
    command = _made(path, met.form, DESKTOP)
    assert isinstance(command, SetDeathProphecyMet)
    assert _asked(path, met.form, ANA) is None
    assert isinstance(answer(writer, command), Applied)
    after = _section(path, "conditions", DESKTOP).acts
    assert [each.label for each in after] == [
        "Edit Conditions",
        "Death Prophecy Not Met",
    ]
    assert [each.label for each in _section(path, "conditions").acts] == [
        "Edit Conditions"
    ]


def test_the_form_saves_every_condition_as_one_change(path: Path, writer: SingleWriter):
    asked = _asked(path, EDIT).asked()
    assert [(each.group, each.of) for each in asked.questions[:-1]] == [
        ("Rest and Travel", "Not Resting"),
        ("Rest and Travel", "Travelling Hard"),
        ("Virtues and Flaws", "Berserk"),
        ("Virtues and Flaws", "Reserves of Strength"),
    ]
    own = _own(path)
    assert [(each.name, each.note) for each in own.blocks] == [
        ("Blinded", "until 28 April 1220")
    ]
    assert own.new is not None
    assert isinstance(own.now, tuple)
    (blinded,) = own.now
    deaf = replace(
        own.new, answers=(("name", " Deaf "), ("note", ""), ("last_day", ""))
    )
    longer = replace(
        blinded,
        answers=(("name", "Blinded"), ("note", "A spell."), ("last_day", "1 May 1220")),
    )
    given: dict[str, Answer] = {
        "travelling_hard": False,
        "own": (longer, deaf),
        "state berserk": True,
    }
    command = _made(path, EDIT, ANA, **given)
    assert isinstance(command, SetConditions)
    assert isinstance(answer(writer, command), Applied)
    who = _who(path)
    assert (who.travelling_hard, who.states) == (False, ("berserk",))
    assert [(each.name, each.last_day) for each in who.conditions] == [
        ("Blinded", replace(INFO.date, month=5, day=1)),
        ("Deaf", None),
    ]
    assert who.conditions[0].id == "blind"
    # The sheet it was opened from is no longer what stands.
    assert not isinstance(answer(writer, command), Applied)


@pytest.mark.parametrize(
    ("said", "problem"),
    [
        ((("name", " "),), "Name the Condition."),
        ((("name", "x" * 101),), "A Condition's name is too long."),
        ((("name", "Deaf"), ("note", "x" * 501)), "A Condition's note is too long."),
        (
            (("name", "Deaf"), ("last_day", "soon")),
            "Type a day of the calendar, such as 18 June 1220.",
        ),
    ],
)
def test_a_condition_that_cant_be_kept_says_why(
    path: Path, said: tuple[tuple[str, Answer], ...], problem: str
):
    given = {"own": (Ticked(value="7", answers=said),)}
    assert _asked(path, EDIT).asked(given).problem == problem


def test_a_new_condition_never_stands_for_one_taken_away(path: Path):
    """Or it would be saved as that one changed."""
    own = _own(path)
    emptied = _asked(path, EDIT).asked({"own": ()}).questions[-1]
    assert emptied.new == own.new
    assert emptied.new.value not in {each.value for each in own.blocks}


def test_a_toggle_switches_at_once_but_reserves_ask_for_their_rolls(
    path: Path, writer: SingleWriter
):
    """DE p. 106."""
    assert isinstance(
        answer(writer, _made(path, _flip(path, "Not Resting").form)), Applied
    )
    assert _who(path).not_resting
    strong = _flip(path, "Reserves of Strength")
    assert isinstance(answer(writer, _made(path, strong.form)), Applied)
    assert _who(path).reserves_on
    stop = _asked(path, _flip(path, "Reserves of Strength").form)
    assert stop.title == "Reserves of Strength: Gunnar"
    assert stop.asked().says == (
        "The feat is over. Gunnar makes two Fatigue rolls, and can't draw on it "
        "again today."
    )
    # Off in the form, with something else changed too, asks for them as well.
    both = _made(path, EDIT, reserves=False, not_resting=False)
    assert isinstance(both, StopReservesForm)
    command = _made(path, both)
    assert isinstance(command, StopDrawingOnReserves)
    done = answer(writer, command)
    assert isinstance(done, Applied) and len(done.rolls) == 2
    who = _who(path)
    assert not who.reserves_on and not who.not_resting
    assert _flip(path, "Reserves of Strength").why_not == "Used today"
    fixed = next(
        each for each in _asked(path, EDIT).asked().questions if each.key == "reserves"
    )
    assert fixed.fixed == "Used today"
    with pytest.raises(ValueError, match="wasn't given an answer"):
        _made(path, EDIT, reserves=True)


def test_reserves_ask_for_the_dice_of_both_their_rolls(tmp_path: Path):
    """DE pp. 106, 403: the level the first costs is against the second."""
    who = replace(GUNNAR, reserves_on=True, stamina=0, short_term_fatigue=1)
    path = new_saga(tmp_path, who, info=replace(INFO, who_rolls="every"))
    stop = _flip(path, "Reserves of Strength", DESKTOP).form
    dice = _made(path, stop, DESKTOP)
    assert isinstance(dice, EnteredDiceForm)
    form = _asked(path, dice, DESKTOP)
    faces = {"stress_face_0": "2"}
    assert [each.key for each in form.asked(faces).questions] == [
        "stress_face_0",
        "stress_2_face_0",
    ]
    command = form.command({**faces, "stress_2_face_0": "3"})
    with writer_on(path) as writer:
        done = answer(writer, command)
        assert isinstance(done, Applied)
        told = dice.outcome.tell(done).words
        assert told.count("One Fatigue level is lost.") == 2
        assert "Fatigue Total 0 = 2" in told and "Fatigue Total -1 = 2" in told
        # Made of a character since changed, it isn't asked at all.
        again = StopReservesForm(character_id="anas", version=1)
        assert _asked(path, again, DESKTOP) is None


def test_the_header_names_what_weighs_on_them_the_worst_first(tmp_path: Path):
    weary = replace(
        GUNNAR, wounds=(wound("Medium"),), short_term_fatigue=2, not_resting=True
    )
    down = replace(
        weary,
        id="down",
        wounds=(wound("Incapacitating"),),
        conditions=(),
        travelling_hard=False,
    )
    creating = replace(weary, id="creating", play_state="In Creation")
    dead = replace(weary, id="dead", dead_on=INFO.date, death_cause="injury")
    path = new_saga(tmp_path, weary, down, creating, dead)

    def headed(character_id: str) -> tuple[SheetView, list[tuple[str, str]]]:
        with SagaReader.open(path) as saga:
            sheet = character_sheet(saga, BEN, character_id, CATALOG)
        assert sheet is not None
        return sheet, [(each.words, each.tone) for each in sheet.labels]

    assert headed("anas")[1] == [
        ("-4 to rolls", "danger"),
        ("Not Resting", "warning"),
        ("Travelling Hard +1 more", "warning"),
    ]
    assert headed("down")[1][0] == ("Incapacitated", "danger")
    assert headed("creating")[1] == []
    sheet, labels = headed("dead")
    assert labels == [("Dead", "danger")] and sheet.is_dead
    assert sheet.subtitle.endswith(f"Died {full_date(INFO.date)}")
