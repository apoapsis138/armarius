"""The Bestiary on the desktop: its creature cards on the saga page's
Compendium, its New card, and a creature's page with its Edit buttons and its
lists' Add, Edit and Delete, answered without showing the dialogs."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import (
    answering,
    buttons,
    click,
    click_minus,
    fatigue_chip,
    hover,
    section_buttons,
    wound_box,
)
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel
from support import everything_saga

from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.bestiary import CreaturePage
from ars_magica_manager.gui.figures import FatigueLadder, WoundTrack
from ars_magica_manager.gui.forms import ConfirmDialog
from ars_magica_manager.gui.menus import NewCard
from ars_magica_manager.gui.widgets import ClickableCard
from ars_magica_manager.gui.window import MainWindow


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _window() -> tuple[MainWindow, str]:
    saga = everything_saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show()
    assert window.saga is not None
    return window, saga.id


def _page(window) -> CreaturePage:
    page = window.page()
    assert isinstance(page, CreaturePage)
    return page


def _saved(saga_id: str):
    return storage.load_saga(saga_id).creatures[0]


def _words(widget) -> str:
    return " ".join(label.text() for label in widget.findChildren(QLabel))


def test_the_compendium_opens_a_creature_and_makes_one(app):
    window, saga_id = _window()
    page = window.page()
    assert page is not None
    page.codex.open_chapter("Compendium")  # type: ignore[attr-defined]
    [card] = [c for c in page.findChildren(ClickableCard) if "Aeolus" in _words(c)]
    assert "Magic Might 8 (Animal)" in _words(card)
    card.clicked()
    assert window.crumb_names()[-1] == "Aeolus"
    assert _page(window).chapters()[:4] == [
        "Traits",
        "Combat",
        "Powers & Vis",
        "Description",
    ]
    window.go(window.trail[:2])
    page = window.page()
    assert page is not None
    page.codex.open_chapter("Compendium")  # type: ignore[attr-defined]
    [new] = [c for c in page.findChildren(NewCard) if c.words == "New Creature"]
    answering(window, {"name": "Boglin", "size": "-2"})
    new.on_click()
    assert window.crumb_names()[-1] == "Boglin"
    made = [c for c in storage.load_saga(saga_id).creatures if c.name == "Boglin"]
    assert [c.size for c in made] == [-2]


def test_the_header_edits_the_creature_and_its_characteristics(app):
    window, saga_id = _window()
    window.open_creature("aeolus")
    answering(window, {"might": "10"})
    page = _page(window)
    info = page.header.grid.widget_at("info")
    assert info is not None
    buttons(info, "Edit")[0].click()
    assert _saved(saga_id).might == 10
    answering(window, {"strength": "5", "soak": "4"})
    edit = _page(window).characteristics_edit
    assert edit is not None and edit.toolTip() == "Edit Characteristics"
    edit.click()
    saved = _saved(saga_id)
    assert (saved.characteristics.strength, saved.soak) == (5, 4)


def test_a_long_fact_never_hides_the_characteristic_cards(app):
    """A fact that wraps to more lines than the page has room for cuts the
    facts short, never the Characteristic cards under the tabs."""
    saga = everything_saga()
    saga.creatures[0].source = " ".join(["A very long source citation."] * 40)
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1400, 900)
    window.show()
    window.open_creature("aeolus")
    for _ in range(5):
        QApplication.processEvents()
    names = _page(window).header.cards_widget().findChildren(QLabel)
    cut = [
        n.text()
        for n in names
        if n.text() and n.visibleRegion().boundingRect().height() < n.height()
    ]
    assert len(names) >= 8 and cut == []


def test_a_magic_beings_notes_are_its_traits_nature_not_its_header(app):
    window, _ = _window()
    window.open_creature("aeolus")
    page = _page(window)
    assert "Magic being" not in _words(page.header)
    page.codex.open_chapter("Traits")
    words = _words(page.codex)
    assert "Nature" in words and "Magic being" in words


def test_clicking_a_fatigue_chip_sets_the_creatures_level(app):
    window, saga_id = _window()
    window.open_creature("aeolus")
    page = _page(window)
    page.codex.open_chapter("Combat")
    assert list(section_buttons(page, "Health")) == ["Edit"]
    dazed = fatigue_chip(page, "Dazed")
    assert dazed.toolTip() == "Set Fatigue to Dazed"
    answering(window)  # a Direct edit asks nothing
    click(dazed)
    assert _saved(saga_id).fatigue_level == "dazed"
    [ladder] = _page(window).findChildren(FatigueLadder)
    assert ladder.lit == "Dazed"


def test_a_creature_that_never_tires_has_no_chips_to_click(app):
    saga = everything_saga()
    saga.creatures[0].tires = False
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_creature(saga.creatures[0].id)
    assert _page(window).findChildren(FatigueLadder) == []


def test_clicking_a_wound_box_adds_one_to_the_creature_and_its_minus_heals(app):
    window, saga_id = _window()
    window.open_creature("aeolus")
    _page(window).codex.open_chapter("Combat")
    box = wound_box(_page(window), "Heavy")
    assert box.toolTip() == "Add a Heavy wound"
    answering(window)  # a Direct edit asks nothing
    # An empty box has no − to heal with: a click where it would be adds.
    hover(box)
    assert not box.heals
    click_minus(box)
    assert _saved(saga_id).wounds.heavy == 1
    click_minus(wound_box(_page(window), "Heavy"))
    assert _saved(saga_id).wounds.heavy == 0
    click(wound_box(_page(window), "Light"))
    click(wound_box(_page(window), "Light"), Qt.MouseButton.RightButton)
    assert _saved(saga_id).wounds.light == 0


def test_clicking_incapacitating_and_dead_marks_and_clears_them(app):
    window, saga_id = _window()
    window.open_creature("aeolus")
    fatigue = _saved(saga_id).fatigue_level
    _page(window).codex.open_chapter("Combat")
    box = wound_box(_page(window), "Incapacitating")
    assert box.toolTip() == "Mark as Incapacitated"
    asked = answering(window)  # Incapacitated asks nothing
    click(box)
    assert _saved(saga_id).wounds.incapacitated
    assert wound_box(_page(window), "Incapacitating").toolTip() == "Clear Incapacitated"
    click(wound_box(_page(window), "Incapacitating"))
    assert not _saved(saga_id).wounds.incapacitated
    assert asked == []
    # Dead asks first: No leaves it, Yes marks it; clearing asks nothing.
    asked = answering(window, False, True)
    click(wound_box(_page(window), "Dead"))
    assert not _saved(saga_id).wounds.dead
    click(wound_box(_page(window), "Dead"))
    assert _saved(saga_id).wounds.dead
    assert [type(dialog) for dialog in asked] == [ConfirmDialog, ConfirmDialog]
    assert wound_box(_page(window), "Dead").toolTip() == "Clear Dead"
    answering(window)
    click(wound_box(_page(window), "Dead"))
    assert not _saved(saga_id).wounds.dead
    assert _saved(saga_id).fatigue_level == fatigue


def test_a_creature_that_cannot_be_wounded_has_no_boxes_to_click(app):
    saga = everything_saga()
    saga.creatures[0].can_be_wounded = False
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_creature(saga.creatures[0].id)
    assert _page(window).findChildren(WoundTrack) == []


def test_an_attack_is_added_and_the_chosen_power_deleted(app):
    window, saga_id = _window()
    window.open_creature("aeolus")
    answering(window, {"name": "Bite", "damage": "3"})
    _page(window).codex.open_chapter("Combat")
    section_buttons(_page(window), "Combat")["Add"].click()
    assert [a.name for a in _saved(saga_id).attacks] == ["Kick", "Bite"]
    page = _page(window)
    page.codex.open_chapter("Powers & Vis")
    powers = section_buttons(page, "Powers")
    asked = answering(window, True)
    powers["Delete"].click()  # the only row needs no choosing
    assert isinstance(asked[0], ConfirmDialog)
    assert asked[0].question == "Delete From Nag to Charger?"
    assert _saved(saga_id).powers == []
