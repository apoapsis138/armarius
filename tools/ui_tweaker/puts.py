"""Giving one built widget another text style, colour, gap or words, and
putting back what it had."""

from __future__ import annotations

import html
from collections.abc import Callable
from dataclasses import dataclass
from itertools import count
from typing import Literal

import shiboken6
from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QTextFormat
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
from .box import Box, Dimension
from .describe import drawn_as_one_piece, run_formats, spaced_by
from .fill import Filling, drawn_in, fill, filling_of, merged, restack, widgets_in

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


#: What of a thing a value is put on; each goes back by itself.
type Kind = Literal[
    "words",
    "sheet",
    "across",
    "down",
    "cells",
    "hidden",
    "box",
    "width",
    "height",
]


@dataclass(frozen=True, slots=True)
class Put[T]:
    """One value put on one thing, and the one it had before."""

    thing: QObject
    what: Kind
    before: T
    after: T
    read: Callable[[], T]
    write: Callable[[T], None]

    def stands(self) -> bool:
        """Whether the thing is as it was put: the app may have deleted it or
        given it a value of its own since."""
        return shiboken6.isValid(self.thing) and self.read() == self.after

    def can_go_back(self) -> bool:
        """A layout goes back though the app has changed what it holds: that
        change is kept, and what was moved must not stay."""
        in_layout = self.what == "cells" and shiboken6.isValid(self.thing)
        return in_layout or self.stands()

    def back(self) -> None:
        self.write(self.before)


type AnyPut = Put[str] | Put[int] | Put[bool] | Put[Filling]


def _put[T](
    thing: QObject,
    what: Kind,
    after: T,
    read: Callable[[], T],
    write: Callable[[T], None],
) -> Put[T]:
    before = read()
    write(after)
    return Put(thing, what, before, after, read, write)


def takes_type(widget: QWidget) -> bool:
    """Whether `widget`'s words follow a text style given to it, and none is
    fixed in its markup."""
    if not isinstance(widget, _STYLED) or drawn_as_one_piece(widget):
        return False
    sizes = (QTextFormat.Property.FontPointSize, QTextFormat.Property.FontPixelSize)
    return not (
        isinstance(widget, QLabel) and is_rich(widget, widget.text())
    ) or not any(
        form.hasProperty(size) for form in run_formats(widget) for size in sizes
    )


def takes_ink(widget: QWidget) -> bool:
    if not isinstance(widget, _STYLED) or drawn_as_one_piece(widget):
        return False
    return not (isinstance(widget, QLabel) and is_rich(widget, widget.text())) or all(
        form.foreground().style() == Qt.BrushStyle.NoBrush
        for form in run_formats(widget)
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
    """Have `widget`, which takes words, read `words`, with the space the app
    left around its own."""
    made = built(widget)
    if isinstance(widget, QAbstractButton):
        text = made.text.replace(made.text.strip(), words.replace("&", "&&"))
    elif is_rich(widget, made.text):
        text = made.text.replace(_escaped(made) or made.text, html.escape(words))
    else:
        text = _as_written(widget, made.text.replace(made.text.strip(), words))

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


def put_gap(layout: QLayout, gap: int) -> tuple[Put[int], ...]:
    """Set the gap of `layout`, which takes one: across and down, where it has
    the two."""
    if isinstance(layout, QGridLayout | QFormLayout):
        return (
            _put(
                layout,
                "across",
                gap,
                layout.horizontalSpacing,
                layout.setHorizontalSpacing,
            ),
            _put(
                layout, "down", gap, layout.verticalSpacing, layout.setVerticalSpacing
            ),
        )
    across = _put(layout, "across", gap, layout.spacing, layout.setSpacing)
    if not isinstance(layout, FlowLayout):
        return (across,)

    def write(gap: int) -> None:
        layout.row_spacing = gap
        layout.invalidate()

    return across, _put(layout, "down", gap, lambda: layout.row_spacing, write)


def put_filling(layout: QLayout, filling: Filling) -> Put[Filling]:
    """Have `layout` hold `filling`. Going back, what is in its holder is drawn
    in the order it was: that is how one thing is told from others like it."""
    holder = layout.parentWidget()
    order = drawn_in(holder) if holder else []
    before = filling_of(layout)
    kept = {id(cell.holds) for cell in filling.cells}
    # In a holder of another style, a label takes that style's margins for good.
    margins = {
        label: label.contentsMargins()
        for cell in before.cells
        if id(cell.holds) not in kept
        for widget in widgets_in(cell.holds)
        for label in (widget, *widget.findChildren(QLabel))
    }
    fill(layout, filling)
    after = filling_of(layout)

    def back(was: Filling) -> None:
        fill(layout, merged(was, after, filling_of(layout)))
        for label, had in margins.items():
            if shiboken6.isValid(label) and label.contentsMargins() != had:
                label.setContentsMargins(had)
        if holder is not None and shiboken6.isValid(holder):
            restack(holder, order)

    return Put(layout, "cells", before, after, lambda: filling_of(layout), back)


def put_box(box: Box) -> Put[bool]:
    """Say that `box` was put on the screen; going back, it is deleted."""

    def write(there: bool) -> None:
        if not there:
            box.hide()
            box.setParent(None)
            box.deleteLater()

    return Put(box, "box", False, True, lambda: True, write)


def put_size(box: Box, dimension: Dimension, px: int) -> Put[int]:
    if dimension == "width":
        return _put(box, "width", px, box.minimumWidth, box.setFixedWidth)
    return _put(box, "height", px, box.minimumHeight, box.setFixedHeight)


def put_label(box: Box, words: str) -> Put[str]:
    return _put(box, "words", words, lambda: box.words, box.set_words)


def put_hidden(widget: QWidget, hidden: bool) -> Put[bool]:
    return _put(widget, "hidden", hidden, widget.isHidden, widget.setHidden)
