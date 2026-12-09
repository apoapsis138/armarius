"""The Meeting page's details panel (meeting.step_text) for each kind of
step once it is held, and the line kept under a step's form as it is
filled in (its live line): the roll call, a hearing and its vote, the
treasury, the Closing, a Praeco's succession, the next host by lot, and a
custom's plain step with only a note."""

from __future__ import annotations

import random
from typing import Any

import pytest
from support import everything_saga

from ars_magica_manager import meeting, meeting_run, table_rolls
from ars_magica_manager.commands import Form
from ars_magica_manager.models import Saga, Tribunal


@pytest.fixture(autouse=True)
def _seeded(monkeypatch: pytest.MonkeyPatch) -> None:
    """The debates' dice and the meeting's draws the same every run."""
    monkeypatch.setattr(table_rolls, "plain_source", lambda: random.Random(3))
    monkeypatch.setattr(meeting, "rng", lambda: random.Random(7))


def _tribunal(saga: Saga, ident: str) -> Tribunal:
    found = saga.tribunal(ident)
    assert found is not None
    return found


def _open(saga: Saga, tribunal: Tribunal) -> None:
    """The meeting opened with Hold Tribunal, its roll call as it stands."""
    form = meeting.hold(saga, tribunal)
    assert isinstance(form, Form)
    form.apply(_as_it_stands(form))
    assert tribunal.meeting is not None


def _to_the_closing(saga: Saga, tribunal: Tribunal) -> None:
    """The meeting opened and each step held as Quick hold holds it, up to
    the Closing."""
    _open(saga, tribunal)
    assert tribunal.meeting is not None
    while type(meeting.current(tribunal, tribunal.meeting)) is not meeting.Closing:
        meeting_run.hold_step(saga, tribunal)


def _details(saga: Saga, tribunal: Tribunal) -> dict[str, str]:
    """Each step's details panel, by the step's title."""
    assert tribunal.meeting is not None
    return {
        step.title: meeting.step_text(saga, tribunal, i)
        for i, step in enumerate(meeting.steps(tribunal, tribunal.meeting))
    }


def _form(saga: Saga, tribunal: Tribunal, title: str) -> Form:
    assert tribunal.meeting is not None
    step = next(
        s for s in meeting.steps(tribunal, tribunal.meeting) if s.title == title
    )
    form = meeting.step_form(saga, tribunal, step)
    assert isinstance(form, Form)
    return form


def _as_it_stands(form: Form, **changes: Any) -> dict[str, Any]:
    return {f.key: f.value for f in form.fields() if f.kind != "info"} | changes


def test_the_details_say_what_each_held_step_of_the_rhine_meeting_worked_out():
    saga = everything_saga()
    rhine = _tribunal(saga, "rhine")
    _to_the_closing(saga, rhine)
    details = _details(saga, rhine)
    roll = details["The roll call and proxies"]
    assert "The First Day, held" in roll
    assert "[$label]Present:[/] 4 votes, 1 by proxy" in roll
    assert "[$label]Quorum:[/] 4 magi from 2 covenants, and no Quaesitor" in roll
    assert "[$label]The debate:[/]" in details["Fengheld v. Keep"]
    assert (
        "[$label]The vote:[/] For 3, against 1: it is carried."
        in details["The vote: Fengheld v. Keep"]
    )
    treasury = details["Treasury and vis"]
    assert "[$label]Silver in hand:[/] 30 pounds" in treasury
    assert "[$label]Loans out:[/] 10 pounds" in treasury
    closing = details["Closing"]
    assert "The Third Day, to come" in closing
    assert "Closing ends the meeting: 2 cases with a ruling are decided" in closing


def test_a_vote_not_yet_cast_has_nothing_to_show():
    saga = everything_saga()
    rhine = _tribunal(saga, "rhine")
    _open(saga, rhine)
    details = _details(saga, rhine)
    assert "Hold it with Hold step." in details["The vote: Fengheld v. Keep"]


def test_the_treasury_names_the_loans_that_fall_due_at_the_meeting():
    saga = everything_saga()
    rhine = _tribunal(saga, "rhine")
    _open(saga, rhine)
    assert rhine.meeting is not None
    loan = next(e for e in rhine.treasury if e.kind == "loan")
    loan.due_year = rhine.meeting.get("year")
    loan.paid = False
    assert "[$label]Loans due:[/]" in _details(saga, rhine)["Treasury and vis"]


def test_a_succession_names_the_praeco_or_says_the_seat_is_vacant():
    saga = everything_saga()
    normandy = _tribunal(saga, "normandy")
    _to_the_closing(saga, normandy)
    assert (
        "[$label]Praeco:[/] vacant"
        in _details(saga, normandy)["The Praeco's succession"]
    )
    elder = next(c for c in saga.characters if c.type == "magus")
    normandy.praeco_id = elder.id
    shown = _details(saga, normandy)["The Praeco's succession"]
    assert f"[$label]Praeco:[/] {elder.name}" in shown


def test_the_next_host_drawn_by_lot_is_named_once_drawn():
    saga = everything_saga()
    normandy = _tribunal(saga, "normandy")
    for covenant in saga.covenants:
        covenant.tribunal_id = "normandy"
    _to_the_closing(saga, normandy)
    assert normandy.meeting is not None
    host = saga.covenant((normandy.meeting.get("host") or {}).get("id"))
    assert host is not None
    shown = _details(saga, normandy)["The next host, by lot"]
    assert f"[$label]Next host:[/] {host.name}" in shown


def test_a_customs_plain_step_shows_its_note_and_has_no_live_line():
    saga = everything_saga()
    normandy = _tribunal(saga, "normandy")
    _to_the_closing(saga, normandy)
    tourney = _form(saga, normandy, "Tourney")
    assert tourney.live is not None
    assert tourney.live(_as_it_stands(tourney)) == ""
    tourney.apply(_as_it_stands(tourney, note="Sir Godfrey's magus won the joust."))
    shown = _details(saga, normandy)["Tourney"]
    assert "Sir Godfrey's magus won the joust." in shown


def test_the_votes_live_line_follows_the_leanings():
    saga = everything_saga()
    rhine = _tribunal(saga, "rhine")
    _to_the_closing(saga, rhine)
    vote = _form(saga, rhine, "The vote: Fengheld v. Keep")
    assert vote.live is not None
    assert vote.live(_as_it_stands(vote)) == "For 3, against 1: it is carried"
