"""Charges for Learned Magician, Norse, Slavic, alchemical and runic Hedge Arts."""

from __future__ import annotations

import math

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainterPath, QPainterPathStroker

from ..mark_shapes import (
    circle,
    curve,
    move,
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
from .helpers import closed_circle_path, closed_path, open_path


def tueor() -> QPainterPath:
    """A gatehouse with its portcullis lowered under a braided arch, the
    learned magicians' Technique of warding."""

    def tower(x: float) -> QPainterPath:
        merlons = union_of(rect(x + d, 22, 4, 6) for d in (0, 7.25, 14.5))
        return union(rect(x, 27, 18.5, 66), merlons).subtracted(
            rrect(x + 7, 38, 4.5, 12, 2.2)
        )

    wall = rect(30, 44, 40, 49)
    door = rrect(35, 48, 30, 52, 15).intersected(rect(0, 0, 100, 90))
    lattice = weave(
        [
            *(open_path((x, 40), (x + 50, 90)) for x in range(-8, 70, 13)),
            *(open_path((x, 40), (x - 50, 90)) for x in range(30, 108, 13)),
        ],
        3.8,
        2,
    ).intersected(door)
    spikes = union_of(poly((x - 3, 89), (x + 3, 89), (x, 95)) for x in (40, 50, 60))
    gate = union(tower(12), tower(69.5), wall).subtracted(door)
    return union(gate, lattice, spikes)


def jotnar() -> QPainterPath:
    """The giants' mountains, cut over a braid, for the trollsynir."""
    peaks = poly(
        (8, 74), (24, 40), (32, 50), (50, 14), (62, 38), (70, 30), (92, 74),
    )  # fmt: skip
    snow = poly((50, 14), (58, 30), (52, 26), (46, 32), (42, 28))
    strands: list[QPainterPath] = []
    for sign in (1, -1):
        strands.append(
            open_path(
                *((8 + 2 * i, 82 + sign * 4 * math.sin(i * 0.52)) for i in range(43))
            )
        )
    return union(peaks.subtracted(snow), weave(strands, 3.4, 1.8))


def koldovali_theory() -> QPainterPath:
    """The six-petalled thunder mark carved on Slavic houses, its arcs
    interlaced in a ring."""
    r = 30
    petals = [
        closed_circle_path(
            50 + r * math.cos(math.radians(a)), 50 + r * math.sin(math.radians(a)), r
        )
        for a in range(-90, 270, 60)
    ]
    rosette = weave([*petals, closed_circle_path(50, 50, r)], 3.6, 2).intersected(
        circle(50, 50, r + 2)
    )
    return union(rosette, ring(50, 50, 40, 5), circle(50, 50, 4))


def succurro() -> QPainterPath:
    """The sun rising over a braided horizon, the learned magicians'
    Technique of aid."""
    sun = circle(50, 60, 20).intersected(rect(0, 30, 100, 30))
    rays = union_of(
        rotate(poly((48, 34), (52, 34), (50, 12)), a, 50, 60)
        for a in range(-75, 90, 25)
    )
    horizon = weave(
        [
            open_path(
                *((10 + 2 * i, 66 + sign * 4 * math.sin(i * 0.52)) for i in range(41))
            )
            for sign in (1, -1)
        ],
        3.4,
        1.8,
    )
    lift = union(
        poly((50, 72), (60, 82), (54, 82), (54, 92), (46, 92), (46, 82), (40, 82))
    )
    return union(sun, rays, horizon, lift)


def vulnero() -> QPainterPath:
    """A dagger striking down, a cord wound on its grip and blood falling
    from its point: the learned magicians' Technique of harm."""
    blade = poly((44, 40), (56, 40), (54, 78), (50, 90), (46, 78))
    fuller = rect(49, 44, 2, 30)
    guard = rrect(28, 34, 44, 7, 3)
    grip = rect(45, 12, 10, 22)
    wrap = weave(
        [
            open_path(
                *((50 + k * 5 * math.sin(i * 0.6), 12 + 1.1 * i) for i in range(21))
            )
            for k in (1, -1)
        ],
        2.2,
        1.4,
    )
    pommel = circle(50, 9, 6)
    drops = union(
        circle(34, 82, 3.5), poly((31, 81), (34, 74), (37, 81)),
        circle(66, 70, 3), poly((63.5, 69), (66, 63), (68.5, 69)),
    )  # fmt: skip
    return union(blade.subtracted(fuller), guard, over(wrap, grip), pommel, drops)


def fortunam() -> QPainterPath:
    """Fortune's wheel, its spokes woven through an inner ring and pegs
    standing from its rim."""
    spokes = [
        open_path(
            (50 + 34 * math.cos(math.radians(a)), 50 + 34 * math.sin(math.radians(a))),
            (
                50 + 34 * math.cos(math.radians(a + 180)),
                50 + 34 * math.sin(math.radians(a + 180)),
            ),
        )
        for a in range(0, 180, 45)
    ]
    inner = closed_circle_path(50, 50, 20)
    pegs = union_of(rotate(rrect(47, 4, 6, 10, 2), a) for a in range(22, 382, 45))
    return union(
        ring(50, 50, 38, 6),
        weave([*spokes, inner], 3.6, 2).intersected(circle(50, 50, 33)),
        pegs,
        ring(50, 50, 8, 4),
    )


def magicam() -> QPainterPath:
    """An amulet on its cord, two squares interlaced in its face: the
    learned magicians' Form of magic itself."""
    face = ring(50, 56, 32, 5)

    def square(turn: float) -> QPainterPath:
        return closed_path(
            [
                (
                    50 + 22 * math.cos(math.radians(turn + 90 * i)),
                    56 + 22 * math.sin(math.radians(turn + 90 * i)),
                )
                for i in range(4)
            ]
        )

    star_ = weave([square(0), square(45)], 3.6, 2)
    cord = stroke(curve((30, 32), (50, -10), (70, 32)), 3)
    loop = ring(50, 22, 5, 2.4)
    return union(face, star_, circle(50, 56, 4), over(loop, cord))


def salutem() -> QPainterPath:
    """A pomegranate, crowned and open to show its seeds, with its leaves:
    the learned magicians' Form of health."""
    fruit = circle(50, 56, 30)
    crown = poly((40, 30), (38, 18), (45, 24), (50, 14), (55, 24), (62, 18), (60, 30))
    opening = rotate(vesica(50, 58, 34, 26), 90, 50, 58)
    seeds = union_of(
        circle(50 + dx, 58 + dy, 2.4)
        for dx, dy in (
            (0, -10),
            (-5, -3),
            (5, -3),
            (0, 4),
            (-5, 11),
            (5, 11),
            (0, 18),
            (-8, 4),
            (8, 4),
        )
    )
    leaves = union(
        rotate(vesica(32, 26, 20, 8), 40, 32, 26),
        rotate(vesica(68, 26, 20, 8), 140, 68, 26),
    )
    return union(
        fruit.subtracted(opening).united(seeds.intersected(opening)), crown, leaves
    )


def mythic_alchemy() -> QPainterPath:
    """Mercury's sign, the quick spirit of alchemy, between the sun and
    the moon."""
    horns = ring(50, 16, 13, 4.5).intersected(rect(30, 16, 40, 20))
    body = ring(50, 44, 16, 5)
    cross = union(rect(47, 60, 6, 30), rect(38, 72, 24, 6))
    sun = union(ring(16, 44, 9, 3), circle(16, 44, 2.6))
    moon = circle(84, 44, 9).subtracted(circle(88, 41, 8))
    return union(horns, body, circle(50, 44, 4), cross, sun, moon)


def rune_magic() -> QPainterPath:
    """A rune stone, a serpent band running round its face and a bind
    rune at its heart."""
    stone = QPainterPath()
    stone.moveTo(22, 92)
    stone.lineTo(20, 40)
    stone.cubicTo(20, 10, 80, 10, 80, 40)
    stone.lineTo(78, 92)
    stone.closeSubpath()
    band_line = QPainterPath()
    band_line.moveTo(30, 92)
    band_line.lineTo(28, 42)
    band_line.cubicTo(28, 20, 72, 20, 72, 42)
    band_line.lineTo(70, 88)
    band_line.quadTo(60, 80, 50, 88)
    cut = stroke(band_line, 7).subtracted(stroke(band_line, 2.4))
    bind = scaled(
        _rune(
            ((50, 12), (50, 88)),
            ((50, 12), (72, 30)),
            ((50, 34), (72, 52)),
            ((50, 12), (28, 30)),
        ),
        0.42,
        50,
        50,
    )
    return stone.subtracted(cut).subtracted(move(bind, 0, 4))


def _rune(*staves: tuple[tuple[float, float], ...]) -> QPainterPath:
    """A rune cut as strokes of even width, each stave a run of points."""
    path = QPainterPath()
    for points in staves:
        path.moveTo(*points[0])
        for point in points[1:]:
            path.lineTo(*point)
    stroker = QPainterPathStroker()
    stroker.setWidth(9)
    stroker.setCapStyle(Qt.PenCapStyle.FlatCap)
    stroker.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    return stroker.createStroke(path).simplified()


#: The strokes of the Elder Futhark, in a box from 12 to 88 high: each
#: rune is a run of staves, each stave a run of points.
RUNES: dict[str, tuple[tuple[tuple[float, float], ...], ...]] = {
    "Fehu": (((36, 12), (36, 88)), ((36, 34), (64, 14)), ((36, 56), (64, 36))),
    "Uruz": (((34, 88), (34, 12), (66, 34), (66, 88)),),
    "Thurisaz": (((38, 12), (38, 88)), ((38, 30), (62, 50), (38, 70))),
    "Ansuz": (((36, 12), (36, 88)), ((36, 12), (64, 32)), ((36, 34), (64, 54))),
    "Raido": (((36, 88), (36, 12), (62, 31), (36, 50), (64, 88)),),
    "Kauno": (((60, 36), (40, 50), (60, 64)),),
    "Gebo": (((28, 18), (72, 82)), ((72, 18), (28, 82))),
    "Wunjo": (((38, 88), (38, 12), (62, 31), (38, 50)),),
    "Hagalaz": (((32, 12), (32, 88)), ((68, 12), (68, 88)), ((32, 36), (68, 62))),
    "Naudiz": (((50, 12), (50, 88)), ((36, 38), (64, 60))),
    "Isa": (((50, 12), (50, 88)),),
    "Jera": (((48, 16), (28, 34), (48, 52)), ((52, 48), (72, 66), (52, 84))),
    "Ihwaz": (((50, 12), (50, 88)), ((50, 12), (66, 28)), ((50, 88), (34, 72))),
    "Perth": (
        ((34, 12), (34, 88)),
        ((34, 12), (50, 30), (66, 12)),
        ((34, 88), (50, 70), (66, 88)),
    ),
    "Algiz": (((50, 12), (50, 88)), ((50, 42), (30, 16)), ((50, 42), (70, 16))),
    "Sowilo": (((62, 12), (38, 40), (62, 60), (38, 88)),),
    "Tiwaz": (((50, 12), (50, 88)), ((28, 36), (50, 12), (72, 36))),
    "Berkanan": (
        ((36, 12), (36, 88)),
        ((36, 12), (62, 31), (36, 50), (62, 69), (36, 88)),
    ),
    "Ehwaz": (((30, 88), (30, 12), (50, 36), (70, 12), (70, 88)),),
    "Mannaz": (
        ((30, 12), (30, 88)),
        ((70, 12), (70, 88)),
        ((30, 12), (70, 46)),
        ((70, 12), (30, 46)),
    ),
    "Laguz": (((40, 12), (40, 88)), ((40, 12), (64, 34))),
    "Ingwaz": (((50, 34), (66, 50), (50, 66), (34, 50), (50, 34)),),
    "Dagaz": (
        ((28, 16), (28, 84)),
        ((72, 16), (72, 84)),
        ((28, 16), (72, 84)),
        ((72, 16), (28, 84)),
    ),
    "Othila": (((50, 12), (28, 38), (66, 88)), ((50, 12), (72, 38), (34, 88))),
    # The Saxon runes of Thrice-Told Tales, as the Anglo-Saxon futhorc draws them.
    "Ac": (
        ((50, 12), (50, 88)),
        ((50, 12), (70, 30)),
        ((50, 34), (70, 52)),
        ((50, 34), (30, 52)),
    ),
    "Æsc": (((50, 12), (50, 88)), ((50, 12), (70, 30), (70, 18)), ((50, 34), (70, 52))),
    "Yr": (((34, 88), (34, 12), (66, 34), (66, 88)), ((50, 23), (50, 88))),
    "Ear": (
        ((50, 12), (50, 88)),
        ((30, 34), (50, 12), (70, 34)),
        ((30, 58), (50, 36), (70, 58)),
    ),
    "Gar": (((28, 18), (72, 82)), ((72, 18), (28, 82)), ((50, 8), (50, 92))),
    "Calc": (((50, 12), (50, 88)), ((50, 58), (30, 84)), ((50, 58), (70, 84))),
    "Cweorth": (
        ((50, 12), (50, 88)),
        ((50, 58), (30, 84)),
        ((50, 58), (70, 84)),
        ((30, 16), (50, 40), (70, 16)),
    ),
    "Stan": (((50, 48), (50, 88)), ((50, 12), (70, 30), (50, 48), (30, 30), (50, 12))),
    "Ior": (((50, 12), (50, 88)), ((30, 30), (70, 70)), ((70, 30), (30, 70))),
}


def rune(name: str) -> QPainterPath:
    return _rune(*RUNES[name])


LEARNED_AND_RUNE_MARKS: dict[str, Charge] = {
    "Tueor": tueor,
    "Jotnar": jotnar,
    "Koldovali Theory": koldovali_theory,
    "Succurro": succurro,
    "Vulnero": vulnero,
    "Fortunam": fortunam,
    "Magicam": magicam,
    "Salutem": salutem,
    "Mythic Alchemy": mythic_alchemy,
    "Rune Magic": rune_magic,
}
