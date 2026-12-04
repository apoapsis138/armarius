"""Entering dice at a Remote seat on the desktop: its Chronicle pane's
Roll on a Roll request and its Free roll offer "I'll roll it", and the
faces typed in the dialogs go to the host with the roll (protocol 5)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fake_table import FakeTable
from PySide6.QtWidgets import QApplication, QDialog, QToolButton

from ars_magica_manager import chronicle, commands, viewing
from ars_magica_manager.entered_dice import ALLOWED, ENTER
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.chronicle_pane import ChroniclePane
from ars_magica_manager.gui.forms import FieldsDialog, run_steps
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.models import Casting, Character, Player, Saga, Session
from ars_magica_manager.remote import events

HOST = viewing.HOST


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _seat() -> tuple[ChroniclePane, FakeTable, list[commands.Command]]:
    """Ana's seat, its Chronicle as the host sent it: a Roll request for
    her Aelfric, in a saga that lets dice be entered."""
    saga = Saga(id="fengheld", name="Fengheld", who_rolls=ALLOWED)
    saga.players = [Player("ana", "Ana")]
    saga.characters = [Character(id="aelfric", name="Aelfric", type="magus")]
    session = Session("s1", castings=[Casting(player_id="ana", character_id="aelfric")])
    saga.sessions = [session]
    book = chronicle.begin(saga, session, by=HOST)
    chronicle.request_rolls(
        book,
        saga,
        session,
        chronicle.RollCall(
            characters=("aelfric",),
            characteristic="Perception",
            visibility=chronicle.PUBLIC,
        ),
        by=HOST,
    )
    held = chronicle.SeatChronicle()
    found = chronicle.feed(saga, "ana", session.id, 0)
    assert found is not None
    for entry in found.entries:
        held.take(*events.entry_of(events.frame(session.id, entry).body))
    table = FakeTable(held=held)
    ran: list[commands.Command] = []
    pane = ChroniclePane(SCRIPTORUM, ran.append)
    pane.attach(saga, session, held, "ana", table)
    return pane, table, ran


def _typed(*answers: dict[str, object]) -> tuple[list[str], object]:
    """Answer each dialog with the values given, as typed; their titles."""
    titles: list[str] = []
    queue = list(answers)

    def ask(dialog: QDialog) -> int:
        assert isinstance(dialog, FieldsDialog)
        titles.append(dialog.windowTitle())
        for key, value in queue.pop(0).items():
            dialog.set_value(key, value)
        dialog.try_save()
        return dialog.result()

    return titles, ask


@pytest.mark.usefixtures("app")
def test_at_a_seat_the_answer_takes_the_die_typed() -> None:
    pane, table, ran = _seat()
    roll = pane.card_list()[-1].findChild(QToolButton, "answer")
    assert isinstance(roll, QToolButton)

    roll.click()
    titles, ask = _typed({"dice": ENTER}, {"face": "7"})
    done, _end = run_steps(ran[-1], SCRIPTORUM, None, ask)  # type: ignore[arg-type]

    assert done
    assert len(titles) == 2
    assert table.answered == [(2, "aelfric", False)]
    assert table.answer_faces == [(7,)]


@pytest.mark.usefixtures("app")
def test_with_no_chronicle_held_the_answer_still_goes_to_the_host() -> None:
    pane, table, ran = _seat()
    roll = pane.card_list()[-1].findChild(QToolButton, "answer")
    assert isinstance(roll, QToolButton)
    pane.book = None

    roll.click()

    assert table.answered == [(2, "aelfric", False)]
    assert table.answer_faces == [()]
    assert ran == []


@pytest.mark.usefixtures("app")
def test_at_a_seat_a_free_roll_takes_the_die_typed() -> None:
    pane, table, ran = _seat()

    pane.free_roll()
    titles, ask = _typed({"die": "simple", "dice": ENTER}, {"face": "4"})
    done, _end = run_steps(ran[-1], SCRIPTORUM, None, ask)  # type: ignore[arg-type]

    assert done
    assert titles[0] == "Free Roll"
    assert table.faces == [(4,)]
