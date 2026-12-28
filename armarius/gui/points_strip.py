"""The points of a Creation Worksheet step across its top, side by side: each
budget as its name, what is left of it and a bar, or as words alone where the
window is too short for bars."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPaintEvent
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from ..markup import escape
from ..port import Meter
from .markup_html import to_html
from .plain_text import set_plain_tooltip
from .sheet_parts import TextBlock
from .style.pieces import serif
from .style.tokens import LABEL, VALUE, XS, L, S
from .themes import Palette
from .widgets.layouts import discard, rule


def _said_whole(meter: Meter) -> str:
    return f"{meter.label}: {meter.words}"


class PointsStrip(QWidget):
    """Every budget of a step at once, shown again as they are typed."""

    def __init__(self, p: Palette, *, has_bars: bool) -> None:
        super().__init__()
        self.p = p
        self.bars: list[PointsBar] = []
        self._row = QWidget()
        self._across = QHBoxLayout(self._row)
        self._across.setContentsMargins(0, 0, 0, 0)
        self._across.setSpacing(2 * L)
        self._words = TextBlock("", p)
        self._words.setFont(serif(VALUE, symbols=True))
        column = QVBoxLayout(self)
        column.setContentsMargins(0, XS, 0, 0)
        column.setSpacing(S)
        column.addWidget(self._row)
        column.addWidget(self._words)
        column.addWidget(rule(p))
        self.show_bars(has_bars)

    def show_bars(self, has_bars: bool) -> None:
        self._row.setHidden(not has_bars)
        self._words.setHidden(has_bars)

    def show_meters(self, meters: Sequence[Meter]) -> None:
        for bar in fit_bars(self.bars, meters, partial(PointsBar, p=self.p)):
            self._across.addWidget(bar, 1)
        said: list[str] = []
        for meter in meters:
            words = f"{escape(meter.label)}: [b]{meter.left_words}[/]"
            said.append(f"[$text-error]✘ {words}[/]" if meter.over else words)
        self._words.setText(to_html(" · ".join(said), self.p))
        whole = "\n".join(map(_said_whole, meters))
        set_plain_tooltip(self._words, whole)
        self._words.setAccessibleName(whole)


class MeterBar(QWidget):
    """A budget as a bar that fills as it is spent: in the mark colour while
    some is left, red and marked once it is over, with what it is and the sums
    beside it."""

    HEIGHT = 26
    #: The size of its words, and their colour until it is over.
    WORDS, INK = LABEL, "label"

    def __init__(self, meter: Meter, p: Palette) -> None:
        super().__init__()
        self.p = p
        self.setFixedHeight(self.HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.show_meter(meter)

    def show_meter(self, meter: Meter) -> None:
        self.meter = meter
        set_plain_tooltip(self, _said_whole(meter))
        self.setAccessibleName(_said_whole(meter))
        self.update()

    @property
    def said(self) -> str:
        """Its sums, marked when it is over."""
        return self._marked(self.meter.words)

    def _marked(self, words: str) -> str:
        return f"✘ {words}" if self.meter.over else words

    def shown_label(self) -> str:
        return self.meter.label

    def _places(self) -> tuple[QRectF, QRectF, QRectF]:
        """Where its name, its bar and its words go."""
        whole = QRectF(self.rect())
        name = min(220.0, whole.width() * 0.3)
        words = min(200.0, whole.width() * 0.3)
        track = QRectF(
            name, whole.center().y() - 6, whole.width() - name - words - 12, 12
        )
        return (
            QRectF(0, 0, name - 8, whole.height()),
            track,
            QRectF(track.right() + 12, 0, words, whole.height()),
        )

    def _words_side(self) -> Qt.AlignmentFlag:
        return Qt.AlignmentFlag.AlignLeft

    def paintEvent(self, event: QPaintEvent) -> None:
        meter, p = self.meter, self.p
        name, track, words = self._places()
        middle, round_by = Qt.AlignmentFlag.AlignVCenter, track.height() / 2
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(serif(LABEL, caps=True))
        painter.setPen(QColor(p["label"]))
        painter.drawText(name, middle | Qt.AlignmentFlag.AlignLeft, self.shown_label())
        painter.setFont(serif(self.WORDS, symbols=True))
        painter.setPen(QColor(p["text-error" if meter.over else self.INK]))
        painter.drawText(words, middle | self._words_side(), self.said)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["track"]))
        painter.drawRoundedRect(track, round_by, round_by)
        if meter.spent > 0 or meter.over:
            share = 1.0 if meter.total <= 0 else min(meter.spent / meter.total, 1.0)
            track.setWidth(max(track.width() * share, track.height()))
            painter.setBrush(QColor(p["text-error" if meter.over else "mark"]))
            painter.drawRoundedRect(track, round_by, round_by)
        painter.end()


def fit_bars[Bar: MeterBar](
    bars: list[Bar], meters: Sequence[Meter], make: Callable[[Meter], Bar]
) -> list[Bar]:
    """Show `meters` on `bars`, one each in order, and drop those left over.
    Answers with the bars it had to add, for the caller to place."""
    for bar in bars[len(meters) :]:
        discard(bar)
    del bars[len(meters) :]
    for bar, meter in zip(bars, meters, strict=False):
        bar.show_meter(meter)
    added = [make(meter) for meter in meters[len(bars) :]]
    bars += added
    return added


class PointsBar(MeterBar):
    """A budget on the strip: its name, what is left of it at the right, and
    its bar under them."""

    LINE, TRACK, GAP = 22, 10, 2
    HEIGHT = LINE + GAP + TRACK + GAP
    WORDS, INK = VALUE, "foreground"

    @property
    def said(self) -> str:
        """What is left of it, marked when it is over."""
        return self._marked(self.meter.left_words)

    def shown_label(self) -> str:
        """Its name, cut short where what is left needs the room."""
        words = QFontMetricsF(serif(self.WORDS, symbols=True)).horizontalAdvance(
            self.said
        )
        return QFontMetricsF(serif(LABEL, caps=True)).elidedText(
            self.meter.label, Qt.TextElideMode.ElideRight, self.width() - words - S
        )

    def _places(self) -> tuple[QRectF, QRectF, QRectF]:
        line = QRectF(0, 0, self.width(), self.LINE)
        return line, QRectF(0, self.LINE + self.GAP, self.width(), self.TRACK), line

    def _words_side(self) -> Qt.AlignmentFlag:
        return Qt.AlignmentFlag.AlignRight
