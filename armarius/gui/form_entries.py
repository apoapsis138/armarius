"""The field of a question asked in blocks that are each a line, with buttons to
change one in a box of its own, take one away and add one."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from functools import partial

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from ..port import Asked, Block, Given, Question, Ticked
from .cards import edit_button
from .eval_seam import Part
from .form_fields import Said
from .style.pieces import serif, text
from .style.tokens import HINT, VALUE, S
from .themes import Palette

#: Asks part of what the form asks, in a box over it; None if it is cancelled.
type AskPart = Callable[[Part[Ticked]], Ticked | None]


class EntriesField(QWidget):
    def __init__(
        self, question: Question, said: Said, p: Palette, ask: AskPart
    ) -> None:
        super().__init__()
        self.p, self._said, self._ask = p, said, ask
        self._question = question
        self._now: tuple[Ticked, ...] = ()
        self._drawn: list[tuple[str, str, str]] = []
        self._lines: list[QWidget] = []
        self._buttons: dict[str, list[QPushButton]] = {}
        #: The one just added, to be asked about once the form knows it.
        self._new = ""
        #: The one just changed or taken away, where the focus was.
        self._left = ""
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(S)
        self.add = edit_button(question.adds, p, self._add, "add")
        foot = QHBoxLayout()
        foot.addWidget(self.add)
        foot.addStretch(1)
        self._column.addLayout(foot)

    def show_question(self, question: Question) -> None:
        self._question = question
        self._now = tuple(each.answer for each in question.blocks)
        self.add.setEnabled(question.new is not None)
        said = [(each.value, each.name, each.note) for each in question.blocks]
        if said != self._drawn:
            self._drawn = said
            self._draw(question.blocks)
        if self._new and any(each.value == self._new for each in self._now):
            new, self._new = self._new, ""
            QTimer.singleShot(0, self, partial(self._edit, new, adding=True))

    def stops(self) -> list[QWidget]:
        """What Tab goes to in it, in order."""
        return [*(each for two in self._buttons.values() for each in two), self.add]

    def _draw(self, blocks: tuple[Block, ...]) -> None:
        for line in self._lines:
            line.hide()
            line.deleteLater()
        self._lines, self._buttons = [], {}
        for place, block in enumerate(blocks):
            line = QWidget()
            row = QHBoxLayout(line)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(S)
            row.addWidget(text(block.name, self.p["foreground"], serif(VALUE)))
            row.addWidget(text(block.note, self.p["label"], serif(HINT, italic=True)))
            row.addStretch(1)
            edit = edit_button("Edit", self.p, partial(self._edit, block.value), "edit")
            gone = partial(self._delete, block.value)
            self._buttons[block.value] = [
                edit,
                edit_button("Delete", self.p, gone, "delete"),
            ]
            for button in self._buttons[block.value]:
                button.setAutoDefault(False)
                button.setAccessibleName(f"{button.text().strip()}: {block.name}")
                row.addWidget(button)
            self._lines.append(line)
            self._column.insertWidget(place, line)
            line.show()  # else a layout shows it only at the next event
        if self._left:
            self._buttons.get(self._left, [self.add])[0].setFocus()
            self._left = ""

    def _add(self) -> None:
        new = self._question.new
        if new is not None and all(each.value != new.value for each in self._now):
            self._new = new.value
            self._change((*self._now, new), new.value)

    def _edit(self, value: str, *, adding: bool = False) -> None:
        block = self._block(self._question)(value)
        if block is None:
            return
        key = self._question.key

        def told(given: Given) -> Ticked:
            said = ((k, given.get(k, was)) for k, was in block.answer.answers)
            return Ticked(value=value, answers=tuple(said))

        def changed(one: Ticked) -> tuple[Ticked, ...]:
            return tuple(one if each.value == value else each for each in self._now)

        def narrow(asked: Asked) -> Asked:
            own = next((each for each in asked.questions if each.key == key), None)
            found = self._block(own)(value) if own else None
            return replace(
                Asked(questions=found.questions if found else ()), problem=asked.problem
            )

        picked = self._ask(
            Part(
                title=self._question.opens if adding else block.name,
                now=Asked(questions=block.questions),
                narrow=narrow,
                spread=lambda given: {key: changed(told(given))},
                build=told,
            )
        )
        if picked is not None:
            self._change(changed(picked), value)
        elif adding:
            self._delete(value)

    @staticmethod
    def _block(question: Question) -> Callable[[str], Block | None]:
        return {each.value: each for each in question.blocks}.get

    def _delete(self, value: str) -> None:
        self._change(tuple(each for each in self._now if each.value != value), value)

    def _change(self, now: tuple[Ticked, ...], left: str) -> None:
        self._now, self._left = now, left
        self._said(now)
