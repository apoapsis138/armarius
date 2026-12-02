"""Needs You on screen: the desktop's Seasons page has it as a chapter
after Ahead."""

from __future__ import annotations

import os

import pytest
from test_attention import _saga

from ars_magica_manager.models import STORY_EVENT, CovenantDiaryEntry


def test_the_desktop_seasons_page_has_a_needs_you_chapter():
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from ars_magica_manager.gui.seasons import NEEDS_YOU as CHAPTER
    from ars_magica_manager.gui.seasons import SeasonsPage
    from ars_magica_manager.gui.themes import SCRIPTORUM

    QApplication.instance() or QApplication([])
    saga, covenant = _saga()
    covenant.diary.append(
        CovenantDiaryEntry(1219, "Spring", "Smoke", category=STORY_EVENT)
    )
    opened = []
    page = SeasonsPage(saga, SCRIPTORUM, run=opened.append)
    chapters = page.chapters()
    assert chapters.index(CHAPTER) == chapters.index("Ahead") + 1
