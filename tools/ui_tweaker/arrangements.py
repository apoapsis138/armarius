"""The changes to where one thing is on its screen, or whether it shows.

Pattern: Command, as in `change_list`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import override

from PySide6.QtWidgets import QWidget

from . import arrange
from .change_list import Arrangement, Target
from .puts import AnyPut


@dataclass(frozen=True, slots=True)
class MoveChange(Arrangement):
    way: arrange.Way

    @property
    @override
    def done(self) -> str:
        return f"moved {self.way}"

    @override
    def arrange(self, widget: QWidget, other: QWidget | None) -> tuple[AnyPut, ...]:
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
    def arrange(self, widget: QWidget, other: QWidget | None) -> tuple[AnyPut, ...]:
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
    def arrange(self, widget: QWidget, other: QWidget | None) -> tuple[AnyPut, ...]:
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
    def arrange(self, widget: QWidget, other: QWidget | None) -> tuple[AnyPut, ...]:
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
    def arrange(self, widget: QWidget, other: QWidget | None) -> tuple[AnyPut, ...]:
        return arrange.set_hidden(widget, self.hidden)
