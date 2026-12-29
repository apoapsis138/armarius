"""Learning Hermetic magic In Play from the Character sheet: adding spells,
editing Arts, and what is said beneath the Casting Scores."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import saga_snapshot
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    click_row,
    listed_in,
    press,
    press_on,
    saga,
    sagas_fixture,  # noqa: F401
    typed,
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocumentFragment
from PySide6.QtWidgets import QComboBox, QDialog, QListWidget, QSpinBox, QWidget
from test_port_apprenticeship import BALL, LIGHTNING, PALM, PILUM
from test_port_learned import DEFICIENT, PLAYED, with_held

from armarius.gui.form_window import FormWindow
from armarius.gui.listed_field import ListedField
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import Character
from armarius.store import SagaReader

FLAME = "Pilum of Fire"
OVER = "✘ The Incantation of Lightning"


def _magic(window: MainWindow) -> QWidget:
    codex = window.page().findChild(Codex)
    assert codex is not None and codex.open_chapter("Hermetic Magic")
    page = codex.pages.currentWidget()
    assert page is not None
    return page


def _open(window: MainWindow, sagas: Path, who: Character) -> Path:
    path = saga(sagas, records=(who,))
    window.open_saga(path)
    window.open_character(who.id)
    return path


def _saved(path: Path) -> Character:
    with SagaReader.open(path) as reader:
        return reader.get(Character, PLAYED.id).record


@pytest.mark.shows("tab/character/Hermetic Magic | Known Spells: Add")
@pytest.mark.shows("tab/character/Hermetic Magic | Add Spell picker")
def test_spells_are_ticked_and_added_to_someone_in_play(
    window: MainWindow, sagas: Path
) -> None:
    path = _open(window, sagas, PLAYED)

    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow) and not box.confirm.isEnabled()
        field, listed = box.findChild(ListedField), box.findChild(QListWidget)
        assert field is not None and listed is not None
        bar = field.bar
        assert not bar.findChildren(QSpinBox)
        assert {each.accessibleName() for each in bar.findChildren(QComboBox)} == {
            "Technique",
            "Form",
            "Book",
        }
        assert OVER not in listed_in(box)
        heading = listed.item(0)
        assert heading.text() == "Animal"
        assert not heading.flags() & Qt.ItemFlag.ItemIsSelectable
        press_on(bar, "Ritual")
        assert FLAME not in listed_in(box)
        bar.clear_filters()
        listed_in(box)[FLAME].setCheckState(Qt.CheckState.Checked)
        listed.setCurrentItem(listed_in(box)[FLAME])
        shown = QTextDocumentFragment.fromHtml(" ".join(words(box))).toPlainText()
        assert "CrIg 20\nRange: Voice Duration: Momentary Target: Individual\n" in shown
        assert "Level: 20 (magnitude 4)\nYour limit: 23\nFrom " in shown
        bar.show_all.click()
        listed_in(box)[OVER].setCheckState(Qt.CheckState.Checked)
        press(box, "Add 2" if agrees else "Cancel")

    before = saga_snapshot(path)
    asked = answers(window, drive, drive)
    agrees = False
    press_on(_magic(window), "Add", "spells")
    assert saga_snapshot(path) == before
    agrees = True
    press_on(_magic(window), "Add", "spells")
    assert asked == ["Add Spells: Marcus"] * 2
    assert [each.id for each in _saved(path).spells] == [PALM, BALL, PILUM, LIGHTNING]
    page = _magic(window)
    assert "Known Spells (4)" in words(page)
    click_row(page, FLAME)


@pytest.mark.shows("tab/character/Hermetic Magic | Magical Arts: Edit")
def test_arts_are_edited_from_their_heading(window: MainWindow, sagas: Path) -> None:
    path = _open(window, sagas, PLAYED)

    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Creo (Cr) XP", "55")
        assert "Cr 10 (next at 66)" in box.says.text()
        press(box, "Save" if agrees else "Cancel")

    asked = answers(window, drive, drive)
    agrees = False
    press_on(_magic(window), "Edit", "arts")
    assert _saved(path).arts == PLAYED.arts
    agrees = True
    press_on(_magic(window), "Edit", "arts")
    assert asked == ["Edit Arts"] * 2
    kept = {held.art: held.xp for held in _saved(path).arts}
    assert kept == {"creo": 55, "ignem": 36}


@pytest.mark.shows(
    "tab/character/Hermetic Magic | "
    "Casting Scores: halved, Virtue and hybrid magic notes"
)
def test_halved_casting_scores_are_marked_and_said_beneath(
    window: MainWindow, sagas: Path
) -> None:
    _open(window, sagas, with_held(DEFICIENT))
    said = words(_magic(window))
    assert (
        "Ignem: Casting Totals are halved after the die, marked ½ "
        "(Deficient Form, DE p. 125)." in said
    )
    assert "18 ½" in said and "9" in said
