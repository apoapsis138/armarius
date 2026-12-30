"""Which other things on a screen are built the same way as one of them."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QWidget

from armarius.gui.style import liveries
from armarius.gui.themes import Palette
from armarius.style import fonts

from .address import built, shown_in

_STYLES = ("main", "chosen", "short")


@dataclass(frozen=True, slots=True)
class Likeness:
    """The same kind of widget, styled the same way, in the same kind of
    holder."""

    kind: str
    name: str
    styles: tuple[object, ...]
    type: tuple[object, ...]
    holder: str


def _type(font: QFont, p: Palette) -> tuple[object, ...]:
    """`font`, said so that it is the same in every theme: each sets its
    headings in its own family, some in small capitals."""
    look = liveries.look(p)
    of_the_book = (fonts.SERIF, look.heading_family, look.title_family)
    family = fonts.SERIF if font.family() in of_the_book else font.family()
    capitals = None if font.bold() else font.capitalization()
    size = font.pointSizeF()
    return family, size, font.bold(), font.italic(), font.underline(), capitals


def likeness(widget: QWidget, p: Palette) -> Likeness:
    holder = widget.parentWidget()
    return Likeness(
        type(widget).__qualname__,
        widget.objectName(),
        tuple(widget.property(style) for style in _STYLES),
        _type(built(widget).font, p),
        "" if widget.isWindow() or holder is None else type(holder).__qualname__,
    )


def shown_under(top: QWidget) -> Iterator[QWidget]:
    """`top` and all it holds that is on screen, in drawing order."""
    yield top
    for child in shown_in(top):
        yield from shown_under(child)


def alike(top: QWidget, like: Likeness, p: Palette) -> list[QWidget]:
    """What is on screen in `top` and built as `like`."""
    return [
        widget
        for widget in shown_under(top)
        if type(widget).__qualname__ == like.kind and likeness(widget, p) == like
    ]
