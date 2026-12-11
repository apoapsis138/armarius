"""Editing a familiar on the desktop: its Edit buttons and its lists' Add,
Edit and Delete, answered without showing the dialogs."""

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
    fact_value,
    fatigue_chip,
    hover,
    section_buttons,
    wound_box,
)
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from sagas import _sample_saga_with_covenant

from ars_magica_manager import familiars as fam
from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.familiar import FamiliarPage
from ars_magica_manager.gui.figures import FatigueLadder
from ars_magica_manager.gui.forms import ChooseDialog, ConfirmDialog
from ars_magica_manager.gui.sheet_header import Caption
from ars_magica_manager.gui.widgets import ClickableCard
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import BondPower


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _window():
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    familiar = fam.bind_familiar(saga, magus, "Nox")
    familiar.bond_powers = [
        BondPower("b1", "Silent Wings", 10, "Perdo", "Imaginem"),
        BondPower("b2", "Keen Sight", 5, "Intellego", "Imaginem"),
    ]
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    assert window.saga is not None
    window.open_familiar(familiar.id)
    return window, saga.id


def _page(window) -> FamiliarPage:
    page = window.page()
    assert isinstance(page, FamiliarPage)
    return page


def _saved(saga_id: str):
    return storage.load_saga(saga_id).familiars[0]


def test_the_header_edits_the_familiar_and_its_characteristics(app):
    window, saga_id = _window()
    page = _page(window)
    [edit] = [b for b in buttons(page, "Edit") if b.toolTip() == "Edit Familiar"]
    asked = answering(window, {"name": "Umbra", "magic_might": "12"})
    edit.click()
    assert asked[0].windowTitle() == "Edit Familiar"
    saved = _saved(saga_id)
    assert (saved.name, saved.magic_might) == ("Umbra", 12)
    asked = answering(window, {"quickness": "4", "base_soak": "3"})
    _page(window).characteristics_edit.click()
    saved = _saved(saga_id)
    assert (saved.characteristics.quickness, saved.base_soak) == (4, 3)


def test_unticking_cunning_shows_intelligence_on_the_cards(app: QApplication) -> None:
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    familiar = fam.bind_familiar(saga, magus, "Nox", bound=False)
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_familiar(familiar.id)

    def first_caption() -> str:
        return _page(window).header.findChildren(Caption)[0].words

    assert first_caption() == "Cunning"
    answering(window, {"cunning": False})
    _page(window).characteristics_edit.click()
    assert not _saved(saga.id).cunning
    assert first_caption() == "Intelligence"


def test_the_bond_edits_binding_and_health_edits_wounds(app):
    window, saga_id = _window()
    answering(window, {"golden_cord": "2"})
    section_buttons(_page(window), "The Bond")["Edit"].click()
    assert _saved(saga_id).golden_cord == 2
    answering(window, {"light": "1"})
    _page(window).codex.open_chapter("Combat & Health")
    section_buttons(_page(window), "Health")["Wounds"].click()
    assert _saved(saga_id).wounds.light == 1


def test_clicking_a_fatigue_chip_sets_its_level_and_the_fatigue_button_is_gone(app):
    window, saga_id = _window()
    page = _page(window)
    page.codex.open_chapter("Combat & Health")
    assert list(section_buttons(page, "Health")) == ["Wounds"]
    answering(window)  # a Direct edit asks nothing
    click(fatigue_chip(page, "Weary"))
    assert _saved(saga_id).fatigue_level == "weary"
    [ladder] = _page(window).findChildren(FatigueLadder)
    assert ladder.lit == "Weary"


def test_clicking_a_wound_box_adds_one_and_its_minus_or_right_click_heals(app):
    window, saga_id = _window()
    _page(window).codex.open_chapter("Combat & Health")
    box = wound_box(_page(window), "Medium")
    assert box.toolTip() == "Add a Medium wound"
    answering(window)  # a Direct edit asks nothing
    # An empty box has no − to heal with: a click where it would be adds.
    hover(box)
    assert not box.heals
    click_minus(box)
    click(wound_box(_page(window), "Medium"))
    assert _saved(saga_id).wounds.medium == 2
    assert fact_value(_page(window), "Wound Penalty") == "-6"
    click_minus(wound_box(_page(window), "Medium"))
    assert _saved(saga_id).wounds.medium == 1
    click(wound_box(_page(window), "Medium"), Qt.MouseButton.RightButton)
    assert _saved(saga_id).wounds.medium == 0
    assert fact_value(_page(window), "Wound Penalty") == "+0"


def test_clicking_incapacitating_and_dead_marks_and_clears_them(app):
    window, saga_id = _window()
    _page(window).codex.open_chapter("Combat & Health")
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
    assert _saved(saga_id).fatigue_level == "fresh"


def test_a_natural_weapon_is_added_and_a_trait_too(app):
    window, saga_id = _window()
    answering(window, {"name": "Bite", "weapon_attack": "3"})
    _page(window).codex.open_chapter("Combat & Health")
    section_buttons(_page(window), "Natural Weapons & Attacks")["Add"].click()
    assert [w.name for w in _saved(saga_id).natural_weapons] == ["Bite"]
    page = _page(window)
    page.codex.open_chapter("Identity & Cords")
    reputations = section_buttons(page, "Reputations")
    answering(window, {"name": "Fierce Protector", "score": "1"})
    reputations["Add"].click()
    assert [t.name for t in _saved(saga_id).reputations] == ["Fierce Protector"]


def test_an_ability_is_chosen_from_the_catalog_then_edited(app):
    window, saga_id = _window()
    asked = answering(window, "Athletics  [General]", {"xp": "5"})
    _page(window).codex.open_chapter("Abilities")
    section_buttons(_page(window), "Abilities")["Add"].click()
    assert isinstance(asked[0], ChooseDialog)
    abilities = _saved(saga_id).abilities
    assert [(a.name, a.xp) for a in abilities] == [("Athletics", 5)]
    answering(window, {"xp": "15"})
    section_buttons(_page(window), "Abilities")["Edit"].click()
    assert _saved(saga_id).abilities[0].xp == 15


def test_the_bond_power_clicked_is_the_one_deleted(app):
    window, saga_id = _window()
    page = _page(window)
    page.codex.open_chapter("Bond Powers")
    controls = section_buttons(page, "Bond Powers")
    assert not controls["Delete"].isEnabled()
    cards = [c for c in page.findChildren(ClickableCard) if "Keen Sight" in _words(c)]
    cards[0].clicked()
    assert controls["Delete"].isEnabled()
    asked = answering(window, True)
    controls["Delete"].click()
    assert isinstance(asked[0], ConfirmDialog)
    assert asked[0].question == "Delete Keen Sight?"
    assert [p.name for p in _saved(saga_id).bond_powers] == ["Silent Wings"]


def _words(widget) -> str:
    from PySide6.QtWidgets import QLabel

    return " ".join(label.text() for label in widget.findChildren(QLabel))
