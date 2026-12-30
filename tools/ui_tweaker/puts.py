"""Giving one built widget another text style, colour, gap or words, and
putting back what it had."""

from __future__ import annotations

import html
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from itertools import count

import shiboken6
from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QTextCharFormat, QTextDocument, QTextFormat
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QBoxLayout,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPlainTextEdit,
    QTextEdit,
    QWidget,
)

from armarius.gui.plain_text import plain_tooltip
from armarius.gui.style.titles import EndLine
from armarius.gui.style.typography import own_sheet
from armarius.gui.widgets.layouts import FlowLayout

from .address import Built, built, is_rich, text_of
from .describe import drawn_as_one_piece, spaced_by

#: The property a widget's own rules are given by. Each widget's is a number of
#: its own, so the rules reach nothing it holds.
_MARK = "tweaked"
_marks = count(1)
_STYLED = (
    QAbstractButton,
    QAbstractSpinBox,
    QComboBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QTextEdit,
)
_SPACED = (QBoxLayout, QFormLayout, QGridLayout, FlowLayout)


@dataclass(frozen=True, slots=True)
class Put[T]:
    """One value put on one thing, and the one it had before."""

    thing: QObject
    what: str
    before: T
    after: T
    read: Callable[[], T]
    write: Callable[[T], None]

    def stands(self) -> bool:
        """Whether the thing is as it was put: the app may have deleted it or
        given it a value of its own since."""
        return shiboken6.isValid(self.thing) and self.read() == self.after

    def back(self) -> None:
        self.write(self.before)


def _put[T](
    thing: QObject,
    what: str,
    after: T,
    read: Callable[[], T],
    write: Callable[[T], None],
) -> Put[T]:
    before = read()
    write(after)
    return Put(thing, what, before, after, read, write)


def _formats(label: QLabel) -> Iterator[QTextCharFormat]:
    """How each run of a rich label's words is drawn."""
    document = QTextDocument()
    document.setHtml(label.text())
    block = document.begin()
    while block.isValid():
        pieces = block.begin()
        while not pieces.atEnd():
            if pieces.fragment().text().strip():
                yield pieces.fragment().charFormat()
            pieces += 1
        block = block.next()


def takes_type(widget: QWidget) -> bool:
    """Whether `widget`'s words follow a text style given to it, and none is
    fixed in its markup."""
    if not isinstance(widget, _STYLED) or drawn_as_one_piece(widget):
        return False
    sizes = (QTextFormat.Property.FontPointSize, QTextFormat.Property.FontPixelSize)
    return not (
        isinstance(widget, QLabel) and is_rich(widget, widget.text())
    ) or not any(form.hasProperty(size) for form in _formats(widget) for size in sizes)


def takes_ink(widget: QWidget) -> bool:
    if not isinstance(widget, _STYLED) or drawn_as_one_piece(widget):
        return False
    return not (isinstance(widget, QLabel) and is_rich(widget, widget.text())) or all(
        form.foreground().style() == Qt.BrushStyle.NoBrush for form in _formats(widget)
    )


def takes_gap(widget: QWidget) -> bool:
    return isinstance(spaced_by(widget), _SPACED)


def _escaped(made: Built) -> str | None:
    """A rich label's words as its markup spells them, once and whole."""
    spelt = {html.escape(made.words, quote) for quote in (False, True)}
    return next((words for words in spelt if made.text.count(words) == 1), None)


def takes_words(widget: QWidget) -> bool:
    """Whether `widget` is a label or button whose words can be written over
    without losing its markup."""
    if not isinstance(widget, QLabel | QAbstractButton) or drawn_as_one_piece(widget):
        return False
    made = built(widget)
    rich = isinstance(widget, QLabel) and is_rich(widget, made.text)
    return bool(made.words.strip()) and not (rich and _escaped(made) is None)


def _as_written(label: QLabel, words: str) -> str:
    """`words` as text that `label` shows as written."""
    return plain_tooltip(words) if is_rich(label, words) else words


def put_words(widget: QLabel | QAbstractButton, words: str) -> Put[str]:
    """Have `widget`, which takes words, read `words`."""
    made = built(widget)
    if isinstance(widget, QAbstractButton):
        text = made.text.replace(made.text.strip(), words.replace("&", "&&"))
    elif is_rich(widget, made.text):
        text = made.text.replace(_escaped(made) or made.text, html.escape(words))
    else:
        text = _as_written(widget, words)

    def write(text: str) -> None:
        if isinstance(widget, EndLine):
            widget.words = text
            widget.setText(text)
            widget.set_cut(widget.cut)
        else:
            widget.setText(text)

    return _put(widget, "words", text, lambda: text_of(widget), write)


def put_rules(widget: QWidget, rules: str) -> Put[str]:
    """Have `widget` drawn by `rules`, over those of its own sheet and the
    app's."""
    own = widget.styleSheet()
    if own and "{" not in own:
        own = own_sheet(own)
    if (mark := widget.property(_MARK)) is None:
        mark = str(next(_marks))
        widget.setProperty(_MARK, mark)
    sheet = f'{own}\n*[{_MARK}="{mark}"] {{ {rules} }}'
    return _put(widget, "sheet", sheet, widget.styleSheet, widget.setStyleSheet)


def put_gap(layout: QLayout, gap: int) -> Put[tuple[int, int]]:
    """Set `layout`'s gap, both across and down."""
    if isinstance(layout, QGridLayout | QFormLayout):

        def read() -> tuple[int, int]:
            return layout.horizontalSpacing(), layout.verticalSpacing()

        def write(gaps: tuple[int, int]) -> None:
            layout.setHorizontalSpacing(gaps[0])
            layout.setVerticalSpacing(gaps[1])

        return _put(layout, "gap", (gap, gap), read, write)
    return _put(
        layout,
        "gap",
        (gap, gap),
        lambda: (layout.spacing(), layout.spacing()),
        lambda gaps: layout.setSpacing(gaps[0]),
    )
