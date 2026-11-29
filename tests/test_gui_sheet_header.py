"""The top of a character's, a familiar's or a creature's desktop sheet:
the portrait (or a symbol in its frame) over the rail, the Characteristic cards over the chapter and their Edit
button over the inspector, kept over the Codex's columns; the cards in one
row or two, as chosen in the Manage chapter and kept for every sheet."""

from __future__ import annotations

import os
from collections.abc import Callable

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import QApplication, QPushButton, QWidget
from screen_helpers import _sample_saga_with_covenant
from support import everything_saga

from ars_magica_manager import familiars as fam
from ars_magica_manager import settings
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.bestiary import CreaturePage
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.familiar import FamiliarPage
from ars_magica_manager.gui.sheet_header import (
    CHARACTERISTICS_LAYOUT,
    INSPECTOR_MARGIN,
    ONE_ROW,
    TWO_ROWS,
    Caption,
    CharacteristicCards,
    characteristics_layout,
    remember_characteristics_layout,
)
from ars_magica_manager.gui.style.pieces import PAGE_MARGIN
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


def _shown_sheet(animal: bool = False, in_creation: bool = False) -> CharacterSheet:
    """The first character's sheet in a shown window, 1600 by 1000."""
    window = MainWindow(saga_ids=[])
    saga = _sample_saga_with_covenant()
    saga.characters[0].in_creation = in_creation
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


def _shown_familiar() -> FamiliarPage:
    """A magus's familiar's page in a shown window, 1600 by 1000."""
    window = MainWindow(saga_ids=[])
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    familiar = fam.bind_familiar(saga, magus, "Nox")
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


def _shown_edits(page: Page) -> list[QPushButton]:
    """The Edit buttons for the Characteristics showing beside the cards."""
    return [
        button
        for button in _placed(page, "side").findChildren(QPushButton)
        if button.isVisible() and button.toolTip() == "Edit Characteristics"
    ]


@pytest.mark.parametrize("in_creation", [True, False])
def test_a_characters_edit_beside_the_cards_shows_only_in_creation(app, in_creation):
    sheet = _shown_sheet(in_creation=in_creation)
    assert len(_shown_edits(sheet)) == (1 if in_creation else 0)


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


def test_a_familiars_cards_edit_sits_over_the_inspector(app):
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
    """The frame over the rail, the cards over the chapter, their side over
    the inspector."""
    codex = page.codex
    cards, side = _placed(page, "cards"), _placed(page, "side")
    frame = _placed(page, "portrait")
    assert _x(page, frame) == _x(page, codex.side)
    assert frame.height() == page.header.height()
    assert _x(page, cards) == _x(page, codex.pages) + PAGE_MARGIN
    assert _x(page, cards) + cards.width() == _x(page, codex.inspector) - PAGE_MARGIN
    assert _x(page, side) == _x(page, codex.inspector) + INSPECTOR_MARGIN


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
    than being cut off or running into them."""
    page = _shown_creature(detail="A great horse of the wind " * 6)
    page.window_.resize(1300, 900)
    _settle()
    info, cards = _placed(page, "info"), _placed(page, "cards")
    assert info.height() >= info.heightForWidth(info.width())
    assert info.geometry().bottom() < cards.geometry().top()


def test_a_creatures_cards_edit_sits_over_the_inspector_its_own_by_its_name(app):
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
