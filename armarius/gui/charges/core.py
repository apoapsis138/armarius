"""Charges for Academic, Martial and Arcane Abilities."""

from __future__ import annotations

from PySide6.QtGui import QPainterPath, QTransform

from ..mark_shapes import (
    bar,
    book_closed,
    circle,
    curve,
    ellipse,
    line,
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


def art_of_memory() -> QPainterPath:
    """A memory palace: an arcade of three arches."""
    front = rect(14, 30, 72, 54)
    arches = union_of(
        union(rect(x, 50, 16, 34), circle(x + 8, 50, 8)) for x in (20, 42, 64)
    )
    roof = poly((10, 32), (50, 12), (90, 32))
    return union(front, roof).subtracted(arches).subtracted(rect(10, 30, 80, 3))


def artes_liberales() -> QPainterPath:
    """A seven-pointed star, one point for each of the seven arts."""
    return star(7, 32, 14).subtracted(circle(50, 50, 6))


def civil_and_canon_law() -> QPainterPath:
    """A closed codex with a cross on its cover."""
    return book_closed(union(rect(46, 26, 8, 44), rect(36, 36, 28, 8)))


def common_law() -> QPainterPath:
    """A closed codex sealed with a crown."""
    return book_closed(
        poly((36, 58), (36, 38), (43, 48), (50, 34), (57, 48), (64, 38), (64, 58))
    )


def dead_language() -> QPainterPath:
    """A quill: every Dead Language."""
    feather = vesica(50, 50, 70, 22).subtracted(bar(18, 50, 82, 50, 2.5))
    return rotate(union(feather, bar(14, 50, 30, 50, 4)), -50)


def islamic_law() -> QPainterPath:
    """A closed codex with a crescent on its cover."""
    return book_closed(circle(48, 50, 14).subtracted(circle(54, 46, 12)))


def medicine() -> QPainterPath:
    """A mortar and pestle."""
    bowl = (
        circle(50, 52, 26)
        .intersected(rect(20, 52, 60, 30))
        .subtracted(circle(50, 52, 18).intersected(rect(30, 52, 40, 20)))
        .united(rect(24, 50, 52, 5))
    )
    return union(bowl, bar(46, 48, 72, 18, 7), rect(40, 78, 20, 5))


def philosophiae() -> QPainterPath:
    """An armillary sphere on its stand."""
    belt = ellipse(22, 34, 56, 16).subtracted(ellipse(25, 37, 50, 10))
    return union(
        ring(50, 42, 28, 4),
        rotate(belt, -25, 50, 42),
        rect(47, 16, 6, 54),
        circle(50, 42, 5),
        poly((34, 86), (44, 72), (56, 72), (66, 86)),
    )


def rabbinic_law() -> QPainterPath:
    """A scroll open between its two rollers."""
    rollers = union(rrect(16, 14, 12, 72, 5), rrect(72, 14, 12, 72, 5))
    text = union_of(rect(32, 30 + 9 * i, 36, 3) for i in range(5))
    return union(rollers, rect(26, 22, 48, 56)).subtracted(text)


def theology_christian() -> QPainterPath:
    """The cross."""
    return union(rect(43, 12, 14, 76), rect(24, 28, 52, 14))


def theology_islam() -> QPainterPath:
    """The crescent and star."""
    return union(
        circle(44, 50, 32).subtracted(circle(54, 44, 27)), star(5, 13, 5.5, 70, 46)
    )


def theology_judaism() -> QPainterPath:
    """The two tablets of the Law."""
    tablet = union(rect(0, 12, 26, 52), circle(13, 12, 13))
    tablets = union(move(tablet, 22, 12), move(tablet, 52, 12))
    text = union_of(rect(x + 5, 34 + 9 * i, 16, 3) for x in (22, 52) for i in range(4))
    return tablets.subtracted(text)


def theology_pagan() -> QPainterPath:
    """The sun with its rays."""
    rays = union_of(
        rotate(poly((50, 8), (55, 26), (45, 26)), a) for a in range(0, 360, 30)
    )
    return union(rays, circle(50, 50, 20)).subtracted(ring(50, 50, 14, 3))


def theology_zoroastrian() -> QPainterPath:
    """The sacred fire burning on its stepped altar."""
    flame = QPainterPath()
    flame.moveTo(50, 10)
    flame.quadTo(68, 30, 64, 44)
    flame.quadTo(60, 54, 50, 54)
    flame.quadTo(40, 54, 36, 44)
    flame.quadTo(32, 30, 50, 10)
    flame.closeSubpath()
    altar = union(rect(34, 58, 32, 6), rect(40, 64, 20, 16), rect(30, 80, 40, 8))
    return union(flame.subtracted(circle(50, 44, 5)), altar)


def bows() -> QPainterPath:
    """A bow and arrow: the bow's back bulges toward the target, the string
    behind it."""
    arc = ring(4, 50, 58, 7).intersected(rect(30, 6, 40, 88))
    string = bar(31, 12, 31, 88, 2.5)
    fletch = union(
        poly((14, 50), (8, 41), (20, 41), (26, 50)),
        poly((14, 50), (8, 59), (20, 59), (26, 50)),
    )
    arrow = union(bar(14, 50, 82, 50, 4), poly((92, 50), (80, 41), (80, 59)), fletch)
    return union(arc, string, arrow)


def cudgel() -> QPainterPath:
    """One upright cudgel: a thin grip with a knob, swelling to a heavy
    knotted head; drawn on the centre line, head up."""
    body = QPainterPath()
    body.moveTo(47.5, 84)
    body.lineTo(52.5, 84)
    body.quadTo(54, 62, 59, 36)
    body.quadTo(61, 16, 50, 12)
    body.quadTo(39, 16, 41, 36)
    body.quadTo(46, 62, 47.5, 84)
    body.closeSubpath()
    knots = union(circle(60, 28, 3.6), circle(40.5, 36, 3.4), circle(57.5, 46, 3))
    return union(body, knots, rrect(45, 82, 10, 6, 2.5))


def brawl() -> QPainterPath:
    """Two cudgels crossed, heads up and apart."""
    return union(rotate(cudgel(), 34, 50, 64), rotate(cudgel(), -34, 50, 64))


def great_weapon() -> QPainterPath:
    """A poleaxe: a crescent blade, a back spike and a top point."""
    pole = bar(46, 12, 46, 92, 6)
    blade = (
        circle(56, 36, 26)
        .subtracted(circle(36, 36, 24))
        .intersected(rect(48, 8, 40, 56))
    )
    spike = poly((44, 30), (22, 36), (44, 42))
    tip = poly((46, 2), (51, 14), (41, 14))
    return union(pole, blade, spike, tip)


def single_weapon() -> QPainterPath:
    """An arming sword, point up."""
    blade = poly((50, 14), (56, 24), (56, 64), (44, 64), (44, 24))
    return union(blade, rect(30, 64, 40, 7), rect(46, 71, 8, 12), circle(50, 87, 5))


def thrown_weapon() -> QPainterPath:
    """A throwing axe in flight."""
    head = (
        circle(60, 30, 22)
        .subtracted(circle(42, 30, 20))
        .intersected(rect(52, 6, 40, 48))
    )
    axe = rotate(union(bar(50, 90, 50, 30, 6), head), 35, 50, 50)
    trails = union(bar(8, 40, 26, 30, 3), bar(6, 56, 24, 46, 3), bar(10, 72, 28, 62, 3))
    return union(axe, trails)


def siege_weapon() -> QPainterPath:
    """A trebuchet: an A-frame on its beam, the throwing arm pivoted at the
    top, a counterweight box on the short end and a stone in the sling."""
    frame = union(rect(12, 84, 76, 6), bar(28, 86, 50, 40, 5), bar(72, 86, 50, 40, 5))
    arm = union(bar(20, 58, 86, 16, 5), circle(50, 40, 5))
    weight = union(bar(22, 58, 22, 64, 3), rect(13, 63, 18, 15))
    sling = union(line((86, 16), (80, 32), w=2.4), circle(79, 36, 5))
    return union(frame, arm, weight, sling)


def herbalism() -> QPainterPath:
    """An apothecary's jar for theriac: a lidded, waisted albarello with a
    leaf cut into its side."""
    body = rrect(31, 34, 38, 54, 6).subtracted(
        union(ellipse(22, 48, 14, 26), ellipse(64, 48, 14, 26))
    )
    leaf = QTransform().translate(50, 62).rotate(-60).map(vesica(0, 0, 24, 11))
    lid = union(rrect(28, 26, 44, 8, 3), circle(50, 21, 5))
    return union(body.subtracted(leaf), lid)


def crossbow() -> QPainterPath:
    """A crossbow seen from above, pointing up: the stock along the centre
    line, the bow bent across its head, the string drawn back to the nut
    and a bolt lying in the groove."""
    stock = union(bar(50, 30, 50, 90, 7), rrect(43, 74, 14, 16, 3))
    prod = ring(50, 62, 40, 6).intersected(rect(6, 6, 88, 30))
    string = union(bar(21, 35, 50, 54, 2.2), bar(79, 35, 50, 54, 2.2))
    bolt = union(bar(50, 12, 50, 52, 3), poly((50, 4), (44, 14), (56, 14)))
    return union(stock, prod, string, bolt)


def concentration() -> QPainterPath:
    """Rings about a point."""
    return union(ring(50, 50, 32, 6), ring(50, 50, 20, 6), circle(50, 50, 6))


def dominion_lore() -> QPainterPath:
    """A church with its spire and cross."""
    nave = union(rect(16, 50, 46, 36), poly((12, 52), (39, 32), (66, 52)))
    tower = union(rect(60, 36, 22, 50), poly((56, 38), (71, 12), (86, 38)))
    cross = union(rect(69.5, 2, 3, 12), rect(66, 5, 10, 3))
    door = union(rect(66, 66, 10, 20), circle(71, 66, 5))
    windows = union(rect(26, 60, 6, 12), rect(42, 60, 6, 12))
    return union(nave, tower, cross).subtracted(door).subtracted(windows)


def enigmatic_wisdom() -> QPainterPath:
    """A labyrinth."""
    walls = union_of(ring(50, 50, r, 4.5) for r in (34, 24, 14))
    gaps = union(
        rect(46, 12, 8, 12), rect(46, 72, 8, 8), rect(68, 46, 10, 8), rect(22, 46, 8, 8)
    )
    return walls.subtracted(gaps).united(circle(50, 50, 5)).united(rect(48, 18, 4, 10))


def faerie_lore() -> QPainterPath:
    """A toadstool."""
    cap = (
        circle(50, 50, 34)
        .intersected(rect(10, 14, 80, 36))
        .united(rrect(16, 44, 68, 8, 4))
    )
    stem = poly((42, 52), (58, 52), (62, 86), (38, 86))
    spots = union(
        circle(36, 34, 5), circle(56, 26, 4), circle(68, 40, 4.5), circle(46, 42, 3)
    )
    return union(cap.subtracted(spots), stem)


def forest_lore() -> QPainterPath:
    """A fir tree of three tiers on its trunk, with a spirit's eye in it."""
    tiers = union(
        poly((50, 6), (70, 34), (30, 34)),
        poly((50, 22), (76, 56), (24, 56)),
        poly((50, 40), (84, 78), (16, 78)),
    )
    eye = circle(50, 58, 5)
    return union(tiers.subtracted(eye), rect(44, 76, 12, 16), circle(50, 58, 2))


def finesse() -> QPainterPath:
    """A threaded needle."""
    needle = union(poly((50, 90), (53, 30), (47, 30)), rrect(46, 10, 8, 22, 4))
    needle = rotate(needle.subtracted(rrect(48.5, 14, 3, 11, 1.5)), 30)
    thread = stroke(curve((60, 20), (84, 20), (74, 44), (62, 66), (30, 60)), 2.4)
    return union(needle, thread)


def infernal_lore() -> QPainterPath:
    """A pitchfork."""
    tines = union(
        bar(30, 14, 30, 42, 5),
        bar(50, 10, 50, 42, 5),
        bar(70, 14, 70, 42, 5),
        ring(50, 30, 22, 5).intersected(rect(26, 30, 48, 26)),
    )
    points = union_of(poly((x - 4, 16), (x, 6), (x + 4, 16)) for x in (30, 50, 70))
    return union(tines, points, bar(50, 50, 50, 90, 6))


def magic_lore() -> QPainterPath:
    """A Solomonic seal: a double ring of sigil marks round a drawn sigil
    of lines ending in circles and crossbars."""
    rings = union(ring(50, 50, 40, 3), ring(50, 50, 31, 3))
    glyphs = [
        rect(48.5, 13, 3, 8),
        circle(50, 15, 2.6),
        union(rect(48.5, 12, 3, 8), rect(46, 15, 8, 2.5)),
        poly((47, 20), (50, 12), (53, 20)),
        rect(48.5, 13, 3, 8),
        union(circle(50, 17, 2.6), rect(49, 12, 2, 4)),
    ] * 2
    marks = union_of(
        rotate(m, a) for a, m in zip(range(0, 360, 30), glyphs, strict=True)
    )
    sigil = union(
        bar(50, 28, 50, 72, 3),
        bar(34, 42, 66, 58, 3),
        bar(34, 58, 50, 50, 3),
        ring(50, 28, 4.5, 2.4),
        ring(50, 72, 4.5, 2.4),
        ring(66, 58, 4.5, 2.4),
        bar(28, 38, 40, 46, 2.6),
        bar(31, 36, 37, 48, 2.6),
        circle(50, 50, 4),
    )
    return union(rings, marks, sigil)


def magic_theory() -> QPainterPath:
    """Squares turned within a circle, the figure of a magical diagram."""
    frame = rect(32, 32, 36, 36).subtracted(rect(36, 36, 28, 28))
    return union(
        ring(50, 50, 34, 4),
        rotate(frame, 45),
        rect(36, 36, 28, 28).subtracted(rect(40, 40, 20, 20)),
        circle(50, 50, 4),
    )


def parma_magica() -> QPainterPath:
    """A shield with a boss."""
    shield = QPainterPath()
    shield.moveTo(24, 22)
    shield.lineTo(76, 22)
    shield.lineTo(76, 46)
    shield.quadTo(76, 72, 50, 84)
    shield.quadTo(24, 72, 24, 46)
    shield.closeSubpath()
    return shield.subtracted(scaled(shield, 0.72)).united(ring(50, 48, 11, 4))


def penetration() -> QPainterPath:
    """An arrow through a target."""
    target = ring(56, 50, 22, 6).subtracted(rect(20, 43, 70, 14))
    arrow = union(
        bar(12, 50, 80, 50, 5),
        poly((90, 50), (76, 41), (76, 59)),
        poly((12, 50), (4, 42), (10, 50), (4, 58)),
    )
    return rotate(union(target, arrow), -40)


CORE_MARKS: dict[str, Charge] = {
    "Art of Memory": art_of_memory,
    "Artes Liberales": artes_liberales,
    "Civil and Canon Law": civil_and_canon_law,
    "Common Law": common_law,
    "Dead Language": dead_language,
    "Islamic Law": islamic_law,
    "Medicine": medicine,
    "Philosophiae": philosophiae,
    "Rabbinic Law": rabbinic_law,
    "Theology: Christian": theology_christian,
    "Theology: Islam": theology_islam,
    "Theology: Judaism": theology_judaism,
    "Theology: Pagan": theology_pagan,
    "Theology: Zoroastrian": theology_zoroastrian,
    "Bows": bows,
    "Brawl": brawl,
    "Great Weapon": great_weapon,
    "Single Weapon": single_weapon,
    "Thrown Weapon": thrown_weapon,
    "Siege Weapon": siege_weapon,
    "Herbalism": herbalism,
    "Crossbow": crossbow,
    "Concentration": concentration,
    "Dominion Lore": dominion_lore,
    "Enigmatic Wisdom": enigmatic_wisdom,
    "Faerie Lore": faerie_lore,
    "Finesse": finesse,
    "Forest Lore": forest_lore,
    "Infernal Lore": infernal_lore,
    "Magic Lore": magic_lore,
    "Magic Theory": magic_theory,
    "Parma Magica": parma_magica,
    "Penetration": penetration,
}
