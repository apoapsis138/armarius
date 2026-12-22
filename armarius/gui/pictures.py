"""The bundled artwork in Qt: the fonts registered with the app, and the
symbols and icons drawn in a theme colour.

Every SVG is one colour in currentColor (artwork.py); it is drawn here by
putting the wanted colour in its place before Qt reads it.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QImage,
    QImageReader,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer

from .. import artwork, picture_files, portraits
from ..models import Character
from ..picture_files import PictureSource
from ..style.fonts import DISPLAY, SERIF, TITLE, UI
from .style.fonts import register_fonts

#: What the app's other modules take from style through here.
__all__ = [
    "DISPLAY",
    "SERIF",
    "TITLE",
    "UI",
    "register_fonts",
]


@dataclass(frozen=True)
class PictureProblem:
    """Why a picture can't be drawn: `reason` and `detail` as one message
    (a portrait's, a map's); `brief` (a clause) and `repair` as a placed
    picture tells its author (handout_layout.cant_draw)."""

    reason: str
    detail: str = ""
    brief: str = ""
    repair: str = ""

    def message(self) -> str:
        return f"{self.reason} {self.detail}".strip()

    def why(self) -> tuple[str, str]:
        """Its brief and repair, as handout_layout.box_lines takes them."""
        return self.brief, self.repair


#: What a picture whose bytes aren't there tells a Handout's author.
MISSING = PictureProblem(
    "The picture is missing.",
    brief="its file can't be found",
    repair="Choose the picture again under Pictures.",
)


def damaged(detail: str = "") -> PictureProblem:
    """A picture whose bytes don't decode, `detail` saying how."""
    return PictureProblem(
        "The picture is damaged or unreadable.",
        detail,
        brief="it is damaged or unreadable",
        repair="Use another copy of the picture.",
    )


def oversized(cap: int) -> PictureProblem:
    """A picture whose file is larger than the `cap` bytes a copy carries."""
    most = f"{cap // picture_files.MB} MB"
    return PictureProblem(
        f"The picture's file is larger than {most}.",
        brief=f"its file is larger than {most}",
        repair=f"Use a smaller copy, at most {most}.",
    )


def load_picture(data: bytes | None) -> QImage | PictureProblem:
    """Decode a stored picture, or say why it can't be drawn."""
    if data is None:
        return MISSING
    source = QBuffer()
    source.setData(QByteArray(data))
    source.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(source)
    size = reader.size()
    limit = QImageReader.allocationLimit()
    if limit and size.isValid():
        # Qt budgets at least 32 bits per pixel, and more for deep colour.
        depth = QImage.toPixelFormat(reader.imageFormat()).bitsPerPixel()
        max_pixels = limit * picture_files.MB * 8 // max(32, depth)
        if size.width() * size.height() > max_pixels:
            side = math.isqrt(max_pixels)
            return PictureProblem(
                f"The picture is too large to draw ({size.width()} × {size.height()} pixels).",
                f"Use a smaller copy with at most {max_pixels:,} pixels "
                f"({side} × {side} pixels for a square picture).",
                brief=f"it is too large ({size.width()} × {size.height()} pixels)",
                repair=f"Use a smaller copy, at most {side} × {side} pixels.",
            )
    image = reader.read()
    if not image.isNull():
        return image
    if (
        reader.error() == QImageReader.ImageReaderError.UnsupportedFormatError
        and picture_files.sniffed_suffix(data) is None
    ):
        return PictureProblem(
            "The file isn't a supported picture.",
            brief="it isn't a supported picture",
            repair="Use a PNG, JPEG or WebP copy.",
        )
    return damaged(reader.errorString())


def why_not_drawn(data: bytes) -> str | None:
    """Why a picture's bytes can't be drawn here (load_picture), or None
    when they can: a portrait's DrawCheck."""
    loaded = load_picture(data)
    return loaded.message() if isinstance(loaded, PictureProblem) else None


@cache
def _svg(path: Path, colour: str) -> QByteArray:
    text = path.read_text(encoding="utf-8").replace("currentColor", colour)
    return QByteArray(text.encode("utf-8"))


@cache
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


def load_portrait(
    character: Character,
    read: PictureSource,
    lacks: Callable[[str, str], bool] | None = None,
) -> QImage | PictureProblem | None:
    """The character's portrait, read with `read` (the window's saga
    store); why it can't be drawn (load_picture); or None when they have
    none, or at a seat (`lacks`: whether the host said it hasn't a
    picture) while it hasn't come and the host hasn't said it's missing."""
    if not character.portrait:
        return None
    data = read(picture_files.PORTRAITS, character.portrait)
    if data is None:
        if lacks is not None and not lacks(picture_files.PORTRAITS, character.portrait):
            return None
        return PictureProblem(portraits.MISSING_FILE)
    return load_picture(data)


def portrait(character: Character, read: PictureSource) -> QPixmap:
    """The character's portrait, read with `read` (the window's saga
    store), or a null pixmap when they have none or it can't be drawn."""
    loaded = load_portrait(character, read)
    return QPixmap.fromImage(loaded) if isinstance(loaded, QImage) else QPixmap()


def person_picture(
    character: Character,
    colour: str,
    size: int,
    read: PictureSource,
    ratio: float = 2.0,
) -> QPixmap:
    """The picture a person is shown by, `size` pixels square: their
    portrait, cropped to fill the square, when they have one; else their
    House's or tradition's symbol, else the figure of a person
    (artwork.person_mark), in `colour`."""
    picture = portrait(character, read)
    if picture.isNull():
        return pixmap(artwork.person_mark(character), colour, size, ratio)
    side = round(size * ratio)
    square = min(picture.width(), picture.height())
    cropped = picture.copy(
        (picture.width() - square) // 2,
        (picture.height() - square) // 2,
        square,
        square,
    ).scaled(
        side,
        side,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    cropped.setDevicePixelRatio(ratio)
    return cropped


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


def icon(concept: str, colour: str, size: int = 20) -> QIcon:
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
