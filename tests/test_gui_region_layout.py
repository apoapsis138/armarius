"""The desktop Region chapter fits the window: no sideways scroll bar at
1366x768, with its Neighbour cards two across, and the Stories chapter's
stories in a table no wider than the chapter; and the Region's view chips
leave the page where it was."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QGridLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableView,
    QWidget,
)
from sagas import everything_saga

from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.pages import SagaPage
from ars_magica_manager.gui.widgets import Card, NewCard
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import STORY_EVENT, CovenantDiaryEntry, Neighbour, Saga
from ars_magica_manager.sheets import region as region_sheet

#: The laptop at the table.
LAPTOP = (1366, 768)


@pytest.fixture(scope="module")
def app() -> QApplication:
    found = QApplication.instance()
    application = found if isinstance(found, QApplication) else QApplication([])
    assert pictures.register_fonts() == []
    return application


def _saga() -> Saga:
    """A tribunal, a group of more than a dozen towns with long names and
    a long Ruler, and three open stories with long names."""
    saga = everything_saga()
    assert saga.tribunals
    saga.neighbours += [
        Neighbour(
            f"town{n}",
            f"The Free Imperial Town of Long Name {n}",
            kind="town",
            ruler="Archbishop Engelbert of Berg, Duke of Westphalia",
        )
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


def _wait_for[T](found: Callable[[], T | None], what: str) -> T:
    """Pump events until `found` gives something, then until the window's
    layout stops moving (the same answer and width twice running)."""
    last: tuple[T, int] | None = None
    for _ in range(200):
        QApplication.processEvents()
        thing = found()
        if thing is None:
            continue
        now = (thing, thing.width() if isinstance(thing, QWidget) else 0)
        if now == last:
            return thing
        last = now
    raise AssertionError(f"never saw {what}")


def _visible_saga_page(window: MainWindow) -> SagaPage | None:
    return next((p for p in window.findChildren(SagaPage) if p.isVisible()), None)


def _shown_chapter(page: SagaPage) -> QWidget | None:
    """The visible scroll area's page that holds cards (or a New card),
    once there is just one."""
    insides = [a.widget() for a in page.findChildren(QScrollArea) if a.isVisible()]
    shown = [
        w
        for w in insides
        if w is not None and (w.findChildren(Card) or w.findChildren(NewCard))
    ]
    return shown[0] if len(shown) == 1 else None


def _chapter(chapter: str) -> Iterator[QWidget]:
    """That chapter's page, opened on the saga page of a laptop-sized
    main window."""
    saga = _saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(*LAPTOP)
    window.show()
    window.open_saga(saga.id)
    page = _wait_for(lambda: _visible_saga_page(window), "the saga page")
    page.codex.open_chapter(chapter)
    yield _wait_for(lambda: _shown_chapter(page), f"the {chapter} chapter")
    window.close()


@pytest.fixture
def region(app: QApplication) -> Iterator[QWidget]:
    yield from _chapter("The Region")


@pytest.fixture
def stories(app: QApplication) -> Iterator[QWidget]:
    yield from _chapter("Stories")


def _scroll_area(inner: QWidget) -> QScrollArea:
    area = inner.parentWidget()
    while area is not None and not isinstance(area, QScrollArea):
        area = area.parentWidget()
    assert isinstance(area, QScrollArea)
    return area


def _columns_of_card_titled(inner: QWidget, start: str) -> int:
    """How many columns the grid holding the card whose title starts
    with `start` lays its cards in."""
    label = next(w for w in inner.findChildren(QLabel) if w.text().startswith(start))
    card: QWidget | None = label
    while card is not None:
        holder = card.parentWidget()
        if holder is not None and isinstance(holder.layout(), QGridLayout):
            grid = holder.layout()
            assert isinstance(grid, QGridLayout)
            return grid.columnCount()
        card = holder
    raise AssertionError(f"{start!r} is not in a card grid")


def test_the_region_chapter_fits_a_laptop_window_without_scrolling_sideways(
    region: QWidget,
) -> None:
    area = _scroll_area(region)
    assert region.width() <= area.viewport().width()
    assert not area.horizontalScrollBar().isVisible()


def test_neighbour_cards_sit_two_across(region: QWidget) -> None:
    assert _columns_of_card_titled(region, "The Free Imperial Town of Long Name 0") == 2
    assert _columns_of_card_titled(region, "Show ") == 2
    assert _columns_of_card_titled(region, "New Neighbour") == 2


def _table_holding(inner: QWidget, start: str) -> QTableView:
    """The table with a cell whose words start with `start`."""
    for table in inner.findChildren(QTableView):
        model = table.model()
        for row in range(model.rowCount()):
            for column in range(model.columnCount()):
                if str(model.index(row, column).data() or "").startswith(start):
                    return table
    raise AssertionError(f"no table holds {start!r}")


def test_stories_with_long_names_sit_in_a_table_inside_their_chapter(
    stories: QWidget,
) -> None:
    table = _table_holding(stories, "A very long story name")
    assert table.width() <= stories.width()
    area = _scroll_area(stories)
    assert not area.horizontalScrollBar().isVisible()


def test_a_view_chip_keeps_the_page_where_it_was(
    region: QWidget, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Clicking By place, then By kind, leaves the page where it was and the
    focus on the chip clicked (not on a New card further down)."""
    bar = _scroll_area(region).verticalScrollBar()
    # There is room to jump: the New Neighbour card is out of sight.
    assert bar.maximum() > 0
    # Scrolled a little, the chips still in sight.
    bar.setValue(40)
    # The view chosen is the app's while it runs: not left to later tests.
    monkeypatch.setattr(region_sheet, "_VIEW", {})
    for words in ("By place", "By kind"):
        chip = next(
            b
            for b in region.findChildren(QPushButton)
            if b.text() == words and b.isVisible()
        )
        QTest.mouseClick(chip, Qt.MouseButton.LeftButton)
        for _ in range(8):
            QApplication.processEvents()
        assert bar.value() == 40, words
        assert QApplication.focusWidget() is chip, words
        assert chip.isChecked(), words
