"""Every ruled table's RuledRows goes with its table: walking the desktop's
pages, each swapped out in turn, leaves none holding a delegate Qt has
already deleted, which a later table could be handed back and paint
through (filling the terminal with "already deleted" errors, and leaving
a list, a character's spells among them, blank)."""

from __future__ import annotations

import gc
import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import shiboken6
from gui_steps import answering
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QLabel,
    QPushButton,
)
from sagas import _sample_saga_with_covenant

from ars_magica_manager import catalog, storage, virtual_tabletop
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui import widgets as w
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.covenant import CovenantPage
from ars_magica_manager.gui.pages import SagaPage
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Casting, KnownSpell, Player, Saga, Session


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


@pytest.fixture
def failed_paints(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Each RuledRows paint that raised, by its error."""
    failed: list[str] = []
    paint = w.RuledRows.paint

    def kept(self: w.RuledRows, *args: object) -> None:
        try:
            paint(self, *args)  # type: ignore[arg-type]
        except RuntimeError as error:
            failed.append(str(error))

    monkeypatch.setattr(w.RuledRows, "paint", kept)
    return failed


def _swept() -> None:
    """As the event loop does between clicks: pages set aside are deleted."""
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()
    gc.collect()


def _holding_dead() -> list[w.RuledRows]:
    return [
        o
        for o in gc.get_objects()
        if isinstance(o, w.RuledRows)
        and shiboken6.isValid(o)
        and not shiboken6.isValid(o.inner)
    ]


def _painted(window: MainWindow) -> None:
    """Every table on show drawn again, as moving the pointer over it does."""
    for view in window.findChildren(QAbstractItemView):
        if view.isVisible():
            view.viewport().repaint()
    _swept()


def _saga_page(window: MainWindow) -> SagaPage:
    page = window.page()
    assert isinstance(page, SagaPage)
    return page


def _sessions_table(window: MainWindow) -> QAbstractItemView:
    for label in window.findChildren(QLabel):
        if label.isVisible() and label.text().startswith("Sessions ("):
            box = label.parentWidget()
            while box is not None:
                views = [
                    v for v in box.findChildren(QAbstractItemView) if v.isVisible()
                ]
                if views:
                    return views[0]
                box = box.parentWidget()
    raise AssertionError("No Sessions table on show")


def _button(window: MainWindow, words: str) -> QPushButton:
    page = window.page()
    assert page is not None
    found = [
        b
        for b in page.findChildren(QPushButton)
        if b.isVisible() and b.text().strip() == words
    ]
    assert found, f"No {words!r} button on show"
    return found[0]


def _to_the_sessions(window: MainWindow) -> None:
    """The Sessions, in the Chronicle chapter (the preview is on)."""
    _saga_page(window).codex.open_chapter("Chronicle")
    _swept()
    table = _sessions_table(window)
    table.setCurrentIndex(table.model().index(0, 0))
    _swept()


def _saga_crumb(window: MainWindow) -> None:
    crumbs = (window.crumbs.itemAt(i) for i in range(window.crumbs.count()))
    found = (c.widget() for c in crumbs if c is not None)
    trail = [b for b in found if isinstance(b, QPushButton) and b.text() != "▾"]
    trail[1].click()
    _swept()


def _saga() -> Saga:
    """The sample saga, its magus knowing three spells, with a Session
    planned for them."""
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    by_name = {s.name: s for s in catalog.load_spell_catalog()}
    magus.spells_known += [
        KnownSpell(spell_id=by_name[name].id)
        for name in ("Pilum of Fire", "Aegis of the Hearth")
    ]
    saga.players = [Player("ana", "Ana")]
    saga.sessions = [
        Session(
            "s1",
            real_date="2026-11-21",
            coming=["ana"],
            castings=[Casting("ana", magus.id)],
        )
    ]
    return saga


def _after_a_session(saga: Saga) -> MainWindow:
    """The window, once the Chronicle chapter has begun the Session and it has
    been opened and left by the trail, each swapping the saga's page for
    another, as left a table painting through a dead delegate."""
    virtual_tabletop.set_on(True)
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1400, 900)
    window.show()
    answering(window, True)
    _swept()
    _to_the_sessions(window)
    _button(window, "Begin Session").click()
    _swept()
    _painted(window)
    _to_the_sessions(window)
    _button(window, "Open").click()
    _swept()
    _painted(window)
    _saga_crumb(window)
    _painted(window)
    return window


@pytest.mark.usefixtures("app")
def test_no_tables_ruling_outlives_its_table_across_the_pages(
    failed_paints: list[str],
) -> None:
    saga = _saga()
    window = _after_a_session(saga)
    # Then every chapter of every page, each opened and the page swapped.
    page = _saga_page(window)
    for chapter in page.codex.chapters():
        page.codex.open_chapter(chapter)
        _painted(window)
    for character in saga.characters:
        window.show_character(character.id)
        sheet = window.sheet_area.findChild(CharacterSheet)
        assert sheet is not None
        for chapter in sheet.chapters():
            sheet.open_chapter(chapter)
            _painted(window)
    for covenant in saga.covenants:
        window.open_covenant(covenant.id)
        shown = window.page()
        assert isinstance(shown, CovenantPage)
        for chapter in shown.codex.chapters():
            shown.codex.open_chapter(chapter)
            _painted(window)

    assert _holding_dead() == []
    assert failed_paints == []


@pytest.mark.usefixtures("app")
def test_a_magus_spells_show_again_once_a_filter_is_cleared(
    failed_paints: list[str],
) -> None:
    saga = _saga()
    window = _after_a_session(saga)
    window.show_character(saga.characters[0].id)
    _swept()
    sheet = window.sheet_area.findChild(CharacterSheet)
    assert sheet is not None
    sheet.codex.open_chapter("Hermetic Magic")
    _painted(window)
    rows = sheet.spell_view.model().rowCount
    assert rows() == 3

    bar = sheet.spell_bar
    vim = next(
        chip
        for chip in bar.controls["Form"].findChildren(QPushButton)
        if chip.text() == "Vim"
    )
    vim.click()
    _painted(window)
    assert rows() == 1
    bar.clear.click()
    _painted(window)

    assert rows() == 3
    assert _holding_dead() == []
    assert failed_paints == []
