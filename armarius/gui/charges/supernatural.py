"""Charges for Supernatural, Divine and storm-wizard Abilities."""

from __future__ import annotations

import math

from PySide6.QtGui import QPainterPath, QTransform

from ..mark_shapes import (
    bar,
    circle,
    curve,
    ellipse,
    eye,
    flame,
    heart,
    line,
    mirror,
    move,
    poly,
    rect,
    ring,
    rotate,
    rrect,
    scaled,
    star,
    stroke,
    union,
    union_of,
    vesica,
)
from . import Charge


def animal_ken() -> QPainterPath:
    """A stag's antlers."""
    main = stroke(curve((48, 80), (40, 50), (24, 18)), 5)
    tines = union(
        stroke(curve((38, 50), (24, 46), (18, 34)), 4),
        stroke(curve((32, 34), (38, 26), (40, 14)), 4),
    )
    antler = union(main, tines)
    skull = poly((42, 78), (58, 78), (54, 90), (46, 90))
    return union(antler, mirror(antler), skull)


def corpse_magic() -> QPainterPath:
    """A bone."""
    ends = union(
        circle(22, 72, 8), circle(28, 78, 8), circle(72, 22, 8), circle(78, 28, 8)
    )
    return union(bar(30, 70, 70, 30, 9), ends)


def crafters_healing() -> QPainterPath:
    """An anvil marked with a healer's cross."""
    anvil = QPainterPath()
    anvil.moveTo(12, 34)
    anvil.lineTo(80, 34)
    anvil.quadTo(90, 34, 90, 44)
    anvil.quadTo(76, 44, 70, 50)
    anvil.lineTo(66, 64)
    anvil.lineTo(78, 82)
    anvil.lineTo(22, 82)
    anvil.lineTo(34, 64)
    anvil.lineTo(30, 50)
    anvil.quadTo(18, 46, 12, 34)
    anvil.closeSubpath()
    return anvil.subtracted(union(rect(47, 42, 6, 18), rect(41, 48, 18, 6)))


def curse_throwing() -> QPainterPath:
    """A thunderbolt."""
    return poly((58, 8), (28, 52), (48, 52), (36, 92), (74, 40), (54, 40), (68, 8))


def dowsing() -> QPainterPath:
    """A forked dowsing rod."""
    return union(
        stroke(curve((50, 54), (36, 34), (20, 14)), 6),
        stroke(curve((50, 54), (64, 34), (80, 14)), 6),
        bar(50, 52, 50, 88, 6),
    )


def embitterment() -> QPainterPath:
    """A cracked heart."""
    crack = poly(
        (50, 34), (44, 46), (54, 54), (44, 66), (50, 82), (52, 82), (48, 66), (58, 54), (48, 46),
        (53, 34),
    )  # fmt: skip
    return heart().subtracted(crack)


def enchanting() -> QPainterPath:
    """A shepherd's pipe with a star of glamour."""
    pipe = rotate(
        union(rrect(46, 14, 8, 70, 3), poly((44, 84), (56, 84), (58, 92), (42, 92))), 35
    )
    holes = rotate(union_of(circle(50, 34 + 9 * i, 2) for i in range(5)), 35)
    return union(pipe.subtracted(holes), star(4, 14, 4, 26, 26))


def entrancement() -> QPainterPath:
    """A spiral."""
    points: list[tuple[float, float]] = []
    for i in range(160):
        t = i / 160 * 3.2 * 2 * math.pi
        r = 4 + 30 * i / 160
        points.append((50 + r * math.cos(t), 50 + r * math.sin(t)))
    return line(*points, w=6)


def faerie_magic() -> QPainterPath:
    """A faerie ring of toadstools."""
    stool = union(
        circle(50, 50, 10).intersected(rect(40, 40, 20, 10)), rect(47, 50, 6, 8)
    )
    stools = union_of(
        move(
            stool,
            32 * math.cos(math.radians(a)),
            30 * math.sin(math.radians(a)),
        )
        for a in range(0, 360, 45)
    )
    return union(stools, ring(50, 54, 30, 2), star(4, 9, 3))


def font_of_knowledge() -> QPainterPath:
    """A fountain basin with its springing jets."""
    basin = union(
        circle(50, 62, 30).intersected(rect(20, 62, 60, 14)), rect(16, 58, 68, 6)
    )
    stem = union(rect(46, 76, 8, 8), poly((34, 90), (40, 84), (60, 84), (66, 90)))
    jets = union(
        stroke(curve((50, 54), (50, 14), (28, 40)), 4),
        stroke(curve((50, 54), (50, 14), (72, 40)), 4),
        bar(50, 54, 50, 14, 4),
        circle(50, 12, 4),
    )
    return union(basin, stem, jets)


def heartbeast() -> QPainterPath:
    """A wolf's print: four clawed toes over a three-lobed pad."""
    pad = union(
        circle(38, 68, 11),
        circle(50, 64, 12),
        circle(62, 68, 11),
        rrect(30, 66, 40, 18, 9),
    )

    def toe(x: float, y: float, deg: float) -> QPainterPath:
        shape = union(
            ellipse(-6.5, -9, 13, 18), poly((-2.6, -12), (0, -21), (2.6, -12))
        )
        return QTransform().rotate(deg).map(shape).translated(x, y)

    return union(
        pad, toe(24, 46, -22), toe(40, 32, -7), toe(60, 32, 7), toe(76, 46, 22)
    )


def hex_() -> QPainterPath:
    """Three iron nails, crossed."""
    nail = union(
        poly((48, 84), (52, 84), (53, 26), (47, 26)),
        rrect(42, 20, 16, 7, 2),
        poly((48, 84), (52, 84), (50, 92)),
    )
    return union(nail, rotate(nail, 50), rotate(nail, -50))


def induction() -> QPainterPath:
    """Three linked chain links."""
    link = rrect(0, 0, 34, 20, 10).subtracted(rrect(6, 6, 22, 8, 4))
    return union(
        rotate(move(link, 8, 52), -30, 25, 62),
        rotate(move(link, 33, 40), -30, 50, 50),
        rotate(move(link, 58, 28), -30, 75, 38),
    )


def magic_sensitivity() -> QPainterPath:
    """A point sending out waves."""
    quarter = poly((30, 70), (30, 0), (100, 0), (100, 70))
    waves = union_of(ring(30, 70, r, 5).intersected(quarter) for r in (20, 34, 48))
    return union(waves, circle(30, 70, 9))


def persona() -> QPainterPath:
    """A hand mirror."""
    glass = ellipse(26, 10, 48, 54).subtracted(ellipse(32, 16, 36, 42))
    return union(
        glass, rrect(45, 62, 10, 28, 4), circle(50, 64, 7), bar(40, 26, 48, 22, 3)
    )


def premonitions() -> QPainterPath:
    """An hourglass."""
    glass = poly((28, 18), (72, 18), (52, 50), (72, 82), (28, 82), (48, 50))
    sand = union(poly((38, 34), (62, 34), (50, 48)), poly((50, 66), (64, 80), (36, 80)))
    frame = union(
        rect(20, 10, 60, 7),
        rect(20, 83, 60, 7),
        rect(22, 16, 4, 68),
        rect(74, 16, 4, 68),
    )
    return union(frame, glass.subtracted(scaled(glass, 0.78)), sand)


def second_sight() -> QPainterPath:
    """An eye beneath rays."""
    rays = union_of(rotate(bar(50, 6, 50, 22, 4), a) for a in (-50, -25, 0, 25, 50))
    return union(move(eye(), 0, 10), rays)


def sense_holiness() -> QPainterPath:
    """A disc half light and half dark, with rays."""
    rays = union_of(rotate(bar(50, 8, 50, 18, 4), a) for a in range(0, 360, 45))
    return union(
        rays, ring(50, 50, 26, 5), circle(50, 50, 22).intersected(rect(0, 0, 50, 100))
    )


def sense_passions() -> QPainterPath:
    """A heart giving off rays."""
    rays = union_of(
        rotate(bar(50, 6, 50, 16, 4), a, 50, 54) for a in range(-80, 100, 40)
    )
    return union(heart(50, 58, 0.8), rays)


def shapeshifter() -> QPainterPath:
    """The moon waxing: crescent, half, full."""
    return union(
        circle(20, 50, 13).subtracted(circle(26, 46, 11)),
        circle(50, 50, 13).intersected(rect(50, 30, 20, 40)),
        ring(50, 50, 13, 2),
        circle(80, 50, 13),
    )


def summon_animals() -> QPainterPath:
    """Birds rising."""

    def bird(x: float, y: float, k: float) -> QPainterPath:
        b = QPainterPath()
        b.moveTo(0, 0)
        b.quadTo(-8, -10, -18, -6)
        b.quadTo(-8, -4, 0, 6)
        b.quadTo(8, -4, 18, -6)
        b.quadTo(8, -10, 0, 0)
        b.closeSubpath()
        return QTransform().scale(k, k).translate(x / k, y / k).map(b)

    return union(bird(30, 74, 1.1), bird(54, 52, 1.3), bird(74, 28, 1.6))


def whistle_up_the_wind() -> QPainterPath:
    """Gusts of wind, curling."""

    def gust(y: float, length: float, curl: float) -> QPainterPath:
        path = QPainterPath()
        path.moveTo(12, y)
        path.lineTo(12 + length, y)
        path.arcTo(12 + length - curl, y - 2 * curl, 2 * curl, 2 * curl, -90, 270)
        return stroke(path, 5)

    return union(gust(36, 54, 9), gust(56, 66, 8), move(mirror(gust(74, 44, 7)), -6, 0))


def wilderness_sense() -> QPainterPath:
    """Mountain peaks with snow on their summits."""
    peaks = union(
        poly((10, 84), (38, 26), (66, 84)), poly((40, 84), (66, 40), (92, 84))
    )
    snow = union(
        poly((31, 40), (38, 26), (45, 40), (41, 37), (38, 42), (35, 37)),
        poly((60, 50), (66, 40), (72, 50), (69, 48), (66, 52), (63, 48)),
    )
    return peaks.united(snow)


def adjuration() -> QPainterPath:
    """A church bell."""
    bell = QPainterPath()
    bell.moveTo(50, 16)
    bell.cubicTo(68, 16, 70, 34, 70, 50)
    bell.cubicTo(70, 62, 78, 70, 84, 74)
    bell.lineTo(16, 74)
    bell.cubicTo(22, 70, 30, 62, 30, 50)
    bell.cubicTo(30, 34, 32, 16, 50, 16)
    bell.closeSubpath()
    return union(bell, circle(50, 82, 7), ring(50, 12, 6, 3))


def blessing() -> QPainterPath:
    """A candle burning."""
    return union(
        rect(40, 40, 20, 42),
        poly((30, 88), (36, 82), (64, 82), (70, 88)),
        flame(50, 34, 16, 26),
        bar(50, 34, 50, 40, 2),
    )


def holy_music() -> QPainterPath:
    """An organ's pipes."""
    heights = (34, 48, 60, 70, 60, 48, 34)
    pipes = union_of(rect(14 + 10.5 * i, 84 - h, 8, h) for i, h in enumerate(heights))
    mouths = union_of(
        poly((15 + 10.5 * i, 70), (21 + 10.5 * i, 70), (18 + 10.5 * i, 66))
        for i in range(7)
    )
    return union(pipes, rect(10, 84, 80, 6)).subtracted(mouths)


def kabbalah() -> QPainterPath:
    """The Tree of Life: ten spheres and their paths."""
    spheres = [
        (50, 12), (72, 24), (28, 24), (72, 46), (28, 46), (50, 56), (72, 70), (28, 70), (50, 80),
        (50, 92),
    ]  # fmt: skip
    paths = [
        (0, 1), (0, 2), (1, 2), (1, 3), (2, 4), (3, 4), (1, 5), (2, 5), (3, 5), (4, 5), (3, 6),
        (4, 7), (5, 6), (5, 7), (6, 7), (6, 8), (7, 8), (5, 8), (8, 9), (0, 5),
    ]  # fmt: skip
    lines = union_of(bar(*spheres[a], *spheres[b], 2) for a, b in paths)
    return union(lines, *(circle(x, y, 6) for x, y in spheres))


def mechanica_of_heron() -> QPainterPath:
    """A toothed gear."""
    teeth = union_of(rotate(rect(45, 10, 10, 14), a) for a in range(0, 360, 30))
    holes = union_of(rotate(circle(50, 34, 6), a) for a in range(0, 360, 90))
    return (
        union(circle(50, 50, 32), teeth)
        .subtracted(circle(50, 50, 10))
        .subtracted(holes)
    )


def merkavah() -> QPainterPath:
    """The chariot's wheel, winged."""
    wheel = union(
        ring(50, 56, 22, 5),
        *(rotate(bar(50, 56, 50, 36, 3.5), a, 50, 56) for a in range(0, 360, 45)),
        circle(50, 56, 5),
    )
    wing = QPainterPath()
    wing.moveTo(30, 46)
    wing.cubicTo(16, 30, 8, 22, 6, 12)
    wing.cubicTo(20, 18, 32, 26, 38, 38)
    wing.closeSubpath()
    return union(wheel, wing, mirror(wing))


def mythic_herbalism() -> QPainterPath:
    """A sprig of three leaves on a stem."""
    leaf = vesica(0, 0, 30, 13)
    leaves = union(
        QTransform().translate(50, 22).rotate(-90).map(leaf),
        QTransform().translate(34, 46).rotate(-140).map(leaf),
        QTransform().translate(66, 58).rotate(-40).map(leaf),
    )
    return union(leaves, stroke(curve((50, 90), (48, 60), (50, 34)), 4))


def _storm_cloud(dy: float = 0) -> QPainterPath:
    """A heaped thundercloud with a flat underside."""
    return move(
        union(
            circle(34, 40, 13),
            circle(52, 31, 17),
            circle(70, 40, 12),
            rrect(18, 38, 66, 16, 8),
        ),
        0,
        dy,
    )


def storm_calling() -> QPainterPath:
    """A thundercloud with rain slanting from it."""
    rain = union_of(bar(x, 62, x - 6, 80, 4) for x in (32, 46, 60, 74))
    return union(_storm_cloud(), rain)


def storm_fighting() -> QPainterPath:
    """A thundercloud striking down with a bolt of lightning."""
    bolt = poly((50, 50), (36, 74), (48, 74), (38, 94), (64, 66), (52, 66), (60, 50))
    return union(_storm_cloud(-4), bolt)


def storm_riding() -> QPainterPath:
    """A thundercloud with a swift arrow sweeping beneath it."""
    flight = stroke(curve((16, 82), (44, 64), (72, 74)), 5)
    head = poly((66, 64), (86, 80), (62, 84))
    return union(_storm_cloud(-6), flight, head)


SUPERNATURAL_MARKS: dict[str, Charge] = {
    "Animal Ken": animal_ken,
    "Corpse Magic": corpse_magic,
    "Crafter's Healing": crafters_healing,
    "Curse-Throwing": curse_throwing,
    "Dowsing": dowsing,
    "Embitterment": embitterment,
    "Enchanting": enchanting,
    "Entrancement": entrancement,
    "Faerie Magic": faerie_magic,
    "Font of Knowledge": font_of_knowledge,
    "Heartbeast": heartbeast,
    "Hex": hex_,
    "Induction": induction,
    "Magic Sensitivity": magic_sensitivity,
    "Persona": persona,
    "Premonitions": premonitions,
    "Second Sight": second_sight,
    "Sense Holiness and Unholiness": sense_holiness,
    "Sense Passions": sense_passions,
    "Shapeshifter": shapeshifter,
    "Summon Animals": summon_animals,
    "Whistle Up The Wind": whistle_up_the_wind,
    "Wilderness Sense": wilderness_sense,
    "Adjuration": adjuration,
    "Blessing": blessing,
    "Holy Music": holy_music,
    "Kabbalah": kabbalah,
    "Mechanica of Heron": mechanica_of_heron,
    "Merkavah": merkavah,
    "Mythic Herbalism": mythic_herbalism,
    "Storm Calling": storm_calling,
    "Storm Fighting": storm_fighting,
    "Storm Riding": storm_riding,
}
