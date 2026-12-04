"""The marks that carry meaning are drawn in the palette's mark colour (a
gauge's fill, a pip, a lit edge), which stands out on every ground, while
the gilt (accent) stays for decoration. Each page here is drawn in a
palette whose mark is a colour nothing else uses, so the mark is found by
its colour."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QStandardItemModel
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QPushButton,
    QStyleOptionGraphicsItem,
    QStyleOptionViewItem,
    QWidget,
)
from support import everything_saga

from ars_magica_manager import atlas, meeting, title_page, updates
from ars_magica_manager.gui import atlas as atlas_page
from ars_magica_manager.gui import conflicts as drawing
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui import updates as update_page
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.conflicts import FightPage, SiegeBody
from ars_magica_manager.gui.familiar import FamiliarPage
from ars_magica_manager.gui.figures import (
    CompassRose,
    FatigueLadder,
    TraitBar,
    bar_list,
)
from ars_magica_manager.gui.hall import GrandHall
from ars_magica_manager.gui.research import StepPath, research_chapter
from ars_magica_manager.gui.saga_content import SagaContentPage
from ars_magica_manager.gui.season_panel import SeasonPanel
from ars_magica_manager.gui.style.ornaments import ledger_entry
from ars_magica_manager.gui.style.sheet import style_sheet
from ars_magica_manager.gui.title import TitleScreen
from ars_magica_manager.gui.widgets import (
    ROW_HEIGHT,
    XP_BAR,
    ClickableCard,
    Pips,
    XpBarDelegate,
)
from ars_magica_manager.gui.worksheet import MeterBar
from ars_magica_manager.models import (
    BondPower,
    Breakthrough,
    Covenant,
    Saga,
    Tribunal,
)
from ars_magica_manager.sheets import laboratory as cs_lab
from ars_magica_manager.style import palettes as pal
from ars_magica_manager.worksheet_feedback import Meter

#: A mark colour no other part of the page is drawn in: a magenta.
MARK = "#F010E0"
#: A dark House palette whose accent is far from its mark.
P = pal.Palette("Marked", dark=True, colours={**pal.TREMERE.colours, "mark": MARK})


@pytest.fixture(scope="module", autouse=True)
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def test_confidence_pips_are_drawn_in_the_mark() -> None:
    saga = everything_saga()
    sheet = CharacterSheet(saga, saga.characters[0], P, run=lambda _command: None)
    pips = sheet.findChildren(Pips)
    assert pips
    assert {pip.colour for pip in pips} == {MARK}


def test_mastery_stars_are_drawn_in_the_mark() -> None:
    saga = everything_saga()
    magus = next(c for c in saga.characters if c.spells_known)
    sheet = CharacterSheet(saga, magus, P, run=lambda _command: None)
    sheet.open_chapter("Hermetic Magic")
    model = sheet.spell_view.model()
    column = next(
        c
        for c in range(model.columnCount())
        if model.headerData(c, Qt.Orientation.Horizontal) == "Mastery"
    )
    brush = model.index(0, column).data(Qt.ItemDataRole.ForegroundRole)
    assert brush.color().name().upper() == MARK


def _sized(widget: QWidget, width: int) -> QWidget:
    widget.resize(width, widget.sizeHint().height() or widget.minimumHeight())
    return widget


def _marked(widget: QWidget) -> int:
    """How many of `widget`'s pixels are drawn in the mark (_marked_in)."""
    return _marked_in(widget.grab().toImage())


def _marked_in(image: QImage) -> int:
    """How many of `image`'s pixels are drawn in the mark, or in the mark
    blended at an antialiased edge (strongly magenta)."""
    image = image.convertToFormat(QImage.Format.Format_RGB32)
    data = bytes(image.constBits())
    # Each pixel is blue, green, red, then an unused byte.
    return sum(
        1
        for blue, green, red in zip(data[0::4], data[1::4], data[2::4], strict=True)
        if red - green > 90 and blue - green > 90
    )


def _fight_page(monkeypatch: pytest.MonkeyPatch, pips: list[str]) -> FightPage:
    """The everything saga's fray, every bandit lightly wounded; the
    colour of each fighter's fatigue pips is noted in `pips`, and the pips
    left undrawn."""
    saga = everything_saga()
    fight = saga.fights[0]
    for side in fight.sides:
        for combatant in side.combatants:
            combatant.wounds.light = 1
    monkeypatch.setattr(
        drawing, "_pips", lambda _g, _fx, _cy, _level, colour: pips.append(colour)
    )
    page = FightPage(saga, fight, P, lambda _c: None, lambda _c: None)
    page.resize(1366, 768)
    return page


def test_a_fighters_fatigue_pips_are_drawn_in_the_mark(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pips: list[str] = []
    _fight_page(monkeypatch, pips).grab()
    assert pips
    assert set(pips) == {MARK}


def test_a_fighters_light_wound_boxes_are_drawn_in_the_mark(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The acting fighter's bracket is in the mark too: left unmarked here,
    # so only the wound boxes count.
    real = drawing.ledger_entry
    monkeypatch.setattr(
        drawing,
        "ledger_entry",
        lambda g, rect, p, marked=False: real(g, rect, p, marked=False),
    )
    assert _marked(_fight_page(monkeypatch, [])) > 50


def test_a_labs_compass_rose_draws_the_points_that_add_in_the_mark() -> None:
    rows = [
        cs_lab.Characteristic(f"c{i}", f"C{i}", manual=3, virtues=0, flaws=0)
        for i in range(8)
    ]
    assert _marked(CompassRose(rows, P)) > 200


def test_an_app_update_notice_is_written_in_the_readable_accent() -> None:
    notice = updates.Notice(updates.UPDATE, "9.9.9", "Armarius 9.9.9 is available")
    assert update_page.notice_colour(notice, P) == P["text-accent"]


def test_a_sieges_garrison_gauge_fills_in_the_mark(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fills: dict[str, str] = {}
    real = drawing.gauge

    def noted(
        g: object, rect: object, label: str, value: object, colour: str, *rest: object
    ) -> None:
        fills[label] = colour
        real(g, rect, label, value, colour, *rest)

    monkeypatch.setattr(drawing, "gauge", noted)
    saga = everything_saga()
    body = SiegeBody(saga, saga.sieges[0], P)
    body.resize(1200, body.minimumHeight())
    body.grab()
    assert fills["Garrison"] == MARK


def test_the_acting_entry_is_bracketed_in_the_mark() -> None:
    image = QImage(200, 80, QImage.Format.Format_RGB32)
    image.fill(QColor(P["background"]))
    painter = QPainter(image)
    ledger_entry(painter, QRectF(40, 10, 140, 60), P, marked=True)
    painter.end()
    assert _marked_in(image) > 20


def test_a_traits_bar_fills_in_the_mark() -> None:
    bar = TraitBar(3, P)
    bar.resize(120, 14)
    assert _marked(bar) > 20


def test_a_score_bar_fills_in_the_mark() -> None:
    bars = bar_list([("Leadership", 3, True)], P)
    bars.resize(300, 30)
    assert _marked(bars) > 20


def test_an_xp_bar_is_inked_in_the_mark() -> None:
    model = QStandardItemModel(1, 1)
    model.setData(model.index(0, 0), (0.6, "12 of 20"), XP_BAR)
    option = QStyleOptionViewItem()
    option.rect = QRect(0, 0, 260, ROW_HEIGHT)
    image = QImage(260, ROW_HEIGHT, QImage.Format.Format_RGB32)
    image.fill(QColor(P["background"]))
    painter = QPainter(image)
    XpBarDelegate(P).paint(painter, option, model.index(0, 0))
    painter.end()
    assert _marked_in(image) > 20


def test_a_meter_fills_in_the_mark() -> None:
    assert MeterBar(Meter("Native Language", 0, 75), P).colour() == MARK


def test_the_current_fatigue_step_is_filled_in_the_mark() -> None:
    ladder = FatigueLadder([("Fresh", 0, False), ("Winded", 0, True)], P)
    assert f"background:{MARK}" in ladder.chip("Winded").styleSheet()
    assert MARK not in ladder.chip("Fresh").styleSheet()


def _badged(card: QWidget) -> bool:
    """Whether a solid badge on `card` is filled in the mark."""
    return any(
        f"background:{MARK}" in label.styleSheet()
        for label in card.findChildren(QLabel)
    )


def test_research_steps_are_ringed_in_the_mark() -> None:
    assert _marked(_sized(StepPath(Breakthrough("A Breakthrough"), P), 480)) > 20


def test_a_reached_goal_is_edged_and_badged_in_the_mark() -> None:
    saga = everything_saga()
    magus = saga.characters[0]
    goal = Breakthrough("A Breakthrough", reached=True)
    chapter = research_chapter(saga, magus, P, None, lambda *_: None, only=[goal])
    [card] = chapter.findChildren(ClickableCard)
    assert card.edge == MARK
    assert _badged(card)


def test_the_core_books_card_is_edged_and_badged_in_the_mark() -> None:
    page = SagaContentPage(everything_saga(), P)
    books = page.codex.chapter(page.codex.chapters().index("Books"))
    marked = [c for c in books.findChildren(ClickableCard) if c.edge == MARK]
    assert marked
    assert all(_badged(card) for card in marked)


def test_a_bond_powers_level_is_badged_in_the_mark() -> None:
    saga = everything_saga()
    familiar = saga.familiars[0]
    familiar.bond_powers = [BondPower("b1", "Silent Wings", 10, "Perdo", "Imaginem")]
    page = FamiliarPage(saga, familiar, P, run=lambda _c: None)
    powers = page.codex.chapter(page.codex.chapters().index("Bond Powers"))
    [level] = [
        label for label in powers.findChildren(QLabel) if label.text() == "Level 10"
    ]
    assert f"background:{MARK}" in level.styleSheet()


def _rhine() -> tuple[Saga, Tribunal]:
    """The everything saga with its Rhine Tribunal's meeting opened."""
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    opening = meeting.hold(saga, rhine)
    opening.apply({f.key: f.value for f in opening.fields() if f.kind != "info"})
    return saga, rhine


def _tally_bar_only(drawn: GrandHall) -> QImage:
    """The Hall's picture below its floor: the tally bar and its counts."""
    image = drawn.grab().toImage()
    floor = round(drawn.width() * drawn.seat_layout().height)
    return image.copy(0, floor, image.width(), image.height() - floor)


def _drawn_in(image: QImage, colour: str) -> int:
    """How many of `image`'s pixels are `colour`, give or take a little."""
    want = QColor(colour)
    image = image.convertToFormat(QImage.Format.Format_RGB32)
    data = bytes(image.constBits())
    return sum(
        1
        for blue, green, red in zip(data[0::4], data[1::4], data[2::4], strict=True)
        if abs(red - want.red()) + abs(green - want.green()) + abs(blue - want.blue())
        < 24
    )


def test_the_halls_decided_seats_are_edged_in_their_sides_edge() -> None:
    # The edge, not the mark, carries a seat's contrast: gold-brown on the
    # gold, deep crimson on the crimson.
    saga, rhine = _rhine()
    drawn = GrandHall(saga, rhine, rhine.cases[0], P)
    drawn.resize(800, drawn.heightForWidth(800))
    image = drawn.grab().toImage()
    floor = round(drawn.width() * drawn.seat_layout().height)
    seats = image.copy(0, 0, image.width(), floor)
    edged = _drawn_in(seats, P["vote-for-edge"]) + _drawn_in(
        seats, P["vote-against-edge"]
    )
    assert edged > 20
    assert _marked_in(seats) == 0


def test_the_halls_tally_bar_is_outlined_in_the_mark() -> None:
    saga, rhine = _rhine()
    drawn = GrandHall(saga, rhine, rhine.cases[0], P)
    drawn.resize(800, drawn.heightForWidth(800))
    assert _marked_in(_tally_bar_only(drawn)) > 20


def test_a_map_pin_is_ringed_in_the_mark(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(atlas_page, "KEPT", atlas_page._Kept())
    saga = Saga("pinned", "Pinned", covenants=[Covenant("cov", "pinned", "Durenmar")])
    m = atlas.add_map(saga, "A Blank Map")
    atlas.place_pin(saga, m.id, "covenants", "cov", 0.5, 0.5)
    chapter = atlas_page.AtlasChapter(
        saga, P, lambda _c: None, lambda *_a: None, lambda *_a: None
    )
    assert chapter.view is not None
    [pin] = chapter.view.pins
    image = QImage(120, 120, QImage.Format.Format_RGB32)
    image.fill(QColor(P["background"]))
    painter = QPainter(image)
    painter.translate(60, 40)
    pin.paint(painter, QStyleOptionGraphicsItem(), None)
    painter.end()
    assert _marked_in(image) > 20


def test_a_focused_field_and_a_hovered_picker_are_edged_in_the_mark() -> None:
    sheet = " ".join(style_sheet(P, "serif").split())
    assert f"QPlainTextEdit:focus {{ border: 1px solid {MARK}; }}" in sheet
    assert f"QPushButton#picker:hover {{ border: 1px solid {MARK}; }}" in sheet


def test_a_title_choice_is_edged_in_the_mark_under_the_mouse_or_focus() -> None:
    page = title_page.title_page([], joining=True, joined={})
    screen = TitleScreen(page, P, lambda _key: None)
    choices = [
        b for b in screen.findChildren(QPushButton) if b.objectName() == "titleChoice"
    ]
    assert choices
    for choice in choices:
        sheet = " ".join(choice.styleSheet().split())
        assert f"QPushButton#titleChoice:focus {{ border: 2px solid {MARK};" in sheet


def test_a_clickable_card_is_edged_in_the_mark_under_the_mouse() -> None:
    card = ClickableCard(P)
    assert f"QFrame#card:hover {{ border:1px solid {MARK};" in card.styleSheet()


def test_the_season_panel_is_edged_in_the_mark_when_it_has_the_focus() -> None:
    panel = SeasonPanel(everything_saga(), P, lambda: None)
    panel.resize(panel.sizeHint())
    panel.show()
    panel.activateWindow()
    panel.setFocus()
    QApplication.processEvents()
    assert panel.hasFocus()
    assert _marked(panel) > 20
    panel.close()
