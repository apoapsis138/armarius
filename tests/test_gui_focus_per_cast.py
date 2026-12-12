"""Each place a Depends spell is cast asks "Within my Focus" on the desktop,
opened from its own button: Cast a Ritual, the Wizard's Vigil, Open a
Tunnel, Cast in a Lacuna and Dream Working. Ticking it raises the Casting
Score; an Always spell shows no tick (DE p. 94)."""

from __future__ import annotations

import re
from collections.abc import Callable

import pytest

pytest.importorskip("PySide6")

from gui_steps import answering, section_buttons
from PySide6.QtWidgets import QApplication, QCheckBox, QDialog

from ars_magica_manager import storage
from ars_magica_manager.forms import cast_ritual
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.forms import FieldsDialog
from ars_magica_manager.gui.markup_html import plain
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import ArtScore, Character, Saga, VirtueFlawInstance
from ars_magica_manager.rules.xp import art_xp
from tests.test_focus_per_cast_places import (
    _blast_known,
    _focused_vigil,
    _tunnel_caster,
    _wall_known,
)

Ask = Callable[[FieldsDialog], int]


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _sheet(saga: Saga, magus: Character) -> tuple[MainWindow, CharacterSheet]:
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(magus.id)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    page.open_chapter("Hermetic Magic")
    return window, page


def _score(dialog: FieldsDialog) -> int:
    words = re.sub(r"<[^>]+>", "", plain(dialog.live_line.text()))
    found = re.findall(r"Casting Score (\d+)", words)
    assert found, words
    return int(found[0])


def _ticking(scores: list[int], **first: object) -> Ask:
    def ask(dialog: FieldsDialog) -> int:
        for key, value in first.items():
            dialog.set_value(key, value)
        box = dialog.inputs["in_focus"]
        assert isinstance(box, QCheckBox) and box.isVisibleTo(dialog)
        assert not box.isChecked()
        scores.append(_score(dialog))
        box.click()
        scores.append(_score(dialog))
        return QDialog.DialogCode.Rejected

    return ask


def _hidden(seen: list[bool], **first: object) -> Ask:
    def ask(dialog: FieldsDialog) -> int:
        for key, value in first.items():
            dialog.set_value(key, value)
        box = dialog.inputs.get("in_focus")
        seen.append(box is not None and box.isVisibleTo(dialog))
        return QDialog.DialogCode.Rejected

    return ask


def test_cast_a_ritual_asks_a_depends_ritual(app: object):
    window, page = _sheet(*_wall_known("depends"))
    scores: list[int] = []
    asked = answering(window, _ticking(scores))
    section_buttons(page, "Known Spells")["Cast a Ritual"].click()
    assert asked[0].windowTitle().startswith("Cast a Ritual")
    assert scores == [19, 23]  # Terram 4 again


def test_cast_a_ritual_asks_nothing_of_an_always_ritual(app: object):
    window, page = _sheet(*_wall_known("always"))
    seen: list[bool] = []
    answering(window, _hidden(seen))
    section_buttons(page, "Known Spells")["Cast a Ritual"].click()
    assert seen == [False]


def test_the_vigil_asks_each_depends_caster_below_their_row(app: object):
    saga, magus = _focused_vigil()
    window, page = _sheet(saga, magus)
    key = cast_ritual.vigil_focus_key("b")
    seen: list[bool] = []

    def ask(dialog: FieldsDialog) -> int:
        dialog.set_value(cast_ritual.VIGIL, True)
        dialog.set_value(cast_ritual.vigil_key("b"), cast_ritual.CASTS)
        box = dialog.inputs[key]
        assert isinstance(box, QCheckBox)
        seen.append(box.isVisibleTo(dialog))
        dialog.set_value(cast_ritual.vigil_key("b"), cast_ritual.TAKES_PART)
        seen.append(box.isVisibleTo(dialog))
        return QDialog.DialogCode.Rejected

    answering(window, ask)
    section_buttons(page, "Known Spells")["Cast a Ritual"].click()
    assert seen == [True, False]


def test_open_a_tunnel_asks_a_depends_tunnel(app: object):
    window, page = _sheet(*_tunnel_caster("depends"))
    scores: list[int] = []
    asked = answering(window, _ticking(scores))
    section_buttons(page, "Magic Outside the Lab")["Open a Tunnel"].click()
    assert asked[0].windowTitle().startswith("Open a Tunnel")
    assert scores == [12, 17]


def test_a_lacuna_asks_a_depends_spell(app: object):
    saga, magus = _blast_known("depends")
    saga.books_in_play = ["HoH:S"]
    window, page = _sheet(saga, magus)
    scores: list[int] = []
    asked = answering(window, _ticking(scores, spell="blast"))
    section_buttons(page, "Magic Outside the Lab")["Cast in a Lacuna"].click()
    assert asked[0].windowTitle().startswith("Cast in a Lacuna")
    assert scores[1] > scores[0]


def test_dream_working_asks_a_depends_spell(app: object):
    saga, magus = _blast_known("depends")
    magus.virtues_flaws.append(VirtueFlawInstance("vf_dream_magic"))
    # A dream casts with Imaginem: the lowest Art, counted again.
    magus.arts["imaginem"] = ArtScore(xp=art_xp(8))
    window, page = _sheet(saga, magus)
    scores: list[int] = []
    asked = answering(window, _ticking(scores, spell="blast"))
    section_buttons(page, "Magic Outside the Lab")["Dream Working"].click()
    assert asked[0].windowTitle().startswith("Dream Working")
    assert scores[1] - scores[0] == 8
