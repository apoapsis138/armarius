"""The Known Spells' Mastery form answers whether a spell is within the
Magical Focus (DE p. 94), and the sheet and Cast a Spell read the answer."""

from __future__ import annotations

import re
from collections.abc import Callable

import pytest

pytest.importorskip("PySide6")

from gui_steps import answering, section_buttons
from PySide6.QtWidgets import QApplication, QCheckBox, QPushButton
from sagas import _sample_saga_with_covenant

from ars_magica_manager import storage
from ars_magica_manager.casting_text import known_spell_score
from ars_magica_manager.forms import cast_spell
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.forms import FieldsDialog
from ars_magica_manager.gui.markup_html import plain
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import KnownSpell, Saga, Spell, VirtueFlawInstance
from ars_magica_manager.sheets.character import known_spell_info_text


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _knows_bolt(*vf_ids: str) -> Callable[[Saga], None]:
    def prepare(saga: Saga) -> None:
        saga.spells.append(Spell("bolt", "Pilum of Fire", "Creo", "Ignem", level=20))
        magus = saga.characters[0]
        magus.spells_known = [KnownSpell("bolt")]
        magus.virtues_flaws += [VirtueFlawInstance(v) for v in vf_ids]

    return prepare


def _window(prepare: Callable[[Saga], None]) -> tuple[MainWindow, str]:
    saga = _sample_saga_with_covenant()
    prepare(saga)
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    assert window.saga is not None
    window.show_character(window.saga.characters[0].id)
    return window, saga.id


def _page(window: MainWindow) -> CharacterSheet:
    page = window.page()
    assert isinstance(page, CharacterSheet)
    page.open_chapter("Hermetic Magic")
    return page


@pytest.mark.parametrize(("answer", "counted"), [("always", True), ("depends", False)])
def test_the_edit_button_saves_a_spell_s_focus_answer(
    app: object, answer: str, counted: bool
):
    """The sheet counts an Always spell's Focus; a Depends one's waits for
    the cast's tick."""
    window, saga_id = _window(_knows_bolt("vf_minor_magical_focus"))
    page = _page(window)
    saga, magus = page.saga, page.character
    before = known_spell_info_text(saga, magus, 0)
    assert "Magical Focus" not in before
    page.spell_view.selectRow(0)
    asked = answering(window, {"focus": answer})
    section_buttons(page, "Known Spells")["Edit"].click()
    assert isinstance(asked[0], FieldsDialog)
    saved = storage.load_saga(saga_id)
    assert saved.characters[0].spells_known[0].focus == answer
    after = known_spell_info_text(saved, saved.characters[0], 0)
    assert ("Magical Focus (" in after) is counted


def test_ticking_a_spontaneous_cast_within_the_focus_raises_its_score(app: object):
    window, _saga_id = _window(_knows_bolt("vf_minor_magical_focus"))
    page = _page(window)
    lines: list[str] = []

    def tick(dialog: FieldsDialog, key: str) -> None:
        box = dialog.inputs[key]
        assert isinstance(box, QCheckBox) and box.isVisibleTo(dialog)
        lines.append(plain(dialog.live_line.text()))
        box.click()
        lines.append(plain(dialog.live_line.text()))

    # Not fatiguing, so it can't botch and ask anything more.
    asked = answering(
        window,
        {
            "how": cast_spell.SPONTANEOUS,
            "technique": "Creo",
            "form": "Ignem",
            "fatiguing": False,
            "in_focus": tick,
        },
    )
    section_buttons(page, "Known Spells")["Cast a Spell"].click()
    assert isinstance(asked[0], FieldsDialog)
    before, after = (int(re.findall(r"Casting Score (\d+)", w)[0]) for w in lines)
    assert after > before, lines


def _row_cast(page: CharacterSheet) -> QPushButton:
    view = page.spell_view
    model = view.model()
    button = view.indexWidget(model.index(0, model.columnCount() - 1))
    assert isinstance(button, QPushButton)
    return button


def test_a_row_s_cast_of_a_ticked_spell_counts_the_focus(app: object):
    def prepare(saga: Saga) -> None:
        _knows_bolt("vf_major_magical_focus")(saga)
        saga.characters[0].spells_known[0].focus = "always"

    window, _saga_id = _window(prepare)
    page = _page(window)
    saga, magus = page.saga, page.character
    known = magus.spells_known[0]
    spell = saga.spells[-1]
    ticked = int(known_spell_score(saga, magus, known, spell).total)
    unticked = int(known_spell_score(saga, magus, KnownSpell("bolt"), spell).total)
    assert ticked > unticked
    asked = answering(window, None)
    _row_cast(page).click()
    dialog = asked[0]
    assert isinstance(dialog, FieldsDialog)
    words = plain(dialog.live_line.text())
    assert words.startswith(f"Casting Score {ticked} + stress die"), words
    assert not dialog.inputs["in_focus"].isVisibleTo(dialog)


def _depends(saga: Saga) -> None:
    _knows_bolt("vf_minor_magical_focus")(saga)
    saga.characters[0].spells_known[0].focus = "depends"


def _scores_ticking(lines: list[str]) -> Callable[[FieldsDialog, str], None]:
    def tick(dialog: FieldsDialog, key: str) -> None:
        box = dialog.inputs[key]
        assert isinstance(box, QCheckBox) and box.isVisibleTo(dialog)
        assert not box.isChecked()
        lines.append(plain(dialog.live_line.text()))
        box.click()
        lines.append(plain(dialog.live_line.text()))

    return tick


def _scores(lines: list[str]) -> tuple[int, int]:
    before, after = (int(re.findall(r"Casting Score (\d+)", w)[0]) for w in lines)
    return before, after


def _lowest(page: CharacterSheet) -> int:
    """What the Focus adds to Pilum of Fire: its lowest applicable Art
    again (DE p. 94), as an Always spell's score shows it."""
    saga, magus = page.saga, page.character
    spell = saga.spells[-1]
    always, never = (
        int(known_spell_score(saga, magus, KnownSpell("bolt", focus=f), spell).total)
        for f in ("always", "never")
    )
    assert always > never
    return always - never


def test_cast_a_spell_asks_whether_a_depends_spell_is_within_the_focus(app: object):
    window, _saga_id = _window(_depends)
    page = _page(window)
    lowest = _lowest(page)
    lines: list[str] = []
    asked = answering(window, {"fatiguing": False, "in_focus": _scores_ticking(lines)})
    section_buttons(page, "Known Spells")["Cast a Spell"].click()
    assert isinstance(asked[0], FieldsDialog)
    before, after = _scores(lines)
    assert after - before == lowest, lines


def test_a_row_s_cast_of_a_depends_spell_asks_too(app: object):
    window, _saga_id = _window(_depends)
    page = _page(window)
    lowest = _lowest(page)
    lines: list[str] = []
    answering(window, {"in_focus": _scores_ticking(lines)})
    _row_cast(page).click()
    before, after = _scores(lines)
    assert after - before == lowest, lines
