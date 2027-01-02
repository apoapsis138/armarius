"""Where the keyboard is on a page, found again once the page is drawn anew.

Pattern: Memento. A page names what the focus can rest on (`at`), the window
keeps where it was (`focused`) while it draws the page again, and gives it to
the new page (`refocus`), which has other widgets under the same names.
"""

from __future__ import annotations

from typing import NamedTuple

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QLineEdit,
    QPlainTextEdit,
    QTextEdit,
    QWidget,
)

_PLACE = "place"


class Place(NamedTuple):
    """What the keyboard is on, by name, and in a box typed in, the caret and
    how far from it the words selected begin."""

    name: str = ""
    caret: int = 0
    selected: int = 0


def at[W: QWidget](widget: W, *name: str) -> W:
    """Name `widget` on its page, the same each time the page is drawn."""
    widget.setProperty(_PLACE, repr(name))
    return widget


def has_focus(page: QWidget) -> bool:
    """Whether the keyboard is anywhere on `page`, or will be once its window
    is the active one again."""
    widget = _held(page)
    return widget is not None and (widget is page or page.isAncestorOf(widget))


def typing_in_a_field() -> bool:
    """Whether the keyboard is in a field that takes typing."""
    focus = QApplication.focusWidget()
    if isinstance(focus, QComboBox):
        return focus.isEditable()
    return (
        isinstance(focus, QLineEdit | QTextEdit | QPlainTextEdit | QAbstractSpinBox)
        and not focus.isReadOnly()
    )


def focused(page: QWidget) -> Place:
    """Where the focus is on `page`: on what has it, or the nearest thing it
    is in that has a name."""
    widget = _held(page)
    while widget is not None and widget is not page:
        if name := widget.property(_PLACE):
            if (line := _line_of(widget)) is None:
                return Place(name)
            caret, start = line.cursorPosition(), line.selectionStart()
            ends = {start, line.selectionEnd()} - {caret}
            return Place(name, caret, ends.pop() - caret if start >= 0 else 0)
        widget = widget.parentWidget()
    return Place()


def refocus(page: QWidget, place: Place) -> bool:
    """Put the focus back where it was; False if `page` shows no such thing."""
    for widget in page.findChildren(QWidget) if place.name else ():
        if widget.property(_PLACE) == place.name and widget.isVisibleTo(page):
            # Given the focus as if by the keyboard, a list with no row
            # chosen would choose its first.
            unchosen = (
                isinstance(widget, QAbstractItemView)
                and not widget.currentIndex().isValid()
            )
            reason = Qt.FocusReason.MouseFocusReason
            widget.setFocus(reason if unchosen else Qt.FocusReason.OtherFocusReason)
            if (line := _line_of(widget)) is not None:
                line.setSelection(place.caret + place.selected, -place.selected)
            return True
    return False


def _held(page: QWidget) -> QWidget | None:
    """What has the focus in `page`'s window, even while a box over it is the
    active one: the application's own focus is in that box."""
    return page.window().focusWidget()


def _line_of(widget: QWidget) -> QLineEdit | None:
    """The line `widget` is typed in, if it is a box of one."""
    if isinstance(widget, QAbstractSpinBox):
        return widget.lineEdit()
    return widget if isinstance(widget, QLineEdit) else None
