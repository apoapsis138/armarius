"""Ornate season medallion sets: stained glass, illuminated and Limoges
enamel."""

from __future__ import annotations

import math
import random
from typing import Literal

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)

from ..records import Season
from .medallion_emblems import (
    COPPER,
    LEAD,
    circle_path,
    emblem,
    flower_heart,
    placed,
)
from .style.illumination import gold
from .style.pigment_colours import (
    GOLD,
    GOLD_LIGHT,
    INK,
    LAPIS,
    LAPIS_DEEP,
    VERDIGRIS,
    VERMILION,
    VERMILION_DEEP,
    WHITE,
)
from .themes import DRAWN, ENAMEL_PIGMENTS, GLASS_PIGMENTS, Palette

# -- 1. stained glass --

GLASS = GLASS_PIGMENTS


def _glass(colour: str, c: QPointF, r: float, rng: random.Random) -> QBrush:
    base = QColor(colour)
    k = rng.uniform(-18, 18)
    base = base.lighter(int(100 + k)) if k > 0 else base.darker(int(100 - k))
    grad = QRadialGradient(c + QPointF(-r * 0.3, -r * 0.3), r * 1.6)
    grad.setColorAt(0, base.lighter(150))
    grad.setColorAt(0.5, base)
    grad.setColorAt(1, base.darker(135))
    return QBrush(grad)


def stained_glass(
    g: QPainter,
    c: QPointF,
    r: float,
    season: Season | Literal[""],
    _year: int,
    _p: Palette,
) -> None:
    """Leaded panes, a ring and a field, the emblem in its own glass."""
    rng = random.Random(season)
    field, field2, ring, emb = GLASS[season] if season else GLASS["Spring"]
    width = max(1.2, r * 0.06)
    lead = QPen(
        LEAD,
        width,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    outer = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
    ri = r * 0.8
    inner = QRectF(c.x() - ri, c.y() - ri, 2 * ri, 2 * ri)
    for i in range(12):
        a0, a1 = i * 30, (i + 1) * 30
        pane = QPainterPath()
        pane.arcMoveTo(outer, a0)
        pane.arcTo(outer, a0, a1 - a0)
        pane.arcTo(inner, a1, a0 - a1)
        pane.closeSubpath()
        g.setBrush(_glass(ring if i % 2 == 0 else field2, c, r, rng))
        g.setPen(lead)
        g.drawPath(pane)
    angles = sorted(rng.uniform(0, 360) for _ in range(7))
    for i, a0 in enumerate(angles):
        a1 = angles[(i + 1) % len(angles)] + (360 if i == len(angles) - 1 else 0)
        pane = QPainterPath(c)
        pane.arcTo(inner, a0, a1 - a0)
        pane.closeSubpath()
        g.setBrush(_glass(field, c, ri, rng))
        g.drawPath(pane)
    e = placed(emblem(season), c, ri * 0.82)
    g.setBrush(_glass(emb, c, ri * 0.7, rng))
    g.setPen(QPen(LEAD, width * 0.8))
    g.drawPath(e)
    if season == "Spring":
        g.setBrush(_glass(DRAWN["glass-gold"], c, 10, rng))
        g.drawEllipse(flower_heart(season, c, ri * 0.82), ri * 0.1, ri * 0.1)
    g.save()
    g.setClipPath(circle_path(c, r))
    for k in range(3):
        sheen = QLinearGradient(
            c + QPointF(-r, -r + k * r * 0.75), c + QPointF(r, r + k * r * 0.75)
        )
        sheen.setColorAt(0.45, QColor(255, 255, 255, 0))
        sheen.setColorAt(0.5, QColor(255, 255, 255, 38))
        sheen.setColorAt(0.55, QColor(255, 255, 255, 0))
        g.fillRect(outer, QBrush(sheen))
    g.restore()
    g.setBrush(Qt.BrushStyle.NoBrush)
    g.setPen(QPen(LEAD, width * 1.5))
    g.drawEllipse(c, r, r)


# -- 2. as an illuminated letter is adorned --


def _strand(g: QPainter, path: QPainterPath, width: float) -> None:
    """A gold strand of knotwork: an ink edge, gold, a lighter middle."""
    for colour, w in ((INK, width + 2.2), (GOLD, width), (GOLD_LIGHT, width * 0.45)):
        g.setPen(QPen(colour, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        g.setBrush(Qt.BrushStyle.NoBrush)
        g.drawPath(path)


def _leaf(g: QPainter, at: QPointF, length: float, angle: float) -> None:
    """An ivy leaf in verdigris with an ink edge."""
    g.save()
    g.translate(at)
    g.rotate(angle)
    leaf = QPainterPath(QPointF(0, 0))
    leaf.cubicTo(length * 0.3, -length * 0.45, length * 0.8, -length * 0.35, length, 0)
    leaf.cubicTo(length * 0.8, length * 0.35, length * 0.3, length * 0.45, 0, 0)
    g.setPen(QPen(INK, 0.8))
    g.setBrush(VERDIGRIS)
    g.drawPath(leaf)
    g.restore()


def _penwork(g: QPainter, c: QPointF, r: float, rng: random.Random) -> None:
    """White pen-work on the ground: little curls and trefoils of dots."""
    g.setPen(QPen(WHITE, max(0.6, r * 0.012)))
    g.setBrush(Qt.BrushStyle.NoBrush)
    for _ in range(10):
        at = c + QPointF(rng.uniform(-r, r), rng.uniform(-r, r))
        size = rng.uniform(0.05, 0.09) * r
        g.drawArc(QRectF(at.x() - size, at.y() - size, 2 * size, 2 * size), 0, 270 * 16)
    g.setPen(Qt.PenStyle.NoPen)
    g.setBrush(WHITE)
    dot = max(0.6, r * 0.015)
    for _ in range(26):
        at = c + QPointF(rng.uniform(-r, r), rng.uniform(-r, r))
        for degrees in (-90, 30, 150):
            a = math.radians(degrees)
            g.drawEllipse(at + QPointF(dot * math.cos(a), dot * math.sin(a)), dot, dot)


def illuminated(
    g: QPainter,
    c: QPointF,
    r: float,
    season: Season | Literal[""],
    _year: int,
    _p: Palette,
) -> None:
    """The initial's quartered lapis and vermilion with white pen-work, the
    emblem in burnished gold, a plaited band and ivy sprays."""
    rng = random.Random(season + "i")
    for ang in (-30, 30, 150, 210):
        a = math.radians(ang)
        base = c + QPointF(r * 0.95 * math.cos(a), r * 0.95 * math.sin(a))
        tip = c + QPointF(r * 1.45 * math.cos(a), r * 1.45 * math.sin(a))
        bend = c + QPointF(r * 1.25 * math.cos(a + 0.25), r * 1.25 * math.sin(a + 0.25))
        vine = QPainterPath(base)
        vine.quadTo(bend, tip)
        g.setPen(QPen(INK, 1.2))
        g.setBrush(Qt.BrushStyle.NoBrush)
        g.drawPath(vine)
        _leaf(g, tip, r * 0.22, ang + 20)
        berry = c + QPointF(
            r * 1.22 * math.cos(a + 0.12), r * 1.22 * math.sin(a + 0.12)
        )
        g.setPen(QPen(INK, 0.6))
        g.setBrush(gold(QRectF(berry.x() - 4, berry.y() - 4, 8, 8)))
        g.drawEllipse(berry, r * 0.06, r * 0.06)
    ri = r * 0.8
    g.save()
    g.setClipPath(circle_path(c, ri))
    quarters = ((LAPIS, LAPIS_DEEP), (VERMILION, VERMILION_DEEP))
    for (x, y), which in zip(
        ((0, 0), (1, 0), (0, 1), (1, 1)), (0, 1, 1, 0), strict=True
    ):
        light, deep = quarters[which]
        grad = QRadialGradient(c, ri)
        grad.setColorAt(0, light)
        grad.setColorAt(1, deep)
        g.fillRect(
            QRectF(c.x() - ri + x * ri, c.y() - ri + y * ri, ri, ri), QBrush(grad)
        )
    _penwork(g, c, ri, rng)
    g.restore()
    e = placed(emblem(season), c, ri * 0.8)
    g.setPen(QPen(INK, 1.3))
    g.setBrush(gold(e.boundingRect()))
    g.drawPath(e)
    width = max(1.2, r * 0.05)
    for sign in (-1, 1):
        band = QPainterPath()
        for k in range(181):
            t = k / 180 * 2 * math.pi
            rr = r * 0.9 + sign * r * 0.06 * math.sin(t * 9)
            pt = c + QPointF(rr * math.cos(t), rr * math.sin(t))
            if k:
                band.lineTo(pt)
            else:
                band.moveTo(pt)
        band.closeSubpath()
        _strand(g, band, width)
    g.setPen(QPen(INK, 1.1))
    g.setBrush(Qt.BrushStyle.NoBrush)
    g.drawEllipse(c, ri, ri)
    g.drawEllipse(c, r, r)


# -- 4. Limoges enamel --

ENAMEL = ENAMEL_PIGMENTS


def enamel(
    g: QPainter,
    c: QPointF,
    r: float,
    season: Season | Literal[""],
    _year: int,
    _p: Palette,
) -> None:
    """Gilt copper with a jewelled ring and an enamel field, the emblem
    left in gold."""
    g.setPen(QPen(COPPER, 1.4))
    g.setBrush(gold(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)))
    g.drawEllipse(c, r, r)
    jewel = max(1.5, r * 0.07)
    for k in range(24):
        a = math.radians(k * 15)
        g.setPen(QPen(COPPER, 0.8))
        g.setBrush(
            QBrush(QColor(DRAWN["turquoise"] if k % 2 else DRAWN["enamel-white"]))
        )
        g.drawEllipse(
            c + QPointF(r * 0.88 * math.cos(a), r * 0.88 * math.sin(a)), jewel, jewel
        )
    ri = r * 0.76
    base = QColor(ENAMEL[season] if season else ENAMEL["Spring"])
    grad = QRadialGradient(c + QPointF(-ri * 0.3, -ri * 0.3), ri * 1.5)
    grad.setColorAt(0, base.lighter(140))
    grad.setColorAt(1, base.darker(130))
    g.setPen(QPen(COPPER, 1.6))
    g.setBrush(QBrush(grad))
    g.drawEllipse(c, ri, ri)
    for k in range(6):
        a = math.radians(k * 60 + 30)
        at = c + QPointF(ri * 0.82 * math.cos(a), ri * 0.82 * math.sin(a))
        g.setBrush(gold(QRectF(at.x() - 3, at.y() - 3, 6, 6)))
        g.setPen(Qt.PenStyle.NoPen)
        g.drawEllipse(at, jewel * 0.7, jewel * 0.7)
    e = placed(emblem(season), c, ri * 0.72)
    g.setPen(QPen(COPPER, 1.4))
    g.setBrush(gold(e.boundingRect()))
    g.drawPath(e)
    g.setPen(QPen(QColor(DRAWN["engraving"]), 0.7))
    g.setBrush(QBrush(VERMILION))
    g.drawEllipse(flower_heart(season, c, ri * 0.72), jewel, jewel)
