"""What the panel's "Add a box" tab asks for: a placeholder beside the selected
thing, and another size or label for a selected one."""

from __future__ import annotations

from collections.abc import Callable
from itertools import count
from typing import Protocol

from PySide6.QtWidgets import QWidget

from .arrange import Side
from .arrangements import AddBoxChange, LabelChange, SizeChange
from .box import STEPS, Box, Dimension, Size
from .change_list import Arrangement, ChangeList, Restated, Target
from .panel import TweakerPanel


class Holder(Protocol):
    """Who has the selected thing and the changes to it."""

    @property
    def selected(self) -> QWidget | None: ...

    @property
    def changes(self) -> ChangeList: ...

    def look_again(self) -> None: ...

    def select(self, widget: QWidget | None) -> None: ...

    def arrange(self, make: Callable[[Target], Arrangement]) -> str | None: ...

    def restate[T](self, make: Callable[[Target], Restated[T]]) -> None:
        """Add the change `make` gives for the selected thing, or have it stand
        for the last one if that was of the same."""
        ...


class Boxer:
    def __init__(self, panel: TweakerPanel, holder: Holder) -> None:
        self._panel, self._holder = panel, holder
        self._side: Side = "right"
        self._size: Size = "field"
        #: Why the last box asked for could not be added.
        self._said = ""
        self._numbers = count(1)
        for side, button in panel.sides.items():
            button.clicked.connect(self._side_chooser(side))
        for size, button in panel.box_sizes.items():
            button.clicked.connect(self._size_chooser(size))
        panel.add_box.clicked.connect(self._add)
        for dimension, (less, _, more) in panel.dimensions.items():
            less.clicked.connect(self._sizer(dimension, -STEPS[dimension]))
            more.clicked.connect(self._sizer(dimension, STEPS[dimension]))
        panel.box_label.textEdited.connect(self._label)

    def forget(self) -> None:
        """Say nothing of what was asked for."""
        self._said = ""

    def show(self) -> None:
        self._panel.show_boxing(self._side, self._size, self._said)

    def _side_chooser(self, side: Side) -> Callable[[], None]:
        def choose() -> None:
            self._side = side
            self.show()

        return choose

    def _size_chooser(self, size: Size) -> Callable[[], None]:
        def choose() -> None:
            self._size = size
            self.show()

        return choose

    def _add(self) -> None:
        number, side, size = next(self._numbers), self._side, self._size
        said = self._holder.arrange(
            lambda target: AddBoxChange(target, number, side, size)
        )
        if (box := self._holder.changes.box(number)) is not None:
            self._holder.select(box)
        self._said = said or ""
        self.show()

    def _selected(self) -> Box | None:
        self._holder.look_again()
        selected = self._holder.selected
        return selected if isinstance(selected, Box) else None

    def _sizer(self, dimension: Dimension, by: int) -> Callable[[], None]:
        def resize() -> None:
            if (box := self._selected()) is None:
                return
            shape = box.shape
            was = shape.width if dimension == "width" else shape.height
            self._holder.restate(
                lambda target: SizeChange(target, was, was + by, dimension)
            )

        return resize

    def _label(self, words: str) -> None:
        if (box := self._selected()) is not None:
            was = box.words
            self._holder.restate(lambda target: LabelChange(target, was, words))
