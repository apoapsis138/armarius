"""What the panel's Arrange tab asks for: one change at a time to where the
selected thing is, or first a click on where it is to go."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QWidget

from . import arrange
from .address import headline
from .arrangements import (
    BesideChange,
    ColumnsChange,
    HideChange,
    MoveChange,
    RoomChange,
)
from .box import Box
from .change_list import Arrangement, ChangeList, Target
from .outline import Outline, outlined
from .panel import Choosing, TweakerPanel

_GONE = "Can't put it there: that has gone from the screen."
_NO_ROOM = "Can't move it there: that is not in a card or section."


class Holder(Protocol):
    """Who has the selected thing and the changes to it."""

    @property
    def selected(self) -> QWidget | None: ...

    def look_again(self) -> None:
        """Find the selected thing again, or let it go, if the app has drawn
        its screen anew."""
        ...

    def arrange(self, make: Callable[[Target], Arrangement]) -> str | None:
        """Add the change `make` gives for the selected thing, or say why the
        screen can't take it."""
        ...

    def as_built(self, widget: QWidget) -> Target | None:
        """`widget`, named by where the app put it, unless it has gone."""
        ...

    @property
    def changes(self) -> ChangeList: ...


class Arranger:
    def __init__(self, panel: TweakerPanel, holder: Holder) -> None:
        self._panel, self._holder = panel, holder
        #: What a click in the app is waited for, if it is.
        self.choosing: Choosing | None = None
        #: Why the last thing asked for could not be done.
        self.said = ""
        self._room: Outline | None = None
        for way, button in panel.arrows.items():
            button.clicked.connect(self._mover(way))
        panel.fewer.clicked.connect(lambda: self._columns(-1))
        panel.more.clicked.connect(lambda: self._columns(1))
        panel.beside.clicked.connect(lambda: self._choose("beside"))
        panel.move_to.clicked.connect(lambda: self._choose("room"))
        panel.cancel.clicked.connect(self._cancel)
        panel.hide_it.clicked.connect(self._hide)

    def forget(self) -> None:
        """Wait for no click, and say nothing of what was asked for."""
        self.choosing, self.said = None, ""
        self._room = outlined(self._room, None)

    def show(self) -> None:
        self._panel.show_arranging(self.choosing, self.said)

    def _do(self, make: Callable[[Target], Arrangement]) -> None:
        self.said = self._holder.arrange(make) or ""
        self.show()

    def _refuse(self, why: str) -> None:
        self.said = why
        self.show()

    def _mover(self, way: arrange.Way) -> Callable[[], None]:
        return lambda: self._do(lambda target: MoveChange(target, way))

    def _selected(self) -> QWidget | None:
        self._holder.look_again()
        return self._holder.selected

    def _columns(self, more: int) -> None:
        widget = self._selected()
        if widget is not None and (now := arrange.columns_of(widget)) is not None:
            self._do(lambda target: ColumnsChange(target, now, now + more))

    def _hide(self) -> None:
        if (widget := self._selected()) is not None:
            hidden = not self._holder.changes.hides(widget)
            self._do(lambda target: HideChange(target, hidden))

    def _choose(self, what: Choosing) -> None:
        self.forget()
        self.choosing = what
        self.show()

    def _cancel(self) -> None:
        self.forget()
        self.show()

    def watch(self, widget: QWidget, event: QEvent) -> None:
        """Frame the card or section a click would choose, as the pointer comes
        onto `widget` or leaves it."""
        # Leaving a thing for what holds it, the pointer enters nothing.
        came, left = (
            event.type() == QEvent.Type.Enter,
            event.type() == QEvent.Type.Leave,
        )
        if self.choosing == "room" and (came or left):
            pointed = widget if came else widget.parentWidget()
            self._room = outlined(self._room, arrange.room_of(pointed), dashed=True)

    def click(self, clicked: QWidget) -> None:
        """Put the selected thing where `clicked` says."""
        widget, choosing = self._selected(), self.choosing
        at: QWidget | None = clicked
        if isinstance(clicked, Box):
            # Looking for the selected thing may have made it anew.
            at = self._holder.changes.box(clicked.number)
        self.forget()
        if widget is None:
            return
        if at is None:
            self._refuse(_GONE)
            return
        if choosing == "beside":
            beside = self._holder.as_built(arrange.beside_of(widget, at))
            if beside is None:
                self._refuse(_GONE)
            else:
                self._do(lambda target: BesideChange(target, beside))
        elif (found := arrange.room_of(at)) is None:
            self._refuse(_NO_ROOM)
        else:
            called = f"“{words}”" if (words := headline(found).strip()) else "a card"
            room = self._holder.as_built(found)
            if room is None:
                self._refuse(_GONE)
            else:
                self._do(lambda target: RoomChange(target, room, called))
