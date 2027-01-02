"""Painted figures for the desktop pages: the Warping and Decrepitude
dials, a laboratory's Characteristics compass rose, seals (aura, Loyalty),
Specialization bars, and labelled facts in the Codex's type.

Each draws one of the core's plain figures (character_sheet.Dial, Fact,
laboratory_sheet.Characteristic...), so what it shows comes
from the core and only the painting is here.
"""

from __future__ import annotations

import html
import math
from collections.abc import Callable, Mapping, Sequence
from typing import Literal

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QPainter,
    QPaintEvent,
    QPen,
    QPolygonF,
    QRadialGradient,
    QShowEvent,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import medallions, references, viewing, world
from ..models import Attitude, Saga, Season
from ..sheets import character as cs
from ..sheets import covenant as cs_cov
from ..sheets import laboratory as cs_lab
from . import motion
from .medallions import figure_medallion, paint_season
from .score_bars import ScoreBar
from .style.paper import lift, shade
from .style.pieces import mix, own_sheet, serif, text
from .style.tokens import HEADING, LABEL, VALUE, XL, XS, L, M, S
from .themes import Palette
from .widgets.layouts import FlowLayout

#: How long a dial takes to wind up to its points, in milliseconds.
WIND_MS = 1100


class Dial(QWidget):
    """A score that rises as points gather. The arc fills with the points
    toward the next score, winding up when first shown, and the notches
    around it are those points, one each, lit as they are gained.
    Compact (set_compact, in a compact header), the ring is smaller and
    the points toward the next score are left to the tooltip."""

    #: The ring, full and compact; the caption is under it. The compact
    #: ring sits low enough for its notches (REACH) to clear the top.
    RING = QRectF(22, 14, 60, 60)
    COMPACT_RING = QRectF(35, 9, 34, 34)
    #: How far a reached notch runs out from the full ring's centre.
    REACH = 43
    #: The dial's height, full and compact; it is always 104 wide.
    HEIGHTS = (104, 64)

    def __init__(self, dial: cs.Dial, caption: str, colour: str, p: Palette) -> None:
        super().__init__()
        self.dial, self.caption, self.colour, self.p = dial, caption, colour, p
        self.shown = 0.0
        self.ring = self.RING
        self.setFixedSize(104, self.HEIGHTS[0])
        points = (
            f"{dial.points} of {dial.span} points to {caption} {dial.score + 1}"
            if dial.span
            else "the highest score"
        )
        self.setToolTip(f"{caption} {dial.score}: {points}")
        #: How far round the arc winds (0 to 1).
        self.wound_to = dial.fraction if dial.points or not dial.span else 0.0
        self._wound = False

    def set_compact(self, compact: bool) -> None:
        """The smaller ring with its caption close under it, or full size."""
        self.ring = self.COMPACT_RING if compact else self.RING
        self.setFixedHeight(self.HEIGHTS[compact])
        self.update()

    def scale(self) -> float:
        """The ring's size against the full ring's: everything drawn round
        it is in proportion."""
        return self.ring.width() / self.RING.width()

    def caption_rect(self) -> QRectF:
        """Where the caption goes: under the ring, closer when compact."""
        full = self.ring == self.RING
        return QRectF(0, self.ring.bottom() + (10 if full else 2), 104, 18)

    def _turn(self, value: float) -> None:
        self.shown = value
        self.update()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._wound:
            self._wound = True
            motion.tween(self, self._turn, WIND_MS, name="wind", end=self.wound_to)

    def _pen(self, colour: QColor | str, width: float) -> QPen:
        pen = QPen(QColor(colour), width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        return pen

    def paintEvent(self, event: QPaintEvent) -> None:
        p, d = self.p, self.dial
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        ring, scale = self.ring, self.scale()
        full = ring == self.RING
        # A 240-degree arc open at the bottom; angles are in 1/16 degrees,
        # counter-clockwise from three o'clock. The track is a thin line
        # under the fill's band: they sit near one lightness on a light
        # page, so width tells them apart.
        painter.setPen(self._pen(p["track"], 2))
        painter.drawArc(ring, 210 * 16, -240 * 16)
        if self.shown > 0:
            painter.setPen(self._pen(self.colour, 7))
            painter.drawArc(ring, 210 * 16, round(-240 * 16 * self.shown))
        # A notch for each point the next score needs, outside the ring.
        centre = ring.center()
        for i in range(d.span):
            angle = 210 - 240 * (i + 0.5) / d.span
            painter.save()
            painter.translate(centre)
            painter.rotate(-angle)
            reached = i < d.points
            colour = self.colour if reached else QColor(p["track"])
            width = 2.5 if d.span <= 20 else 1.5
            painter.setPen(self._pen(colour, width if reached else width * 0.6))
            painter.drawLine(
                QPointF(38 * scale, 0),
                QPointF((self.REACH if reached else 41) * scale, 0),
            )
            painter.restore()
        painter.setPen(QColor(p["foreground"]))
        painter.setFont(serif(round(19 * scale), bold=True))
        painter.drawText(ring, Qt.AlignmentFlag.AlignCenter, str(d.score))
        painter.setPen(QColor(p["label"]))
        if full:
            painter.setFont(serif(8.5))
            points = f"{d.points}/{d.span}" if d.span else "—"
            painter.drawText(
                QRectF(22, 58, 60, 14), Qt.AlignmentFlag.AlignCenter, points
            )
        painter.setFont(serif(10, caps=True))
        painter.drawText(
            self.caption_rect(), Qt.AlignmentFlag.AlignCenter, self.caption
        )
        painter.end()


def linked_value(
    fact: cs.Fact, p: Palette, follow: Callable[[references.Ref], None]
) -> QLabel:
    """A fact's value with each record it names a link in the primary ink
    (a rubric), which `follow` opens."""
    by_href: dict[str, references.Ref] = {}
    parts: list[str] = []
    for words, found in references.segments(fact.value, fact.refs):
        if found is None:
            parts.append(html.escape(words))
            continue
        href = f"{found.kind}/{len(by_href)}"
        by_href[href] = found
        parts.append(
            f'<a href="{href}" style="color:{p["primary"]}; '
            f'text-decoration:underline">{html.escape(words)}</a>'
        )
    label = text("".join(parts), p["foreground"], serif(VALUE), wrap=True)
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setCursor(Qt.CursorShape.PointingHandCursor)
    label.setToolTip("Open " + ", ".join(r.name for r in by_href.values()))
    label.linkActivated.connect(
        lambda href: follow(by_href[href]) if href in by_href else None
    )
    return label


def fact_grid(
    facts: Sequence[cs.Fact],
    p: Palette,
    columns: int = 3,
    beside: Mapping[str, QWidget] | None = None,
    follow: Callable[[references.Ref], None] | None = None,
) -> QWidget:
    """Facts as small-caps labels over their values in the book face; a
    value not set is a dim dash, so the ones that are stand out. A widget
    in `beside`, by a fact's label, sits just after its value (a button
    that opens what it names). Given `follow`, the records a value names
    are links that open them."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(XL)
    grid.setVerticalSpacing(S)
    # A record the reader may not know of is named nowhere (viewing.facts).
    for i, fact in enumerate(viewing.facts(facts)):
        cell = QWidget()
        stack = QVBoxLayout(cell)
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(0)
        stack.addWidget(text(fact.label, p["label"], serif(LABEL, caps=True)))
        extra = (beside or {}).get(fact.label)
        if fact.missing:
            value = text("—", p["dim"], serif(VALUE))
        elif follow is not None and fact.refs:
            value = linked_value(fact, p, follow)
        else:
            # A value with a button after it keeps to one line, beside it.
            value = text(fact.value, p["foreground"], serif(VALUE), wrap=extra is None)
        if extra is not None and not fact.missing:
            line = QHBoxLayout()
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(S)
            line.addWidget(value)
            line.addWidget(extra, 0, Qt.AlignmentFlag.AlignVCenter)
            line.addStretch(1)
            stack.addLayout(line)
        else:
            stack.addWidget(value)
        stack.addStretch(1)
        grid.addWidget(cell, i // columns, i % columns)
    for column in range(columns):
        grid.setColumnStretch(column, 1)
    return box


class LedgerFigure(QWidget):
    def __init__(
        self,
        label: str,
        total: str,
        lines: Sequence[cs.Fact],
        p: Palette,
    ) -> None:
        super().__init__()
        self.label, self.total, self.lines = label, total, tuple(lines)
        self.p = p
        stack = QVBoxLayout(self)
        stack.setContentsMargins(0, 0, 0, XS)
        stack.setSpacing(XS)
        title = text(label, p["label"], serif(LABEL, caps=True))
        stack.addWidget(title)
        width = math.ceil(QFontMetricsF(title.font()).horizontalAdvance(label))
        self._names: list[QLabel] = []
        for line in self.lines:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            named = text(line.label, p["label"], serif(VALUE, italic=True))
            row.addWidget(named)
            row.addStretch(1)
            row.addWidget(text(line.value, p["foreground"], serif(VALUE, italic=True)))
            stack.addLayout(row)
            self._names.append(named)
        stack.addSpacing(XS)
        self._total = text(total, p["foreground"], serif(VALUE))
        self._total.setAlignment(Qt.AlignmentFlag.AlignRight)
        stack.addWidget(self._total)
        metrics = QFontMetricsF(self._total.font())
        self.total_width = math.ceil(metrics.horizontalAdvance(total))
        self.rule_width = max(
            math.ceil(metrics.horizontalAdvance("00000")), self.total_width
        )
        self.setFixedWidth(max(width, self.rule_width))

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        right = self.width()
        painter.setPen(QPen(shade(self.p["rule"], 110), 0.8))
        for named in self._names:
            y = named.geometry().bottom() + XS / 2
            painter.drawLine(QPointF(0, y), QPointF(right, y))
        painter.setPen(QPen(shade(self.p["rule"], 230), 1))
        left = right - self.rule_width
        total = self._total.geometry()
        for y in (total.top() - XS / 2, total.bottom() + 2, total.bottom() + 5):
            painter.drawLine(QPointF(left, y), QPointF(right, y))


def ledger_grid(
    facts: Sequence[cs_cov.Reckoned],
    p: Palette,
    columns: int = 3,
) -> QWidget:
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(XL)
    grid.setVerticalSpacing(S)
    for i, fact in enumerate(facts):
        figure = LedgerFigure(fact.label, fact.value, fact.lines, p)
        grid.addWidget(
            figure,
            i // columns,
            i % columns,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
        )
    for column in range(columns):
        grid.setColumnStretch(column, 1)
    return box


class FactPair(QLabel):
    """One of a card's facts on one line: its label in small capitals, then
    its value; a value not set is a dim dash. A value longer than the card
    is wide wraps, but non-breaking spaces hold the label and the value's
    first word together, so a label never ends a line alone. A value of
    several lines keeps its breaks."""

    def __init__(self, fact: cs.Fact, p: Palette) -> None:
        self.fact_label = fact.label
        shown = (
            f'<span style="color:{p["dim"]}">—</span>'
            if fact.missing
            else html.escape(fact.value).replace("\n", "<br>")
        )
        label = html.escape(fact.label).replace(" ", "&nbsp;")
        super().__init__(
            f'<span style="font-size:{LABEL.size}pt; font-variant:small-caps;'
            f' color:{p["label"]}">{label}</span>&nbsp;&nbsp;{shown}'
        )
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setFont(serif(VALUE))
        self.setStyleSheet(
            own_sheet(f"color:{p['foreground']}; background:transparent")
        )
        self.setWordWrap(True)
        self._measured: tuple[tuple[str, str], int] = (("", ""), 0)

    def _one_line(self) -> int:
        """The pair's width on one line, worked out again only when its
        font or words have changed: the layout asks for the size hint on
        every pass."""
        drawn = (self.font().key(), self.text())
        if self._measured[0] != drawn:
            document = QTextDocument()
            document.setDefaultFont(self.font())
            document.setDocumentMargin(0)
            document.setHtml(self.text())
            self._measured = (drawn, math.ceil(document.idealWidth()))
        return self._measured[1]

    def sizeHint(self) -> QSize:
        """As wide as the pair on one line (a wrapping label would ask for
        less, and wrap the pair sooner than it must)."""
        margins = self.contentsMargins()
        width = self._one_line() + margins.left() + margins.right()
        return QSize(width, self.heightForWidth(width))


def card_facts(facts: Sequence[cs.Fact], p: Palette) -> QWidget:
    """A card's facts as label–value pairs along the line, a pair going
    whole to the next line when it won't fit (the widget tree's
    FlowLayout); a page's header and chapters keep `fact_grid`."""
    box = QWidget()
    flow = FlowLayout(box, spacing=L, row_spacing=XS)
    flow.setContentsMargins(0, 0, 0, 0)
    # A record the reader may not know of is named nowhere (viewing.facts).
    for fact in viewing.facts(facts):
        flow.addWidget(FactPair(fact, p))
    return box


class CordFigure(QWidget):
    """A Cord of the bond as a twisted cord of its `metal` with a knot for
    each point of its score: tied knots shine, the cord beyond them is
    still bare thread."""

    TOP = 5
    HEIGHT = 34

    def __init__(self, score: int, metal: str, p: Palette) -> None:
        super().__init__()
        self.score, self.metal, self.p = score, metal, p
        self.setFixedHeight(self.HEIGHT)
        self.setMinimumWidth(160)
        self.setToolTip(f"{score} of {self.TOP}")

    def knots(self) -> list[float]:
        step = (self.width() - 16) / self.TOP
        return [8 + step * (i + 0.5) for i in range(self.TOP)]

    def paintEvent(self, event: QPaintEvent) -> None:
        p, metal = self.p, self.metal
        dark, light = p["binding-ink"], p["binding-light"]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        knots = self.knots()
        middle = self.HEIGHT / 2
        tied = knots[self.score - 1] if self.score else 0.0
        # Two strands twisted round each other: metal as far as the last
        # knot tied, bare thread after it.
        for phase, shade_to in ((math.pi, dark), (0.0, light)):
            strand = [
                QPointF(x, middle + 3.5 * math.sin(x / 5 + phase))
                for x in range(4, self.width() - 3)
            ]
            for points, reached in (
                ([q for q in strand if q.x() <= tied], True),
                ([q for q in strand if q.x() >= tied], False),
            ):
                if len(points) < 2:
                    continue
                colour = mix(metal, shade_to, 0.35) if reached else QColor(p["rule"])
                painter.setPen(QPen(colour, 2.6 if reached else 1.4))
                painter.drawPolyline(QPolygonF(points))
        for i, x in enumerate(knots):
            centre = QPointF(x, middle)
            if i < self.score:
                shine = QRadialGradient(QPointF(x - 2, middle - 2), 8)
                shine.setColorAt(0, mix(metal, light, 0.6))
                shine.setColorAt(0.5, QColor(metal))
                shine.setColorAt(1, mix(metal, dark, 0.4))
                painter.setPen(QPen(mix(metal, dark, 0.5), 1))
                painter.setBrush(shine)
                painter.drawEllipse(centre, 7.5, 7.5)
            else:
                painter.setPen(QPen(QColor(p["rule"]), 1.2))
                painter.setBrush(QColor(p["panel"]))
                painter.drawEllipse(centre, 4.5, 4.5)
        painter.end()


class CompassRose(QWidget):
    """A laboratory's eight Characteristics as the rose of a sea chart:
    a point each, as long as its score, in the mark colour when it adds
    and red when it takes away, inside a ruled ring with the dotted circle at 0.
    Scales with its width up to 300 × 244 px, dropping the rim names below
    NAME_THRESHOLD."""

    REACH = 6  # the score at the rim, either way
    FULL_WIDTH = 300
    FULL_HEIGHT = 244
    MIN_WIDTH = 120
    NAME_THRESHOLD = 200
    CENTRE, RADIUS = QPointF(150, 122), 70.0

    def __init__(self, rows: Sequence[cs_lab.Characteristic], p: Palette) -> None:
        super().__init__()
        self.rows, self.p = rows, p
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setMaximumSize(self.FULL_WIDTH, self.FULL_HEIGHT)
        self.setToolTip("\n".join(f"{row.name} {row.total:+d}" for row in rows))

    def shows_names(self) -> bool:
        """Whether the rose is wide enough to paint the eight names round its rim."""
        return self.width() >= self.NAME_THRESHOLD

    def sizeHint(self) -> QSize:
        return QSize(self.FULL_WIDTH, self.FULL_HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(self.MIN_WIDTH, self.heightForWidth(self.MIN_WIDTH))

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        clamped = min(max(width, self.MIN_WIDTH), self.FULL_WIDTH)
        return round(clamped * self.FULL_HEIGHT / self.FULL_WIDTH)

    def _length(self, value: float) -> float:
        """How far a point reaches: a stub at -REACH, the rim at +REACH."""
        clamped = max(-self.REACH, min(value, self.REACH))
        return self.RADIUS * (0.3 + 0.7 * (clamped + self.REACH) / (2 * self.REACH))

    def _at(self, degrees: float, distance: float) -> QPointF:
        angle = math.radians(degrees - 90)
        c = self.CENTRE
        return QPointF(
            c.x() + math.cos(angle) * distance, c.y() + math.sin(angle) * distance
        )

    def paintEvent(self, event: QPaintEvent) -> None:
        p = self.p
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale = min(self.width() / self.FULL_WIDTH, self.height() / self.FULL_HEIGHT)
        painter.translate(
            (self.width() - self.FULL_WIDTH * scale) / 2,
            (self.height() - self.FULL_HEIGHT * scale) / 2,
        )
        painter.scale(scale, scale)
        c, r = self.CENTRE, self.RADIUS
        ink = QColor(p["rule"])
        # The ring: two circles with a tick every 10 degrees between them,
        # and the rhumb lines, sixteen of them, out to it.
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(ink, 1))
        for ring in (r + 6, r + 11):
            painter.drawEllipse(c, ring, ring)
        for degrees in range(0, 360, 10):
            painter.drawLine(self._at(degrees, r + 6), self._at(degrees, r + 11))
        faint = QColor(ink)
        faint.setAlpha(140)
        painter.setPen(QPen(faint, 0.8))
        for i in range(16):
            painter.drawLine(c, self._at(i * 22.5, r + 6))
        zero = self._length(0)
        painter.setPen(QPen(ink, 1, Qt.PenStyle.DotLine))
        painter.drawEllipse(c, zero, zero)
        # The points, each in two halves, the darker one clockwise.
        n = len(self.rows)
        for i, row in enumerate(self.rows):
            degrees = 360 * i / n
            colour = p["text-error"] if row.total < 0 else p["mark"]
            tip = self._at(degrees, self._length(row.total))
            left = self._at(degrees - 360 / (2 * n), r * 0.24)
            right = self._at(degrees + 360 / (2 * n), r * 0.24)
            painter.setPen(QPen(mix(colour, p["foreground"], 0.35), 0.8))
            painter.setBrush(mix(colour, p["surface"], 0.55))
            painter.drawPolygon(QPolygonF([c, left, tip]))
            painter.setBrush(QColor(colour))
            painter.drawPolygon(QPolygonF([c, tip, right]))
        # The boss at the centre.
        painter.setPen(QPen(QColor(p["accent"]), 1.5))
        painter.setBrush(QColor(p["surface"]))
        painter.drawEllipse(c, 7, 7)
        painter.setBrush(QColor(p["heading"]))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(c, 2.5, 2.5)
        if self.shows_names():
            # The names outside the ring.
            painter.setFont(serif(9, caps=True))
            painter.setPen(QColor(p["label"]))
            for i, row in enumerate(self.rows):
                at = self._at(360 * i / n, r + 30)
                painter.drawText(
                    QRectF(at.x() - 55, at.y() - 8, 110, 16),
                    Qt.AlignmentFlag.AlignCenter,
                    row.name,
                )
        painter.end()


class Seal(QWidget):
    """A figure as a wax seal in `colour`: the value in the middle, the
    caption under it. A laboratory's or covenant's aura, a covenant's
    Loyalty. A subclass draws another face in the same place by overriding
    `face`, so whatever stands in a row of seals lines up with them."""

    #: Where the seal's disc sits, full and compact (set_compact, in a
    #: compact record header); the caption is under it.
    DISC = QRectF(18, 6, 68, 68)
    COMPACT_DISC = QRectF(30, 2, 44, 44)
    #: The seal's height, full and compact; it is always 104 wide.
    HEIGHTS = (104, 64)

    def __init__(
        self, value: str, caption: str, colour: str, tooltip: str, p: Palette
    ) -> None:
        super().__init__()
        self.value, self.caption, self.colour, self.p = value, caption, colour, p
        self.disc = self.DISC
        self.setFixedSize(104, self.HEIGHTS[0])
        self.setToolTip(tooltip)
        # The figure is painted, so it is named in words too ("Magic Aura 4"):
        # the page read as text finds it.
        self.setAccessibleName(f"{caption} {value}".strip())
        self.setAccessibleDescription(tooltip)
        lift(self, p, blur=12, drop=2)

    def set_compact(self, compact: bool) -> None:
        """The seal smaller, its caption close under it, or full size."""
        self.disc = self.COMPACT_DISC if compact else self.DISC
        self.setFixedHeight(self.HEIGHTS[compact])
        self.update()

    def caption_rect(self) -> QRectF:
        """Where the caption goes: under the disc, closer when compact."""
        gap = 4 if self.disc == self.DISC else 2
        return QRectF(0, self.disc.bottom() + gap, 104, 16)

    def paintEvent(self, event: QPaintEvent) -> None:
        p = self.p
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.face(painter, self.disc)
        painter.setPen(QColor(p["label"]))
        painter.setFont(serif(10, caps=True))
        painter.drawText(
            self.caption_rect(), Qt.AlignmentFlag.AlignCenter, self.caption
        )
        painter.end()

    def face(self, painter: QPainter, seal: QRectF) -> None:
        """The wax disc with the value in it."""
        p = self.p
        colour = QColor(self.colour)
        painter.setPen(QPen(colour, 2))
        painter.setBrush(mix(p["surface"], colour.name(), 0.18))
        painter.drawEllipse(seal)
        painter.setPen(QPen(colour, 1, Qt.PenStyle.DotLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(seal.adjusted(6, 6, -6, -6))
        painter.setPen(QColor(p["foreground"]))
        # 22 pt in the full disc, smaller with a compact one.
        painter.setFont(
            serif(round(22 * seal.height() / self.DISC.height()), bold=True)
        )
        painter.drawText(seal, Qt.AlignmentFlag.AlignCenter, self.value)


class SeasonSeal(Seal):
    """A season's medallion in the saga's set where a seal's disc would
    be, with the season's name under it: a covenant's own season beside
    its aura and Loyalty."""

    def __init__(
        self, saga: Saga, season: Season | Literal[""], tooltip: str, p: Palette
    ) -> None:
        super().__init__("", season, p["label"], tooltip, p)
        self.setAccessibleName(tooltip if season else "No covenant season")
        self.saga = saga
        self.season: Season | Literal[""] = season

    def face(self, painter: QPainter, seal: QRectF) -> None:
        # Every set stays within 1.06 r of its centre up and down, so this
        # radius fills the disc; the illuminated set's ivy (1.47 r to the
        # sides) still fits the seal's width.
        paint_season(
            painter,
            self.saga,
            seal.center(),
            seal.height() / 2 / 1.06,
            self.season,
            self.saga.current_year,
            self.p,
        )


class FigureSeal(Seal):
    """A figure as a numbered medallion in the saga's set, drawn wholly in
    `colour`, so the colour carries the figure's meaning (an aura's realm,
    whether Loyalty is high or low) and not the season."""

    def __init__(
        self,
        saga: Saga,
        value: str,
        caption: str,
        colour: str,
        tooltip: str,
        p: Palette,
    ) -> None:
        super().__init__(value, caption, colour, tooltip, p)
        self.saga = saga

    def face(self, painter: QPainter, seal: QRectF) -> None:
        figure_medallion(
            painter,
            medallions.chosen(self.saga),
            seal.center(),
            seal.height() / 2 / 1.06,
            self.value,
            QColor(self.colour),
            self.saga.current_year,
            self.p,
        )


def compact_figures(header: QWidget, compact: bool) -> None:
    """Draw every seal and dial in `header` compact or full."""
    for seal in header.findChildren(Seal):
        seal.set_compact(compact)
    for dial in header.findChildren(Dial):
        dial.set_compact(compact)


def aura_seal(saga: Saga, aura: cs_lab.Aura, p: Palette) -> Seal:
    """An aura (a laboratory's or a covenant's) as a medallion in its
    realm's colour."""
    working = (
        f"{aura.covenant} from the covenant, {aura.modifier:+d} {aura.modifier_from}"
    )
    return FigureSeal(
        saga,
        str(aura.total),
        f"{aura.realm} Aura",
        p[f"realm-{aura.realm}"],
        f"{aura.realm} aura {aura.total}: {working}"
        + (f"\n{aura.note}" if aura.note else ""),
        p,
    )


def loyalty_seal(saga: Saga, loyalty: cs_cov.Loyalty, p: Palette) -> Seal:
    """A covenant's prevailing Loyalty as a medallion in the theme's
    Loyalty colours above and below zero, plain at zero."""
    score = loyalty.score
    tone = "loyalty-high" if score > 0 else "loyalty-low" if score < 0 else "label"
    return FigureSeal(
        saga,
        f"{score:+d}" if score else "0",
        "Loyalty",
        p[tone],
        f"Prevailing Loyalty {score:+d} ({loyalty.points} Loyalty Points)",
        p,
    )


def attitude_seal(attitude: Attitude | None, p: Palette) -> Seal:
    """An attitude toward a player covenant as a seal: the score, its word
    under it, in its colour; the reasons behind it in the tooltip."""
    score = world.attitude_score(attitude)
    return Seal(
        world.signed(score),
        world.attitude_word(score),
        p[world.attitude_colour(score)],
        world.attitude_working(attitude),
        p,
    )


def bar_list(
    rows: Sequence[tuple[str, int, bool]],
    p: Palette,
    on_choose: Callable[[int], None] | None = None,
    reach: int = 6,
) -> QWidget:
    """Names with a score and a bar from the left, one under another; a
    row that doesn't count is dimmed. Clicking a name calls `on_choose`
    with its row."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(M)
    grid.setVerticalSpacing(S)
    for row, (name, score, counts) in enumerate(rows):
        ink = p["foreground"] if counts else p["dim"]
        label = text(name, ink, serif(VALUE))
        if on_choose is not None:
            label.setCursor(Qt.CursorShape.PointingHandCursor)
            label.mousePressEvent = lambda _event, row=row: on_choose(row)
        grid.addWidget(label, row, 0)
        number = text(
            f"{score:+d}",
            p["heading"] if counts else p["dim"],
            serif(HEADING, bold=True),
        )
        number.setAlignment(Qt.AlignmentFlag.AlignRight)
        grid.addWidget(number, row, 1)
        grid.addWidget(ScoreBar(score, p, reach=reach, counts=counts), row, 2)
    grid.setColumnStretch(2, 1)
    return box
