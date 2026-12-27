"""Charges for Rival Magic: Muspelli and Soqotran traditions."""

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
    stroke,
    union,
    union_of,
    vesica,
    weave,
)
from . import Charge
from .helpers import open_path


def sjonhverfing() -> QPainterPath:
    """An eye, a veil falling over it: the sight deceived."""
    eye = vesica(50, 60, 70, 34).subtracted(vesica(50, 60, 56, 22))
    iris = circle(50, 60, 9).subtracted(circle(50, 60, 3.4))
    veil = poly(
        (8, 14),
        (92, 14),
        (92, 40),
        (78, 50),
        (64, 42),
        (50, 50),
        (36, 42),
        (22, 50),
        (8, 40),
    )
    return union(eye.united(iris).subtracted(veil.translated(0, 2)), veil)


def spadomur() -> QPainterPath:
    """A bowl of still water, an eye seen in its surface."""
    bowl = circle(50, 50, 38).intersected(rect(0, 56, 100, 44))
    surface = ellipse(14, 48, 72, 16).subtracted(ellipse(18, 51, 64, 10))
    seen = (
        vesica(50, 34, 40, 18)
        .subtracted(vesica(50, 34, 30, 10))
        .united(circle(50, 34, 4))
    )
    return union(bowl.subtracted(ellipse(14, 48, 72, 16)), surface, seen)


def storms_eye() -> QPainterPath:
    """A storm turning about its still eye."""
    arms = union_of(
        rotate(stroke(curve((50, 50), (80, 46), (84, 16)), 8), a, 50, 50)
        for a in (0, 90, 180, 270)
    )
    return union(
        arms.subtracted(circle(50, 50, 13)), ring(50, 50, 10, 3.4), circle(50, 50, 3.4)
    )


def threads_of_fate() -> QPainterPath:
    """A spindle, three threads twisted from it."""
    spindle = union(bar(50, 40, 50, 94, 4), ellipse(36, 74, 28, 10))
    threads = weave(
        [
            open_path(
                *((50 + 14 * math.sin(i * 0.3 + p), 40 - i * 1.0) for i in range(36))
            )
            for p in (0, 2.1, 4.2)
        ],
        2.6,
        1.2,
    )
    return union(spindle, threads)


def valgaldrar() -> QPainterPath:
    """The gallows, from which Odin learned the speech of the dead."""
    post = rect(24, 12, 8, 80)
    beam = rect(20, 12, 62, 8)
    brace = bar(28, 40, 52, 16, 5)
    rope = rect(70, 20, 3, 26)
    noose = ring(71.5, 54, 8, 3)
    ground = rrect(12, 88, 34, 6, 2)
    return union(post, beam, brace, rope, noose, ground)


def wildfire() -> QPainterPath:
    """Fire running along the ground, catching as it goes."""
    return union(
        flame(24, 88, 18, 30),
        flame(48, 88, 24, 48),
        flame(74, 88, 28, 70),
        rect(10, 88, 80, 4),
    )


def winters_breath() -> QPainterPath:
    """A frame drum, a snowflake on its skin."""
    drum = ring(50, 50, 38, 6)
    flake = union_of(
        rotate(
            union(
                rect(48.5, 22, 3, 28),
                bar(50, 30, 43, 24, 2.4),
                bar(50, 30, 57, 24, 2.4),
            ),
            a,
        )
        for a in range(0, 360, 60)
    )
    return union(drum, flake)


def aloe_magic() -> QPainterPath:
    """An aloe, its thick spined leaves rising in a rosette."""
    leaves = union_of(
        rotate(rotate(vesica(50, 50, 70, 13), 90, 50, 50), a, 50, 86)
        for a in (-50, -25, 0, 25, 50)
    )
    spines = union_of(
        rotate(rect(46, 30 + 10 * i, 2, 2), a, 50, 86)
        for a in (-50, -25, 25, 50)
        for i in range(3)
    )
    return union(leaves.subtracted(spines), rrect(30, 84, 40, 8, 3))


def cinnabar_magic() -> QPainterPath:
    """A cluster of cinnabar crystals."""

    def crystal(x: float, y: float, w: float, h: float, a: float):
        return rotate(
            poly(
                (x - w / 2, y),
                (x - w / 2, y - h),
                (x, y - h - w / 2),
                (x + w / 2, y - h),
                (x + w / 2, y),
            ),
            a,
            x,
            y,
        )

    facets = union(
        crystal(50, 86, 16, 56, 0),
        crystal(36, 86, 13, 38, -25),
        crystal(66, 86, 13, 42, 22),
        crystal(24, 88, 10, 22, -45),
        crystal(78, 88, 10, 24, 45),
    )
    edge = rect(49.4, 30, 1.2, 56)
    return union(facets.subtracted(edge), rrect(16, 84, 68, 8, 3))


def myrrh_magic() -> QPainterPath:
    """A myrrh twig, its resin weeping in tears."""
    twig = union(
        stroke(curve((14, 82), (44, 52), (86, 20)), 4.5),
        stroke(curve((44, 52), (56, 56), (66, 66)), 3),
    )
    thorns = union_of(
        bar(x, y, x + 6, y - 6, 2) for x, y in ((28, 68), (60, 38), (72, 30))
    )
    tears = union(
        *(
            union(
                circle(x, y, 5), poly((x - 4.4, y - 2), (x, y - 12), (x + 4.4, y - 2))
            )
            for x, y in ((36, 76), (70, 80), (54, 30))
        )
    )
    return union(twig, thorns, tears)


def olibanum_magic() -> QPainterPath:
    """The winged serpent that guards the frankincense tree, its smoke
    rising."""
    trunk = union(rect(46, 40, 8, 50), bar(50, 52, 30, 34, 4), bar(50, 48, 70, 30, 4))
    pts = [(50 + 14 * math.sin(i * 0.55), 88 - i * 1.6) for i in range(34)]
    serpent = stroke(open_path(*pts), 4.4)
    head = circle(*pts[-1], 5)
    smoke = union(
        stroke(curve((30, 30), (24, 20), (30, 8)), 2.6),
        stroke(curve((70, 26), (76, 16), (70, 6)), 2.6),
    )
    return union(over(union(serpent, head), trunk, 2), smoke)


RIVAL_NORTHERN_SOQOTRAN_MARKS: dict[str, Charge] = {
    "Sjonhverfing": sjonhverfing,
    "Spadomur": spadomur,
    "Storm's Eye": storms_eye,
    "Threads of Fate": threads_of_fate,
    "Valgaldrar": valgaldrar,
    "Wildfire": wildfire,
    "Winter's Breath": winters_breath,
    "Aloe Magic": aloe_magic,
    "Cinnabar Magic": cinnabar_magic,
    "Myrrh Magic": myrrh_magic,
    "Olibanum Magic": olibanum_magic,
}
