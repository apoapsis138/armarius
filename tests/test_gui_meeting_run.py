"""The step bar's Quick hold and Hold unattended, clicked as the user
does (dialogs answered without showing, gui_steps.answering)."""

from __future__ import annotations

import os
import random

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, open_chapter, section_buttons
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from support import everything_saga

from ars_magica_manager import meeting, meeting_run, storage, table_rolls
from ars_magica_manager.gui import pictures, sounds
from ars_magica_manager.gui import tribunal as gui_tribunal
from ars_magica_manager.gui.tribunal import TribunalPage
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Saga


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


@pytest.fixture(autouse=True)
def _quick(monkeypatch: pytest.MonkeyPatch) -> None:
    """The debates' dice the same every run, and no pause between steps."""
    monkeypatch.setattr(table_rolls, "plain_source", lambda: random.Random(3))
    monkeypatch.setattr(meeting, "rng", lambda: random.Random(7))
    monkeypatch.setattr(gui_tribunal, "UNATTENDED_STEP_MS", 0)
    gui_tribunal.SHOWN.clear()
    gui_tribunal.UNATTENDED.clear()


def _opened() -> Saga:
    """The Rhine's meeting opened, its roll call not yet held, and saved."""
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    rhine.meeting = meeting._begin(saga, rhine)
    storage.save_saga(saga)
    return saga


def _roll_called() -> Saga:
    """The Rhine's meeting opened and its roll call held, the troupe there,
    and saved."""
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    rhine.meeting = meeting._begin(saga, rhine)
    assert meeting_run.hold_step(saga, rhine, unattended=False) is None
    storage.save_saga(saga)
    return saga


def _meeting_page(saga: Saga) -> tuple[MainWindow, TribunalPage]:
    window = MainWindow(saga_ids=[saga.id])
    window.open_tribunal("rhine")
    page = window.page()
    assert isinstance(page, TribunalPage)
    open_chapter(page, "Meeting")
    return window, page


def _step_bar(saga: Saga, page: TribunalPage) -> dict:
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    return section_buttons(page, meeting.title(saga, rhine))


def test_the_step_bar_has_hold_unattended_and_quick_hold_before_hold(
    app: object,
) -> None:
    saga = _opened()
    _window, page = _meeting_page(saga)
    assert list(_step_bar(saga, page))[-3:] == [
        "Hold unattended",
        "Quick hold",
        "Hold",
    ]


def test_quick_hold_at_the_roll_call_opens_its_form(app: object) -> None:
    saga = _opened()
    window, page = _meeting_page(saga)
    asked = answering(window, None)
    _step_bar(saga, page)["Quick hold"].click()
    assert [d.windowTitle() for d in asked] == [
        "Step 1 of 10: The First Day, The roll call and proxies"
    ]


def test_quick_hold_holds_to_the_rite_and_opens_its_form(app: object) -> None:
    saga = _roll_called()
    window, page = _meeting_page(saga)
    # The Opening is held as it stands; the rite's form opens, and is
    # cancelled here.
    asked = answering(window, None)
    _step_bar(saga, page)["Quick hold"].click()
    assert [d.windowTitle() for d in asked] == [
        "Step 3 of 10: The First Day, The new magi and the sigils by proxy"
    ]
    rhine = storage.load_saga(saga.id).tribunal("rhine")
    assert rhine is not None and rhine.meeting is not None
    assert rhine.meeting.get("done") == ["attendance", "opening"]


def test_hold_unattended_holds_the_meeting_a_step_at_a_time(app: object) -> None:
    saga = _opened()
    window, page = _meeting_page(saga)
    asked = answering(window, {})
    _step_bar(saga, page)["Hold unattended"].click()
    assert [d.windowTitle() for d in asked] == ["Hold unattended"]
    # The run is under way: the page shown takes no clicks.
    shown = window.page()
    assert isinstance(shown, TribunalPage) and not shown.isEnabled()
    for _ in range(200):
        if not gui_tribunal.UNATTENDED:
            break
        QTest.qWait(5)
    assert not gui_tribunal.UNATTENDED
    rhine = storage.load_saga(saga.id).tribunal("rhine")
    assert rhine is not None and rhine.meeting is None
    shown = window.page()
    assert isinstance(shown, TribunalPage) and shown.isEnabled()


def _until_ended() -> None:
    for _ in range(400):
        if not gui_tribunal.UNATTENDED:
            return
        QTest.qWait(5)
    raise AssertionError("Hold unattended is still running")


def test_each_step_held_unattended_is_saved_quietly(
    app: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga = _opened()
    window, page = _meeting_page(saga)
    saved: list[int] = []
    keep = window.save_saga

    def counted() -> None:
        saved.append(1)
        keep()

    monkeypatch.setattr(window, "save_saga", counted)
    cues: list[str] = []
    monkeypatch.setattr(sounds, "play", cues.append)
    bar: list[str] = []
    monkeypatch.setattr(
        TribunalPage, "show_unattended", lambda _page, now: bar.append(now)
    )
    answering(window, {})
    told: list[str] = []
    monkeypatch.setattr(window, "tell", lambda title, _words: told.append(title))
    _step_bar(saga, page)["Hold unattended"].click()
    _until_ended()
    # The form, each of the ten steps and the telling, each saved; a sound
    # for the form and one at the end, none between.
    assert len(saved) == 12
    assert cues == ["quill", "quill"]
    # The step bar of the page on show says each step as it comes.
    assert bar[0].startswith("Holding unattended, step 2 of 10")
    assert len(bar) == 10
    assert told == ["Hold unattended"]


def test_a_step_that_fails_stops_the_run_and_says_why(
    app: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga = _opened()
    window, page = _meeting_page(saga)

    def broken(*_args: object, **_kwargs: object) -> str | None:
        raise RuntimeError("the hall fell down")

    monkeypatch.setattr(meeting_run, "hold_step", broken)
    answering(window, {})
    told: list[str] = []
    monkeypatch.setattr(window, "tell", lambda _title, words: told.append(words))
    _step_bar(saga, page)["Hold unattended"].click()
    _until_ended()
    assert len(told) == 1 and "RuntimeError: the hall fell down" in told[0]
    shown = window.page()
    assert isinstance(shown, TribunalPage) and shown.isEnabled()
