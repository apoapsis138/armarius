"""Which thing on a screen is selected, said so that it can be found again
once the screen is drawn anew with other widgets."""

from __future__ import annotations

from dataclasses import dataclass

import shiboken6
from PySide6.QtGui import QFont, Qt, QTextDocumentFragment
from PySide6.QtWidgets import QAbstractButton, QLabel, QWidget

from armarius.gui.places import PLACE
from armarius.gui.style.titles import EndLine
from armarius.gui.widgets import chapter_of
from armarius.gui.window import MainWindow

from .box import Box
from .outline import Outline

#: The property that holds a changed widget's `Built`.
_BUILT = "tweaker-built"


@dataclass(frozen=True, slots=True)
class Built:
    """What the app gave a widget before the tweaker changed it, so it is
    still known for the same thing."""

    #: Its text as it was set, any markup included, and as it reads.
    text: str
    words: str
    font: QFont


def built(widget: QWidget) -> Built:
    held = widget.property(_BUILT)
    if isinstance(held, Built):
        return held
    return Built(text_of(widget), words_of(widget), widget.font())


def hold_built(widget: QWidget) -> None:
    widget.setProperty(_BUILT, built(widget))


def let_built_go(widget: QWidget) -> None:
    widget.setProperty(_BUILT, None)


def is_rich(widget: QLabel, text: str) -> bool:
    """Whether `widget` reads `text` as markup."""
    form = widget.textFormat()
    return form == Qt.TextFormat.RichText or (
        form == Qt.TextFormat.AutoText and Qt.mightBeRichText(text)
    )


def text_of(widget: QWidget) -> str:
    """The text `widget` was set, if it is a label or a button: the whole of
    it, where the label cuts it short."""
    if isinstance(widget, EndLine | Box):
        return widget.words
    return widget.text() if isinstance(widget, QLabel | QAbstractButton) else ""


def words_of(widget: QWidget) -> str:
    """What `widget` reads, if it is a label or a button, without any markup:
    that holds the theme's colours."""
    text = text_of(widget)
    if isinstance(widget, QLabel) and is_rich(widget, text):
        return QTextDocumentFragment.fromHtml(text).toPlainText()
    # A button draws "&&" as "&".
    return text.replace("&&", "&") if isinstance(widget, QAbstractButton) else text


def headline(widget: QWidget) -> str:
    """What the app gave `widget` to read, or else the first words drawn
    inside it."""
    return built(widget).words or next(
        (words for child in shown_in(widget) if (words := headline(child))), ""
    )


def on_screen(widget: QWidget) -> bool:
    return shiboken6.isValid(widget) and widget.isVisible()


def shown_in(widget: QWidget) -> list[QWidget]:
    """The app's widgets directly in `widget` that are on screen, in drawing
    order."""
    return [
        child
        for child in widget.children()
        if isinstance(child, QWidget)
        and not isinstance(child, Outline | Box)
        and not child.isWindow()
        and child.isVisible()
    ]


def _kind(widget: QWidget) -> tuple[str, str, object]:
    return type(widget).__qualname__, widget.objectName(), widget.property(PLACE)


def screen_of(top: QWidget) -> tuple[object, ...]:
    """Which screen `top` shows."""
    if isinstance(top, MainWindow):
        return ("main", *top.crumb_names(), chapter_of(top.page()))
    return (type(top).__qualname__, top.windowTitle())


def screen_words(screen: tuple[object, ...]) -> str:
    """The app's page by its trail and chapter, a dialog by its title."""
    kind, *names = screen
    if kind != "main":
        return f"Dialog “{names[0] or kind}”"
    *crumbs, chapter = names
    where = " › ".join(map(str, crumbs))
    return f"{where}, {chapter}" if chapter else where


@dataclass(frozen=True, slots=True)
class _Step:
    """One widget on the way down from the window, among its like."""

    kind: tuple[str, str, object]
    index: int
    #: What each of its kind there reads, itself among them.
    beside: tuple[str, ...]

    def take(self, parent: QWidget) -> QWidget | None:
        alike = [child for child in shown_in(parent) if _kind(child) == self.kind]
        words = self.beside[self.index]
        told = bool(words) and self.beside.count(words) == 1
        same = [child for child in alike if headline(child) == words]
        if told and len(same) == 1:
            return same[0]
        # With as many of its kind as before, its turn among them still says
        # which it is; with more or fewer, that would be a neighbour.
        if len(alike) != len(self.beside):
            return None
        found = alike[self.index]
        return None if told and not same and self._moved(found, alike) else found

    def _moved(self, found: QWidget, alike: list[QWidget]) -> bool:
        """Whether `found` is one that stood elsewhere among `alike`: it reads
        as others did, and there are no more of those than there were."""
        words = headline(found)
        now = sum(headline(child) == words for child in alike)
        return now <= self.beside.count(words)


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


@dataclass(frozen=True, slots=True)
class BoxAddress:
    """A placeholder, known by its number: it is the tweaker's own, and on
    screen only while the changes are."""

    screen: tuple[object, ...]
    number: int

    def find(self, top: QWidget) -> Box | None:
        if screen_of(top) != self.screen:
            return None
        return box_in(top, self.number)


def box_in(top: QWidget, number: int) -> Box | None:
    """Box `number`, on show or hidden, where `top` itself holds it."""
    boxes = top.findChildren(Box)
    here = (box for box in boxes if box.number == number and box.window() is top)
    return next(here, None)


def of(widget: QWidget) -> Address | BoxAddress:
    """The address of `widget`, which is on screen."""
    if isinstance(widget, Box):
        return BoxAddress(screen_of(widget.window()), widget.number)
    steps: list[_Step] = []
    while not widget.isWindow() and (parent := widget.parentWidget()):
        alike = [child for child in shown_in(parent) if _kind(child) == _kind(widget)]
        beside = tuple(headline(child) for child in alike)
        steps.append(_Step(_kind(widget), alike.index(widget), beside))
        widget = parent
    return Address(screen_of(widget), tuple(reversed(steps)))
