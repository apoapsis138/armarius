"""The Troupe row at the foot of every rail: under a thin rule and above
the season card, it opens the saga's Troupe page below the page on show as
a jump (Esc goes back); on the saga page it is The Troupe chapter itself,
moved from the top of the rail to its foot. The Pin The Troupe setting
turns it off, giving the rails as they were."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QLabel,
    QListWidget,
    QWidget,
)
from sagas import _sample_saga_with_covenant

from ars_magica_manager import settings, storage, stores
from ars_magica_manager.gui import pictures, troupe_row
from ars_magica_manager.gui.pages import SagaPage
from ars_magica_manager.gui.widgets import Codex
from ars_magica_manager.gui.window import (
    CHARACTER,
    SAGA,
    SHELF,
    WORKSHEET,
    MainWindow,
    Place,
)
from ars_magica_manager.models import Character, Saga


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _settle(app) -> None:
    for _ in range(4):
        app.processEvents()


def _window(
    app: QApplication, width: int = 1400, height: int = 900, saga: Saga | None = None
) -> MainWindow:
    saga = saga or _sample_saga_with_covenant()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(width, height)
    window.show()
    window.load(saga)
    _settle(app)
    return window


def _codex(window: MainWindow) -> Codex:
    codex = getattr(window.page(), "codex", None)
    assert isinstance(codex, Codex)
    return codex


def _rail_rows(codex: Codex) -> list[str]:
    """The chapters the rail lists, top to bottom, leaving out any row
    moved to its foot."""
    rail = codex.rail
    return [
        rail.item(row).text()
        for row in range(rail.count())
        if not rail.isRowHidden(row)
    ]


def _troupe_row(codex: Codex) -> QListWidget:
    row = codex.pinned_row
    assert row is not None, "the rail has no Troupe row"
    assert row.isVisible()
    assert [row.item(n).text() for n in range(row.count())] == ["The Troupe"]
    return row


def _lit(row: QListWidget) -> bool:
    return row.item(0).isSelected()


def _top(widget, codex: Codex) -> int:
    return widget.mapTo(codex.side, QPoint(0, 0)).y()


def test_the_saga_page_opens_on_the_troupe_lit_at_the_rails_foot(app):
    window = _window(app)
    page = window.page()
    assert isinstance(page, SagaPage)
    codex = _codex(window)
    assert window._chapter_on_show() == "The Troupe"
    assert "The Troupe" not in _rail_rows(codex)
    assert _rail_rows(codex)[0] == "The Covenants"
    row = _troupe_row(codex)
    assert _lit(row)
    # Under the chapters, above the season card.
    assert _top(row, codex) >= _top(codex.rail, codex) + codex.rail.height()
    foot = window.season_panel
    assert foot is not None
    assert _top(row, codex) + row.height() <= _top(foot, codex)
    window.close()


@pytest.mark.parametrize("height", [768, 900])
def test_the_tallest_rail_fits_the_row_and_the_season_card_on_a_laptop(app, height):
    """A magus's sheet, whose rail is the tallest: the chapters (scrolling
    within the rail if they must), then the row, then the card, all inside
    the window at 1366 wide."""
    window = _window(app, 1366, height)
    window.show_character("char1")
    _settle(app)
    codex = _codex(window)
    row = _troupe_row(codex)
    foot = window.season_panel
    assert foot is not None
    rail_foot = _top(codex.rail, codex) + codex.rail.height()
    assert rail_foot <= _top(row, codex)
    assert _top(row, codex) + row.height() <= _top(foot, codex)
    assert _top(foot, codex) + foot.height() <= codex.side.height()
    assert row.visualItemRect(row.item(0)).height() <= row.viewport().height()
    if codex.rail.verticalScrollBar().maximum() > 0:
        assert codex.short_rows(), "the rail scrolls only once its rows are short"
    window.close()


def _click(row: QListWidget) -> None:
    QTest.mouseClick(
        row.viewport(),
        Qt.MouseButton.LeftButton,
        pos=row.visualItemRect(row.item(0)).center(),
    )


def _open(window: MainWindow, where: str) -> None:
    if where == "character":
        window.show_character("char1")
    elif where == "covenant":
        window.open_covenant("cov1")
    else:
        window.open_store(stores.ARMARIUM)


@pytest.mark.parametrize("where", ["character", "covenant", "books"])
def test_the_row_opens_the_troupe_as_a_jump_and_esc_goes_back(app, where):
    window = _window(app)
    _open(window, where)
    _settle(app)
    before = list(window.trail)
    row = _troupe_row(_codex(window))
    assert not _lit(row)
    _click(row)
    _settle(app)
    assert window.trail == [*before, Place(SAGA)]
    assert isinstance(window.page(), SagaPage)
    assert window._chapter_on_show() == "The Troupe"
    assert _lit(_troupe_row(_codex(window)))
    window.setFocus()
    QTest.keyClick(window, Qt.Key.Key_Escape)
    _settle(app)
    assert window.trail == before
    window.close()


def test_esc_on_the_troupe_jump_closes_a_form_first(app):
    window = _window(app)
    window.show_character("char1")
    _settle(app)
    before = list(window.trail)
    _click(_troupe_row(_codex(window)))
    _settle(app)
    step = QDialog(window)
    step.show()
    window._open = step
    window.back()  # Esc
    _settle(app)
    assert not step.isVisible()
    assert window.trail == [*before, Place(SAGA)]
    window._open = None
    window.back()
    _settle(app)
    assert window.trail == before
    window.close()


@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Space])
def test_enter_or_space_on_the_row_opens_the_troupe(app, key):
    """Tab reaches the row as it does the rail; Enter or Space then does
    what a click does."""
    window = _window(app)
    window.show_character("char1")
    _settle(app)
    before = list(window.trail)
    row = _troupe_row(_codex(window))
    row.setFocus()
    QTest.keyClick(row, key)
    _settle(app)
    assert window.trail == [*before, Place(SAGA)]
    assert window._chapter_on_show() == "The Troupe"
    window.close()


def test_from_a_sheet_another_person_is_two_clicks(app):
    saga = _sample_saga_with_covenant()
    saga.characters.append(
        Character(id="char2", name="Aurelia", type="magus", covenant_id="cov1")
    )
    window = _window(app, saga=saga)
    window.show_character("char1")
    _settle(app)
    _click(_troupe_row(_codex(window)))
    _settle(app)
    page = window.page()
    assert isinstance(page, SagaPage)
    window.show_character("char2")  # the person's card on The Troupe
    _settle(app)
    assert window.trail[-1] == Place(CHARACTER, "char2")
    assert window._jumped_from is None
    window.close()


def test_the_row_clicked_on_the_troupe_changes_nothing(app):
    window = _window(app)
    before = list(window.trail)
    page = window.page()
    _click(_troupe_row(_codex(window)))
    _settle(app)
    assert window.trail == before and window.page() is page
    assert window._chapter_on_show() == "The Troupe"
    window.close()


def test_on_the_saga_page_the_row_turns_back_to_the_troupe(app):
    window = _window(app)
    codex = _codex(window)
    codex.open_chapter("Seasons")
    row = _troupe_row(codex)
    assert not _lit(row)
    _click(row)
    _settle(app)
    assert window._chapter_on_show() == "The Troupe" and _lit(row)
    assert window.trail == [Place(SHELF), Place(SAGA)]
    window.close()


def test_a_creation_worksheet_ends_in_the_row_too(app):
    window = _window(app)
    window.show_character("char1")
    window.go([*window.trail, Place(WORKSHEET, "char1")])
    _settle(app)
    _troupe_row(_codex(window))
    assert window.season_panel is None
    window.close()


def _words(window: QWidget) -> list[str]:
    """The Settings window's headings and boxes, top to bottom."""
    shown = [
        w
        for w in window.findChildren(QLabel) + window.findChildren(QCheckBox)
        if w.text() and w.isVisible()
    ]
    shown.sort(key=lambda w: w.mapTo(window, QPoint(0, 0)).y())
    return [w.text() for w in shown]


def test_pin_the_troupe_is_a_box_under_pages_before_preview(app):
    window = _window(app)
    window.settings.click()
    shown = window._settings
    assert shown is not None
    _settle(app)
    words = _words(shown)
    at = words.index("Pages")
    assert words[at + 1] == "Pin The Troupe"
    assert words.index("Sound and motion") < at < words.index("Preview")
    box = shown.pin_troupe
    assert box.isChecked()
    assert box.toolTip() == "Keep the Troupe row at the foot of every page's rail"
    box.click()
    _settle(app)
    assert settings.load_settings()["pin_troupe"] is False
    assert _codex(window).pinned_row is None, "the page on show is drawn again"
    assert _rail_rows(_codex(window))[0] == "The Troupe"
    box.click()
    _settle(app)
    assert troupe_row.pinned()
    _troupe_row(_codex(window))
    shown.close()
    window.close()


def test_with_pin_the_troupe_off_the_rails_are_as_they_were(app):
    troupe_row.set_pinned(False)
    window = _window(app)
    codex = _codex(window)
    assert codex.pinned_row is None
    assert _rail_rows(codex)[0] == "The Troupe"
    assert window._chapter_on_show() == "The Troupe"
    window.show_character("char1")
    _settle(app)
    codex = _codex(window)
    assert codex.pinned_row is None
    assert "The Troupe" not in _rail_rows(codex)
    window.close()
