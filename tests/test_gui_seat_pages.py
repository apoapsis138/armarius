"""Every kind of desktop page in a player's seat: it opens, offers nothing
that changes a record the player doesn't play, and keeps the buttons that
only read (Print to PDF, Cast at a Glance). DESIGN.md, "Who a button is
hidden from", says which code hides what."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
)
from support import everything_saga

from ars_magica_manager import players, seat, storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.figures import FatigueLadder, WoundTrack
from ars_magica_manager.gui.session_page import SessionPage
from ars_magica_manager.gui.sheet_header import Caption, SheetHeader
from ars_magica_manager.gui.style.ornaments import FleuronButton
from ars_magica_manager.gui.widgets import ClickableCard, NewCard
from ars_magica_manager.gui.window import SAGA, MainWindow
from ars_magica_manager.models import Player, Saga, Session

#: Words that open a button changing a record, or playing a fight or siege.
#: Travel, The Hunt and Area Lore stay: anyone works out a journey.
CHANGING = (
    "Add",
    "Edit",
    "Delete",
    "Characteristics",
    "Next ",
    "Battle Event",
    "Begin Project",
    "Choose",
)

#: Each kind of page: how to open it, and a button on it that only reads.
PAGES: dict[str, tuple[Callable[[MainWindow, Saga], None], str | None]] = {
    "saga": (lambda w, _s: w.go(w._up_to(SAGA)), "Previously On"),
    "covenant": (lambda w, s: w.open_covenant(s.covenants[0].id), "Print to PDF"),
    "character": (lambda w, s: w.show_character(s.characters[0].id), "Print to PDF"),
    "laboratory": (
        lambda w, s: w.open_laboratory(s.laboratories[0].id),
        "Print to PDF",
    ),
    "familiar": (lambda w, s: w.open_familiar(s.familiars[0].id), "Print to PDF"),
    "tribunal": (lambda w, s: w.open_tribunal(s.tribunals[0].id), "Print to PDF"),
    "neighbour": (lambda w, s: w.open_neighbour(s.neighbours[0].id), "Print to PDF"),
    "creature": (lambda w, s: w.open_creature(s.creatures[0].id), "Print to PDF"),
    "fight": (lambda w, s: w.open_fight(s.fights[0].id), None),
    "siege": (lambda w, s: w.open_siege(s.sieges[0].id), None),
    "session": (lambda w, s: w.open_session(s.sessions[0].id), "Cast at a Glance"),
    "store": (lambda w, _s: w.open_store("armarium"), None),
    "seasons": (lambda w, _s: w.open_seasons(), "Calendar"),
}


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


@pytest.fixture
def window(app: QApplication) -> Iterator[MainWindow]:
    """The sample saga in the seat of Ana, a player who plays none of it."""
    saga = everything_saga()
    saga.players = [Player(id="ana", name="Ana", role=players.PLAYER)]
    saga.sessions = [Session("s1", real_date="2026-11-21")]
    storage.save_saga(saga)
    shown = MainWindow(saga_ids=[saga.id])
    shown.show()
    assert shown.saga is not None
    shown.sit_as(shown.saga.players[0])
    yield shown
    seat.sign_out()
    shown.close()
    shown.deleteLater()
    QApplication.processEvents()


def _shown(window: MainWindow) -> set[str]:
    page = window.page()
    assert page is not None
    return {
        b.text().strip()
        for b in page.findChildren(QPushButton)
        if b.text().strip() and not b.isHidden()
    }


@pytest.mark.parametrize("kind", list(PAGES))
def test_a_player_reads_every_page_and_changes_nothing(
    window: MainWindow, kind: str
) -> None:
    open_page, reads = PAGES[kind]
    assert window.saga is not None
    open_page(window, window.saga)
    assert not isinstance(window.page(), QLabel), "a page, not a stand-in label"
    # Every chapter, each built when opened.
    codex = getattr(window.page(), "codex", None)
    if codex is not None:
        for name in codex.chapters():
            codex.open_chapter(name)
    shown = _shown(window)
    assert not {b for b in shown if b.startswith(CHANGING)}, kind
    # Nor a Direct edit: the Fatigue chips and wound boxes draw, but take
    # no click.
    page = window.page()
    assert page is not None
    figures = [*page.findChildren(FatigueLadder), *page.findChildren(WoundTrack)]
    assert not [figure for figure in figures if figure.clickable], kind
    if reads is not None:
        assert reads in shown


def test_a_player_reads_the_stories_chapter_with_no_new_card_or_story_due(
    window: MainWindow,
) -> None:
    """The Stories chapter is everyone's, but a player has no New Story,
    no story due and no next stage."""
    assert window.saga is not None
    crown = window.saga.neighbour("crown")
    assert crown is not None
    crown.known = True
    window.go(window._up_to(SAGA))
    page = window.page()
    assert page is not None
    page.codex.open_chapter("Stories")  # type: ignore[attr-defined]
    assert not [c for c in page.findChildren(NewCard) if c.isVisibleTo(page)]
    assert page.findChild(FleuronButton) is None
    labels = [w.text() for w in page.findChildren(QLabel) if w.isVisibleTo(page)]
    assert not [t for t in labels if "story due" in t.lower()]
    (card,) = [
        c
        for c in page.findChildren(ClickableCard)
        if c.isVisibleTo(page)
        and "The Hollow Crown" in [w.text() for w in c.findChildren(QLabel)]
    ]
    # Its kind and state, and no lead or Next under them.
    assert [w.text() for w in card.findChildren(QLabel) if w.text()] == [
        "The Hollow Crown",
        "Threat · Waiting",
    ]
    # No empty box over the list where Story due would be.
    (chapter,) = [
        a
        for a in page.findChildren(QScrollArea)
        if a.isVisibleTo(page)
        and a.widget() is not None
        and card in a.widget().findChildren(ClickableCard)
    ]
    first = chapter.widget().layout().itemAt(0).widget()
    assert card in first.findChildren(ClickableCard)


def test_a_player_opens_a_played_session_from_the_troupe(window: MainWindow) -> None:
    """The Troupe's Session cards open the Session's page, where a seat
    reads its Chronicle back: a player has no Saga Management to find it
    in."""
    assert window.saga is not None
    window.saga.sessions.append(Session("s0", real_date="2026-11-14", played=True))
    window.go(window._up_to(SAGA))
    page = window.page()
    assert page is not None
    (card,) = [
        c
        for c in page.findChildren(ClickableCard)
        if any(w.text().startswith("Played ·") for w in c.findChildren(QLabel))
    ]
    card.clicked()
    assert isinstance(window.page(), SessionPage)
    assert window.trail[-1].id == "s0"


def test_a_player_is_not_sent_to_saga_content_for_a_session(
    window: MainWindow,
) -> None:
    # A player has no Saga Content to plan one in.
    assert window.saga is not None
    window.saga.sessions = [s for s in window.saga.sessions if s.played]
    window.go(window._up_to(SAGA))
    page = window.page()
    assert page is not None
    words = " ".join(w.text() for w in page.findChildren(QLabel))
    assert "None planned." in words
    assert "Saga Content" not in words


def _strength(window: MainWindow, kind: str) -> tuple[SheetHeader, ClickableCard]:
    """The page of `kind`'s header, and its Strength card."""
    assert window.saga is not None
    PAGES[kind][0](window, window.saga)
    page = window.page()
    header = getattr(page, "header", None)
    assert isinstance(header, SheetHeader), kind
    cards = header.grid.widget_at("cards")
    assert cards is not None
    (strength,) = [
        card
        for card in cards.findChildren(ClickableCard)
        if any(c.words == "Strength" for c in card.findChildren(Caption))
    ]
    return header, strength


@pytest.mark.parametrize("kind", ["character", "familiar", "creature"])
def test_a_player_can_still_inspect_a_characteristic_card(
    window: MainWindow, kind: str
) -> None:
    header, strength = _strength(window, kind)
    strength.clicked()
    assert header.codex is not None
    assert header.codex.inspector.title.text() == "Strength"


@pytest.mark.parametrize("kind", ["character", "familiar", "creature"])
def test_a_players_double_click_on_a_characteristic_card_opens_no_field(
    window: MainWindow, kind: str
) -> None:
    _header, strength = _strength(window, kind)
    QTest.mouseDClick(strength, Qt.MouseButton.LeftButton)
    QTest.keyClick(strength, Qt.Key.Key_F2)
    assert strength.findChildren(QSpinBox) == []
