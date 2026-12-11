"""The top of a character's, a familiar's or a creature's desktop sheet:
the portrait (or a symbol in its frame) over the rail, the Characteristic
cards from the rail's edge to the right edge, their Edit button and the
bookmark at the end of the name's row; the cards in one row or two, as
chosen in the Manage chapter and kept for every sheet."""

from __future__ import annotations

import os
from collections.abc import Callable

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, QSizeF, Qt
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import QApplication, QPushButton, QWidget
from sagas import _sample_saga_with_covenant
from support import everything_saga

from ars_magica_manager import familiars as fam
from ars_magica_manager import seat, settings
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.bestiary import CreaturePage
from ars_magica_manager.gui.bookmark import Ribbon
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.familiar import FamiliarPage
from ars_magica_manager.gui.sheet_header import (
    CHARACTERISTICS_LAYOUT,
    ONE_ROW,
    TWO_ROWS,
    Caption,
    CharacteristicCards,
    Frame,
    characteristics_layout,
    remember_characteristics_layout,
)
from ars_magica_manager.gui.style import liveries
from ars_magica_manager.gui.style.pieces import PAGE_MARGIN
from ars_magica_manager.gui.style.tokens import S
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.gui.widgets import FOOT_GAP, ClickableCard
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import (
    AnimalForm,
    Characteristics,
    VirtueFlawInstance,
)


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _settle() -> None:
    for _ in range(8):
        QApplication.processEvents()


def _shown_sheet(
    animal: bool = False, in_creation: bool = False, name: str = ""
) -> CharacterSheet:
    """The first character's sheet (renamed `name`, if given) in a shown
    window, 1600 by 1000."""
    window = MainWindow(saga_ids=[])
    saga = _sample_saga_with_covenant()
    saga.characters[0].in_creation = in_creation
    if name:
        saga.characters[0].name = name
    if animal:
        saga.characters[0].animal = AnimalForm("hoofed", "Horse", "Horse")
    window.load(saga)
    window.show_character(saga.characters[0].id)
    window.resize(1600, 1000)
    window.show()
    _settle()
    sheet = window.sheet_area.findChild(CharacterSheet)
    assert sheet is not None
    sheet.window_ = window  # keep the window alive with the sheet
    return sheet


def _shown_familiar(bound: bool = True) -> FamiliarPage:
    """A magus's familiar's page (bound, or not yet with Cunning) in a
    shown window, 1600 by 1000."""
    window = MainWindow(saga_ids=[])
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    familiar = fam.bind_familiar(saga, magus, "Nox", bound=bound)
    familiar.characteristics = Characteristics(intelligence=-1, quickness=3)
    window.load(saga)
    window.open_familiar(familiar.id)
    window.resize(1600, 1000)
    window.show()
    _settle()
    page = window.sheet_area.findChild(FamiliarPage)
    assert page is not None
    page.window_ = window  # keep the window alive with the page
    return page


def _shown_creature(detail: str = "") -> CreaturePage:
    """Aeolus, a creature of the Bestiary with Cunning (and any `detail`),
    in a shown window, 1600 by 1000."""
    window = MainWindow(saga_ids=[])
    saga = everything_saga()
    aeolus = next(c for c in saga.creatures if c.id == "aeolus")
    aeolus.cunning = True
    if detail:
        aeolus.detail = detail
    window.load(saga)
    window.open_creature("aeolus")
    window.resize(1600, 1000)
    window.show()
    _settle()
    page = window.sheet_area.findChild(CreaturePage)
    assert page is not None
    page.window_ = window  # keep the window alive with the page
    return page


#: A page whose header sits over its Codex.
Page = CharacterSheet | FamiliarPage | CreaturePage


def _x(sheet: Page, widget: QWidget) -> int:
    return widget.mapTo(sheet, QPoint(0, 0)).x()


def _placed(sheet: Page, where: str) -> QWidget:
    widget = sheet.header.grid.widget_at(where)
    assert widget is not None
    return widget


def _card_rows(sheet: Page) -> int:
    captions = _placed(sheet, "cards").findChildren(Caption)
    return len({caption.mapTo(sheet, QPoint(0, 0)).y() for caption in captions})


def _chips(sheet: Page) -> dict[str, QPushButton]:
    """The Manage chapter's One row and Two rows chips, by their words."""
    manage = sheet.codex.chapter(sheet.chapters().index("Manage"))
    return {
        button.text(): button
        for button in manage.findChildren(QPushButton)
        if button.text() in ("One row", "Two rows")
    }


def test_the_cards_sit_in_two_rows_until_one_row_is_chosen(app):
    assert characteristics_layout() == TWO_ROWS
    remember_characteristics_layout(ONE_ROW)
    assert characteristics_layout() == ONE_ROW
    assert settings.load_settings()[CHARACTERISTICS_LAYOUT] == ONE_ROW
    settings.update_settings(**{CHARACTERISTICS_LAYOUT: "sideways"})
    assert characteristics_layout() == TWO_ROWS


def test_the_cards_run_from_the_rail_to_the_right_edge_as_the_codex_changes(app):
    sheet = _shown_sheet()
    inspector = sheet.codex.sizes()[2]
    _follows_the_codex(sheet)
    assert sheet.codex.sizes()[2] != inspector


def _shown_edits(page: Page) -> list[QPushButton]:
    """The Edit buttons for the Characteristics showing at the end of the
    name's row."""
    return [
        button
        for button in _placed(page, "side").findChildren(QPushButton)
        if button.isVisible() and button.toolTip() == "Edit Characteristics"
    ]


@pytest.mark.parametrize("in_creation", [True, False])
def test_a_characters_characteristics_follows_edit_only_in_creation(
    app: object, in_creation: bool
):
    """A character's Characteristics sits in the name row's buttons, after
    Edit, not by the bookmark; In Play it is hidden."""
    sheet = _shown_sheet(in_creation=in_creation)
    assert _shown_edits(sheet) == []
    button = sheet.characteristics_edit
    assert button.isVisible() == in_creation
    assert button in _placed(sheet, "info").findChildren(QPushButton)
    if in_creation:
        assert _x(sheet, button) > _x(sheet, sheet.info_edit)


def test_a_read_only_seat_has_no_characteristics_button(
    app: object, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(seat, "read_only", lambda part="": True)
    sheet = _shown_sheet(in_creation=True)
    assert not sheet.characteristics_edit.isVisible()


def test_tab_goes_through_the_name_rows_buttons_in_order(app: object):
    """Toggle, Sanctum, Edit, Characteristics: the order they read in."""
    sheet = _shown_sheet(in_creation=True)
    block = sheet.characteristics_edit.parentWidget()
    assert block is not None
    buttons = [
        w
        for w in block.findChildren(QWidget)
        if w.isVisible() and w.focusPolicy() & Qt.FocusPolicy.TabFocus
    ]
    order: list[QWidget] = []
    widget: QWidget | None = buttons[0]
    while widget is not None and len(order) < len(buttons):
        if widget in buttons:
            order.append(widget)
        widget = widget.nextInFocusChain()
    # The toggle's own buttons first, then the rest.
    toggle = buttons[: len(buttons) - 3]
    assert toggle and order[: len(toggle)] == toggle
    assert order[-3:] == [
        sheet.sanctum_button,
        sheet.info_edit,
        sheet.characteristics_edit,
    ]


def test_a_familiars_and_a_creatures_edit_beside_the_cards_always_show(app):
    assert len(_shown_edits(_shown_familiar())) == 1
    assert len(_shown_edits(_shown_creature())) == 1


def test_edit_and_the_bookmark_stay_when_the_inspector_is_dragged_shut(app):
    sheet = _shown_sheet(in_creation=True)
    rail, chapter, inspector = sheet.codex.sizes()
    sheet.codex.setSizes([rail, chapter + inspector, 0])
    _settle()
    assert sheet.codex.sizes()[2] == 0
    side = _placed(sheet, "side")
    assert side.width() >= side.minimumSizeHint().width()
    assert side.geometry().right() < sheet.header.width()


def test_the_header_needs_no_more_room_than_the_rail_and_its_name_row(app: object):
    """The name's row starts past the portrait's track, its name cut short
    where room runs out, so the header asks no more room than the rail and
    the row at its least; in a narrow window the portrait keeps its least."""
    sheet = _shown_sheet()
    least = sheet.header.minimumSizeHint().width()
    info = _placed(sheet, "info").minimumSizeHint().width()
    side = _placed(sheet, "side").sizeHint().width()
    portrait = sheet.portrait.LEAST.width()
    track = max(sheet.header.grid.rail, portrait + FOOT_GAP)
    assert least <= track + PAGE_MARGIN + info + S + side + PAGE_MARGIN
    sheet.window_.resize(200, 900)
    _settle()
    assert _placed(sheet, "info").width() >= info
    assert sheet.portrait.width() >= portrait


def test_the_cards_get_their_whole_width_at_the_headers_hint(app):
    sheet = _shown_sheet()
    grid = sheet.header.grid
    cards = _placed(sheet, "cards").sizeHint().width()
    assert grid.sizeHint().width() >= grid.rail + cards + 2 * PAGE_MARGIN


@pytest.mark.parametrize("width", [1366, 1600])
@pytest.mark.parametrize(("layout", "across"), [(ONE_ROW, 8), (TWO_ROWS, 4)])
def test_the_cards_share_the_width_from_the_rail_to_the_right_edge(
    app, width, layout, across
):
    """At 1366 and 1600 wide each card gets its share of the whole width
    past the rail, and the captions are whole words where every one fits.
    (Tall enough for the full header: a short window's cards are always
    one row.)"""
    remember_characteristics_layout(layout)
    sheet = _shown_sheet()
    sheet.window_.resize(width, 900)
    _settle()
    cards = _placed(sheet, "cards")
    right = _x(sheet, sheet.header) + sheet.header.width()
    span = right - _x(sheet, sheet.codex.pages) - 2 * PAGE_MARGIN
    assert cards.width() == span
    share = (span - S * (across - 1)) // across
    shown = cards.findChildren(ClickableCard)
    assert all(abs(card.width() - share) <= 1 for card in shown)
    captions = cards.findChildren(Caption)
    whole = all(c.needs() <= c.width() for c in captions)
    assert [c.text() for c in captions] == [
        c.words if whole else c.short for c in captions
    ]
    assert whole


def test_the_cards_start_wherever_the_rails_edge_is(app):
    """The cards' track starts past the rail, wherever the Codex says its
    edge is (fit, on a drag or a resize)."""
    sheet = _shown_sheet()
    grid = sheet.header.grid
    grid.set_rail(sheet.codex.sizes()[0] + 120)
    _settle()
    cards = _placed(sheet, "cards")
    assert cards.x() == grid.rail + PAGE_MARGIN
    sheet.header.fit()
    _settle()
    _lined_up(sheet)


def test_a_long_name_keeps_its_row_clear_of_edit_and_the_bookmark(app):
    """The name's row, its buttons included, is never squeezed under its
    least width by the bookmark at its end: in the compact header, on a
    narrow window or with a long name, it runs on over the portrait's
    track, and nothing in it is cut off."""
    sheet = _shown_sheet(
        in_creation=True, name="Bartholomaeus Constantinus of the Northern Marches"
    )
    for width in (1366, 1000):
        sheet.window_.resize(width, 768)
        _settle()
        info, side = _placed(sheet, "info"), _placed(sheet, "side")
        assert info.width() >= info.minimumSizeHint().width()
        assert side.width() >= side.minimumSizeHint().width()
        assert info.geometry().right() < side.geometry().left()
        assert side.geometry().right() <= sheet.header.width()


def test_the_house_symbol_stays_inside_a_small_frame(app):
    sheet = _shown_sheet()
    portrait = sheet.portrait
    portrait.resize(portrait.LEAST)
    inner = portrait.inner()
    assert inner.contains(portrait.symbol_place(inner))


def test_a_layout_is_laid_out_even_when_the_settings_cannot_be_kept(app, monkeypatch):
    sheet = _shown_sheet()

    def unwritable(**_values: object) -> None:
        raise OSError("read-only")

    monkeypatch.setattr(settings, "update_settings", unwritable)
    _chips(sheet)["One row"].click()
    _settle()
    assert _card_rows(sheet) == 1


def _themed_sheet(
    theme: str,
    in_creation: bool,
    name: str = "Leandro of Bonisagus",
    setting: str = "",
) -> CharacterSheet:
    """A character's sheet (Leandro of Bonisagus's, unless `name`d, with
    any `setting` in the line under the name) in `theme` (light), in a
    window shown at the app's own size, 1400 by 900."""
    window = MainWindow(saga_ids=[])
    window.choose_theme(theme, False)
    saga = _sample_saga_with_covenant()
    saga.characters[0].in_creation = in_creation
    saga.characters[0].name = name
    saga.characters[0].background.setting = setting
    window.load(saga)
    window.show_character(saga.characters[0].id)
    window.resize(1400, 900)
    window.show()
    _settle()
    sheet = window.sheet_area.findChild(CharacterSheet)
    assert sheet is not None
    sheet.window_ = window  # keep the window alive with the sheet
    return sheet


#: Scriptorum, the app's own; Bonisagus, a True Lineage House; and
#: Flambeau, whose display face sets the widest name.
WIDE_THEMES = ["Scriptorum", "Bonisagus", "Flambeau"]


@pytest.mark.parametrize("in_creation", [False, True])
@pytest.mark.parametrize("theme", WIDE_THEMES)
def test_the_portrait_keeps_the_rails_width_at_the_apps_own_size(
    app: object, theme: str, in_creation: bool
):
    """At 1400 by 900 the name's row makes room for the portrait, not the
    portrait for the row: the frame is the largest 4:5 in the rail's
    whole track."""
    sheet = _themed_sheet(theme, in_creation)
    assert sheet.window_.width() == 1400
    assert _frame(sheet) == Frame.fit(_track(sheet))
    assert _four_by_five(_frame(sheet))


@pytest.mark.parametrize("theme", WIDE_THEMES)
def test_every_full_header_fits_a_1536_wide_screen(app: object, theme: str):
    """A 1920 by 1080 laptop at 125% is 1536 by 864, tall enough for the
    full header: the page In Creation, its widest, still fits it."""
    sheet = _themed_sheet(theme, in_creation=True)
    assert not sheet.header.compact
    assert sheet.window_.minimumSizeHint().width() <= 1536


#: A name longer than the row has room for at the app's own size.
LONG_NAME = "Aurelianus Constantinus Maximilianus of Bonisagus"

#: A setting that makes the line under the name longer than the row.
LONG_SETTING = (
    "In the shadow of the ruined abbey of Saint Columba, on the windswept"
    " western shore of the Isle of Mull"
)


@pytest.mark.parametrize("in_creation", [False, True])
@pytest.mark.parametrize("theme", WIDE_THEMES)
def test_a_long_name_leaves_the_portrait_the_rails_whole_track(
    app: object, theme: str, in_creation: bool
):
    """The name's row starts past the portrait's track, however long the
    name: the frame is as wide as the rail's track."""
    sheet = _themed_sheet(theme, in_creation, name=LONG_NAME)
    assert _frame(sheet).width() == sheet.codex.pages.x() - FOOT_GAP
    assert _frame(sheet) == Frame.fit(_track(sheet))


@pytest.mark.parametrize("theme", [theme.name for theme in liveries.THEMES])
def test_a_long_name_never_makes_the_window_wider_than_a_1536_screen(
    app: object, theme: str
):
    """In Creation, the widest page, with a long name, in every theme."""
    sheet = _themed_sheet(theme, in_creation=True, name=LONG_NAME)
    assert sheet.window_.minimumSizeHint().width() <= 1536


def test_a_long_title_ends_in_an_ellipsis_with_the_whole_in_its_tooltip(
    app: object,
):
    """Short of room, the line under the name is cut short, the whole of
    it in its tooltip, and the name stays whole; with room, neither."""
    sheet = _themed_sheet("Scriptorum", True, setting=LONG_SETTING)
    line, name = sheet.title.line, sheet.title.name
    assert line is not None
    assert line.text().endswith("…")
    assert line.toolTip() == line.words
    assert name.shown() == name.name
    assert name.toolTip() == ""
    sheet.window_.resize(3000, 900)
    _settle()
    assert line.text() == line.words
    assert line.toolTip() == ""


def test_a_name_too_long_even_with_the_title_cut_ends_in_an_ellipsis(
    app: object,
):
    """A name longer than the row is cut short too, the whole of it in its
    tooltip; with room, it is whole again."""
    sheet = _themed_sheet("Flambeau", True, name=LONG_NAME)
    name = sheet.title.name
    assert name.shown().endswith("…")
    assert name.shown() != LONG_NAME
    assert name.toolTip() == LONG_NAME
    sheet.window_.resize(3000, 900)
    _settle()
    assert name.shown() == LONG_NAME
    assert name.toolTip() == ""


def test_the_portrait_is_never_narrower_than_120(app: object):
    """However narrow the window, the frame is no strip: 120 wide at least,
    the whole header's height."""
    sheet = _themed_sheet("Flambeau", in_creation=True)
    sheet.window_.resize(400, 900)
    _settle()
    assert sheet.portrait.width() >= 120


def test_at_its_least_width_the_header_is_no_taller(app: object):
    """At the window's least width the buttons wrap to fit within the row,
    and the header is no taller than with them on one line."""
    sheet = _themed_sheet("Flambeau", in_creation=True)
    sheet.window_.resize(2000, 900)
    _settle()
    tall = sheet.header.height()
    sheet.window_.resize(400, 900)
    _settle()
    block = sheet.characteristics_edit.parentWidget()
    assert block is not None
    assert block.height() > block.sizeHint().height()  # wrapped
    assert sheet.header.height() == tall
    side = _placed(sheet, "side")
    assert _x(sheet, sheet.characteristics_edit) < _x(sheet, side)


def _button_lines(sheet: CharacterSheet) -> int:
    """How many lines the name row's buttons sit on."""
    buttons = [sheet.info_edit, sheet.characteristics_edit]
    return len({button.mapTo(sheet, QPoint(0, 0)).y() for button in buttons})


def test_the_buttons_wrap_within_the_rows_height_when_the_window_narrows(
    app: object,
):
    """Wide, the buttons sit on one line; narrowed, they wrap onto another
    within the row's height, so the header is no taller, and the bookmark
    still ends the row. They wrap before the name or the line under it is
    cut short."""
    sheet = _themed_sheet("Scriptorum", in_creation=True)
    sheet.window_.resize(1800, 900)
    _settle()
    assert _button_lines(sheet) == 1
    tall = sheet.header.height()
    sheet.window_.resize(1400, 900)
    _settle()
    assert _button_lines(sheet) == 2
    block = sheet.characteristics_edit.parentWidget()
    assert block is not None
    assert block.height() >= block.heightForWidth(block.width())  # none clipped
    line = sheet.title.line
    assert line is not None
    assert line.text() == line.words
    assert sheet.title.name.shown() == sheet.title.name.name
    assert sheet.header.height() == tall
    side = _placed(sheet, "side")
    for button in (sheet.info_edit, sheet.characteristics_edit):
        assert _x(sheet, button) + button.width() < _x(sheet, side)


# The portrait frame: always 4:5, the largest that fits its track, at the
# track's top and centred across it.


def _four_by_five(frame: QRect | QSize) -> bool:
    """4:5, to the pixel its height is rounded to."""
    across, down = Frame.SHAPE
    return abs(frame.width() * down - frame.height() * across) <= across / 2


@pytest.mark.parametrize(
    ("track", "fitted"),
    [
        (QRect(10, 20, 200, 400), QRect(10, 20, 200, 250)),  # tall: the top
        (QRect(10, 20, 300, 250), QRect(60, 20, 200, 250)),  # wide: centred
        (QRect(0, 0, 167, 248), QRect(0, 0, 167, 209)),  # the rail's own
        (QRect(0, 0, 100, 400), QRect(0, 0, 100, 125)),  # under the least
    ],
)
def test_a_frame_is_the_largest_four_by_five_in_its_track(track: QRect, fitted: QRect):
    assert Frame.fit(track) == fitted
    assert _four_by_five(Frame.fit(track))


@pytest.mark.parametrize(
    ("picture", "kept"),
    [
        (QSize(400, 1000), QRectF(0, 0, 400, 500)),  # tall: its top
        (QSize(1000, 500), QRectF(300, 0, 400, 500)),  # wide: its middle
        (QSize(400, 500), QRectF(0, 0, 400, 500)),  # 4:5: all of it
    ],
)
def test_a_picture_is_cropped_to_four_by_five_keeping_a_face(
    picture: QSize, kept: QRectF
):
    assert Frame.crop(picture, QSizeF(160, 200)) == kept


def test_a_frame_squeezed_to_nothing_crops_nothing():
    assert Frame.crop(QSize(400, 500), QSizeF(8, 0)) == QRectF()


def test_a_frame_is_never_under_120_by_150(app: object):
    sheet = _shown_sheet()
    sheet.header.grid.set_rail(0)
    sheet.window_.resize(400, 1000)
    _settle()
    assert _placed(sheet, "portrait").width() >= 120
    assert _placed(sheet, "portrait").height() >= 150


def _track(page: Page) -> QRect:
    """The portrait's track, in the page: over the rail, the header's height."""
    header = page.header.mapTo(page, QPoint(0, 0))
    width = page.codex.pages.x() - FOOT_GAP
    return QRect(_x(page, page.codex.side), header.y(), width, page.header.height())


def _frame(page: Page) -> QRect:
    frame = _placed(page, "portrait")
    return QRect(frame.mapTo(page, QPoint(0, 0)), frame.size())


def test_the_portrait_is_the_largest_four_by_five_over_the_rail(app):
    sheet = _shown_sheet()
    assert _frame(sheet) == Frame.fit(_track(sheet))
    assert _frame(sheet).width() == sheet.codex.pages.x() - FOOT_GAP
    assert _four_by_five(_frame(sheet))


def test_a_rail_dragged_wide_keeps_a_four_by_five_centred_over_it(app):
    """Wider than the header is tall allows, the frame keeps its shape,
    centred over the rail, and the header grows no taller."""
    sheet = _shown_sheet()
    tall = sheet.header.height()
    grid = sheet.header.grid
    grid.set_rail(tall + FOOT_GAP)  # a track as wide as the header is tall
    _settle()
    frame = _placed(sheet, "portrait").geometry()
    assert _four_by_five(frame)
    assert frame.width() < tall
    assert frame.height() <= tall == sheet.header.height()
    middle = tall / 2
    assert abs(frame.x() + frame.width() / 2 - middle) <= 2


def test_choosing_one_row_in_manage_lays_the_cards_out_again_at_once(app):
    sheet = _shown_sheet()
    assert _card_rows(sheet) == 2
    two_rows_high = sheet.header.height()
    chips = _chips(sheet)
    assert chips["Two rows"].isChecked() and not chips["One row"].isChecked()
    chips["One row"].click()
    _settle()
    assert characteristics_layout() == ONE_ROW
    assert _card_rows(sheet) == 1
    assert sheet.header.height() < two_rows_high
    assert [label for label, chip in _chips(sheet).items() if chip.isChecked()] == [
        "One row"
    ]
    # Kept for the next sheet opened.
    assert _card_rows(_shown_sheet()) == 1


def test_an_animal_grogs_cards_keep_cunning(app):
    sheet = _shown_sheet(animal=True)
    words = [c.words for c in _placed(sheet, "cards").findChildren(Caption)]
    assert words[0] == "Cunning" and "Intelligence" not in words


@pytest.mark.parametrize(
    ("captions", "first"), [(None, "Int"), ({"intelligence": "Cunning"}, "Cun")]
)
def test_narrow_cards_take_the_books_abbreviations_all_together(app, captions, first):
    ch = Characteristics(intelligence=3, communication=-1)
    cards = CharacteristicCards(ch, SCRIPTORUM, captions, 8, lambda _name: None)
    cards.resize(1400, 64)
    cards.show()
    _settle()
    shown = [c.text() for c in cards.findChildren(Caption)]
    assert shown[0] == ("Cunning" if captions else "Intelligence")
    cards.resize(cards.minimumSizeHint().width(), 64)
    _settle()
    shown = [c.text() for c in cards.findChildren(Caption)]
    assert shown == [first, "Per", "Str", "Sta", "Pre", "Com", "Dex", "Qik"]
    cards.close()


# A familiar's page wears the same header.


@pytest.mark.parametrize(("layout", "rows"), [(TWO_ROWS, 2), (ONE_ROW, 1)])
def test_a_familiars_header_lines_up_with_its_codex_in_either_layout(app, layout, rows):
    remember_characteristics_layout(layout)
    page = _shown_familiar()
    assert _card_rows(page) == rows
    words = [c.words for c in _placed(page, "cards").findChildren(Caption)]
    assert words[0] == "Intelligence" and len(words) == 8
    _follows_the_codex(page)


def test_a_familiars_cards_edit_sits_at_the_end_of_its_name_row(app):
    page = _shown_familiar()
    side = _placed(page, "side")
    assert page.characteristics_edit in side.findChildren(QPushButton)
    assert page.characteristics_edit.toolTip() == "Edit Characteristics"


def _follows_the_codex(page: Page) -> None:
    """Lined up as shown, after the inspector's edge is dragged, and after
    the window is resized."""
    _lined_up(page)
    rail, chapter, _inspector = page.codex.sizes()
    page.codex.moveSplitter(rail + chapter - 200, 2)
    _settle()
    _lined_up(page)
    page.window_.resize(1300, 900)
    _settle()
    _lined_up(page)


def _lined_up(page: Page) -> None:
    """The frame over the rail; the cards from the rail's edge to the
    header's right edge, over the chapter and the inspector both; their
    Characteristics button and the bookmark at the right end of the name's
    row, past it."""
    codex = page.codex
    cards, side, info = (_placed(page, w) for w in ("cards", "side", "info"))
    assert _frame(page) == Frame.fit(_track(page))
    assert _four_by_five(_frame(page))
    right = _x(page, page.header) + page.header.width() - PAGE_MARGIN
    assert _x(page, cards) == _x(page, codex.pages) + PAGE_MARGIN
    assert _x(page, cards) + cards.width() == right
    assert _x(page, side) + side.width() == right
    assert side.y() == info.y()
    assert info.geometry().right() < side.geometry().left()


# A creature of the Bestiary wears it too.


@pytest.mark.parametrize(("layout", "rows"), [(TWO_ROWS, 2), (ONE_ROW, 1)])
def test_a_creatures_header_lines_up_with_its_codex_in_either_layout(app, layout, rows):
    remember_characteristics_layout(layout)
    page = _shown_creature()
    assert _card_rows(page) == rows
    words = [c.words for c in _placed(page, "cards").findChildren(Caption)]
    assert words[0] == "Cunning" and len(words) == 8
    _follows_the_codex(page)


def test_a_narrow_creatures_cards_take_the_books_abbreviations(app):
    remember_characteristics_layout(ONE_ROW)
    page = _shown_creature()
    page.window_.resize(900, 900)
    _settle()
    shown = [c.text() for c in _placed(page, "cards").findChildren(Caption)]
    assert shown == ["Cun", "Per", "Str", "Sta", "Pre", "Com", "Dex", "Qik"]


def test_a_creatures_long_facts_are_given_their_whole_height(app):
    """Facts that wrap at the header's width push the cards down rather
    than being cut off or running into them, where the page has the room
    (short of it, the cards keep their row: test_gui_bestiary)."""
    page = _shown_creature(detail="A great horse of the wind " * 6)
    page.window_.resize(1300, 1200)
    _settle()
    info, cards = _placed(page, "info"), _placed(page, "cards")
    assert info.height() >= info.heightForWidth(info.width())
    assert info.geometry().bottom() < cards.geometry().top()


@pytest.mark.parametrize(
    "shown", [lambda: _shown_sheet(in_creation=True), _shown_familiar]
)
def test_a_short_window_cuts_none_of_the_name_rows_buttons(app, shown):
    """A window too short for the page leaves a character's and a
    familiar's name row whole, its buttons and bookmark in reach."""
    page = shown()
    page.window_.resize(1400, 400)
    _settle()
    buttons = [
        b for b in _placed(page, "info").findChildren(QPushButton) if b.isVisible()
    ] + _placed(page, "side").findChildren(Ribbon)
    assert buttons
    cut = [b for b in buttons if b.visibleRegion().boundingRect().height() < b.height()]
    assert cut == []


@pytest.mark.parametrize("shown", [_shown_sheet, _shown_familiar, _shown_creature])
def test_the_bookmark_ends_the_name_row(app, shown):
    page = shown()
    side = _placed(page, "side")
    [ribbon] = side.findChildren(Ribbon)
    right = _x(page, page.header) + page.header.width() - PAGE_MARGIN
    assert _x(page, ribbon) + ribbon.width() <= right
    assert ribbon.mapTo(page.header, QPoint()).y() < _placed(page, "cards").y()


@pytest.mark.parametrize(
    "shown",
    [lambda: _shown_sheet(in_creation=True), _shown_familiar, _shown_creature],
)
def test_the_cards_edit_is_labelled_characteristics(app, shown):
    """Labelled apart from the record's own Edit beside it."""
    page = shown()
    assert page.characteristics_edit.text().strip() == "Characteristics"
    assert page.characteristics_edit.toolTip() == "Edit Characteristics"


@pytest.mark.parametrize("shown", [_shown_sheet, _shown_familiar, _shown_creature])
def test_the_cards_sit_one_spacing_step_under_the_name_row(app, shown):
    """The gap under the name's row is the S token, not a number of its own."""
    page = shown()
    info, cards = _placed(page, "info"), _placed(page, "cards")
    top = max(info.geometry().bottom(), _placed(page, "side").geometry().bottom())
    # QRect.bottom() is the last pixel row, one short of where the next begins.
    assert cards.y() == top + 1 + S


def test_a_creatures_cards_edit_sits_past_the_creatures_own_edit(app):
    page = _shown_creature()
    assert _placed(page, "side").findChildren(QPushButton) == [
        page.characteristics_edit
    ]
    [edit] = _placed(page, "info").findChildren(QPushButton)
    assert edit.text().strip() == "Edit"
    assert edit.toolTip() == "Edit Creature"


def test_choosing_one_row_on_a_creature_lays_it_out_at_once(app):
    page = _shown_creature()
    assert _card_rows(page) == 2
    _chips(page)["One row"].click()
    _settle()
    assert _card_rows(page) == 1
    assert _card_rows(_shown_familiar()) == 1


# Clicking a card shows it in the inspector.


def _card(page: Page, caption: str) -> ClickableCard:
    """The header's card captioned `caption` (its whole word)."""
    for card in _placed(page, "cards").findChildren(ClickableCard):
        if any(c.words == caption for c in card.findChildren(Caption)):
            return card
    raise AssertionError(f"no card {caption}")


def _inspected(page: Page) -> tuple[str, str, str]:
    inspector = page.codex.inspector
    body = QTextDocument()
    body.setHtml(inspector.body.text())
    return inspector.title.text(), inspector.subtitle.text(), body.toPlainText()


def test_clicking_a_characters_card_shows_it_with_its_aging_points(
    app: QApplication,
) -> None:
    sheet = _shown_sheet()
    character = sheet.character
    character.characteristics.strength = 1
    character.aging.aging_points["strength"] = 1
    sheet.header.lay()
    _card(sheet, "Strength").clicked()
    title, subtitle, body = _inspected(sheet)
    assert (title, subtitle) == ("Strength", "Characteristic  ·  +1")
    assert "Physical power" in body and "(DE p. 27)" in body
    assert "Aging Points: 1; the 2nd drops it to 0 (DE p. 392)." in body


def test_an_unaging_characters_card_says_aging_never_lowers_it(
    app: QApplication,
) -> None:
    sheet = _shown_sheet()
    character = sheet.character
    character.virtues_flaws = [VirtueFlawInstance("vf_unaging")]
    character.aging.aging_points["strength"] = 3
    sheet.header.lay()
    _card(sheet, "Strength").clicked()
    body = _inspected(sheet)[2]
    assert "Aging Points: 3; they never lower it." in body


def _outlined(card: ClickableCard) -> bool:
    return bool(getattr(card, "chosen", False))


def test_the_clicked_card_stays_outlined_until_a_virtue_is_chosen(
    app: QApplication,
) -> None:
    sheet = _shown_sheet()
    strength, stamina = _card(sheet, "Strength"), _card(sheet, "Stamina")
    strength.clicked()
    assert _outlined(strength) and not _outlined(stamina)
    stamina.clicked()
    assert _outlined(stamina) and not _outlined(strength)
    virtues = sheet.codex.chapter(sheet.chapters().index("Virtues & Flaws"))
    virtue = virtues.findChildren(ClickableCard)[0]
    virtue.clicked()
    assert sheet.codex.inspector.title.text() != "Stamina"
    assert _outlined(virtue) and not _outlined(stamina)


@pytest.mark.parametrize(
    "shown", [_shown_sheet, _shown_familiar], ids=["character", "familiar"]
)
def test_choosing_a_card_after_a_virtue_lets_the_virtue_go(
    app: QApplication, shown: Callable[[], Page]
) -> None:
    page = shown()
    virtues = page.codex.chapter(page.chapters().index("Virtues & Flaws"))
    virtue = virtues.findChildren(ClickableCard)[0]
    virtue.clicked()
    assert _outlined(virtue)
    strength = _card(page, "Strength")
    strength.clicked()
    assert _outlined(strength) and not _outlined(virtue)
    # The virtue's own click outlines it again, letting the card go.
    virtue.clicked()
    assert _outlined(virtue) and not _outlined(strength)


def test_switching_the_layout_keeps_the_clicked_card_outlined(
    app: QApplication,
) -> None:
    sheet = _shown_sheet()
    _card(sheet, "Stamina").clicked()
    sheet.header.lay("two_rows")
    assert _outlined(_card(sheet, "Stamina"))
    assert not _outlined(_card(sheet, "Strength"))


def test_clicking_a_familiars_card_shows_it_without_aging_points(
    app: QApplication,
) -> None:
    page = _shown_familiar()
    _card(page, "Quickness").clicked()
    title, subtitle, body = _inspected(page)
    assert (title, subtitle) == ("Quickness", "Characteristic  ·  +3")
    assert "Reflexes" in body and "Aging Points" not in body


def test_clicking_a_creatures_cunning_shows_cunnings_own_description(
    app: QApplication,
) -> None:
    page = _shown_creature()
    _card(page, "Cunning").clicked()
    title, _subtitle, body = _inspected(page)
    assert title == "Cunning"
    assert "An animal's wits" in body and "(DE pp. 426, 436)" in body
    assert "Aging Points" not in body


def test_a_familiar_not_yet_bound_shows_and_inspects_its_cunning(
    app: QApplication,
) -> None:
    page = _shown_familiar(bound=False)
    _card(page, "Cunning").clicked()
    title, _subtitle, body = _inspected(page)
    assert title == "Cunning"
    assert "An animal's wits" in body


def test_choosing_one_row_on_a_familiar_is_kept_for_a_character_too(app):
    page = _shown_familiar()
    assert _card_rows(page) == 2
    chips = _chips(page)
    assert chips["Two rows"].isChecked()
    chips["One row"].click()
    _settle()
    assert _card_rows(page) == 1
    assert characteristics_layout() == ONE_ROW
    assert _card_rows(_shown_sheet()) == 1
