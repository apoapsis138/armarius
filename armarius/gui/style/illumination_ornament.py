"""Pigments, burnished gold, white pen-work and knotwork for illuminated
initials (`illumination.py`)."""

from __future__ import annotations

import math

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

from ...style.palettes import BURNISH, PIGMENTS

LAPIS = QColor(PIGMENTS["lapis"])
LAPIS_DEEP = QColor(PIGMENTS["lapis-deep"])
VERMILION = QColor(PIGMENTS["vermilion"])
VERMILION_DEEP = QColor(PIGMENTS["vermilion-deep"])
VERDIGRIS = QColor(PIGMENTS["verdigris"])
VERDIGRIS_LIGHT = QColor(PIGMENTS["verdigris-light"])
INK = QColor(PIGMENTS["ink"])
WHITE = QColor(PIGMENTS["lead-white"])
KNOT_GROUND = QColor(PIGMENTS["knot-ground"])
GOLD = QColor(PIGMENTS["gold"])
GOLD_LIGHT = QColor(PIGMENTS["gold-light"])
GOLD_DARK = QColor(PIGMENTS["gold-dark"])


def gold(rect: QRectF) -> QBrush:
    """Burnished gold across `rect`, corner to corner."""
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    for stop, colour in BURNISH:
        gradient.setColorAt(stop, QColor(colour))
    return QBrush(gradient)


# -- the pen-work on the ground --


def curl(
    painter: QPainter,
    centre: QPointF,
    radius: float,
    turns: float,
    start: float,
    direction: int,
) -> None:
    """A spiral of white pen-work ending in a dot."""
    path = QPainterPath()
    steps = int(40 * turns)
    for i in range(steps + 1):
        t = i / steps
        angle = start + direction * t * turns * 2 * math.pi
        r = radius * (1 - 0.85 * t)
        point = QPointF(
            centre.x() + r * math.cos(angle), centre.y() + r * math.sin(angle)
        )
        if i:
            path.lineTo(point)
        else:
            path.moveTo(point)
    painter.setPen(QPen(WHITE, 0.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(WHITE)
    painter.drawEllipse(path.currentPosition(), 1.1, 1.1)


def trefoil(painter: QPainter, x: float, y: float, size: float) -> None:
    """Three white dots, the scribe's commonest filler."""
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(WHITE)
    for degrees in (-90, 30, 150):
        a = math.radians(degrees)
        painter.drawEllipse(
            QPointF(x + size * math.cos(a), y + size * math.sin(a)),
            size * 0.9,
            size * 0.9,
        )


def leaf(painter: QPainter, x: float, y: float, length: float, angle: float) -> None:
    """A pointed leaf with a curled tip and a pale vein."""
    painter.save()
    painter.translate(x, y)
    painter.rotate(angle)
    shape = QPainterPath(QPointF(0, 0))
    shape.cubicTo(length * 0.3, -length * 0.45, length * 0.8, -length * 0.35, length, 0)
    shape.cubicTo(
        length * 0.8,
        length * 0.2,
        length * 0.55,
        length * 0.05,
        length * 0.45,
        length * 0.25,
    )
    shape.cubicTo(length * 0.35, length * 0.15, length * 0.15, length * 0.3, 0, 0)
    painter.setPen(QPen(INK, 0.8))
    painter.setBrush(VERDIGRIS)
    painter.drawPath(shape)
    vein = QPainterPath(QPointF(length * 0.08, 0))
    vein.quadTo(length * 0.5, -length * 0.12, length * 0.88, -length * 0.02)
    painter.setPen(QPen(VERDIGRIS_LIGHT, 0.9))
    painter.drawPath(vein)
    painter.restore()


def flower(painter: QPainter, x: float, y: float, r: float) -> None:
    """A five-petalled white flower with a gold heart."""
    painter.setPen(QPen(INK, 0.7))
    painter.setBrush(WHITE)
    for i in range(5):
        a = math.radians(i * 72 - 90)
        painter.drawEllipse(
            QPointF(x + r * 0.7 * math.cos(a), y + r * 0.7 * math.sin(a)),
            r * 0.55,
            r * 0.55,
        )
    painter.setBrush(GOLD)
    painter.drawEllipse(QPointF(x, y), r * 0.42, r * 0.42)


# -- the knotwork --


def strand(painter: QPainter, path: QPainterPath, width: float) -> None:
    """A knotwork strand: an ink edge, a gold ribbon with a lighter
    middle, and a fine dark line down its centre."""
    for colour, w in ((INK, width + 2.6), (GOLD, width), (GOLD_LIGHT, width * 0.45)):
        painter.setPen(
            QPen(
                colour,
                w,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.FlatCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
    painter.setPen(QPen(GOLD_DARK, 0.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
    painter.drawPath(path)


def _wave(
    a: QPointF,
    b: QPointF,
    amplitude: float,
    halves: int,
    sign: int,
    t0: float = 0.0,
    t1: float = 1.0,
) -> QPainterPath:
    """Part of a strand weaving from `a` to `b`, from t0 to t1 of the way:
    `halves` half-waves `amplitude` to either side, on side `sign`."""
    dx, dy = b.x() - a.x(), b.y() - a.y()
    length = math.hypot(dx, dy)
    nx, ny = -dy / length, dx / length
    path = QPainterPath()
    steps = max(4, int(120 * (t1 - t0)))
    for i in range(steps + 1):
        t = t0 + (t1 - t0) * i / steps
        off = sign * amplitude * math.sin(math.pi * halves * t)
        point = QPointF(a.x() + dx * t + nx * off, a.y() + dy * t + ny * off)
        if i:
            path.lineTo(point)
        else:
            path.moveTo(point)
    return path


def plait(
    painter: QPainter,
    a: QPointF,
    b: QPointF,
    amplitude: float,
    halves: int,
    width: float,
) -> None:
    """Two strands plaited from `a` to `b`, each passing over the other in
    turn: the second is drawn whole, then the first redrawn where it
    crosses over."""
    strand(painter, _wave(a, b, amplitude, halves, -1), width)
    strand(painter, _wave(a, b, amplitude, halves, 1), width)
    span = 0.32 / halves
    for k in range(1, halves, 2):
        t = k / halves
        strand(painter, _wave(a, b, amplitude, halves, -1, t - span, t + span), width)


def corner_knot(painter: QPainter, centre: QPointF, size: float, width: float) -> None:
    """A corner's knot: four loops round a ring, and a garnet."""
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(KNOT_GROUND)
    painter.drawRect(QRectF(centre.x() - size / 2, centre.y() - size / 2, size, size))
    for ax, ay in ((1, 0), (0, 1), (-1, 0), (0, -1)):
        loop = QPainterPath()
        loop.addEllipse(
            QPointF(centre.x() + ax * size * 0.2, centre.y() + ay * size * 0.2),
            size * 0.17,
            size * 0.17,
        )
        strand(painter, loop, width * 0.8)
    ring = QPainterPath()
    ring.addEllipse(centre, size * 0.26, size * 0.26)
    strand(painter, ring, width * 0.8)
    garnet = QRadialGradient(centre + QPointF(-0.8, -0.8), size * 0.12)
    garnet.setColorAt(0, QColor(PIGMENTS["garnet-light"]))
    garnet.setColorAt(1, VERMILION_DEEP)
    painter.setPen(QPen(INK, 0.8))
    painter.setBrush(garnet)
    painter.drawEllipse(centre, size * 0.09, size * 0.09)
