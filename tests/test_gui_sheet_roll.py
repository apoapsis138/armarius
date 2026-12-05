"""Roll from the desktop sheet (Roll from the sheet, as a d10): after the
Abilities section's Traditions, beside the chosen Ability's score, and
in the chosen Characteristic card's corner, each opening the Roll form
on what is chosen; none with no Session under way, nor at a read-only
seat. Dialogs are answered unseen (gui_steps.answering)."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

import pytest

pytest.importorskip("PySide6")

from gui_steps import answering, section_buttons
from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel
from sagas import _sample_saga_with_covenant

from ars_magica_manager import chronicle, seat, storage, viewing, virtual_tabletop
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.forms import FieldsDialog
from ars_magica_manager.gui.sheet_header import CharacteristicCards
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Saga, Session


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _window(*, under_way: bool = True) -> MainWindow:
    """The sample magus's sheet, with the Virtual Tabletop on and (unless
    not `under_way`) a Session under way, at the host."""
    virtual_tabletop.set_on(True)
    saga: Saga = _sample_saga_with_covenant()
    saga.sessions = [Session("s1")]
    if under_way:
        chronicle.begin(saga, saga.sessions[0], by=viewing.HOST)
    storage.save_saga(saga)
    chronicle.forget_open()
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(saga.characters[0].id)
    return window


def _page(window: MainWindow, chapter: str = "Abilities") -> CharacterSheet:
    page = window.page()
    assert isinstance(page, CharacterSheet)
    page.open_chapter(chapter)
    return page


def _choose_ability(page: CharacterSheet, name: str) -> int:
    """Choose the Abilities table's row of `name`, as a click does; its
    index on the character."""
    index = [a.name for a in page.character.abilities].index(name)
    table = page.ability_table
    model = table.model()
    for group in range(model.rowCount()):
        head = model.index(group, 0)
        for row in range(model.rowCount(head)):
            cell = model.index(row, 0, head)
            if cell.data(Qt.ItemDataRole.UserRole) == index:
                table.setCurrentIndex(cell)
                return index
    raise AssertionError(f"No row for {name}")


def _opened(window: MainWindow, press: Callable[[], object]) -> dict[str, Any]:
    """The Characteristic and Ability the form `press` opens starts on."""
    asked = answering(window, None)
    press()
    dialog = asked[0]
    assert isinstance(dialog, FieldsDialog)
    return {
        key: dialog.inputs[key].currentData()  # pyright: ignore[reportAttributeAccessIssue]
        for key in ("characteristic", "ability")
    }


def _cards(window: MainWindow) -> CharacteristicCards:
    cards = window.findChild(CharacteristicCards)
    assert isinstance(cards, CharacteristicCards)
    return cards


def _shown(button: QAbstractButton | None) -> bool:
    return button is not None and not button.isHidden()


def _rolls(button: QAbstractButton) -> bool:
    """A d10 shown anywhere on the page."""
    return button.accessibleName() == "Roll" and _shown(button)


def test_the_abilities_d10_comes_after_traditions_and_rolls_the_chosen_ability(
    app: object,
):
    window = _window()
    page = _page(window)
    buttons = section_buttons(page, "Abilities")
    assert list(buttons)[-1] == "Roll"
    die = buttons["Roll"]
    assert die.text().strip() == ""
    assert die.toolTip() == "Roll"
    name = page.character.abilities[0].name
    _choose_ability(page, name)
    assert _opened(window, die.click)["ability"] == name


def test_a_roll_from_the_sheet_is_the_standard_card_with_its_terms_and_verdict(
    app: object,
):
    window = _window()
    page = _page(window)
    name = page.character.abilities[0].name
    _choose_ability(page, name)
    answering(window, {"ease_factor": 6, "die": "simple"})

    section_buttons(page, "Abilities")["Roll"].click()

    card = window.chronicle_pane.card_list()[-1]
    terms = card.findChild(QLabel, "terms")
    assert isinstance(terms, QLabel)
    assert terms.text().startswith("Intelligence ") and f", {name} " in terms.text()
    verdict = card.findChild(QLabel, "verdict-line")
    assert isinstance(verdict, QLabel)
    assert re.fullmatch(r"Succeeds(, \d+ over)?|Fails by \d+", verdict.text())


def test_the_abilities_d10_with_no_ability_chosen_asks_for_both(app: object):
    window = _window()
    page = _page(window)
    opened = _opened(window, section_buttons(page, "Abilities")["Roll"].click)
    assert opened == {"characteristic": "Intelligence", "ability": ""}


def test_the_chosen_ability_row_has_a_d10_that_rolls_it(app: object):
    window = _window()
    page = _page(window)
    die = page.ability_table.row_die
    assert not _shown(die)
    name = page.character.abilities[-1].name
    _choose_ability(page, name)
    assert _shown(die)
    assert die is not None and die.accessibleName() == "Roll"
    assert _opened(window, die.click)["ability"] == name


def _group_of(page: CharacterSheet, index: int) -> QModelIndex:
    model = page.ability_table.model()
    for group in range(model.rowCount()):
        head = model.index(group, 0)
        for row in range(model.rowCount(head)):
            if model.index(row, 0, head).data(Qt.ItemDataRole.UserRole) == index:
                return head
    raise AssertionError(index)


def test_the_row_d10_follows_its_row_as_groups_fold(app: object):
    window = _window()
    page = _page(window)
    table = page.ability_table
    index = _choose_ability(page, page.character.abilities[-1].name)
    head = _group_of(page, index)
    table.collapse(head)
    assert not _shown(table.row_die)
    table.expand(head)
    assert _shown(table.row_die)


def test_the_row_d10_never_covers_the_score(app: object):
    window = _window()
    window.resize(1366, 768)
    page = _page(window)
    table = page.ability_table
    _choose_ability(page, page.character.abilities[0].name)
    die = table.row_die
    assert die is not None
    cell = table.currentIndex().siblingAtColumn(2)
    rect = table.visualRect(cell)
    words = QFontMetrics(cell.data(Qt.ItemDataRole.FontRole))
    end = rect.center().x() + words.horizontalAdvance(str(cell.data())) // 2
    assert die.x() > end
    assert die.x() + die.width() <= rect.right() + 1


def test_the_chosen_characteristic_card_has_a_d10_that_rolls_it_alone(app: object):
    window = _window()
    cards = _cards(window)
    card = cards.cards["dexterity"]
    assert not _shown(card.die)
    card.clicked()
    assert _shown(card.die)
    assert not _shown(cards.cards["strength"].die)
    opened = _opened(window, card.die.click)  # pyright: ignore[reportOptionalMemberAccess]
    assert opened == {"characteristic": "Dexterity", "ability": ""}


def test_r_on_the_chosen_card_rolls_it(app: object):
    window = _window()
    card = _cards(window).cards["perception"]
    card.clicked()

    def press() -> None:
        QTest.keyClick(card, Qt.Key.Key_R)

    assert _opened(window, press)["characteristic"] == "Perception"


def test_r_rolls_only_the_chosen_card_and_only_alone(app: object):
    window = _window()
    cards = _cards(window)
    cards.cards["perception"].clicked()
    asked = answering(window, None)
    QTest.keyClick(
        cards.cards["perception"], Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier
    )
    QTest.keyClick(cards.cards["strength"], Qt.Key.Key_R)
    assert asked == []


def test_the_card_d10_rolls_its_characteristic_with_an_ability_chosen(app: object):
    window = _window()
    page = _page(window)
    _choose_ability(page, page.character.abilities[0].name)
    card = _cards(window).cards["dexterity"]
    card.clicked()
    opened = _opened(window, card.die.click)  # pyright: ignore[reportOptionalMemberAccess]
    assert opened == {"characteristic": "Dexterity", "ability": ""}


@pytest.mark.parametrize(
    ("under_way", "a_seat_not_playing_them"),
    [(False, False), (True, True)],
    ids=["no Session under way", "a seat not playing them"],
)
def test_no_d10_shows_where_roll_is_not_offered(
    app: object,
    monkeypatch: pytest.MonkeyPatch,
    under_way: bool,
    a_seat_not_playing_them: bool,
):
    if a_seat_not_playing_them:
        # A Player at a read-only seat, the magus not cast to them.
        monkeypatch.setattr(seat, "read_only", lambda _part="": True)
        monkeypatch.setattr(chronicle, "here", lambda: "ana")
    window = _window(under_way=under_way)
    page = _page(window)
    assert page.placer is not None
    assert not page.placer.offers("Abilities", "sheet_roll")
    assert not [b for b in page.findChildren(QAbstractButton) if _rolls(b)]
    _choose_ability(page, page.character.abilities[0].name)
    assert not _shown(page.ability_table.row_die)
    card = _cards(window).cards["dexterity"]
    card.clicked()
    assert not _shown(card.die)
