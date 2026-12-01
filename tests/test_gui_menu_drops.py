"""The desktop's menus: a short list of things to do next drops from the
button that asks it, and picking an entry runs it, each answered without
showing the menu (gui_steps.answering). Saga Management's Import and the
covenant worksheet's Buy something are clicked in test_gui_menus and
test_gui_worksheet, a player's Handouts in test_gui_show_card."""

from __future__ import annotations

from typing import Any

import pytest

pytest.importorskip("PySide6")

from gui_steps import answering, buttons, click, section_buttons
from PySide6.QtWidgets import QApplication, QDialog, QPushButton, QWidget
from screen_helpers import _sample_saga_with_covenant
from support import everything_saga

from ars_magica_manager import storage
from ars_magica_manager.commands import Choice
from ars_magica_manager.forms import character as character_forms
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import MenuDrop, anchor_button
from ars_magica_manager.gui.widgets import set_anchor
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.gui.worksheet import WorksheetPage
from ars_magica_manager.models import Saga


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _window(saga: Saga) -> MainWindow:
    storage.save_saga(saga)
    return MainWindow(saga_ids=[saga.id])


def _page(window: MainWindow) -> Any:
    page = window.page()
    assert page is not None
    return page


def _button(page: QWidget, words: str) -> QPushButton:
    return next(b for b in page.findChildren(QPushButton) if b.text().strip() == words)


def _first(menu: MenuDrop) -> None:
    menu.choose(menu.entries()[0])


def _drop(window: MainWindow, button: QPushButton, entry: Any) -> list[QDialog]:
    """Click `button`, pick `entry` (a label, or a callable that picks)
    from the menu it drops and cancel what that entry asks next; the
    windows asked."""
    asked = answering(window, entry, None)
    click(button)
    menu = asked[0]
    assert isinstance(menu, MenuDrop)
    assert menu.anchor is button
    assert menu.chosen is not None
    return asked


@pytest.mark.usefixtures("app")
def test_the_inventory_add_drops_a_menu_of_kinds() -> None:
    saga = _sample_saga_with_covenant()
    window = _window(saga)
    window.show_character("char1")
    page = _page(window)
    page.open_chapter("Inventory")
    button = section_buttons(page, "Personal Gear")["Add"]
    asked = answering(window, "Item", {"name": "Lantern"})
    click(button)
    menu = asked[0]
    assert isinstance(menu, MenuDrop)
    assert menu.anchor is button
    assert menu.entries() == ["Weapon", "Armor", "Item"]
    assert storage.load_saga(saga.id).characters[0].inventory[-1].name == "Lantern"


@pytest.mark.usefixtures("app")
def test_the_inventory_menu_asked_with_another_add_focused_drops_from_its_own() -> None:
    saga = _sample_saga_with_covenant()
    window = _window(saga)
    window.show_character("char1")
    page = _page(window)
    page.open_chapter("Inventory")
    own = section_buttons(page, "Personal Gear")["Add"]
    other = next(b for b in buttons(page, "Add") if b is not own)
    other.setFocus()
    asked = answering(window, None)
    page.run(character_forms.inventory_ops(saga.characters[0]).add())
    menu = asked[0]
    assert isinstance(menu, MenuDrop)
    assert menu.anchor is own


@pytest.mark.usefixtures("app")
def test_a_menu_is_headed_by_its_question_in_words() -> None:
    # A section's words are drawn or not as the style likes (the app's
    # draws a bare rule), so the question heads the menu as an entry that
    # can't be picked.
    menu = MenuDrop(
        r"A book named Liber \[Ignem] is already in the saga.",
        [Choice("Skip", "skip"), Choice("Duplicate", "duplicate")],
    )
    heading, *rest = menu.menu.actions()
    assert heading.text() == "A book named Liber [Ignem] is already in the saga."
    assert not heading.isEnabled() and not heading.isSeparator()
    assert [a.text() for a in rest if not a.isSeparator()] == ["Skip", "Duplicate"]


@pytest.mark.usefixtures("app")
def test_an_ampersand_in_a_menu_is_shown_as_written() -> None:
    menu = MenuDrop("Salt & Iron", [Choice("Pin & file", "pin")])
    heading, _rule, entry = menu.menu.actions()
    assert [heading.iconText(), entry.iconText()] == ["Salt & Iron", "Pin & file"]


@pytest.mark.usefixtures("app")
def test_a_menu_asked_without_a_click_drops_from_its_declared_button() -> None:
    # Asked by its shortcut, with no button pressed: the menu drops from
    # the button it names all the same.
    saga = everything_saga()
    window = _window(saga)
    window.open_siege(saga.sieges[0].id)
    page = _page(window)
    asked = answering(window, None)
    page.act("siege_actions")
    menu = asked[0]
    assert isinstance(menu, MenuDrop)
    assert menu.anchor is _button(page, "Siege Actions")


@pytest.mark.usefixtures("app")
def test_a_menu_drops_from_the_button_naming_its_anchor_not_one_with_its_words() -> (
    None
):
    # Two sections' Adds: a shortcut with focus on the first still drops
    # the second's menu from the second.
    window = QWidget()
    first = set_anchor(QPushButton("Add", window), "gear_add")
    second = set_anchor(QPushButton("Add", window), "links_add")
    first.setFocus()
    assert anchor_button(window, "links_add") is second
    assert anchor_button(window, "gear_add") is first
    assert anchor_button(window, "Add") is None


@pytest.mark.usefixtures("app")
def test_of_two_buttons_with_one_anchor_the_one_clicked_anchors_it() -> None:
    window = QWidget()
    first = set_anchor(QPushButton("Handouts", window), "handouts")
    second = set_anchor(QPushButton("Open Handouts", window), "handouts")
    menus: list[MenuDrop] = []
    for button in (first, second):
        button.clicked.connect(
            lambda: menus.append(
                MenuDrop("Do what?", [], anchor_button(window, "handouts"))
            )
        )
    click(second)
    assert menus and menus[0].anchor is second


@pytest.mark.usefixtures("app")
def test_a_neighbours_links_add_drops_what_to_link_to() -> None:
    window = _window(everything_saga())
    window.open_neighbour("crown")
    page = _page(window)
    page.codex.open_chapter("Standing")
    asked = _drop(window, section_buttons(page, "Links")["Add"], "Creature")
    assert asked[1].windowTitle() == "Add a Link"


@pytest.mark.usefixtures("app")
def test_a_tribunals_treasury_add_drops_its_kinds() -> None:
    window = _window(everything_saga())
    window.open_tribunal("rhine")
    page = _page(window)
    page.codex.open_chapter("Treasury")
    asked = _drop(window, section_buttons(page, "Treasury")["Add"], "Silver")
    assert "Silver" in asked[1].windowTitle()


@pytest.mark.usefixtures("app")
def test_a_battles_muster_and_aftermath_drops_its_steps() -> None:
    window = _window(everything_saga())
    window.go(window.trail)
    page = _page(window)
    page.codex.open_chapter("Conflicts")
    asked = _drop(
        window, _button(page, "Muster and Aftermath"), "Roll a Deployment Total"
    )
    assert len(asked) == 2


@pytest.mark.usefixtures("app")
def test_a_sieges_actions_drop_from_their_button() -> None:
    saga = everything_saga()
    window = _window(saga)
    window.show()
    window.open_siege(saga.sieges[0].id)
    asked = _drop(window, _button(_page(window), "Siege Actions"), "Run the Stockade")
    assert len(asked) == 2


def _worksheet(
    saga: Saga, record_id: str, step: str
) -> tuple[MainWindow, WorksheetPage]:
    window = _window(saga)
    window.open_worksheet(record_id)
    page = window.page()
    assert isinstance(page, WorksheetPage)
    page.open_step(step)
    return window, page


@pytest.mark.usefixtures("app")
def test_a_characters_fill_from_an_array_drops_the_arrays() -> None:
    saga = _sample_saga_with_covenant()
    saga.characters[0].in_creation = True
    window, page = _worksheet(saga, "char1", "characteristics")
    asked = _drop(window, _button(page, "Fill from an array"), _first)
    assert len(asked) == 2


@pytest.mark.usefixtures("app")
def test_a_characters_equipment_step_drops_the_kinds_from_its_add() -> None:
    saga = _sample_saga_with_covenant()
    saga.characters[0].in_creation = True
    window, page = _worksheet(saga, "char1", "equipment")
    asked = _drop(window, _button(page, "Add an item"), "Item")
    assert len(asked) == 2


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("words", ["Set starting income", "Use a base covenant"])
def test_a_covenants_power_step_drops_its_menus(words: str) -> None:
    saga = _sample_saga_with_covenant()
    saga.covenants[0].in_creation = True
    window, page = _worksheet(saga, saga.covenants[0].id, "power")
    _drop(window, _button(page, words), _first)


@pytest.mark.usefixtures("app")
def test_a_laboratorys_install_a_magic_item_drops_its_devices() -> None:
    saga = _sample_saga_with_covenant()
    saga.laboratories[0].in_creation = True
    window, page = _worksheet(saga, saga.laboratories[0].id, "setup")
    asked = _drop(
        window, _button(page, "Install a magic item"), "A new enchanted device"
    )
    assert len(asked) == 2
