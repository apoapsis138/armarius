"""The desktop's case panel (Houses of Hermes: Societates pp. 90-92): the
Tribunal's Meeting chapter shows the case in hand in one panel under the
Hall, with its debate as rows. Roll the debate plays it there, Edit opens
the hearing, Next round and End debate play a debate under way round by
round, and Hold the vote holds the vote; each clicked as the user does
(answered without showing the dialogs, gui_steps.answering)."""

from __future__ import annotations

import os
import random
from typing import Any

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, open_chapter, section_buttons
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QTableView
from support import everything_saga
from test_meeting_case_panel import TWO_ROUNDS, _heard, _to_the_hearing, _to_the_vote
from test_meeting_debate import _dice

from ars_magica_manager import meeting, players, seat, storage, table_rolls
from ars_magica_manager.gui import hall as gui_hall
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui import tribunal as gui_tribunal
from ars_magica_manager.gui.tribunal import TribunalPage
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Player, Saga


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _saved_at_the_hearing() -> tuple[Saga, str]:
    """The Rhine opened, its first case's hearing in hand and not saved."""
    saga = everything_saga()
    rhine = _to_the_hearing(saga)
    storage.save_saga(saga)
    return saga, rhine.cases[0].title


def _debating() -> tuple[Saga, str]:
    """The Rhine's first hearing saved between Ana and Bero, its debate
    begun and the evening stopped before round 1."""
    saga = everything_saga()
    rhine, case = _heard(saga, rounds=3)
    assert meeting.debate_under_way(rhine) is case
    storage.save_saga(saga)
    return saga, case.title


def _meeting_page(saga: Saga) -> tuple[MainWindow, TribunalPage]:
    window = MainWindow(saga_ids=[saga.id])
    window.open_tribunal("rhine")
    page = window.page()
    assert isinstance(page, TribunalPage)
    open_chapter(page, "Meeting")
    return window, page


def _panel(title: str) -> str:
    return f"The Case: {title}"


def _kept(saga: Saga) -> Any:
    """The Rhine as saved, its meeting open."""
    found = storage.load_saga(saga.id).tribunal("rhine")
    assert found is not None and found.meeting is not None
    return found


@pytest.fixture(autouse=True)
def _nothing_shown_yet() -> None:
    """Each test's saga has the same ids: no row is shown before it."""
    gui_tribunal.SHOWN.clear()


class Fives(random.Random):
    """A d10 that always shows 5: no die opens up or botches."""

    def randrange(self, *_args: object, **_kwargs: object) -> int:  # type: ignore[override]
        return 5


def _debate_rows(page: TribunalPage) -> int:
    """The rows the case panel's debate shows."""
    for view in page.findChildren(QTableView):
        model = view.model()
        if model.headerData(1, Qt.Orientation.Horizontal) == "The debate":
            return sum(1 for r in range(model.rowCount()) if not view.isRowHidden(r))
    return 0


def test_the_hearing_in_hand_is_a_panel_with_edit_and_roll_the_debate(
    app: object,
) -> None:
    saga, title = _saved_at_the_hearing()
    _window, page = _meeting_page(saga)
    buttons = section_buttons(page, _panel(title))
    assert list(buttons) == ["Edit", "Roll the debate"]
    headings = {label.text() for label in page.findChildren(QLabel)}
    assert not any(h.startswith("The Debate:") for h in headings)


def test_edit_on_the_panel_opens_the_hearing(app: object) -> None:
    saga, title = _saved_at_the_hearing()
    window, page = _meeting_page(saga)
    asked = answering(window, None)
    section_buttons(page, _panel(title))["Edit"].click()
    assert title in asked[0].windowTitle()


def test_roll_the_debate_plays_it_on_the_panel_and_puts_it_to_the_vote(
    app: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga, title = _saved_at_the_hearing()
    # Each side's dice fixed, rolled for me: nothing is asked.
    monkeypatch.setattr(table_rolls, "plain_source", lambda: Fives(0))
    window, page = _meeting_page(saga)
    answering(window)
    section_buttons(page, _panel(title))["Roll the debate"].click()
    rhine = _kept(saga)
    assert isinstance(meeting.current(rhine, rhine.meeting), meeting.Vote)
    lines = rhine.meeting.get("debates", {})[rhine.cases[0].id]["lines"]
    assert lines
    page = window.page()
    assert isinstance(page, TribunalPage)
    # The rows stay, and the panel now holds the vote.
    assert _debate_rows(page) == len(lines)
    assert list(section_buttons(page, _panel(title))) == ["Edit", "Hold the vote"]


def test_each_hit_pulses_its_speaker_as_its_row_shows(
    app: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga = everything_saga()
    _heard(saga, rounds=2)
    _dice(monkeypatch, *TWO_ROUNDS)
    storage.save_saga(saga)
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    title = rhine.cases[0].title
    pulsed: list[str] = []
    monkeypatch.setattr(
        gui_hall.GrandHall, "pulse_speaker", lambda _self, role: pulsed.append(role)
    )
    window, page = _meeting_page(saga)
    answering(window)
    section_buttons(page, _panel(title))["Roll the debate"].click()
    kept = _kept(saga)
    rows = meeting.debate_rows(saga, kept.meeting, kept.cases[0])
    sides = (meeting.FOR, meeting.AGAINST)
    expected = [sides[r.side] for r in rows if r.scored and r.side is not None]
    assert expected and pulsed == expected
    # Shown once, a row isn't shown (or pulsed) again.
    pulsed.clear()
    window.open_tribunal("rhine")
    page = window.page()
    assert isinstance(page, TribunalPage)
    open_chapter(page, "Meeting")
    assert pulsed == []


def test_next_round_then_end_debate_from_the_panel(
    app: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga, title = _debating()
    # Each side's dice fixed: an open-ended die rolled for me could knock a
    # side out in round 1, ending the debate with no End debate to press.
    monkeypatch.setattr(table_rolls, "plain_source", lambda: Fives(0))
    window, page = _meeting_page(saga)
    buttons = section_buttons(page, _panel(title))
    assert list(buttons) == ["Next round", "End debate", "Roll the debate"]
    # The round panel (its defaults), each side's dice rolled for me, then
    # the round's result: End debate. The vote is left to the panel.
    asked = answering(window, {}, "End debate")
    buttons["Next round"].click()
    shown = [d.windowTitle() for d in asked]
    assert shown == [f"Debate: {title}, round 1", f"Debate: {title}"]
    rhine = _kept(saga)
    assert meeting.debate_under_way(rhine) is None
    lines = rhine.meeting.get("debates", {})[rhine.cases[0].id]["lines"]
    assert lines[0].startswith("Round 1: ")
    assert lines[-1] == "The praeco ends the debate after round 1."


def test_end_debate_from_the_panel_asks_first(app: object) -> None:
    saga, title = _debating()
    window, page = _meeting_page(saga)
    asked = answering(window, "End debate")
    section_buttons(page, _panel(title))["End debate"].click()
    assert [d.windowTitle() for d in asked] == ["End debate"]
    rhine = _kept(saga)
    assert meeting.debate_under_way(rhine) is None
    lines = rhine.meeting.get("debates", {})[rhine.cases[0].id]["lines"]
    assert lines == ["The praeco ends the debate before its first round."]


def test_hold_the_vote_from_the_panel(
    app: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga = everything_saga()
    vote = _to_the_vote(saga, monkeypatch)
    storage.save_saga(saga)
    window, page = _meeting_page(saga)
    answering(window)
    section_buttons(page, _panel(vote.case.title))["Hold the vote"].click()
    rhine = _kept(saga)
    assert vote.key in rhine.meeting.get("done", [])


def test_a_player_seat_reads_the_panel_but_has_no_buttons(app: object) -> None:
    saga, title = _debating()
    saga.players = [Player(id="ana", name="Ana", role=players.PLAYER)]
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    assert window.saga is not None
    window.sit_as(window.saga.players[0])
    try:
        window.open_tribunal("rhine")
        page = window.page()
        assert isinstance(page, TribunalPage)
        open_chapter(page, "Meeting")
        headings = [label.text() for label in page.findChildren(QLabel)]
        assert _panel(title) in headings
        shown = {b.text().strip() for b in page.findChildren(QPushButton)}
        assert not shown & {"Next round", "End debate", "Roll the debate"}
        with pytest.raises(AssertionError, match="with buttons"):
            section_buttons(page, _panel(title))
    finally:
        seat.sign_out()
