"""An empty section on the desktop says what adds the first, in italic
Garamond at the hint size ("No Battles yet: Add adds the first."), and
every section's heading comes from the one builder
(editing.section), Conflicts' Battles, Fights and Sieges too."""

from __future__ import annotations

import os
from dataclasses import replace

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QWidget
from support import everything_saga

from ars_magica_manager import battles, fights, section_verbs, sieges
from ars_magica_manager.commands import Command
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet, relations
from ars_magica_manager.gui.covenant import CovenantPage
from ars_magica_manager.gui.editing import Section, empty_line
from ars_magica_manager.gui.familiar import FamiliarPage
from ars_magica_manager.gui.laboratory import LaboratoryPage
from ars_magica_manager.gui.pages import conflicts_chapter
from ars_magica_manager.gui.style import tokens
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.tribunal import TribunalPage
from ars_magica_manager.models import Neighbour, Saga
from ars_magica_manager.sections import FAVOURS_SECTION

P = PALETTES[0]


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    assert isinstance(application, QApplication)
    return application


def _ignore(_command: Command) -> None:
    pass


def _labelled(widget: QWidget, words: str) -> list[QLabel]:
    return [label for label in widget.findChildren(QLabel) if label.text() == words]


def _saga() -> Saga:
    return Saga(id="empty_saga", name="Empty Saga")


@pytest.mark.usefixtures("app")
def test_an_empty_section_names_its_add_in_italic_at_the_hint_size() -> None:
    saga = _saga()
    page = conflicts_chapter(saga, P, _ignore, lambda _id: None, lambda _id: None)
    (line,) = _labelled(page, "No Battles yet: Add adds the first.")
    assert line.font().italic()
    assert line.font().pointSizeF() == tokens.HINT.size
    assert _labelled(page, "No Fights yet: Add adds the first.")
    assert _labelled(page, "No Sieges yet: Add adds the first.")
    assert not _labelled(page, "None yet.")


@pytest.mark.usefixtures("app")
def test_battles_fights_and_sieges_head_their_lists_with_the_one_section_builder() -> (
    None
):
    saga = _saga()
    page = conflicts_chapter(saga, P, _ignore, lambda _id: None, lambda _id: None)
    for title in (battles.title(saga), fights.title(saga), sieges.title(saga)):
        held = [box for box in page.findChildren(Section) if _labelled(box, title)]
        assert held, title


@pytest.mark.usefixtures("app")
def test_a_world_record_says_what_adds_its_first_favour() -> None:
    saga = _saga()
    town = Neighbour(id="n1", name="Lübeck")
    saga.neighbours.append(town)
    parts = relations(saga, town, P, _ignore)
    assert any(_labelled(part, "No Favours yet: Add adds the first.") for part in parts)
    assert not any(_labelled(part, "None owed.") for part in parts)


def _opened(page: QWidget, chapter: str) -> QWidget:
    page.codex.open_chapter(chapter)  # type: ignore[attr-defined]
    return page.codex.pages.currentWidget()  # type: ignore[attr-defined]


@pytest.mark.usefixtures("app")
def test_empty_virtue_flaw_boon_and_hook_columns_say_what_adds_the_first() -> None:
    saga = everything_saga()
    character = saga.characters[0]
    character.virtues_flaws = []
    sheet = CharacterSheet(saga, character, P, run=lambda _command: None)
    shown = _opened(sheet, "Virtues & Flaws")
    assert _labelled(shown, "No Virtues yet: Add adds the first.")
    assert _labelled(shown, "No Flaws yet: Add adds the first.")
    familiar = saga.familiars[0]
    familiar.virtues_flaws = []
    shown = _opened(
        FamiliarPage(saga, familiar, P, run=lambda _c: None), "Virtues & Flaws"
    )
    assert _labelled(shown, "No Flaws yet: Add adds the first.")
    lab = saga.laboratories[0]
    lab.virtues_flaws = []
    shown = _opened(LaboratoryPage(saga, lab, P, run=_ignore), "Virtues & Flaws")
    assert _labelled(shown, "No Laboratory Flaws yet: Add adds the first.")
    covenant = saga.covenants[0]
    covenant.boons_hooks = []
    page = CovenantPage(
        saga, covenant.id, P, lambda _id: None, lambda _id: None, run=_ignore
    )
    shown = _opened(page, "Overview")
    assert _labelled(shown, "No Boons yet: Add adds the first.")
    assert _labelled(shown, "No Hooks yet: Add adds the first.")


@pytest.mark.usefixtures("app")
def test_an_empty_tribunal_list_says_what_the_terminal_says() -> None:
    saga = everything_saga()
    tribunal = saga.tribunals[0]
    tribunal.cases = []
    shown = _opened(TribunalPage(saga, tribunal, P, run=_ignore), "Docket")
    assert _labelled(shown, "No Cases yet: Add adds the first.")


@pytest.mark.usefixtures("app")
def test_with_no_add_on_offer_the_line_names_no_button() -> None:
    saga = _saga()
    town = Neighbour(id="n1", name="Lübeck")
    saga.neighbours.append(town)
    ops = section_verbs.ops_of(saga, town)[FAVOURS_SECTION]
    assert empty_line(ops, P).text() == "No Favours yet: Add adds the first."
    assert empty_line(replace(ops, add=None), P).text() == "No Favours yet."
