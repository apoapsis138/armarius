"""What is asked of each thing ticked in a long list: a heading, and under it a
tick box for each, by its name."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from functools import partial

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QCheckBox, QVBoxLayout, QWidget

from ..port import Question
from .places import at
from .style.pieces import serif, text
from .style.tokens import VALUE, XS
from .themes import Palette


class AlsoAskedField(QWidget):
    """It hides while nothing is asked. `answered` is told whose box was ticked
    or cleared, by its value."""

    def __init__(self, p: Palette, answered: Callable[[str, bool], None]) -> None:
        super().__init__()
        self._answered = answered
        self.boxes: dict[str, QCheckBox] = {}
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(0, XS, 0, XS)
        self._column.setSpacing(XS)
        self._heading = text("", p["heading"], serif(VALUE, bold=True))
        self._column.addWidget(self._heading)
        self.hide()

    def show_question(self, question: Question, after: QWidget) -> None:
        """Have a box for each one ticked, in the order they were, which Tab
        reaches from `after`. One still asked keeps its box, and so the focus
        in it."""
        also, ticked = question.also, question.now
        names: Mapping[str, str] = also.names if also else {}
        for value in [each for each in self.boxes if each not in names]:
            box = self.boxes.pop(value)
            box.hide()
            box.deleteLater()
        self.setVisible(also is not None)
        if also is None or not isinstance(ticked, tuple):
            return
        self._heading.setText(also.heading)
        for place, each in enumerate(ticked, start=1):
            box = self.boxes.get(each.value) or self._box(each.value, also.names)
            self._column.insertWidget(place, box)
            box.show()  # else a layout shows it only at the next event
            with QSignalBlocker(box):
                box.setChecked(each.says(also.key))
            QWidget.setTabOrder(after, box)
            after = box

    def _box(self, value: str, names: Mapping[str, str]) -> QCheckBox:
        # An & in a name would underline the letter after it.
        box = at(QCheckBox(names[value].replace("&", "&&")), "also", value)
        box.setFont(serif(VALUE))
        box.setAccessibleDescription(self._heading.text())
        box.toggled.connect(partial(self._answered, value))
        self.boxes[value] = box
        return box
