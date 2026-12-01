"""Editing a Characteristic in place on the desktop's character, familiar
and creature sheets: a double-click (or Enter or F2 on a focused card)
turns the card's number into a field; Enter or clicking away saves, and
the click lands where it was made; Esc cancels; Tab saves and edits the
next card, Shift+Tab the one before; a key that leaves the page (Help,
Find) saves first. An In Play character's and a familiar's change asks
first (Ars Magica Definitive Edition p. 27); an In Creation character's
and a creature's doesn't."""

from __future__ import annotations

import os
from collections.abc import Callable

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QTextDocument, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QMenu, QPushButton, QSpinBox
from screen_helpers import _sample_saga_with_covenant
from support import everything_saga

from ars_magica_manager import familiars as fam
from ars_magica_manager.commands import Act, Then
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.bestiary import CreaturePage
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.familiar import FamiliarPage
from ars_magica_manager.gui.help import HelpPage
from ars_magica_manager.gui.sheet_header import Caption
from ars_magica_manager.gui.style.sheet import style_sheet
from ars_magica_manager.gui.widgets import ClickableCard
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Characteristics
from ars_magica_manager.style import fonts, palettes

#: A page whose header holds Characteristic cards.
Page = CharacterSheet | FamiliarPage | CreaturePage

#: The scores every page starts with.
SCORES = Characteristics(strength=1, stamina=2, communication=-2)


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
    window.activateWindow()
    QTest.qWaitForWindowActive(window)
    _settle()
    page = window.page()
    assert isinstance(page, CharacterSheet | FamiliarPage | CreaturePage)
    return page


def _character_sheet(in_creation: bool) -> tuple[MainWindow, Page]:
    window = _window()
    saga = _sample_saga_with_covenant()
    character = saga.characters[0]
    character.in_creation = in_creation
    character.characteristics = SCORES
    window.load(saga)
    window.show_character(character.id)
    return window, _shown(window)


def _familiar_page() -> tuple[MainWindow, Page]:
    window = _window()
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    familiar = fam.bind_familiar(saga, magus, "Nox")
    familiar.characteristics = SCORES
    window.load(saga)
    window.open_familiar(familiar.id)
    return window, _shown(window)


def _creature_page() -> tuple[MainWindow, Page]:
    window = _window()
    saga = everything_saga()
    aeolus = next(c for c in saga.creatures if c.id == "aeolus")
    aeolus.characteristics = SCORES
    window.load(saga)
    window.open_creature("aeolus")
    return window, _shown(window)


#: Each sheet with the cards, as a test opens it: a character In
#: Creation (whose change doesn't ask), a familiar (whose change asks),
#: a creature (whose change doesn't ask).
PAGES: dict[str, Callable[[], tuple[MainWindow, Page]]] = {
    "character": lambda: _character_sheet(in_creation=True),
    "familiar": _familiar_page,
    "creature": _creature_page,
}

each_page = pytest.mark.parametrize("kind", list(PAGES))


def _opened(kind: str) -> tuple[MainWindow, Page]:
    """`kind`'s page, every question it asks answered Yes."""
    window, page = PAGES[kind]()
    answering(window, *[True] * 8)
    return window, page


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


def _opened_field(window: MainWindow, caption: str) -> QSpinBox:
    """Double-click the card captioned `caption`: its field."""
    QTest.mouseDClick(_card(window, caption), Qt.MouseButton.LeftButton)
    field = _field(_card(window, caption))
    assert field is not None
    return field


def _edit(
    window: MainWindow,
    caption: str,
    words: str,
    key: Qt.Key,
    modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier,
) -> None:
    """Double-click the card captioned `caption`, type `words`, press `key`."""
    field = _opened_field(window, caption)
    _type(field, words)
    QTest.keyClick(field, key, modifiers)
    _settle()


def _inspected(window: MainWindow) -> str:
    page = window.page()
    assert isinstance(page, CharacterSheet | FamiliarPage | CreaturePage)
    return page.codex.inspector.title.text()


def test_the_open_field_shows_the_typed_score_under_the_apps_style(
    app: QApplication,
) -> None:
    app.setStyleSheet(style_sheet(palettes.PALETTES[0], fonts.SERIF))  # pyright: ignore
    try:
        window, _page = _opened("character")
        field = _opened_field(window, "Strength")
        _type(field, "4")
        _settle()
        text = field.lineEdit()
        assert text is not None
        assert text.width() >= text.fontMetrics().horizontalAdvance("+4")
    finally:
        app.setStyleSheet("")  # pyright: ignore


@each_page
@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Enter])
def test_typing_and_enter_saves(app: QApplication, kind: str, key: Qt.Key) -> None:
    window, page = _opened(kind)
    _edit(window, "Strength", "-6", key)
    assert _record(page).strength == -6
    assert _shown_number(window, "Strength") == "-6"


@pytest.mark.parametrize("yes", [True, False])
@pytest.mark.parametrize(
    "opened",
    [lambda: _character_sheet(in_creation=False), _familiar_page],
    ids=["in-play-character", "familiar"],
)
def test_an_in_play_characters_and_a_familiars_change_asks_first(
    app: QApplication, opened: Callable[[], tuple[MainWindow, Page]], yes: bool
) -> None:
    window, page = opened()
    asked = answering(window, yes)
    _edit(window, "Strength", "2", Qt.Key.Key_Return)
    assert [getattr(d, "question", "") for d in asked] == [
        "Change Strength from +1 to +2?"
    ]
    assert _record(page).strength == (2 if yes else 1)
    assert _shown_number(window, "Strength") == ("+2" if yes else "+1")


@pytest.mark.parametrize("kind", ["character", "creature"])
def test_an_in_creation_characters_and_a_creatures_change_saves_without_asking(
    app: QApplication, kind: str
) -> None:
    window, page = PAGES[kind]()
    asked = answering(window)
    _edit(window, "Strength", "5", Qt.Key.Key_Return)
    assert asked == []
    assert _record(page).strength == 5


@each_page
def test_esc_leaves_the_score(app: QApplication, kind: str) -> None:
    window, page = PAGES[kind]()
    asked = answering(window)
    _edit(window, "Strength", "4", Qt.Key.Key_Escape)
    assert asked == []
    assert _record(page).strength == 1
    assert _field(_card(window, "Strength")) is None
    assert _shown_number(window, "Strength") == "+1"


@each_page
def test_clicking_another_card_saves_and_shows_that_card(
    app: QApplication, kind: str
) -> None:
    window, page = _opened(kind)
    _type(_opened_field(window, "Strength"), "3")
    QTest.mouseClick(_card(window, "Stamina"), Qt.MouseButton.LeftButton)
    _settle()
    assert _record(page).strength == 3
    assert _shown_number(window, "Strength") == "+3"
    assert _inspected(window) == "Stamina"


@each_page
def test_clicking_the_cards_edit_saves_and_opens_its_form(
    app: QApplication, kind: str
) -> None:
    window, page = PAGES[kind]()
    # The familiar's change asks first; then the form, saved as it opens.
    asked = answering(window, *([True] if kind == "familiar" else []), {})
    _type(_opened_field(window, "Strength"), "3")
    shown = window.page()
    assert isinstance(shown, CharacterSheet | FamiliarPage | CreaturePage)
    edit = shown.characteristics_edit
    assert isinstance(edit, QPushButton)
    QTest.mouseClick(edit, Qt.MouseButton.LeftButton)
    _settle()
    assert _record(page).strength == 3
    assert asked and asked[-1].windowTitle() == "Edit Characteristics"


def test_a_click_in_the_fields_own_menu_leaves_it_open(app: QApplication) -> None:
    window, _page = _opened("creature")
    field = _opened_field(window, "Strength")
    line = field.lineEdit()
    assert line is not None
    menu = QMenu(line)
    menu.addAction("Copy")
    menu.popup(field.mapToGlobal(QPoint(0, field.height())))
    _settle()
    QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=QPoint(4, 4))
    _settle()
    menu.close()
    assert _field(_card(window, "Strength")) is not None


@each_page
@pytest.mark.parametrize(
    ("key", "modifiers"),
    [
        (Qt.Key.Key_F1, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier),
    ],
    ids=["help", "find"],
)
def test_a_key_that_leaves_the_page_saves_the_score_first(
    app: QApplication, kind: str, key: Qt.Key, modifiers: Qt.KeyboardModifier
) -> None:
    window, page = _opened(kind)
    _edit(window, "Strength", "3", key, modifiers)
    assert _record(page).strength == 3
    if key == Qt.Key.Key_F1:
        assert isinstance(window.page(), HelpPage)


@each_page
def test_tab_saves_and_edits_the_next_card_and_shift_tab_the_one_before(
    app: QApplication, kind: str
) -> None:
    window, page = _opened(kind)
    _edit(window, "Strength", "3", Qt.Key.Key_Tab)
    assert _record(page).strength == 3
    field = _field(_card(window, "Stamina"))
    assert field is not None and field.hasFocus()
    assert _inspected(window) == "Stamina"
    _type(field, "-1")
    QTest.keyClick(field, Qt.Key.Key_Backtab, Qt.KeyboardModifier.ShiftModifier)
    _settle()
    assert _record(page).stamina == -1
    assert _field(_card(window, "Strength")) is not None


def test_tab_answered_no_still_edits_the_next_card(app: QApplication) -> None:
    window, page = _character_sheet(in_creation=False)
    answering(window, False)
    _edit(window, "Strength", "2", Qt.Key.Key_Tab)
    assert _record(page).strength == 1
    assert _field(_card(window, "Stamina")) is not None


@each_page
def test_tab_on_an_unchanged_score_edits_the_next_card(
    app: QApplication, kind: str
) -> None:
    window, _page = PAGES[kind]()
    asked = answering(window)
    _edit(window, "Strength", "1", Qt.Key.Key_Tab)
    assert asked == []
    assert _field(_card(window, "Stamina")) is not None


@each_page
@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_F2])
def test_enter_or_f2_on_a_focused_card_starts_editing(
    app: QApplication, kind: str, key: Qt.Key
) -> None:
    window, page = _opened(kind)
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
    window, _page = _opened("creature")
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
    window, page = PAGES["creature"]()
    answering(window)
    field = _opened_field(window, "Strength")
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
    assert _record(page).strength == 1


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
    field = _opened_field(window, "Strength")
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
    field = _opened_field(window, "Strength")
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


@each_page
def test_the_inspector_shows_the_new_score_once_saved(
    app: QApplication, kind: str
) -> None:
    window, _page = _opened(kind)
    _edit(window, "Strength", "-6", Qt.Key.Key_Return)
    assert _inspected(window) == "Strength"
    shown = window.page()
    assert isinstance(shown, CharacterSheet | FamiliarPage | CreaturePage)
    assert shown.codex.inspector.subtitle.text() == "Characteristic  ·  -6"


@pytest.mark.parametrize("compact", [True, False], ids=["shorter", "taller"])
def test_crossing_the_compact_height_keeps_the_score_being_typed(
    app: QApplication, compact: bool
) -> None:
    """The window crossing 800 px tall lays the cards out again; the field
    open in one stays open, with what was typed in it, and saves."""
    window, page = _opened("character")
    window.resize(1600, 1000 if compact else 700)
    _settle()
    assert page.header.compact != compact
    field = _opened_field(window, "Strength")
    _type(field, "-")
    window.resize(1600, 700 if compact else 1000)
    _settle()
    assert page.header.compact == compact
    field = _field(_card(window, "Strength"))
    assert field is not None
    assert field.hasFocus()
    QTest.keyClicks(field, "4")
    QTest.keyClick(field, Qt.Key.Key_Return)
    _settle()
    assert _record(page).strength == -4
    assert _shown_number(window, "Strength") == "-4"
