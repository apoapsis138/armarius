"""The one Diary list every Diary page draws (gui.diary_list): the filter
bar over the entries, each page drawing only the entries it is given."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QWidget

from ars_magica_manager import page_lists as pls
from ars_magica_manager.commands import Choice
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.diary_list import diary_list
from ars_magica_manager.gui.themes import THEMES
from ars_magica_manager.models import DiaryEntry


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _entries() -> list[Choice]:
    return pls.diary_entries(
        [
            DiaryEntry(1220, "Spring", "Gathered vis", "", "Vis"),
            DiaryEntry(1221, "Summer", "Read Summa", "", "Study"),
        ]
    )


def _texts(box: QWidget) -> list[str]:
    return [label.text() for label in box.findChildren(QLabel)]


def test_each_page_draws_only_the_entries_the_bar_lets_through(
    app: QApplication,
) -> None:
    p = THEMES[0].palette_for(False)
    drawn: list[list[int]] = []

    def draw(rows: list[int]) -> QWidget:
        drawn.append(rows)
        return QLabel(f"rows {rows}")

    bar, box = diary_list(pls.CHARACTER_DIARY, _entries(), p, draw, QLabel)
    assert drawn[-1] == [0, 1]
    bar.search.setText("summa")
    assert drawn[-1] == [1]
    assert _texts(box) == ["rows [1]"]
    bar.search.setText("nothing like it")
    # Told of none, so a page lets go of the entries it was showing.
    assert drawn[-1] == []
    assert _texts(box) == [pls.nothing_matches(pls.CHARACTER_DIARY, bar.wanted())]


def test_an_empty_diary_has_no_bar_and_says_so(app: QApplication) -> None:
    p = THEMES[0].palette_for(False)
    bar, box = diary_list(
        pls.LAB_DIARY, [], p, lambda rows: QLabel("never"), lambda: QLabel("None.")
    )
    assert bar.isHidden()
    assert _texts(box) == ["None."]
