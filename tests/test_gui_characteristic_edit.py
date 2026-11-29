"""Editing a Characteristic in place on the desktop's character, familiar
and creature sheets: a double-click (or Enter or F2 on a focused card)
turns the card's number into a field; Enter or clicking away saves, Esc
cancels, Tab saves and edits the next card. An In Play character's and a
familiar's change asks first (Ars Magica Definitive Edition p. 27); an In
Creation character's and a creature's doesn't."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QTextDocument, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QSpinBox
from screen_helpers import _sample_saga_with_covenant
from support import everything_saga

from ars_magica_manager import familiars as fam
from ars_magica_manager.commands import Act, Then
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.bestiary import CreaturePage
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.familiar import FamiliarPage
from ars_magica_manager.gui.sheet_header import Caption
from ars_magica_manager.gui.widgets import ClickableCard
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Characteristics

#: A page whose header holds Characteristic cards.
Page = CharacterSheet | FamiliarPage | CreaturePage


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _settle() -> None:
    for _ in range(8):
        QApplication.processEvents()


def _window() -> MainWindow:
    window = MainWindow(saga_ids=[])
    window.resize(1600, 1000)
    return window


def _shown(window: MainWindow) -> Page:
    window.show()
    _settle()
    page = window.page()
    assert isinstance(page, CharacterSheet | FamiliarPage | CreaturePage)
    return page


def _character_sheet(in_creation: bool) -> tuple[MainWindow, Page]:
    window = _window()
    saga = _sample_saga_with_covenant()
    character = saga.characters[0]
    character.in_creation = in_creation
    character.characteristics = Characteristics(strength=1, stamina=2)
    window.load(saga)
    window.show_character(character.id)
    return window, _shown(window)


def _familiar_page() -> tuple[MainWindow, Page]:
    window = _window()
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    familiar = fam.bind_familiar(saga, magus, "Nox")
    familiar.characteristics = Characteristics(quickness=3)
    window.load(saga)
    window.open_familiar(familiar.id)
    return window, _shown(window)


def _creature_page() -> tuple[MainWindow, Page]:
    window = _window()
    saga = everything_saga()
    aeolus = next(c for c in saga.creatures if c.id == "aeolus")
    aeolus.characteristics = Characteristics(communication=-2)
    window.load(saga)
    window.open_creature("aeolus")
    return window, _shown(window)


def _card(window: MainWindow, caption: str) -> ClickableCard:
    """The page on show's card captioned `caption` (its whole word)."""
    page = window.page()
    assert isinstance(page, CharacterSheet | FamiliarPage | CreaturePage)
    cards = page.header.grid.widget_at("cards")
    assert cards is not None
    for card in cards.findChildren(ClickableCard):
        if any(c.words == caption for c in card.findChildren(Caption)):
            return card
    raise AssertionError(f"no card {caption}")


def _field(card: ClickableCard) -> QSpinBox | None:
    fields = [f for f in card.findChildren(QSpinBox) if f.isVisible()]
    return fields[0] if fields else None


def _shown_number(window: MainWindow, caption: str) -> str:
    """The number the card captioned `caption` shows."""
    card = _card(window, caption)
    labels = [
        label
        for label in card.findChildren(QLabel)
        if not isinstance(label, Caption) and label.isVisible()
    ]
    return labels[0].text()


def _type(field: QSpinBox, words: str) -> None:
    field.selectAll()
    QTest.keyClicks(field, words)


def _record(page: Page) -> Characteristics:
    if isinstance(page, CharacterSheet):
        return page.character.characteristics
    if isinstance(page, FamiliarPage):
        return page.familiar.characteristics
    return page.creature.characteristics


def test_a_double_click_typing_and_enter_saves_a_creatures_score(
    app: QApplication,
) -> None:
    window, page = _creature_page()
    asked = answering(window)
    QTest.mouseDClick(_card(window, "Communication"), Qt.MouseButton.LeftButton)
    field = _field(_card(window, "Communication"))
    assert field is not None
    _type(field, "-6")
    QTest.keyClick(field, Qt.Key.Key_Return)
    _settle()
    assert asked == []
    assert _record(page).communication == -6
    assert _shown_number(window, "Communication") == "-6"


def _edit(window: MainWindow, caption: str, words: str, key: Qt.Key) -> None:
    """Double-click the card captioned `caption`, type `words`, press `key`."""
    QTest.mouseDClick(_card(window, caption), Qt.MouseButton.LeftButton)
    field = _field(_card(window, caption))
    assert field is not None
    _type(field, words)
    QTest.keyClick(field, key)
    _settle()


@pytest.mark.parametrize("yes", [True, False])
def test_a_familiars_change_asks_first(app: QApplication, yes: bool) -> None:
    window, page = _familiar_page()
    asked = answering(window, yes)
    _edit(window, "Quickness", "2", Qt.Key.Key_Return)
    assert [getattr(d, "question", "") for d in asked] == [
        "Change Quickness from +3 to +2?"
    ]
    assert _record(page).quickness == (2 if yes else 3)
    assert _shown_number(window, "Quickness") == ("+2" if yes else "+3")


@pytest.mark.parametrize("yes", [True, False])
def test_an_in_play_characters_change_asks_first(app: QApplication, yes: bool) -> None:
    window, page = _character_sheet(in_creation=False)
    asked = answering(window, yes)
    _edit(window, "Strength", "2", Qt.Key.Key_Return)
    assert [getattr(d, "question", "") for d in asked] == [
        "Change Strength from +1 to +2?"
    ]
    assert _record(page).strength == (2 if yes else 1)
    assert _shown_number(window, "Strength") == ("+2" if yes else "+1")


def test_an_in_creation_characters_change_saves_without_asking(
    app: QApplication,
) -> None:
    window, page = _character_sheet(in_creation=True)
    asked = answering(window)
    _edit(window, "Strength", "5", Qt.Key.Key_Enter)
    assert asked == []
    assert _record(page).strength == 5


def test_esc_leaves_the_score(app: QApplication) -> None:
    window, page = _creature_page()
    asked = answering(window)
    _edit(window, "Communication", "4", Qt.Key.Key_Escape)
    assert asked == []
    assert _record(page).communication == -2
    assert _field(_card(window, "Communication")) is None
    assert _shown_number(window, "Communication") == "-2"


def test_clicking_away_saves(app: QApplication) -> None:
    window, page = _creature_page()
    answering(window)
    QTest.mouseDClick(_card(window, "Communication"), Qt.MouseButton.LeftButton)
    field = _field(_card(window, "Communication"))
    assert field is not None
    _type(field, "1")
    QTest.mouseClick(_card(window, "Strength"), Qt.MouseButton.LeftButton)
    _settle()
    assert _record(page).communication == 1
    assert _shown_number(window, "Communication") == "+1"


def test_tab_saves_and_edits_the_next_card(app: QApplication) -> None:
    window, page = _character_sheet(in_creation=True)
    answering(window)
    _edit(window, "Strength", "3", Qt.Key.Key_Tab)
    assert _record(page).strength == 3
    field = _field(_card(window, "Stamina"))
    assert field is not None and field.hasFocus()
    shown = window.page()
    assert isinstance(shown, CharacterSheet)
    assert shown.codex.inspector.title.text() == "Stamina"
    _type(field, "-1")
    QTest.keyClick(field, Qt.Key.Key_Tab)
    _settle()
    assert _record(page).stamina == -1
    assert _field(_card(window, "Presence")) is not None


def test_tab_answered_no_still_edits_the_next_card(app: QApplication) -> None:
    window, page = _character_sheet(in_creation=False)
    answering(window, False)
    _edit(window, "Strength", "2", Qt.Key.Key_Tab)
    assert _record(page).strength == 1
    assert _field(_card(window, "Stamina")) is not None


def test_tab_on_an_unchanged_score_edits_the_next_card(app: QApplication) -> None:
    window, _page = _creature_page()
    asked = answering(window)
    _edit(window, "Strength", "0", Qt.Key.Key_Tab)
    assert asked == []
    assert _field(_card(window, "Stamina")) is not None


@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_F2])
def test_enter_or_f2_on_a_focused_card_starts_editing(
    app: QApplication, key: Qt.Key
) -> None:
    window, page = _creature_page()
    answering(window)
    card = _card(window, "Presence")
    card.setFocus()
    QTest.keyClick(card, key)
    field = _field(_card(window, "Presence"))
    assert field is not None
    _type(field, "2")
    QTest.keyClick(field, Qt.Key.Key_Return)
    _settle()
    assert _record(page).presence == 2


def test_the_saved_card_keeps_the_focus_for_another_edit(app: QApplication) -> None:
    window, _page = _creature_page()
    answering(window)
    card = _card(window, "Presence")
    card.setFocus()
    QTest.keyClick(card, Qt.Key.Key_F2)
    field = _field(_card(window, "Presence"))
    assert field is not None
    _type(field, "2")
    QTest.keyClick(field, Qt.Key.Key_Return)
    _settle()
    again = _card(window, "Presence")
    assert again.hasFocus()
    QTest.keyClick(again, Qt.Key.Key_F2)
    assert _field(_card(window, "Presence")) is not None


def test_the_wheel_leaves_an_open_field_alone(app: QApplication) -> None:
    window, page = _creature_page()
    answering(window)
    QTest.mouseDClick(_card(window, "Strength"), Qt.MouseButton.LeftButton)
    field = _field(_card(window, "Strength"))
    assert field is not None
    centre = QPointF(field.rect().center())
    wheel = QWheelEvent(
        centre,
        field.mapToGlobal(centre),
        QPoint(),
        QPoint(0, 120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(field, wheel)
    QTest.keyClick(field, Qt.Key.Key_Return)
    _settle()
    assert _record(page).strength == 0


def test_a_run_that_goes_on_to_another_step_still_hands_back_the_page(
    app: QApplication,
) -> None:
    window, _page = _creature_page()
    handed: list[object] = []
    window.run(
        Act(lambda: Then(Act(lambda: None))),
        redrawn=handed.append,
    )
    assert handed == [window.page()]


def _inspector_words(window: MainWindow) -> str:
    """Everything the page on show's inspector says, as plain text."""
    page = window.page()
    assert isinstance(page, CharacterSheet | FamiliarPage | CreaturePage)
    words = []
    for label in page.codex.inspector.findChildren(QLabel):
        if label.isVisible():
            document = QTextDocument()
            document.setHtml(label.text())
            words.append(document.toPlainText())
    return "\n".join(words)


def test_in_creation_the_inspector_counts_the_points_as_the_score_is_typed(
    app: QApplication,
) -> None:
    window, page = _character_sheet(in_creation=True)
    asked = answering(window)
    QTest.mouseDClick(_card(window, "Strength"), Qt.MouseButton.LeftButton)
    field = _field(_card(window, "Strength"))
    assert field is not None
    _settle()
    assert " spent" in _inspector_words(window)
    # +3 costs 6 points (Ars Magica Definitive Edition p. 48).
    _type(field, "3")
    _settle()
    assert "Str +6" in _inspector_words(window)
    # Past +3 is warned of, never refused.
    _type(field, "4")
    _settle()
    assert "Strength: bought from -3 to +3" in _inspector_words(window)
    QTest.keyClick(field, Qt.Key.Key_Return)
    _settle()
    assert asked == []
    assert _record(page).strength == 4
    assert " spent" not in _inspector_words(window)


def test_in_play_the_inspector_shows_no_points_while_editing(
    app: QApplication,
) -> None:
    window, _page = _character_sheet(in_creation=False)
    QTest.mouseDClick(_card(window, "Strength"), Qt.MouseButton.LeftButton)
    field = _field(_card(window, "Strength"))
    assert field is not None
    _type(field, "3")
    _settle()
    words = _inspector_words(window)
    assert "Strength" in words and " spent" not in words


def test_esc_takes_the_points_away_with_the_field(app: QApplication) -> None:
    window, _page = _character_sheet(in_creation=True)
    _edit(window, "Strength", "3", Qt.Key.Key_Escape)
    words = _inspector_words(window)
    assert "Strength" in words and " spent" not in words


def test_f2_on_another_card_takes_the_points_away_once_left_unchanged(
    app: QApplication,
) -> None:
    window, _page = _character_sheet(in_creation=True)
    QTest.mouseClick(_card(window, "Dexterity"), Qt.MouseButton.LeftButton)
    card = _card(window, "Strength")
    card.setFocus()
    QTest.keyClick(card, Qt.Key.Key_F2)
    _settle()
    assert " spent" in _inspector_words(window)
    field = _field(_card(window, "Strength"))
    assert field is not None
    QTest.keyClick(field, Qt.Key.Key_Return)
    _settle()
    words = _inspector_words(window)
    assert "Strength" in words and " spent" not in words


def test_the_inspector_shows_the_new_score_once_saved(app: QApplication) -> None:
    window, _page = _creature_page()
    answering(window)
    _edit(window, "Communication", "-6", Qt.Key.Key_Return)
    shown = window.page()
    assert isinstance(shown, CreaturePage)
    inspector = shown.codex.inspector
    assert inspector.title.text() == "Communication"
    assert inspector.subtitle.text() == "Characteristic  ·  -6"
