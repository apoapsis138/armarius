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
    manage = sheet.codex.chapter(sheet.chapters().index("Manage"))
    chips = {
        button.text(): button
        for button in manage.findChildren(QPushButton)
        if button.text() in ("One row", "Two rows")
    }
    assert chips["Two rows"].isChecked() and not chips["One row"].isChecked()
    chips["One row"].click()
    _settle()
    assert characteristics_layout() == ONE_ROW
    assert _card_rows(sheet) == 1
    assert sheet.header.height() < two_rows_high
    lit = [
        button.text()
        for button in manage.findChildren(QPushButton)
        if button.text() in ("One row", "Two rows") and button.isChecked()
    ]
    assert lit == ["One row"]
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
