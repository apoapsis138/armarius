"""The top of a character's desktop sheet: the portrait over the rail, the
Characteristic cards over the chapter and their Edit button over the
inspector, kept over the Codex's columns; the cards in one row or two, as
chosen in the Manage chapter and kept for every sheet."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QPushButton, QWidget
from screen_helpers import _sample_saga_with_covenant

from ars_magica_manager import settings
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.sheet_header import (
    CHARACTERISTICS_LAYOUT,
    INSPECTOR_MARGIN,
    ONE_ROW,
    TWO_ROWS,
    Caption,
    characteristic_cards,
    characteristics_layout,
    remember_characteristics_layout,
)
from ars_magica_manager.gui.style.pieces import PAGE_MARGIN
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.gui.widgets import FOOT_GAP
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import AnimalForm, Characteristics


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _settle() -> None:
    for _ in range(8):
        QApplication.processEvents()


def _shown_sheet(animal: bool = False) -> CharacterSheet:
    """The first character's sheet in a shown window, 1600 by 1000."""
    window = MainWindow(saga_ids=[])
    saga = _sample_saga_with_covenant()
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


def _x(sheet: CharacterSheet, widget: QWidget) -> int:
    return widget.mapTo(sheet, QPoint(0, 0)).x()


def _placed(sheet: CharacterSheet, where: str) -> QWidget:
    widget = sheet.header.grid.widget_at(where)
    assert widget is not None
    return widget


def _card_rows(sheet: CharacterSheet) -> int:
    captions = _placed(sheet, "cards").findChildren(Caption)
    return len({caption.mapTo(sheet, QPoint(0, 0)).y() for caption in captions})


def _chips(sheet: CharacterSheet) -> dict[str, QPushButton]:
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


def test_the_header_lines_up_with_the_codex_and_follows_its_splitter(app):
    sheet = _shown_sheet()
    codex = sheet.codex

    def lined_up() -> None:
        cards, side = _placed(sheet, "cards"), _placed(sheet, "side")
        assert _x(sheet, cards) == _x(sheet, codex.pages) + PAGE_MARGIN
        assert (
            _x(sheet, cards) + cards.width() == _x(sheet, codex.inspector) - PAGE_MARGIN
        )
        assert _x(sheet, side) == _x(sheet, codex.inspector) + INSPECTOR_MARGIN

    lined_up()
    rail, chapter, _inspector = codex.sizes()
    codex.moveSplitter(rail + chapter - 200, 2)
    _settle()
    assert codex.sizes()[2] > _inspector
    lined_up()
    sheet.window_.resize(1300, 900)
    _settle()
    lined_up()


def test_edit_and_the_bookmark_stay_when_the_inspector_is_dragged_shut(app):
    sheet = _shown_sheet()
    rail, chapter, inspector = sheet.codex.sizes()
    sheet.codex.setSizes([rail, chapter + inspector, 0])
    _settle()
    assert sheet.codex.sizes()[2] == 0
    side = _placed(sheet, "side")
    assert side.width() >= side.minimumSizeHint().width()
    assert side.geometry().right() < sheet.header.width()


def test_the_header_needs_no_more_room_than_its_name_row(app):
    """The name's row may run on over the portrait's track in a narrow
    window, so the header asks no more room than the row did beside a
    portrait at its least."""
    sheet = _shown_sheet()
    least = sheet.header.minimumSizeHint().width()
    info = _placed(sheet, "info").minimumSizeHint().width()
    portrait = sheet.portrait.LEAST.width()
    assert least <= portrait + FOOT_GAP + PAGE_MARGIN + info
    sheet.window_.resize(200, 900)
    _settle()
    assert _placed(sheet, "info").width() >= info
    assert sheet.portrait.width() >= portrait


def test_the_cards_get_their_whole_width_at_the_headers_hint(app):
    sheet = _shown_sheet()
    grid = sheet.header.grid
    cards = _placed(sheet, "cards").sizeHint().width()
    assert grid.sizeHint().width() >= grid.left + cards + 2 * PAGE_MARGIN + grid.right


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


def test_the_portrait_fills_the_track_over_the_rail(app):
    sheet = _shown_sheet()
    portrait = sheet.portrait
    assert _x(sheet, portrait) == _x(sheet, sheet.codex.side)
    assert portrait.width() == sheet.codex.pages.x() - FOOT_GAP
    assert portrait.height() == sheet.header.height()
    assert portrait.height() > 2 * portrait.LEAST.height()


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
    cards = characteristic_cards(ch, SCRIPTORUM, captions, per_row=8)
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
