"""The field each kind of a form's question is answered in, in the pop-up box
of a change (`form_window.py`).

Pattern: Strategy. A plain dict (`FIELDS`) gives each kind of question what
draws it, and a kind the box doesn't draw this way isn't in it.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from PySide6.QtCore import QRegularExpression, QSignalBlocker, QSize, Qt
from PySide6.QtGui import QFont, QKeyEvent, QRegularExpressionValidator, QResizeEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..markup import escape
from ..port import Answer, AnswerKind, Passage, Question
from .choices import NarrowingPick
from .markup_html import marked, to_html
from .style.ornaments import FleuronRule
from .style.pieces import heading, heading_ink, serif, set_ink, text
from .style.tokens import HEADING, HINT, LABEL, VALUE, XS, M, S
from .themes import Palette

_NONE_PICKED = "(choose one)"
#: How high a box for words of any length is, in pixels.
_LONG_TEXT = 120
_SHORT_TEXT_WIDTH = 96
#: How high what a long list's answers would do is, in pixels.
_SUMMARY = 111


class Rows(QScrollArea):
    """A form's rows (and any passages below them), as high as they are
    together until told to be less high, when they scroll."""

    def __init__(
        self,
        grid: QGridLayout,
        below: QWidget | None = None,
        *,
        gap: int = M,
    ) -> None:
        super().__init__()
        self._body = QWidget()
        self._column = QVBoxLayout(self._body)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(gap)
        grid.setContentsMargins(0, 0, 0, 0)
        self._column.addLayout(grid)
        if below is not None:
            self._column.addWidget(below)
        self.setWidgetResizable(True)
        self.setWidget(self._body)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # Tab goes to the fields
        self._high = 0

    def fit(self, width: int, less: int = 0) -> None:
        """Be as high as the rows are at `width`, or that much `less`."""
        beside = S if less else 0  # clear of the bar
        self._column.setContentsMargins(0, 0, beside, 0)
        if less:
            width -= self.verticalScrollBar().sizeHint().width()
        self._high = max(0, self._high_at(width) - less)
        self.updateGeometry()

    def _high_at(self, width: int) -> int:
        body = self._body
        wraps = body.hasHeightForWidth()
        return body.heightForWidth(width) if wraps else body.sizeHint().height()

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Rows that all fit put the bar away. Beside it a note may wrap, and
        then Qt would keep the bar for the line that added."""
        policy = Qt.ScrollBarPolicy
        if self.height() >= self._high_at(self.width()):
            self.setVerticalScrollBarPolicy(policy.ScrollBarAlwaysOff)
        super().resizeEvent(event)
        self.setVerticalScrollBarPolicy(policy.ScrollBarAsNeeded)

    def sizeHint(self) -> QSize:
        return QSize(super().sizeHint().width(), self._high)

    def minimumSizeHint(self) -> QSize:
        wide = self._body.minimumSizeHint().width()
        return QSize(wide, min(self._high, _LONG_TEXT))


@dataclass(frozen=True, slots=True)
class Field:
    widget: QWidget
    show: Callable[[Question], None]


#: Told of an answer the person gave.
Said = Callable[[Answer], None]


def _text_field(question: Question, said: Said) -> Field:
    line = QLineEdit()
    line.textEdited.connect(said)

    def show(now: Question) -> None:
        line.setPlaceholderText(now.example)
        if line.text() != now.now:
            line.setText(str(now.now))

    return Field(line, show)


class _ShortLine(QLineEdit):
    def keyPressEvent(self, event: QKeyEvent) -> None:
        super().keyPressEvent(event)
        # An empty line may stand for an answer, which Qt sees nothing to clear in.
        if not self.text() and event.key() in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            self.textEdited.emit("")


def _short_text_field(question: Question, said: Said) -> Field:
    line, asked, emitted = _ShortLine(), question, question.now
    line.setFixedWidth(_SHORT_TEXT_WIDTH)

    def edited(words: str) -> None:
        nonlocal emitted
        if (answer := asked.reads(words)) != emitted:
            emitted = answer
            said(answer)

    line.textEdited.connect(edited)

    def show(now: Question) -> None:
        nonlocal asked, emitted
        asked, emitted = now, now.now
        line.setPlaceholderText(now.example)
        # What is typed stays as it was typed while it gives that answer.
        if now.reads(line.text()) != now.now:
            line.setText(str(now.now) if now.shown is None else now.shown)

    return Field(line, show)


def _long_text_field(question: Question, said: Said) -> Field:
    box = QPlainTextEdit()
    if question.key == "wizard_sigil":
        box.setFont(serif(VALUE))
    box.setFixedHeight(_LONG_TEXT)
    box.setTabChangesFocus(True)

    #: What the box was last given to show, and how the box holds it, as it
    #: writes line ends its own way. Its plain text makes every space alike.
    given = shown = ""

    def words() -> str:
        if box.document().toRawText() == shown:
            return given
        return box.toPlainText().rstrip()

    def edited() -> None:
        said(words())

    box.textChanged.connect(edited)

    def show(now: Question) -> None:
        nonlocal given, shown
        box.setPlaceholderText(now.example)
        if words() != str(now.now):
            given = str(now.now)
            with QSignalBlocker(box):
                box.setPlainText(given)
            shown = box.document().toRawText()

    return Field(box, show)


def _number_field(question: Question, said: Said) -> Field:
    line = QLineEdit()
    digits = QRegularExpression(r"-?\d{0,6}")
    line.setValidator(QRegularExpressionValidator(digits, line))

    def number() -> int:
        """What the line says; nothing, or a sign alone, is zero."""
        words = line.text()
        return int(words) if words.strip("-") else 0

    def edited(_words: str) -> None:
        said(number())

    line.textEdited.connect(edited)

    def show(now: Question) -> None:
        # An empty box shows its 0, unless it was just cleared to type in.
        emptied = not line.text() and not line.hasFocus()
        if number() != now.now or emptied:
            line.setText(str(now.now))

    return Field(line, show)


def _yes_no_field(question: Question, said: Said) -> Field:
    tick = QCheckBox()
    tick.toggled.connect(said)

    def show(now: Question) -> None:
        with QSignalBlocker(tick):
            tick.setChecked(bool(now.now))

    return Field(tick, show)


def _pick_field(question: Question, said: Said) -> Field:
    combo = NarrowingPick()
    drawn: list[tuple[str, str]] = []

    def chosen(_index: int) -> None:
        said(str(combo.currentData() or ""))

    combo.currentIndexChanged.connect(chosen)

    def show(now: Question) -> None:
        items = [(choice.label, choice.value) for choice in now.choices]
        if now.now == "":
            items.insert(0, (now.example or _NONE_PICKED, ""))
        with QSignalBlocker(combo):
            if items != drawn:
                combo.clear()
                for label, value in items:
                    combo.addItem(label, value)
                drawn[:] = items
            combo.setCurrentIndex(combo.findData(now.now))

    return Field(combo, show)


FIELDS: dict[AnswerKind, Callable[[Question, Said], Field]] = {
    "text": _text_field,
    "short_text": _short_text_field,
    "long_text": _long_text_field,
    "number": _number_field,
    "yes_no": _yes_no_field,
    "pick": _pick_field,
}


@dataclass(frozen=True, slots=True)
class FormRow:
    label: QLabel
    field: Field
    note: QLabel
    #: What the answer to a short text comes to.
    beside: QLabel | None
    #: The field with what is beside it, or the field alone.
    cell: QWidget
    #: What it is asked of, shown only in a table (`form_table.py`).
    of: QLabel

    def widgets(self) -> tuple[QWidget, ...]:
        return self.label, self.cell, self.note, self.of

    def say(self, question: Question) -> None:
        """Say what goes with the field, once it is placed: a note shown
        before then would open as a window of its own."""
        self.note.setText(question.note)
        self.note.setVisible(bool(question.note))
        if self.beside:
            self.beside.setText(question.beside)


def make_row(question: Question, field: Field, p: Palette) -> FormRow:
    """Wrap `field` with its label, note, and optional beside-text for one row."""
    label = text("", p["label"], serif(LABEL))
    label.setBuddy(field.widget)
    # An underlined letter isn't kerned, so a label draws a little wider
    # than Qt measures it.
    label.setContentsMargins(0, 0, XS, 0)
    if question.kind == "long_text":  # beside its first line
        label.setAlignment(Qt.AlignmentFlag.AlignTop)
        label.setContentsMargins(0, S, XS, 0)
    note = text("", p["label"], serif(HINT, italic=True), wrap=True)
    note.setTextFormat(Qt.TextFormat.PlainText)
    beside, cell = None, field.widget
    if question.kind in {"short_text", "date"}:
        cell = QWidget()
        beside = text("", p["label"], serif(HINT, italic=True))
        across = QHBoxLayout(cell)
        across.setContentsMargins(0, 0, 0, 0)
        across.setSpacing(M)
        across.addWidget(field.widget)
        across.addWidget(beside, 1)
    elif question.kind == "blocks":  # under its label, and what to know first
        label.setFont(heading(HEADING, p, caps=True))
        set_ink(label, heading_ink(p))
        label.setContentsMargins(0, S, XS, 0)
        cell = QWidget()
        column = QVBoxLayout(cell)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        for each in (FleuronRule(p), note, field.widget):
            column.addWidget(each)
    of = text(question.of.replace("&", "&&"), p["label"], serif(LABEL))
    of.setBuddy(field.widget)
    if question.of:  # its headings are each over several fields
        field.widget.setAccessibleName(question.named)
    return FormRow(label, field, note, beside, cell, of)


def mnemonic_labels(labels: list[str]) -> list[str]:
    """Each label with its shortcut letter marked (&): the first letter of it
    no label before has taken, or none when every letter is taken."""
    taken: set[str] = set()
    marked_labels: list[str] = []
    for label in labels:
        free = next(
            (
                at
                for at, letter in enumerate(label)
                if letter.isalpha() and letter.lower() not in taken
            ),
            None,
        )
        words = label.replace("&", "&&")
        if free is not None:
            taken.add(label[free].lower())
            at = free + label[:free].count("&")
            words = words[:at] + "&" + words[at:]
        marked_labels.append(words)
    return marked_labels


def _part(passage: Passage, p: Palette) -> str:
    """A passage as HTML under its title. If the title starts with the mark of
    advice, all of it is in that colour, each line in line with the title's
    words."""
    title = passage.title.removeprefix("☞ ")
    if passage.figure:
        lines = (f"[i $label]{marked(each)}[/]" for each in passage.lines)
        return _block("\n".join((f"[b $heading]{escape(title)}[/]", *lines)), p)
    opening = f"[b]{escape(title)}[/]{escape(passage.lead)}"
    words = "\n".join((opening, *map(marked, passage.lines)))
    if title == passage.title:
        return _block(words, p)
    cells = (f"[$text-warning]{each}[/]" for each in ("[b]☞[/]\xa0", words))
    row = "".join(f"<td>{to_html(each, p)}</td>" for each in cells)
    return f'<table cellspacing="0" cellpadding="0"><tr>{row}</tr></table>'


def _block(words: str, p: Palette) -> str:
    """Markup as a paragraph of HTML, with no margin so that it sits as a line
    does."""
    return f'<p style="margin:0">{to_html(words, p)}</p>'


def form_said_html(words: str, passages: tuple[Passage, ...], p: Palette) -> str:
    """What a form says as HTML: its own markup, then each passage, a blank line
    between them."""
    if not passages:
        return to_html(words, p)
    blocks = [_block(words, p)] if words else []
    blocks += [_part(each, p) for each in passages]
    return _block("\xa0", p).join(blocks)


def button_bar(
    confirm_label: str,
    cancel_label: str,
    *,
    confirming: bool,
    on_aside: Callable[[], None],
    on_cancel: Callable[[], None],
    on_confirm: Callable[[], None],
) -> tuple[QHBoxLayout, QPushButton, QPushButton, QPushButton]:
    aside = QPushButton("")
    aside.setAutoDefault(False)
    aside.clicked.connect(on_aside)
    aside.hide()
    cancel = QPushButton(cancel_label)
    cancel.clicked.connect(on_cancel)
    confirm = QPushButton(confirm_label)
    # A yes or no may undo work, so a stray Enter answers no.
    (cancel if confirming else confirm).setDefault(True)
    confirm.clicked.connect(on_confirm)
    bar = QHBoxLayout()
    bar.addWidget(aside)
    bar.addStretch(1)
    bar.addWidget(cancel)
    bar.addWidget(confirm)
    return bar, aside, cancel, confirm


def clear_stale_rows(
    grid: QGridLayout, rows: dict[str, FormRow], keep: list[str]
) -> None:
    for key in [key for key in rows if key not in keep]:
        for widget in rows.pop(key).widgets():
            grid.removeWidget(widget)
            widget.hide()
            widget.deleteLater()


def wire_tab_order(
    rows: dict[str, FormRow],
    keys: list[str],
    tail: Sequence[QWidget],
    before: list[QWidget],
) -> list[QWidget]:
    """Order Tab through the visible row fields and then the footer buttons,
    unless that is the order it had `before`; the order."""
    order = [stop for key in keys for stop in _stops(rows[key].field.widget)]
    order += tail
    if order != before:
        for first, then in itertools.pairwise(order):
            QWidget.setTabOrder(first, then)
    return order


@runtime_checkable
class _ManyStops(Protocol):
    def stops(self) -> list[QWidget]: ...


@runtime_checkable
class _Settles(Protocol):
    def settle(self) -> bool: ...


def settle(widget: QWidget) -> bool:
    """End any search still open in a field, or in a field inside it. False if
    what was typed is no choice."""
    searched = [widget] if isinstance(widget, _Settles) else _stops(widget)
    return all(each.settle() for each in searched if isinstance(each, _Settles))


def _stops(widget: QWidget) -> list[QWidget]:
    return widget.stops() if isinstance(widget, _ManyStops) else [widget]


class Foot(QScrollArea):
    """What a long list's answers would do, at one height, scrolling past it."""

    def __init__(self, says: QLabel) -> None:
        super().__init__()
        inside = QWidget()
        self._column = QVBoxLayout(inside)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.addWidget(says, 1)
        self.setWidgetResizable(True)
        self.setWidget(inside)
        self.setFixedHeight(_SUMMARY)

    def put_over(self, widget: QWidget) -> None:
        self._column.insertWidget(0, widget)


def make_words(
    column: QVBoxLayout,
    grid: QGridLayout,
    face: QFont,
    p: Palette,
    *,
    listing: bool,
    confirming: bool,
) -> tuple[QLabel, QLabel, QWidget, Rows | None]:
    """Build and attach the form's rows container, summary label, and error
    label to `column`."""
    if listing:
        face = serif(VALUE, symbols=True)
    says = text("", p["foreground"], face, wrap=True)
    says.setTextFormat(Qt.TextFormat.RichText)
    error = text("", p["text-error"], serif(VALUE, italic=True), wrap=True)
    error.setTextFormat(Qt.TextFormat.PlainText)
    if listing:
        scrolls: Rows | None = None
        column.addLayout(grid, 1)
        column.addSpacing(M)
        says.setAlignment(Qt.AlignmentFlag.AlignTop)
        foot: QWidget = Foot(says)
        column.addWidget(foot)
    else:
        foot = says
        scrolls = Rows(grid, says, gap=0 if confirming else M)
        column.addWidget(scrolls, 1)
    column.addWidget(error)
    error.hide()
    return says, error, foot, scrolls
