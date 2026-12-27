"""Charges for Holy Methods and Powers and the holy traditions."""

from __future__ import annotations

import math

from PySide6.QtGui import QPainterPath

from ..mark_shapes import (
    bar,
    circle,
    curve,
    flame,
    over,
    poly,
    rect,
    ring,
    rotate,
    rrect,
    star,
    stroke,
    union,
    union_of,
    vesica,
    weave,
)
from . import Charge
from .helpers import open_path, polar_point


def _candle(x: float, base: float, h: float, w: float = 8) -> QPainterPath:
    return union(rect(x - w / 2, base - h, w, h), flame(x, base - h - 2, w * 0.9, 14))


def ceremony() -> QPainterPath:
    """Candles set round an altar, each for one who joins the rite."""
    altar = union(rect(30, 66, 40, 22), rect(26, 62, 48, 6))
    cross = union(rect(47, 34, 6, 26), rect(40, 40, 20, 5))
    candles = union(
        _candle(14, 86, 26, 7),
        _candle(86, 86, 26, 7),
        _candle(28, 58, 16, 6),
        _candle(72, 58, 16, 6),
    )
    return union(altar, cross, candles)


def invocation() -> QPainterPath:
    """A prayer written on a scroll, its words rising as rays to a star."""
    sheet = rrect(26, 52, 48, 34, 3)
    rolls = union(rrect(20, 48, 60, 7, 3.5), rrect(20, 84, 60, 7, 3.5))
    words = union_of(rect(32, 60 + 7 * i, 36 - 8 * (i % 2), 2.6) for i in range(3))
    rays = union_of(
        bar(50, 44, *polar_point(50, 44, 26, a), 2.6) for a in (-130, -110, -70, -50)
    )
    return union(rolls, sheet.subtracted(words), rays, star(5, 10, 4, 50, 14))


def meditation() -> QPainterPath:
    """One flame burning still within a ring of quiet."""
    return union(
        ring(50, 52, 38, 4),
        ring(50, 52, 30, 1.8),
        flame(50, 74, 22, 44),
        rect(40, 74, 20, 6),
    )


def purity() -> QPainterPath:
    """A lily, white and upright."""
    petals = union(
        rotate(vesica(50, 32, 40, 14), 90, 50, 32),
        rotate(vesica(36, 40, 34, 12), 125, 36, 40),
        rotate(vesica(64, 40, 34, 12), 55, 64, 40),
    )
    stamens = union(bar(50, 50, 42, 22, 1.6), bar(50, 50, 58, 22, 1.6))
    stem = stroke(curve((50, 50), (52, 72), (50, 94)), 4)
    leaves = union(
        rotate(vesica(38, 78, 24, 8), -35, 38, 78),
        rotate(vesica(62, 70, 24, 8), 35, 62, 70),
    )
    return union(petals.subtracted(stamens), stem, leaves)


def intervention() -> QPainterPath:
    """Heaven's light breaking from a cloud."""
    cloud = union(
        circle(32, 28, 14),
        circle(50, 22, 17),
        circle(68, 28, 14),
        rrect(18, 26, 64, 18, 9),
    )
    rays = union_of(
        poly(
            *(
                polar_point(50, 40, 6, a - 8),
                polar_point(50, 40, 6, a + 8),
                polar_point(50, 40, 56, a + 4),
                polar_point(50, 40, 56, a - 4),
            )
        )
        for a in (50, 70, 90, 110, 130)
    )
    return union(cloud, rays.subtracted(circle(50, 40, 12)))


def transcendence() -> QPainterPath:
    """A ladder climbing to a star, as the soul climbs to God."""
    rails = union(bar(30, 94, 42, 22, 4), bar(70, 94, 58, 22, 4))
    rungs = union_of(rect(32 + 2 * i, 84 - 13 * i, 36 - 4 * i, 4) for i in range(5))
    return union(rails, rungs, star(8, 14, 5, 50, 14))


def understanding() -> QPainterPath:
    """An eye in a triangle, light going out from it."""
    tri = poly((50, 14), (88, 80), (12, 80)).subtracted(
        poly((50, 26), (78, 74), (22, 74))
    )
    eye = (
        vesica(50, 56, 28, 14).subtracted(circle(50, 56, 4.4)).united(circle(50, 56, 2))
    )
    rays = union_of(
        bar(*polar_point(50, 56, 44, a), *polar_point(50, 56, 54, a), 3)
        for a in range(-90 + 25, 270, 50)
        if not 20 < a % 360 < 160
    )
    return union(tri, eye, rays)


def wonders() -> QPainterPath:
    """A star over the waters, as creation was called out of them."""
    st = star(8, 26, 10, 50, 40)
    core = circle(50, 40, 5)
    waves = union_of(
        stroke(
            open_path(*((14 + 2 * i, y + 3 * math.sin(i * 0.5)) for i in range(37))),
            3.4,
        )
        for y in (76, 88)
    )
    return union(st.subtracted(core), waves)


def craft_amulets() -> QPainterPath:
    """An amulet on its cord, the Shield of David on its face."""
    face = rrect(26, 34, 48, 56, 6).subtracted(rrect(31, 39, 38, 46, 3))
    tri = [polar_point(50, 62, 15, a) for a in (-90, 30, 150, -90)]
    tri2 = [polar_point(50, 62, 15, a) for a in (90, 210, 330, 90)]
    hexagram = weave([open_path(*tri), open_path(*tri2)], 3, 1.4)
    cord = stroke(curve((32, 36), (50, -6), (68, 36)), 3)
    return union(face, hexagram, cord)


def dream_interpretation() -> QPainterPath:
    """Joseph's dream: the sun, the moon and the eleven stars."""
    sun = union(
        circle(36, 50, 13),
        union_of(
            bar(*polar_point(36, 50, 16, a), *polar_point(36, 50, 21, a), 2.6)
            for a in range(0, 360, 45)
        ),
    )
    moon = circle(68, 50, 13).subtracted(circle(74, 46, 11))
    stars = union_of(
        star(4, 4.5, 1.4, *polar_point(50, 50, 40, -90 + i * 360 / 11))
        for i in range(11)
    )
    return union(sun, moon, stars)


def _trefoil_end(x: float, y: float, r: float) -> QPainterPath:
    return union(
        circle(x, y, r),
        circle(x - r * 0.9, y + r * 0.9, r * 0.8),
        circle(x + r * 0.9, y + r * 0.9, r * 0.8),
    )


def holy_magic() -> QPainterPath:
    """A cross flowering at its ends, the Art turned to God, in a ring."""
    arms = union(rect(46, 16, 8, 68), rect(16, 46, 68, 8))
    ends = union(
        _trefoil_end(50, 14, 6),
        rotate(_trefoil_end(50, 14, 6), 90),
        rotate(_trefoil_end(50, 14, 6), 180),
        rotate(_trefoil_end(50, 14, 6), 270),
    )
    return union(
        arms,
        ends,
        ring(50, 50, 22, 3.4)
        .subtracted(rect(44, 0, 12, 100))
        .subtracted(rect(0, 44, 100, 12)),
    )


def ars_notoria() -> QPainterPath:
    """The seven rings of Solomon set round an open book."""
    rings = union_of(
        ring(*polar_point(50, 50, 36, -90 + i * 360 / 7), 7, 2.6) for i in range(7)
    )
    left = poly((26, 40), (49, 44), (49, 66), (26, 62))
    right = poly((74, 40), (51, 44), (51, 66), (74, 62))
    lines = union_of(rect(x, y, 16, 2) for x in (30, 54) for y in (48, 54))
    return union(rings, union(left, right).subtracted(lines))


def saints_aid() -> QPainterPath:
    """A pilgrim's scallop shell, the badge of a saint's road."""
    shell = (
        circle(50, 58, 34)
        .intersected(rect(0, 0, 100, 58))
        .united(poly((30, 58), (70, 58), (50, 80)))
    )
    ribs = union_of(
        bar(50, 80, *polar_point(50, 58, 36, a), 2) for a in range(-160, -15, 18)
    )
    hinge = union(poly((38, 76), (50, 82), (62, 76), (64, 88), (36, 88)))
    return union(shell.subtracted(ribs), hinge)


def banishing() -> QPainterPath:
    """Bell, book and candle, with which the unclean are driven out."""
    book = rrect(10, 60, 44, 30, 3).subtracted(rect(14, 64, 4, 22))
    bell = union(
        poly((64, 58), (78, 58), (86, 86), (56, 86)),
        circle(71, 54, 6),
        circle(71, 90, 4),
    )
    candle = _candle(30, 58, 22, 9)
    return union(book, bell, candle)


def gematria() -> QPainterPath:
    """The magic square of Saturn and the sigil traced through its numbers
    one to nine, a ring at the first and a bar at the last."""
    frame = rrect(12, 12, 76, 76, 4).subtracted(rrect(18, 18, 64, 64, 2))
    grid = union(
        *(rect(18 + 64 * i / 3 - 1, 18, 2, 64) for i in (1, 2)),
        *(rect(18, 18 + 64 * i / 3 - 1, 64, 2) for i in (1, 2)),
    )
    # Lo Shu: 4 9 2 / 3 5 7 / 8 1 6
    cells = {4: (0, 0), 9: (1, 0), 2: (2, 0), 3: (0, 1), 5: (1, 1), 7: (2, 1),
             8: (0, 2), 1: (1, 2), 6: (2, 2)}  # fmt: skip

    def at(n: int):
        c, r = cells[n]
        return (28.7 + 21.3 * c, 28.7 + 21.3 * r)

    sigil = stroke(open_path(*(at(n) for n in range(1, 10))), 4)
    x, y = at(1)
    start = ring(x, y, 5, 3)
    x, y = at(9)
    end = bar(x - 7, y, x + 7, y, 4)
    mark = union(sigil.subtracted(circle(*at(1), 4)), start, end)
    return union(frame, over(mark, grid, 2))


HOLY_MARKS: dict[str, Charge] = {
    "Ceremony": ceremony,
    "Invocation": invocation,
    "Meditation": meditation,
    "Purity": purity,
    "Intervention": intervention,
    "Transcendence": transcendence,
    "Understanding": understanding,
    "Wonders": wonders,
    "Craft Amulets": craft_amulets,
    "Dream Interpretation": dream_interpretation,
    "Holy Magic": holy_magic,
    "Ars Notoria": ars_notoria,
    "Saint's Aid": saints_aid,
    "Banishing": banishing,
    "Gematria": gematria,
}
