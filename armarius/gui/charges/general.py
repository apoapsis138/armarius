"""Charges for General Abilities."""

from __future__ import annotations

import math

from PySide6.QtGui import QPainterPath

from ..mark_shapes import (
    bar,
    circle,
    curve,
    eye,
    flame,
    line,
    mirror,
    move,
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


def animal_handling() -> QPainterPath:
    """A shepherd's crook: one staff curling over into its hook."""
    path = QPainterPath()
    path.moveTo(56, 90)
    path.lineTo(56, 34)
    path.cubicTo(56, 14, 30, 12, 28, 30)
    path.quadTo(27, 40, 34, 44)
    return stroke(path, 7)


def area_lore() -> QPainterPath:
    """A compass rose."""
    return union(star(4, 34, 8), ring(50, 50, 20, 4)).subtracted(circle(50, 50, 4))


def athletics() -> QPainterPath:
    """Two chevrons running forward."""
    chevron = poly((24, 30), (40, 50), (24, 70), (34, 70), (50, 50), (34, 30))
    return union(chevron, move(chevron, 22, 0))


def awareness() -> QPainterPath:
    return eye()


def bargain() -> QPainterPath:
    """A merchant's balance."""
    beam = bar(18, 30, 82, 30, 4)
    post = union(
        rect(48, 22, 4, 56), poly((36, 86), (50, 76), (64, 86)), circle(50, 22, 4)
    )

    def pan(x: float) -> QPainterPath:
        return union(
            bar(x, 30, x - 10, 56, 1.8),
            bar(x, 30, x + 10, 56, 1.8),
            circle(x, 56, 13).intersected(rect(x - 14, 56, 28, 14)),
        )

    return union(beam, post, pan(24), pan(76))


def carouse() -> QPainterPath:
    """A footed goblet."""
    bowl = (
        circle(50, 24, 26).intersected(rect(24, 24, 52, 28)).united(rect(24, 20, 52, 6))
    )
    return union(
        bowl, rect(46, 50, 8, 24), poly((32, 84), (40, 74), (60, 74), (68, 84))
    )


def charm() -> QPainterPath:
    """A five-petalled rose."""
    petals = union_of(
        circle(
            50 + 15 * math.cos(math.radians(a)), 50 + 15 * math.sin(math.radians(a)), 11
        )
        for a in range(-90, 270, 72)
    )
    return petals.subtracted(circle(50, 50, 7)).united(circle(50, 50, 4))


def chirurgy() -> QPainterPath:
    """A surgeon's bow saw: an arched frame, a toothed blade, a handle."""
    frame = stroke(curve((22, 62), (50, 4), (78, 62)), 6)
    blade = rect(20, 60, 60, 7)
    teeth = union_of(
        poly((22 + 6 * i, 67), (28 + 6 * i, 67), (25 + 6 * i, 73)) for i in range(10)
    )
    handle = union(
        rrect(76, 54, 18, 10, 4), rotate(rrect(80, 56, 8, 26, 4), -20, 84, 60)
    )
    return union(frame, blade, teeth, handle)


def craft() -> QPainterPath:
    """A hammer."""
    return union(rect(26, 24, 48, 16), rect(45, 40, 10, 38))


def etiquette() -> QPainterPath:
    """A fleur-de-lis, the courtly flower."""
    petal = QPainterPath()
    petal.moveTo(50, 12)
    petal.cubicTo(62, 26, 60, 44, 50, 56)
    petal.cubicTo(40, 44, 38, 26, 50, 12)
    petal.closeSubpath()
    side = QPainterPath()
    side.moveTo(46, 56)
    side.cubicTo(36, 40, 20, 38, 16, 50)
    side.cubicTo(14, 58, 22, 62, 26, 56)
    side.cubicTo(30, 50, 36, 54, 40, 60)
    side.closeSubpath()
    band = rrect(30, 58, 40, 7, 3)
    foot = poly((50, 64), (40, 84), (50, 78), (60, 84))
    return union(petal, side, mirror(side), band, foot)


def folk_ken() -> QPainterPath:
    """A village cottage."""
    house = union(
        poly((18, 46), (50, 18), (82, 46)), rect(24, 44, 52, 40), rect(64, 22, 8, 16)
    )
    return house.subtracted(rrect(43, 60, 14, 24, 6)).subtracted(rect(30, 54, 8, 8))


def guile() -> QPainterPath:
    """A masquer's half-mask."""
    mask = QPainterPath()
    mask.moveTo(14, 42)
    mask.cubicTo(30, 30, 44, 36, 50, 42)
    mask.cubicTo(56, 36, 70, 30, 86, 42)
    mask.cubicTo(84, 58, 70, 66, 58, 60)
    mask.quadTo(50, 54, 42, 60)
    mask.cubicTo(30, 66, 16, 58, 14, 42)
    mask.closeSubpath()
    holes = union(vesica(32, 47, 16, 7), vesica(68, 47, 16, 7))
    ribbon = union(bar(14, 42, 8, 62, 3), bar(86, 42, 92, 62, 3))
    return union(mask.subtracted(holes), ribbon)


def hunt() -> QPainterPath:
    """A hunting horn, mouthpiece to flared bell, on its baldric."""
    upper, lower = list[tuple[float, float]](), list[tuple[float, float]]()
    steps = 40
    for i in range(steps + 1):
        t = math.radians(170 - 160 * i / steps)
        x, y = 50 + 32 * math.cos(t), 30 + 32 * math.sin(t)
        nx, ny = math.cos(t), math.sin(t)
        w = 2.5 + 9 * (i / steps) ** 1.6
        upper.append((x - nx * w, y - ny * w))
        lower.append((x + nx * w, y + ny * w))
    tube = poly(*upper, *reversed(lower))
    bell = rotate(rrect(76, 22, 8, 30, 3), 10, 80, 37)
    mouth = rrect(13, 30, 8, 6, 2)
    strap = stroke(curve((22, 36), (50, 4), (78, 36)), 2.4)
    return union(tube, bell, mouth, strap)


def intrigue() -> QPainterPath:
    """A spider's web."""
    web = QPainterPath()
    for i in range(8):
        a = math.radians(i * 45)
        web = web.united(bar(50, 50, 50 + 36 * math.cos(a), 50 + 36 * math.sin(a), 2.6))
    for r in (12, 22, 32):
        points = [
            (
                50 + r * math.cos(math.radians(i * 45)),
                50 + r * math.sin(math.radians(i * 45)),
            )
            for i in range(9)
        ]
        web = web.united(line(*points, w=2.4))
    return web.united(circle(50, 50, 4))


def judaic_lore() -> QPainterPath:
    """A seven-branched menorah."""
    xs = (20, 30, 40, 50, 60, 70, 80)
    branches = union_of(
        ring(50, 46, r, 4.5).intersected(rect(0, 46, 100, 60)) for r in (10, 20, 30)
    )
    candles = union_of(rect(x - 2.5, 22, 5, 26) for x in xs)
    flames = union_of(move(flame(0, 0, 6, 10), x, 20) for x in xs)
    return union(
        branches.intersected(rect(0, 46, 100, 32)),
        candles,
        flames,
        rect(47.5, 46, 5, 30),
        poly((34, 88), (42, 78), (58, 78), (66, 88)),
    )


def leadership() -> QPainterPath:
    """A crown."""
    crown = poly((22, 70), (22, 34), (36, 52), (50, 26), (64, 52), (78, 34), (78, 70))
    return crown.united(rect(22, 74, 56, 6))


def legerdemain() -> QPainterPath:
    """Cups and balls: the middle cup lifted from its ball."""

    def cup(x: float, y: float) -> QPainterPath:
        return union(
            poly((x - 12, y), (x + 12, y), (x + 8, y - 32), (x - 8, y - 32)),
            rrect(x - 14, y - 4, 28, 5, 2),
        )

    return union(
        cup(20, 84), cup(50, 62), cup(80, 84), circle(50, 78, 6), rect(4, 86, 92, 4)
    )


def living_language() -> QPainterPath:
    """A rolled letter tied with a ribbon: every Living Language."""
    body = rrect(18, 36, 64, 26, 4)
    roll = circle(20, 49, 13)
    tie = poly((52, 62), (46, 82), (52, 78), (56, 84), (58, 62))
    return (
        union(body, roll, tie)
        .subtracted(ring(20, 49, 7, 2.6))
        .subtracted(circle(20, 49, 2))
    )


def music() -> QPainterPath:
    """A lyre: two curving arms, a yoke, a sound box and its strings."""
    arm = stroke(curve((40, 74), (20, 50), (30, 30), (38, 18), (30, 12)), 7)
    box = QPainterPath()
    box.moveTo(32, 70)
    box.lineTo(68, 70)
    box.quadTo(70, 88, 50, 88)
    box.quadTo(30, 88, 32, 70)
    box.closeSubpath()
    yoke = bar(24, 26, 76, 26, 6)
    strings = union_of(bar(x, 26, x, 74, 1.8) for x in (42, 48, 54, 60))
    return union(arm, mirror(arm), box, yoke, strings)


def mystery_cult_lore() -> QPainterPath:
    """A keyhole escutcheon."""
    hole = union(circle(50, 40, 9), poly((45, 44), (55, 44), (60, 70), (40, 70)))
    return rrect(24, 14, 52, 72, 10).subtracted(hole)


def organization_lore() -> QPainterPath:
    """A banner on its staff."""
    staff = union(bar(26, 12, 26, 88, 5), circle(26, 12, 4.5))
    return union(staff, poly((28, 18), (80, 18), (70, 34), (80, 50), (28, 50)))


def profession() -> QPainterPath:
    """A coin purse."""
    bag = QPainterPath()
    bag.moveTo(40, 34)
    bag.cubicTo(18, 46, 16, 84, 50, 84)
    bag.cubicTo(84, 84, 82, 46, 60, 34)
    bag.closeSubpath()
    neck = union(poly((40, 34), (60, 34), (66, 22), (34, 22)), bar(34, 34, 66, 34, 4))
    return union(bag, neck).subtracted(ring(50, 62, 9, 3))


def ride() -> QPainterPath:
    """A horseshoe with its nail holes."""
    outer, inner = list[tuple[float, float]](), list[tuple[float, float]]()
    for i in range(61):
        ang = math.radians(130 + i * 280 / 60)
        outer.append((50 + 30 * math.cos(ang), 48 - 30 * math.sin(ang)))
        inner.append((50 + 19 * math.cos(ang), 48 - 19 * math.sin(ang)))
    shoe = poly(*outer, *reversed(inner))
    holes = union_of(
        circle(
            50 + 24.5 * math.cos(math.radians(a)),
            48 - 24.5 * math.sin(math.radians(a)),
            2.2,
        )
        for a in (150, 115, 65, 30, -10, -170)
    )
    return shoe.subtracted(holes)


def stealth() -> QPainterPath:
    """A crescent moon."""
    return circle(48, 50, 28).subtracted(circle(60, 44, 24))


def survival() -> QPainterPath:
    """A campfire: a flame over two crossed logs."""
    logs = union(bar(20, 82, 80, 66, 9), bar(20, 66, 80, 82, 9))
    return union(flame(50, 68, 40, 54), logs)


def swim() -> QPainterPath:
    """Three waves."""

    def wave(y: float) -> QPainterPath:
        points = [
            (16 + 68 * i / 40, y + 6 * math.sin(i / 40 * 4 * math.pi))
            for i in range(41)
        ]
        return line(*points, w=7)

    return union(wave(30), wave(50), wave(70))


def teaching() -> QPainterPath:
    """A lectern with a large open book on its sloping desk."""
    left = QPainterPath()
    left.moveTo(48, 36)
    left.quadTo(34, 26, 16, 30)
    left.lineTo(20, 52)
    left.quadTo(36, 48, 48, 56)
    left.closeSubpath()
    book = left.united(mirror(left))
    desk = poly((22, 56), (78, 56), (74, 62), (26, 62))
    post = rect(45, 62, 10, 18)
    foot = poly((30, 88), (36, 80), (64, 80), (70, 88))
    return union(book, desk, post, foot)


GENERAL_MARKS: dict[str, Charge] = {
    "Animal Handling": animal_handling,
    "Area Lore": area_lore,
    "Athletics": athletics,
    "Awareness": awareness,
    "Bargain": bargain,
    "Carouse": carouse,
    "Charm": charm,
    "Chirurgy": chirurgy,
    "Craft": craft,
    "Etiquette": etiquette,
    "Folk Ken": folk_ken,
    "Guile": guile,
    "Hunt": hunt,
    "Intrigue": intrigue,
    "Judaic Lore": judaic_lore,
    "Leadership": leadership,
    "Legerdemain": legerdemain,
    "Living Language": living_language,
    "Music": music,
    "Mystery Cult Lore": mystery_cult_lore,
    "Church Lore": organization_lore,
    "Organization Lore": organization_lore,
    "Profession": profession,
    "Ride": ride,
    "Stealth": stealth,
    "Survival": survival,
    "Swim": swim,
    "Teaching": teaching,
}
