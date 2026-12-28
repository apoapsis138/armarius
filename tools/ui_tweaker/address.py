"""Which thing on a screen is selected, said so that it can be found again
once the screen is drawn anew with other widgets."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QTextDocumentFragment
from PySide6.QtWidgets import QAbstractButton, QLabel, QWidget

from armarius.gui.widgets import chapter_of
from armarius.gui.window import MainWindow

from .outline import Outline

#: The property a page names a widget by (armarius/gui/places.py).
_PLACE = "place"


def words_of(widget: QWidget) -> str:
    """What `widget` reads, if it is a label or a button, without its markup:
    that holds the theme's colours."""
    if not isinstance(widget, QLabel | QAbstractButton):
        return ""
    return QTextDocumentFragment.fromHtml(widget.text()).toPlainText()


def shown_in(widget: QWidget) -> list[QWidget]:
    """The widgets directly in `widget` that are on screen, in drawing order."""
    return [
        child
        for child in widget.children()
        if isinstance(child, QWidget)
        and not isinstance(child, Outline)
        and not child.isWindow()
        and child.isVisible()
    ]


def _kind(widget: QWidget) -> tuple[str, str, object]:
    return type(widget).__qualname__, widget.objectName(), widget.property(_PLACE)


def screen_of(top: QWidget) -> tuple[object, ...]:
    """Which screen `top` shows."""
    if isinstance(top, MainWindow):
        return ("main", *top.crumb_names(), chapter_of(top.page()))
    return (type(top).__qualname__, top.windowTitle())


@dataclass(frozen=True, slots=True)
class _Step:
    """One widget on the way down from the window, among its like."""

    kind: tuple[str, str, object]
    index: int
    count: int
    words: str
    #: No other of its kind beside it read the same.
    only: bool

    def take(self, parent: QWidget) -> QWidget | None:
        alike = [child for child in shown_in(parent) if _kind(child) == self.kind]
        same = [
            child for child in alike if self.words and words_of(child) == self.words
        ]
        if self.only and len(same) == 1:
            return same[0]
        # With as many of its kind as before, its turn among them still says
        # which it is; with more or fewer, that would be a neighbour.
        return alike[self.index] if len(alike) == self.count else None


@dataclass(frozen=True, slots=True)
class Address:
    screen: tuple[object, ...]
    steps: tuple[_Step, ...]

    def find(self, top: QWidget) -> QWidget | None:
        """The widget this names under `top`; None once the screen is another
        or no longer shows it."""
        if screen_of(top) != self.screen:
            return None
        found = top
        for step in self.steps:
            child = step.take(found)
            if child is None:
                return None
            found = child
        return found


def of(widget: QWidget) -> Address:
    """The address of `widget`, which is on screen."""
    steps: list[_Step] = []
    while not widget.isWindow() and (parent := widget.parentWidget()):
        alike = [child for child in shown_in(parent) if _kind(child) == _kind(widget)]
        words = words_of(widget)
        only = [words_of(child) for child in alike].count(words) == 1
        steps.append(_Step(_kind(widget), alike.index(widget), len(alike), words, only))
        widget = parent
    return Address(screen_of(widget), tuple(reversed(steps)))
