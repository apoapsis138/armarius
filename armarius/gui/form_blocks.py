"""The field of a question asked in blocks: the same few fields once more for
each thing there is, such as each aura of a Place, with buttons to add one, take
one away and move one.

Pattern: Composite. A block holds fields of any kind, and one of them may be a
field of blocks again; a change in one is told as the whole answer of the
outermost.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from functools import partial

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..port import Answer, Block, Question, Ticked
from .cards import edit_button
from .date_field import DateField
from .form_entries import AskPart, EntriesField
from .form_fields import FIELDS, Field, Said
from .quick_toggles import switch_field
from .style.pieces import Card, serif, text
from .style.tab_order import into_view
from .style.tokens import LABEL, VALUE, L, S
from .themes import Palette
from .ticks_field import ticks_field

#: How wide a number in a block is, in pixels.
_NUMBER_WIDTH = 48


def field_for(question: Question, said: Said, p: Palette, ask: AskPart) -> Field:
    """What draws a question picked from no long list."""
    if question.quick:
        return switch_field(question, said, p)
    if question.kind == "blocks" and question.opens:
        lines = EntriesField(question, said, p, ask)
        return Field(lines, lines.show_question)
    if question.kind == "blocks":
        field = BlocksField(question, said, p)
        return Field(field, field.show_question)
    if question.kind == "ticks":
        return ticks_field(question, said, p)
    if question.kind == "date":
        day = DateField(said, p)
        return Field(day, day.show_question)
    return FIELDS[question.kind](question, said)


class BlocksField(QWidget):
    """Each block keeps its fields while it is there, and so the focus in them.
    One `within` a block of another has its label over it, and its own blocks
    are lines and not cards."""

    def __init__(
        self, question: Question, said: Said, p: Palette, within: str = ""
    ) -> None:
        super().__init__()
        self.p, self.within, self._said = p, within, said
        self._now: tuple[Ticked, ...] = ()
        self._new: Ticked | None = None
        self.blocks: dict[str, _Block] = {}
        #: Where the focus goes once the next question is shown: a block, and
        #: which of its buttons, or none for its first field.
        self._next: tuple[str, str] | None = None
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(L if within else 0, 0, 0, 0)
        self._column.setSpacing(S)
        self.add = edit_button(question.adds, p, self._add, "add")
        foot = QHBoxLayout()
        foot.addWidget(self.add)
        foot.addStretch(1)
        self._column.addLayout(foot)

    def show_question(self, question: Question) -> None:
        self._now = question.now if isinstance(question.now, tuple) else ()
        self._new = question.new
        self.add.setEnabled(question.new is not None)
        if self.within:
            self.add.setAccessibleName(f"{question.adds}: {self.within}")
        for value in self.blocks.keys() - {each.value for each in question.blocks}:
            gone = self.blocks.pop(value).box
            gone.hide()
            gone.deleteLater()
        last = len(question.blocks) - 1
        for place, block in enumerate(question.blocks):
            drawn = self.blocks.get(block.value)
            if drawn is None:
                drawn = self.blocks[block.value] = _Block(
                    self, block.value, ordered=question.ordered
                )
            if self._column.indexOf(drawn.box) != place:
                self._column.insertWidget(place, drawn.box)
            drawn.show(block)
            drawn.up.setEnabled(place > 0)
            drawn.down.setEnabled(place < last)
            drawn.box.show()  # else a layout shows it only at the next event
        self._come_to_next()

    def stops(self) -> list[QWidget]:
        """What Tab goes to in it, in order."""
        order = [self.blocks[each.value] for each in self._now]
        return [*(stop for block in order for stop in block.stops()), self.add]

    def answer(self, value: str, key: str, answer: Answer) -> None:
        """Take `answer` as what is said of `key` in one of its blocks."""

        def told(each: Ticked) -> Ticked:
            if each.value != value:
                return each
            said = ((k, answer if k == key else was) for k, was in each.answers)
            return replace(each, answers=tuple(said))

        self._change(tuple(told(each) for each in self._now))

    def remove(self, value: str) -> None:
        # A seat's buttons are as the host last answered, so may be pressed twice.
        values = [each.value for each in self._now]
        if value not in values:
            return
        at = values.index(value)
        beside = [*values[at + 1 :], *reversed(values[:at])]
        self._next = (beside[0] if beside else "", "remove")
        self._change(tuple(each for each in self._now if each.value != value))

    def reorder(self, value: str, step: int) -> None:
        order = list(self._now)
        at = next((n for n, each in enumerate(order) if each.value == value), None)
        if at is None or not 0 <= at + step < len(order):
            return
        order.insert(at + step, order.pop(at))
        self._next = (value, "up" if step < 0 else "down")
        self._change(tuple(order))

    def _add(self) -> None:
        if self._new is not None and all(
            each.value != self._new.value for each in self._now
        ):
            self._next = (self._new.value, "")
            self._change((*self._now, self._new))

    def _change(self, now: tuple[Ticked, ...]) -> None:
        self._now = now
        self._said(now)

    def _come_to_next(self) -> None:
        if self._next is None:
            return
        (value, button), self._next = self._next, None
        block = self.blocks.get(value)
        stop = self.add if block is None else block.stop_at(button)
        stop.setFocus(Qt.FocusReason.OtherFocusReason)
        # Once the box has made room for it.
        QTimer.singleShot(0, stop, partial(into_view, stop))


class _Block:
    """One block: its questions on one line with its buttons, but for those
    asked in blocks again, which go under it."""

    def __init__(self, of: BlocksField, value: str, *, ordered: bool) -> None:
        self._of, self._value = of, value
        self._fields: dict[str, Field] = {}
        self._labels: dict[str, QLabel] = {}
        if of.within:
            self.box = QWidget()
            column = QVBoxLayout(self.box)
            column.setContentsMargins(0, 0, 0, 0)
        else:
            card = Card(of.p, pad=S)
            self.box, column = card, card.column
        self._line, self._under = QHBoxLayout(), column
        self._line.setSpacing(S)
        column.addLayout(self._line)
        self.up = _mover("▲ Up", partial(of.reorder, value, -1))
        self.down = _mover("▼ Down", partial(of.reorder, value, 1))
        remove = partial(of.remove, value)
        self.remove = edit_button("Remove", of.p, remove, "delete")
        moves = [self.up, self.down] if ordered else []
        self._buttons = [*moves, self.remove]
        for each in {self.up, self.down} - set(moves):
            each.setParent(self.box)
            each.hide()

    def show(self, block: Block) -> None:
        keys = [each.key for each in block.questions]
        within = self._of.within
        name = f"{within}, {block.name}" if within else block.name
        for button in self._buttons:
            words = button.text().split()[-1]
            button.setAccessibleName(f"{words}: {name}")
        if keys != [*self._fields]:
            self._lay(block.questions, name)
        for question in block.questions:
            field = self._fields[question.key]
            if isinstance(field.widget, BlocksField):
                field.widget.within = name
            field.show(question)
            if isinstance(field.widget, QComboBox) and not within:
                _keep_narrow(field.widget, question)
            field.widget.setAccessibleName(f"{name}: {question.label}")

    def stop_at(self, button: str) -> QWidget:
        """The button of that name, or its other way at an end; else its first
        field."""
        ways = {"remove": self.remove, "up": self.up, "down": self.down}
        if button not in ways:
            return next(iter(self._fields.values())).widget
        if not ways[button].isEnabled():
            return self.up if button == "down" else self.down
        return ways[button]

    def stops(self) -> list[QWidget]:
        widgets = [each.widget for each in self._fields.values()]
        under = [each for each in widgets if isinstance(each, BlocksField)]
        line = [each for each in widgets if not isinstance(each, BlocksField)]
        inner = [stop for each in under for stop in each.stops()]
        return [*line, *self._buttons, *inner]

    def _lay(self, questions: tuple[Question, ...], name: str) -> None:
        """Put a field for each of `questions` in order, those asked before
        keeping theirs."""
        while self._line.takeAt(0) is not None:
            pass
        before, self._fields = self._fields, {}
        for question in questions:
            field = before.pop(question.key, None) or self._made(question, name)
            self._fields[question.key] = field
            if question.kind == "blocks":
                continue
            if label := self._labels.get(question.key):
                self._line.addWidget(label)
            # A line of its own has room for the names of days.
            wide = bool(self._of.within) and question.kind == "pick"
            self._line.addWidget(field.widget, int(wide))
            field.widget.show()  # else a layout shows it only at the next event
        for gone in before.values():
            gone.widget.hide()
            gone.widget.deleteLater()
        if not self._of.within:
            self._line.addStretch(1)
        for button in self._buttons:
            self._line.addWidget(button)

    def _made(self, question: Question, name: str) -> Field:
        p, key = self._of.p, question.key
        if question.kind == "blocks":
            said = partial(self._of.answer, self._value, key)
            inner = BlocksField(question, said, p, within=name)
            heading = text(question.label, p["heading"], serif(LABEL, caps=True))
            self._under.addWidget(heading)
            self._under.addWidget(inner)
            return Field(inner, inner.show_question)
        field = FIELDS[question.kind](question, partial(self._said, question))
        if isinstance(field.widget, QCheckBox):
            field.widget.setText(question.label)
            field.widget.setFont(serif(VALUE))
            field.widget.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        elif question.kind == "number":
            field.widget.setFixedWidth(_NUMBER_WIDTH)
        if not self._of.within and question.kind != "yes_no" and not question.fills:
            label = text(question.label, p["label"], serif(LABEL))
            label.setBuddy(field.widget)
            self._labels[key] = label
        return field

    def _said(self, question: Question, answer: Answer) -> None:
        if not question.fills:
            self._of.answer(self._value, question.key, answer)
        elif answer:
            self._of.answer(self._value, question.fills, int(str(answer)))


def _keep_narrow(pick: QComboBox, question: Question) -> None:
    """Have `pick` leave room on its line for the rest: it is as wide as what it
    can say while closed, and its list as wide as what it offers."""
    said = [question.example] if question.fills else [c.label for c in question.choices]
    pick.setSizeAdjustPolicy(
        QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
    )
    # Qt counts in the width of an X, wider than most letters.
    pick.setMinimumContentsLength(max(map(len, said), default=0) * 4 // 5)
    listed = pick.view()
    assert listed is not None
    listed.setMinimumWidth(listed.sizeHintForColumn(0) + 2 * L)


def _mover(words: str, on_click: Callable[[], None]) -> QPushButton:
    button = QPushButton(words)
    button.setObjectName("edit")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(lambda _checked=False: on_click())
    return button
