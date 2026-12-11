"""A covenant's work of shaping the land by magic: an island raised from
the sea in the way Transforming Mythic Europe's Island of the Magicians
describes (a stone wall jacketing an infill of earth, then its surface
life and its wards). Only the design is kept; the Rituals it needs, their
levels and vis, and what the land is worth are rules.land_shaping's, and
the Rituals cast so far are the magi's Progress records (kind
LAND_KIND, named for the project).

Transforming Mythic Europe pp. 54-67, 71-77.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Final, Literal, get_args

from ..shapes import limit
from .common import COUNT_LIMIT, known_fields

#: A forest's trees count higher than any other number here (TME p. 62).
TREE_LIMIT: Final = 1000 * COUNT_LIMIT

#: The Progress records a season of shaping the land keeps: one Ritual of
#: the project cast is a point.
LAND_KIND = "land_shaping"

#: The outer wall's shapes (TME pp. 55-56). A tall cylinder is the open
#: cylinder with a higher wall.
RING: Final = "Open-ended cylinder"
SQUARE: Final = "Open-ended rectangular prism"
SOLID: Final = "Solid stone cylinder"
LandShape = Literal[
    "Open-ended cylinder", "Open-ended rectangular prism", "Solid stone cylinder"
]
SHAPES: tuple[LandShape, ...] = get_args(LandShape)

#: What the wall is made of (TME pp. 58-59): wood and animal bone are as
#: hard to make as stone, human bone as base metal.
STONE: Final = "Stone"
BASE_METAL: Final = "Base metal"
PRECIOUS_METAL: Final = "Precious metal"
WOOD: Final = "Wood"
ANIMAL_BONE: Final = "Animal bone"
HUMAN_BONE: Final = "Human bone"
WallMaterial = Literal[
    "Stone", "Base metal", "Precious metal", "Wood", "Animal bone", "Human bone"
]
WALL_MATERIALS: tuple[WallMaterial, ...] = get_args(WallMaterial)

#: What fills the space the wall encloses (TME p. 59): soil (topsoil over
#: rubbish) or clay, both as easy as dirt, or stone.
SOIL: Final = "Soil or clay"
STONE_FILL: Final = "Stone"
LandFill = Literal["Soil or clay", "Stone"]
FILLS: tuple[LandFill, ...] = get_args(LandFill)

#: The wall's ornaments and defences, by key (TME pp. 56-57): what each
#: adds is rules.land_shaping.WALL_FEATURES'.
FEATURE_KEYS: tuple[str, ...] = (
    "crenellations",
    "fire_step",
    "machicolations",
    "hoardings",
    "sea_gate",
    "statuary",
)


def _whole(value: Any, what: str, least: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < least:
        raise ValueError(f"{what} should be a whole number of at least {least}.")
    return value


def _one_of(value: Any, allowed: tuple[str, ...], what: str) -> str:
    text = str(value)
    if text not in allowed:
        raise ValueError(f"{what}: {text!r} is not one of {', '.join(allowed)}.")
    return text


@dataclass
class LandProject:
    """One work of shaping the land: the island's shape and size (its
    diameter, or a square's side, in miles), its wall, its fill, its
    surface life (grassland over all of it, a forest of so many trees), its
    wards (an Aegis of the Hearth of the level chosen, and the island-wide
    Boundary spells by name), whether its land is highly fertile, and the
    manors already settled on it."""

    id: str
    name: str
    shape: LandShape = RING
    across_miles: float = field(default=3.0, metadata=limit(COUNT_LIMIT))
    wall_height: int = field(default=30, metadata=limit(COUNT_LIMIT))
    wall_thickness: int = field(default=2, metadata=limit(COUNT_LIMIT))
    wall_material: WallMaterial = STONE
    #: FEATURE_KEYS chosen for the wall.
    features: list[str] = field(default_factory=list)
    #: A Muto requisite gives the wall an unnatural property (TME p. 58).
    unnatural: bool = False
    #: The troupe's option capping complexity at three magnitudes (p. 56).
    cap_complexity: bool = False
    fill: LandFill = SOIL
    #: Several kinds of stone in a stone fill (+1 magnitude, p. 60).
    mixed_stone: bool = False
    #: An ablative slope of earth at the wall's foot (p. 56).
    slope: bool = True
    grassland: bool = True
    forest_trees: int = field(default=0, metadata=limit(TREE_LIMIT))
    #: The Aegis of the Hearth's level before the island's size (0: none).
    aegis: int = field(default=0, metadata=limit(COUNT_LIMIT))
    #: The Boundary spells of pp. 71-77 cast over the island, by name.
    boundary_spells: list[str] = field(default_factory=list)
    fertile: bool = False
    manors_settled: int = field(default=0, metadata=limit(COUNT_LIMIT))
    notes: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LandProject:
        if not isinstance(data, dict):
            raise ValueError(f"A land project should be a mapping, not {data!r}.")
        d = dict(data)
        what = f"The land project {d.get('name')!r}"
        if not d.get("id") or not str(d.get("name") or "").strip():
            raise ValueError(f"{what} needs an id and a name.")
        across = d.get("across_miles", 3.0)
        if isinstance(across, bool) or not isinstance(across, (int, float)):
            raise ValueError(f"{what}'s size should be a number of miles.")
        if across <= 0:
            raise ValueError(f"{what}'s size should be more than nothing.")
        d["across_miles"] = float(across)
        for key, least in (
            ("wall_height", 1),
            ("wall_thickness", 1),
            ("forest_trees", 0),
            ("aegis", 0),
            ("manors_settled", 0),
        ):
            if key in d:
                d[key] = _whole(d[key], f"{what}'s {key.replace('_', ' ')}", least)
        features = d.get("features") or []
        if not isinstance(features, list):
            raise ValueError(f"{what}'s wall features should be a list.")
        d["features"] = [
            _one_of(f, FEATURE_KEYS, f"{what}'s wall features") for f in features
        ]
        spells = d.get("boundary_spells") or []
        if not isinstance(spells, list):
            raise ValueError(f"{what}'s Boundary spells should be a list.")
        d["boundary_spells"] = list(spells)
        return cls(**known_fields(cls, d))
