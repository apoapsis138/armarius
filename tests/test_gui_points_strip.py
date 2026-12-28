"""The strip of points across the top of a Creation Worksheet step: it stays
in sight, follows what is typed, and is words alone in a very short window."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from gui_kit import (
    app_fixture,  # noqa: F401
    click_rail,
    saga,
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget

from armarius.gui.points_strip import MeterBar, PointsBar, PointsStrip
from armarius.gui.step_abilities import AbilitiesTable
from armarius.gui.widgets import Codex, scroll_area_of
from armarius.gui.window import MainWindow
from armarius.gui.worksheet import WorksheetPage
from armarius.records import AbilityXp, Character, CreationSpend

CHILDHOOD, LATER = "stage_childhood", "stage_later_life"
MANY = ("athletics", "awareness", "bargain", "brawl", "charm", "guile", "swim")

#: 40 of the 45 other childhood xp (DE p. 48), and 105 of Later Life's.
HOB = Character(
    id="ch-hob",
    name="Hob",
    type="grog",
    play_state="In Creation",
    year_of_birth=1200,
    abilities=(
        AbilityXp(id="ab_living_language", detail="German", xp=75),
        AbilityXp(id="ab_folk_ken", xp=40),
        *(AbilityXp(id=f"ab_{name}", xp=15) for name in MANY),
    ),
    creation_ledger=(
        CreationSpend(
            budget="stage_native_language",
            target="ab_living_language",
            detail="German",
            amount=75,
        ),
        CreationSpend(budget=CHILDHOOD, target="ab_folk_ken", amount=40),
        *(CreationSpend(budget=LATER, target=f"ab_{name}", amount=15) for name in MANY),
    ),
)


def _open(
    window: MainWindow, sagas: Path, title: str, height: int, who: Character = HOB
) -> None:
    window.resize(1366, height)
    window.open_saga(saga(sagas, records=(who,)))
    window.open_worksheet(who.id)
    click_rail(_page(window), title)
    QApplication.processEvents()


def _page(window: MainWindow) -> Codex:
    page = window.page()
    assert isinstance(page, WorksheetPage)
    return page.codex


def _strip(window: MainWindow) -> PointsStrip:
    (strip,) = _step(window).findChildren(PointsStrip)
    return strip


def _step(window: MainWindow) -> QWidget:
    step = _page(window).pages.currentWidget()
    assert step is not None
    return step


def _bars(window: MainWindow) -> list[PointsBar]:
    return [bar for bar in _strip(window).findChildren(PointsBar) if bar.isVisible()]


def _type_xp(window: MainWindow, row: str, xp: str) -> None:
    table = _step(window).findChild(AbilitiesTable)
    assert table is not None
    box = table.boxes[row]
    box.setFocus()
    box.selectAll()
    QTest.keyClicks(box, xp)


def test_the_strip_follows_typing_and_keeps_it_as_the_window_changes_height(
    window: MainWindow, sagas: Path
):
    """A 1366x768 laptop, whose taskbar leaves 720, still has the bars; a window
    under 680 has the words, and what is being typed outlives the change."""
    _open(window, sagas, "Early Childhood", 720)
    native, other = _bars(window)
    assert [native.said, other.said] == ["0 xp left", "5 xp left"]
    assert other.toolTip() == "Other childhood xp: 40 of 45 xp, 5 left"
    assert native.y() == other.y() and native.geometry().right() < other.x()
    assert "Points:" not in " ".join(words(_step(window)))
    assert not {"German (75 xp)", "40 of 45"} & {*words(_step(window))}

    _type_xp(window, "ab_folk_ken", "60")
    assert [other.said, other.accessibleName()] == [
        "✘ 15 xp over",
        "Other childhood xp: 60 of 45 xp, 15 over",
    ]
    window.resize(1366, 679)
    QApplication.processEvents()
    assert not _bars(window)
    line = " ".join(words(_strip(window)))
    assert "0 xp left" in line and "✘" in line and "15 xp over" in line
    named = [label.accessibleName() for label in _strip(window).findChildren(QLabel)]
    assert any("Other childhood xp: 60 of 45 xp, 15 over" in name for name in named)
    # Drawn again, it has the words before the page is laid out.
    window.redraw_in_place()
    assert not any(bar.isVisibleTo(_step(window)) for bar in _strip(window).bars)
    _type_xp(window, "ab_folk_ken", "45")
    assert "✘" not in " ".join(words(_strip(window)))

    # A step first drawn while the window is short has the words too.
    click_rail(_page(window), "Later Life")
    assert not _bars(window)
    assert "xp left" in " ".join(words(_strip(window)))
    window.resize(1366, 680)
    QApplication.processEvents()
    assert [bar.said for bar in _bars(window)] == ["120 xp left"]
    click_rail(_page(window), "Early Childhood")
    assert [bar.said for bar in _bars(window)] == ["0 xp left", "0 xp left"]


def test_the_strip_and_heading_stay_in_sight_over_what_scrolls(
    window: MainWindow, sagas: Path
):
    _open(window, sagas, "Later Life", 720)
    strip, area = _strip(window), scroll_area_of(window.page())
    assert area is not None and not area.isAncestorOf(strip)
    (bar,) = _bars(window)
    body = area.viewport()
    right = body.mapTo(_step(window), QPoint(body.width(), 0)).x()
    table = _step(window).findChild(AbilitiesTable)
    assert table is not None
    for widget in (bar, table):
        left = widget.mapTo(_step(window), QPoint(0, 0)).x()
        assert (left, right - left - widget.width()) == (18, 18)
    before = strip.mapTo(window, QPoint(0, 0))
    area.verticalScrollBar().setValue(area.verticalScrollBar().maximum())
    assert area.verticalScrollBar().value() > 0
    assert strip.mapTo(window, QPoint(0, 0)) == before

    # A step scrolled to its end is still there once drawn again.
    end = area.verticalScrollBar().value()
    window.redraw_in_place()
    QApplication.processEvents()
    again = scroll_area_of(window.page())
    assert again is not None and again is not area
    assert again.verticalScrollBar().value() == end
    area = again

    # The years and the cap are said beside the table, the points only above it.
    said = "\n".join(words(_step(window)))
    assert "15 years at 15 xp = 225 xp" in said and "Ability cap at this age: 5" in said
    assert "spent, " not in said

    buttons = [
        b
        for b in _step(window).findChildren(QPushButton)
        if b.text().strip() in ("Edit…", "Delete")
    ]
    assert buttons and not any(area.isAncestorOf(b) for b in buttons)


def test_only_a_step_with_xp_has_the_strip_and_a_long_name_is_cut_not_its_words(
    window: MainWindow, sagas: Path
):
    _open(window, sagas, "Characteristics", 900)
    assert _step(window).findChildren(PointsStrip) == []
    assert len(_step(window).findChildren(MeterBar)) == 1

    click_rail(_page(window), "Early Childhood")
    bar = _bars(window)[1]
    strip = _strip(window)
    native, other = (each.meter for each in strip.bars)
    strip.show_meters([other])
    assert [each.meter for each in strip.findChildren(PointsBar)] == [other]
    strip.show_meters([native, other])
    QApplication.processEvents()
    assert [each.meter for each in _bars(window)] == [native, other]
    bar = _bars(window)[1]
    label = "Experience from a very long source of points indeed"
    bar.show_meter(replace(bar.meter, label=label))
    bar.resize(240, bar.height())
    assert bar.shown_label().endswith("…") and label in bar.toolTip()
    assert bar.said == "5 xp left"
