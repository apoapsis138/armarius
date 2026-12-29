"""The charge cut out of each ability's mark, and one for each category (for
an ability without its own).

Each charge is drawn in the 100 x 100 box of mark_shapes; marks.py scales
every one to the same size, so a charge only needs the right proportions.
Each Ability name belongs to one family; duplicates fail when the charge
registry first loads. The twelve per-family charge modules load lazily on
first mark lookup so starting the desktop does not import them.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

from PySide6.QtGui import QPainterPath

from .. import artwork
from .charges import Charge
from .mark_shapes import (
    bar,
    book_closed,
    circle,
    flame,
    line,
    move,
    poly,
    rect,
    ring,
    rotate,
    rrect,
    star,
    union,
    union_of,
)

__all__ = [
    "CATEGORIES",
    "DETAILS",
    "IMAGES",
    "Charge",
    "academic",
    "all_marks",
    "arcane",
    "general",
    "hedge_art",
    "is_plain",
    "is_shared_scale",
    "martial",
    "rune",
    "supernatural",
]


# -- Categories, for an ability without its own mark --


def general() -> QPainterPath:
    """A ring and a centre point."""
    return union(ring(50, 50, 32, 7), circle(50, 50, 9))


def academic() -> QPainterPath:
    """A closed book with bands across its cover."""
    return book_closed(
        union(
            rect(34, 30, 32, 5),
            rect(34, 64, 32, 5),
            poly((50, 40), (58, 50), (50, 60), (42, 50)),
        )
    )


def martial() -> QPainterPath:
    """Two swords crossed."""
    sword = union(
        poly((50, 8), (54, 16), (54, 62), (46, 62), (46, 16)),
        rect(38, 62, 24, 5),
        rect(47, 67, 6, 12),
        circle(50, 82, 4),
    )
    return union(rotate(sword, 35), rotate(sword, -35))


def arcane() -> QPainterPath:
    """A pentacle in a ring."""
    corners = [
        (
            50 + 30 * math.cos(math.radians(-90 + i * 144)),
            50 + 30 * math.sin(math.radians(-90 + i * 144)),
        )
        for i in range(6)
    ]
    return union(ring(50, 50, 36, 4), line(*corners, w=4))


def supernatural() -> QPainterPath:
    """An eight-pointed star."""
    return union(star(8, 34, 14), circle(50, 50, 10)).subtracted(circle(50, 50, 5))


def hedge_art() -> QPainterPath:
    """A cauldron over its fire."""
    pot = union(
        circle(50, 46, 28).intersected(rect(20, 40, 60, 34)),
        rrect(18, 36, 64, 8, 3),
        bar(30, 70, 26, 80, 4),
        bar(70, 70, 74, 80, 4),
    )
    fire = union(
        move(flame(0, 0, 10, 14), 40, 92),
        move(flame(0, 0, 12, 16), 50, 92),
        move(flame(0, 0, 10, 14), 60, 92),
    )
    return union(pot, fire)


def _merge_marks(*groups: Mapping[str, Charge]) -> dict[str, Charge]:
    merged: dict[str, Charge] = {}
    for group in groups:
        for name, charge in group.items():
            if name in merged:
                raise ValueError(f"duplicate mark charge: {name!r}")
            merged[name] = charge
    return merged


#: Charges built from lines, or too slender, for the engraved second line
#: a large mark draws just inside a broad charge's edge (runes added on load).
_PLAIN_BASE = {
    "Animal Handling", "Animal Ken", "Arcane", "Bargain", "Brawl", "Chirurgy", "Code of Hermes",
    "Dowsing", "Elementalist Air", "Elementalist Earth", "Elementalist Fire",
    "Elementalist Water", "Elementalist Refining", "Enigmatic Wisdom", "Entrancement", "Faerie Magic", "Finesse",
    "Font of Knowledge", "Great Weapon", "Gruagach Vision", "Heartbeast", "Hex", "Hunt", "Induction", "Intrigue",
    "Judaic Lore", "Kabbalah", "Legerdemain", "Magic Lore", "Magic Sensitivity", "Merkavah",
    "Music", "Mythic Herbalism", "Persona", "Pictish", "Premonitions", "Sense Holiness and Unholiness",
    "Shapeshifter", "Summon Animals", "Swim", "Thrown Weapon", "Whistle Up The Wind",
    "Chthonic Magic", "Consumption", "Debauchery",
    "Siege Weapon",
}  # fmt: skip

_loaded_marks: dict[str, Charge] | None = None
_loaded_runes: set[str] | None = None


def _ensure_loaded() -> tuple[dict[str, Charge], set[str]]:
    global _loaded_marks, _loaded_runes
    if _loaded_marks is not None and _loaded_runes is not None:
        return _loaded_marks, _loaded_runes
    # start-up: load the 12 per-family ability charge modules only on first mark use.
    from .charges.ancient_hunters import ANCIENT_HUNTERS_MARKS
    from .charges.core import CORE_MARKS
    from .charges.faerie import FAERIE_MARKS
    from .charges.general import GENERAL_MARKS, music
    from .charges.hedge_traditions import HEDGE_TRADITION_MARKS, pictish
    from .charges.holy import HOLY_MARKS
    from .charges.infernal import INFERNAL_MARKS
    from .charges.learned_and_runes import LEARNED_AND_RUNE_MARKS, RUNES, jotnar, rune
    from .charges.regional import REGIONAL_MARKS
    from .charges.rival_classical import RIVAL_CLASSICAL_MARKS
    from .charges.rival_northern_soqotran import RIVAL_NORTHERN_SOQOTRAN_MARKS
    from .charges.supernatural import (
        SUPERNATURAL_MARKS,
        curse_throwing,
        hex_,
        second_sight,
    )

    _loaded_marks = _merge_marks(
        GENERAL_MARKS,
        CORE_MARKS,
        SUPERNATURAL_MARKS,
        HEDGE_TRADITION_MARKS,
        LEARNED_AND_RUNE_MARKS,
        FAERIE_MARKS,
        HOLY_MARKS,
        INFERNAL_MARKS,
        REGIONAL_MARKS,
        RIVAL_CLASSICAL_MARKS,
        RIVAL_NORTHERN_SOQOTRAN_MARKS,
        ANCIENT_HUNTERS_MARKS,
        {
            "Animal Resistance": hedge_art,
            "Aquam Resistance": hedge_art,
            "Auram Resistance": hedge_art,
            "Corpus Resistance": hedge_art,
            "Herbam Resistance": hedge_art,
            "Ignem Resistance": hedge_art,
            "Imaginem Resistance": hedge_art,
            "Mentem Resistance": hedge_art,
            "Terram Resistance": hedge_art,
            "Vim Resistance": hedge_art,
            "Yfel-galdor": music,
            "Mal-galdor": music,
            "Hug-galdor": music,
            "Sig-galdor": music,
            "Lim-galdor": music,
            "Biarg-galdor": music,
            "Orlog-galdor": music,
            "Svart-galdor": music,
            "Ol-galdor": music,
            "Brun-galdor": music,
            "Galdor Wisdom": pictish,
            "Hamfarir": second_sight,
            "Potency": hex_,
            "Curse": curse_throwing,
            "Jotunn Affinity with Earth": jotnar,
            "(Magic) Summoning": hedge_art,
        },
        {name: (lambda name=name: rune(name)) for name in RUNES},
    )
    _loaded_runes = set(RUNES)
    return _loaded_marks, _loaded_runes


def all_marks() -> Mapping[str, Charge]:
    """Each ability's charge, by its name, loaded on first call."""
    marks, _ = _ensure_loaded()
    return marks


def is_plain(name: str) -> bool:
    """Whether `name`'s charge skips the engraved second line."""
    if name in _PLAIN_BASE:
        return True
    _, runes = _ensure_loaded()
    return name in runes


def is_shared_scale(name: str) -> bool:
    """Whether `name`'s charge is drawn at the shared rune scale."""
    _, runes = _ensure_loaded()
    return name in runes


def rune(name: str) -> QPainterPath:
    """The rune charge called `name`."""
    # start-up: load rune strokes only when drawing a rune mark.
    from .charges.learned_and_runes import rune as _rune

    return _rune(name)


#: The mark of each category, for an ability without its own.
CATEGORIES: dict[str, Charge] = {
    "General": general,
    "Academic": academic,
    "Martial": martial,
    "Arcane": arcane,
    "Supernatural": supernatural,
    "Hedge Art": hedge_art,
}

#: Marks taken from a released emblem rather than drawn: the Order of
#: Hermes's sigil, the same artwork as the app icon.
IMAGES = {"Code of Hermes": artwork.SIGIL}


def _brawl_detail() -> QPainterPath:
    """Each cudgel's bound grip and the grain of its head."""
    one = union(
        line((46.5, 74), (53.5, 74), w=1.2),
        line((46.5, 78), (53.5, 78), w=1.2),
        line((48, 22), (49, 44), w=1.1),
        line((53, 26), (52.5, 40), w=1.1),
    )
    return union(rotate(one, 34, 50, 64), rotate(one, -34, 50, 64))


#: Lines engraved back into a charge in the block's colour, drawn only on
#: a large mark: a quill's barbs, a book's text, a crown's jewels.
DETAILS: dict[str, Charge] = {
    "Adjuration": lambda: union(
        line((32, 62), (68, 62), w=1.4), line((31, 56), (69, 56), w=1.2)
    ),
    "Blessing": lambda: line((44, 46), (44, 78), w=1.1),
    "Bows": lambda: union(line((14, 46), (20, 46)), line((14, 54), (20, 54))),
    "Brawl": _brawl_detail,
    "Carouse": lambda: line((28, 32), (72, 32), w=1.2),
    "Charm": lambda: union_of(
        rotate(line((50, 43), (50, 30), w=1.3), a) for a in range(0, 360, 72)
    ),
    "Corpse Magic": lambda: line((36, 64), (64, 36), w=1.3),
    "Craft": lambda: union(line((34, 24), (34, 40)), line((66, 24), (66, 40))),
    "Dead Language": lambda: rotate(
        union_of(
            line((26 + 8 * i, 50), (32 + 8 * i, 44 if i % 2 else 56), w=1.4)
            for i in range(6)
        ),
        -50,
    ),
    "Faerie Lore": lambda: union(
        line((44, 56), (46, 82), w=1.2), line((56, 56), (54, 82), w=1.2)
    ),
    "Folk Ken": lambda: line((58, 22), (58, 38), w=1.2),
    "Leadership": lambda: union(
        circle(36, 63, 3), circle(50, 63, 3), circle(64, 63, 3)
    ),
    "Living Language": lambda: union(
        line((52, 36), (52, 62), w=2.4),
        line((58, 36), (58, 62), w=2.4),
        line((36, 36), (36, 62), w=1.2),
    ),
    "Medicine": lambda: line((30, 62), (70, 62)),
    "Organization Lore": lambda: union(
        line((36, 26), (64, 26), w=1.2), line((36, 42), (60, 42), w=1.2)
    ),
    "Church Lore": lambda: union(
        line((36, 26), (64, 26), w=1.2), line((36, 42), (60, 42), w=1.2)
    ),
    "Parma Magica": lambda: line((30, 34), (70, 34)),
    "Single Weapon": lambda: line((50, 26), (50, 60), w=1.6),
    "Survival": lambda: flame(50, 66, 16, 26).subtracted(flame(50, 66, 10, 16)),
    "Teaching": lambda: union(
        *(line((22, 37 + 5 * i), (44, 39 + 5 * i), w=1.1) for i in range(3)),
        *(line((56, 39 + 5 * i), (78, 37 + 5 * i), w=1.1) for i in range(3)),
    ),
}
