"""The changes to where one thing is on its screen, or whether it shows.

Pattern: Command, as in `change_list`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import override

from PySide6.QtWidgets import QWidget

from armarius.gui.themes import Palette

from . import arrange
from .box import Box, Dimension, Size
from .change_list import Arrangement, Restated, Target
from .puts import AnyPut, put_label, put_size


@dataclass(frozen=True, slots=True)
class MoveChange(Arrangement):
    way: arrange.Way

    @property
    @override
    def done(self) -> str:
        return f"moved {self.way}"

    @override
    def arrange(
        self, widget: QWidget, other: QWidget | None, p: Palette
    ) -> tuple[AnyPut, ...]:
        return arrange.move(widget, self.way)


@dataclass(frozen=True, slots=True)
class ColumnsChange(Arrangement):
    was: int
    columns: int

    @property
    @override
    def done(self) -> str:
        return f"columns {self.was} → {self.columns}"

    @override
    def arrange(
        self, widget: QWidget, other: QWidget | None, p: Palette
    ) -> tuple[AnyPut, ...]:
        return arrange.set_columns(widget, self.columns)


@dataclass(frozen=True, slots=True)
class BesideChange(Arrangement):
    beside: Target

    @property
    @override
    def other(self) -> Target:
        return self.beside

    @property
    @override
    def done(self) -> str:
        return f"placed beside {self.beside.title}"

    @override
    def arrange(
        self, widget: QWidget, other: QWidget | None, p: Palette
    ) -> tuple[AnyPut, ...]:
        assert other is not None
        return arrange.place_beside(widget, other)


@dataclass(frozen=True, slots=True)
class RoomChange(Arrangement):
    """Into another card or section, `room`, which `called` names."""

    room: Target
    called: str

    @property
    @override
    def other(self) -> Target:
        return self.room

    @property
    @override
    def done(self) -> str:
        return f"moved to {self.called}"

    @override
    def arrange(
        self, widget: QWidget, other: QWidget | None, p: Palette
    ) -> tuple[AnyPut, ...]:
        assert other is not None
        return arrange.move_to(widget, other)


@dataclass(frozen=True, slots=True)
class HideChange(Arrangement):
    hidden: bool

    @property
    @override
    def done(self) -> str:
        return "hidden" if self.hidden else "shown again"

    @override
    def arrange(
        self, widget: QWidget, other: QWidget | None, p: Palette
    ) -> tuple[AnyPut, ...]:
        return arrange.set_hidden(widget, self.hidden)


@dataclass(frozen=True, slots=True)
class AddBoxChange(Arrangement):
    """A placeholder on one side of its thing, known by its `number`."""

    number: int
    side: arrange.Side
    size: Size
    called: str = "box"

    @property
    @override
    def done(self) -> str:
        return f"{self.size} {self.called} added {_SIDES[self.side]}"

    @override
    def arrange(
        self, widget: QWidget, other: QWidget | None, p: Palette
    ) -> tuple[AnyPut, ...]:
        return arrange.add_box(widget, self.side, Box(self.number, self.size, p))


_SIDES: dict[arrange.Side, str] = {
    "above": "above",
    "below": "below",
    "left": "to the left",
    "right": "to the right",
}


@dataclass(frozen=True, slots=True)
class SizeChange(Restated[int]):
    dimension: Dimension

    @property
    @override
    def what(self) -> str:
        return self.dimension

    @property
    @override
    def done(self) -> str:
        return f"{self.dimension} {self.was} → {self.now} px"

    @override
    def arrange(
        self, widget: QWidget, other: QWidget | None, p: Palette
    ) -> tuple[AnyPut, ...]:
        assert isinstance(widget, Box)
        return (put_size(widget, self.dimension, self.now),)


@dataclass(frozen=True, slots=True)
class LabelChange(Restated[str]):
    @property
    @override
    def what(self) -> str:
        return "label"

    @property
    @override
    def done(self) -> str:
        return f"label “{self.was}” → “{self.now}”"

    @override
    def arrange(
        self, widget: QWidget, other: QWidget | None, p: Palette
    ) -> tuple[AnyPut, ...]:
        assert isinstance(widget, Box)
        return (put_label(widget, self.now),)
