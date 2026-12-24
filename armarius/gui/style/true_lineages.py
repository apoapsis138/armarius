"""The True Lineages' looks: the family's form, and the texture each of
its Houses adds.
"""

from __future__ import annotations

import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

from ...style import fonts
from ...style.palettes import MERCERE_COIN, MERCERE_POTSHERD, Palette
from .flourish import alpha, corners_of, fading
from .look import MARK_SIDE, Look, wrapped
from .vellum import TILE, grain, shade


def _square(painter: QPainter, x: float, y: float, r: float, colour: str) -> None:
    """A small square block centred on (x, y), with a hollow at its heart."""
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(colour))
    painter.drawRect(QRectF(x - r, y - r, 2 * r, 2 * r))
    if r >= 3:
        painter.setBrush(alpha(colour, 70))
        painter.drawRect(QRectF(x - r / 3, y - r / 3, 2 * r / 3, 2 * r / 3))


class TrueLineage(Look):
    """The True Lineages' form: an unbroken line, as their magi are
    trained from master to apprentice back to the founder. Square-cut
    and Roman: a double rule framing the page with square blocks at its
    corners, a meander running through the headpiece, square ornaments in
    place of leaves, and headings in inscriptional capitals (Cinzel)."""

    heading_family = title_family = fonts.INSCRIPTION
    frames_window = True

    def frame(self, painter: QPainter, rect: QRectF, p: Palette) -> None:
        gilt = p["accent"]
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(gilt), 1.4))
        painter.drawRect(rect)
        painter.setPen(QPen(alpha(gilt, 170), 0.6))
        painter.drawRect(rect.adjusted(4, 4, -4, -4))

    def corners(self, painter: QPainter, rect: QRectF, p: Palette, arm: float) -> None:
        gilt = p["accent"]
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for x, y, sx, sy in corners_of(rect.adjusted(2, 2, -2, -2)):
            painter.setPen(QPen(QColor(gilt), 1.1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            bracket = QPainterPath(QPointF(x + sx * arm, y))
            bracket.lineTo(x, y)
            bracket.lineTo(x, y + sy * arm)
            painter.drawPath(bracket)
            _square(painter, x + sx * 3, y + sy * 3, 3.2, gilt)
            _square(painter, x + sx * (arm + 2), y, 1.4, gilt)
            _square(painter, x, y + sy * (arm + 2), 1.4, gilt)

    def heading_rule(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        gilt = p["accent"]
        _square(painter, 8, cy, 3.6, gilt)
        _square(painter, 17, cy, 1.6, gilt)
        start = 24
        painter.setPen(fading(gilt, start, width * 0.8, 1.4))
        painter.drawLine(QPointF(start, cy), QPointF(width * 0.8, cy))
        painter.setPen(fading(gilt, start, width * 0.55, 0.6))
        painter.drawLine(QPointF(start, cy + 3), QPointF(width * 0.55, cy + 3))

    def short_rule(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        gilt = p["accent"]
        cx = width / 2
        _square(painter, cx, cy, 4, gilt)
        for side in (-1, 1):
            _square(painter, cx + side * 11, cy, 1.6, gilt)
            near, far = cx + side * 18, cx + side * 210
            painter.setPen(fading(gilt, near, far, 1.2))
            painter.drawLine(QPointF(near, cy), QPointF(far, cy))

    def headpiece_centre(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        gilt = p["accent"]
        cx = width / 2
        _square(painter, cx, cy, 7, gilt)
        for side in (-1, 1):
            _square(painter, cx + side * 20, cy, 4, gilt)
            _square(painter, cx + side * 32, cy, 2, gilt)

    def band(
        self, painter: QPainter, width: float, cy: float, inner: float, p: Palette
    ) -> None:
        gilt = p["accent"]
        cx = width / 2
        for side in (-1, 1):
            _square(painter, cx + side * inner, cy, 2.2, gilt)
            near, far = cx + side * (inner + 10), cx + side * (width / 2 - 6)
            painter.setPen(fading(gilt, near, far, 0.8))
            for dy in (-6, 6):
                painter.drawLine(QPointF(near, cy + dy), QPointF(far, cy + dy))
            # A meander between the rules: one key every 16 pixels.
            x = near
            painter.setBrush(Qt.BrushStyle.NoBrush)
            while (far - x) * side > 16:
                left = 1 - abs(x - near) / abs(far - near)
                painter.setPen(QPen(alpha(gilt, int(255 * left**1.2)), 1.1))
                key = QPainterPath(QPointF(x, cy + 3))
                for dx, dy in (
                    (0, -6),
                    (side * 10, -6),
                    (side * 10, 0),
                    (side * 5, 0),
                    (side * 5, -3),
                ):
                    key.lineTo(x + dx, cy + 3 + dy)
                key.moveTo(x + side * 10, cy + 3)
                key.lineTo(x + side * 16, cy + 3)
                painter.drawPath(key)
                x += side * 16

    def tail_flank(
        self, painter: QPainter, cx: float, cy: float, inner: float, p: Palette
    ) -> None:
        gilt = p["accent"]
        for side in (-1, 1):
            _square(painter, cx + side * inner, cy, 2.6, gilt)
            near, far = cx + side * (inner + 8), cx + side * (inner + 130)
            painter.setPen(fading(gilt, near, far, 1.0))
            painter.drawLine(QPointF(near, cy), QPointF(far, cy))


class Bonisagus(TrueLineage):
    """House Bonisagus: a theorist's vellum, laid over with the faint
    construction lines of geometry, circles struck with compasses and the
    straight lines through their centres, as Bonisagus worked out the
    Hermetic theory of magic."""

    def texture(self, painter: QPainter, p: Palette, strength: float) -> None:
        chance = random.Random(11)
        ink = grain(p)
        for _ in range(9):
            centre = QPointF(chance.uniform(0, TILE), chance.uniform(0, TILE))
            radius = chance.uniform(40, 150)
            opacity = round(chance.randint(20, 34) * strength)
            pen = QPen(shade(ink, opacity), 0.8)

            def figure(
                at_painter: QPainter,
                at: QPointF,
                radius: float = radius,
                pen: QPen = pen,
            ) -> None:
                at_painter.setPen(pen)
                at_painter.setBrush(Qt.BrushStyle.NoBrush)
                at_painter.drawEllipse(at, radius, radius)
                # A diameter and the compass point's prick at the centre.
                at_painter.drawLine(at - QPointF(radius, 0), at + QPointF(radius, 0))
                at_painter.drawEllipse(at, 1.2, 1.2)

            wrapped(painter, centre, figure)
        # Long straight construction lines, struck across the sheet.
        for _ in range(5):
            y = chance.uniform(0, TILE)
            opacity = round(chance.randint(14, 24) * strength)
            painter.setPen(QPen(shade(ink, opacity), 0.6))
            painter.drawLine(QPointF(0, y), QPointF(TILE, y))


#: The strokes the incised letters on Guernicus's marble are built from,
#: as (x0, y0, x1, y1) in a letter's box of 1 by 1.4: stems, bars and
#: diagonals, put together at random so they read as Roman capitals
#: without ever spelling a word.
_INCISED = (
    (0.0, 0.0, 0.0, 1.4),
    (1.0, 0.0, 1.0, 1.4),
    (0.0, 0.0, 1.0, 0.0),
    (0.0, 0.7, 0.8, 0.7),
    (0.0, 1.4, 1.0, 1.4),
    (0.0, 0.0, 0.5, 1.4),
    (1.0, 0.0, 0.5, 1.4),
    (0.0, 1.4, 1.0, 0.0),
)


class Guernicus(TrueLineage):
    """House Guernicus: a Roman law tablet's marble, crossed by a few long,
    soft veins, with lines of incised capitals as on the tablets the Code
    might be cut on (invented letters, never words)."""

    def texture(self, painter: QPainter, p: Palette, strength: float) -> None:
        chance = random.Random(19)
        ink = grain(p)
        # The veins: long curves wandering across the stone.
        for _ in range(6):
            start = QPointF(chance.uniform(0, TILE), chance.uniform(0, TILE))
            points = [start]
            for _ in range(4):
                last = points[-1]
                points.append(
                    last + QPointF(chance.uniform(40, 110), chance.uniform(-50, 50))
                )
            pen = QPen(shade(ink, round(chance.randint(16, 28) * strength)), 0.9)

            def vein(
                at_painter: QPainter,
                at: QPointF,
                points: list[QPointF] = points,
                pen: QPen = pen,
            ) -> None:
                shift = at - points[0]
                path = QPainterPath(points[0] + shift)
                for a, b in zip(points[1::2], points[2::2], strict=False):
                    path.quadTo(a + shift, b + shift)
                at_painter.setPen(pen)
                at_painter.setBrush(Qt.BrushStyle.NoBrush)
                at_painter.drawPath(path)

            wrapped(painter, start, vein)
        # Lines of incised capitals.
        for _ in range(4):
            x, y = chance.uniform(0, TILE), chance.uniform(0, TILE)
            size = chance.uniform(7, 11)
            pen = QPen(shade(ink, round(chance.randint(20, 32) * strength)), 1.0)
            letters = [
                chance.sample(_INCISED, chance.randint(2, 3))
                for _ in range(chance.randint(6, 11))
            ]

            def inscription(
                at_painter: QPainter,
                at: QPointF,
                size: float = size,
                pen: QPen = pen,
                letters: list[list[tuple[float, ...]]] = letters,
            ) -> None:
                at_painter.setPen(pen)
                for i, strokes in enumerate(letters):
                    left = at.x() + i * size * 1.5
                    for x0, y0, x1, y1 in strokes:
                        at_painter.drawLine(
                            QPointF(left + x0 * size, at.y() + y0 * size),
                            QPointF(left + x1 * size, at.y() + y1 * size),
                        )

            wrapped(painter, QPointF(x, y), inscription)


#: Where the Redcap's coin sits on Mercere's mark, as fractions of its
#: side: its centre and radius (Houses of Hermes: True Lineages p. 78).
COIN_AT, COIN_RADIUS = (0.535, 0.75), 0.1


class Mercere(TrueLineage):
    """House Mercere: the letters the Redcaps carry, folded and opened
    again, their creases crossing the page (faintly by night), with drops of sealing wax in
    the cap's red and a road dotted from place to place. The sign closing
    a chapter shows the mark in its own colours: the cap red, the coin
    yellow, the triangle blue."""

    def texture(self, painter: QPainter, p: Palette, strength: float) -> None:
        chance = random.Random(23)
        # The folds: a letter folded in three each way, crease and its
        # lit edge beside it. By night only a faint crease: folds crossing
        # the whole dark page, lit, would rule it like a grid.
        if p.dark:
            creases = ((QPen(shade(p["paper-fleck"], round(20 * strength)), 0.8), 0.0),)
        else:
            fold = shade(p["paper-fleck"], round(22 * strength))
            sheen = shade(p["paper-sheen"], round(120 * strength))
            creases = ((QPen(fold, 0.8), 0.0), (QPen(sheen, 0.8), 1.2))
        for step in range(3):
            at = TILE * step / 3 + TILE / 6
            for pen, offset in creases:
                painter.setPen(pen)
                painter.drawLine(QPointF(at + offset, 0), QPointF(at + offset, TILE))
                painter.drawLine(QPointF(0, at + offset), QPointF(TILE, at + offset))
        # Drops of wax.
        for _ in range(5):
            centre = QPointF(chance.uniform(0, TILE), chance.uniform(0, TILE))
            radius = chance.uniform(4, 9)
            wax = shade(p["heading"], round(chance.randint(18, 30) * strength))

            def drop(
                at_painter: QPainter,
                at: QPointF,
                radius: float = radius,
                wax: QColor = wax,
            ) -> None:
                at_painter.setPen(Qt.PenStyle.NoPen)
                at_painter.setBrush(wax)
                at_painter.drawEllipse(at, radius, radius * 0.9)

            wrapped(painter, centre, drop)
        # A road, dotted from place to place.
        road = QPen(shade(p["accent"], round(40 * strength)), 1.4)
        road.setStyle(Qt.PenStyle.DotLine)
        start = QPointF(0, chance.uniform(0, TILE))
        path = QPainterPath(start)
        for i in range(1, 5):
            path.quadTo(
                QPointF(TILE * (i - 0.5) / 4, chance.uniform(0, TILE)),
                QPointF(TILE * i / 4, start.y() if i == 4 else chance.uniform(0, TILE)),
            )
        painter.setPen(road)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

    def tail_sign(self, painter: QPainter, centre: QPointF, p: Palette) -> None:
        # The cap in the heading's red, and on it the coin and the
        # triangle in the mark's own colours.
        super().tail_sign(painter, centre, p)
        side = MARK_SIDE
        corner = centre - QPointF(side / 2, side / 2)
        coin = corner + QPointF(COIN_AT[0] * side, COIN_AT[1] * side)
        radius = COIN_RADIUS * side
        painter.setPen(QPen(QColor(p["heading"]), 0.6))
        painter.setBrush(QColor(MERCERE_COIN))
        painter.drawEllipse(coin, radius, radius)
        # The triangle points down, as on the mark.
        r = radius * 0.55
        triangle = QPainterPath(coin + QPointF(-r, -r * 0.55))
        triangle.lineTo(coin + QPointF(r, -r * 0.55))
        triangle.lineTo(coin + QPointF(0, r * 0.9))
        triangle.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(MERCERE_POTSHERD))
        painter.drawPath(triangle)


class Tremere(TrueLineage):
    """House Tremere: the dressed setts of a Roman road (the square in the
    House's mark is one of its flagstones), laid in staggered courses, worn
    and chisel-marked: pale on the iron dark, shaded on the limestone."""

    def texture(self, painter: QPainter, p: Palette, strength: float) -> None:
        chance = random.Random(29)
        ink = grain(p)
        course = TILE / 8
        for row in range(8):
            top = row * course
            # The course's stones fill the tile's width exactly, from a
            # staggered start, so the courses meet from tile to tile.
            widths: list[float] = []
            while sum(widths) < TILE:
                widths.append(chance.uniform(48, 92))
            widths = [w * TILE / sum(widths) for w in widths]
            x = chance.uniform(0, 60)
            for width in widths:
                stone = QRectF(x + 1.5, top + 1.5, width - 3, course - 3)
                # Worn low: the joints and chisel marks only just show.
                painter.setPen(
                    QPen(
                        shade(ink, round(chance.randint(12, 22) * strength * 0.5)), 0.8
                    )
                )
                painter.setBrush(Qt.BrushStyle.NoBrush)
                for dx in (-TILE, 0):
                    painter.drawRoundedRect(stone.translated(dx, 0), 3, 3)
                # A few chisel marks on some stones.
                if chance.random() < 0.4:
                    painter.setPen(
                        QPen(
                            shade(ink, round(chance.randint(14, 24) * strength * 0.5)),
                            0.7,
                        )
                    )
                    for _ in range(chance.randint(2, 4)):
                        cx = x + chance.uniform(8, width - 8)
                        cy = top + chance.uniform(8, course - 8)
                        painter.drawLine(QPointF(cx, cy), QPointF(cx + 4, cy - 3))
                x += width
