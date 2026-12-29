"""Scores as pictures: a bar beside a number, a row of them under one another,
and the pips of a paper sheet."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QGridLayout, QWidget

from .cards import as_written, card_clicked, card_key
from .plain_text import set_plain_tooltip
from .style.pieces import serif, text
from .style.tokens import HEADING, HINT, VALUE, M, S
from .themes import Palette

#: The score that fills a bar.
REACH = 6


class ScoreBar(QWidget):
    """A score as a bar. From the middle, it goes right for a positive score
    and left for a negative one; else it starts at the left. One that doesn't
    count is dim."""

    def __init__(
        self,
        score: int,
        p: Palette,
        *,
        from_middle: bool = False,
        reach: int = REACH,
        counts: bool = True,
    ) -> None:
        super().__init__()
        self.score, self.p = score, p
        self.from_middle, self.reach, self.counts = from_middle, reach, counts
        self.setFixedHeight(14)
        self.setMinimumWidth(90)

    def paintEvent(self, event: QPaintEvent) -> None:
        p, score = self.p, self.score
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["panel"]))
        painter.drawRoundedRect(QRectF(0, 4, self.width(), 6), 3, 3)
        start = self.width() / 2 if self.from_middle else 0.0
        least = -self.reach if self.from_middle else 0
        share = max(least, min(score, self.reach)) / self.reach
        length = abs(share) * (self.width() - start)
        if length:
            lit = p["mark"] if score > 0 else p["text-error"]
            painter.setBrush(QColor(lit if self.counts else p["dim"]))
            left = start if score > 0 else start - length
            painter.drawRoundedRect(QRectF(left, 4, length, 6), 3, 3)
        if self.from_middle:
            painter.setPen(QPen(QColor(p["rule"]), 1.5))
            painter.drawLine(round(start), 1, round(start), 13)
        painter.end()


def trait_list(
    traits: Sequence[tuple[str, int]],
    p: Palette,
    on_choose: Callable[[int], None] | None = None,
    xp: Sequence[str] = (),
    bands: list[Band] | None = None,
) -> QWidget:
    """Traits as name, score and a bar, one under another. With `on_choose`,
    clicking a row calls it with the row's place and shades the row, whose
    band is put in `bands`. `xp`, one per trait ("" for none), is each trait's
    experience ("18/30"), shown quietly after its bar when any trait has
    some."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(M)
    grid.setVerticalSpacing(S)
    with_xp = any(xp)
    bands = [] if bands is None else bands
    for row, (name, score) in enumerate(traits):
        if on_choose is not None:
            band = Band(name, row, p, partial(_chose, bands, on_choose))
            grid.addWidget(band, row, 0, 1, 4 if with_xp else 3)
            bands.append(band)
        number = text(f"{score:+d}", p["heading"], serif(HEADING, bold=True))
        number.setAlignment(Qt.AlignmentFlag.AlignRight)
        parts: list[QWidget] = [
            as_written(text(name, p["foreground"], serif(VALUE))),
            number,
            ScoreBar(score, p, from_middle=True),
        ]
        if with_xp:
            shown = text(xp[row], p["dim"], serif(HINT))
            shown.setAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            parts.append(shown)
        for column, part in enumerate(parts):
            # Clicks go through to the row's band beneath.
            part.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            grid.addWidget(part, row, column)
    grid.setColumnStretch(2, 1)
    return box


def _chose(bands: Sequence[Band], on_choose: Callable[[int], None], place: int) -> None:
    for band in bands:
        band.set_chosen(band.place == place)
    on_choose(place)


class Band(QWidget):
    """What is behind one trait's row: a click, or Enter or Space once the
    keyboard comes to it, chooses the row, and the chosen row is shaded."""

    def __init__(
        self, name: str, place: int, p: Palette, clicked: Callable[[int], None]
    ) -> None:
        super().__init__()
        self.place, self.p, self.clicked = place, p, clicked
        self.chosen = False
        self.setAccessibleName(name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def set_chosen(self, chosen: bool) -> None:
        if chosen != self.chosen:
            self.chosen = chosen
            self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        card_clicked(event, lambda: self.clicked(self.place))
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not card_key(self, event, lambda: self.clicked(self.place)):
            super().keyPressEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        if not self.chosen:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.p["selection"]))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(-4, -2, 4, 2), 4, 4)
        painter.end()


class Pips(QWidget):
    """Filled and empty pips, as on a paper sheet, set closer together past
    `MOST` so that no number of them outgrows a header."""

    SIZE = 14
    MOST = 10

    def __init__(self, filled: int, total: int, colour: str) -> None:
        super().__init__()
        self.filled, self.total, self.colour = filled, total, colour
        self.step = self.SIZE * min(1, (self.MOST - 1) / max(1, total - 1))
        self.setFixedSize(min(total, self.MOST) * self.SIZE, self.SIZE)
        set_plain_tooltip(self, f"{filled} of {total}")

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(self.colour), 1.2))
        for i in range(self.total):
            if i < self.filled:
                painter.setBrush(QColor(self.colour))
            else:
                painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QRectF(i * self.step + 2, 2, 10, 10))
        painter.end()
