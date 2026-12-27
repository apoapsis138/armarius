"""Charges for Elementalist, Folk Witch and Gruagachan Hedge Arts."""

from __future__ import annotations

import math

from PySide6.QtGui import QPainterPath

from ..mark_shapes import (
    bar,
    circle,
    curve,
    ellipse,
    eye,
    heart,
    line,
    move,
    outline_triangle,
    over,
    poly,
    rect,
    ring,
    rotate,
    rrect,
    scaled,
    stroke,
    union,
    union_of,
    vesica,
    weave,
)
from . import Charge
from .helpers import braid, closed_circle_path, closed_path, open_path


def elementalist_air() -> QPainterPath:
    return outline_triangle(True, True)


def elementalist_earth() -> QPainterPath:
    return outline_triangle(False, True)


def elementalist_fire() -> QPainterPath:
    return outline_triangle(True)


def elementalist_water() -> QPainterPath:
    return outline_triangle(False)


def _alembic() -> QPainterPath:
    body = union(circle(40, 62, 22), rect(33, 30, 14, 14))
    head = union(
        circle(40, 30, 13).intersected(rect(26, 16, 28, 14)), rect(27, 28, 26, 5)
    )
    beak = poly((50, 22), (84, 52), (80, 56), (48, 32))
    drip = union(circle(82, 66, 3), poly((79.5, 65), (82, 59), (84.5, 65)))
    window = circle(40, 62, 15).intersected(rect(0, 64, 100, 20))
    return union(body.subtracted(window), head, beak, drip)


def elementalist_refining() -> QPainterPath:
    """An alembic in a braided ring, the still in which the elementalist
    works an element down to its essence."""
    still = scaled(move(_alembic(), -1, -4), 0.6)
    return union(weave(braid(38, 4, 7), 4.4), still)


def cursing() -> QPainterPath:
    """A witch's poppet bound about with a cord and pierced by a pin."""
    doll = union(
        circle(50, 24, 11),
        rrect(38, 32, 24, 36, 6),
        bar(40, 40, 22, 58, 8),
        bar(60, 40, 78, 58, 8),
        bar(44, 64, 38, 90, 9),
        bar(56, 64, 62, 90, 9),
    )
    pin = union(bar(16, 32, 84, 66, 4), circle(15, 31.5, 5.5))
    bands = union_of(bar(30, y, 70, y + 4, 4) for y in (42, 52))
    face = union(
        line((45, 20), (49, 24), w=1.8),
        line((49, 20), (45, 24), w=1.8),
        line((51, 20), (55, 24), w=1.8),
        line((55, 20), (51, 24), w=1.8),
        line((45, 29), (55, 29), w=1.6),
    )
    return over(pin, over(bands, doll.subtracted(face)))


def _trefoil(cx: float, cy: float, k: float) -> QPainterPath:
    return closed_path(
        [
            (
                cx + k * (math.sin(t) + 2 * math.sin(2 * t)),
                cy + k * (math.cos(t) - 2 * math.cos(2 * t)),
            )
            for t in (2 * math.pi * i / 180 for i in range(180))
        ]
    )


def gruagach_vision() -> QPainterPath:
    """The mirror of the Pictish symbol stones, a knot worked in its glass,
    for sight and seeming."""
    glass = union(ring(50, 38, 30, 6), weave([_trefoil(50, 39, 6.4)], 4.2))
    handle = union(
        rect(46, 68, 8, 16), rrect(38, 66, 24, 5, 2), rrect(40, 84, 20, 7, 3)
    )
    return union(glass, handle)


def pictish() -> QPainterPath:
    """The double disc and Z-rod of the Pictish symbol stones."""
    discs = [closed_circle_path(28, 50, 18), closed_circle_path(72, 50, 18)]
    joint = [open_path((45, 43), (55, 43)), open_path((45, 57), (55, 57))]
    rod = open_path((18, 22), (36, 22), (64, 78), (82, 78))
    knots = weave([*discs, *joint, rod], 5.5, 2.6)

    def fleur(x: float, y: float, d: float) -> QPainterPath:
        return union(
            circle(x + d * 4, y, 4),
            circle(x + d * 8, y - 5, 3.2),
            circle(x + d * 8, y + 5, 3.2),
        )

    return union(
        knots,
        ring(28, 50, 9, 3.5),
        ring(72, 50, 9, 3.5),
        circle(28, 50, 3),
        circle(72, 50, 3),
        fleur(18, 22, -1),
        fleur(82, 78, 1),
    )


def _woven_hexagram(cx: float, cy: float, r: float, w: float) -> QPainterPath:
    """The two element triangles, fire's and water's, interlaced."""

    def triangle(turn: float) -> QPainterPath:
        return closed_path(
            [
                (
                    cx + r * math.cos(math.radians(turn + 120 * i)),
                    cy + r * math.sin(math.radians(turn + 120 * i)),
                )
                for i in range(3)
            ]
        )

    return weave([triangle(-90), triangle(90)], w)


def elementalist_summoning() -> QPainterPath:
    """The four element triangles drawn in from the braided ring to a
    point at its heart."""
    signs = [
        scaled(outline_triangle(True, True), 0.3),
        scaled(outline_triangle(False, True), 0.3),
        scaled(outline_triangle(True), 0.3),
        scaled(outline_triangle(False), 0.3),
    ]
    placed = union_of(
        move(sign, dx, dy)
        for sign, (dx, dy) in zip(
            signs, ((0, -19), (19, 0), (0, 19), (-19, 0)), strict=True
        )
    )
    return union(weave(braid(38, 4, 7), 4.4), placed, circle(50, 50, 4))


def elementalist_controlling() -> QPainterPath:
    """A sceptre crowned with the interlaced triangles of the elements."""
    rod = union(rect(47, 50, 6, 36), rrect(42, 82, 16, 6, 3), rrect(43, 52, 14, 5, 2))
    crown = _woven_hexagram(50, 30, 22, 4.6)
    return union(over(crown, rod), circle(50, 30, 4))


def elementalist_divining() -> QPainterPath:
    """An eye within the interlaced triangles of the elements."""
    look = scaled(eye(), 0.36)
    return union(_woven_hexagram(50, 50, 40, 5.4), look)


def folk_witch_magic_theory() -> QPainterPath:
    """A kitchen mortar with its pestle and a sprig of herbs, the folk
    witch's laboratory."""
    mortar = union(
        circle(50, 46, 32).intersected(rect(18, 46, 64, 30)),
        rrect(14, 42, 72, 8, 3),
        poly((36, 74), (64, 74), (68, 88), (32, 88)),
    )
    band = weave(
        [
            open_path(*((22 + 2 * i, 58 + 3 * math.sin(i * 0.9)) for i in range(29))),
            open_path(*((22 + 2 * i, 58 - 3 * math.sin(i * 0.9)) for i in range(29))),
        ],
        2,
        1.6,
    )
    mortar = mortar.subtracted(stroke(band, 3)).united(band.intersected(mortar))
    pestle = union(bar(46, 44, 76, 10, 7), circle(77, 9, 6))
    sprig = union(
        stroke(curve((40, 44), (30, 26), (26, 12)), 2.6),
        rotate(vesica(24, 24, 14, 6), 40, 24, 24),
        rotate(vesica(36, 22, 14, 6), 120, 36, 22),
        rotate(vesica(26, 14, 12, 5), 70, 26, 14),
    )
    return union(over(pestle, mortar), sprig)


def flight() -> QPainterPath:
    """A witch's besom flying before the crescent moon."""
    moon = circle(56, 46, 34).subtracted(circle(70, 36, 30))
    handle = bar(10, 86, 62, 34, 5)
    bristles = union_of(
        bar(
            60,
            36,
            60 + 30 * math.cos(math.radians(a)),
            36 - 30 * math.sin(math.radians(a)),
            3,
        )
        for a in (5, 18, 31, 44, 57, 70)
    )
    brush = union(bristles, rotate(rrect(54, 30, 16, 12, 4), -45, 62, 36))
    binding = rotate(rect(56, 31, 4, 10), -45, 62, 36)
    broom = union(handle, brush).subtracted(binding)
    return over(broom, moon)


def healing() -> QPainterPath:
    """A heart with the cross of healing cut through it."""
    cross = union(rect(45, 34, 10, 36), rect(34, 44, 32, 10))
    return heart().subtracted(cross)


def animal_healing() -> QPainterPath:
    """A horseshoe with its nail holes, the cross of healing between its
    heels."""
    shoe = ring(50, 44, 34, 12).subtracted(rect(10, 52, 80, 40))
    heels = union(rect(16, 46, 12, 32), rect(72, 46, 12, 32))
    shoe = union(shoe, heels)
    holes = union_of(
        rrect(
            50 + 28 * math.cos(math.radians(a)) - 2,
            44 + 28 * math.sin(math.radians(a)) - 3,
            4,
            6,
            1.5,
        )
        for a in (-170, -140, -110, -70, -40, -10)
    ).united(union_of(rrect(x, y, 4, 6, 1.5) for x in (20, 76) for y in (56, 68)))
    cross = union(rect(46, 50, 8, 32), rect(38, 58, 24, 8))
    return union(shoe.subtracted(holes), cross)


def _crescent() -> QPainterPath:
    """The Pictish crescent, horns up, with its pattern of circles."""
    moon = circle(50, 50, 38).subtracted(circle(50, 30, 32))
    return moon.subtracted(
        union(ring(28, 66, 6, 2.4), ring(72, 66, 6, 2.4), ring(50, 78, 5, 2.2))
    )


def _v_rod(outward: bool) -> QPainterPath:
    """The V-rod across the crescent, its heads pointing away from the
    point of the V or back toward it."""
    left, right = (16, 14), (84, 14)
    bottom = (50, 82)
    rod = weave([open_path(left, bottom, right)], 4.5)

    def head(tip: tuple[float, float], toward: tuple[float, float]) -> QPainterPath:
        dx, dy = toward[0] - tip[0], toward[1] - tip[1]
        n = math.hypot(dx, dy)
        ux, uy = dx / n, dy / n
        if outward:
            x, y = tip
            return poly(
                (x - ux * 4, y - uy * 4),
                (x + ux * 10 - uy * 7, y + uy * 10 + ux * 7),
                (x + ux * 10 + uy * 7, y + uy * 10 - ux * 7),
            )
        x, y = tip[0] + ux * 6, tip[1] + uy * 6
        return poly(
            (x + ux * 10, y + uy * 10),
            (x - uy * 7, y + ux * 7),
            (x + uy * 7, y - ux * 7),
        )

    return union(rod, head(left, bottom), head(right, bottom))


def gruagach_give() -> QPainterPath:
    """The Pictish crescent and V-rod, its heads flying outward: the
    gruagach Technique that bestows."""
    return over(_v_rod(True), _crescent())


def gruagach_take() -> QPainterPath:
    """The Pictish crescent and V-rod, its heads turned back inward: the
    gruagach Technique that removes."""
    return over(_v_rod(False), _crescent())


def gruagach_blessing() -> QPainterPath:
    """The Pictish triple disc: three rings on one bar, interlaced."""
    discs = weave(
        [
            closed_circle_path(25, 50, 16),
            closed_circle_path(50, 50, 16),
            closed_circle_path(75, 50, 16),
        ],
        5,
        2.4,
    )
    beam = union(rect(4, 45, 92, 10), circle(4, 50, 6), circle(96, 50, 6))
    return union(
        over(discs, beam), circle(25, 50, 5), circle(50, 50, 5), circle(75, 50, 5)
    )


def gruagach_curse() -> QPainterPath:
    """The serpent and Z-rod of the Pictish stones."""
    body = stroke(curve((12, 58), (24, 30), (44, 46), (62, 62), (76, 40)), 9)
    rod = union(
        stroke(open_path((20, 14), (40, 14), (60, 86), (80, 86)), 5),
        circle(17, 14, 4), circle(13, 10, 3), circle(13, 18, 3),
        circle(83, 86, 4), circle(87, 82, 3), circle(87, 90, 3),
    )  # fmt: skip
    head = union(ellipse(70, 28, 20, 15), poly((88, 36), (97, 32), (95, 41)))
    eye_ = circle(80, 33, 2.2)
    tail = poly((14, 54), (4, 66), (16, 62))
    snake = union(body, head.subtracted(eye_), tail)
    return over(rod, snake)


def gruagach_shape() -> QPainterPath:
    """The Pictish salmon, the spiral of its changing on its shoulder."""
    body = QPainterPath()
    body.moveTo(8, 50)
    body.cubicTo(24, 30, 54, 28, 74, 44)
    body.lineTo(92, 32)
    body.lineTo(86, 50)
    body.lineTo(92, 68)
    body.lineTo(74, 56)
    body.cubicTo(54, 72, 24, 70, 8, 50)
    body.closeSubpath()
    fins = union(
        poly((38, 34), (50, 24), (56, 34)),
        poly((42, 64), (52, 74), (56, 64)),
        poly((62, 62), (66, 70), (70, 58)),
    )
    spiral = QPainterPath()
    for i in range(60):
        t = i / 8
        r = 1 + 1.25 * t
        x, y = 34 + r * math.cos(t), 50 + r * math.sin(t)
        if i == 0:
            spiral.moveTo(x, y)
        else:
            spiral.lineTo(x, y)
    cuts = union(
        stroke(spiral, 2),
        stroke(curve((50, 38), (56, 50), (50, 62)), 2),
        circle(16, 47, 2.4),
    )
    return union(body, fins).subtracted(cuts)


HEDGE_TRADITION_MARKS: dict[str, Charge] = {
    "Elementalist Air": elementalist_air,
    "Elementalist Earth": elementalist_earth,
    "Elementalist Fire": elementalist_fire,
    "Elementalist Water": elementalist_water,
    "Elementalist Refining": elementalist_refining,
    "Cursing": cursing,
    "Gruagach Vision": gruagach_vision,
    "Pictish": pictish,
    "Elementalist Summoning": elementalist_summoning,
    "Elementalist Controlling": elementalist_controlling,
    "Elementalist Divining": elementalist_divining,
    "Folk Witch Magic Theory": folk_witch_magic_theory,
    "Flight": flight,
    "Healing": healing,
    "Animal Healing": animal_healing,
    "Gruagach Give": gruagach_give,
    "Gruagach Take": gruagach_take,
    "Gruagach Blessing": gruagach_blessing,
    "Gruagach Curse": gruagach_curse,
    "Gruagach Shape": gruagach_shape,
}
