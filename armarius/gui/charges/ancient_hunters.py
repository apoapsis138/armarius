"""Charges for Ancient Magic, the Hunters' Arts and Divination."""

from __future__ import annotations

import math

from PySide6.QtGui import QPainterPath

from ..mark_shapes import (
    bar,
    circle,
    curve,
    ellipse,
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
)
from . import Charge
from .helpers import open_path, polar_point


def canaanite_necromancy() -> QPainterPath:
    """A pinched saucer lamp burning before the door of a rock tomb."""
    rock = rrect(22, 8, 56, 46, 6)
    door = union(rect(40, 24, 20, 30), circle(50, 24, 10))
    lamp = union(ellipse(10, 66, 60, 22), poly((62, 70), (88, 76), (62, 84)))
    well = ellipse(18, 70, 42, 10)
    fire = flame(84, 74, 12, 26)
    return union(rock.subtracted(door), lamp.subtracted(well), fire)


def defixio_lore() -> QPainterPath:
    """A lead tablet rolled up and nailed through."""
    roll = rrect(14, 38, 72, 26, 6)
    edge = ellipse(78, 38, 12, 26).subtracted(ellipse(81, 44, 6, 14))
    lines = union_of(rect(20, y, 52, 2) for y in (44, 50, 56))
    nail = union(
        rect(47, 10, 6, 76), poly((47, 86), (53, 86), (50, 94)), rrect(40, 8, 20, 6, 2)
    )
    return over(nail, union(roll.subtracted(lines), edge), 2)


def _hymn(sign: QPainterPath) -> QPainterPath:
    """A ring of the seven vowels round the hymn's sign."""
    vowels = union_of(
        circle(*polar_point(50, 50, 40, -90 + i * 360 / 7), 4.2) for i in range(7)
    )
    return union(ring(50, 50, 34, 3), vowels, sign)


def hymn_azai() -> QPainterPath:
    """Beautiful Light: the sun in the ring of the seven vowels."""
    sun = union(
        circle(50, 50, 10),
        union_of(
            poly(
                polar_point(50, 50, 12, a - 10),
                polar_point(50, 50, 12, a + 10),
                polar_point(50, 50, 24, a),
            )
            for a in range(0, 360, 30)
        ),
    )
    return _hymn(sun)


def hymn_eloure() -> QPainterPath:
    """Fire Delighter: the moon over the waters, in the ring of the
    seven vowels."""
    moon = circle(46, 40, 12).subtracted(circle(52, 36, 10))
    waves = union_of(
        stroke(
            open_path(*((30 + 2 * i, y + 2.6 * math.sin(i * 0.8)) for i in range(21))),
            3,
        )
        for y in (60, 69)
    )
    return _hymn(union(moon, waves))


def hymn_iao() -> QPainterPath:
    """Fire Feeler: the winds and sweet airs, in the ring of the seven
    vowels."""
    curls = union(
        stroke(curve((26, 44), (58, 38), (64, 46), (66, 54), (54, 54)), 3.4),
        stroke(curve((30, 60), (62, 58), (70, 66)), 3),
    )
    return _hymn(curls)


def hymn_oai() -> QPainterPath:
    """Light Breather: a tongue of flame, for quick thought and eloquence,
    in the ring of the seven vowels."""
    return _hymn(union(flame(50, 72, 22, 42), rect(42, 72, 16, 3)))


def hymn_pentiterouni() -> QPainterPath:
    """Firewalker: the mountain, in the ring of the seven vowels."""
    hill = poly((22, 70), (42, 34), (52, 48), (60, 40), (78, 70))
    snow = poly((42, 34), (36, 46), (42, 44), (46, 48), (48, 42))
    return _hymn(hill.subtracted(snow))


def hymn_psyrinpheu() -> QPainterPath:
    """Fire Breather: the spear of war, in the ring of the seven vowels."""
    spear = union(
        rect(48, 38, 4, 40), poly((44, 40), (50, 18), (56, 40)), rect(43, 40, 14, 3)
    )
    return _hymn(union(spear, flame(36, 60, 12, 22), flame(64, 60, 12, 22)))


def hymn_semesilam() -> QPainterPath:
    """Encloser, Lightmaker: Apollo's lyre, in the ring of the seven
    vowels."""
    arms = union(
        stroke(curve((40, 70), (22, 50), (32, 24)), 4.4),
        stroke(curve((60, 70), (78, 50), (68, 24)), 4.4),
    )
    yoke = rect(28, 30, 44, 4)
    sound = ellipse(36, 62, 28, 14)
    strings = union_of(rect(x, 34, 1.4, 30) for x in (43, 48, 53, 58))
    return _hymn(union(arms, yoke, sound, strings))


def fertility_lore() -> QPainterPath:
    """An ear of barley crossed with a poppy head."""
    ear = union_of(
        rotate(
            vesica(38 + s * 5, 22 + 9 * i, 12, 6), s * 30 + 90, 38 + s * 5, 22 + 9 * i
        )
        for i in range(5)
        for s in (-1, 1)
    )
    stalk = bar(38, 20, 54, 94, 3)
    awns = union_of(
        bar(38 + s * 5, 18 + 9 * i, 38 + s * 12, 8 + 9 * i, 1.2)
        for i in range(2)
        for s in (-1, 1)
    )
    poppy = union(ellipse(58, 22, 22, 22), rect(62, 16, 14, 6), bar(69, 44, 56, 94, 3))
    crown = union_of(rect(61 + 4 * i, 14, 2, 6) for i in range(4))
    return union(ear, stalk, awns, poppy.subtracted(crown).united(rect(61, 18, 16, 3)))


def scry() -> QPainterPath:
    """An arrow with an eye at its notch, that finds its quarry."""
    shaft = bar(20, 80, 76, 24, 3.4)
    head = poly((84, 16), (70, 24), (76, 30))
    fletch = union(
        poly((20, 80), (14, 72), (22, 66), (30, 70)),
        poly((20, 80), (28, 86), (34, 78), (30, 70)),
    )
    eye = (
        vesica(32, 34, 34, 18)
        .subtracted(vesica(32, 34, 26, 10))
        .united(circle(32, 34, 4.4))
    )
    return union(shaft, head, fletch, eye)


def ban() -> QPainterPath:
    """A ring of hawthorn stakes driven round the quarry."""
    stakes: list[tuple[float, QPainterPath]] = []
    for i in range(10):
        a = math.radians(-90 + i * 36)
        x, y = 50 + 34 * math.cos(a), 62 + 16 * math.sin(a)
        h = 30
        stakes.append(
            (
                y,
                poly(
                    (x - 4, y),
                    (x - 4, y - h),
                    (x, y - h - 7),
                    (x + 4, y - h),
                    (x + 4, y),
                ),
            )
        )
    ring_ = ellipse(14, 46, 72, 32).subtracted(ellipse(20, 50, 60, 24))
    shape = ring_
    for _, s in sorted(stakes, key=lambda t: t[0]):
        shape = over(s, shape, 1.4)
    return union(shape, circle(50, 62, 4))


def slay() -> QPainterPath:
    """A hunting knife, its blade fresh charged."""
    blade = poly((24, 76), (70, 20), (80, 14), (76, 26), (32, 84))
    fuller = bar(32, 72, 70, 26, 1.8)
    guard = bar(16, 70, 34, 88, 6)
    grip = bar(22, 82, 10, 94, 7)
    return union(blade.subtracted(fuller), guard, grip)


def foe() -> QPainterPath:
    """The quarry marked: a target's rings, an arrow in its heart."""
    target = union(ring(44, 56, 34, 5), ring(44, 56, 20, 5), circle(44, 56, 7))
    arrow = union(
        bar(44, 56, 88, 12, 3),
        poly((82, 8), (92, 6), (90, 16)),
        bar(86, 12, 80, 4, 2),
        bar(88, 14, 96, 20, 2),
    )
    return over(arrow, target, 2)


def divination() -> QPainterPath:
    """The diviner's eye, open in the ring of the heavens, the seven
    planets about it."""
    sky = ring(50, 50, 40, 3.5)
    eye = (
        vesica(50, 50, 44, 24)
        .subtracted(vesica(50, 50, 36, 16))
        .united(circle(50, 50, 6))
    )
    planets = union_of(
        star(5, 5, 2, *polar_point(50, 50, 40, -90 + i * 360 / 7)) for i in range(7)
    )
    gaps = union_of(
        circle(*polar_point(50, 50, 40, -90 + i * 360 / 7), 7) for i in range(7)
    )
    return union(sky.subtracted(gaps), eye, planets)


ANCIENT_HUNTERS_MARKS: dict[str, Charge] = {
    "Canaanite Necromancy": canaanite_necromancy,
    "Defixio Lore": defixio_lore,
    "Hymn Azai": hymn_azai,
    "Hymn Eloure": hymn_eloure,
    "Hymn Iaó": hymn_iao,
    "Hymn Óai": hymn_oai,
    "Hymn Pentiterouni": hymn_pentiterouni,
    "Hymn Psyrinpheu": hymn_psyrinpheu,
    "Hymn Semesilam": hymn_semesilam,
    "Fertility Lore": fertility_lore,
    "Scry": scry,
    "Ban": ban,
    "Slay": slay,
    "Foe": foe,
    "Divination": divination,
}
