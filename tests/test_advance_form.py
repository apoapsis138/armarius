"""The Advance Time question (forms/advance.advance_season): how far to
advance, and a list of who the season moves, by name, to look at first,
planned, and the storyguide's given the saga's default; Show opens one."""

from __future__ import annotations

import random
from typing import cast

from ars_magica_manager import references
from ars_magica_manager.commands import Confirm, Form, Go, Then
from ars_magica_manager.form_spec import DialogField, RosterSection
from ars_magica_manager.forms import advance as advance_forms
from ars_magica_manager.markup import PROBLEM_GLYPH, TODO_GLYPH
from ars_magica_manager.models import Saga
from tests.test_advance_list import _saga
from tests.test_season_dice import _vis_saga


def _fields(saga: Saga) -> tuple[Form, dict[str, DialogField]]:
    form = advance_forms.advance_season(saga)
    return form, {f.key: f for f in form.fields()}


def test_advance_time_asks_how_far_and_cancel_is_the_safe_default():
    form, fields = _fields(_saga())
    assert form.title == "Advance Time"
    assert form.save_label == "Advance"
    assert form.cancel_by_default
    through = fields["through"]
    assert through.kind == "select"
    assert through.label == "Advance from [b]Spring 1220[/b], through"
    assert through.value == "1"
    assert [label for label, _ in through.options] == [
        "Summer 1220",
        "Autumn 1220",
        "Winter 1220",
        "Spring 1221",
        "Summer 1221",
        "Autumn 1221",
        "Winter 1221",
        "Spring 1222",
    ]


def test_the_list_is_headed_by_who_to_look_at_first():
    roster = _fields(_saga())[1]["roster"]
    assert roster.kind == "roster"
    sections = cast(tuple[RosterSection, ...], roster.value)
    assert [s.heading for s in sections] == [
        "To look at first (2)",
        "Planned (1)",
        "Storyguide characters, nothing planned (1)",
    ]
    horst, corvinus = sections[0].rows
    assert (horst.mark, horst.name, horst.type) == (PROBLEM_GLYPH, "Horst", "companion")
    assert horst.words.startswith("[b]can't be carried out[/b]: Read")
    assert (corvinus.mark, corvinus.show) == (TODO_GLYPH, "")
    assert corvinus.words == (
        "[b]nothing planned[/b]; given Work / Exposure in Magic Theory, "
        "and asked about next"
    )
    (murion,) = sections[1].rows
    assert (murion.mark, murion.name, murion.show) == ("", "Murion", "")
    assert murion.words.startswith("Work / Exposure: Magic Theory")
    # The storyguide's are each shown on their own, their type left out.
    (tandaline,) = sections[2].rows
    assert (tandaline.type, tandaline.show) == ("", "ta")
    assert tandaline.words == "[i]given Work / Exposure in Magic Theory[/i]"


def test_a_season_given_nothing_says_so_plainly():
    saga = _saga()
    saga.unplanned_magi = "nothing"
    sections = cast(tuple[RosterSection, ...], _fields(saga)[1]["roster"].value)
    words = {row.name: row.words for s in sections for row in s.rows}
    assert words["Corvinus"] == "[b]nothing planned[/b], and asked about next"
    assert words["Tandaline"] == "[i]nothing this season[/i]"


def test_the_new_year_note_shows_once_a_winter_is_played():
    form = advance_forms.advance_season(_saga())  # Spring
    assert form.live is not None
    assert form.live({"through": "3"}) == ""  # through Winter, not played
    assert form.live({"through": "4"}).startswith("A new year:")


def test_an_empty_section_is_left_out():
    saga = _saga()
    saga.characters = [c for c in saga.characters if c.id in {"mu", "gu"}]
    sections: tuple[RosterSection, ...] = _fields(saga)[1]["roster"].value  # type: ignore[assignment]
    assert [s.heading for s in sections] == ["Planned (1)"]


def _through(saga: Saga, through: str) -> tuple[list[str], int, object]:
    """Advance `through` with every question answered as it stands: the
    titles asked, how many times a season was kept before the next, and
    what it ended with."""
    form = advance_forms.advance_season(saga, rng=lambda: random.Random(1))
    step = form.apply({"through": through, "roster": None})
    asked: list[str] = []
    kept = 0
    while isinstance(step, (Form, Then)):
        if isinstance(step, Then):
            kept += 1
            step = step.step
            continue
        asked.append(step.title)
        step = step.apply({f.key: f.value for f in step.fields() if f.kind != "info"})
    return asked, kept, step


def test_through_plays_every_season_up_to_the_one_chosen():
    saga = _saga()
    _asked, kept, end = _through(saga, "3")
    assert (saga.current_season, saga.current_year) == ("Winter", 1220)
    assert isinstance(end, advance_forms.Played)
    # Each season is kept before the next is played, so Undo Last Season
    # undoes only the last.
    assert kept == 2
    assert end.message.startswith("It is now Summer 1220.")
    assert end.message.count("It is now") == 3
    assert "It is now Winter 1220." in end.message


def test_a_question_mid_way_still_asks():
    # Corvinus has nothing planned each season, so each season asks.
    asked = _through(_saga(), "2")[0]
    assert asked.count("Unplanned Seasons") == 2


def test_letting_the_app_roll_the_dice_mid_way_goes_on_through():
    saga = _vis_saga()
    form = advance_forms.advance_season(saga, rng=lambda: random.Random(1))
    step = form.apply({"through": "2", "roster": None})
    rolled = 0
    while not isinstance(step, advance_forms.Played):
        if isinstance(step, Then):
            step = step.step
        elif isinstance(step, Confirm) and step.others:
            rolled += 1  # "The app rolls them"
            step = step.others[0].apply()
        elif isinstance(step, Confirm):
            step = step.apply()
        else:
            assert isinstance(step, Form)
            step = step.apply(
                {f.key: f.value for f in step.fields() if f.kind != "info"}
            )
    assert rolled >= 1
    assert (saga.current_season, saga.current_year) == ("Autumn", 1220)


def test_show_opens_the_person_instead_of_advancing():
    saga = _saga()
    form = advance_forms.advance_season(saga)
    shown = form.apply({"through": "1", "roster": "ta"})
    assert shown == Go(references.ref(saga.character("ta")))
    assert (saga.current_season, saga.current_year) == ("Spring", 1220)
