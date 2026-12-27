"""Charges for Rival Magic: Amazons, Augustans and Virgilians."""

from __future__ import annotations

import math

from PySide6.QtGui import QPainterPath, QTransform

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
)
from . import Charge
from .helpers import open_path, polar_point


def alala() -> QPainterPath:
    """A gate thrown open, light pouring through: the Vowel that opens."""
    left = poly((14, 20), (36, 28), (36, 88), (14, 94))
    right = poly((86, 20), (64, 28), (64, 88), (86, 94))
    studs = union_of(circle(x, y, 2.4) for x in (22, 78) for y in (40, 58, 76))
    light = union_of(
        poly((50, 30), (46, 92), (54, 92))
        if a == 0
        else rotate(poly((49, 30), (51, 30), (50, 92)), a, 50, 30)
        for a in (-14, 0, 14)
    )
    lintel = rect(10, 10, 80, 6)
    return union(union(left, right).subtracted(studs), light, lintel)


def maat() -> QPainterPath:
    """The feather of Ma'at, by which all things are measured."""
    spine = stroke(curve((50, 94), (52, 50), (50, 8)), 3)
    vane = rotate(vesica(51, 46, 76, 34), 90, 51, 46)
    barbs = union_of(
        union(bar(51, y, 32, y - 10, 1.6), bar(51, y, 70, y - 10, 1.6))
        for y in range(22, 84, 9)
    )
    return union(vane.subtracted(barbs).subtracted(rect(49, 0, 4, 100)), spine)


def papaios() -> QPainterPath:
    """A gate shut and barred: the Vowel that closes, ends and heals."""
    leaves = union(rect(16, 18, 33, 74), rect(51, 18, 33, 74))
    planks = union_of(rect(x, 22, 1.6, 66) for x in (27, 38, 62, 73))
    bar_ = rrect(8, 48, 84, 9, 2)
    brackets = union(rect(20, 44, 6, 17), rect(74, 44, 6, 17))
    lintel = rect(10, 10, 80, 6)
    return union(over(union(bar_, brackets), leaves.subtracted(planks), 2), lintel)


def api() -> QPainterPath:
    """The sun over the earth: day and ground."""
    hill = circle(50, 120, 60).intersected(rect(0, 60, 100, 40))
    sun = circle(50, 44, 14)
    rays = union_of(
        bar(*polar_point(50, 44, 18, a), *polar_point(50, 44, 28, a), 3.4)
        for a in range(-180, 1, 30)
    )
    strata = union_of(stroke(curve((14, y), (50, y - 8), (86, y)), 2) for y in (80, 90))
    return union(hill.subtracted(strata), sun, rays)


def kardia() -> QPainterPath:
    """A heart quartered for the four humours."""
    h = heart(50, 54, 1.05)
    cross = union(rect(48.5, 0, 3, 100), rect(0, 48.5, 100, 3))
    dots = union(
        circle(36, 38, 3.6),
        circle(64, 38, 3.6),
        circle(38, 62, 3.6),
        circle(62, 62, 3.6),
    )
    return h.subtracted(union(cross, dots))


def nux() -> QPainterPath:
    """Night over the clouds: the crescent, the stars and the wind."""
    moon = circle(40, 34, 22).subtracted(circle(50, 28, 19))
    cloud = union(
        circle(36, 74, 12),
        circle(54, 68, 15),
        circle(70, 76, 11),
        rrect(24, 72, 56, 14, 7),
    )
    stars = union(
        star(4, 6, 1.6, 72, 22), star(4, 5, 1.4, 84, 40), star(4, 4, 1.2, 64, 44)
    )
    return union(moon, cloud, stars)


def soma() -> QPainterPath:
    """A figure standing, arms open: the body of man."""
    head = circle(50, 18, 10)
    body = union(
        bar(50, 30, 50, 60, 12),
        bar(46, 34, 18, 52, 7),
        bar(54, 34, 82, 52, 7),
        bar(46, 58, 34, 92, 8),
        bar(54, 58, 66, 92, 8),
    )
    return union(head, body)


def zoi() -> QPainterPath:
    """Breath rising in three curls: spirit."""
    curls = union_of(
        stroke(curve((x, 92), (x - 10, 70), (x, 54), (x + 12, 38), (x, 24)), 4)
        for x in (32, 50, 68)
    )
    tips = union(circle(32, 22, 5), circle(50, 22, 5), circle(68, 22, 5))
    return union(curls, tips)


def _pelta() -> QPainterPath:
    """The Amazon's crescent shield: a half-moon with a peak between its
    two horns."""
    body = circle(50, 46, 40).intersected(rect(0, 26, 100, 74))
    bites = union(circle(30, 26, 18), circle(70, 26, 18))
    return (
        body.subtracted(bites).subtracted(ring(50, 60, 14, 3)).united(circle(50, 60, 4))
    )


def amazonian_chant() -> QPainterPath:
    """A pelta, the song rising from it in waves."""
    shield = _scaled_pelta(0.8, 50, 66)
    waves = union_of(
        ring(50, 40, r, 3).intersected(poly((50, 40), (14, 0), (86, 0)))
        for r in (14, 24, 34)
    )
    return union(shield, waves)


def _scaled_pelta(k: float, cx: float, cy: float) -> QPainterPath:
    return QTransform().translate(cx, cy).scale(k, k).translate(-50, -50).map(_pelta())


def amazonian_spellcraft() -> QPainterPath:
    """A temple front: its pediment, columns and steps."""
    roof = poly((10, 34), (50, 10), (90, 34))
    tympanum = poly((22, 30), (50, 16), (78, 30))
    frieze = rect(14, 36, 72, 7)
    cols = union_of(rect(19 + 14.5 * i, 46, 6, 36) for i in range(5))
    steps = union(rect(12, 84, 76, 5), rect(8, 90, 84, 5))
    return union(roof.subtracted(tympanum), frieze, cols, steps, circle(50, 25, 3))


def amazonian_cult_lore() -> QPainterPath:
    """A diadem crowned with the crescent of the huntress goddess."""
    band = (
        circle(50, 120, 74)
        .subtracted(circle(50, 120, 64))
        .intersected(rect(0, 0, 100, 100))
    )
    moon = circle(50, 34, 22).subtracted(circle(50, 22, 20))
    jewels = union(circle(30, 54, 4), circle(50, 48, 5), circle(70, 54, 4))
    return union(band.intersected(rect(10, 40, 80, 60)), moon, jewels)


def amazonia_lore() -> QPainterPath:
    """An Amazon's pelta and her bow laid across it."""
    bow = union(
        stroke(curve((20, 14), (68, 30), (86, 80)), 4), bar(20, 14, 86, 80, 1.6)
    )
    return union(_scaled_pelta(0.9, 46, 56), bow)


def _wreath(sign: QPainterPath) -> QPainterPath:
    """A laurel wreath round the school's sign, as a Roman watch-post's
    standard bore it."""
    leaves: list[QPainterPath] = []
    for side in (-1, 1):
        for i in range(7):
            a = 100 + i * 22
            x, y = polar_point(50, 52, 38, a if side < 0 else 180 - a)
            leaves.append(
                rotate(vesica(x, y, 14, 6), (a + 90) if side < 0 else (90 - a), x, y)
            )
    ribbon = poly((44, 88), (56, 88), (60, 96), (50, 92), (40, 96))
    return union(union_of(leaves), ribbon, sign)


def school_of_boreas() -> QPainterPath:
    """The north wind, its gusts blowing within the wreath."""
    gusts = union(
        stroke(curve((26, 40), (56, 34), (64, 42), (66, 50), (54, 50)), 4),
        stroke(curve((22, 54), (60, 54), (72, 62), (74, 70), (62, 70)), 4),
        stroke(curve((30, 66), (44, 66), (50, 72)), 3),
    )
    return _wreath(gusts)


def school_of_the_naiads() -> QPainterPath:
    """A drop over the waves, within the wreath."""
    drop = union(circle(50, 44, 10), poly((41, 40), (50, 22), (59, 40)))
    waves = union_of(
        stroke(
            open_path(*((30 + 2 * i, y + 3 * math.sin(i * 0.7)) for i in range(21))),
            3.4,
        )
        for y in (62, 72)
    )
    return _wreath(union(drop, waves))


def school_of_prometheus() -> QPainterPath:
    """The fennel stalk in which Prometheus carried fire, within the
    wreath."""
    stalk = bar(36, 78, 56, 48, 6)
    knots = union(bar(38, 70, 44, 74, 1.8), bar(45, 60, 51, 64, 1.8))
    fire = rotate(flame(57, 50, 28, 36), 30, 57, 50)
    return _wreath(union(stalk.subtracted(knots), fire))


def school_of_the_stones() -> QPainterPath:
    """An arch and its keystone, within the wreath."""
    arch = ring(50, 62, 22, 9).intersected(rect(0, 30, 100, 32))
    key = poly((44, 30), (56, 30), (54, 42), (46, 42))
    piers = union(rect(28, 62, 9, 18), rect(63, 62, 9, 18))
    joints = union_of(
        rotate(rect(49.4, 30, 1.2, 14), a, 50, 62) for a in (-60, -30, 30, 60)
    )
    return _wreath(
        union(
            arch.subtracted(joints).subtracted(key.translated(0, 0)).united(key), piers
        )
    )


def school_of_the_sylvan_dryads() -> QPainterPath:
    """An oak leaf and its acorn, within the wreath."""
    leaf = union(
        rotate(vesica(48, 46, 44, 20), 90, 48, 46),
        *(circle(48 + s * 9, 34 + 10 * i, 5) for s in (-1, 1) for i in range(3)),
    )
    vein = rect(47, 26, 2, 40)
    acorn = union(
        ellipse(58, 60, 12, 16), circle(64, 60, 6.5).intersected(rect(0, 50, 100, 10))
    )
    return _wreath(union(leaf.subtracted(vein), acorn))


def school_of_the_vigilant_bees() -> QPainterPath:
    """A bee, within the wreath."""
    body = ellipse(42, 36, 16, 40)
    stripes = union_of(rect(40, 50 + 7 * i, 20, 2.6) for i in range(3))
    head = circle(50, 32, 7)
    wings = union(
        rotate(vesica(36, 46, 22, 10), -30, 36, 46),
        rotate(vesica(64, 46, 22, 10), 30, 64, 46),
    )
    return _wreath(union(body.subtracted(stripes), head, wings))


def animo() -> QPainterPath:
    """A bronze bird on its stand, the key that wakes it in its back."""
    body = union(ellipse(28, 34, 44, 26), poly((70, 44), (86, 34), (84, 46)))
    head = circle(32, 34, 11)
    beak = poly((22, 32), (8, 36), (22, 40))
    wing = vesica(52, 40, 30, 12)
    eye = circle(30, 31, 2.4)
    stand = union(rect(46, 60, 6, 22), rrect(34, 82, 30, 6, 2))
    key = union(rect(56, 16, 3, 18), ring(57.5, 12, 5, 2.6))
    return union(
        union(body, head, beak).subtracted(
            union(eye, wing.subtracted(vesica(52, 40, 24, 6)))
        ),
        stand,
        key,
    )


def virgilian_theory() -> QPainterPath:
    """Virgil's egg in its iron cage, on which Naples was made to stand."""
    egg = ellipse(38, 40, 24, 32)
    bars = union_of(rect(26 + 12 * i, 30, 3, 56) for i in range(5)).subtracted(
        ellipse(36, 38, 28, 36)
    )
    hoops = union(rect(22, 28, 56, 4), rect(22, 84, 56, 4))
    dome = ring(50, 30, 28, 4).intersected(rect(0, 0, 100, 30))
    chain = union(ring(50, 6, 3, 1.6), rect(49, 0, 2, 3))
    return union(egg, bars, hoops, dome, rect(48, 0, 4, 4), chain)


def virgilian_rite() -> QPainterPath:
    """Virgil's bronze fly, that drove the flies from Naples."""
    body = ellipse(44, 34, 12, 44)
    stripes = union_of(rect(44, 50 + 7 * i, 12, 2.4) for i in range(3))
    head = circle(50, 30, 8)
    eyes = union(circle(45, 27, 3.6), circle(55, 27, 3.6))
    wings = union(
        rotate(vesica(30, 50, 34, 14), -20, 30, 50),
        rotate(vesica(70, 50, 34, 14), 20, 70, 50),
    )
    veins = union(
        rotate(rect(16, 49, 28, 1.4), -20, 30, 50),
        rotate(rect(56, 49, 28, 1.4), 20, 70, 50),
    )
    legs = union(
        bar(46, 46, 30, 30, 2),
        bar(54, 46, 70, 30, 2),
        bar(46, 60, 30, 78, 2),
        bar(54, 60, 70, 78, 2),
    )
    return union(
        legs,
        wings.subtracted(veins),
        body.subtracted(stripes),
        head.subtracted(eyes),
        eyes,
    )


def sortes_virgilianae() -> QPainterPath:
    """Virgil opened at random, a pin pricking the line that answers and a
    laurel sprig laid in the gutter."""
    left = poly((10, 30), (48, 36), (48, 88), (10, 82))
    right = poly((90, 30), (52, 36), (52, 88), (90, 82))
    text = union_of(rect(x, y, 30, 2.6) for x in (14, 56) for y in (46, 54, 62, 70, 78))
    pages = union(left, right).subtracted(text)
    pin = union(bar(82, 10, 68, 63, 2.6), circle(83, 8, 5))
    sprig = stroke(curve((50, 34), (49, 22), (44, 10)), 2.4)
    leaves = union(
        *(
            rotate(vesica(x, y, 12, 5), r, x, y)
            for x, y, r in (
                (43, 26, -50),
                (57, 22, -130),
                (40, 15, -60),
                (53, 12, -120),
            )
        )
    )
    return union(over(pin, pages), sprig, leaves)


RIVAL_CLASSICAL_MARKS: dict[str, Charge] = {
    "Alala": alala,
    "Ma'at": maat,
    "Papaios": papaios,
    "Api": api,
    "Kardia": kardia,
    "Nux": nux,
    "Soma": soma,
    "Zoi": zoi,
    "Amazonian Chant": amazonian_chant,
    "Amazonian Spellcraft": amazonian_spellcraft,
    "Amazonian Cult Lore": amazonian_cult_lore,
    "Amazonia Lore": amazonia_lore,
    "School of Boreas": school_of_boreas,
    "School of the Naiads": school_of_the_naiads,
    "School of Prometheus": school_of_prometheus,
    "School of the Stones": school_of_the_stones,
    "School of the Sylvan Dryads": school_of_the_sylvan_dryads,
    "School of the Vigilant Bees": school_of_the_vigilant_bees,
    "Animo": animo,
    "Virgilian Theory": virgilian_theory,
    "Virgilian Rite": virgilian_rite,
    "Sortes Virgilianae": sortes_virgilianae,
}
