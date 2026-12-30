"""Which other things on a screen are built the same way as one of them."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from PySide6.QtCore import QDynamicPropertyChangeEvent, QEvent
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QScrollBar, QWidget

from armarius.gui.style import liveries
from armarius.style import fonts

from .address import built, shown_in
from .box import Box
from .outline import Outline
from .scale import first_size

#: The properties the style sheet draws a widget by.
STYLES = ("main", "chosen", "short")
#: Every family a theme sets the book's words in.
_BOOK_FACES = {fonts.SERIF} | {
    family
    for theme in liveries.THEMES
    for look in [liveries.look(theme.palette_for(False, False))]
    for family in (look.heading_family, look.title_family)
}


@dataclass(frozen=True, slots=True)
class Likeness:
    """The same kind of widget, styled the same way, in the same kind of
    holder."""

    kind: str
    name: str
    styles: tuple[object, ...]
    type: tuple[object, ...]
    holder: str


def _type(font: QFont) -> tuple[object, ...]:
    """`font`, said so that it is the same in every theme and at every scale: each
    theme sets its headings in its own family, some in small capitals."""
    family = fonts.SERIF if font.family() in _BOOK_FACES else font.family()
    capitals = None if font.bold() else font.capitalization()
    size = first_size(font.pointSizeF())
    return family, size, font.bold(), font.italic(), font.underline(), capitals


def likeness(widget: QWidget) -> Likeness:
    holder = widget.parentWidget()
    return Likeness(
        type(widget).__qualname__,
        widget.objectName(),
        tuple(widget.property(style) for style in STYLES),
        _type(built(widget).font),
        "" if widget.isWindow() or holder is None else type(holder).__qualname__,
    )


def shown_under(top: QWidget) -> Iterator[QWidget]:
    """`top` and all it holds that is on screen, in drawing order."""
    yield top
    for child in shown_in(top):
        yield from shown_under(child)


def alike(top: QWidget, like: Likeness) -> list[QWidget]:
    """What is on screen in `top` and built as `like`."""
    return [
        widget
        for widget in shown_under(top)
        if type(widget).__qualname__ == like.kind and likeness(widget) == like
    ]


def redraws(widget: QWidget, event: QEvent) -> bool:
    """Whether `event` brings a thing of the app's onto the screen, takes one
    off it or styles one anew. A scroll bar comes and goes with the length of
    what it scrolls, which a change may alter."""
    if isinstance(event, QDynamicPropertyChangeEvent):
        return event.propertyName().toStdString() in STYLES
    return (
        event.type() in (QEvent.Type.Show, QEvent.Type.Hide)
        and not isinstance(widget, Outline | Box | QScrollBar)
        and not widget.objectName().startswith("qt_scrollarea_")
    )
