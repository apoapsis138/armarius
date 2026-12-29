"""A sheet of paper as an image: the laid paper every theme's page starts
from (grain, fibres, a little mottling and the faint chain lines of the
mould; vellum by candlelight on a dark palette; ruled for a draft), and
how dark or light a page's ground gets, for checking text stands out on
it.
"""

from __future__ import annotations

import random
import sys
from collections import Counter
from functools import cache

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QRadialGradient, qRgba

from ...style.palettes import Palette

#: The side of one tile of paper, in pixels.
TILE = 512

#: Precomputed sRGB channel linearization (WCAG 2 relative luminance).
_LINEAR = tuple(
    (c / 255) / 12.92 if (c / 255) <= 0.03928 else ((c / 255 + 0.055) / 1.055) ** 2.4
    for c in range(256)
)


def shade(colour: str, alpha: int) -> QColor:
    """`colour` let through at `alpha` (0 to 255)."""
    shaded = QColor(colour)
    shaded.setAlpha(alpha)
    return shaded


def translucent(colour: str, alpha: int) -> str:
    """`colour` at `alpha`, as a style sheet's #AARRGGBB."""
    return shade(colour, alpha).name(QColor.NameFormat.HexArgb)


def grain(p: Palette) -> str:
    """The colour marks in the paper are drawn in (its fibres, a draft's
    ruling, a House's texture): the paper's sheen on a dark page and its
    fleck on a light one, so they show in either brightness."""
    return p["paper-sheen"] if p.dark else p["paper-fleck"]


@cache
def _grain_bytes() -> bytes:
    """Deterministic byte field backing the paper's monochrome grain mask."""
    return random.Random(7).randbytes(TILE * TILE)


def _grain_image(p: Palette) -> QImage:
    """One tile of translucent grain flecks and sheen in `p`'s colours,
    matching the density and alpha distribution of TILE*TILE//3 random points."""
    sheen = QColor(p["paper-sheen"])
    fleck = QColor(p["paper-fleck"])
    sr, sg, sb = sheen.red(), sheen.green(), sheen.blue()
    fr, fg, fb = fleck.red(), fleck.green(), fleck.blue()
    sheen_hi = 10 if p.dark else 22
    fleck_hi = 30 if p.dark else 20
    table = [0] * 256
    # ~1/6 of pixels take a sheen speck and ~1/6 take a fleck speck (matching
    # TILE*TILE//3 total draws), with a few double-hit entries matching Poisson
    # overlap.
    for idx in range(1, 41):
        alpha = 6 + ((idx - 1) * (sheen_hi - 6)) // 39
        table[idx] = qRgba(sr, sg, sb, alpha)
    for idx in range(41, 44):
        single = 6 + ((idx - 41) * (sheen_hi - 6)) // 2
        alpha = min(255, single + single * (255 - single) // 255)
        table[idx] = qRgba(sr, sg, sb, alpha)
    for idx in range(44, 84):
        alpha = 6 + ((idx - 44) * (fleck_hi - 6)) // 39
        table[idx] = qRgba(fr, fg, fb, alpha)
    for idx in range(84, 87):
        single = 6 + ((idx - 84) * (fleck_hi - 6)) // 2
        alpha = min(255, single + single * (255 - single) // 255)
        table[idx] = qRgba(fr, fg, fb, alpha)
    image = QImage(_grain_bytes(), TILE, TILE, TILE, QImage.Format.Format_Indexed8)
    image.setColorTable(table)
    return image


def _wrap_offsets(pos: float, radius: float) -> tuple[int, ...]:
    """Tile offsets needed so a blot at `pos` of `radius` wraps across any
    edge it crosses without drawing off-tile copies."""
    offsets = [0]
    if pos - radius < 0:
        offsets.append(TILE)
    if pos + radius > TILE:
        offsets.append(-TILE)
    return tuple(offsets)


def laid_paper(p: Palette) -> QImage:
    """One tile of paper in palette `p`; the same every time it is made."""
    chance = random.Random(7)
    tile = QImage(TILE, TILE, QImage.Format.Format_RGB32)
    tile.fill(QColor(p["background"]))
    painter = QPainter(tile)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    # Mottling: soft blots of every size, wrapped only across edges they cross.
    painter.setPen(Qt.PenStyle.NoPen)
    fleck_clear = shade(p["paper-fleck"], 0)
    for _ in range(50):
        x, y = chance.uniform(0, TILE), chance.uniform(0, TILE)
        radius = chance.uniform(30, 110)
        blot = shade(p["paper-fleck"], chance.randint(3, 8))
        for dx in _wrap_offsets(x, radius):
            for dy in _wrap_offsets(y, radius):
                centre = QPointF(x + dx, y + dy)
                soft = QRadialGradient(centre, radius)
                soft.setColorAt(0, blot)
                soft.setColorAt(1, fleck_clear)
                painter.setBrush(soft)
                painter.drawEllipse(centre, radius, radius)
    # The grain.
    painter.drawImage(0, 0, _grain_image(p))
    # Fibres.
    fibre = grain(p)
    for _ in range(60):
        x, y = chance.uniform(0, TILE), chance.uniform(0, TILE)
        painter.setPen(
            QPen(
                shade(
                    fibre,
                    chance.randint(5, 12) if p.dark else chance.randint(14, 30),
                ),
                0.7,
            )
        )
        painter.drawLine(
            QPointF(x, y),
            QPointF(x + chance.uniform(-14, 14), y + chance.uniform(-6, 6)),
        )
    # The chain lines the mould leaves in laid paper.
    if not p.dark and not p.ruled:
        painter.setPen(QPen(shade(p["paper-fleck"], 10), 1))
        for x in range(0, TILE, 48):
            painter.drawLine(x, 0, x, TILE)
    # A draft's ruling: faint lines across, as for writing.
    if p.ruled:
        painter.setPen(QPen(shade(grain(p), 14 if p.dark else 22), 1))
        for y in range(0, TILE, 32):
            painter.drawLine(0, y, TILE, y)
    painter.end()
    return tile


#: How much of a page may be darker (on a light page) or lighter (on a
#: dark one) than its worst ground: a speck of grain under a letter does
#: not stop it being read, a texture all through the text does.
SPECKS = 0.02

_RGB32_FORMATS = (
    QImage.Format.Format_RGB32,
    QImage.Format.Format_ARGB32,
    QImage.Format.Format_ARGB32_Premultiplied,
)


def worst_ground(image: QImage, dark: bool) -> str:
    """The ground text on `image` has to stand out against: the darkest
    of its colours on a light page (the lightest on a dark one), leaving
    out the few specks (SPECKS) a reader's eye passes over."""
    if image.format() not in _RGB32_FORMATS:
        image = image.convertToFormat(QImage.Format.Format_RGB32)
    step = 3
    width, height = image.width(), image.height()
    stride = image.bytesPerLine()
    raw = bytes(image.constBits())
    r_off, g_off, b_off = (2, 1, 0) if sys.byteorder == "little" else (1, 2, 3)
    row_len = width * 4
    s4 = step * 4
    counts: Counter[tuple[int, int, int]] = Counter()
    for y in range(0, height, step):
        off = y * stride
        row = raw[off : off + row_len]
        counts.update(zip(row[r_off::s4], row[g_off::s4], row[b_off::s4], strict=True))
    lin = _LINEAR
    ranked = sorted(
        (
            (0.2126 * lin[r] + 0.7152 * lin[g] + 0.0722 * lin[b], r, g, b, count)
            for (r, g, b), count in counts.items()
        ),
        reverse=dark,
    )
    target = int(sum(counts.values()) * SPECKS)
    seen = 0
    for _lum, r, g, b, count in ranked:
        seen += count
        if seen > target:
            return f"#{r:02x}{g:02x}{b:02x}"
    _, r, g, b, _ = ranked[-1]
    return f"#{r:02x}{g:02x}{b:02x}"
