"""Pill rows wrap instead of widening the page: a covenant's History chips
and the Seasons page's Ahead chips go on to further lines at 1366x768,
lined up under the first chip, so neither chapter scrolls sideways; a row
that fits stays on one line, and its chips light again in place."""

from __future__ import annotations

import os
from collections.abc import Callable

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QPushButton,
    QScrollArea,
    QWidget,
)
from sagas import _sample_saga_with_covenant

from ars_magica_manager import storage
from ars_magica_manager.gui import pictures, themes
from ars_magica_manager.gui.covenant import CovenantPage
from ars_magica_manager.gui.seasons import SeasonsPage
from ars_magica_manager.gui.widgets import chip_row, relight_chips
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import CovenantDiaryEntry, Neighbour, Saga

#: The laptop at the table.
LAPTOP = (1366, 768)

#: The places the covenant's history reads from, besides its own Diary.
PLACES = (
    "The Founders of the Covenant of the Long Valley",
    "The Abnoba Watchtower above the Schattenbach",
    "The Obsidian Crucible in the Cave of Mercury",
    "The Mirror Tarn below the Eastern Ridge",
    "The Serpent's Springs where the Resin Runs",
)


@pytest.fixture(scope="module")
def app() -> QApplication:
    found = QApplication.instance()
    application = found if isinstance(found, QApplication) else QApplication([])
    assert pictures.register_fonts() == []
    return application


def _saga() -> Saga:
    """The sample covenant, set on a keep, with a place inside it for each
    of PLACES, every one with a diary entry: its history reads from six
    records with long names."""
    saga = _sample_saga_with_covenant()
    covenant = saga.covenants[0]
    covenant.place_id = "keep"
    covenant.diary.append(CovenantDiaryEntry(1210, "Spring", "A quarrel"))
    saga.neighbours.append(
        Neighbour(
            "keep",
            "The Keep",
            kind="place",
            details={"diary": [{"year": 1100, "season": "", "text": "Walls rise"}]},
        )
    )
    saga.neighbours += [
        Neighbour(
            f"place{n}",
            name,
            kind="place",
            place_id="keep",
            details={"diary": [{"year": 1150 + n, "season": "", "text": f"Event {n}"}]},
        )
        for n, name in enumerate(PLACES)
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


def _visible[PageT: QWidget](window: MainWindow, kind: type[PageT]) -> PageT | None:
    return next((p for p in window.findChildren(kind) if p.isVisible()), None)


def _shown_area(page: QWidget) -> QScrollArea | None:
    """The visible scroll area whose page holds chips, once there is one."""
    areas = [
        a
        for a in page.findChildren(QScrollArea)
        if a.isVisible()
        and a.widget() is not None
        and any(b.objectName() == "chip" for b in a.widget().findChildren(QPushButton))
    ]
    return areas[0] if len(areas) == 1 else None


def _chips(area: QScrollArea) -> list[QPushButton]:
    inner = area.widget()
    assert inner is not None
    return [
        b
        for b in inner.findChildren(QPushButton)
        if b.objectName() == "chip" and b.isVisible()
    ]


def _in_viewport(area: QScrollArea, widget: QWidget) -> QRect:
    """`widget`'s rectangle in the scroll area's viewport."""
    viewport = area.viewport()
    return QRect(widget.mapTo(viewport, QPoint(0, 0)), widget.size())


def _assert_fits(area: QScrollArea) -> None:
    inner = area.widget()
    assert inner is not None
    assert inner.width() <= area.viewport().width()
    assert not area.horizontalScrollBar().isVisible()


@pytest.fixture
def history(app: QApplication):
    """The covenant's History chapter's scroll area, on a laptop-sized
    main window."""
    saga = _saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(*LAPTOP)
    window.show()
    window.open_saga(saga.id)
    window.open_covenant(saga.covenants[0].id)
    page = _wait_for(lambda: _visible(window, CovenantPage), "the covenant page")
    page.codex.open_chapter("History")
    yield _wait_for(lambda: _shown_area(page), "the History chapter")
    window.close()


def test_a_covenants_history_fits_a_laptop_window_without_scrolling_sideways(
    history: QScrollArea,
) -> None:
    _assert_fits(history)
    chips = _chips(history)
    assert {c.text() for c in chips} >= set(PLACES)
    inside = history.viewport().rect()
    for chip in chips:
        assert inside.contains(_in_viewport(history, chip)), chip.text()


def test_the_history_chips_wrap_under_the_first_chip(history: QScrollArea) -> None:
    chips = [_in_viewport(history, c) for c in _chips(history)]
    tops = sorted({r.top() for r in chips})
    assert len(tops) > 1
    first = chips[0]
    for top in tops:
        line = [r for r in chips if r.top() == top]
        assert min(r.left() for r in line) == first.left()
    inner = history.widget()
    assert inner is not None
    label = next(
        w for w in inner.findChildren(QLabel) if w.text() == "Show" and w.isVisible()
    )
    shown = _in_viewport(history, label)
    assert shown.right() < first.left()
    # Level with the first line of chips.
    assert abs(shown.center().y() - first.center().y()) <= 1
    # The chips start where the label does: no margin of their own.
    assert first.top() == shown.top()


def test_the_seasons_ahead_chapter_fits_a_laptop_window(app: QApplication) -> None:
    saga = _saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(*LAPTOP)
    window.show()
    window.open_saga(saga.id)
    window.open_seasons()
    page = _wait_for(lambda: _visible(window, SeasonsPage), "the Seasons page")
    page.codex.open_chapter("Ahead")
    area = _wait_for(lambda: _shown_area(page), "the Ahead chapter")
    _assert_fits(area)
    window.close()


def _show(app: QApplication, row: QWidget, width: int) -> None:
    """Show `row` `width` wide, as tall as it says it needs there."""
    assert row.hasHeightForWidth()
    row.resize(width, row.heightForWidth(width))
    row.show()
    for _ in range(4):
        app.processEvents()


def _row(app: QApplication, words: list[str], width: int) -> QWidget:
    """A chip row of `words`, the first lit, shown `width` wide."""
    p = themes.THEMES[0].palette_for(dark=False)
    row = chip_row("Show", [(w, n == 0, lambda: None) for n, w in enumerate(words)], p)
    _show(app, row, width)
    return row


def test_a_row_that_fits_stays_on_one_line(app: QApplication) -> None:
    row = _row(app, ["By kind", "By place"], 800)
    tops = {c.y() for c in row.findChildren(QPushButton)}
    assert len(tops) == 1
    row.close()


def test_a_rows_size_hint_is_its_chips_on_one_line(app: QApplication) -> None:
    """A layout that places the row by its size hint (a filter bar's own
    flowing row) gives it room for every chip on one line where there is
    room, not a narrow stack."""
    p = themes.THEMES[0].palette_for(dark=False)
    words = ["Animal", "Aquam", "Auram", "Corpus"]
    row = chip_row("Form:", [(w, False, lambda: None) for w in words], p)
    chips = row.findChildren(QPushButton)
    one_line = sum(c.sizeHint().width() for c in chips)
    hint = row.sizeHint()
    assert hint.width() >= one_line
    # As tall as the row is with all the room it could want: one line;
    # and given just the width it hints, the chips still fit on one line.
    single = row.heightForWidth(10 * hint.width())
    assert hint.height() == single
    assert row.heightForWidth(hint.width()) == single
    assert row.minimumSizeHint().width() < one_line


def test_a_wrapped_rows_chips_light_again_in_place(app: QApplication) -> None:
    words = [f"Long chip name {n}" for n in range(8)]
    row = _row(app, words, 360)
    chips = row.findChildren(QPushButton)
    assert len({c.y() for c in chips}) > 1
    lit = [n == 5 for n in range(8)]
    relight_chips(row, lit, themes.THEMES[0].palette_for(dark=False))
    assert [c.isChecked() for c in chips] == lit
    assert [c.text() for c in chips] == words
    row.close()


def test_clicking_a_chip_on_a_later_line_lights_it_and_keeps_the_focus(
    app: QApplication,
) -> None:
    """A page that keeps its row lights the clicked chip in place: on a
    wrapped row the chip clicked is still the one lit, and keeps the
    focus."""
    p = themes.THEMES[0].palette_for(dark=False)
    words = [f"Long chip name {n}" for n in range(8)]
    holder: list[QWidget] = []

    def choose(n: int) -> Callable[[], None]:
        return lambda: relight_chips(holder[0], [m == n for m in range(8)], p)

    row = chip_row("Show", [(w, n == 0, choose(n)) for n, w in enumerate(words)], p)
    holder.append(row)
    _show(app, row, 360)
    chips = row.findChildren(QPushButton)
    last = chips[-1]
    assert last.y() > chips[0].y()
    row.activateWindow()
    QTest.mouseClick(last, Qt.MouseButton.LeftButton)
    for _ in range(4):
        app.processEvents()
    assert [c.isChecked() for c in chips] == [n == 7 for n in range(8)]
    assert QApplication.focusWidget() is last
    row.close()
