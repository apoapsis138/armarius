"""The Mystery Cults' looks: the family's form, and the texture each of
its Houses adds.
"""

from __future__ import annotations

import math
import random
from collections import OrderedDict
from pathlib import Path

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QRadialGradient

from ...style import fonts
from ...style.palettes import Palette
from .cult_marks import draw_acorn, feather, fur, gem, hammer, oak_leaf, tongs
from .flourish import alpha, corners_of, fading
from .look import Look, wrapped, wrapped_marks
from .vellum import TILE, grain, shade


def _ring(
    painter: QPainter, x: float, y: float, r: float, colour: QColor, width: float
) -> None:
    painter.setPen(QPen(colour, width))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(QPointF(x, y), r, r)


def _loop(painter: QPainter, cx: float, cy: float, half: float, colour: QColor) -> None:
    """A loop of the infinite (a figure of eight on its side), `half`
    from its centre to each end."""
    path = QPainterPath()
    for i in range(65):
        t = math.tau * i / 64
        d = 1 + math.sin(t) ** 2
        x, y = half * math.cos(t) / d, half * math.sin(t) * math.cos(t) / d
        if i == 0:
            path.moveTo(cx + x, cy + y)
        else:
            path.lineTo(cx + x, cy + y)
    painter.setPen(QPen(colour, 1.2))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path)


class MysteryCult(Look):
    """The Mystery Cults' form: the circle an initiate is brought inside.
    Round and closed: a frame with rounded corners and a ring at each,
    chains of linked rings through the headpiece, a loop of the infinite
    under a title, and headings in Uncial Antiqua."""

    heading_family = title_family = fonts.DISPLAY
    frames_window = True

    def frame(self, painter: QPainter, rect: QRectF, p: Palette) -> None:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(p["accent"]), 1.2))
        painter.drawRoundedRect(rect, 12, 12)
        painter.setPen(QPen(alpha(p["accent"], 110), 0.6))
        painter.drawRoundedRect(rect.adjusted(4, 4, -4, -4), 9, 9)

    def corners(self, painter: QPainter, rect: QRectF, p: Palette, arm: float) -> None:
        gilt = QColor(p["accent"])
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for x, y, sx, sy in corners_of(rect.adjusted(2, 2, -2, -2)):
            _ring(painter, x + sx * 6, y + sy * 6, 4, gilt, 1.1)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(gilt)
            painter.drawEllipse(QPointF(x + sx * 6, y + sy * 6), 1.2, 1.2)
            painter.drawEllipse(QPointF(x + sx * (arm + 4), y + sy * 1), 1.1, 1.1)
            painter.drawEllipse(QPointF(x + sx * 1, y + sy * (arm + 4)), 1.1, 1.1)

    def heading_rule(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        gilt = p["accent"]
        _ring(painter, 9, cy, 4.5, QColor(gilt), 1.2)
        _ring(painter, 18, cy, 2.5, QColor(gilt), 1.0)
        start = 26
        painter.setPen(fading(gilt, start, width * 0.8, 1.2))
        painter.drawLine(QPointF(start, cy), QPointF(width * 0.8, cy))

    def short_rule(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        gilt = p["accent"]
        cx = width / 2
        _loop(painter, cx, cy, 13, QColor(gilt))
        for side in (-1, 1):
            near, far = cx + side * 20, cx + side * 210
            painter.setPen(fading(gilt, near, far, 1.1))
            painter.drawLine(QPointF(near, cy), QPointF(far, cy))

    def headpiece_centre(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        gilt = QColor(p["accent"])
        cx = width / 2
        _ring(painter, cx, cy, 11, gilt, 1.3)
        _loop(painter, cx, cy, 9, gilt)
        for side in (-1, 1):
            _ring(painter, cx + side * 24, cy, 5, gilt, 1.1)
            _ring(painter, cx + side * 35, cy, 3, gilt, 1.0)

    def band(
        self, painter: QPainter, width: float, cy: float, inner: float, p: Palette
    ) -> None:
        gilt = p["accent"]
        cx = width / 2
        for side in (-1, 1):
            near, far = cx + side * inner, cx + side * (width / 2 - 6)
            x = near
            while (far - x) * side > 0:
                left = 1 - abs(x - near) / abs(far - near)
                _ring(painter, x, cy, 4.5, alpha(gilt, int(255 * left**1.2)), 1.0)
                x += side * 7

    def tail_flank(
        self, painter: QPainter, cx: float, cy: float, inner: float, p: Palette
    ) -> None:
        gilt = QColor(p["accent"])
        for side in (-1, 1):
            _ring(painter, cx + side * inner, cy, 3, gilt, 1.0)
            near, far = cx + side * (inner + 7), cx + side * (inner + 130)
            painter.setPen(fading(p["accent"], near, far, 1.0))
            painter.drawLine(QPointF(near, cy), QPointF(far, cy))


def _spiral(
    painter: QPainter, at: QPointF, radius: float, turns: float, way: int = 1
) -> None:
    """A spiral from `at` out to `radius` in `turns` turns, clockwise on
    screen (`way` -1 the other way), in the painter's pen."""
    path = QPainterPath(at)
    steps = round(turns * 36)
    for i in range(1, steps + 1):
        t = i / steps
        angle = way * math.tau * turns * t
        path.lineTo(
            at + QPointF(radius * t * math.cos(angle), radius * t * math.sin(angle))
        )
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path)


class Criamon(MysteryCult):
    """House Criamon: the dark of the Cave of Twisting Shadows, its walls
    marked as its magi mark their skin: loops of the infinite, rings within
    rings for the circle of time, and small spirals, worn so faint into the
    rock they are half lost in it, dark or sunlit."""

    def texture(self, painter: QPainter, p: Palette, strength: float) -> None:
        chance = random.Random(13)
        ink = grain(p)
        for _ in range(28):
            centre = QPointF(chance.uniform(0, TILE), chance.uniform(0, TILE))
            kind = chance.choice(("loop", "rings", "spiral"))
            size = chance.uniform(10, 34) if kind != "rings" else chance.uniform(30, 90)
            opacity = round(chance.randint(14, 26) * strength * 0.5)
            colour = shade(ink, opacity)

            def mark(
                at_painter: QPainter,
                at: QPointF,
                kind: str = kind,
                size: float = size,
                colour: QColor = colour,
            ) -> None:
                at_painter.setPen(QPen(colour, 0.9))
                at_painter.setBrush(Qt.BrushStyle.NoBrush)
                if kind == "loop":
                    _loop(at_painter, at.x(), at.y(), size, colour)
                elif kind == "rings":
                    for ring in (1.0, 0.72, 0.44):
                        at_painter.drawEllipse(at, size * ring, size * ring)
                else:
                    _spiral(at_painter, at, size, 2.5)

            wrapped(painter, centre, mark)


class Bjornaer(MysteryCult):
    """House Bjornaer: a pale hide, its grain pricked with pores and
    softly creased, sewn along stitched seams in the ochre's thread; fur
    along the frame, and feathers hung from the family's rings and lying
    along its rules, for the heartbeasts."""

    #: Maximum cached frame sizes for Bjornaer's border fur (LRU).
    _MAX_FUR = 16

    def __init__(
        self, mark: Path | None = None, *, sign_mark: Path | None = None
    ) -> None:
        super().__init__(mark, sign_mark=sign_mark)
        self._fur: OrderedDict[tuple[int, int], list[QLineF]] = OrderedDict()

    def texture(self, painter: QPainter, p: Palette, strength: float) -> None:
        chance = random.Random(37)
        fleck = p["paper-fleck"]
        # The grain: pores, scattered over the whole hide.
        painter.setPen(Qt.PenStyle.NoPen)
        for _ in range(700):
            painter.setBrush(shade(fleck, round(chance.randint(14, 30) * strength)))
            painter.drawEllipse(
                QPointF(chance.uniform(0, TILE), chance.uniform(0, TILE)),
                chance.uniform(0.5, 1.1),
                chance.uniform(0.5, 1.0),
            )

        # Soft creases where the hide has been worked.
        def crease(at_painter: QPainter, at: QPointF, rng: random.Random) -> None:
            reach = rng.uniform(30, 90)
            bend = QPointF(reach / 2, rng.uniform(-14, 14))
            path = QPainterPath(at)
            path.quadTo(at + bend, at + QPointF(reach, rng.uniform(-8, 8)))
            at_painter.setPen(
                QPen(shade(fleck, round(rng.randint(12, 22) * strength)), 0.7)
            )
            at_painter.setBrush(Qt.BrushStyle.NoBrush)
            at_painter.drawPath(path)

        wrapped_marks(painter, chance, 26, crease)
        # The seams, one each way, running whole across the tile: the join
        # and a running stitch over it in the ochre's thread.
        # Faded thread, half sunk into the hide.
        thread = shade(p["accent"], round(32 * strength))
        join = shade(fleck, round(16 * strength))
        stitch = TILE / 64
        for along in (TILE * 0.31, TILE * 0.67):
            painter.setPen(QPen(join, 0.8))
            painter.drawLine(QPointF(0, along), QPointF(TILE, along))
            painter.drawLine(QPointF(along, 0), QPointF(along, TILE))
            painter.setPen(QPen(thread, 1.2))
            for i in range(64):
                at = i * stitch
                painter.drawLine(
                    QPointF(at + 1, along - 2.5), QPointF(at + stitch - 2, along + 2.5)
                )
                painter.drawLine(
                    QPointF(along - 2.5, at + 1), QPointF(along + 2.5, at + stitch - 2)
                )

    def frame(self, painter: QPainter, rect: QRectF, p: Palette) -> None:
        super().frame(painter, rect, p)
        key = (round(rect.width()), round(rect.height()))
        lines = self._fur.get(key)
        if lines is not None:
            self._fur.move_to_end(key)
        else:
            lines = fur(rect.width(), rect.height())
            self._fur[key] = lines
            if len(self._fur) > self._MAX_FUR:
                self._fur.popitem(last=False)
        painter.save()
        painter.translate(rect.topLeft())
        painter.setPen(QPen(alpha(p["accent"], 150), 0.6))
        painter.drawLines(lines)
        painter.restore()

    def corners(self, painter: QPainter, rect: QRectF, p: Palette, arm: float) -> None:
        super().corners(painter, rect, p, arm)
        colour = alpha(p["accent"], 220)
        for x, y, sx, sy in corners_of(rect.adjusted(2, 2, -2, -2)):
            # Hung from the ring and lying along the side, inside the
            # frame's margin.
            angle = math.pi / 2 if sy > 0 else -math.pi / 2
            feather(painter, QPointF(x + sx * 4, y + sy * 10), angle, arm * 1.1, colour)

    def heading_rule(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        gilt = p["accent"]
        _ring(painter, 9, cy, 4.5, QColor(gilt), 1.2)
        feather(painter, QPointF(15, cy), -0.12, 24, QColor(gilt))
        start = 42
        painter.setPen(fading(gilt, start, width * 0.8, 1.2))
        painter.drawLine(QPointF(start, cy), QPointF(width * 0.8, cy))

    def headpiece_centre(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        gilt = QColor(p["accent"])
        cx = width / 2
        _ring(painter, cx, cy, 11, gilt, 1.3)
        _loop(painter, cx, cy, 9, gilt)
        for side in (-1, 1):
            angle = 0.0 if side == 1 else math.pi
            feather(painter, QPointF(cx + side * 15, cy), angle, 26, gilt)


class Merinita(MysteryCult):
    """House Merinita: the shadows of oak leaves and acorns on the page, a
    moss-dark one at twilight or birch at midday, barely there; leaves
    sprung from the family's rings and lying along its rules, and an oak's
    vine through the headpiece."""

    def texture(self, painter: QPainter, p: Palette, strength: float) -> None:
        chance = random.Random(43)
        sheen = grain(p)

        def leaf(at_painter: QPainter, at: QPointF, rng: random.Random) -> None:
            colour = shade(sheen, round(rng.randint(16, 30) * strength * 0.5))
            oak_leaf(
                at_painter,
                at,
                rng.uniform(0, math.tau),
                rng.uniform(26, 62),
                colour,
                filled=rng.random() < 0.5,
            )

        def acorn(at_painter: QPainter, at: QPointF, rng: random.Random) -> None:
            colour = shade(sheen, round(rng.randint(18, 30) * strength * 0.5))
            draw_acorn(at_painter, at, rng.uniform(10, 16), colour)

        wrapped_marks(painter, chance, 24, leaf)
        wrapped_marks(painter, chance, 5, acorn)

    def corners(self, painter: QPainter, rect: QRectF, p: Palette, arm: float) -> None:
        super().corners(painter, rect, p, arm)
        leaf = alpha(p["heading"], 200)
        for x, y, sx, sy in corners_of(rect.adjusted(2, 2, -2, -2)):
            ring = QPointF(x + sx * 6, y + sy * 6)
            along = 0.0 if sx > 0 else math.pi
            down = math.pi / 2 if sy > 0 else -math.pi / 2
            # Lying close along the frame's two sides, inside its margin.
            oak_leaf(
                painter,
                ring + QPointF(sx * 4, -sy * 2),
                along + sy * sx * 0.08,
                arm * 0.8,
                leaf,
            )
            oak_leaf(
                painter,
                ring + QPointF(-sx * 2, sy * 4),
                down - sy * sx * 0.08,
                arm * 0.8,
                leaf,
            )

    def heading_rule(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        gilt = p["accent"]
        _ring(painter, 9, cy, 4.5, QColor(gilt), 1.2)
        oak_leaf(painter, QPointF(14, cy), -0.1, 20, QColor(p["heading"]))
        start = 38
        painter.setPen(fading(gilt, start, width * 0.8, 1.2))
        painter.drawLine(QPointF(start, cy), QPointF(width * 0.8, cy))

    def headpiece_centre(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        cx = width / 2
        _ring(painter, cx, cy, 11, QColor(p["accent"]), 1.3)
        draw_acorn(painter, QPointF(cx, cy - 8), 15, QColor(p["heading"]))
        for side in (-1, 1):
            angle = 0.0 if side == 1 else math.pi
            oak_leaf(
                painter, QPointF(cx + side * 13, cy), angle, 24, QColor(p["heading"])
            )

    def band(
        self, painter: QPainter, width: float, cy: float, inner: float, p: Palette
    ) -> None:
        cx = width / 2
        for side in (-1, 1):
            near, far = cx + side * inner, cx + side * (width / 2 - 6)
            # The vine: a stem winding outward, a leaf at each turn,
            # springing up and down in turn.
            stem = QPainterPath(QPointF(near, cy))
            x, i = near, 0
            while (far - x) * side > 0:
                step = side * min(22.0, abs(far - x))
                stem.quadTo(
                    QPointF(x + step / 2, cy + (4 if i % 2 else -4)),
                    QPointF(x + step, cy),
                )
                left = 1 - abs(x - near) / abs(far - near)
                if abs(far - x) > 14:
                    up = -1 if i % 2 else 1
                    angle = math.atan2(up * 0.9, side)
                    oak_leaf(
                        painter,
                        QPointF(x + step / 2, cy + up * -1),
                        angle,
                        12,
                        alpha(p["heading"], int(230 * left**1.2)),
                    )
                x += step
                i += 1
            painter.setPen(fading(p["accent"], near, far, 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(stem)


class Verditius(MysteryCult):
    """House Verditius: soot-dark metal at night or ash-pale by day,
    planished all over with faint dents and catching the forge's light in a
    few soft glints of polish; a stone set in each of the family's rings,
    and hammer and tongs crossed in the headpiece."""

    def texture(self, painter: QPainter, p: Palette, strength: float) -> None:
        chance = random.Random(47)
        sheen = grain(p)
        # The forge's light: the gold of the headings by night, the
        # copper by day.
        forge = p["heading"] if p.dark else p["accent"]

        # The planishing: each dent a crescent of light on its upper side.
        def dent(at_painter: QPainter, at: QPointF, rng: random.Random) -> None:
            r = rng.uniform(5, 13)
            at_painter.setPen(
                QPen(shade(sheen, round(rng.randint(10, 20) * strength)), 0.8)
            )
            at_painter.setBrush(Qt.BrushStyle.NoBrush)
            box = QRectF(at.x() - r, at.y() - r * 0.8, 2 * r, 1.6 * r)
            at_painter.drawArc(box, 30 * 16, 120 * 16)

        # Where the metal is worn bright, a broad soft glint of the forge's
        # light, part of the surface rather than lying on it.
        def glint(at_painter: QPainter, at: QPointF, rng: random.Random) -> None:
            reach = rng.uniform(50, 110)
            light = QRadialGradient(at, reach)
            light.setColorAt(0, shade(forge, round(rng.randint(8, 14) * strength)))
            light.setColorAt(1, shade(forge, 0))
            at_painter.setPen(Qt.PenStyle.NoPen)
            at_painter.setBrush(QBrush(light))
            at_painter.drawEllipse(at, reach, reach * 0.6)

        wrapped_marks(painter, chance, 6, glint)
        wrapped_marks(painter, chance, 240, dent)

    def corners(self, painter: QPainter, rect: QRectF, p: Palette, arm: float) -> None:
        super().corners(painter, rect, p, arm)
        setting = QColor(p["heading"])
        for x, y, sx, sy in corners_of(rect.adjusted(2, 2, -2, -2)):
            # The stone set in the ring itself, inside the frame's margin.
            gem(painter, QPointF(x + sx * 6, y + sy * 6), 3.0, setting)

    def heading_rule(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        super().heading_rule(painter, width, cy, p)
        gem(painter, QPointF(9, cy - 4.5), 2.2, QColor(p["heading"]))

    def headpiece_centre(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        gilt = QColor(p["accent"])
        tool = QColor(p["heading"])
        cx = width / 2
        hammer(painter, QPointF(cx - 10, cy + 10), -math.pi / 4, 22, tool)
        tongs(painter, QPointF(cx + 10, cy + 10), -math.pi * 3 / 4, 24, tool)
        gem(painter, QPointF(cx, cy + 1), 3.4, tool)
        for side in (-1, 1):
            _ring(painter, cx + side * 24, cy, 5, gilt, 1.1)
            _ring(painter, cx + side * 35, cy, 3, gilt, 1.0)
