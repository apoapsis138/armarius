"""The desktop's debate under way (Houses of Hermes: Societates pp.
90-92): the Tribunal's Meeting chapter shows The Debate with the rounds so
far, and its Next round and End debate buttons play the next round and end
it, clicked as the user does (answered without showing the dialogs,
gui_steps.answering)."""

from __future__ import annotations

import os
import random
from typing import Any

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, open_chapter, section_buttons
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from support import everything_saga

from ars_magica_manager import meeting, players, seat, storage, table_rolls
from ars_magica_manager.commands import Form, Then, drive
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.tribunal import TribunalPage
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Player, Saga

ANA, BERO = meeting.AS_ENTERED + "Ana", meeting.AS_ENTERED + "Bero"


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _values(form: Form, **changes: Any) -> dict[str, Any]:
    values = {f.key: f.value for f in form.fields() if f.kind != "info"}
    values.update(changes)
    return values


def _debating() -> tuple[Saga, str]:
    """The Rhine's first hearing saved between Ana and Bero with no levels
    lost, its debate begun and the evening stopped before round 1."""
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    opening = drive(meeting.hold(saga, rhine), lambda q: _values(q))  # type: ignore[arg-type]
    assert isinstance(opening, Then)
    drive(opening.step, lambda q: _values(q))  # type: ignore[arg-type]
    case = rhine.cases[0]
    step = next(
        s
        for s in meeting.steps(rhine, rhine.meeting or {})
        if s.key == f"case:{case.id}"
    )
    form = meeting.step_form(saga, rhine, step)
    form.apply(_values(form, prosecutor=ANA, defender=BERO, rounds=3))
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


class Fives(random.Random):
    """A d10 that always shows 5: no die opens up or botches."""

    def randrange(self, *_args: object, **_kwargs: object) -> int:  # type: ignore[override]
        return 5


def test_next_round_then_end_debate_from_the_meeting_page(
    app: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga, title = _debating()
    # Each side's dice fixed: an open-ended die rolled for me could knock a
    # side out in round 1, ending the debate with no End debate to press.
    monkeypatch.setattr(table_rolls, "plain_source", lambda: Fives(0))
    window, page = _meeting_page(saga)
    heading = f"The Debate: {title}"
    # The round panel (its defaults), each side's dice rolled for me, then
    # the round's result: End debate. The meeting goes on to the vote,
    # left for later.
    asked = answering(window, {}, "End debate", None)
    section_buttons(page, heading)["Next round"].click()
    shown = [d.windowTitle() for d in asked]
    assert shown[:2] == [f"Debate: {title}, round 1", f"Debate: {title}"]
    assert shown[2].endswith(f"The vote: {title}")
    kept = storage.load_saga(saga.id)
    rhine = kept.tribunal("rhine")
    assert rhine is not None and meeting.debate_under_way(rhine) is None
    lines = (rhine.meeting or {}).get("debates", {})[rhine.cases[0].id]["lines"]
    assert lines[0].startswith("Round 1: ")
    assert lines[-1] == "The praeco ends the debate after round 1."


def test_a_player_seat_reads_the_debate_but_has_no_buttons(app: object) -> None:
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
        assert f"The Debate: {title}" in headings
        shown = {b.text().strip() for b in page.findChildren(QPushButton)}
        assert not shown & {"Next round", "End debate"}
    finally:
        seat.sign_out()


def test_end_debate_from_the_meeting_page_asks_first(app: object) -> None:
    saga, title = _debating()
    window, page = _meeting_page(saga)
    asked = answering(window, "End debate", None)
    section_buttons(page, f"The Debate: {title}")["End debate"].click()
    assert asked[0].windowTitle() == "End debate"
    assert asked[1].windowTitle().endswith(f"The vote: {title}")
    rhine = storage.load_saga(saga.id).tribunal("rhine")
    assert rhine is not None and meeting.debate_under_way(rhine) is None
    lines = (rhine.meeting or {}).get("debates", {})[rhine.cases[0].id]["lines"]
    assert lines == ["The praeco ends the debate before its first round."]
