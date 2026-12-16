"""Painted figures for the desktop pages: the Warping and Decrepitude
dials, Personality Trait bars, the wound track and the Fatigue ladder,
a laboratory's Characteristics compass rose, seals (aura, Loyalty),
Specialization bars, a library's book spines, and labelled facts and prose
in the Codex's type.

Each draws one of the core's plain figures (character_sheet.Dial, Fact,
WoundBand, laboratory_sheet.Characteristic...), so what it shows comes
from the core and only the painting is here.
"""

from __future__ import annotations

import html
import math
import random
from collections.abc import Callable, Mapping, Sequence
from typing import Literal

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QEnterEvent,
    QFontMetricsF,
    QHelpEvent,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPolygonF,
    QRadialGradient,
    QResizeEvent,
    QShowEvent,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from .. import artwork, health_edits, medallions, references, viewing, world
from ..markup import a_or_an, markdown_text
from ..models import Attitude, Saga, Season
from ..sheets import character as cs
from ..sheets import covenant as cs_cov
from ..sheets import laboratory as cs_lab
from ..style import palettes as pal
from . import motion, pictures
from .markup_html import to_html
from .medallions import figure_medallion, paint_season
from .style.flourish import alpha
from .style.paper import lift, shade
from .style.pieces import initial_letter, own_sheet
from .style.tokens import HEADING, HINT, LABEL, VALUE, XL, XS, L, M, S
from .themes import Palette
from .widgets import FlowLayout, mix, serif, text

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
        painter.setPen(QPen(alpha(self.p["rule"], 110), 0.8))
        for named in self._names:
            y = named.geometry().bottom() + XS / 2
            painter.drawLine(QPointF(0, y), QPointF(right, y))
        painter.setPen(QPen(alpha(self.p["rule"], 230), 1))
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


#: The shortest text that opens with a drop cap, in characters: a line or
#: two ("A nice place") reads better plain.
DROP_CAP_LENGTH = 120


def prose(words: str, p: Palette, *, initial: bool = True) -> QWidget:
    """Free text in the book face, with its formatting (markdown_text),
    opening with a rubricated initial that hangs beside it, as the
    character's name does, when it opens with a letter and is
    DROP_CAP_LENGTH long or more; nothing recorded is a dim italic line."""
    if not words.strip():
        return text("Nothing recorded yet.", p["dim"], serif(VALUE, italic=True))
    initial = initial and words[:1].isalpha() and len(words.strip()) >= DROP_CAP_LENGTH
    shown = markdown_text(words[1:] if initial else words)
    body = text(to_html(shown, p), p["foreground"], serif(VALUE), wrap=True)
    body.setTextFormat(Qt.TextFormat.RichText)
    body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    if not initial:
        return body
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(XS)
    row.addWidget(initial_letter(words[0], p, 30), 0, Qt.AlignmentFlag.AlignTop)
    row.addWidget(body, 1, Qt.AlignmentFlag.AlignTop)
    return box


class TraitBar(QWidget):
    """A Personality Trait or Reputation's score as a bar out from the
    middle: right for a positive score, left for a negative."""

    REACH = 6  # the score that fills a side

    def __init__(self, score: int, p: Palette) -> None:
        super().__init__()
        self.score, self.p = score, p
        self.setFixedHeight(14)
        self.setMinimumWidth(90)

    def paintEvent(self, event: QPaintEvent) -> None:
        p = self.p
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(0, 4, self.width(), 6)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["panel"]))
        painter.drawRoundedRect(track, 3, 3)
        middle = track.center().x()
        share = min(abs(self.score), self.REACH) / self.REACH * track.width() / 2
        if self.score:
            colour = p["mark"] if self.score > 0 else p["text-error"]
            left = middle if self.score > 0 else middle - share
            painter.setBrush(QColor(colour))
            painter.drawRoundedRect(QRectF(left, 4, share, 6), 3, 3)
        painter.setPen(QPen(QColor(p["rule"]), 1.5))
        painter.drawLine(round(middle), 1, round(middle), 13)
        painter.end()


def trait_list(
    traits: Sequence[tuple[str, int]],
    p: Palette,
    on_choose: Callable[[int], None] | None = None,
    xp: Sequence[str] = (),
) -> QWidget:
    """Traits as name, score and a bar, one under another. With
    `on_choose`, clicking a row chooses it (its index) and outlines it.
    `xp`, one per trait ("" for none), is each trait's experience ("18/30"),
    shown quietly after its bar when any trait has some."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(M)
    grid.setVerticalSpacing(S)
    if not traits:
        grid.addWidget(
            text("None recorded.", p["dim"], serif(VALUE, italic=True)), 0, 0
        )
    with_xp = any(xp)
    rows: list[_TraitRow] = []
    for row, (name, score) in enumerate(traits):
        if on_choose is not None:
            band = _TraitRow(row, p, lambda index: _chose(rows, index, on_choose))
            grid.addWidget(band, row, 0, 1, 4 if with_xp else 3)
            rows.append(band)
        label = text(name, p["foreground"], serif(VALUE))
        number = text(f"{score:+d}", p["heading"], serif(HEADING, bold=True))
        number.setAlignment(Qt.AlignmentFlag.AlignRight)
        bar = TraitBar(score, p)
        parts: list[QWidget] = [label, number, bar]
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


def _chose(rows: Sequence[_TraitRow], index: int, on_choose: Callable[[int], None]):
    for row in rows:
        row.chosen = row.index == index
        row.update()
    on_choose(index)


class _TraitRow(QWidget):
    """The band behind one trait's row: clicking it chooses the row, and
    the chosen row is shaded."""

    def __init__(self, index: int, p: Palette, clicked: Callable[[int], None]):
        super().__init__()
        self.index, self.p, self.clicked = index, p, clicked
        self.chosen = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.clicked(self.index)
        super().mousePressEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        if not self.chosen:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.p["selection"]))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(-4, -2, 4, 2), 4, 4)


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


def _released_inside(
    widget: QWidget, event: QMouseEvent, release: Callable[[QMouseEvent], None]
) -> bool:
    """Hand the release `event` to Qt (`release`, the base class's), then
    say whether it ends a click on `widget`: let go inside it. The caller
    fires its click after, last, as that redraws the page, widget and all."""
    release(event)
    return widget.rect().contains(event.position().toPoint())


class WoundBox(QWidget):
    """One wound band's box: filled in the band's colour when there is a
    wound of that kind, with the count when there is more than one.

    Given `on_click` (a Direct edit), a click on the box asks for one more
    (True); on a box with wounds, hovering draws a − badge at its corner,
    and a click on it or a right-click anywhere asks to heal one (False).
    Every click counts, both of a double-click too, as quick clicks do.

    A box that `marks` a state (Incapacitated, Dead) is marked or not: a
    click asks to mark or clear it (True), with no badge and nothing on
    the right button; a double-click counts once, so it doesn't mark and
    clear at once.
    """

    #: The box, and the − badge over its top right corner.
    frame = QRectF(6, 6, 22, 22)
    badge = QRectF(22, 0, 12, 12)

    def __init__(
        self,
        name: str,
        count: int,
        colour: str,
        p: Palette,
        on_click: Callable[[bool], None] | None = None,
        marks: str = "",
    ) -> None:
        super().__init__()
        self.name, self.count, self.colour, self.p = name, count, colour, p
        self.on_click, self.marks = on_click, marks
        #: The pointer is over the box (so the badge shows), or the badge.
        self.hovered = self.on_badge = False
        #: The press now held is a double-click's second (a marked box
        #: takes only its first).
        self.doubled = False
        self.setFixedSize(34, 30)
        if on_click is not None:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            if not marks:
                self.setToolTip(f"Add {a_or_an(name)} wound")
            elif count:
                self.setToolTip(f"Clear {marks}")
            else:
                self.setToolTip(f"Mark as {marks}")
            self.setMouseTracking(True)
            # No menu from the page behind: the right button heals, or does
            # nothing on a marked box.
            self.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)

    @property
    def heals(self) -> bool:
        """Whether the box offers to heal one (it takes clicks, counts its
        wounds and has one to heal): the − badge is drawn only then."""
        return self.on_click is not None and not self.marks and self.count > 0

    def _at_badge(self, at: QPointF) -> bool:
        # Only a badge that is drawn heals: without a pointer over the box
        # (a tap, or the box just redrawn) its corner adds, as it shows.
        return self.hovered and self.heals and self.badge.contains(at)

    def tip_at(self, at: QPoint) -> str:
        """The tooltip at `at`: heal on the badge, add elsewhere."""
        if self._at_badge(QPointF(at)):
            return f"Heal {a_or_an(self.name)} wound"
        return self.toolTip()

    def event(self, event: QEvent) -> bool:
        if (
            event.type() == QEvent.Type.ToolTip
            and isinstance(event, QHelpEvent)
            and self.on_click is not None
        ):
            QToolTip.showText(event.globalPos(), self.tip_at(event.pos()), self)
            return True
        return super().event(event)

    def _pointer_at(self, at: QPointF) -> None:
        """The pointer is over the box at `at`: show the badge, lit when
        the pointer is on it."""
        on_badge = self.badge.contains(at)
        if not self.hovered or on_badge != self.on_badge:
            # A new tooltip for the new part, when the pointer rests.
            self.hovered, self.on_badge = True, on_badge
            QToolTip.hideText()
            self.update()

    def enterEvent(self, event: QEnterEvent) -> None:
        super().enterEvent(event)
        self._pointer_at(event.position())

    def leaveEvent(self, event: QEvent) -> None:
        super().leaveEvent(event)
        self.hovered = self.on_badge = False
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        super().mouseMoveEvent(event)
        # Also where no Enter came, as when the page redrew under it.
        self._pointer_at(event.position())

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        super().mouseDoubleClickEvent(event)
        # A marked box toggles once for a double-click, not on and off.
        self.doubled = bool(self.marks)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        inside = _released_inside(self, event, super().mouseReleaseEvent)
        at = event.position()
        doubled, self.doubled = self.doubled, False
        if self.on_click is None or doubled or not inside:
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.on_click(not self._at_badge(at))
        elif event.button() == Qt.MouseButton.RightButton and self.heals:
            self.on_click(False)

    def paintEvent(self, event: QPaintEvent) -> None:
        p = self.p
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(self.colour), 1.5))
        painter.setBrush(QColor(self.colour) if self.count else Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(self.frame, 4, 4)
        if self.count > 1:
            painter.setPen(QColor(p["background"]))
            painter.setFont(serif(11, bold=True))
            painter.drawText(self.frame, Qt.AlignmentFlag.AlignCenter, str(self.count))
        if self.hovered and self.heals:
            ink = p["foreground"] if self.on_badge else p["label"]
            painter.setPen(QPen(QColor(p["background"]), 1.5))
            painter.setBrush(QColor(ink))
            painter.drawEllipse(self.badge.adjusted(0.75, 0.75, -0.75, -0.75))
            middle = self.badge.center()
            painter.setPen(QPen(QColor(p["background"]), 1.8))
            painter.drawLine(
                QPointF(middle.x() - 3, middle.y()), QPointF(middle.x() + 3, middle.y())
            )
        painter.end()


class WoundTrack(QWidget):
    """The Damage Table as a row of boxes, worse to the right: each with
    the damage that causes it and its penalty. A `clickable` track (a
    Direct edit) says by `wound_clicked` which box was clicked, by the
    wound's name as shown (Light), and whether to add one (True) or heal
    one (False), for the counted wounds (sheets.character's
    COUNTED_WOUNDS); and by `mark_clicked` which marked one
    (Incapacitating, Dead: health_edits.MARKED_WOUNDS) was clicked, to
    mark or clear.
    The page decides what each does."""

    wound_clicked = Signal(str, bool)
    mark_clicked = Signal(str)

    def __init__(
        self, bands: Sequence[cs.WoundBand], p: Palette, clickable: bool = False
    ) -> None:
        super().__init__()
        self.clickable = clickable
        self._boxes: dict[str, WoundBox] = {}
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(M)
        for i, band in enumerate(bands):
            colour = mix(p["text-warning"], p["text-error"], i / max(len(bands) - 1, 1))
            marked = health_edits.MARKED_WOUNDS.get(band.name)
            box = WoundBox(
                band.name,
                band.count,
                colour.name(),
                p,
                self._on_click(band.name) if clickable else None,
                marked.state if marked else "",
            )
            self._boxes[band.name] = box
            cell = QVBoxLayout()
            cell.setSpacing(XS)
            cell.addWidget(box, 0, Qt.AlignmentFlag.AlignHCenter)
            name = text(band.name, p["foreground"], serif(LABEL, caps=True))
            name.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cell.addWidget(name)
            damage = f"{band.low}–{band.high}" if band.high else f"{band.low}+"
            penalty = f"  ·  {band.penalty:+d}" if band.penalty is not None else ""
            figures = text(damage + penalty, p["label"])
            figures.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cell.addWidget(figures)
            row.addLayout(cell)
        row.addStretch(1)

    def _on_click(self, name: str) -> Callable[[bool], None] | None:
        """What a click on the box of the wound `name` says: which signal,
        or None for a wound that takes no clicks."""
        if name in health_edits.MARKED_WOUNDS:
            return lambda _: self.mark_clicked.emit(name)
        if name in cs.COUNTED_WOUNDS:
            return lambda add: self.wound_clicked.emit(name, add)
        return None

    def box(self, name: str) -> WoundBox:
        """The box of the wound called `name` (Light, Medium...)."""
        return self._boxes[name]


class _Chip(QLabel):
    """One Fatigue level's chip: says when it is clicked, if it may be."""

    def __init__(self, words: str, on_click: Callable[[], None] | None) -> None:
        super().__init__(words)
        self.on_click = on_click
        if on_click is not None:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        inside = _released_inside(self, event, super().mouseReleaseEvent)
        if (
            inside
            and self.on_click is not None
            and event.button() == Qt.MouseButton.LeftButton
        ):
            self.on_click()


class FatigueLadder(QWidget):
    """The Fatigue levels left to right, the current one lit. A `clickable`
    ladder (a Direct edit) says which level was clicked by `level_clicked`,
    with the level's name as shown (Winded); the page decides what that
    does. The lit chip is not offered."""

    level_clicked = Signal(str)

    def __init__(
        self,
        levels: Sequence[tuple[str, int, bool]],
        p: Palette,
        clickable: bool = False,
    ) -> None:
        super().__init__()
        self.clickable = clickable
        #: The lit chip's level (Fresh, Winded...).
        self.lit = next((name for name, _, current in levels if current), "")
        self._chips: dict[str, _Chip] = {}
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(XS)
        for name, penalty, current in levels:
            words = f"{name} {penalty:+d}" if penalty else name
            offered = clickable and not current
            step = _Chip(
                words,
                (lambda name=name: self.level_clicked.emit(name)) if offered else None,
            )
            if offered:
                step.setToolTip(f"Set Fatigue to {name}")
            if current:
                fill = p["mark"]
                style = f"color:{pal.words_on(fill, p)}; background:{fill}; font-weight:600;"
            else:
                style = f"color:{p['label']}; background:{p['panel']};"
            step.setStyleSheet(
                own_sheet(style + " border-radius:4px; padding:3px 8px;")
            )
            row.addWidget(step)
            self._chips[name] = step
        row.addStretch(1)

    def chip(self, name: str) -> QLabel:
        """The chip of the level called `name` (Fresh, Winded...)."""
        return self._chips[name]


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
        grid.addWidget(_Bar(score / reach, p, counts), row, 2)
    grid.setColumnStretch(2, 1)
    return box


class _Bar(QWidget):
    def __init__(self, share: float, p: Palette, lit: bool) -> None:
        super().__init__()
        self.share, self.p, self.lit = max(0.0, min(share, 1.0)), p, lit
        self.setFixedHeight(14)
        self.setMinimumWidth(90)

    def paintEvent(self, event: QPaintEvent) -> None:
        p = self.p
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["panel"]))
        painter.drawRoundedRect(QRectF(0, 4, self.width(), 6), 3, 3)
        if self.share:
            painter.setBrush(QColor(p["mark"] if self.lit else p["dim"]))
            painter.drawRoundedRect(QRectF(0, 4, self.width() * self.share, 6), 3, 3)
        painter.end()


#: The leathers a book can be bound in, as palette keys.
_LEATHERS = (
    "season-lab",
    "season-study",
    "season-writing",
    "season-work",
    "season-adventure",
)


def _spine_lines(title: str, metrics: QFontMetricsF, length: float) -> list[str]:
    """`title` on one line if it fits in `length`, else on two, the
    second cut short with an ellipsis if it is still too long."""
    if metrics.horizontalAdvance(title) <= length:
        return [title]
    words = title.split()
    first = words[0]
    rest = words[1:]
    while rest and metrics.horizontalAdvance(f"{first} {rest[0]}") <= length:
        first = f"{first} {rest.pop(0)}"
    if metrics.horizontalAdvance(first) > length:
        first = metrics.elidedText(first, Qt.TextElideMode.ElideRight, length)
    second = metrics.elidedText(" ".join(rest), Qt.TextElideMode.ElideRight, length)
    return [first, second] if second else [first]


class BookSpine(QWidget):
    """A book standing on a shelf: bound in a muted leather picked by its
    subject, as wide as its kind is thick (a summa stout, a lab text slim),
    a summa as tall as its level, with raised bands, its Art's symbol and
    its title tooled in gilt up the spine, on two lines when it is long
    (the book bound thicker to hold them), and its level and quality at
    the foot; clicking it calls `clicked`."""

    #: The title's size up the spine: the label size, read at a glance.
    TITLE_SIZE = LABEL

    def __init__(self, spine: cs_cov.Spine, p: Palette) -> None:
        super().__init__()
        self.spine, self.p = spine, p
        self.clicked: Callable[[], None] = lambda: None
        self.hovered = False
        book = spine.book
        tall = 176 + 3 * min(spine.level or 0, 20)
        width, height = {
            "Art Summa": (48, tall),
            "Ability Summa": (46, tall),
            "Tractatus": (40, 186),
            "Lab Text": (36, 170),
            "Casting Tablet": (48, 96),
        }.get(book.type, (42, 190))
        # The title runs up the spine below the Art's symbol and above the
        # numbers; a title too long for one line takes two, and a book
        # with a two-line title is bound thicker to hold them.
        metrics = QFontMetricsF(serif(self.TITLE_SIZE))
        length = height - 36 - (20 + (26 if spine.art else 0)) - 8
        self.lines = _spine_lines(book.name, metrics, length)
        width = max(width, int(len(self.lines) * metrics.lineSpacing()) + 14)
        self.setFixedSize(width + 2, height + 2)
        self.body = QRectF(1, 1, width, height)
        key = spine.subject or book.name
        tint = p[_LEATHERS[sum(map(ord, key)) % len(_LEATHERS)]]
        self.leather = mix(mix(tint, p["leather"], 0.5).name(), p["binding-ink"], 0.12)
        numbers = [
            *([f"Level {spine.level}"] if spine.level is not None else []),
            *([f"Quality {spine.quality}"] if spine.quality is not None else []),
        ]
        self.setToolTip(
            "\n".join(
                [
                    book.name,
                    book.type + (f" on {spine.subject}" if spine.subject else ""),
                ]
                + (["  ·  ".join(numbers)] if numbers else [])
            )
        )
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def enterEvent(self, event: QEnterEvent) -> None:
        self.hovered = True
        self.update()

    def leaveEvent(self, event: QEvent) -> None:
        self.hovered = False
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.clicked()

    def paintEvent(self, event: QPaintEvent) -> None:
        p, body, spine = self.p, self.body, self.spine
        hide = self.leather.name()
        gilt = mix(p["accent"], p["gilt"], 0.25)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        edge = gilt if self.hovered else mix(hide, p["binding-ink"], 0.45)
        painter.setPen(QPen(edge, 1.5 if self.hovered else 1))
        painter.setBrush(self.leather)
        painter.drawRoundedRect(body, 2, 2)
        # Raised bands: a dark groove with a lighter ridge under it.
        for y in (body.top() + 12, body.bottom() - 30):
            painter.setPen(QPen(mix(hide, p["binding-ink"], 0.4), 2))
            painter.drawLine(QPointF(body.left() + 1, y), QPointF(body.right() - 1, y))
            painter.setPen(QPen(mix(hide, p["binding-light"], 0.12), 1))
            painter.drawLine(
                QPointF(body.left() + 1, y + 2), QPointF(body.right() - 1, y + 2)
            )
        # Gilt fillets at the head and the foot.
        painter.setPen(QPen(gilt, 0.8))
        for y in (body.top() + 6, body.bottom() - 6):
            painter.drawLine(QPointF(body.left() + 3, y), QPointF(body.right() - 3, y))
        top = body.top() + 20
        if spine.art:
            side = min(body.width() - 14, 20)
            symbol = pictures.pixmap(
                artwork.art_symbol(spine.art), gilt.name(), int(side), 2.0
            )
            painter.drawPixmap(
                QRectF(body.center().x() - side / 2, top, side, side),
                symbol,
                QRectF(symbol.rect()),
            )
            top += side + 6
        numbers = " ".join(
            [
                *([f"L{spine.level}"] if spine.level is not None else []),
                *([f"Q{spine.quality}"] if spine.quality is not None else []),
            ]
        )
        painter.setFont(serif(8.5))
        painter.setPen(gilt)
        painter.drawText(
            QRectF(body.left(), body.bottom() - 27, body.width(), 15),
            Qt.AlignmentFlag.AlignCenter,
            numbers,
        )
        # The title up the spine, on its one or two lines.
        area = QRectF(body.left() + 4, top, body.width() - 8, body.bottom() - 36 - top)
        painter.save()
        painter.translate(area.left(), area.bottom())
        painter.rotate(-90)
        painter.setFont(serif(self.TITLE_SIZE))
        painter.drawText(
            QRectF(4, 1, area.height() - 8, area.width() - 2),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            "\n".join(self.lines),
        )
        painter.restore()
        # The rounded back: lit down its left, falling into shade on its right.
        light, dark = p["binding-light"], p["binding-ink"]
        round_ = QLinearGradient(body.topLeft(), body.topRight())
        round_.setColorAt(0, shade(dark, 70))
        round_.setColorAt(0.18, shade(light, 26))
        round_.setColorAt(0.45, shade(light, 0))
        round_.setColorAt(0.8, shade(dark, 30))
        round_.setColorAt(1, shade(dark, 95))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(round_)
        painter.drawRoundedRect(body, 2, 2)
        # The leather's scuffs, the same each time it is drawn.
        chance = random.Random(sum(map(ord, spine.book.name)))
        for _ in range(int(body.width() * body.height() / 18)):
            if chance.random() < 0.6:
                painter.setPen(shade(dark, chance.randint(8, 26)))
            else:
                painter.setPen(shade(light, chance.randint(4, 12)))
            painter.drawPoint(
                QPointF(
                    chance.uniform(body.left() + 1, body.right() - 1),
                    chance.uniform(body.top() + 1, body.bottom() - 1),
                )
            )
        painter.end()


class Bookcase(QWidget):
    """Books standing side by side on wooden shelves, as many to a shelf as
    the page is wide: narrowing the window moves books down a shelf."""

    MARGIN, GAP, PLANK, BETWEEN = 12, 2, 9, 18

    def __init__(self, spines: Sequence[cs_cov.Spine], p: Palette) -> None:
        super().__init__()
        self.p = p
        self.books = [BookSpine(spine, p) for spine in spines]
        for book in self.books:
            book.setParent(self)
        self.rows: list[tuple[float, float]] = []
        self._arrange(self.width())

    def _shelves(self, width: int) -> list[list[BookSpine]]:
        rows: list[list[BookSpine]] = [[]]
        used = self.MARGIN
        for book in self.books:
            if rows[-1] and used + book.width() > width - self.MARGIN:
                rows.append([])
                used = self.MARGIN
            rows[-1].append(book)
            used += book.width() + self.GAP
        return rows

    def _arrange(self, width: int) -> None:
        self.rows = []
        y = 0
        for row in self._shelves(max(width, 200)):
            tallest = max((book.height() for book in row), default=0)
            floor = y + 10 + tallest
            x = self.MARGIN
            for book in row:
                book.move(x, floor - book.height())
                x += book.width() + self.GAP
            self.rows.append((y, floor))
            y = floor + self.PLANK + self.BETWEEN
        self.setFixedHeight(max(y - self.BETWEEN, 0))

    def resizeEvent(self, event: QResizeEvent) -> None:
        self._arrange(event.size().width())

    def paintEvent(self, event: QPaintEvent) -> None:
        p, width = self.p, self.width()
        wall, wood = p["shelf-back"], p["shelf-plank"]
        dark, light = p["binding-ink"], p["binding-light"]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        for top, floor in self.rows:
            # The back wall, in shadow under the shelf above.
            back = QRectF(0, top, width, floor - top)
            fall = QLinearGradient(back.topLeft(), back.bottomLeft())
            fall.setColorAt(0, mix(wall, dark, 0.45))
            fall.setColorAt(0.35, QColor(wall))
            fall.setColorAt(1, mix(wall, dark, 0.15))
            painter.setBrush(fall)
            painter.drawRect(back)
            for outside, inside in ((0, 10), (width, width - 10)):
                side = QLinearGradient(QPointF(outside, 0), QPointF(inside, 0))
                side.setColorAt(0, shade(dark, 110))
                side.setColorAt(1, shade(dark, 0))
                painter.setBrush(side)
                painter.drawRect(QRectF(min(outside, inside), top, 10, floor - top))
            # Each book's shadow on the wall behind it.
            for book in self.books:
                cover = book.geometry()
                if not top <= cover.top() < floor:
                    continue
                cast = QLinearGradient(
                    QPointF(cover.right(), 0), QPointF(cover.right() + 7, 0)
                )
                cast.setColorAt(0, shade(dark, 90))
                cast.setColorAt(1, shade(dark, 0))
                painter.setBrush(cast)
                painter.drawRect(
                    QRectF(cover.right(), cover.top() + 4, 7, cover.height() - 4)
                )
            # The plank: lit along its edge, its shadow falling below.
            plank = QRectF(0, floor, width, self.PLANK)
            lit = QLinearGradient(plank.topLeft(), plank.bottomLeft())
            lit.setColorAt(0, mix(wood, light, 0.25))
            lit.setColorAt(0.25, QColor(wood))
            lit.setColorAt(1, mix(wood, dark, 0.35))
            painter.setBrush(lit)
            painter.drawRect(plank)
            under = QLinearGradient(plank.bottomLeft(), QPointF(0, plank.bottom() + 8))
            under.setColorAt(0, shade(dark, 70))
            under.setColorAt(1, shade(dark, 0))
            painter.setBrush(under)
            painter.drawRect(QRectF(0, plank.bottom(), width, 8))
        painter.end()


def shelf(
    spines: Sequence[cs_cov.Spine],
    p: Palette,
    on_choose: Callable[[cs_cov.Spine], None],
) -> Bookcase:
    """A bookcase of `spines`; clicking a book calls `on_choose` with it."""
    case = Bookcase(spines, p)
    for figure in case.books:
        figure.clicked = lambda spine=figure.spine: on_choose(spine)
    return case
