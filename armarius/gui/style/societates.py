"""The Societates' looks: the family's form, and the texture each of its
Houses adds.
"""

from __future__ import annotations

import random
from functools import partial

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)

from ...style import fonts
from ...style.palettes import EX_MISCELLANEA_MOTLEY, Palette, pigments
from .. import image_cache
from . import illumination
from .flourish import alpha, corners_of, fading, lozenge
from .look import Look, wrapped, wrapped_marks
from .societas_marks import (
    CHAR_DEPTH,
    charred_strip,
    draw_flame,
    lake_mist,
    lifted,
    mercury,
    patch,
    sea_mist,
    tessera,
)
from .vellum import TILE, grain, shade


def _chevron(
    painter: QPainter, x: float, y: float, r: float, side: int, colour: QColor
) -> None:
    """A chevron at (x, y) pointing `side` (1 right, -1 left)."""
    painter.setPen(QPen(colour, 1.3))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath(QPointF(x - side * r, y - r))
    path.lineTo(x, y)
    path.lineTo(x - side * r, y + r)
    painter.drawPath(path)


#: How far apart the Societates' pennants hang on their cord, in pixels.
PENNANT_STEP = 18.0


def _pennant(painter: QPainter, x: float, top: float, colour: QColor) -> None:
    """A small swallow-tailed pennant hanging from (x, top): a short
    banner with a notch cut up into its foot."""
    half, length, notch = 3.6, 13.0, 4.5
    path = QPainterPath(QPointF(x - half, top))
    path.lineTo(x + half, top)
    path.lineTo(x + half, top + length)
    path.lineTo(x, top + length - notch)
    path.lineTo(x - half, top + length)
    path.closeSubpath()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(colour)
    painter.drawPath(path)


class Societas(Look):
    """The Societates' form: a gathering of like minds who meet as
    equals and contend. Angular and cut: a frame whose corners are
    chamfered off with a lozenge at each cut, chevrons in place of leaves,
    a row of swallow-tailed pennants in the House's livery hung from a
    cord across the headpiece, as a tourney's lists are hung, big titles
    in blackletter (Manufacturing Consent) and section headings in the
    book face's small capitals, in the House's heading colour. A name's
    or passage's initial is a small illuminated letter: burnished gold on
    a square ground quartered in the House's pigments
    (illumination.quartered_letter), in place of the gilt-edged letter; a
    passage opens on one too (pieces.initial_letter)."""

    title_family = fonts.TITLE
    always_small_caps = True
    heading_ink = "heading"
    frames_window = True
    paints_passage_initials = True
    #: The palette keys the pennants are dyed in, in turn.
    livery: tuple[str, ...] = ("heading", "accent")

    def pennant(self, p: Palette, i: int) -> str:
        """The colour the `i`th pennant out from the centre is dyed: the
        livery's colours in turn."""
        return p[self.livery[i % len(self.livery)]]

    def paint_initial(
        self, painter: QPainter, letter: str, font: QFont, baseline: QPointF, p: Palette
    ) -> None:
        illumination.quartered_letter(painter, letter, font, baseline, pigments(p))

    def initial_advance(self, letter: str, font: QFont) -> float:
        return illumination.quartered_advance(letter, font)

    def initial_box(self, letter: str, font: QFont) -> QRectF:
        return illumination.quartered_bounds(letter, font)

    def frame(self, painter: QPainter, rect: QRectF, p: Palette) -> None:
        cut = 10.0
        path = QPainterPath(QPointF(rect.left() + cut, rect.top()))
        for x, y in (
            (rect.right() - cut, rect.top()),
            (rect.right(), rect.top() + cut),
            (rect.right(), rect.bottom() - cut),
            (rect.right() - cut, rect.bottom()),
            (rect.left() + cut, rect.bottom()),
            (rect.left(), rect.bottom() - cut),
            (rect.left(), rect.top() + cut),
        ):
            path.lineTo(x, y)
        path.closeSubpath()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(p["accent"]), 1.3))
        painter.drawPath(path)

    def corners(self, painter: QPainter, rect: QRectF, p: Palette, arm: float) -> None:
        gilt = QColor(p["accent"])
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for x, y, sx, sy in corners_of(rect.adjusted(2, 2, -2, -2)):
            painter.setPen(QPen(gilt, 1.1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            bracket = QPainterPath(QPointF(x + sx * arm, y))
            bracket.lineTo(x + sx * 6, y)
            bracket.lineTo(x, y + sy * 6)
            bracket.lineTo(x, y + sy * arm)
            painter.drawPath(bracket)
            self.corner_piece(painter, x, y, sx, sy, p)

    def corner_piece(
        self, painter: QPainter, x: float, y: float, sx: int, sy: int, p: Palette
    ) -> None:
        """The piece set at a corner's cut, (x, y) the corner and (sx, sy)
        the way into the page: a lozenge. It stays within the frame's
        margin, clear of any box on the page."""
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["accent"]))
        lozenge(painter, x + sx * 6, y + sy * 6, 2.6)

    def heading_rule(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        gilt = p["accent"]
        _chevron(painter, 8, cy, 4, 1, QColor(gilt))
        _chevron(painter, 14, cy, 4, 1, QColor(gilt))
        start = 22
        painter.setPen(fading(gilt, start, width * 0.8, 1.4))
        painter.drawLine(QPointF(start, cy), QPointF(width * 0.8, cy))
        painter.setPen(fading(gilt, start, width * 0.55, 0.6))
        painter.drawLine(QPointF(start, cy + 3), QPointF(width * 0.55, cy + 3))

    def short_rule(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        gilt = p["accent"]
        cx = width / 2
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(gilt))
        lozenge(painter, cx, cy, 4.5)
        for side in (-1, 1):
            _chevron(painter, cx + side * 10, cy, 3.5, -side, QColor(gilt))
            near, far = cx + side * 18, cx + side * 210
            painter.setPen(fading(gilt, near, far, 1.2))
            painter.drawLine(QPointF(near, cy), QPointF(far, cy))

    def headpiece_centre(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        gilt = QColor(p["accent"])
        cx = width / 2
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gilt)
        lozenge(painter, cx, cy, 8)
        for side in (-1, 1):
            _chevron(painter, cx + side * 18, cy, 6, -side, gilt)
            _chevron(painter, cx + side * 28, cy, 6, -side, gilt)

    def band(
        self, painter: QPainter, width: float, cy: float, inner: float, p: Palette
    ) -> None:
        cx = width / 2
        top = cy - 7
        for side in (-1, 1):
            near, far = cx + side * (inner + 4), cx + side * (width / 2 - 6)
            # The cord, sagging a little between the points it is tied at.
            cord = QPainterPath(QPointF(near, top))
            x = near
            while (far - x) * side > 0:
                step = side * min(PENNANT_STEP, abs(far - x))
                cord.quadTo(x + step / 2, top + 5, x + step, top)
                x += step
            painter.setPen(fading(p["accent"], near, far, 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(cord)
            # A pennant at each tie, dyed in the livery's colours in turn.
            x, i = near + side * PENNANT_STEP, 0
            while (far - x) * side > PENNANT_STEP / 2:
                left = 1 - abs(x - near) / abs(far - near)
                ink = self.pennant(p, i)
                _pennant(painter, x, top, alpha(ink, int(255 * left**1.2)))
                x += side * PENNANT_STEP
                i += 1

    def tail_flank(
        self, painter: QPainter, cx: float, cy: float, inner: float, p: Palette
    ) -> None:
        gilt = QColor(p["accent"])
        for side in (-1, 1):
            _chevron(painter, cx + side * inner, cy, 3.5, -side, gilt)
            near, far = cx + side * (inner + 7), cx + side * (inner + 130)
            painter.setPen(fading(p["accent"], near, far, 1.0))
            painter.drawLine(QPointF(near, cy), QPointF(far, cy))


class Tytalus(Societas):
    """House Tytalus: the sea-washed slate after the storm off Fudarus, by
    day or darkened by night, the sea mist rolling over it (in banks by day,
    in flat bands by night) and fine rain driven slantwise through it:
    weather in the page itself, the conflict the House grows by."""

    def texture(self, painter: QPainter, p: Palette, strength: float) -> None:
        chance = random.Random(17)
        # The sea mist, rolling in banks.
        wrapped_marks(painter, chance, 9, partial(sea_mist, p=p, strength=strength))
        # The storm: fine rain driven slantwise.
        for _ in range(110):
            x, y = chance.uniform(0, TILE), chance.uniform(0, TILE)
            length = chance.uniform(18, 60)
            pen = QPen(shade(grain(p), round(chance.randint(8, 16) * strength)), 0.6)

            def rain(
                at_painter: QPainter,
                at: QPointF,
                length: float = length,
                pen: QPen = pen,
            ) -> None:
                at_painter.setPen(pen)
                at_painter.drawLine(at, at + QPointF(length * 0.45, length))

            wrapped(painter, QPointF(x, y), rain)


class Flambeau(Societas):
    """House Flambeau: a page that has been through the fire, scorched in
    soft dark blots with the heat still in it: a dull ember glow under the
    scorch and a few live embers caught in its grain; by day, pale
    parchment smudged with soot and charred at its edges. Flames in place of
    the family's lozenges, and a name's initial quartered crimson and flame
    as a knight's shield."""

    def texture(self, painter: QPainter, p: Palette, strength: float) -> None:
        chance = random.Random(53)
        flame = p["heading"]

        # The heat left in the page: a dull glow, broad and soft.
        def heat(at_painter: QPainter, at: QPointF, rng: random.Random) -> None:
            reach = rng.uniform(60, 130)
            glow = QRadialGradient(at, reach)
            glow.setColorAt(0, shade(flame, round(rng.randint(10, 18) * strength)))
            glow.setColorAt(1, shade(flame, 0))
            at_painter.setPen(Qt.PenStyle.NoPen)
            at_painter.setBrush(QBrush(glow))
            at_painter.drawEllipse(at, reach, reach * 0.7)

        # Scorch: soft dark blots, a few embers still alive in each.
        def scorch(at_painter: QPainter, at: QPointF, rng: random.Random) -> None:
            at_painter.setPen(Qt.PenStyle.NoPen)
            for _ in range(rng.randint(3, 6)):
                r = rng.uniform(10, 26)
                burn = QRadialGradient(
                    at + QPointF(rng.uniform(-20, 20), rng.uniform(-14, 14)), r
                )
                burn.setColorAt(
                    0, shade(p["paper-fleck"], round(rng.randint(22, 40) * strength))
                )
                burn.setColorAt(1, shade(p["paper-fleck"], 0))
                at_painter.setBrush(QBrush(burn))
                at_painter.drawEllipse(burn.center(), r, r * 0.7)
            for _ in range(rng.randint(2, 5)):
                at_painter.setBrush(shade(flame, round(rng.randint(18, 34) * strength)))
                r = rng.uniform(0.6, 1.4)
                at_painter.drawEllipse(
                    at + QPointF(rng.uniform(-18, 18), rng.uniform(-10, 10)), r, r
                )

        wrapped_marks(painter, chance, 7, heat)
        wrapped_marks(painter, chance, 16, scorch)

    def paint_edges(self, painter: QPainter, rect: QRectF, p: Palette) -> None:
        """By day the fire has caught the parchment's edges: charred along
        each, unevenly, browning inward and gone CHAR_DEPTH in, before any
        text. By night the page shades as any does."""
        super().paint_edges(painter, rect, p)
        if p.dark:
            return
        size = rect.toRect().size()
        width, height = size.width(), size.height()
        if width <= 0 or height <= 0:
            return
        ratio = painter.device().devicePixelRatioF()
        left, top, right, bottom = (
            rect.left(),
            rect.top(),
            rect.right(),
            rect.bottom(),
        )
        edges = (
            (0, width, QRectF(left, top, rect.width(), CHAR_DEPTH)),
            (1, height, QRectF(left, top, CHAR_DEPTH, rect.height())),
            (2, width, QRectF(left, bottom - CHAR_DEPTH, rect.width(), CHAR_DEPTH)),
            (3, height, QRectF(right - CHAR_DEPTH, top, CHAR_DEPTH, rect.height())),
        )
        painter.save()
        painter.setClipRect(rect, Qt.ClipOperation.IntersectClip)
        for edge, length, target in edges:
            key = (charred_strip, edge, length, p["shadow"], p["heading"], ratio)
            strip = image_cache.IMAGES.kept(
                key, lambda e=edge, n=length: charred_strip(e, n, p, ratio)
            )
            painter.drawPixmap(target, strip, QRectF(strip.rect()))
        painter.restore()

    def corner_piece(
        self, painter: QPainter, x: float, y: float, sx: int, sy: int, p: Palette
    ) -> None:
        # A small flame at the cut, rising from its foot.
        fire = alpha(p["heading"], 220)
        draw_flame(painter, QPointF(x + sx * 6, y + sy * 6 + 4.5), 9, fire, sx * 0.1)

    def heading_rule(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        gilt = p["accent"]
        draw_flame(painter, QPointF(8, cy + 5), 12, QColor(p["heading"]))
        _chevron(painter, 18, cy, 4, 1, QColor(gilt))
        start = 26
        painter.setPen(fading(gilt, start, width * 0.8, 1.4))
        painter.drawLine(QPointF(start, cy), QPointF(width * 0.8, cy))
        painter.setPen(fading(gilt, start, width * 0.55, 0.6))
        painter.drawLine(QPointF(start, cy + 3), QPointF(width * 0.55, cy + 3))

    def headpiece_centre(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        gilt = QColor(p["accent"])
        cx = width / 2
        draw_flame(painter, QPointF(cx, cy + 9), 22, QColor(p["heading"]))
        for side in (-1, 1):
            _chevron(painter, cx + side * 16, cy, 6, -side, gilt)
            _chevron(painter, cx + side * 26, cy, 6, -side, gilt)


class Jerbiton(Societas):
    """House Jerbiton: the fine arts of a Byzantine city: cream vellum with
    the faintest weave of a tapestry through it, its warp in the vellum's
    own ink and its weft in purple, now and then a thread of teal; a
    tessera at each of the frame's cuts, and over the headpiece the House's own pennant flown from its staff,
    marked with mercury's sign."""

    def texture(self, painter: QPainter, p: Palette, strength: float) -> None:
        chance = random.Random(59)
        # The weave, whole across the tile: threads every few pixels (a
        # spacing that divides the tile, so it meets from tile to tile),
        # each a little stronger or fainter, as hand-spun thread is.
        step = 4
        for k in range(TILE // step):
            at = k * step + 0.5
            warp = shade(p["paper-fleck"], round(chance.randint(5, 10) * strength))
            painter.setPen(QPen(warp, 0.5))
            painter.drawLine(QPointF(at, 0), QPointF(at, TILE))
            ink = p["accent"] if chance.random() < 0.08 else p["heading"]
            weft = shade(ink, round(chance.randint(5, 10) * strength))
            painter.setPen(QPen(weft, 0.5))
            painter.drawLine(QPointF(0, at), QPointF(TILE, at))

    def corner_piece(
        self, painter: QPainter, x: float, y: float, sx: int, sy: int, p: Palette
    ) -> None:
        # A purple tessera at the cut, set a little out of square.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["heading"]))
        tessera(painter, QPointF(x + sx * 6, y + sy * 6), 4.4, random.Random(61))

    def headpiece_centre(
        self, painter: QPainter, width: float, cy: float, p: Palette
    ) -> None:
        gilt = QColor(p["accent"])
        cx = width / 2
        # The House's pennant flown from its staff, with mercury's sign.
        staff = cx - 9
        painter.setPen(QPen(gilt, 1.2))
        painter.drawLine(QPointF(staff, cy - 11), QPointF(staff, cy + 11))
        flag = QPainterPath(QPointF(staff, cy - 10))
        flag.lineTo(staff + 22, cy - 7)
        flag.lineTo(staff + 17, cy - 1)
        flag.lineTo(staff + 22, cy + 5)
        flag.lineTo(staff, cy + 3)
        flag.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["heading"]))
        painter.drawPath(flag)
        mercury(painter, QPointF(staff + 8, cy - 3), 11, QColor(p["background"]))
        for side in (-1, 1):
            _chevron(painter, cx + side * 22, cy, 6, -side, gilt)


class ExMiscellanea(Societas):
    """House Ex Miscellanea: many parts made one whole, a patchwork of
    pages from the traditions it gathers, each ruled its own way and sewn
    to the next along stitched seams, with the mist of Cad Gadu's lake
    drifting over it; its pennants dyed one muted colour for each
    tradition."""

    def pennant(self, p: Palette, i: int) -> str:
        dye = EX_MISCELLANEA_MOTLEY[i % len(EX_MISCELLANEA_MOTLEY)]
        # The dyes were chosen for the linen; by night each is lifted in its
        # own hue as far as it must be to show on the dark page.
        return lifted(dye, p["background"]) if p.dark else dye

    def texture(self, painter: QPainter, p: Palette, strength: float) -> None:
        chance = random.Random(71)
        # The patches fill the tile exactly, column by column, so they
        # meet from tile to tile.
        widths: list[float] = []
        while sum(widths) < TILE:
            widths.append(chance.uniform(70, 150))
        widths = [w * TILE / sum(widths) for w in widths]
        x = 0.0
        for width in widths:
            heights: list[float] = []
            while sum(heights) < TILE:
                heights.append(chance.uniform(60, 140))
            heights = [h * TILE / sum(heights) for h in heights]
            y = 0.0
            for height in heights:
                patch(painter, QRectF(x, y, width, height), p, strength, chance)
                y += height
            x += width
        # The seams between the columns, sewn with a running stitch (the
        # tile's own edge twice, so it meets the next tile's).
        painter.setPen(QPen(shade(p["accent"], round(60 * strength)), 1.0))
        x = 0.0
        for width in [*widths, 0.0]:
            for k in range(TILE // 8):
                y = k * 8
                painter.drawLine(QPointF(x - 2, y + 1), QPointF(x + 2, y + 5))
            x += width

        # Mist off the lake.
        wrapped_marks(painter, chance, 5, partial(lake_mist, p=p, strength=strength))
