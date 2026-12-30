"""What a layout holds, cell by cell, read and written whole, so that a
layout can be filled another way and then as it was."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from typing import cast

import shiboken6
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QBoxLayout,
    QGridLayout,
    QLayout,
    QLayoutItem,
    QSpacerItem,
    QWidget,
)

from .box import Box

type Holds = QWidget | QLayout | QSpacerItem
_FILLS_ITS_CELL = Qt.AlignmentFlag(0)
_AT_ITS_START = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop


@dataclass(frozen=True, slots=True)
class Cell:
    """One thing in a layout and how it is placed there."""

    holds: Holds
    #: Its row and column in a grid, and how many of each it takes up.
    at: tuple[int, int, int, int] = (0, 0, 1, 1)
    #: Its share of the spare room in a row or a column.
    stretch: int = 0
    align: Qt.AlignmentFlag = _FILLS_ITS_CELL

    @property
    def shown(self) -> bool:
        """Whether it takes up room and is no mere space."""
        if isinstance(self.holds, QWidget):
            return not self.holds.isHidden()
        return isinstance(self.holds, QLayout) and not self.holds.isEmpty()


@dataclass(frozen=True, slots=True)
class Filling:
    cells: tuple[Cell, ...]
    #: Each grid column's share of the spare room, up to the last with any.
    columns: tuple[int, ...] = ()


def _held(item: QLayoutItem) -> Holds:
    for held in (item.widget(), item.layout(), item.spacerItem()):
        if held is not None:
            return held
    raise AssertionError("a layout item holds a widget, a layout or a space")


def filling_of(layout: QLayout) -> Filling:
    cells: list[Cell] = []
    for index in range(layout.count()):
        item = layout.itemAt(index)
        assert item is not None
        at, stretch = (0, 0, 1, 1), 0
        if isinstance(layout, QGridLayout):
            at = _position(layout, index)
        elif isinstance(layout, QBoxLayout):
            stretch = layout.stretch(index)
        cells.append(Cell(_held(item), at, stretch, item.alignment()))
    shares: list[int] = []
    if isinstance(layout, QGridLayout):
        shares = [layout.columnStretch(at) for at in range(layout.columnCount())]
        while shares and not shares[-1]:
            shares.pop()
    return Filling(tuple(cells), tuple(shares))


def _position(grid: QGridLayout, index: int) -> tuple[int, int, int, int]:
    # Given as four numbers, and typed as one object.
    return cast("tuple[int, int, int, int]", grid.getItemPosition(index))


def widgets_in(holds: Holds) -> Iterator[QWidget]:
    """The widgets `holds` places: itself, or those in it at any depth."""
    if isinstance(holds, QWidget):
        yield holds
    elif isinstance(holds, QLayout) and shiboken6.isValid(holds):
        for cell in filling_of(holds).cells:
            yield from widgets_in(cell.holds)


def fill(layout: QLayout, filling: Filling) -> None:
    """Have `layout` hold `filling`, less what has been deleted since. What it
    held and no longer does is left where it was, in no layout."""
    cells = [cell for cell in filling.cells if shiboken6.isValid(cell.holds)]
    # Qt hides a widget that goes into another holder.
    shown = [w for cell in cells for w in widgets_in(cell.holds) if not w.isHidden()]
    # Held until all are back: a layout or space let go of here is deleted.
    taken: list[QLayoutItem | None] = []
    while layout.count():
        taken.append(item := layout.takeAt(0))
        # A row that wraps lets go of a layout, but stays its parent.
        if item is not None and (inner := item.layout()) is not None:
            inner.setParent(None)
    for cell in cells:
        _add(layout, cell)
    if isinstance(layout, QGridLayout):
        shares = filling.columns
        for at in range(max(layout.columnCount(), len(shares))):
            layout.setColumnStretch(at, shares[at] if at < len(shares) else 0)
    for widget in shown:
        if widget.isHidden():
            widget.show()
    layout.invalidate()


def merged(was: Filling, put: Filling, now: Filling) -> Filling:
    """`was`, for a layout that was given `put` in its place, with what the
    app has since put in or taken out of it, as `now` shows."""
    held = {id(cell.holds) for cell in now.cells}
    gone = {id(cell.holds) for cell in put.cells} - held
    known = {id(cell.holds) for cell in (*was.cells, *put.cells)}
    cells = [cell for cell in was.cells if id(cell.holds) not in gone]
    for turn, cell in enumerate(now.cells):
        if id(cell.holds) in known:
            continue
        if any(each.at[:2] == cell.at[:2] for each in cells):
            row = max(each.at[0] for each in cells) + 1
            cell = replace(cell, at=(row, *cell.at[1:]))
        before = now.cells[turn - 1].holds if turn else None
        turns = [at for at, each in enumerate(cells) if each.holds is before]
        cells.insert(turns[0] + 1 if turns else (len(cells) if turn else 0), cell)
    return Filling(tuple(cells), was.columns)


def _add(layout: QLayout, cell: Cell) -> None:
    held = cell.holds
    if isinstance(held, Box) and not cell.align:
        # Qt puts a thing of a fixed size in the middle of its cell.
        cell = replace(cell, align=_AT_ITS_START)
    if isinstance(layout, QGridLayout):
        if isinstance(held, QWidget):
            layout.addWidget(held, *cell.at, cell.align)
        elif isinstance(held, QLayout):
            layout.addLayout(held, *cell.at, cell.align)
        else:
            layout.addItem(held, *cell.at, cell.align)
        return
    if isinstance(held, QWidget):
        layout.addWidget(held)
    elif isinstance(held, QLayout) and isinstance(layout, QBoxLayout):
        layout.addLayout(held)
    elif isinstance(held, QLayout):
        layout.addChildLayout(held)
        layout.addItem(held)
    else:
        layout.addItem(held)
    last = layout.count() - 1
    if isinstance(layout, QBoxLayout):
        layout.setStretch(last, cell.stretch)
    if cell.align and (item := layout.itemAt(last)) is not None:
        item.setAlignment(cell.align)


def drawn_in(holder: QWidget) -> list[QWidget]:
    """The widgets directly in `holder`, in drawing order."""
    return [child for child in holder.children() if isinstance(child, QWidget)]


def restack(holder: QWidget, order: Sequence[QWidget]) -> None:
    """Draw what is still in `holder` of `order` in that order again, under
    all that has come since."""
    now = drawn_in(holder)
    first = [w for w in order if shiboken6.isValid(w) and w.parentWidget() is holder]
    wanted = first + [w for w in now if w not in first]
    if wanted != now:
        for widget in wanted:
            widget.raise_()
