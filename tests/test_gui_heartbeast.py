from __future__ import annotations

import pytest
from gui_steps import answering, open_chapter, section_buttons
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from ars_magica_manager import seat, storage, traditions
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.menus import NewCard
from ars_magica_manager.gui.widgets import ClickableCard
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import (
    Ability,
    Character,
    Characteristics,
    Covenant,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import bjornaer as bj
from ars_magica_manager.rules.xp import ability_xp


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _open(*, heartbeast: int) -> tuple[MainWindow, CharacterSheet]:
    ulf = Character(id="u", name="Ulf of Bjornaer", type="magus", covenant_id="c")
    ulf.characteristics = Characteristics(stamina=4, dexterity=3)
    if heartbeast:
        ulf.virtues_flaws = [VirtueFlawInstance(bj.HEARTBEAST)]
        ulf.abilities = [Ability(bj.ABILITY, xp=ability_xp(heartbeast))]
    saga = Saga(
        id="heartbeast",
        name="S",
        characters=[ulf],
        covenants=[Covenant(id="c", saga_id="heartbeast", name="C")],
    )
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(ulf.id)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    return window, page


def _sheet() -> tuple[MainWindow, CharacterSheet]:
    window, page = _open(heartbeast=4)
    [cult] = [t for t in traditions.of(page.character) if t.id == bj.CULT_TRADITION]
    open_chapter(page, cult.title)
    return window, page


@pytest.mark.parametrize(("heartbeast", "offered"), [(0, True), (4, False)])
def test_a_magus_with_a_heartbeast_is_not_offered_a_familiar(
    app: object, heartbeast: int, offered: bool
) -> None:
    _window, page = _open(heartbeast=heartbeast)
    open_chapter(page, "Description")

    words = [c.words for c in page.findChildren(NewCard)]

    assert ("Bind Familiar" in words) is offered


def _words(widget: QWidget) -> str:
    return "\n".join(label.text() for label in widget.findChildren(QLabel))


def _page(window: MainWindow) -> CharacterSheet:
    page = window.page()
    assert isinstance(page, CharacterSheet)
    return page


def test_add_heartbeast_from_the_bestiary_then_read_it_and_edit_it(
    app: object,
) -> None:
    window, page = _sheet()
    [add] = [c for c in page.findChildren(NewCard) if c.words == "Add heartbeast"]
    answering(window, {"from_book": "wolf"})

    add.on_click()

    page = _page(window)
    [card] = [c for c in page.findChildren(ClickableCard) if "Wolf" in _words(c)]
    assert "Heartbeast 4  ·  Size -1  ·  Wolf Nature +2" in _words(card)

    card.clicked()

    pane = _words(window)
    assert "Ulf's heartbeast" in pane
    assert "Characteristics in wolf shape" in pane
    assert "Casting in this shape" in pane

    answering(window, {"species": "Grey wolf"})
    section_buttons(_page(window), "Heartbeast")["Edit"].click()

    animal = _page(window).character.heartbeast
    assert animal is not None
    assert animal.species == "Grey wolf"
    assert [a.name for a in animal.attacks] == ["Teeth"]
    assert animal.soak == 4
    saved = storage.load_saga("heartbeast").characters[0].heartbeast
    assert saved == animal


def test_cancelling_add_heartbeast_keeps_no_animal(app: object) -> None:
    window, page = _sheet()
    [add] = [c for c in page.findChildren(NewCard) if c.words == "Add heartbeast"]
    answering(window, None)

    add.on_click()

    assert _page(window).character.heartbeast is None


def test_a_read_only_seat_is_offered_no_heartbeast_changes(
    app: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(seat, "read_only", lambda _part="": True)

    _window, page = _sheet()

    assert "Add heartbeast" not in [c.words for c in page.findChildren(NewCard)]
