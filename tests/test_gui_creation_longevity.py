"""The Pre-play Aging section of the desktop Creation Worksheet: its
buttons and its one line, on a magus's Years past Gauntlet and a
companion's Finishing Touches."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget
from test_creation_longevity_form import _saga

from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.gui.worksheet import WorksheetPage
from ars_magica_manager.models import CharacterType, Saga

RITUAL = "Longevity Ritual…"


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _open(saga: Saga, step: str) -> tuple[MainWindow, QWidget]:
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_worksheet("c1")
    page = window.page()
    assert isinstance(page, WorksheetPage)
    page.open_step(step)
    chapter = page.codex.pages.currentWidget()
    assert chapter is not None
    return window, chapter


def _words(chapter: QWidget) -> str:
    return "\n".join(label.text() for label in chapter.findChildren(QLabel))


def _button(chapter: QWidget, words: str) -> QPushButton:
    return next(
        b for b in chapter.findChildren(QPushButton) if b.text().strip() == words
    )


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    ("kind", "step"), [("magus", "gauntlet"), ("companion", "finish")]
)
def test_the_ritual_is_made_from_the_section_s_button(
    kind: CharacterType, step: str
) -> None:
    saga = _saga(kind, 45)
    window, chapter = _open(saga, step)
    assert "Pre-play Aging" in _words(chapter)
    assert "10 rolls to make · no Longevity Ritual yet" in _words(chapter)
    answering(window, {"bonus": "7", "age": "40"})
    _button(chapter, RITUAL).click()
    who = storage.load_saga(saga.id).character("c1")
    assert who is not None and who.aging.longevity_modifier == 7
    again = window.page()
    assert isinstance(again, WorksheetPage)
    shown = again.codex.pages.currentWidget()
    assert shown is not None
    assert "Longevity Ritual +7, made at 40" in _words(shown)
    assert _button(shown, "Edit Aging")


@pytest.mark.usefixtures("app")
def test_the_years_table_has_its_own_heading_under_the_aging_section() -> None:
    _window, chapter = _open(_saga("magus", 45), "gauntlet")
    words = _words(chapter)
    assert words.index("Pre-play Aging") < words.index("Experience From These Years")
    assert "Pre-play aging:" not in words
