"""Wax seals, Book of Hours calendar roundels and pen-and-wash medallion
sets."""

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
    QPixmap,
    QRadialGradient,
)

from ..records import Season
from .medallion_emblems import (
    LATIN,
    circle_path,
    emblem,
    medallion_font,
    placed,
    roman,
)
from .style.paper import shade
from .style.pigment_colours import (
    INK,
)
from .themes import (
    CROWNS_PIGMENTS,
    DRAWN,
    SCENE_PIGMENTS,
    SKY_PIGMENTS,
    WASH_PIGMENTS,
    WAX_PIGMENTS,
    Palette,
)

# -- 3. a wax seal --

WAX = WAX_PIGMENTS


def _wax(g: QPainter, c: QPointF, r: float, colour: QColor, rng: random.Random) -> None:
    """A pool of wax, its rim a little uneven, lit from the upper left and
    casting a soft shadow."""
    blob = QPainterPath()
    wobble = rng.uniform(0, 1)
    for k in range(73):
        t = k / 72 * 2 * math.pi
        rr = r * (1.0 + 0.05 * math.sin(t * 5 + wobble) + 0.03 * math.sin(t * 11))
        pt = c + QPointF(rr * math.cos(t), rr * math.sin(t))
        if k:
            blob.lineTo(pt)
        else:
            blob.moveTo(pt)
    blob.closeSubpath()
    g.fillPath(blob.translated(r * 0.05, r * 0.07), QBrush(QColor(60, 40, 20, 70)))
    grad = QRadialGradient(c + QPointF(-r * 0.3, -r * 0.35), r * 1.4)
    grad.setColorAt(0, colour.lighter(150))
    grad.setColorAt(0.6, colour)
    grad.setColorAt(1, colour.darker(160))
    g.fillPath(blob, QBrush(grad))


def _pressed_ring(
    g: QPainter, c: QPointF, r: float, width: float, colour: QColor
) -> None:
    """A ring the matrix pressed into the wax: dark, with light below it."""
    g.setBrush(Qt.BrushStyle.NoBrush)
    g.setPen(QPen(colour.darker(170), width))
    g.drawEllipse(c, r, r)
    g.setPen(QPen(colour.lighter(140), 1))
    g.drawEllipse(c + QPointF(1, 1), r, r)


#: The wax a member's seal is pressed in: the red of the summer seal.
MEMBER_WAX = QColor(WAX["Summer"])


def member_seal(
    g: QPainter, c: QPointF, r: float, mark: QPixmap | None, initial: str
) -> None:
    """A magus's seal on a charter, as the wax seal medallions are drawn:
    a pool of red wax, the matrix's rim pressed into it, and in its heart
    their House's symbol (`mark`, drawn in a dark tint of the wax at 2r
    across), or their initial when they have none."""
    g.save()
    g.setRenderHint(QPainter.RenderHint.Antialiasing)
    colour = MEMBER_WAX
    _wax(g, c, r, colour, random.Random(initial + "seal"))
    _pressed_ring(g, c, r * 0.8, max(1.0, r * 0.07), colour)
    if mark is not None:
        side = mark.width() / mark.devicePixelRatio()
        corner = c - QPointF(side / 2, side / 2)
        g.drawPixmap(corner + QPointF(0.8, 0.8), _tinted(mark, colour.lighter(150)))
        g.drawPixmap(corner, _tinted(mark, colour.darker(185)))
    else:
        g.setFont(medallion_font(max(6.0, r * 0.75), bold=True))
        box = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
        g.setPen(colour.lighter(150))
        g.drawText(box.translated(0.8, 0.8), Qt.AlignmentFlag.AlignCenter, initial)
        g.setPen(colour.darker(185))
        g.drawText(box, Qt.AlignmentFlag.AlignCenter, initial)
    g.restore()


def _tinted(mark: QPixmap, colour: QColor) -> QPixmap:
    """`mark` (one colour on clear) in `colour`."""
    out = QPixmap(mark.size())
    out.setDevicePixelRatio(mark.devicePixelRatio())
    out.fill(Qt.GlobalColor.transparent)
    g = QPainter(out)
    g.drawPixmap(0, 0, mark)
    g.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    g.fillRect(out.rect(), colour)
    g.end()
    return out


def empty_seal(g: QPainter, c: QPointF, r: float, p: Palette) -> None:
    """Where a member who hasn't sworn yet would seal: a dashed ring."""
    g.save()
    g.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(p["label"]), max(1.0, r * 0.06))
    pen.setStyle(Qt.PenStyle.DashLine)
    g.setPen(pen)
    g.setBrush(Qt.BrushStyle.NoBrush)
    g.drawEllipse(c, r * 0.92, r * 0.92)
    g.restore()


def wax_seal(
    g: QPainter,
    c: QPointF,
    r: float,
    season: Season | Literal[""],
    year: int,
    _p: Palette,
) -> None:
    """The season pressed in coloured wax, its Latin name and the year in
    Roman numerals round the rim."""
    colour = QColor(WAX[season] if season else WAX["Spring"])
    _wax(g, c, r, colour, random.Random(season + "w"))
    for rr, w in ((r * 0.82, 2.0), (r * 0.6, 1.6)):
        _pressed_ring(g, c, rr, w, colour)
    legend = f"+ {LATIN[season] if season else ''} · {roman(year)} ·"
    g.setFont(medallion_font(max(5.0, r * 0.18), bold=True))
    step = 300 / max(1, len(legend))
    box = r * 0.12
    for i, ch in enumerate(legend):
        a = math.radians(-90 - 150 + i * step)
        g.save()
        g.translate(c + QPointF(r * 0.71 * math.cos(a), r * 0.71 * math.sin(a)))
        g.rotate(math.degrees(a) + 90)
        cell = QRectF(-box, -box, 2 * box, 2 * box)
        g.setPen(colour.lighter(140))
        g.drawText(cell.translated(0.8, 0.8), Qt.AlignmentFlag.AlignCenter, ch)
        g.setPen(colour.darker(190))
        g.drawText(cell, Qt.AlignmentFlag.AlignCenter, ch)
        g.restore()
    e = placed(emblem(season), c, r * 0.48)
    g.fillPath(e.translated(1.2, 1.2), QBrush(colour.lighter(150)))
    g.fillPath(e, QBrush(colour.darker(175)))


# -- 5. a Book of Hours calendar roundel --

SKY = SKY_PIGMENTS
_CROWNS = CROWNS_PIGMENTS
_SCENE = SCENE_PIGMENTS


def book_of_hours(
    g: QPainter,
    c: QPointF,
    r: float,
    season: Season | Literal[""],
    _year: int,
    p: Palette,
) -> None:
    """A calendar page's little landscape: the season's sky, a hill and a
    tree (bare in Winter), framed in red and gold."""
    top, low, ground = SKY[season] if season else SKY["Spring"]
    g.save()
    g.setClipPath(circle_path(c, r * 0.86))
    sky = QLinearGradient(c + QPointF(0, -r), c + QPointF(0, r * 0.3))
    sky.setColorAt(0, QColor(top))
    sky.setColorAt(1, QColor(low))
    g.fillRect(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), QBrush(sky))
    hill = QPainterPath(c + QPointF(-r, r * 0.3))
    hill.cubicTo(
        c + QPointF(-r * 0.4, r * 0.05),
        c + QPointF(r * 0.3, r * 0.45),
        c + QPointF(r, r * 0.2),
    )
    hill.lineTo(c + QPointF(r, r))
    hill.lineTo(c + QPointF(-r, r))
    hill.closeSubpath()
    g.setPen(QPen(INK, 1))
    g.setBrush(QBrush(QColor(ground)))
    g.drawPath(hill)
    tx, ty = c.x() + r * 0.45, c.y() + r * 0.25
    g.setPen(QPen(QColor(DRAWN["timber"]), max(1.0, r * 0.04)))
    g.drawLine(QPointF(tx, ty), QPointF(tx, ty - r * 0.35))
    if season in _CROWNS:
        g.setPen(QPen(INK, 0.8))
        g.setBrush(QBrush(QColor(_CROWNS[season])))
        g.drawEllipse(QPointF(tx, ty - r * 0.45), r * 0.2, r * 0.17)
    else:
        for s in (-1, 1):
            g.drawLine(
                QPointF(tx, ty - r * 0.25), QPointF(tx + s * r * 0.15, ty - r * 0.45)
            )
    e = placed(emblem(season), c + QPointF(-r * 0.25, -r * 0.25), r * 0.38)
    g.setPen(QPen(INK, 0.9))
    g.setBrush(QBrush(QColor(_SCENE[season] if season else DRAWN["snow"])))
    g.drawPath(e)
    g.restore()
    g.setBrush(Qt.BrushStyle.NoBrush)
    g.setPen(QPen(QColor(p["heading"]), max(1.2, r * 0.045)))
    g.drawEllipse(c, r * 0.86, r * 0.86)
    g.setPen(QPen(QColor(p["foreground"]), 1))
    g.drawEllipse(c, r * 0.94, r * 0.94)
    g.setPen(QPen(QColor(p["accent"]), max(1.0, r * 0.035)))
    g.drawEllipse(c, r * 0.9, r * 0.9)


# -- 6. pen and wash --

WASH = WASH_PIGMENTS


def pen_and_wash(
    g: QPainter,
    c: QPointF,
    r: float,
    season: Season | Literal[""],
    _year: int,
    p: Palette,
) -> None:
    """The quietest: inked and hatched over a pale wash, ringed in red."""
    wash = WASH[season] if season else WASH["Spring"]
    ink = QColor(p["foreground"])
    red = QColor(p["heading"])
    g.setBrush(QBrush(shade(wash, 55)))
    g.setPen(Qt.PenStyle.NoPen)
    g.drawEllipse(c, r * 0.8, r * 0.8)
    e = placed(emblem(season), c, r * 0.62)
    g.setBrush(QBrush(shade(wash, 140)))
    g.setPen(QPen(ink, 1.3))
    g.drawPath(e)
    g.save()
    g.setClipPath(e.intersected(circle_path(c + QPointF(r * 0.5, r * 0.5), r * 0.8)))
    g.setPen(QPen(ink, 0.7))
    k = -r
    while k < r:
        g.drawLine(c + QPointF(k - r, -r), c + QPointF(k + r, r))
        k += max(2.5, r * 0.08)
    g.restore()
    g.setBrush(Qt.BrushStyle.NoBrush)
    g.setPen(QPen(red, 1.5))
    g.drawEllipse(c, r * 0.86, r * 0.86)
    g.drawEllipse(c, r * 0.94, r * 0.94)
    g.setPen(QPen(red, 0.9))
    for k in range(16):
        a = math.radians(k * 22.5)
        g.drawEllipse(
            c + QPointF(r * 0.9 * math.cos(a), r * 0.9 * math.sin(a)), 1.3, 1.3
        )
