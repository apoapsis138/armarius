"""The desktop Region chapter fits the window: no sideways scroll bar at
1366x768, with its Neighbour cards two across, and the Stories chapter's
cards two across, no wider than the chapter; a story's Overview shows
its first cards without scrolling; and the Region's view chips leave the
page where it was."""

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
    QWidget,
)
from sagas import everything_saga

from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.pages import SagaPage
from ars_magica_manager.gui.region import NeighbourPage
from ars_magica_manager.gui.widgets import Card, NewCard
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Link, Neighbour, Saga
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
    a long Ruler, and more than a dozen stories with long names and a
    long lead."""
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
    saga.neighbours += [
        Neighbour(
            f"moor{n}",
            f"A very long story name about lights on the moor, number {n}",
            kind="story",
            details={"lead": "Archbishop Engelbert of Berg, Duke of Westphalia"},
        )
        for n in range(14)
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


def _shown_chapter(page: QWidget) -> QWidget | None:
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


def test_stories_with_long_names_sit_two_across_inside_their_chapter(
    stories: QWidget,
) -> None:
    assert _columns_of_card_titled(stories, "A very long story name") == 2
    assert _columns_of_card_titled(stories, "Show ") == 2
    area = _scroll_area(stories)
    assert stories.width() <= area.viewport().width()
    assert not area.horizontalScrollBar().isVisible()


def _story_overview(window: MainWindow) -> QWidget | None:
    """The visible story page's Overview, once it holds its cards."""
    page = next((p for p in window.findChildren(NeighbourPage) if p.isVisible()), None)
    if page is None or page.chapters()[page.codex.rail.currentRow()] != "Overview":
        return None
    return _shown_chapter(page)


def test_a_story_s_first_cards_show_without_scrolling_on_a_laptop(
    app: QApplication,
) -> None:
    """A story with a two-line summary, a lead, its clock and a chapter
    written opens on its Overview with its first row of Involves cards in
    sight, two across, and nothing scrolling sideways. (A longer summary
    pushes the cards down the page, which scrolls.)"""
    saga = _saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.summary = "A faerie king without a court wants one. " * 4
    crown.links += [Link("neighbours", "soest"), Link("neighbours", "cologne")]
    crown.details["lead"] = "neighbours:cologne"
    crown.details["diary"] = [
        {"year": 1219, "season": "Spring", "text": "They met the king."}
        | {"chapter": True}
    ]
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(*LAPTOP)
    window.show()
    window.open_neighbour("crown")
    overview = _wait_for(lambda: _story_overview(window), "the story's Overview")
    area = _scroll_area(overview)
    assert not area.horizontalScrollBar().isVisible()
    cards = {
        name: _card_titled(overview, name)
        for name in ("Archbishop of Cologne", "Aeolus", "Soest")
    }
    tops = {
        name: card.mapTo(overview, card.rect().topLeft())
        for name, card in cards.items()
    }
    # Two across: the third card starts the next row.
    assert tops["Aeolus"].y() == tops["Archbishop of Cologne"].y()
    assert tops["Soest"].y() > tops["Aeolus"].y()
    assert tops["Soest"].x() == tops["Archbishop of Cologne"].x()
    # In sight: every line of the first card can be read. Its frame's
    # padding below may run past the fold: Qt rounds each text line a
    # pixel taller with FreeType (Linux) than with DirectWrite (Windows),
    # and a pixel a line adds up over the lines above the cards.
    assert _last_line_bottom(cards["Archbishop of Cologne"], area) <= (
        area.viewport().height()
    )
    window.close()


def _last_line_bottom(card: QWidget, area: QScrollArea) -> int:
    """Where the lowest line of text in `card` ends, in the viewport."""
    viewport = area.viewport()
    return max(
        label.mapTo(viewport, label.rect().bottomLeft()).y()
        for label in card.findChildren(QLabel)
        if label.isVisible() and label.text()
    )


def test_a_lord_s_overview_fits_a_laptop_without_scrolling_sideways(
    app: QApplication,
) -> None:
    """A lord with arms, a link and a long Fief opens on its Overview with
    nothing scrolling sideways: the Fief's facts go three across above the
    Summary, which is under them."""
    saga = _saga()
    gottfried = saga.neighbour("gottfried")
    assert gottfried is not None
    gottfried.links.append(Link("neighbours", "soest", "His market town"))
    gottfried.arms = {"field": "Gules", "charge": "Crown", "count": 3}
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(*LAPTOP)
    window.show()
    window.open_neighbour("gottfried")
    overview = _wait_for(lambda: _story_overview(window), "the lord's Overview")
    area = _scroll_area(overview)
    assert not area.horizontalScrollBar().isVisible()
    assert overview.width() <= area.viewport().width()
    assert _columns_of_card_titled(overview, "Seat") == 3
    fief, summary = (
        next(w for w in overview.findChildren(QLabel) if w.text() == title)
        for title in ("Fief", "Summary")
    )
    assert (
        fief.mapTo(overview, fief.rect().topLeft()).y()
        < summary.mapTo(overview, summary.rect().topLeft()).y()
    )
    window.close()


def _card_titled(inner: QWidget, name: str) -> QWidget:
    label = next(w for w in inner.findChildren(QLabel) if w.text() == name)
    card = label.parentWidget()
    assert isinstance(card, Card)
    return card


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
