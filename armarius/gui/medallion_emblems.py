"""Pigments, Roman numerals and unit-circle season emblems shared by the
medallion painters."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Literal

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFont, QPainterPath, QPainterPathStroker, QTransform

from ..records import Season
from .pictures import SERIF
from .themes import DRAWN, PIGMENTS

LEAD = QColor(DRAWN["lead"])
INK = QColor(PIGMENTS["ink"])
WHITE = QColor(PIGMENTS["lead-white"])
LAPIS, LAPIS_DEEP = QColor(PIGMENTS["lapis"]), QColor(PIGMENTS["lapis-deep"])
VERMILION = QColor(PIGMENTS["vermilion"])
VERMILION_DEEP = QColor(PIGMENTS["vermilion-deep"])
VERDIGRIS = QColor(PIGMENTS["verdigris"])
GOLD, GOLD_LIGHT, GOLD_DARK = (
    QColor(PIGMENTS["gold"]),
    QColor(PIGMENTS["gold-light"]),
    QColor(PIGMENTS["gold-dark"]),
)
COPPER = QColor(DRAWN["copper"])
#: The set drawn for want of another.
STAINED_GLASS = "stained_glass"
#: The seasons' Latin names, for the wax seals' legends.
LATIN: dict[Season, str] = {
    "Spring": "VER",
    "Summer": "AESTAS",
    "Autumn": "AUTUMNUS",
    "Winter": "HIEMS",
}
_NUMERALS = (
    *((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC")),
    *((50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")),
)


def roman(year: int) -> str:
    """A year in Roman numerals (1221: MCCXXI), or in figures before year 1."""
    if year < 1:
        return str(year)
    found = ""
    for value, letters in _NUMERALS:
        times, year = divmod(year, value)
        found += letters * times
    return found


def medallion_font(size: float, *, bold: bool = False) -> QFont:
    f = QFont(SERIF)
    f.setPointSizeF(size)
    f.setBold(bold)
    return f


# -- the four emblems, as paths in a unit circle --


def _stroke(path: QPainterPath, width: float) -> QPainterPath:
    s = QPainterPathStroker()
    s.setWidth(width)
    s.setCapStyle(Qt.PenCapStyle.RoundCap)
    s.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return s.createStroke(path)


def _spring() -> QPainterPath:
    """A five-petalled flower on a stem with two leaves."""
    path = QPainterPath()
    for i in range(5):
        a = math.radians(i * 72 - 90)
        petal = QPainterPath()
        petal.addEllipse(
            QPointF(0.26 * math.cos(a), -0.22 + 0.26 * math.sin(a)), 0.2, 0.2
        )
        path = path.united(petal)
    stem = QPainterPath(QPointF(0, -0.05))
    stem.cubicTo(0.05, 0.25, -0.05, 0.45, 0, 0.75)
    path = path.united(_stroke(stem, 0.08))
    for sign in (-1, 1):
        leaf = QPainterPath(QPointF(0, 0.5))
        leaf.cubicTo(sign * 0.2, 0.25, sign * 0.5, 0.3, sign * 0.55, 0.38)
        leaf.cubicTo(sign * 0.45, 0.55, sign * 0.2, 0.6, 0, 0.5)
        path = path.united(leaf)
    return path.simplified()


def _summer() -> QPainterPath:
    """The sun with sixteen rays, long and short by turns."""
    path = QPainterPath()
    path.addEllipse(QPointF(0, 0), 0.38, 0.38)
    for i in range(16):
        a = math.radians(i * 22.5)
        ray = QPainterPath()
        r0, r1, w = 0.42, (0.85 if i % 2 == 0 else 0.68), 0.09
        ray.moveTo(r0 * math.cos(a - w), r0 * math.sin(a - w))
        ray.lineTo(r1 * math.cos(a), r1 * math.sin(a))
        ray.lineTo(r0 * math.cos(a + w), r0 * math.sin(a + w))
        ray.closeSubpath()
        path = path.united(ray)
    return path.simplified()


def _autumn() -> QPainterPath:
    """A bunch of grapes under a vine leaf."""
    path = QPainterPath()
    for y, n in ((-0.05, 3), (0.22, 3), (0.46, 2), (0.66, 1)):
        for k in range(n):
            berry = QPainterPath()
            berry.addEllipse(QPointF((k - (n - 1) / 2) * 0.27, y), 0.14, 0.14)
            path = path.united(berry)
    leaf = QPainterPath()
    leaf.moveTo(0.02, -0.18)
    leaf.cubicTo(0.2, -0.3, 0.45, -0.3, 0.6, -0.55)
    leaf.cubicTo(0.45, -0.58, 0.4, -0.7, 0.3, -0.8)
    leaf.cubicTo(0.2, -0.65, 0.1, -0.72, 0.05, -0.62)
    leaf.cubicTo(0.0, -0.45, 0.02, -0.3, 0.02, -0.18)
    path = path.united(leaf)
    stem = QPainterPath(QPointF(0, -0.15))
    stem.quadTo(-0.15, -0.45, -0.3, -0.6)
    return path.united(_stroke(stem, 0.07)).simplified()


def _winter() -> QPainterPath:
    """A six-armed snow-star, each arm branched."""
    lines = QPainterPath()
    for i in range(6):
        a = math.radians(i * 60 - 90)
        ca, sa = math.cos(a), math.sin(a)
        lines.moveTo(0, 0)
        lines.lineTo(0.82 * ca, 0.82 * sa)
        for r, length in ((0.42, 0.2), (0.62, 0.14)):
            for side in (-1, 1):
                b = a + side * math.radians(45)
                lines.moveTo(r * ca, r * sa)
                lines.lineTo(
                    r * ca + length * math.cos(b), r * sa + length * math.sin(b)
                )
    hub = QPainterPath()
    hub.addEllipse(QPointF(0, 0), 0.14, 0.14)
    return _stroke(lines, 0.09).united(hub).simplified()


_EMBLEMS: dict[str, QPainterPath] = {}
_MAKERS: dict[Season, Callable[[], QPainterPath]] = {
    "Spring": _spring,
    "Summer": _summer,
    "Autumn": _autumn,
    "Winter": _winter,
}


def emblem(season: Season | Literal[""]) -> QPainterPath:
    """The season's emblem in a unit circle (Spring for an unknown one)."""
    key = season if season in _MAKERS else "Spring"
    if key not in _EMBLEMS:
        _EMBLEMS[key] = _MAKERS[key]()
    return _EMBLEMS[key]


def placed(path: QPainterPath, c: QPointF, r: float) -> QPainterPath:
    return QTransform().translate(c.x(), c.y()).scale(r, r).map(path)


def circle_path(c: QPointF, r: float) -> QPainterPath:
    path = QPainterPath()
    path.addEllipse(c, r, r)
    return path


def flower_heart(season: Season | Literal[""], c: QPointF, r: float) -> QPointF:
    """Where the Spring flower's heart sits in an emblem of radius `r`."""
    return c + QPointF(0, -0.22 * r) if season == "Spring" else c
