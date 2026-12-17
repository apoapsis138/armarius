"""The gilt-leaf banners of a Bjornaer's shapes: over the
Characteristics while in heartbeast shape, and under each animal's card,
as one button, to take or leave it."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QEvent, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QKeyEvent,
    QPainter,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QWidget

from .style import flourish, gilding, ornaments
from .style.tokens import L, S
from .themes import Palette

HEIGHT = 56
#: The leaf's centre and the words' left edge, from the banner's left.
LEAF_AT, WORDS_AT = 32, 50


def _face(p: Palette, size: float, *, title: bool) -> QFont:
    font = QFont(ornaments.heading_family(p))
    font.setPointSizeF(size)
    if title:
        font.setCapitalization(QFont.Capitalization.SmallCaps)
        font.setBold(True)
    else:
        font.setItalic(True)
    return font


def _words(
    painter: QPainter, x: float, rect: QRectF, said: str, font: QFont, colour: str
) -> int:
    painter.setFont(font)
    painter.setPen(QColor(colour))
    wide = painter.fontMetrics().horizontalAdvance(said)
    painter.drawText(
        QRectF(x, rect.top(), wide + 4, rect.height()),
        Qt.AlignmentFlag.AlignVCenter,
        said,
    )
    return wide


def _leaf(painter: QPainter, rect: QRectF, p: Palette) -> None:
    """The gilt leaf, its frame on the widget's own edges so it ends where
    the cards beside it do, with the hedera at its head."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    gilding.gilt_leaf(painter, rect.adjusted(-7, -7, 7, 7), p)
    flourish.leaf(painter, LEAF_AT, rect.center().y(), flourish.HEDERA, 18, p["accent"])


class InShapeBanner(QWidget):
    """ "In Wolf Shape", with the casting note and `buttons` at its end."""

    def __init__(
        self, shape: str, penalty: int, p: Palette, buttons: Sequence[QWidget]
    ) -> None:
        super().__init__()
        #: Nothing when Quiet and Subtle Magic take the whole penalty back.
        self.note = f"casting at −{-penalty}" if penalty else ""
        self.p = p
        self.title = f"In {shape.title()} Shape"
        self.setAccessibleName(", ".join(filter(None, (self.title, self.note))))
        self.setFixedHeight(HEIGHT)
        row = QHBoxLayout(self)
        row.setContentsMargins(L, S, L, S)
        row.addStretch(1)
        for button in buttons:
            row.addWidget(button)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        rect = QRectF(self.rect())
        _leaf(painter, rect, self.p)
        wide = _words(
            painter,
            WORDS_AT,
            rect,
            self.title,
            _face(self.p, 15, title=True),
            self.p["heading"],
        )
        _words(
            painter,
            WORDS_AT + wide + 14,
            rect,
            self.note,
            _face(self.p, 12, title=False),
            self.p["foreground"],
        )
        painter.end()


class TakeShapeBanner(QAbstractButton):
    """The whole banner is the button, as the season's card is
    (season_panel.SeasonPanel): a click, Space or Enter; under the mouse or
    with the focus its inner rule lights and its words turn the heading's
    ink."""

    def __init__(self, p: Palette, words: str, take: Callable[[], None]) -> None:
        super().__init__()
        self.p = p
        self.words = words
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setAccessibleName(words)
        self.setFixedHeight(HEIGHT)
        self.clicked.connect(lambda _checked=False: take())

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        rect = QRectF(self.rect())
        _leaf(painter, rect, self.p)
        lit = self.underMouse() or self.hasFocus()
        if lit:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(self.p["mark"]), 1))
            painter.drawRect(rect.adjusted(5.5, 5.5, -5.5, -5.5))
        font = _face(self.p, 15, title=True)
        # Smaller in a narrow column, so the words stay inside the inner rule.
        fit = min(
            1.0,
            (rect.width() - WORDS_AT - 18)
            / QFontMetricsF(font).horizontalAdvance(self.words),
        )
        painter.translate(WORDS_AT, rect.center().y())
        painter.scale(fit, fit)
        _words(
            painter,
            0,
            QRectF(0, -HEIGHT / 2, 0, HEIGHT),
            self.words,
            font,
            self.p["heading" if lit else "label"],
        )
        painter.end()

    def event(self, e: QEvent) -> bool:
        handled = super().event(e)
        if e.type() in (
            QEvent.Type.HoverEnter,
            QEvent.Type.HoverLeave,
            QEvent.Type.FocusIn,
            QEvent.Type.FocusOut,
        ):
            self.update()
        return handled
