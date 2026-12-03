"""The desktop's Session page: opened by Open on a Sessions row, it shows
the Session's facts and its buttons (gui/session_page.py)."""

from __future__ import annotations

import os
from typing import Any

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QToolButton, QWidget

from ars_magica_manager import (
    chronicle,
    commands,
    evening,
    players,
    seat,
    settings,
    storage,
    viewing,
    virtual_tabletop,
)
from ars_magica_manager.forms import printing as print_forms
from ars_magica_manager.gui import pages, pictures
from ars_magica_manager.gui.forms import ConfirmDialog, FieldsDialog
from ars_magica_manager.gui.session_page import SessionPage
from ars_magica_manager.gui.sessions_section import sessions_section
from ars_magica_manager.gui.themes import SCRIPTORUM, SCRIPTORUM_DARK
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import (
    AccountLine,
    Casting,
    Character,
    Player,
    Saga,
    Session,
)


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _saga() -> Saga:
    saga = Saga(id="fengheld", name="Fengheld")
    saga.players = [Player("ana", "Ana")]
    saga.characters = [Character(id="aelfric", name="Aelfric", type="magus")]
    saga.sessions = [
        Session(
            "s1",
            real_date="2026-11-21",
            coming=["ana"],
            castings=[Casting("ana", "aelfric")],
        )
    ]
    return saga


def _window() -> MainWindow:
    storage.save_saga(_saga())
    window = MainWindow(saga_ids=["fengheld"])
    window.show()
    assert window.saga is not None
    return window


def _words(widget: QWidget | None) -> str:
    assert widget is not None
    return " ".join(label.text() for label in widget.findChildren(QLabel))


def _buttons(widget: QWidget | None) -> dict[str, QPushButton]:
    assert widget is not None
    return {b.text().strip(): b for b in widget.findChildren(QPushButton)}


@pytest.mark.usefixtures("app")
def test_open_on_a_sessions_row_opens_its_page() -> None:
    ran: list = []
    shown = sessions_section(_saga(), SCRIPTORUM, ran.append, lambda *_: None)
    _buttons(shown)["Open"].click()

    [step] = ran
    assert isinstance(step, commands.Act)
    went = step.apply()
    assert isinstance(went, commands.Go)
    assert (went.ref.kind, went.ref.id) == ("sessions", "s1")


@pytest.mark.usefixtures("app")
def test_every_print_button_prints_in_the_brightness_the_page_is_drawn_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Print the Cast, Previously On and the Troupe ask the brightness of
    the page they are on (the window's), not the one saved on disk."""
    settings.update_settings(desktop_theme="Scriptorum", desktop_dark=False)
    asked: list = []
    real = print_forms.print_form

    def spy(then: Any, **options: Any) -> Any:
        asked.append(options["dark"])
        return real(then, **options)

    monkeypatch.setattr(print_forms, "print_form", spy)
    saga = _saga()
    ran: list = []
    section = sessions_section(saga, SCRIPTORUM_DARK, ran.append, lambda *_: None)
    page = SessionPage(saga, saga.sessions[0], SCRIPTORUM_DARK, ran.append)
    troupe = pages._print_troupe_line(saga, SCRIPTORUM_DARK, ran.append)
    _buttons(section)["Print Previously On"].click()
    _buttons(page)["Print the Cast"].click()
    _buttons(troupe)["Print the Troupe"].click()

    assert len(asked) == 3
    assert all(dark() for dark in asked)


@pytest.mark.usefixtures("app")
def test_the_window_shows_a_sessions_page_with_its_facts() -> None:
    window = _window()
    window.open_session("s1")
    page = window.page()

    assert isinstance(page, SessionPage)
    assert window.crumb_names()[-1] == "Session of 21 Nov 2026"
    words = _words(page)
    assert "Planned" in words
    assert "Ana as Aelfric" in words
    assert {"Edit", "Cast at a Glance", "Print the Cast"} <= set(_buttons(page))
    assert not {"Begin Session", "End Session", "Chronicle"} & set(_buttons(page))


@pytest.mark.usefixtures("app")
def test_a_player_still_reads_the_cast_at_a_glance() -> None:
    window = _window()
    saga = window.saga
    assert saga is not None
    saga.players[0].role = players.PLAYER
    window.sit_as(saga.players[0])
    try:
        window.open_session("s1")
        shown = {b for b, w in _buttons(window.page()).items() if not w.isHidden()}
        assert "Cast at a Glance" in shown
        assert "Edit" not in shown
    finally:
        seat.sign_out()


@pytest.mark.usefixtures("app")
def test_the_preview_adds_begin_to_the_page_and_edit_edits_its_session() -> None:
    virtual_tabletop.set_on(True)
    window = _window()
    ran: list = []
    window.run = lambda command, *a, **k: ran.append(command)  # type: ignore[method-assign]
    window.open_session("s1")
    page = window.page()
    buttons = _buttons(page)

    assert "Begin Session" in buttons
    assert "The evening" not in _words(page)  # planned: nothing yet
    buttons["Edit"].click()
    [step] = ran
    assert isinstance(step, commands.Form)
    assert step.title == "Edit the Session of 21 Nov 2026"


@pytest.mark.usefixtures("app")
def test_edit_on_a_session_under_way_shows_played_without_a_tick_box() -> None:
    virtual_tabletop.set_on(True)
    window = _window()
    assert window.saga is not None
    session = window.saga.sessions[0]
    chronicle.begin(window.saga, session, by=chronicle.here())
    asked = answering(window, {}, {})
    window.open_session("s1")

    _buttons(window.page())["Edit"].click()

    form = asked[0]
    assert isinstance(form, FieldsDialog)
    assert "played" not in form.inputs
    assert "End Session marks it Played." in _words(form)
    assert not session.played


@pytest.mark.usefixtures("app")
def test_ticking_played_by_hand_with_the_preview_on_asks_first() -> None:
    virtual_tabletop.set_on(True)
    window = _window()
    assert window.saga is not None
    asked = answering(window, {"played": True}, True, {})
    window.open_session("s1")

    _buttons(window.page())["Edit"].click()

    assert isinstance(asked[1], ConfirmDialog)
    assert "without a Chronicle" in _words(asked[1])
    assert window.saga.sessions[0].played


@pytest.mark.usefixtures("app")
def test_a_played_sessions_page_reads_the_evening_by_scene() -> None:
    saga = _saga()
    session = saga.sessions[0]
    session.played = True
    session.account = [
        AccountLine("roll", "Storyguide: Stress die 7, +0 = 7"),
        AccountLine(
            "scene set", "Scene: The ford, at A ford", scene="The ford", play=1
        ),
        AccountLine(
            "roll",
            "Aelfric: Stress die 2 [Blind]",
            chronicle.STORYGUIDE,
            [],
            "The ford",
            play=1,
        ),
    ]

    page = SessionPage(saga, session, SCRIPTORUM, lambda _command: None)
    scenes = [w.text() for w in page.findChildren(QLabel, "evening-scene")]
    lines = [w.text() for w in page.findChildren(QLabel, "evening-line")]

    assert "The evening" in _words(page)
    assert scenes == ["Before the first Scene", "The ford"]
    stars = [w.text() for w in page.findChildren(QToolButton, "evening-star")]
    assert stars == ["☆", "★", "☆"]  # the Scene is in Last time unasked
    assert lines == [
        "Storyguide: Stress die 7, +0 = 7",
        "Scene: The ford, at A ford",
        "Aelfric: Stress die 2 [Blind]",  # the host is its storyguide
    ]


def _played() -> tuple[Saga, Session]:
    saga = _saga()
    session = saga.sessions[0]
    session.played = True
    session.account = [AccountLine("roll", "Storyguide: Stress die 7, +0 = 7")]
    return saga, session


@pytest.mark.usefixtures("app")
def test_the_storyguide_stars_a_line_from_the_evening() -> None:
    saga, session = _played()
    ran: list = []
    page = SessionPage(saga, session, SCRIPTORUM, ran.append)

    page.findChildren(QToolButton, "evening-star")[0].click()

    [step] = ran
    assert commands.saves(commands.drive(step, print))
    assert evening.in_last_time(session.account[0])
    stars = page.findChildren(QToolButton, "evening-star")
    assert stars[0].accessibleName() == "Not in Last time"


@pytest.mark.usefixtures("app")
def test_the_player_view_reads_the_evening_without_stars() -> None:
    saga, session = _played()

    with viewing.reading_as(viewing.TABLE_VIEWER, saga):
        page = SessionPage(saga, session, SCRIPTORUM, lambda _command: None)

    assert page.findChildren(QLabel, "evening-line")
    assert not page.findChildren(QToolButton, "evening-star")
