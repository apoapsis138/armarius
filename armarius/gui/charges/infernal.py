"""Charges for the maleficia, the Goetic Arts and the Infernal."""

from __future__ import annotations

import math

from PySide6.QtGui import QPainterPath, QTransform

from ..mark_shapes import (
    bar,
    circle,
    curve,
    ellipse,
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
from .helpers import bez, open_path, polar_point, tongue


def debauchery() -> QPainterPath:
    """A wine goblet toppled on its side, its wine run out in a pool."""
    bowl = QPainterPath()
    bowl.moveTo(32, 22)
    bowl.cubicTo(30, 42, 38, 52, 50, 54)
    bowl.cubicTo(62, 52, 70, 42, 68, 22)
    bowl.closeSubpath()
    goblet = union(
        bowl, rect(47, 53, 6, 16), circle(50, 61, 4), rrect(36, 68, 28, 5, 2)
    )
    lying = rotate(goblet, -90, 50, 50).translated(24, 4)
    pool = QPainterPath()
    pool.moveTo(46, 74)
    pool.cubicTo(42, 82, 30, 80, 16, 82)
    pool.cubicTo(2, 84, 4, 94, 20, 94)
    pool.cubicTo(40, 95, 60, 94, 74, 90)
    pool.cubicTo(62, 88, 52, 86, 50, 76)
    pool.closeSubpath()
    return union(over(lying, pool, 2))


def incantation() -> QPainterPath:
    """Lips parted on a forked tongue, the blasphemy spoken."""
    upper = poly(
        (10, 40), (30, 26), (44, 30), (50, 34), (56, 30), (70, 26), (90, 40), (50, 44)
    )
    lower = poly((12, 46), (50, 50), (88, 46), (70, 62), (50, 66), (30, 62))
    tongue = union(
        rect(44, 46, 12, 26), poly((44, 70), (56, 70), (64, 92), (50, 80), (36, 92))
    )
    return union(upper, over(tongue, lower, 2))


def consumption() -> QPainterPath:
    """A leech fastened on the skin, swollen with what it has drawn."""
    swollen = rotate(ellipse(14, 26, 64, 34), 28, 46, 43)
    neck = poly((58, 50), (70, 40), (84, 72), (76, 76))
    body = union(swollen, neck)
    rings_ = union_of(
        rotate(rect(16 + 8 * i, 10, 1.8, 70), 28, 46, 43) for i in range(1, 7)
    ).intersected(swollen)
    sucker = ellipse(70, 72, 20, 8)
    tail = rotate(ellipse(10, 24, 12, 18), 28, 16, 33)
    skin = rect(8, 80, 84, 4)
    drop = union(circle(84, 92, 3.4), poly((81, 91), (84, 85), (87, 91)))
    return union(body.subtracted(rings_), sucker, tail, skin, drop)


def effusion() -> QPainterPath:
    """A whirlwind lifting stones from the ground."""
    bands = union_of(
        stroke(
            curve(
                (50 + 3 * math.sin(i) - (34 - 6 * i), 18 + 11 * i),
                (50, 26 + 11 * i),
                (50 + 3 * math.sin(i) + (34 - 6 * i), 18 + 11 * i),
            ),
            4,
        )
        for i in range(5)
    )
    stones = union(
        rotate(rrect(10, 30, 9, 7, 2), 20, 14, 33),
        rotate(rrect(80, 52, 8, 6, 2), -30, 84, 55),
        rotate(rrect(18, 64, 7, 6, 2), 40, 21, 67),
    )
    tail = stroke(curve((48, 72), (54, 82), (50, 92)), 4)
    return union(bands, stones, tail)


def malediction() -> QPainterPath:
    """A poppet, pins driven into it."""
    head = circle(50, 24, 12)
    body = union(
        rrect(36, 34, 28, 34, 6),
        bar(38, 40, 18, 56, 8),
        bar(62, 40, 82, 56, 8),
        bar(44, 64, 38, 90, 9),
        bar(56, 64, 62, 90, 9),
    )
    stitches = union_of(rect(48, 38 + 6 * i, 4, 2.4) for i in range(5))
    pins = union(
        bar(16, 20, 44, 48, 2.2),
        circle(16, 20, 4),
        bar(86, 30, 58, 54, 2.2),
        circle(86, 30, 4),
        bar(84, 80, 58, 60, 2.2),
        circle(84, 80, 4),
    )
    return union(over(pins, union(head, body).subtracted(stitches)))


def phantasm() -> QPainterPath:
    """A castle in the air, and its image hanging upside down beneath:
    the mirage that deceives."""

    def castle():
        walls = rect(26, 30, 48, 16)
        towers = union(rect(22, 18, 12, 28), rect(66, 18, 12, 28), rect(43, 12, 14, 34))
        merlons = union_of(
            rect(x, y, 3.2, 4)
            for x, y in (
                (22, 14),
                (27.4, 14),
                (30.8, 14),
                (66, 14),
                (70.4, 14),
                (74.8, 14),
                (43, 8),
                (48.4, 8),
                (53.8, 8),
            )
        )
        gate = union(rect(46, 36, 8, 10), circle(50, 36, 4))
        return union(walls, towers, merlons).subtracted(gate)

    top = castle()
    image = QTransform().translate(0, 100).scale(1, -1).map(top)
    image = image.subtracted(union_of(rect(0, y, 100, 1.8) for y in range(56, 92, 5)))
    line = rect(10, 48, 80, 3)
    return union(top, line, image)


def psychomachia() -> QPainterPath:
    """A heart being torn in two, the tear begun at its top."""
    h = heart(50, 52, 1.0)
    tear = poly(
        (50, 20), (46, 30), (53, 38), (47, 46), (52, 54), (50, 60),
        (51, 60), (55, 54), (50, 46), (56, 38), (49, 30), (54, 20),
    )  # fmt: skip
    left = h.subtracted(tear).intersected(rect(0, 0, 51, 100))
    right = h.subtracted(tear).subtracted(rect(0, 0, 51, 100))
    whole = h.intersected(rect(0, 60, 100, 40))
    left = rotate(left.subtracted(rect(0, 60, 100, 40)), -8, 50, 62)
    right = rotate(right.subtracted(rect(0, 60, 100, 40)), 8, 50, 62)
    return union(left, right, whole)


def summoning() -> QPainterPath:
    """The triangle of art where the spirit is called, above the circle the
    summoner stands in: a ring of names round the square at its heart."""
    tri = poly((50, 8), (78, 46), (22, 46)).subtracted(
        poly((50, 18), (70, 42), (30, 42))
    )
    inner = circle(50, 33, 6)
    names = union_of(
        circle(*polar_point(50, 74, 18.5, a), 1.8) for a in range(0, 360, 20)
    )
    circ = union(ring(50, 74, 23, 3.4), ring(50, 74, 14, 2), names)
    square = rect(45, 69, 10, 10)
    return union(tri, inner, circ, square)


def ablating() -> QPainterPath:
    """A spirit's flame flensed: a hooked blade paring a strip from it."""
    blaze = union(
        ellipse(18, 60, 44, 30),
        tongue([(26, 70), (12, 56), (24, 40), (14, 26)], 8),
        tongue([(40, 64), (32, 46), (46, 30), (38, 8)], 9),
        tongue([(50, 70), (60, 54), (52, 40), (58, 26)], 6),
    )
    strip = tongue([(58, 74), (72, 66), (80, 50), (72, 38)], 4.4)
    blade = QPainterPath()
    blade.moveTo(58, 82)
    blade.cubicTo(70, 74, 86, 76, 92, 64)
    blade.cubicTo(92, 80, 76, 88, 60, 88)
    blade.closeSubpath()
    grip = bar(60, 85, 44, 94, 6)
    return union(over(union(blade, grip), union(blaze, strip), 2))


def binding() -> QPainterPath:
    """A stoppered bottle, Solomon's seal on its stopper, a spirit coiled
    within it."""
    glass = union(circle(50, 64, 26), rect(42, 22, 16, 30))
    hollow = union(circle(50, 64, 21), rect(46, 26, 8, 30))
    stopper = rrect(38, 10, 24, 14, 3)
    seal = star(6, 7, 4, 50, 17)
    pts = [(50 + 9 * math.sin(i * 0.55), 78 - i * 0.9) for i in range(30)]
    spirit = stroke(open_path(*pts), 3.2)
    return union(
        glass.subtracted(hollow), stopper.subtracted(seal), spirit, circle(*pts[-1], 3)
    )


def commanding() -> QPainterPath:
    """A sceptre thrust through a crown: rule over the spirits."""
    sceptre = union(bar(14, 90, 70, 20, 5), circle(72, 17, 6), star(4, 5, 1.6, 77, 10))
    band = rrect(26, 52, 44, 10, 2)
    points = poly((26, 52), (26, 36), (36, 46), (48, 30), (60, 46), (70, 36), (70, 52))
    jewels = union(circle(36, 57, 2.4), circle(48, 57, 2.4), circle(60, 57, 2.4))
    crown = union(
        band.subtracted(jewels),
        points,
        circle(26, 34, 3),
        circle(48, 28, 3),
        circle(70, 34, 3),
    )
    behind = sceptre.subtracted(stroke(crown, 4.4).united(crown))
    front = sceptre.intersected(rect(0, 62, 100, 40)).subtracted(crown)
    return union(
        crown.subtracted(sceptre.intersected(rect(0, 0, 100, 52))),
        behind,
        front,
        sceptre.intersected(rect(0, 0, 100, 52)).intersected(points),
    )


def corruption() -> QPainterPath:
    """An apple with a bite taken from it, a worm crawling out of the
    bite."""
    apple = union(circle(38, 58, 24), circle(62, 58, 24)).intersected(
        circle(50, 64, 30)
    )
    dent = circle(50, 34, 6)
    bite = union(circle(80, 56, 9), circle(78, 68, 9), circle(82, 44, 7))
    stalk = stroke(curve((50, 38), (50, 26), (54, 16)), 3.4)
    leaf = rotate(vesica(66, 22, 22, 9), -20, 66, 22).subtracted(
        bar(58, 25, 74, 19, 1.4)
    )
    worm_line = [(74, 58), (84, 52), (90, 40), (84, 28)]
    worm = union_of(circle(*bez(worm_line, t / 30), 3.6) for t in range(31))
    segments = union_of(
        circle(*bez(worm_line, t / 6), 4.4).subtracted(
            circle(*bez(worm_line, t / 6), 3.4)
        )
        for t in range(1, 6)
    )
    head = circle(84, 28, 4.6)
    return union(
        apple.subtracted(union(dent, bite)),
        stalk,
        leaf,
        worm.subtracted(segments),
        head,
    )


def chthonic_magic() -> QPainterPath:
    """A torch turned upside down, its flame toward the underworld, as the
    gods below were shown."""
    flame_ = QPainterPath()
    flame_.moveTo(30, 42)
    flame_.cubicTo(18, 28, 30, 14, 44, 10)
    flame_.cubicTo(52, 8, 60, 6, 66, 0)
    flame_.cubicTo(64, 10, 80, 20, 70, 36)
    flame_.cubicTo(70, 38, 70, 40, 70, 42)
    flame_.closeSubpath()
    licks = union(
        stroke(curve((38, 40), (32, 26), (52, 14)), 3),
        stroke(curve((50, 40), (48, 28), (64, 16)), 3),
    )
    rim = rrect(24, 42, 52, 7, 2)
    cup = poly((27, 49), (73, 49), (64, 59), (36, 59))
    handle = poly((38, 59), (62, 59), (55, 92), (45, 92))
    knob = rrect(42, 92, 16, 6, 2)
    torch = union(flame_.subtracted(licks), rim, cup, handle, knob)
    return rotate(torch, 180, 50, 50)


def diablerie() -> QPainterPath:
    """The summoner's circle: a pentagram turned point down, its lines
    interlaced, in a double ring crowned with a goat's horns."""
    pts = [polar_point(50, 56, 28, 90 + 144 * i) for i in range(6)]
    pentagram = weave([open_path(*pts)], 3.4, 1.8)
    rings = union(ring(50, 56, 36, 3.4), ring(50, 56, 29.5, 2))
    horns = union(
        poly((40, 22), (46, 21), (36, 8), (24, 4), (33, 10)),
        poly((60, 22), (54, 21), (64, 8), (76, 4), (67, 10)),
    )
    return union(pentagram, rings, horns)


INFERNAL_MARKS: dict[str, Charge] = {
    "Debauchery": debauchery,
    "Incantation": incantation,
    "Consumption": consumption,
    "Effusion": effusion,
    "Malediction": malediction,
    "Phantasm": phantasm,
    "Psychomachia": psychomachia,
    "Summoning": summoning,
    "Ablating": ablating,
    "Binding": binding,
    "Commanding": commanding,
    "Corruption": corruption,
    "Chthonic Magic": chthonic_magic,
    "Diablerie": diablerie,
}
