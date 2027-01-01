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
from typing import Literal

from PySide6.QtCore import (
    QBuffer,
    QByteArray,
    QIODevice,
    QPointF,
    QRectF,
    QSize,
    QSizeF,
    Qt,
)
from PySide6.QtGui import (
    QColor,
    QIcon,
    QImage,
    QImageReader,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    qGray,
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


def filling(picture: QSize, frame: QSizeF, *, top: bool = False) -> QRectF:
    """The part of a `picture` that fills a `frame` that size: its middle, or
    with `top`, a tall one's top, where a face is. Nothing, for a frame squeezed
    to nothing."""
    if frame.isEmpty() or picture.isEmpty():
        return QRectF()
    shown = frame.scaled(QSizeF(picture), Qt.AspectRatioMode.KeepAspectRatio)
    over = QSizeF(picture) - shown
    return QRectF(
        over.width() / 2,
        0 if top else over.height() / 2,
        shown.width(),
        shown.height(),
    )


def _portrait(data: bytes | None, size: QSize, top: bool) -> QPixmap:
    picture = QImage() if data is None else QImage.fromData(data)
    if picture.isNull():
        raise _WontDraw
    # A long, thin picture still gives a pixel to show.
    part = filling(picture.size(), QSizeF(size), top=top).toAlignedRect()
    return QPixmap.fromImage(
        picture.copy(part).scaled(
            size,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    )


def portrait_picture(
    name: str,
    read: PortraitSource,
    size: QSize,
    ratio: float = 2.0,
    *,
    top: bool = False,
) -> QPixmap | None:
    """The kept portrait of that name cropped to fill `size` (filling); None if
    it is gone or can't be drawn."""
    pixels = size * ratio
    try:
        shown = IMAGES.kept(
            (portrait_picture, name, pixels.toTuple(), top),
            lambda: _portrait(read(name), pixels, top),
        )
    except _WontDraw, OSError:
        return None
    shown.setDevicePixelRatio(ratio)
    return shown


def why_not_drawn(data: bytes | None) -> str:
    """Why a picture's bytes can't be drawn, or that it is gone, in sentences;
    empty if they can."""
    if data is None:
        return "The picture is missing."
    drawn = opened(data)
    return drawn if isinstance(drawn, str) else ""


def opened(
    data: bytes, kind: Literal["png", "jpg", "webp"] | None = None
) -> QImage | str:
    """A picture the way up it was taken, or why it can't be drawn, in
    sentences. With a `kind`, only Qt's reader of that kind is given it."""
    source = QBuffer()
    source.setData(QByteArray(data))
    source.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(source)
    if kind:
        reader.setAutoDetectImageFormat(False)
        reader.setFormat(kind.encode())
    reader.setAutoTransform(True)
    size, limit = reader.size(), QImageReader.allocationLimit()
    if limit and size.isValid():
        # Qt counts at least 32 bits for a pixel, and more for deep colour.
        depth = QImage.toPixelFormat(reader.imageFormat()).bitsPerPixel()
        most = limit * 1024 * 1024 * 8 // max(32, depth)
        if size.width() * size.height() > most:
            side = math.isqrt(most)
            return (
                f"The picture is too large to draw ({size.width()} × {size.height()} "
                f"pixels). Use a smaller copy with at most {most:,} pixels "
                f"({side} × {side} pixels for a square picture)."
            )
    drawn = reader.read()
    if not drawn.isNull():
        return drawn
    if reader.error() == QImageReader.ImageReaderError.UnsupportedFormatError:
        return "The file isn't a supported picture."
    return f"The picture is damaged or unreadable. {reader.errorString()}".strip()


def grey_of(colour: str) -> str:
    """The grey as light as `colour`."""
    shade = qGray(QColor(colour).rgb())
    return QColor(shade, shade, shade).name()


def in_greys(picture: QPixmap) -> QPixmap:
    image, formats = picture.toImage(), QImage.Format
    grey = image.convertToFormat(formats.Format_Grayscale8)
    if image.hasAlphaChannel():
        grey = grey.convertToFormat(formats.Format_ARGB32)
        grey.setAlphaChannel(image.convertToFormat(formats.Format_Alpha8))
    return QPixmap.fromImage(grey)


def person_symbol(house: str) -> Path:
    """Their House's symbol, else the figure of a person."""
    return artwork.HOUSE_SYMBOLS.get(house) or artwork.icon("character")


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
        shown = portrait_picture(portrait, read, QSize(size, size), ratio)
        if shown is not None:
            return shown
    return pixmap(person_symbol(house), colour, size, ratio)


#: How opaque an icon is drawn on a disabled button: faded with its words.
DISABLED_OPACITY = 0.35


def faded(picture: QPixmap, opacity: float = DISABLED_OPACITY) -> QPixmap:
    """`picture` drawn at `opacity`, as a disabled button's icon."""

    def draw() -> QPixmap:
        out = QPixmap(picture.size())
        out.setDevicePixelRatio(picture.devicePixelRatio())
        out.fill(Qt.GlobalColor.transparent)
        painter = QPainter(out)
        painter.setOpacity(opacity)
        painter.drawPixmap(0, 0, picture)
        painter.end()
        return out

    return IMAGES.kept(
        (faded, picture.cacheKey(), opacity, picture.devicePixelRatio()), draw
    )


def icon(concept: artwork.Concept, colour: str, size: int = 20) -> QIcon:
    """A concept's icon (artwork.icon) as a QIcon, faded while its button
    is disabled."""
    drawn = pixmap(artwork.icon(concept), colour, size, 2.0)
    shown = QIcon(drawn)
    shown.addPixmap(faded(drawn), QIcon.Mode.Disabled)
    return shown


@cached_image
def _gear_pixmap(colour: str, size: int, ratio: float) -> QPixmap:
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
    return picture


def gear_icon(colour: str, size: int = 20, ratio: float = 2.0) -> QIcon:
    """A gear drawn in `colour` (the title bar's settings): a toothed
    ring round a hole, outlined as the Phosphor icons are."""
    return QIcon(_gear_pixmap(colour, size, ratio))


def draw_eye(painter: QPainter, ink: QColor) -> QPen:
    """Draw an eye 20 units across: two arcs meeting at the corners, and the
    iris filled. The pen it is drawn with, for a line of the same kind."""
    pen = QPen(ink, 1.6)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    lids = QPainterPath(QPointF(2, 10))
    lids.quadTo(QPointF(10, 2), QPointF(18, 10))
    lids.quadTo(QPointF(10, 18), QPointF(2, 10))
    painter.drawPath(lids)
    painter.setBrush(ink)
    painter.drawEllipse(QPointF(10, 10), 2.6, 2.6)
    return pen


@cached_image
def _eye_pixmap(colour: str, size: int, ratio: float) -> QPixmap:
    side = round(size * ratio)
    picture = QPixmap(side, side)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(side / 20, side / 20)
    draw_eye(painter, QColor(colour))
    painter.end()
    picture.setDevicePixelRatio(ratio)
    return picture


def eye_icon(colour: str, size: int = 20, ratio: float = 2.0) -> QIcon:
    """An eye drawn in `colour`, for Player view."""
    return QIcon(_eye_pixmap(colour, size, ratio))
