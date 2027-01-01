"""The gilt frame over a record header's rail, and what is in it: a portrait,
or a symbol in its place."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QWidget

from .. import artwork
from ..style.fonts import SERIF, SYMBOL
from . import pictures
from .plain_text import set_plain_tooltip
from .style.pieces import COMPACT_PICTURE
from .themes import Palette

#: The side of the ✘ a portrait that can't be drawn shows in its frame.
MARK = 18


def mark_font(pixels: int) -> QFont:
    """The frame's ✘ face: the symbol face, else the book's, so it stays a
    mark in the pen's colour where the symbol face isn't installed."""
    font = QFont(SYMBOL)
    font.setFamilies([SYMBOL, SERIF])
    font.setPixelSize(pixels)
    return font


class Frame(QWidget):
    """A gilt frame, always 4:5 (the largest that fits its track, fit), holding
    a picture cropped to fill it with a face kept, or else a symbol in its
    middle."""

    #: Its shape, width to height.
    SHAPE = (4, 5)
    #: The least it is drawn at, and its symbol's size.
    LEAST = QSize(120, 150)
    SYMBOL = 96
    #: How large a portrait is kept at, for the widest rail.
    MOST = QSize(240, 300)

    @classmethod
    def fit(cls, track: QRect) -> QRect:
        """The largest 4:5 in `track` (its height rounded to the pixel), at
        the track's top and centred across it."""
        across, down = cls.SHAPE
        width = min(track.width(), track.height() * across // down)
        height = min(track.height(), round(width * down / across))
        left = track.x() + (track.width() - width) // 2
        return QRect(left, track.y(), width, height)

    def __init__(
        self, p: Palette, symbol: QPixmap, picture: QPixmap | None = None
    ) -> None:
        super().__init__()
        self.p = p
        #: The colours of its edge, its ground and the line round its picture.
        self.inks = (p["accent"], p["panel"], p["heading"])
        self.setMinimumSize(self.LEAST)
        self.symbol = symbol
        self.picture = picture if picture is not None else QPixmap()
        #: A chosen picture that can't be drawn: ✘ in the frame's bottom
        #: right, but in the compact header, too small for it.
        self.broken = False
        self.compact = False
        self._choose: Callable[[], object] | None = None

    def offer(self, choose: Callable[[], object]) -> None:
        """Have a click `choose` its picture."""
        self._choose = choose
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        chosen = self.has_picture() or self.broken
        words = "Change the portrait" if chosen else "Choose a portrait"
        set_plain_tooltip(self, words)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        super().mousePressEvent(event)
        if self._choose is not None and event.button() == Qt.MouseButton.LeftButton:
            # Choosing redraws the page, and this frame with it. Gone already,
            # it chooses nothing.
            QTimer.singleShot(0, self, self._choose)

    @classmethod
    def of_symbol(cls, p: Palette, concept: artwork.Concept) -> Frame:
        """A frame holding the symbol of `concept` (artwork.icon), for a
        page with no portrait (a familiar's, a creature's)."""
        return cls(
            p, pictures.pixmap(artwork.icon(concept), p["heading"], cls.SYMBOL, 2.0)
        )

    @classmethod
    def of_person(
        cls,
        p: Palette,
        portrait: str,
        house: str,
        read: pictures.PortraitSource,
        *,
        mourned: bool = False,
    ) -> Frame:
        """A frame holding someone's portrait, or their House's symbol or the
        figure of a person if they have none or it can't be drawn. All of it is
        in greys for one who is `mourned`."""
        ink = pictures.grey_of(p["heading"]) if mourned else p["heading"]
        symbol = pictures.pixmap(pictures.person_symbol(house), ink, cls.SYMBOL, 2.0)
        picture = (
            pictures.portrait_picture(portrait, read, cls.MOST, top=True)
            if portrait
            else None
        )
        if mourned and picture is not None:
            picture = pictures.in_greys(picture)
        frame = cls(p, symbol, picture)
        if mourned:
            edge, ground, line = (pictures.grey_of(each) for each in frame.inks)
            frame.inks = (edge, ground, line)
        frame.broken = bool(portrait) and picture is None
        return frame

    def set_compact(self, compact: bool) -> None:
        """COMPACT_PICTURE wide in the compact header, else at least LEAST;
        4:5 either way."""
        small = self.fit(QRect(0, 0, COMPACT_PICTURE, COMPACT_PICTURE * 2)).size()
        self.compact = compact
        self.setMinimumSize(small if compact else self.LEAST)
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSizeHint(self) -> QSize:
        return self.minimumSize()

    def has_picture(self) -> bool:
        return not self.picture.isNull()

    def marked(self) -> bool:
        """Whether the frame shows ✘ for a picture that can't be drawn."""
        return self.broken and not self.compact

    def mark_place(self, inner: QRectF) -> QRectF:
        """The ✘'s disc, in the bottom right of the frame's inside."""
        side = float(MARK)
        return QRectF(inner.right() - side - 3, inner.bottom() - side - 3, side, side)

    def inner(self) -> QRectF:
        """The frame's inside, where the picture or symbol goes."""
        return QRectF(self.rect()).adjusted(5, 5, -5, -5)

    def symbol_place(self, inner: QRectF) -> QRectF:
        """Where the symbol is drawn: at its own size, centred, or smaller
        to fit a small frame."""
        side = min(float(self.SYMBOL), inner.width() - 8, inner.height() - 8)
        centre = inner.center()
        return QRectF(centre.x() - side / 2, centre.y() - side / 2, side, side)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        outer = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        inner = self.inner()
        edge, ground, line = (QColor(each) for each in self.inks)
        painter.setPen(QPen(edge, 2))
        painter.setBrush(ground)
        painter.drawRoundedRect(outer, 4, 4)
        if self.has_picture():
            size = self.picture.size()
            source = pictures.filling(size, inner.size(), top=True)
            painter.drawPixmap(inner, self.picture, source)
        else:
            painter.drawPixmap(self.symbol_place(inner).toRect(), self.symbol)
        painter.setPen(QPen(line, 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(inner)
        if self.marked():
            self._paint_mark(painter, self.mark_place(inner))
        painter.end()

    def _paint_mark(self, painter: QPainter, disc: QRectF) -> None:
        """The app's ✘ in the error colour, on a disc of the panel ringed
        in it, so it reads over any picture or symbol."""
        error = QColor(self.p["text-error"])
        painter.setPen(QPen(error, 1))
        painter.setBrush(QColor(self.p["panel"]))
        painter.drawEllipse(disc)
        painter.setFont(mark_font(round(disc.height() * 0.7)))
        painter.drawText(disc, Qt.AlignmentFlag.AlignCenter, "✘")
