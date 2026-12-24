"""The textures and small things drawn over the Societates' pages."""

from __future__ import annotations

import math
import random
from functools import cache

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)

from ...style.palettes import EX_MISCELLANEA_MOTLEY, VISIBLE, Palette, retuned
from .vellum import TILE, shade


def sea_mist(
    painter: QPainter, at: QPointF, rng: random.Random, p: Palette, strength: float
) -> None:
    """One bank of the sea mist rolling over Tytalus's page, centred at
    `at`. By day a broad, soft bank, darker or paler; by night only a long,
    flat, pale band, since round dark and pale banks smudge the night page.
    A band stays well short of a tile across, so it never meets its own
    repeat and joins into a ruled stripe."""
    reach = rng.uniform(80, 170)
    # Drawn first by day and night alike, so the day's banks stay as they were.
    paler = rng.random() < 0.6
    ink = p["paper-sheen"] if paler or p.dark else p["shadow"]
    painter.setPen(Qt.PenStyle.NoPen)
    if not p.dark:
        glow = QRadialGradient(at, reach)
        glow.setColorAt(0, shade(ink, round(rng.randint(14, 24) * strength)))
        glow.setColorAt(1, shade(ink, 0))
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(at, reach, reach * 0.4)
        return
    glow = QRadialGradient(QPointF(0, 0), reach)
    glow.setColorAt(0, shade(ink, round(rng.randint(6, 11) * strength)))
    glow.setColorAt(1, shade(ink, 0))
    painter.setBrush(QBrush(glow))
    painter.save()
    painter.translate(at)
    painter.scale(1.2, 0.2)
    painter.drawEllipse(QPointF(0, 0), reach, reach)
    painter.restore()


def draw_flame(
    painter: QPainter, base: QPointF, height: float, colour: QColor, lean: float = 0.0
) -> None:
    """A flame rising `height` from `base`, its tip leaning `lean` (a
    fraction of its height) to the right: a tall middle tongue licking up
    in an S between two shorter ones, and a smaller flame inside it."""
    for scale, fill in ((1.0, 0.45), (0.5, 0.9)):
        h, w = height * scale, height * scale * 0.38
        at = base + QPointF(0, -h * (1 - scale) * 0.1)

        def point(x: float, y: float, at: QPointF = at, h: float = h) -> QPointF:
            return at + QPointF(x + lean * h * -y / h, y)

        path = QPainterPath(point(-w * 0.55, -h * 0.05))
        # The left tongue, the dip, the middle tongue's S to its tip...
        path.quadTo(point(-w * 1.1, -h * 0.35), point(-w * 0.75, -h * 0.62))
        path.quadTo(point(-w * 0.45, -h * 0.42), point(-w * 0.28, -h * 0.4))
        path.cubicTo(
            point(-w * 0.55, -h * 0.65), point(w * 0.15, -h * 0.75), point(0, -h)
        )
        # ...down its right side to the right tongue, and round the foot.
        path.cubicTo(
            point(w * 0.5, -h * 0.75),
            point(w * 0.15, -h * 0.55),
            point(w * 0.4, -h * 0.42),
        )
        path.quadTo(point(w * 0.55, -h * 0.5), point(w * 0.7, -h * 0.58))
        path.quadTo(point(w * 1.05, -h * 0.25), point(w * 0.55, -h * 0.05))
        path.quadTo(at + QPointF(0, h * 0.08), point(-w * 0.55, -h * 0.05))
        inside = QColor(colour)
        inside.setAlphaF(colour.alphaF() * fill)
        painter.setPen(QPen(colour, 0.7))
        painter.setBrush(inside)
        painter.drawPath(path)


#: How far in from a light Flambeau page's edge its char reaches: short of
#: the top bar's crumbs and a dialog's title, so no text sits on it.
CHAR_DEPTH = 9


def charred(size: QSize, p: Palette, ratio: float) -> QPixmap:
    """A light Flambeau page's charred edges, `size` large, on clear, drawn
    at the screen's `ratio` of pixels to each point: a burnt rim browning
    inward, and burns of every size, unevenly spaced and long along each
    edge. Each edge's burns are laid from its top or left end with its own
    fixed chance, so a larger page keeps the ones it had."""
    width, height = size.width(), size.height()
    image = QImage(size * ratio, QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(ratio)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    char, brown = p["shadow"], p["heading"]
    for seed, (start, along, inward, length) in enumerate(
        (
            (QPointF(0, 0), QPointF(1, 0), QPointF(0, 1), width),
            (QPointF(0, 0), QPointF(0, 1), QPointF(1, 0), height),
            (QPointF(0, height), QPointF(1, 0), QPointF(0, -1), width),
            (QPointF(width, 0), QPointF(0, 1), QPointF(-1, 0), height),
        )
    ):
        rim = QLinearGradient(start, start + inward * CHAR_DEPTH * 0.6)
        rim.setColorAt(0, shade(char, 150))
        rim.setColorAt(0.4, shade(brown, 70))
        rim.setColorAt(1, shade(brown, 0))
        painter.fillRect(
            QRectF(start, start + along * length + inward * CHAR_DEPTH).normalized(),
            QBrush(rim),
        )
        chance = random.Random(seed)
        run = chance.uniform(0, 30)
        while run < length:
            reach = chance.uniform(CHAR_DEPTH * 0.4, CHAR_DEPTH)
            at = start + along * run
            burn = QRadialGradient(at, reach)
            burn.setColorAt(0, shade(char, chance.randint(90, 160)))
            burn.setColorAt(0.45, shade(brown, chance.randint(40, 70)))
            burn.setColorAt(1, shade(brown, 0))
            painter.save()
            painter.translate(at)
            painter.rotate(math.degrees(math.atan2(along.y(), along.x())))
            painter.scale(chance.uniform(2.0, 4.0), 1.0)
            painter.translate(-at)
            painter.setBrush(QBrush(burn))
            painter.drawEllipse(at, reach, reach)
            painter.restore()
            run += chance.uniform(12, 60)
    painter.end()
    return QPixmap.fromImage(image)


def tessera(painter: QPainter, at: QPointF, side: float, rng: random.Random) -> None:
    """One small tile of a mosaic, a little out of square, at `at`, in the
    painter's brush."""
    half = side / 2
    corners = [
        at
        + QPointF(
            dx * half + rng.uniform(-0.8, 0.8), dy * half + rng.uniform(-0.8, 0.8)
        )
        for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))
    ]
    path = QPainterPath(corners[0])
    for corner in corners[1:]:
        path.lineTo(corner)
    path.closeSubpath()
    painter.drawPath(path)


def mercury(painter: QPainter, at: QPointF, size: float, colour: QColor) -> None:
    """Mercury's sign centred on `at`, `size` tall: the horns over the
    circle and the cross beneath."""
    painter.setPen(QPen(colour, max(0.8, size * 0.09)))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    r = size * 0.2
    centre = at + QPointF(0, -size * 0.05)
    painter.drawEllipse(centre, r, r)
    horns = QRectF(centre.x() - r, centre.y() - r * 2.9, 2 * r, 2 * r)
    painter.drawArc(horns, 200 * 16, 140 * 16)
    painter.drawLine(centre + QPointF(0, r), centre + QPointF(0, size * 0.5))
    painter.drawLine(
        centre + QPointF(-r * 0.8, size * 0.36), centre + QPointF(r * 0.8, size * 0.36)
    )


@cache
def lifted(dye: str, ground: str) -> str:
    """`dye` lifted in its own hue until it shows on `ground` (worked out
    once for each, not on every paint)."""
    return retuned(dye, ground, VISIBLE)


def lake_mist(
    painter: QPainter, at: QPointF, rng: random.Random, p: Palette, strength: float
) -> None:
    """One drift of mist off Cad Gadu's lake over Ex Miscellanea's
    patchwork, centred at `at`: a soft bank by day; by night a long, low,
    faint streak of fog, since a round glow on the dark page reads as a
    stray oval. A streak stays well short of a tile across, so it never
    meets its own repeat and joins into a ruled band."""
    painter.setPen(Qt.PenStyle.NoPen)
    if not p.dark:
        reach = rng.uniform(60, 120)
        glow = QRadialGradient(at, reach)
        glow.setColorAt(0, shade(p["paper-sheen"], round(110 * strength)))
        glow.setColorAt(1, shade(p["paper-sheen"], 0))
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(at, reach, reach * 0.45)
        return
    reach = rng.uniform(130, 200)
    glow = QRadialGradient(QPointF(0, 0), reach)
    glow.setColorAt(0, shade(p["paper-sheen"], round(80 * strength)))
    glow.setColorAt(1, shade(p["paper-sheen"], 0))
    painter.setBrush(QBrush(glow))
    painter.save()
    painter.translate(at)
    painter.scale(1.0, 0.1)
    painter.drawEllipse(QPointF(0, 0), reach, reach)
    painter.restore()


def patch(
    painter: QPainter, rect: QRectF, p: Palette, strength: float, chance: random.Random
) -> None:
    """One patch of Ex Miscellanea's patchwork: a page ruled its own way
    (lines, columns, a grid, dots or hatching, or bare), faintly tinted,
    its edge sewn to its neighbours'."""
    fleck = p["paper-fleck"]
    tint = chance.choice(EX_MISCELLANEA_MOTLEY)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(shade(tint, round(chance.randint(8, 16) * strength)))
    painter.drawRect(rect)
    painter.setPen(QPen(shade(fleck, round(chance.randint(12, 22) * strength)), 0.6))
    kind = chance.choice(("lines", "columns", "grid", "dots", "hatch", "bare"))
    left, top, right, bottom = rect.left(), rect.top(), rect.right(), rect.bottom()
    gap = chance.uniform(6, 11)
    if kind in ("lines", "grid"):
        y = top + gap
        while y < bottom - 2:
            painter.drawLine(QPointF(left + 4, y), QPointF(right - 4, y))
            y += gap
    if kind in ("columns", "grid"):
        x = left + gap
        while x < right - 2:
            painter.drawLine(QPointF(x, top + 4), QPointF(x, bottom - 4))
            x += gap
    if kind == "dots":
        painter.setBrush(shade(fleck, round(chance.randint(16, 26) * strength)))
        painter.setPen(Qt.PenStyle.NoPen)
        y = top + gap
        while y < bottom - 2:
            x = left + gap
            while x < right - 2:
                painter.drawEllipse(QPointF(x, y), 0.8, 0.8)
                x += gap
            y += gap
    if kind == "hatch":
        painter.save()
        painter.setClipRect(rect.adjusted(3, 3, -3, -3))
        d = left - rect.height()
        while d < right:
            painter.drawLine(QPointF(d, bottom), QPointF(d + rect.height(), top))
            d += gap
        painter.restore()
    # The seam along its top, sewn to the patch above (and, along the
    # tile's top, again along its foot, so it meets the next tile's).
    painter.setPen(QPen(shade(p["accent"], round(60 * strength)), 1.0))
    for seam in (top, TILE) if top == 0 else (top,):
        x = left + 3
        while x < right - 4:
            painter.drawLine(QPointF(x, seam - 2), QPointF(x + 4, seam + 2))
            x += 8
