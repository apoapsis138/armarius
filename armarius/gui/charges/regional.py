"""Charges for Ex Miscellanea and the regional traditions."""

from __future__ import annotations

import math

from PySide6.QtGui import QPainterPath

from ..mark_shapes import (
    bar,
    circle,
    curve,
    ellipse,
    flame,
    heart,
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
from .helpers import open_circle_path, open_path, polar_point


def control_fertility() -> QPainterPath:
    """An egg broken open, a green shoot rising out of it."""
    egg = ellipse(26, 36, 48, 58)
    jag = poly(
        (20, 60),
        (32, 54),
        (40, 62),
        (50, 52),
        (60, 62),
        (68, 54),
        (80, 60),
        (80, 0),
        (20, 0),
    )
    shell = egg.subtracted(jag)
    shoot = stroke(curve((50, 76), (50, 44), (50, 22)), 4)
    leaves = union(
        rotate(vesica(38, 26, 24, 9), 30, 38, 26),
        rotate(vesica(62, 20, 24, 9), -30, 62, 20),
    )
    return union(over(shoot, shell, 2), leaves)


def warding() -> QPainterPath:
    """A circle drawn on the ground, the staff that drew it at its edge."""
    circ = ellipse(10, 56, 80, 30).subtracted(ellipse(16, 61, 68, 20))
    staff = union(rect(70, 10, 5, 64), circle(72.5, 10, 5))
    return over(staff, circ, 2)


def comprehend_magic() -> QPainterPath:
    """A reading stone held over a star, magnifying it."""
    lens = ring(42, 42, 26, 5)
    handle = bar(60, 60, 86, 86, 8)
    inner = star(5, 18, 7, 42, 44)
    outer = union_of(star(4, 4, 1.2, x, y) for x, y in ((80, 20), (20, 84), (84, 44)))
    return union(lens, handle, inner, outer)


def sihr() -> QPainterPath:
    """A jinni's smokeless fire held within the eight-pointed star."""
    sq = rect(22, 22, 56, 56)
    st = union(sq, rotate(sq, 45)).subtracted(
        union(rect(27, 27, 46, 46), rotate(rect(27, 27, 46, 46), 45))
    )
    return union(st, flame(50, 66, 22, 36))


def solomonic_alchemy() -> QPainterPath:
    """A crucible over the fire, Solomon's seal on its side."""
    crucible = poly((24, 30), (76, 30), (66, 70), (34, 70))
    seal = star(6, 12, 6, 50, 48)
    fire = union(flame(36, 94, 12, 22), flame(50, 94, 14, 26), flame(64, 94, 12, 22))
    rim = rrect(20, 24, 60, 8, 3)
    return union(crucible.subtracted(seal), rim, fire)


def solomonic_astrology() -> QPainterPath:
    """An astrolabe: its ring, its star-pointers and its sighting rule."""
    body = ring(50, 54, 36, 5)
    shackle = union(ring(50, 12, 6, 3), rect(46, 16, 8, 4))
    rete = ring(50, 60, 20, 2.6).intersected(circle(50, 54, 32))
    pointers = union_of(
        poly(
            polar_point(50, 54, 22, a - 6),
            polar_point(50, 54, 22, a + 6),
            polar_point(50, 54, 31, a),
        )
        for a in (-150, -60, 20, 110)
    )
    rule = rotate(rect(16, 52, 68, 4), -30, 50, 54)
    return union(body, shackle, rete, pointers, rule, circle(50, 54, 4))


def solomonic_physic() -> QPainterPath:
    """The physician's flask held up to the light."""
    flask = union(circle(50, 62, 26), rect(42, 18, 16, 30))
    hollow = union(circle(50, 62, 21), rect(46, 18, 8, 30))
    level = circle(50, 62, 21).intersected(rect(0, 64, 100, 40))
    lip = rrect(38, 12, 24, 8, 3)
    rays = union_of(
        bar(*polar_point(50, 62, 32, a), *polar_point(50, 62, 40, a), 3)
        for a in (-40, -10, 170, 200)
    )
    return union(flask.subtracted(hollow), level, lip, rays)


def solomonic_storytelling() -> QPainterPath:
    """A book open under a crescent, as the tales were told by night."""
    left = poly((10, 44), (48, 52), (48, 92), (10, 84))
    right = poly((90, 44), (52, 52), (52, 92), (90, 84))
    lines = union_of(rect(x, y, 26, 2.6) for x in (16, 58) for y in (60, 68, 76))
    moon = circle(50, 24, 16).subtracted(circle(58, 18, 14))
    return union(union(left, right).subtracted(lines), moon, star(4, 5, 1.4, 70, 30))


def solomonic_travel() -> QPainterPath:
    """A carpet flying, its fringes trailing, under the stars."""
    pts = [
        (14 + 72 * t, 60 + 7 * math.sin(t * math.pi * 2))
        for t in [i / 30 for i in range(31)]
    ]
    top = [(x, y - 14) for x, y in pts]
    rug = poly(*top, *reversed(pts))
    border = poly(
        *[(x, y - 10) for x, y in pts[3:-3]],
        *reversed([(x, y - 4) for x, y in pts[3:-3]]),
    )
    fringe = union_of(bar(x, y, x - 2, y + 7, 1.8) for x, y in pts[::3])
    stars = union(
        star(4, 7, 1.8, 28, 22), star(4, 5, 1.4, 70, 18), star(4, 5, 1.4, 52, 30)
    )
    return union(rug.subtracted(border), fringe, stars)


def soban_alchemy() -> QPainterPath:
    """The Sovereign Reagent in its crowned phial."""
    phial = union(ellipse(32, 44, 36, 46), rect(44, 26, 12, 22))
    hollow = union(ellipse(37, 49, 26, 36), rect(47, 26, 6, 24))
    fill = ellipse(37, 49, 26, 36).intersected(rect(0, 68, 100, 30))
    crown = poly((36, 26), (34, 10), (42, 18), (50, 6), (58, 18), (66, 10), (64, 26))
    return union(phial.subtracted(hollow), fill, crown)


def _tcherot(sign: QPainterPath) -> QPainterPath:
    """A Tuareg leather amulet: a square pouch under a triangle, its face
    worked with a sign."""
    pouch = rrect(26, 40, 48, 44, 3)
    flap = poly((26, 40), (74, 40), (50, 14))
    fringe = union_of(rect(30 + 8 * i, 84, 3, 10) for i in range(6))
    cord = stroke(curve((50, 14), (50, 6), (50, 2)), 3)
    face = rrect(31, 45, 38, 34, 2)
    return union(flap, fringe, cord, pouch.subtracted(face), sign.intersected(face))


def disjunction() -> QPainterPath:
    """A settut amulet, its sign a ring split apart."""
    return _tcherot(
        union(
            ring(46, 62, 10, 3.4)
            .subtracted(rect(48, 0, 4, 100))
            .intersected(rect(0, 0, 49, 100)),
            ring(54, 62, 10, 3.4).intersected(rect(51, 0, 50, 100)),
        )
    )


def dislocation() -> QPainterPath:
    """A settut amulet, its sign a road folded short."""
    return _tcherot(stroke(open_path((36, 74), (64, 66), (36, 58), (64, 50)), 3.6))


def dismay() -> QPainterPath:
    """A settut amulet, its sign a stalk wilting."""
    return _tcherot(
        union(
            stroke(curve((50, 76), (52, 54), (62, 52)), 3.4),
            rotate(vesica(62, 60, 14, 6), 80, 62, 60),
        )
    )


def dismissal() -> QPainterPath:
    """A settut amulet, its sign arrows driving outward."""
    arrows = union_of(
        rotate(
            union(rect(48.5, 52, 3, 10), poly((45, 54), (55, 54), (50, 47))), a, 50, 62
        )
        for a in (0, 90, 180, 270)
    )
    return _tcherot(union(arrows, circle(50, 62, 3)))


def dissidence() -> QPainterPath:
    """A settut amulet, its sign two arrows turned against each other."""
    a = union(bar(36, 70, 56, 54, 3), poly((52, 50), (60, 50), (60, 58)))
    b = union(bar(64, 70, 44, 54, 3), poly((48, 50), (40, 50), (40, 58)))
    return _tcherot(union(a, b))


def dissolution() -> QPainterPath:
    """A settut amulet, its sign a block crumbling."""
    block = rect(38, 50, 16, 16)
    crumbs = union(
        rect(57, 58, 6, 6), rect(58, 68, 4, 4), rect(46, 70, 5, 5), rect(64, 72, 3, 3)
    )
    return _tcherot(union(block, crumbs))


def settut_divination() -> QPainterPath:
    """The seeress's cowries, cast and fallen."""

    def cowrie(x: float, y: float, r: float):
        shell = rotate(vesica(x, y, 34, 22), r, x, y)
        slit = rotate(rect(x - 12, y - 1.2, 24, 2.4), r, x, y)
        teeth = union_of(
            rotate(rect(x - 10 + 4 * i, y - 3.6, 1.8, 7.2), r, x, y) for i in range(6)
        )
        return shell.subtracted(union(slit, teeth))

    return union(cowrie(32, 30, 30), cowrie(68, 40, -20), cowrie(44, 72, 80))


def ecstatic_magic() -> QPainterPath:
    """The dancers' ring at the akelarre, a spirit rising out of it."""
    dancers = union_of(
        circle(*polar_point(50, 68, 30, a), 4.5) for a in range(0, 360, 30)
    )
    ground = ring(50, 68, 30, 2).subtracted(
        union_of(circle(*polar_point(50, 68, 30, a), 7) for a in range(0, 360, 30))
    )
    spirit = flame(50, 70, 20, 64)
    return union(dancers, ground, spirit)


def emotion_theft() -> QPainterPath:
    """A heart taken from one and carried to another."""
    a = heart(26, 64, 0.5)
    b = heart(74, 64, 0.5)
    hollow = heart(26, 64, 0.32)
    arc = stroke(curve((30, 44), (50, 14), (70, 44)), 3.4)
    head = poly((64, 40), (76, 42), (70, 52))
    return union(a.subtracted(hollow), b, arc, head)


def hermetic_viresculture() -> QPainterPath:
    """A vis plant in its pot, its buds opening as stars."""
    pot = poly((28, 66), (72, 66), (66, 94), (34, 94))
    rim = rrect(24, 62, 52, 8, 3)
    stems = union(
        stroke(curve((50, 62), (50, 40), (50, 20)), 3),
        stroke(curve((48, 62), (36, 46), (26, 34)), 3),
        stroke(curve((52, 62), (64, 46), (74, 34)), 3),
    )
    buds = union(
        star(5, 9, 3.6, 50, 16), star(5, 8, 3.2, 24, 30), star(5, 8, 3.2, 76, 30)
    )
    return union(pot, rim, stems, buds)


def _caduceus(cx: float, top: float, h: float) -> QPainterPath:
    rod = rect(cx - 1.5, top, 3, h)
    pts1 = [
        (cx + 7 * math.sin(i * 0.45), top + 6 + i * (h - 10) / 30) for i in range(31)
    ]
    pts2 = [
        (cx - 7 * math.sin(i * 0.45), top + 6 + i * (h - 10) / 30) for i in range(31)
    ]
    snakes = weave([open_path(*pts1), open_path(*pts2)], 2.4, 1.2)
    wings = union(
        rotate(vesica(cx - 8, top + 2, 14, 5), -20, cx - 8, top + 2),
        rotate(vesica(cx + 8, top + 2, 14, 5), 20, cx + 8, top + 2),
    )
    return union(rod, snakes, wings)


def set_the_stones_of_the_via() -> QPainterPath:
    """A Roman milestone, Mercury's staff cut in its face."""
    stone = union(
        rrect(28, 22, 44, 66, 4), rrect(22, 84, 56, 10, 2), ellipse(28, 14, 44, 16)
    )
    face = rrect(34, 30, 32, 50, 2)
    return union(stone.subtracted(face), _caduceus(50, 32, 46).intersected(face))


def link_the_rent_path() -> QPainterPath:
    """A road broken across, joined again by a link of chain."""
    road = poly((40, 12), (60, 12), (90, 94), (10, 94))
    gap = rect(0, 46, 100, 12)
    dash = union_of(rect(48.5, y, 3, 6) for y in (20, 34, 66, 80))
    link = weave([open_circle_path(42, 52, 10), open_circle_path(58, 52, 10)], 4.4, 1.8)
    return union(road.subtracted(union(gap, dash)), link)


def geomancy() -> QPainterPath:
    """A geomancer's sand tray, a figure of dots cast in it and the
    stylus that marked them."""
    tray = rrect(14, 18, 62, 70, 6).subtracted(rrect(20, 24, 50, 58, 3))
    figure = [(1, 2), (2, 2), (3, 1), (4, 1)]  # Fortuna Major, read top down
    dots: list[QPainterPath] = []
    for row, count in figure:
        y = 24 + row * 11.6
        xs = (45,) if count == 1 else (37, 53)
        dots += [circle(x, y, 4) for x in xs]
    stylus = rotate(union(rect(84, 10, 5, 66), poly((84, 76), (89, 76), (86.5, 86))), 0)
    return union(tray, union_of(dots), stylus)


REGIONAL_MARKS: dict[str, Charge] = {
    "Control Fertility": control_fertility,
    "Warding": warding,
    "Comprehend Magic": comprehend_magic,
    "Sihr": sihr,
    "Solomonic Alchemy": solomonic_alchemy,
    "Solomonic Astrology": solomonic_astrology,
    "Solomonic Physic": solomonic_physic,
    "Solomonic Storytelling": solomonic_storytelling,
    "Solomonic Travel": solomonic_travel,
    "Soban Alchemy": soban_alchemy,
    "Disjunction": disjunction,
    "Dislocation": dislocation,
    "Dismay": dismay,
    "Dismissal": dismissal,
    "Dissidence": dissidence,
    "Dissolution": dissolution,
    "Settut Divination": settut_divination,
    "Ecstatic Magic": ecstatic_magic,
    "Emotion Theft": emotion_theft,
    "Hermetic Viresculture": hermetic_viresculture,
    "Set the Stones of the Via": set_the_stones_of_the_via,
    "Link the Rent Path": link_the_rent_path,
    "Geomancy": geomancy,
}
