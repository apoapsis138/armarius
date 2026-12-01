"""The record header's compact form on a short window: below about 800 px
of window height the name drops to a heading with its line beside it, the
portrait or symbol to 48 px, the Characteristic cards to one row (the
laboratory's too) and the season's panel at the rail's foot to one line,
so the rail and the page get the room. The rail's width follows its
longest label, within limits."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QListWidget, QWidget
from screen_helpers import _sample_saga_with_covenant

from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.covenant import CovenantPage
from ars_magica_manager.gui.laboratory import LaboratoryPage
from ars_magica_manager.gui.season_panel import SeasonPanel
from ars_magica_manager.gui.sheet_header import SheetHeader
from ars_magica_manager.gui.style.pieces import COMPACT_PICTURE, NameTitle
from ars_magica_manager.gui.style.tokens import HEADING, PAGE_TITLE
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.widgets import Codex
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.page_summary import Summary


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _window(app, width: int, height: int) -> MainWindow:
    saga = _sample_saga_with_covenant()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(width, height)
    window.show()
    window.load(saga)
    app.processEvents()
    return window


def _settle(app) -> None:
    for _ in range(4):
        app.processEvents()


def _codex(window: MainWindow) -> Codex:
    codex = getattr(window.page(), "codex", None)
    assert isinstance(codex, Codex)
    return codex


def _rail_rows_shown(rail: QListWidget) -> list[str]:
    """The chapters whose whole row the rail shows without scrolling."""
    room = rail.viewport().height()
    return [
        rail.item(row).text()
        for row in range(rail.count())
        if rail.visualItemRect(rail.item(row)).bottom() < room
    ]


def _title(page: QWidget) -> NameTitle:
    titles = page.findChildren(NameTitle)
    assert titles, "the page's header has no name"
    return titles[0]


def _inline(title: NameTitle) -> bool:
    """Whether the name's line sits beside the name, not under it."""
    line = title.line
    assert line is not None
    return line.geometry().top() < title.name.geometry().bottom()


def test_the_laboratory_rail_shows_all_six_chapters_at_1366x768(app):
    window = _window(app, 1366, 768)
    window.open_laboratory(storage.load_saga("test_saga").laboratories[0].id)
    _settle(app)
    page = window.page()
    assert isinstance(page, LaboratoryPage)
    rail = _codex(window).rail
    assert rail.count() == 6
    assert _rail_rows_shown(rail) == _codex(window).chapters()


def test_the_laboratory_is_compact_on_a_short_window(app):
    window = _window(app, 1366, 768)
    window.open_laboratory(storage.load_saga("test_saga").laboratories[0].id)
    _settle(app)
    page = window.page()
    assert isinstance(page, LaboratoryPage)
    title = _title(page)
    assert title.name.font().pointSizeF() == HEADING.size
    assert _inline(title)
    tops = {card.geometry().top() for card in page.characteristic_cards}
    assert len(tops) == 1, "the lab's eight cards sit in one row"
    assert page.header.symbol.pixmap().deviceIndependentSize().width() == (
        COMPACT_PICTURE
    )


def test_a_tall_window_shows_the_full_header(app):
    window = _window(app, 1440, 900)
    window.show_character("char1")
    _settle(app)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    title = _title(page)
    assert title.name.font().pointSizeF() == PAGE_TITLE.size
    assert not _inline(title)
    assert not page.header.compact
    assert page.portrait.height() > COMPACT_PICTURE


def test_the_character_header_is_compact_on_a_short_window(app):
    window = _window(app, 1366, 768)
    window.show_character("char1")
    _settle(app)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    header = page.header
    assert isinstance(header, SheetHeader)
    assert header.compact
    assert _inline(_title(page))
    assert _title(page).name.font().pointSizeF() == HEADING.size
    tops = {card.geometry().top() for card in header.cards_widget().cards.values()}
    assert len(tops) == 1, "compact lays the cards in one row"
    assert page.portrait.height() == COMPACT_PICTURE
    assert page.portrait.width() == COMPACT_PICTURE


def test_the_window_switches_only_when_it_crosses_800_px(app, monkeypatch):
    window = _window(app, 1440, 900)
    window.show_character("char1")
    _settle(app)
    told: list[bool] = []
    real = SheetHeader.set_compact

    def spy(header: SheetHeader, compact: bool) -> None:
        told.append(compact)
        real(header, compact)

    monkeypatch.setattr(SheetHeader, "set_compact", spy)
    for height in (880, 860, 840):
        window.resize(1440, height)
        _settle(app)
    assert told == []
    for height in (790, 770, 750):
        window.resize(1440, height)
        _settle(app)
    assert told == [True]
    window.resize(1440, 900)
    _settle(app)
    assert told == [True, False]
    page = window.page()
    assert isinstance(page, CharacterSheet)
    assert not page.header.compact


def test_the_season_panel_is_one_line_when_compact(app):
    window = _window(app, 1366, 768)
    window.show_character("char1")
    _settle(app)
    panel = window.season_panel
    assert isinstance(panel, SeasonPanel)
    assert panel.compact
    assert panel.date.text().endswith("· Advance")
    assert panel.words.isHidden()
    medallion, date = panel.medallion.geometry(), panel.date.geometry()
    assert date.left() >= medallion.right()
    assert date.top() < medallion.bottom()
    window.resize(1366, 900)
    _settle(app)
    assert not panel.compact
    assert not panel.words.isHidden()


def test_compact_keeps_the_header_inside_the_page(app):
    """The switch lays the header out again in place: its widgets stay the
    page's, so Tab still goes through the page (Codex.tab_parts)."""
    window = _window(app, 1440, 900)
    window.show_character("char1")
    _settle(app)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    window.resize(1440, 768)
    _settle(app)
    assert page.isAncestorOf(page.header)
    assert page.isAncestorOf(_title(page))
    assert all(
        page.isAncestorOf(card) for card in page.header.cards_widget().cards.values()
    )


def test_the_covenant_header_is_compact_on_a_short_window(app):
    window = _window(app, 1366, 768)
    window.open_covenant("cov1")
    _settle(app)
    page = window.page()
    assert isinstance(page, CovenantPage)
    assert _inline(_title(page))
    assert page.header.symbol.pixmap().deviceIndependentSize().width() == (
        COMPACT_PICTURE
    )


def _codex_with(app, names: list[str]) -> Codex:
    codex = Codex(PALETTES[0], Summary("Page"))
    for name in names:
        codex.add(name, "season", QWidget())
    codex.resize(1200, 600)
    codex.show()
    _settle(app)
    return codex


def test_the_rail_widens_for_its_longest_label_within_limits(app):
    short = _codex_with(app, ["Diary", "People"])
    assert short.rail_width() == Codex.RAIL_LEAST
    long = "Winter 1221: the Library"
    longer = _codex_with(app, ["Diary", long])
    width = longer.rail_width()
    assert Codex.RAIL_LEAST < width <= Codex.RAIL_MOST
    assert longer.side.width() == width
    assert longer.rail.item(1).toolTip() == ""


def test_a_label_past_the_widest_rail_is_cut_short_with_a_tooltip(app):
    long = "A chapter whose name runs on far past any rail's width at all"
    codex = _codex_with(app, ["Diary", long])
    assert codex.rail_width() == Codex.RAIL_MOST
    assert codex.rail.item(1).toolTip() == long
    assert codex.rail.item(0).toolTip() == ""


def test_the_covenant_rail_shows_whole_labels(app):
    window = _window(app, 1440, 900)
    window.open_covenant("cov1")
    _settle(app)
    rail = _codex(window).rail
    for row in range(rail.count()):
        item = rail.item(row)
        assert item.toolTip() == "", f"{item.text()} is cut short"
