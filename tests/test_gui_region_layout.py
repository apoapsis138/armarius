"""The desktop Region chapter fits the window: no sideways scroll bar at
1366x768, with its Neighbour cards two across and its Open Stories one to
a row."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QGridLayout, QLabel, QScrollArea, QWidget
from sagas import everything_saga

from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.pages import SagaPage
from ars_magica_manager.gui.widgets import Card
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import STORY_EVENT, CovenantDiaryEntry, Neighbour, Saga

#: The laptop at the table.
LAPTOP = (1366, 768)


@pytest.fixture(scope="module")
def app() -> QApplication:
    found = QApplication.instance()
    application = found if isinstance(found, QApplication) else QApplication([])
    assert pictures.register_fonts() == []
    return application


def _saga() -> Saga:
    """A tribunal, a group of more than a dozen towns with long names, and
    three open stories with long names."""
    saga = everything_saga()
    assert saga.tribunals
    saga.neighbours += [
        Neighbour(f"town{n}", f"The Free Imperial Town of Long Name {n}", kind="town")
        for n in range(14)
    ]
    covenant = saga.covenants[0]
    covenant.played = True
    covenant.diary += [
        CovenantDiaryEntry(
            1220,
            "Summer",
            f"A very long story name about lights on the moor, number {n}",
            category=STORY_EVENT,
            status="Open",
        )
        for n in range(3)
    ]
    return saga


def _settle() -> None:
    for _ in range(10):
        QApplication.processEvents()


@pytest.fixture
def region(app: QApplication) -> Iterator[QWidget]:
    """The Region chapter's page, opened on the saga page of a laptop-sized
    main window."""
    saga = _saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(*LAPTOP)
    window.show()
    window.open_saga(saga.id)
    _settle()
    page = next(p for p in window.findChildren(SagaPage) if p.isVisible())
    page.codex.open_chapter("The Region")
    _settle()
    insides = [a.widget() for a in page.findChildren(QScrollArea) if a.isVisible()]
    shown = [w for w in insides if w is not None and w.findChildren(Card)]
    assert len(shown) == 1
    yield shown[0]
    window.close()


def _scroll_area(inner: QWidget) -> QScrollArea:
    area = inner.parentWidget()
    while area is not None and not isinstance(area, QScrollArea):
        area = area.parentWidget()
    assert isinstance(area, QScrollArea)
    return area


def _columns_of_card_titled(inner: QWidget, start: str) -> int:
    """How many columns the grid holding the card whose title starts
    with `start` lays its cards in."""
    card = next(
        c
        for c in inner.findChildren(Card)
        if any(label.text().startswith(start) for label in c.findChildren(QLabel))
    )
    holder = card.parentWidget()
    assert holder is not None
    grid = holder.layout()
    assert isinstance(grid, QGridLayout)
    return grid.columnCount()


def test_the_region_chapter_fits_a_laptop_window_without_scrolling_sideways(
    region: QWidget,
) -> None:
    area = _scroll_area(region)
    assert region.width() <= area.viewport().width()
    assert not area.horizontalScrollBar().isVisible()


def test_neighbour_cards_sit_two_across_and_open_stories_one(region: QWidget) -> None:
    assert _columns_of_card_titled(region, "The Free Imperial Town of Long Name 0") == 2
    assert _columns_of_card_titled(region, "Show ") == 2
    assert _columns_of_card_titled(region, "A very long story name") == 1
