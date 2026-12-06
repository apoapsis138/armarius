"""The seasons' weather on the season dial's gilt leaf: autumn's maple
leaves and winter's snow, drifting from upper right to lower left (the
way the wheel turns), clipped to the leaf and fainter where they pass
over the season's name.

`WEATHER` keys each season to the shapes that fall in it; a season with
none (spring and summer, for now) has no weather. Each shape is drawn
once to a picture when the dial opens, as its medallions are, then
placed, turned and faded on every frame. Where each piece is comes from
a random draw seeded by the season, so the dial looks the same at a
given moment every time it turns.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPixmap

from ..models import Season
from ..style.palettes import MAPLE_LEAVES, SNOW, SNOW_EDGE, SNOWFLAKE, SNOWFLAKE_EDGE

#: The grid a shape is drawn on: its outline fills the middle 40 x 40,
#: with room round it for a stem or a stroke.
GRID = 48
OUTLINE = 40

#: How many pieces fall in a season's weather.
COUNT = 46
#: How fast a piece falls, in pixels a second on a full-size leaf (a
#: piece's own speed scales it), and how far left it drifts for each
#: pixel down.
FALL = 135.0
DRIFT = 0.8
#: How far a piece sways to each side, in pixels, and how fast.
SWAY = 6.0
SWAY_RATE = 2.4
#: How fast a piece turns, in degrees a second at most.
SPIN = 96.0
#: The width of the leaf the sizes are given for; a smaller leaf (a
#: small window) shrinks them with it.
FULL_LEAF = 440.0
#: The gilt border inside the leaf's edge, which the weather stays within.
BORDER = 14.0
#: How much fainter a piece is over the season's name, once it is shown.
HUSH = 0.65

Draw = Callable[[QPainter, bool], None]


@dataclass(frozen=True)
class Shape:
    """One kind of piece: how it is drawn on the GRID (on a dark theme or
    a light one), how big it falls (pixels across its outline, on a
    full-size leaf), and how often it falls among its weather's shapes."""

    draw: Draw
    smallest: float
    largest: float
    weight: int = 1


# -- the shapes --

#: Apoapsis's maple leaf, five lobes on a 40 x 40 grid, its stem and veins.
MAPLE_OUTLINE = [
    (20, 36), (13, 38), (15, 33), (6, 33), (9, 28), (3, 24), (8, 22),
    (2, 16), (8, 16), (7, 11), (14, 15),
    (12, 6), (16, 8), (20, 0), (24, 8), (28, 6),
    (26, 15), (33, 11), (32, 16), (38, 16),
    (32, 22), (37, 24), (31, 28), (34, 33), (25, 33), (27, 38),
]  # fmt: skip
MAPLE_VEINS = [
    ((20, 35), (20, 4)), ((20, 22), (16, 16)), ((20, 17), (24, 11)),
    ((20, 35), (5, 17)), ((12, 26), (7, 24)), ((20, 35), (35, 17)),
    ((28, 26), (33, 24)), ((20, 35), (8, 32)), ((20, 35), (32, 32)),
]  # fmt: skip


def _maple(fill: str, vein: str, stem: str) -> Draw:
    """A maple leaf in `fill`, its veins and stem in darker shades."""

    def draw(painter: QPainter, dark: bool) -> None:
        # The leaf's middle (20, 22) at the grid's.
        painter.translate(4, 2)
        painter.setPen(
            QPen(QColor(stem), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        stalk = QPainterPath(QPointF(20, 35))
        stalk.quadTo(QPointF(19, 42), QPointF(14, 46))
        painter.drawPath(stalk)
        outline = QPainterPath(QPointF(*MAPLE_OUTLINE[0]))
        for point in MAPLE_OUTLINE[1:]:
            outline.lineTo(QPointF(*point))
        outline.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(fill))
        painter.drawPath(outline)
        painter.setPen(
            QPen(QColor(vein), 1.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        )
        for start, end in MAPLE_VEINS:
            painter.drawLine(QPointF(*start), QPointF(*end))

    return draw


def _arms(painter: QPainter, colour: str, width: float) -> None:
    tone = QColor(colour)
    painter.setPen(
        QPen(
            tone,
            width,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    painter.save()
    painter.translate(GRID / 2, GRID / 2)
    for _arm in range(6):
        painter.drawLine(QPointF(0, 0), QPointF(0, -18))
        painter.drawLine(QPointF(0, -12), QPointF(-4, -15))
        painter.drawLine(QPointF(0, -12), QPointF(4, -15))
        painter.drawLine(QPointF(0, -7), QPointF(-3, -9.5))
        painter.drawLine(QPointF(0, -7), QPointF(3, -9.5))
        painter.rotate(60)
    painter.setBrush(QBrush(tone))
    painter.drawEllipse(QPointF(0, 0), 2.2, 2.2)
    painter.restore()


def _flake(painter: QPainter, dark: bool) -> None:
    """Apoapsis's snowflake: six arms with V branches and a dot at the
    middle, with an under-stroke on a light theme to show on pale paper."""
    if not dark:
        _arms(painter, SNOWFLAKE_EDGE, 3.4)
    _arms(painter, SNOWFLAKE, 1.8)


def _round_flake(painter: QPainter, dark: bool) -> None:
    """A small round flake, white, edged blue-grey on a light theme."""
    edge = QColor(SNOW if dark else SNOW_EDGE)
    edge.setAlpha(170 if dark else 235)
    painter.setPen(QPen(edge, 3.0))
    painter.setBrush(QColor(SNOW))
    painter.drawEllipse(QPointF(GRID / 2, GRID / 2), 18, 18)


#: Each season's weather: the shapes that fall in it.
WEATHER: dict[Season, tuple[Shape, ...]] = {
    "Autumn": tuple(Shape(_maple(*shades), 16, 27) for shades in MAPLE_LEAVES),
    "Winter": (Shape(_flake, 18, 30), Shape(_round_flake, 6, 10, weight=2)),
}


# -- the weather on one dial --


@dataclass(frozen=True)
class _Piece:
    """One falling piece: where it starts (0 to 1 across and down the
    room it falls through), its size (0 to 1, smallest to largest), its
    speed, its turn, its place in its sway, and which shape it is."""

    x: float
    y: float
    size: float
    speed: float
    spin: float
    phase: float
    shape: int


def _art(shape: Shape, dark: bool, scale: float) -> QPixmap:
    """`shape` drawn once, large enough for its largest piece at `scale`."""
    side = math.ceil(shape.largest * GRID / OUTLINE * scale)
    art = QPixmap(side, side)
    art.fill(Qt.GlobalColor.transparent)
    painter = QPainter(art)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(side / GRID, side / GRID)
    shape.draw(painter, dark)
    painter.end()
    return art


class Weather:
    """`season`'s weather made ready for one dial: its shapes drawn for a
    dark theme or a light one at the screen's `scale`, and its pieces
    placed. A season with no weather draws nothing."""

    def __init__(self, season: Season, dark: bool, scale: float) -> None:
        self.shapes = WEATHER.get(season, ())
        self.art = [_art(shape, dark, scale) for shape in self.shapes]
        draw = random.Random(season)
        weights = [shape.weight for shape in self.shapes]
        self.pieces = [
            _Piece(
                x=draw.random(),
                y=draw.random(),
                size=draw.random(),
                speed=draw.uniform(0.75, 1.25),
                spin=draw.uniform(-1, 1),
                phase=draw.uniform(0, math.tau),
                shape=draw.choices(range(len(self.shapes)), weights)[0],
            )
            for _ in range(COUNT if self.shapes else 0)
        ]

    def paint(
        self,
        painter: QPainter,
        leaf: QRectF,
        ms: float,
        opacity: float,
        name: QRectF,
        hush: float,
    ) -> None:
        """Draw the weather `ms` into the dial's run on the gilt `leaf`,
        at `opacity`, and fainter by `hush` (0 to 1) over the `name`."""
        if opacity <= 0 or not self.pieces:
            return
        seconds = ms / 1000
        fit = min(1.0, leaf.width() / FULL_LEAF)
        biggest = max(shape.largest for shape in self.shapes) * fit
        room = leaf.adjusted(-biggest, -biggest, biggest, biggest)
        base = painter.opacity()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setClipRect(leaf.adjusted(BORDER, BORDER, -BORDER, -BORDER))
        for piece in self.pieces:
            fallen = FALL * fit * piece.speed * seconds
            x = (piece.x * room.width() - DRIFT * fallen) % room.width()
            y = (piece.y * room.height() + fallen) % room.height()
            sway = (
                SWAY * fit * math.sin(piece.phase + SWAY_RATE * piece.speed * seconds)
            )
            spot = QPointF(room.left() + x + sway, room.top() + y)
            shape = self.shapes[piece.shape]
            across = (
                shape.smallest + piece.size * (shape.largest - shape.smallest)
            ) * fit
            side = across * GRID / OUTLINE
            faint = 1.0 - HUSH * hush if name.contains(spot) else 1.0
            painter.save()
            painter.setOpacity(base * opacity * faint)
            painter.translate(spot)
            painter.rotate(math.degrees(piece.phase) + SPIN * piece.spin * seconds)
            painter.drawPixmap(
                QRectF(-side / 2, -side / 2, side, side),
                self.art[piece.shape],
                QRectF(self.art[piece.shape].rect()),
            )
            painter.restore()
        painter.restore()
