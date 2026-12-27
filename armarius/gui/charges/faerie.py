"""Charges for faerie rites and the Ars Fabulosa."""

from __future__ import annotations

import math

from PySide6.QtGui import QPainterPath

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
from .helpers import open_circle_path, open_path, polar_point


def enchantment() -> QPainterPath:
    """A player's mask, the rite hidden in the performance, its ribbons
    trailing."""
    face = ellipse(24, 22, 52, 60)
    eyes = union(
        rotate(vesica(38, 44, 14, 6), -10, 38, 44),
        rotate(vesica(62, 44, 14, 6), 10, 62, 44),
    )
    mouth = (
        circle(50, 66, 12)
        .subtracted(circle(50, 60, 12))
        .intersected(rect(30, 62, 40, 20))
    )
    brow = stroke(curve((32, 34), (38, 30), (46, 34)), 2.4).united(
        stroke(curve((54, 34), (62, 30), (68, 34)), 2.4)
    )
    mask = face.subtracted(union(eyes, mouth, brow))
    ribbons = union(
        stroke(curve((24, 48), (12, 60), (18, 76), (24, 90), (12, 96)), 3),
        stroke(curve((76, 48), (88, 60), (82, 76), (76, 90), (88, 96)), 3),
    )
    return union(mask, ribbons)


def empathy() -> QPainterPath:
    """An eye closed in trance, a spiral turning below it."""
    lid = stroke(curve((14, 30), (50, 56), (86, 30)), 5)

    def under(x: float):
        return 30 + 26 * (1 - ((x - 50) / 36) ** 2) * 0.5 + 2

    lashes = union_of(
        bar(x, under(x), x + (x - 50) * 0.2, under(x) + 10, 3.2)
        for x in (28, 39, 50, 61, 72)
    )
    spiral = _spiral(50, 76, 16)
    return union(lid, lashes, spiral)


def _spiral(cx: float, cy: float, r: float) -> QPainterPath:
    """A spiral of 1.3 turns winding out from its centre."""
    pts: list[tuple[float, float]] = []
    for i in range(80):
        t = i / 79 * 2.6 * 2 * math.pi
        rr = 3 + (r - 3) * i / 79
        pts.append((cx + rr * math.cos(t), cy + rr * math.sin(t)))
    return stroke(open_path(*pts), 3.6)


def beguile() -> QPainterPath:
    """A puppeteer's cross, its strings drawn down to a heart."""
    cross = union(rrect(16, 12, 68, 7, 3), rrect(46, 4, 8, 30, 3))
    strings = union(
        bar(22, 18, 38, 62, 1.6), bar(78, 18, 62, 62, 1.6), bar(50, 32, 50, 56, 1.6)
    )
    h = heart(50, 72, 0.9)
    return union(cross, strings, h)


def conjure() -> QPainterPath:
    """A butterfly of glamour rising from the mist the rite conjures it
    out of."""
    wings = union(
        rotate(vesica(32, 34, 34, 22), -35, 32, 34),
        rotate(vesica(68, 34, 34, 22), 35, 68, 34),
        rotate(vesica(36, 60, 22, 14), 30, 36, 60),
        rotate(vesica(64, 60, 22, 14), -30, 64, 60),
    )
    body = rrect(47, 26, 6, 42, 3)
    feelers = union(
        stroke(curve((49, 27), (44, 14), (36, 10)), 2),
        stroke(curve((51, 27), (56, 14), (64, 10)), 2),
    )
    mist = union(
        stroke(curve((14, 82), (32, 76), (50, 82), (68, 88), (86, 82)), 3.4),
        stroke(curve((22, 92), (40, 86), (58, 92), (70, 96), (80, 92)), 3),
    )
    return union(wings.subtracted(rect(45, 20, 10, 56)), body, feelers, mist)


def dream() -> QPainterPath:
    """The sleeping moon, an eye opening in it on what is to come."""
    moon = circle(46, 50, 36).subtracted(circle(62, 42, 30))
    eye = (
        vesica(34, 56, 20, 10)
        .subtracted(circle(34, 56, 3.4))
        .united(circle(34, 56, 1.6))
    )
    stars = union(
        star(4, 8, 2, 76, 72), star(4, 6, 1.6, 84, 50), star(4, 5, 1.4, 66, 86)
    )
    return union(moon.subtracted(vesica(34, 56, 24, 13)), eye, stars)


def grant() -> QPainterPath:
    """A faerie's gift: a ring, its stone shining."""
    band = ring(50, 62, 26, 7)
    setting = poly((38, 38), (62, 38), (58, 30), (42, 30))
    stone = poly((42, 30), (58, 30), (50, 18))
    rays = union_of(
        bar(*polar_point(50, 24, 14, a), *polar_point(50, 24, 24, a), 3)
        for a in (-160, -125, -90, -55, -20)
    )
    return union(band, setting, stone.subtracted(bar(50, 20, 50, 30, 1.6)), rays)


def portage() -> QPainterPath:
    """A door in the hill opening on the faerie road, stars beyond it."""
    hill = circle(50, 120, 74).intersected(rect(0, 46, 100, 54))
    door = union(rect(36, 50, 28, 40), circle(50, 50, 14))
    stars = union(
        star(4, 6, 1.6, 50, 52), star(4, 4, 1.2, 44, 66), star(4, 4, 1.2, 57, 72)
    )
    path = poly((44, 90), (56, 90), (66, 100), (34, 100))
    lintel = ring(50, 50, 19, 3.4).intersected(rect(0, 26, 100, 24))
    return union(hill.subtracted(union(door, path)), stars, lintel)


def ware() -> QPainterPath:
    """A shield, a sprig of rowan across it against the fair folk."""
    shield = poly((18, 14), (82, 14), (82, 46), (50, 92), (18, 46))
    inner = poly((24, 20), (76, 20), (76, 45), (50, 84), (24, 45))
    sprig = stroke(curve((30, 74), (48, 52), (70, 26)), 3)
    leaves = union_of(
        rotate(vesica(x, y, 14, 5), r, x, y)
        for x, y, r in ((36, 58, -110), (46, 52, 20), (54, 40, -110), (62, 36, 20))
    )
    berries = union(circle(66, 22, 4), circle(72, 27, 4), circle(64, 30, 3.6))
    return union(shield.subtracted(inner), sprig, leaves, berries)


def weal() -> QPainterPath:
    """The golden apple of the Isles of the Blessed, its leaf and blossom."""
    apple = union(circle(38, 60, 26), circle(62, 60, 26)).intersected(
        circle(50, 66, 32)
    )
    dent = circle(50, 34, 7)
    stalk = stroke(curve((50, 38), (50, 26), (56, 16)), 3.4)
    leaf = rotate(vesica(68, 22, 22, 9), -20, 68, 22)
    vein = bar(60, 25, 76, 19, 1.4)
    shine = rotate(vesica(34, 54, 16, 6), -60, 34, 54)
    return union(apple.subtracted(union(dent, shine)), stalk, leaf.subtracted(vein))


def woe() -> QPainterPath:
    """A briar, its thorns drawing a drop of blood."""
    stem = stroke(curve((14, 88), (40, 60), (50, 50), (60, 40), (86, 12)), 4.5)
    thorns = union_of(
        rotate(poly((-5, 0), (5, 0), (0, -14)), r, 0, 0).translated(x, y)
        for x, y, r in ((26, 74, -45), (42, 58, 135), (58, 42, -45), (74, 26, 135))
    )
    drop = union(circle(64, 78, 8), poly((57, 75), (64, 60), (71, 75)))
    return union(stem, thorns, drop)


def faerie_summoning() -> QPainterPath:
    """The hunting horn that calls a faerie to the summoner, on its
    baldric."""
    pts = [(12 + 66 * t, 74 - 48 * t * t) for t in [i / 40 for i in range(41)]]
    horn = union_of(
        circle(x, y, 2.5 + 12 * (i / 40) ** 2.2) for i, (x, y) in enumerate(pts)
    )
    # cut square across the bell so it ends in an open mouth
    horn = horn.subtracted(rotate(rect(78, -34, 60, 120), -55, 78, 26))
    mouth = rotate(rect(70, 10, 3, 34), -55, 78, 26)
    grooves = union(bar(32, 62, 38, 76, 2.4), bar(52, 52, 60, 66, 2.4))
    strap = stroke(curve((28, 74), (50, 98), (64, 58)), 2.6)
    return union(
        horn.subtracted(union(grooves, mouth.intersected(horn))), strap.subtracted(horn)
    )


def bonding() -> QPainterPath:
    """Two rings interlaced, the bargainer bound to the faerie."""
    return union(
        weave([open_circle_path(38, 50, 22), open_circle_path(62, 50, 22)], 6, 2.2),
        circle(50, 50, 3),
    )


def captivating() -> QPainterPath:
    """A hand mirror, a stranger's eyes looking out of the glass."""
    frame = ring(50, 38, 28, 5)
    glass_eyes = union(vesica(40, 38, 14, 7), vesica(60, 38, 14, 7))
    pupils = union(circle(40, 38, 2.4), circle(60, 38, 2.4))
    handle = union(rrect(45, 64, 10, 30, 3), rect(40, 64, 20, 5))
    return union(frame, glass_eyes.subtracted(pupils), handle)


def dismissing() -> QPainterPath:
    """A seal broken in two, the bargain undone, its ribbons hanging."""
    seal = circle(50, 40, 26).subtracted(star(5, 12, 5, 50, 40))
    crack = [(50, 8), (46, 24), (54, 34), (46, 48), (54, 60), (50, 72)]
    left = poly(*crack, (0, 72), (0, 8))
    halves = union(
        seal.intersected(left).translated(-4, 2),
        seal.subtracted(left).translated(4, -2),
    )
    ribbons = union(
        poly((36, 64), (44, 66), (34, 96), (28, 90)),
        poly((64, 64), (56, 66), (66, 96), (72, 90)),
    )
    return union(over(halves, ribbons), halves)


def evocation() -> QPainterPath:
    """The silver branch whose bells call the fair folk, three bells
    hanging from it and a star where they answer."""
    branch = stroke(curve((10, 40), (40, 18), (88, 26)), 4.5)
    twigs = union(
        stroke(curve((30, 29), (30, 38), (30, 46)), 2.4),
        stroke(curve((52, 23), (52, 34), (52, 44)), 2.4),
        stroke(curve((74, 24), (74, 36), (74, 48)), 2.4),
        rotate(vesica(22, 30, 14, 6), -30, 22, 30),
        rotate(vesica(62, 18, 14, 6), 20, 62, 18),
        rotate(vesica(84, 18, 12, 5), -20, 84, 18),
    )

    def bell(x: float, y: float):
        body = poly((x - 3, y), (x + 3, y), (x + 7, y + 13), (x - 7, y + 13))
        return union(body, circle(x, y + 15, 2.4), circle(x, y, 3))

    bells = union(bell(30, 47), bell(52, 45), bell(74, 49))
    called = star(4, 14, 3.5, 50, 82, -90)
    return union(branch, twigs, bells, called)


FAERIE_MARKS: dict[str, Charge] = {
    "Enchantment": enchantment,
    "Empathy": empathy,
    "Beguile": beguile,
    "Conjure": conjure,
    "Dream": dream,
    "Grant": grant,
    "Portage": portage,
    "Ware": ware,
    "Weal": weal,
    "Woe": woe,
    "(Faerie) Summoning": faerie_summoning,
    "Bonding": bonding,
    "Captivating": captivating,
    "Dismissing": dismissing,
    "Evocation": evocation,
}
