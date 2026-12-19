"""The gilt-leaf banners: the state band over a character's
Characteristics, filled while a Virtue's state or a Bjornaer's shape is
held, and under each heartbeast's card, as one button, to take or leave
its form."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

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
GAP = 14


def word_scale(room: float, needed: float) -> float:
    """How far the band's words shrink to fit `room`: never larger, and
    never below nothing, however little room the buttons leave."""
    if needed <= 0:
        return 1.0
    return max(0.0, min(1.0, room / needed))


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


@dataclass(frozen=True)
class Filling:
    """What fills the band for one state or shape held: its title ("In
    Wolf Shape", "Ríastradh") and a note on what it does ("" for none)."""

    title: str
    note: str = ""


class StateBanner(QWidget):
    """The band over the Characteristics, at one height whatever it holds:
    each state or shape held (`held`) on one line, `buttons` at its end, or
    nothing at all while none is held, so entering and leaving move nothing
    on the sheet. In a narrow window the words shrink, the buttons keeping
    the right edge."""

    def __init__(
        self, p: Palette, held: Sequence[Filling], buttons: Sequence[QWidget]
    ) -> None:
        super().__init__()
        self.p = p
        self.held = list(held)
        self.buttons = list(buttons)
        self.setAccessibleName(
            ", ".join(said for f in self.held for said in (f.title, f.note) if said)
        )
        self.setFixedHeight(HEIGHT)
        row = QHBoxLayout(self)
        row.setContentsMargins(L, S, L, S)
        row.addStretch(1)
        for button in self.buttons:
            row.addWidget(button)

    def _spans(self) -> list[tuple[str, QFont, str]]:
        title = _face(self.p, 15, title=True)
        note = _face(self.p, 12, title=False)
        return [
            span
            for f in self.held
            for span in (
                (f.title, title, self.p["heading"]),
                (f.note, note, self.p["foreground"]),
            )
            if span[0]
        ]

    def paintEvent(self, event: QPaintEvent) -> None:
        if not self.held:
            return
        painter = QPainter(self)
        rect = QRectF(self.rect())
        _leaf(painter, rect, self.p)
        spans = self._spans()
        needed = sum(QFontMetricsF(f).horizontalAdvance(s) for s, f, _c in spans)
        needed += GAP * (len(spans) - 1)
        room = (
            min(
                (b.geometry().left() for b in self.buttons if b.isVisible()),
                default=rect.width() - L,
            )
            - WORDS_AT
            - GAP
        )
        fit = word_scale(room, needed)
        if not fit:
            painter.end()
            return
        painter.translate(WORDS_AT, rect.center().y())
        painter.scale(fit, fit)
        x = 0.0
        for said, font, colour in spans:
            x += _words(
                painter, x, QRectF(0, -HEIGHT / 2, 0, HEIGHT), said, font, colour
            )
            x += GAP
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
