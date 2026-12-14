"""The record header's compact form on a short window: below about 800 px
of window height the name drops to a heading with its line beside it, the
portrait or symbol to 48 px, the Characteristic cards to one row (the
laboratory's too) and the season's panel at the rail's foot to one line,
so the rail and the page get the room. The rail's width follows its
longest label, within limits."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF
from PySide6.QtGui import QFontMetricsF, QPainterPath
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QListWidget,
    QScrollArea,
    QWidget,
)
from sagas import _sample_saga_with_covenant

from ars_magica_manager import page_summary, storage
from ars_magica_manager.gui import pictures, sheet_header
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.covenant import CovenantPage
from ars_magica_manager.gui.figures import CompassRose, Dial, Seal
from ars_magica_manager.gui.laboratory import LaboratoryPage
from ars_magica_manager.gui.medallions import Medallion
from ars_magica_manager.gui.season_panel import SeasonPanel
from ars_magica_manager.gui.seasons import SeasonsPage
from ars_magica_manager.gui.sheet_header import SheetHeader
from ars_magica_manager.gui.style.pieces import (
    COMPACT_PICTURE,
    EndLine,
    NameTitle,
    serif,
)
from ars_magica_manager.gui.style.tokens import HEADING, PAGE_TITLE, VALUE
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.widgets import Codex, Inspector
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.page_summary import Summary
from ars_magica_manager.sheets import laboratory as lab_sheet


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


def test_a_long_laboratory_subtitle_cuts_without_widening_the_page(
    app: QApplication,
) -> None:
    window = _window(app, 1800, 930)
    saga = window.saga
    assert saga is not None
    lab = saga.laboratories[0]
    window.open_laboratory(lab.id)
    _settle(app)
    page = window.page()
    assert isinstance(page, LaboratoryPage)
    least_width = page.minimumSizeHint().width()

    lab.location = "Beyond the glass-lined shrine at the end of the passage. " * 4
    window.redraw()
    _settle(app)
    page = window.page()
    assert isinstance(page, LaboratoryPage)
    assert page.minimumSizeHint().width() == least_width

    line = _title(page).line
    assert line is not None
    window.resize(3400, 930)
    _settle(app)
    whole = line.text()
    assert lab.location in whole
    assert line.toolTip() == ""

    window.resize(least_width, 930)
    _settle(app)
    assert line.text().endswith("…")
    assert line.toolTip() == whole

    window.resize(3400, 930)
    _settle(app)
    assert line.text() == whole
    assert line.toolTip() == ""


def test_compass_rose_scales_up_to_300px_and_drops_rim_names_below_threshold(
    app: QApplication,
) -> None:
    rows = [
        lab_sheet.Characteristic("size", "Size", 1, 3, 0),
        lab_sheet.Characteristic("refinement", "Refinement", 2, 0, 0),
        lab_sheet.Characteristic("general_quality", "General Quality", 0, 0, 0),
        lab_sheet.Characteristic("upkeep", "Upkeep", 0, 0, -2),
        lab_sheet.Characteristic("safety", "Safety", -1, 0, 0),
        lab_sheet.Characteristic("warping", "Warping", 0, 3, 0),
        lab_sheet.Characteristic("health", "Health", 0, 0, 0),
        lab_sheet.Characteristic("aesthetics", "Aesthetics", 0, 2, 0),
    ]
    rose = CompassRose(rows, PALETTES[0])
    assert rose.hasHeightForWidth()
    assert rose.heightForWidth(300) == 244
    assert rose.heightForWidth(500) == 244
    assert rose.heightForWidth(200) == round(200 * 244 / 300)
    assert rose.minimumSizeHint().width() < CompassRose.NAME_THRESHOLD
    assert rose.maximumWidth() == 300

    holder = QWidget()
    box = QHBoxLayout(holder)
    box.setContentsMargins(0, 0, 0, 0)
    box.addWidget(rose)
    holder.resize(500, 300)
    holder.show()
    _settle(app)
    assert rose.width() == 300
    assert rose.height() == 244
    assert rose.shows_names()
    assert "Upkeep -2" in rose.toolTip()

    holder.resize(CompassRose.NAME_THRESHOLD, 300)
    _settle(app)
    assert rose.shows_names()

    holder.resize(CompassRose.NAME_THRESHOLD - 1, 300)
    _settle(app)
    assert not rose.shows_names()
    assert not rose.grab().isNull()
    assert "Size +4" in rose.toolTip()


def test_laboratory_characteristic_card_wraps_working_line_when_narrow(
    app: QApplication,
) -> None:
    window = _window(app, 1600, 930)
    saga = window.saga
    assert saga is not None
    window.open_laboratory(saga.laboratories[0].id)
    _settle(app)
    page = window.page()
    assert isinstance(page, LaboratoryPage)

    card = page.characteristic_cards[0]
    working = page.working_lines[0]
    one_line = working.text()
    assert " · " in one_line
    assert "\n" not in one_line
    one_line_width = QFontMetricsF(working.font()).horizontalAdvance(one_line)
    assert card.minimumSizeHint().width() < one_line_width

    window.resize(1052, 930)
    _settle(app)
    wrapped = working.text()
    assert "\n" in wrapped
    assert "entered" in wrapped and "Virtues & Flaws" in wrapped
    assert " · " not in wrapped

    window.resize(1600, 930)
    _settle(app)
    assert working.text() == one_line


def test_laboratory_page_narrows_to_character_sheet_least_width(
    app: QApplication,
) -> None:
    window = _window(app, 1600, 930)
    window.show_character("char1")
    _settle(app)
    character_page = window.page()
    assert isinstance(character_page, CharacterSheet)
    character_least = character_page.minimumSizeHint().width()

    saga = window.saga
    assert saga is not None
    lab = saga.laboratories[0]
    lab.owner_id = ""
    window.open_laboratory(lab.id)
    _settle(app)
    lab_page = window.page()
    assert isinstance(lab_page, LaboratoryPage)
    lab_least = lab_page.minimumSizeHint().width()
    assert lab_least <= character_least

    window.resize(lab_least, 930)
    _settle(app)
    assert lab_page.rose.isVisible()
    assert lab_page.rose.width() <= 300
    assert len({card.geometry().top() for card in lab_page.characteristic_cards}) == 2

    window.resize(1366, 768)
    _settle(app)
    assert not lab_page.rose.isVisible()
    assert len({card.geometry().top() for card in lab_page.characteristic_cards}) == 1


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
    assert page.portrait.width() == COMPACT_PICTURE
    across, down = page.portrait.SHAPE
    assert page.portrait.height() == COMPACT_PICTURE * down // across, "as full"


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


def test_the_season_card_is_the_same_on_a_short_window(app):
    """The card keeps one look at every height: a short window draws the
    header compact, not the card."""
    window = _window(app, 1366, 768)
    window.show_character("char1")
    _settle(app)
    panel = window.season_panel
    assert isinstance(panel, SeasonPanel)
    short = (panel.size(), panel.date.text(), panel.medallion.radius)
    assert not panel.words.isHidden()
    assert panel.date.text() == "Spring 1220"
    window.resize(1366, 900)
    _settle(app)
    assert (panel.size(), panel.date.text(), panel.medallion.radius) == short


@pytest.mark.parametrize("height", [768, 900])
def test_the_season_card_keeps_its_words_clear_of_the_corners(app, height):
    """The date's letters and the medallion's disc lie clear of the card's
    corner flourishes (Scriptorum's: a curl, and a bracket with a dot at
    each end of its arms, as style/flourish.py draws them)."""
    window = _window(app, 1366, height)
    window.show_character("char1")
    _settle(app)
    panel = window.season_panel
    assert isinstance(panel, SeasonPanel)
    marks = _corner_marks(panel)
    medallion = panel.medallion
    disc = QPainterPath()
    disc.addEllipse(
        QPointF(medallion.geometry().center()), medallion.radius, medallion.radius
    )
    date = panel.date
    cap = date.fontMetrics().capHeight()
    letters = QRectF(
        date.x(), date.geometry().center().y() - cap / 2, date.width(), cap
    )
    for mark in marks:
        assert not disc.intersects(mark), (mark, disc.boundingRect())
        assert not mark.intersects(letters), (mark, letters)


def _corner_marks(panel: SeasonPanel) -> list[QRectF]:
    """Where the card's corner flourishes are drawn, each corner as its
    curl and its bracket's two arms (with their dots)."""
    edge = panel.CORNER_INSET + 3  # flourish.py draws 3 inside its rect
    arm = edge + panel.FLOURISH + 3.2
    w, h = panel.width(), panel.height()
    marks: list[QRectF] = []
    for left in (True, False):
        for top in (True, False):
            parts = [
                QRectF(0, 0, edge + 9, edge + 9),
                QRectF(0, edge - 1, arm, 2.2),
                QRectF(edge - 1, 0, 2.2, arm),
            ]
            for part in parts:
                x = part.x() if left else w - part.x() - part.width()
                y = part.y() if top else h - part.y() - part.height()
                marks.append(QRectF(x, y, part.width(), part.height()))
    return marks


def test_the_full_season_card_is_slim(app):
    """Full, the card is the medallion beside the date, with the words
    Advance Season under them."""
    window = _window(app, 1366, 900)
    window.show_character("char1")
    _settle(app)
    panel = window.season_panel
    assert isinstance(panel, SeasonPanel)
    medallion, date = panel.medallion.geometry(), panel.date.geometry()
    words = panel.words.geometry()
    assert date.left() >= medallion.right()
    assert date.top() < medallion.bottom()
    assert words.top() >= max(date.bottom(), medallion.bottom())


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


def _tallest_rail(app, height: int) -> Codex:
    """A magus's sheet, whose rail has the most chapters, `height` high."""
    window = _window(app, 1366, height)
    window.show_character("char1")
    _settle(app)
    codex = _codex(window)
    assert codex.rail.count() >= 11, "the tallest rail is a magus's"
    foot = window.season_panel
    assert foot is not None
    rail_foot = codex.rail.mapTo(codex.side, QPoint(0, codex.rail.height())).y()
    assert rail_foot <= foot.mapTo(codex.side, QPoint(0, 0)).y(), "under the card"
    return codex


def test_the_tallest_rail_shows_every_chapter_above_the_season_card(app):
    """From 980 high up, every chapter shows without scrolling, with The
    Troupe's row under them (Linux's fonts need more room than Windows')."""
    codex = _tallest_rail(app, 980)
    assert _rail_rows_shown(codex.rail) == codex.chapters()


@pytest.mark.parametrize("height", [768, 800, 850, 950, 1000])
def test_a_rail_scrolls_only_once_its_rows_are_short(app, height):
    """Whatever the window's height, the rail never scrolls rows it could
    have shown by drawing them short; what is still too many scrolls
    within the rail, above the card."""
    codex = _tallest_rail(app, height)
    if codex.rail.verticalScrollBar().maximum() > 0:
        assert codex.short_rows()


def test_resizing_restyles_the_rail_only_when_its_rows_change(app, monkeypatch):
    """The rail is restyled when its rows go short or full, not on every
    resize of the window."""
    codex = _tallest_rail(app, 1140)
    styled: list[bool] = []
    restyle = codex._style_rail
    monkeypatch.setattr(
        codex, "_style_rail", lambda: (styled.append(True), restyle())[1]
    )
    window = codex.window()
    for height in (1120, 1100, 1080):
        window.resize(1366, height)
        _settle(app)
    assert styled == []


def test_a_tall_window_draws_the_rail_rows_at_full_height(app):
    window = _window(app, 1366, 1100)
    window.show_character("char1")
    _settle(app)
    codex = _codex(window)
    assert not codex.short_rows()


def test_compact_draws_the_seals_and_dials_short(app):
    window = _window(app, 1366, 768)
    window.show_character("char1")
    _settle(app)
    header = window.page().findChild(SheetHeader)
    figures = header.findChildren(Seal) + header.findChildren(Dial)
    assert figures, "the character's header has no seals or dials"
    assert {figure.height() for figure in figures} == {64}
    window.resize(1366, 900)
    _settle(app)
    assert {figure.height() for figure in figures} == {104}


def test_a_figure_draws_inside_itself_full_or_compact(app):
    """Nothing a seal or dial draws, the notches round a dial's ring and
    the caption under it, falls past its edge, full size or compact."""
    window = _window(app, 1366, 768)
    window.open_covenant("cov1")
    _settle(app)
    seals = window.page().findChildren(Seal)
    window.show_character("char1")
    _settle(app)
    dials = window.page().findChildren(Dial)
    assert seals and dials
    for compact in (True, False):
        for figure in seals + dials:
            figure.set_compact(compact)
            assert figure.caption_rect().bottom() <= figure.height()
        for dial in dials:
            reach = dial.REACH * dial.scale()
            assert dial.ring.center().y() - reach >= 0, "a notch past the top"


def test_the_header_lays_out_again_only_when_it_changes(app, monkeypatch):
    window = _window(app, 1366, 768)
    window.show_character("char1")
    _settle(app)
    header = window.page().findChild(SheetHeader)
    told: list[bool] = []
    monkeypatch.setattr(
        sheet_header, "compact_figures", lambda _h, compact: told.append(compact)
    )
    header.set_compact(True)
    assert told == []
    header.set_compact(False)
    assert told == [False]


def test_the_laboratory_inspector_hint_shows_at_1366x768(app):
    window = _window(app, 1366, 768)
    window.open_laboratory(storage.load_saga("test_saga").laboratories[0].id)
    _settle(app)
    inspector = window.page().findChild(Inspector)
    assert inspector is not None and inspector.isVisible()
    assert page_summary.HINT in inspector.body.text(), "the hint closes the summary"
    shown = QRect(inspector.mapTo(window, QPoint(0, 0)), inspector.size())
    assert window.rect().contains(shown)
    (area,) = inspector.findChildren(QScrollArea)
    assert area.verticalScrollBar().maximum() == 0, "the hint needs no scrolling"


def test_the_seasons_page_is_compact_with_whole_labels(app):
    window = _window(app, 1366, 768)
    window.open_seasons()
    _settle(app)
    page = window.page()
    assert isinstance(page, SeasonsPage)
    emblem = page.header.symbol
    assert isinstance(emblem, Medallion)
    assert emblem.width() <= COMPACT_PICTURE
    window.resize(1440, 900)
    _settle(app)
    assert emblem.width() > COMPACT_PICTURE
    rail = _codex(window).rail
    for row in range(rail.count()):
        item = rail.item(row)
        assert item.toolTip() == "", f"{item.text()} is cut short"


def test_the_cards_follow_the_rail_dragged_shut(app):
    window = _window(app, 1440, 900)
    window.show_character("char1")
    _settle(app)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    codex = page.codex

    def left() -> int:
        return page.header.cards_widget().mapTo(page, QPoint(0, 0)).x()

    opened = left()
    codex.moveSplitter(0, 1)
    _settle(app)
    assert codex.sizes()[0] == 0
    # Left as far as the portrait's least track (HeaderGrid.setGeometry).
    assert left() < opened
    assert page.portrait.width() == page.portrait.LEAST.width()


def test_a_cut_line_with_room_shows_whole(app):
    """Cut short in a narrow row, the line still asks for its whole width,
    so the row widened again shows all of it."""
    words = "The sanctum of a magus of House Bonisagus"
    line = EndLine(words, "#000", serif(VALUE, italic=True))
    row = QWidget()
    box = QHBoxLayout(row)
    box.addWidget(line)
    box.addStretch(1)
    line.set_cut(True)
    row.resize(200, 40)
    row.show()
    _settle(app)
    assert line.text() != words, "too narrow: cut short"
    row.resize(900, 40)
    _settle(app)
    assert line.text() == words
    assert line.toolTip() == ""


def test_the_covenant_rail_shows_whole_labels(app):
    window = _window(app, 1440, 900)
    window.open_covenant("cov1")
    _settle(app)
    rail = _codex(window).rail
    for row in range(rail.count()):
        item = rail.item(row)
        assert item.toolTip() == "", f"{item.text()} is cut short"
