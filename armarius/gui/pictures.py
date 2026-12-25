"""The bundled artwork in Qt: the fonts registered with the app, and the
symbols and icons drawn in a theme colour.

Every SVG is one colour in currentColor (artwork.py); it is drawn here by
putting the wanted colour in its place before Qt reads it.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from functools import cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer

from .. import artwork
from ..style.fonts import DISPLAY, SERIF, TITLE, UI
from .image_cache import IMAGES, cached_image
from .style.fonts import register_fonts

#: What the app's other modules take from style through here.
__all__ = [
    "DISPLAY",
    "SERIF",
    "TITLE",
    "UI",
    "register_fonts",
]


@cache
def _svg(path: Path, colour: str) -> QByteArray:
    text = path.read_text(encoding="utf-8").replace("currentColor", colour)
    return QByteArray(text.encode("utf-8"))


@cached_image
def pixmap(path: Path, colour: str, size: int, ratio: float = 1.0) -> QPixmap:
    """The SVG at `path`, `size` pixels square, in `colour`, sharp on a
    screen of device-pixel `ratio`."""
    renderer = QSvgRenderer(_svg(path, colour))
    side = round(size * ratio)
    picture = QPixmap(QSize(side, side))
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, side, side))
    painter.end()
    picture.setDevicePixelRatio(ratio)
    return picture


#: Reads a portrait's bytes by its kept name; None for one that is gone.
PortraitSource = Callable[[str], bytes | None]


class _WontDraw(Exception):
    """A portrait's file can't be read, or isn't a picture Qt can draw."""


def _portrait(data: bytes | None, side: int) -> QPixmap:
    """The square at the middle of a portrait, `side` pixels across."""
    picture = QImage() if data is None else QImage.fromData(data)
    if picture.isNull():
        raise _WontDraw
    square = min(picture.width(), picture.height())
    left, top = (picture.width() - square) // 2, (picture.height() - square) // 2
    return QPixmap.fromImage(
        picture.copy(left, top, square, square).scaled(
            side,
            side,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    )


def person_picture(
    portrait: str,
    house: str,
    colour: str,
    size: int,
    read: PortraitSource,
    ratio: float = 2.0,
) -> QPixmap:
    """What a person is shown by, `size` pixels square: their portrait, else
    their House's symbol, else the figure of a person, in `colour`."""
    if portrait:
        side = round(size * ratio)
        try:
            shown = IMAGES.kept(
                (person_picture, portrait, side),
                lambda: _portrait(read(portrait), side),
            )
        except _WontDraw, OSError:
            pass
        else:
            shown.setDevicePixelRatio(ratio)
            return shown
    symbol = artwork.HOUSE_SYMBOLS.get(house) or artwork.icon("character")
    return pixmap(symbol, colour, size, ratio)


#: How opaque an icon is drawn on a disabled button: faded with its words.
DISABLED_OPACITY = 0.35


def faded(picture: QPixmap, opacity: float = DISABLED_OPACITY) -> QPixmap:
    """`picture` drawn at `opacity`, as a disabled button's icon."""
    out = QPixmap(picture.size())
    out.setDevicePixelRatio(picture.devicePixelRatio())
    out.fill(Qt.GlobalColor.transparent)
    painter = QPainter(out)
    painter.setOpacity(opacity)
    painter.drawPixmap(0, 0, picture)
    painter.end()
    return out


def icon(concept: artwork.Concept, colour: str, size: int = 20) -> QIcon:
    """A concept's Phosphor icon (artwork.ICON_NAMES) as a QIcon, faded
    while its button is disabled."""
    drawn = pixmap(artwork.icon(concept), colour, size, 2.0)
    shown = QIcon(drawn)
    shown.addPixmap(faded(drawn), QIcon.Mode.Disabled)
    return shown


def gear_icon(colour: str, size: int = 20, ratio: float = 2.0) -> QIcon:
    """A gear drawn in `colour` (the title bar's settings): a toothed
    ring round a hole, outlined as the Phosphor icons are."""
    side = round(size * ratio)
    picture = QPixmap(side, side)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(side / 20, side / 20)
    centre, outer, inner, teeth = QPointF(10, 10), 8.2, 6.0, 8
    gear = QPainterPath()
    for i in range(teeth * 4):
        # Each tooth: up, across the top, down, across the root.
        angle = math.tau * (i / (teeth * 4)) - math.pi / 2
        radius = outer if i % 4 in (1, 2) else inner
        point = centre + QPointF(radius * math.cos(angle), radius * math.sin(angle))
        if i == 0:
            gear.moveTo(point)
        else:
            gear.lineTo(point)
    gear.closeSubpath()
    pen = QPen(QColor(colour), 1.5)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(gear)
    painter.drawEllipse(centre, 2.6, 2.6)
    painter.end()
    picture.setDevicePixelRatio(ratio)
    return QIcon(picture)
