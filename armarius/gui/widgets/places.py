"""Where the keyboard is on a page, found again once the page is drawn anew.

Pattern: Memento. A page names what the focus can rest on (`at`), the window
keeps the name (`focused`) while it draws the page again, and gives it to the
new page (`refocus`), which has other widgets under the same names.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QApplication, QWidget

#: The property a widget's name on its page is kept in.
_PLACE = "place"


def at[W: QWidget](widget: W, *name: str) -> W:
    """Name `widget` on its page, the same each time the page is drawn."""
    widget.setProperty(_PLACE, "/".join(name))
    return widget


def has_focus(page: QWidget) -> bool:
    """Whether the keyboard is anywhere on `page`."""
    widget = QApplication.focusWidget()
    return widget is not None and (widget is page or page.isAncestorOf(widget))


def focused(page: QWidget) -> str:
    """The name of what has the focus on `page`, or of the nearest thing it is
    in that has one; empty if there is none."""
    widget = QApplication.focusWidget()
    while widget is not None and widget is not page:
        if name := widget.property(_PLACE):
            return str(name)
        widget = widget.parentWidget()
    return ""


def refocus(page: QWidget, name: str) -> bool:
    """Focus what is called `name` on `page`; False if nothing shown is."""
    for widget in page.findChildren(QWidget) if name else ():
        if widget.property(_PLACE) == name and widget.isVisibleTo(page):
            # Given the focus as if by the keyboard, a list with no row
            # chosen would choose its first.
            unchosen = (
                isinstance(widget, QAbstractItemView)
                and not widget.currentIndex().isValid()
            )
            reason = Qt.FocusReason.MouseFocusReason
            widget.setFocus(reason if unchosen else Qt.FocusReason.OtherFocusReason)
            return True
    return False
