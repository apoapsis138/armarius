"""Moving a built widget about the layouts of its screen, or saying why it
can't be moved. Each function checks all it needs before it changes anything.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal, NoReturn

from PySide6.QtWidgets import (
    QBoxLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QSpacerItem,
    QVBoxLayout,
    QWidget,
)

from armarius.gui.style import tokens
from armarius.gui.style.ornaments import FleuronRule
from armarius.gui.style.pieces import Card
from armarius.gui.widgets.layouts import FlowLayout
from armarius.gui.window import MainWindow

from .box import Box
from .fill import Cell, Filling, filling_of, widgets_in
from .puts import AnyPut, put_box, put_filling, put_hidden

type Way = Literal["up", "down", "left", "right"]
type Side = Literal["above", "below", "left", "right"]

_STEPS: dict[Way, tuple[int, int]] = {
    "up": (-1, 0),
    "down": (1, 0),
    "left": (0, -1),
    "right": (0, 1),
}
_GRID_ENDS: dict[Way, str] = {
    "up": "in the top row",
    "down": "in the bottom row",
    "left": "in the first column",
    "right": "in the last column",
}
_ENDS: dict[Way, str] = {
    "up": "at the top",
    "down": "at the bottom",
    "left": "at the left end",
    "right": "at the right end",
}
_OWN_WAY = "this part of the screen is laid out in its own way."
_TABLE = "this is a table, whose columns line up across rows."
_ITSELF = "that is the thing itself."


class RefusedError(Exception):
    """Why the screen can't be arranged as asked, as the panel says it."""


def _refuse(asked: str, why: str) -> NoReturn:
    raise RefusedError(f"Can't {asked}: {why}")


@dataclass(frozen=True, slots=True)
class _Spot:
    """Where a thing is: its layout, and which of the cells there is its."""

    layout: QLayout
    index: int
    filling: Filling

    @property
    def cell(self) -> Cell:
        return self.filling.cells[self.index]


def _is_field(layout: object) -> bool:
    """Whether `layout` is a field: a name over its value."""
    if not (isinstance(layout, QVBoxLayout) and isinstance(layout.parent(), QLayout)):
        return False
    held = [cell.holds for cell in filling_of(layout).cells]
    things = [each for each in held if not isinstance(each, QSpacerItem)]
    return (
        len(things) == 2
        and isinstance(things[0], QLabel)
        and isinstance(things[1], QWidget)
        and not isinstance(things[1], Box)
    )


def _way_to(widget: QWidget, layout: QLayout) -> list[_Spot]:
    """The cells that lead from `layout` down to `widget`, or none."""
    filling = filling_of(layout)
    for index, cell in enumerate(filling.cells):
        spot = _Spot(layout, index, filling)
        if cell.holds is widget:
            return [spot]
        if isinstance(cell.holds, QLayout) and (way := _way_to(widget, cell.holds)):
            return [spot, *way]
    return []


def _is_alone(spot: _Spot) -> bool:
    """Whether the layout of `spot` holds nothing else, on show or hidden."""
    others = (cell for cell in spot.filling.cells if cell is not spot.cell)
    return not any(True for cell in others for _ in widgets_in(cell.holds))


def _spot_of(widget: QWidget) -> _Spot | None:
    """Where `widget` is, or where the field or row it is all of is."""
    holder = widget.parentWidget()
    layout = holder.layout() if holder and not widget.isWindow() else None
    if holder and holder.objectName().startswith("qt_"):
        # A part of Qt's own, as a scroll bar is: Qt places and deletes it.
        return None
    way = [] if layout is None else _way_to(widget, layout)
    while len(way) > 1 and (_is_field(way[-1].layout) or _is_alone(way[-1])):
        way.pop()
    return way[-1] if way else None


def is_placed(widget: QWidget) -> bool:
    """Whether `widget` is in a layout."""
    return _spot_of(widget) is not None


def _is_table(filling: Filling) -> bool:
    """Whether a grid's things share cells or take up several, as the band
    behind a table's row does."""
    corners = {cell.at[:2] for cell in filling.cells}
    return len(corners) < len(filling.cells) or any(
        cell.at[2:] != (1, 1) for cell in filling.cells
    )


def _check_takes(layout: QLayout, asked: str) -> None:
    if isinstance(layout, QGridLayout):
        if _is_table(filling_of(layout)):
            _refuse(asked, _TABLE)
        return
    # One of the app's own row or column classes places what it holds itself.
    if type(layout) not in (QBoxLayout, QHBoxLayout, QVBoxLayout, FlowLayout):
        _refuse(asked, _OWN_WAY)


def _arrangeable(widget: QWidget, asked: str) -> _Spot:
    spot = _spot_of(widget)
    if spot is None:
        _refuse(asked, _OWN_WAY)
    _check_takes(spot.layout, asked)
    return spot


def _is_across(layout: QLayout) -> bool:
    """Whether `layout` puts its things side by side."""
    return isinstance(layout, FlowLayout) or (
        isinstance(layout, QBoxLayout)
        and layout.direction() == QBoxLayout.Direction.LeftToRight
    )


def _width(filling: Filling) -> int:
    """How many columns a grid's things are in."""
    return max((cell.at[1] + 1 for cell in filling.cells), default=0)


def _in_turn(cells: Sequence[Cell]) -> list[Cell]:
    """A grid's things as they are read: along each row."""
    return sorted(cells, key=lambda cell: cell.at)


def _flowed(cells: Sequence[Cell], columns: int) -> tuple[Cell, ...]:
    return tuple(
        replace(cell, at=(*divmod(turn, columns), 1, 1))
        for turn, cell in enumerate(cells)
    )


def _without(spot: _Spot) -> Filling:
    """What is left once the thing at `spot` goes: a grid with no holes closes
    up, as it would if built without it."""
    gone = spot.cell
    left = tuple(cell for cell in spot.filling.cells if cell is not gone)
    if isinstance(spot.layout, QGridLayout):
        columns, turns = _width(spot.filling), _in_turn(spot.filling.cells)
        if tuple(turns) == _flowed(turns, columns):
            left = _flowed(_in_turn(left), columns)
    return replace(spot.filling, cells=left)


def move(widget: QWidget, way: Way) -> tuple[AnyPut, ...]:
    """Have `widget` change places with what is next to it that way."""
    asked = f"move {way}"
    spot = _arrangeable(widget, asked)
    cells, index = list(spot.filling.cells), spot.index
    if isinstance(spot.layout, QGridLayout):
        down, along = _STEPS[way]
        row, column = spot.cell.at[:2]
        rows = max(cell.at[0] for cell in cells) + 1
        to = (row + down, column + along, 1, 1)
        if not (0 <= to[0] < rows and 0 <= to[1] < _width(spot.filling)):
            _refuse(asked, f"it is already {_GRID_ENDS[way]}.")
        cells = [
            replace(cell, at=spot.cell.at) if cell.at == to else cell for cell in cells
        ]
        cells[index] = replace(spot.cell, at=to)
    else:
        across = _is_across(spot.layout)
        if across != (way in ("left", "right")):
            lie = "side by side" if across else "one under another"
            _refuse(asked, f"these are {lie}.")
        ahead = way in ("right", "down")
        turns = range(index + 1, len(cells)) if ahead else range(index - 1, -1, -1)
        to_turn = next((turn for turn in turns if cells[turn].shown), None)
        if to_turn is None:
            _refuse(asked, f"it is already {_ENDS[way]}.")
        cells.insert(to_turn, cells.pop(index))
    return (put_filling(spot.layout, replace(spot.filling, cells=tuple(cells))),)


def _columned(widget: QWidget) -> QGridLayout | None:
    """The grid whose columns can be counted: `widget`'s own, or else the one
    it is in; None for a table's."""
    grid = widget.layout()
    if not isinstance(grid, QGridLayout):
        spot = _spot_of(widget)
        grid = spot.layout if spot else None
    if not isinstance(grid, QGridLayout) or _is_table(filling_of(grid)):
        return None
    return grid


def columns_of(widget: QWidget) -> int | None:
    grid = _columned(widget)
    return None if grid is None else _width(filling_of(grid)) or None


def set_columns(widget: QWidget, columns: int) -> tuple[AnyPut, ...]:
    """Lay the grid out again in `columns`, its things in the same order."""
    grid = _columned(widget)
    if grid is None:
        _refuse("change the columns", _OWN_WAY)
    filling = filling_of(grid)
    if columns < 1:
        _refuse("take a column away", "there is only one.")
    if columns > len(filling.cells):
        _refuse("add a column", "there is nothing left to go in it.")
    # A new column shares the room as the last one does.
    had = filling.columns
    shares = (*had, *(had[-1:] * columns))[:columns]
    cells = _flowed(_in_turn(filling.cells), columns)
    return (put_filling(grid, Filling(cells, shares)),)


def _check_can_go(here: _Spot, to: QWidget, asked: str) -> None:
    window = to.window()
    page = window.page() if isinstance(window, MainWindow) else None
    for each in widgets_in(here.cell.holds):
        if each.window() is not window:
            _refuse(asked, "that is in another window.")
        if each is to or each.isAncestorOf(to):
            _refuse(asked, _ITSELF)
        # A page is deleted with all it holds once another is drawn.
        if page and page.isAncestorOf(to) and not page.isAncestorOf(each):
            _refuse(asked, "only a part of the page can go there.")


def beside_of(widget: QWidget, clicked: QWidget) -> QWidget:
    """What a click on `clicked` means `widget` to be placed beside: for a
    thing that holds others, the one there of the same standing."""
    around = [clicked]
    while not around[-1].isWindow() and (holder := around[-1].parentWidget()):
        around.append(holder)
    if widget.findChild(QWidget) is not None:
        for each in around:
            if each.parentWidget() is widget.parentWidget():
                return each
        if room_of(widget) is widget and (room := room_of(clicked)):
            return room
        for each in around:
            if type(each) is type(widget) and is_placed(each):
                return each
    return next((each for each in around if is_placed(each)), clicked)


def place_beside(widget: QWidget, other: QWidget) -> tuple[AnyPut, ...]:
    """Put `widget` to the right of `other`, in a row of the two where they
    are not in one already."""
    asked = "place it there"
    here, there = _arrangeable(widget, asked), _arrangeable(other, asked)
    _check_can_go(here, other, asked)
    if here.cell.holds is there.cell.holds:
        _refuse(asked, _ITSELF)
    if any(each.isAncestorOf(widget) for each in widgets_in(there.cell.holds)):
        _refuse(asked, "that holds it.")
    puts = [put_filling(here.layout, _without(here))]
    # Where both are in one layout, taking the one out moves the other's cell.
    filling = filling_of(there.layout)
    held = [cell.holds for cell in filling.cells]
    there = _Spot(there.layout, held.index(there.cell.holds), filling)
    cells = list(filling.cells)
    if _is_across(there.layout):
        cells.insert(there.index + 1, Cell(here.cell.holds, align=there.cell.align))
        filled = replace(filling, cells=tuple(cells))
        return (*puts, put_filling(there.layout, filled))
    pair = (Cell(there.cell.holds, stretch=1), Cell(here.cell.holds, stretch=1))
    return (*puts, *_paired(there, QHBoxLayout(), pair))


def _paired(
    spot: _Spot, lane: QBoxLayout, pair: tuple[Cell, Cell]
) -> tuple[AnyPut, ...]:
    """Put `lane`, holding `pair`, where the thing at `spot` is."""
    lane.setSpacing(tokens.S)
    cells = list(spot.filling.cells)
    cells[spot.index] = Cell(lane, spot.cell.at, spot.cell.stretch)
    outer = put_filling(spot.layout, replace(spot.filling, cells=tuple(cells)))
    return outer, put_filling(lane, Filling(pair))


def add_box(widget: QWidget, side: Side, box: Box) -> tuple[AnyPut, ...]:
    """Put `box`, which is new, on that side of `widget`: next to it in its row
    or column, or else in one of the two."""
    spot = _arrangeable(widget, "add a box there")
    across, after = side in ("left", "right"), side in ("right", "below")
    box.setParent(spot.layout.parentWidget())
    box.show()
    put = put_box(box)
    in_grid = isinstance(spot.layout, QGridLayout)
    if not in_grid and _is_across(spot.layout) == across:
        cells = list(spot.filling.cells)
        cells.insert(spot.index + after, Cell(box))
        filled = replace(spot.filling, cells=tuple(cells))
        return put, put_filling(spot.layout, filled)
    own = Cell(spot.cell.holds, align=spot.cell.align)
    pair = (own, Cell(box)) if after else (Cell(box), own)
    lane = QHBoxLayout() if across else QVBoxLayout()
    return (put, *_paired(spot, lane, pair))


def _is_section(widget: QWidget) -> bool:
    """Whether `widget` is a titled part of a page: its title's rule comes
    first in it."""
    layout = widget.layout()
    if not isinstance(layout, QVBoxLayout) or not layout.count():
        return False
    head = filling_of(layout).cells[0].holds
    inside = head.layout() if isinstance(head, QWidget) else head
    return isinstance(inside, QLayout) and any(
        isinstance(cell.holds, FleuronRule) for cell in filling_of(inside).cells
    )


def room_of(clicked: QWidget | None) -> QWidget | None:
    """The card or section `clicked` is in, or is."""
    while clicked is not None:
        if isinstance(clicked, Card) or _is_section(clicked):
            return clicked
        clicked = None if clicked.isWindow() else clicked.parentWidget()
    return None


def _fields_of(room: QLayout) -> QGridLayout | None:
    """The grid of fields that comes last in `room`, if one does."""
    shown = [cell.holds for cell in filling_of(room).cells if cell.shown]
    grid = shown[-1].layout() if shown and isinstance(shown[-1], QWidget) else None
    if not isinstance(grid, QGridLayout):
        return None
    filling = filling_of(grid)
    fields = all(_is_field(cell.holds) for cell in filling.cells)
    return grid if fields and not _is_table(filling) else None


def move_to(widget: QWidget, room: QWidget) -> tuple[AnyPut, ...]:
    """Put `widget` last in `room`, a card or section: a field goes among the
    fields there, if it ends with some."""
    asked = "move it there"
    here, into = _arrangeable(widget, asked), room.layout()
    _check_can_go(here, room, asked)
    if into is None:
        _refuse(asked, _OWN_WAY)
    moved = here.cell.holds
    if _is_field(moved):
        into = _fields_of(into) or into
    _check_takes(into, asked)
    in_grid = isinstance(into, QGridLayout)
    held = filling_of(into)
    shown = [
        cell.holds
        for cell in (_in_turn(held.cells) if in_grid else held.cells)
        if cell.shown
    ]
    if shown and shown[-1] is moved:
        _refuse(asked, "it is already last there.")
    columns = max(_width(held), 1)
    out = put_filling(here.layout, _without(here))
    held = filling_of(into)
    cells = list(held.cells)
    if in_grid:
        row, column = max((cell.at[:2] for cell in cells), default=(0, -1))
        at = (*divmod(row * columns + column + 1, columns), 1, 1)
        cells.append(Cell(moved, at))
    else:
        after = len(cells)
        while after and isinstance(cells[after - 1].holds, QSpacerItem):
            after -= 1
        cells.insert(after, Cell(moved))
    return out, put_filling(into, replace(held, cells=tuple(cells)))


def set_hidden(widget: QWidget, hidden: bool) -> tuple[AnyPut, ...]:
    """Hide `widget`, with the rest of its field, or show it again."""
    spot = _spot_of(widget)
    things = [widget] if spot is None else list(widgets_in(spot.cell.holds))
    return tuple(put_hidden(each, hidden) for each in things)
