"""The small things drawn over the Mystery Cults' pages: Bjornaer's
feathers and fur, Merinita's oak and Verditius's tools and gems.
"""

from __future__ import annotations

import math
import random

from PySide6.QtCore import QLineF, QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QRadialGradient

from ...style.palettes import VERDITIUS_GEM, VERDITIUS_GEM_DEEP


def feather(
    painter: QPainter, base: QPointF, angle: float, length: float, colour: QColor
) -> None:
    """A feather from its quill at `base`, pointing `angle` (radians, on
    screen), `length` long: a vane swelling either side of the shaft and
    tapering to the tip, with a few barbs drawn across it."""
    painter.save()
    painter.translate(base)
    painter.rotate(math.degrees(angle))
    width = length * 0.17
    vane = QPainterPath(QPointF(length * 0.2, 0))
    vane.cubicTo(
        QPointF(length * 0.38, -width * 1.15),
        QPointF(length * 0.82, -width),
        QPointF(length, 0),
    )
    vane.cubicTo(
        QPointF(length * 0.8, width * 0.9),
        QPointF(length * 0.4, width * 1.1),
        QPointF(length * 0.2, 0),
    )
    fill = QColor(colour)
    fill.setAlphaF(colour.alphaF() * 0.3)
    painter.setPen(QPen(colour, 0.7))
    painter.setBrush(fill)
    painter.drawPath(vane)
    painter.setPen(QPen(colour, 0.9))
    painter.drawLine(QPointF(0, 0), QPointF(length * 0.96, 0))
    painter.setPen(QPen(colour, 0.5))
    for k in range(3, 9):
        x = length * k / 10
        reach = width * 0.9 * math.sin(math.pi * k / 10)
        painter.drawLine(QPointF(x, 0), QPointF(x + length * 0.07, -reach))
        painter.drawLine(QPointF(x, 0), QPointF(x + length * 0.07, reach))
    painter.restore()


def oak_leaf(
    painter: QPainter,
    base: QPointF,
    angle: float,
    length: float,
    colour: QColor,
    filled: bool = True,
) -> None:
    """An oak leaf from its stalk at `base`, pointing `angle` (radians, on
    screen), `length` long: rounded lobes either side and a midrib."""
    painter.save()
    painter.translate(base)
    painter.rotate(math.degrees(angle))
    stalk = length * 0.12
    blade = length - stalk
    upper: list[QPointF] = []
    lower: list[QPointF] = []
    for i in range(41):
        t = i / 40
        envelope = math.sin(math.pi * t) ** 0.7
        x = stalk + t * blade
        upper.append(QPointF(x, -length * 0.26 * envelope * _lobe(t, 0.0)))
        lower.append(QPointF(x, length * 0.26 * envelope * _lobe(t, 0.12)))
    outline = QPainterPath(QPointF(0, 0))
    outline.lineTo(QPointF(stalk, 0))
    for point in upper:
        outline.lineTo(point)
    for point in reversed(lower):
        outline.lineTo(point)
    outline.closeSubpath()
    fill = QColor(colour)
    fill.setAlphaF(colour.alphaF() * (0.35 if filled else 0.0))
    painter.setPen(QPen(colour, 0.7))
    painter.setBrush(fill)
    painter.drawPath(outline)
    painter.drawLine(QPointF(0, 0), QPointF(length * 0.92, 0))
    painter.restore()


def _lobe(t: float, phase: float) -> float:
    """How far out an oak leaf's edge reaches at `t` along it (0 to 1):
    three and a half rounded lobes from stalk to tip."""
    return 0.6 + 0.4 * abs(math.cos((t + phase) * math.pi * 3.5))


def draw_acorn(painter: QPainter, at: QPointF, size: float, colour: QColor) -> None:
    """An acorn hanging from `at`, `size` tall: its nut and its cup."""
    nut = QColor(colour)
    nut.setAlphaF(colour.alphaF() * 0.35)
    painter.setPen(QPen(colour, 0.7))
    painter.setBrush(nut)
    painter.drawEllipse(at + QPointF(0, size * 0.6), size * 0.28, size * 0.36)
    painter.setBrush(colour)
    cup = QPainterPath(at + QPointF(-size * 0.33, size * 0.42))
    cup.cubicTo(
        at + QPointF(-size * 0.33, size * 0.12),
        at + QPointF(size * 0.33, size * 0.12),
        at + QPointF(size * 0.33, size * 0.42),
    )
    cup.closeSubpath()
    painter.drawPath(cup)
    painter.drawLine(at, at + QPointF(0, size * 0.2))


def hammer(
    painter: QPainter, at: QPointF, angle: float, size: float, colour: QColor
) -> None:
    """A smith's hammer, its handle's end at `at`, pointing `angle`."""
    painter.save()
    painter.translate(at)
    painter.rotate(math.degrees(angle))
    painter.setPen(QPen(colour, max(0.8, size * 0.06)))
    painter.drawLine(QPointF(0, 0), QPointF(size * 0.85, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(colour)
    head = QPainterPath(QPointF(size * 0.78, -size * 0.3))
    head.lineTo(size * 0.98, -size * 0.3)
    head.lineTo(size * 0.98, size * 0.16)
    head.lineTo(size * 0.92, size * 0.34)
    head.lineTo(size * 0.84, size * 0.34)
    head.lineTo(size * 0.78, size * 0.16)
    head.closeSubpath()
    painter.drawPath(head)
    painter.restore()


def tongs(
    painter: QPainter, at: QPointF, angle: float, size: float, colour: QColor
) -> None:
    """A smith's tongs, the ends of its reins at `at`, pointing `angle`:
    two arms crossing at a rivet and closing in jaws."""
    painter.save()
    painter.translate(at)
    painter.rotate(math.degrees(angle))
    painter.setPen(QPen(colour, max(0.7, size * 0.045)))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for way in (-1, 1):
        arm = QPainterPath(QPointF(0, way * size * 0.1))
        arm.lineTo(size * 0.62, -way * size * 0.02)
        arm.quadTo(
            QPointF(size * 0.82, -way * size * 0.14),
            QPointF(size, -way * size * 0.03),
        )
        painter.drawPath(arm)
    painter.setBrush(colour)
    painter.drawEllipse(QPointF(size * 0.6, 0), size * 0.035, size * 0.035)
    painter.restore()


def gem(painter: QPainter, at: QPointF, r: float, setting: QColor) -> None:
    """A cut stone `r` across from its centre at `at`, set in a bezel of
    `setting`: eight facets, lit from above left."""
    facets = QPainterPath()
    for i in range(8):
        turn = math.tau * (i + 0.5) / 8
        point = at + QPointF(r * math.cos(turn), r * math.sin(turn))
        if i == 0:
            facets.moveTo(point)
        else:
            facets.lineTo(point)
    facets.closeSubpath()
    light = QRadialGradient(at + QPointF(-r * 0.35, -r * 0.35), r * 1.3)
    light.setColorAt(0, QColor(VERDITIUS_GEM))
    light.setColorAt(1, QColor(VERDITIUS_GEM_DEEP))
    painter.setPen(QPen(setting, 0.8))
    painter.setBrush(QBrush(light))
    painter.drawPath(facets)


def fur(width: float, height: float) -> list[QLineF]:
    """The hairs of fur along a frame `width` by `height`: short strokes
    leaning inward from each side's rule, the corners left to the rings."""
    chance = random.Random(41)
    hairs: list[QLineF] = []
    clear = 22.0
    for (x0, y0), (x1, y1), (nx, ny) in (
        ((clear, 0), (width - clear, 0), (0, 1)),
        ((clear, height), (width - clear, height), (0, -1)),
        ((0, clear), (0, height - clear), (1, 0)),
        ((width, clear), (width, height - clear), (-1, 0)),
    ):
        span = math.hypot(x1 - x0, y1 - y0)
        if span <= 0:
            continue
        tx, ty = (x1 - x0) / span, (y1 - y0) / span
        for i in range(int(span / 2.2)):
            t = (i + chance.random() * 0.6) * 2.2
            root = QPointF(x0 + tx * t, y0 + ty * t)
            length = chance.uniform(2.5, 6.5)
            lean = chance.uniform(-0.6, 0.6)
            tip = root + QPointF((nx + tx * lean) * length, (ny + ty * lean) * length)
            hairs.append(QLineF(root, tip))
    return hairs
