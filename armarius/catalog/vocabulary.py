"""The closed sets of words catalog data is written in."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Literal, get_args

from ..records import ARTS, CHARACTERISTICS, FORMS, SUPERNATURAL_REALMS, TECHNIQUES

#: The furthest an Ease Factor may be from 0. The book has no limit; this keeps
#: a mistyped number from being used.
MOST_EASE_FACTOR: Final = 1000


TotalKind = Literal[
    "soak",
    "protection",
    "burden",
    "attack",
    "defense",
    "formulaic_casting",
    "art",
    "ability",
    "characteristic",
    "size",
    "characteristic_points",
    "confidence_score",
    "confidence_points",
    "creation_xp",
    "creation_yearly_xp",
    "creation_ability_cap",
    "specialty_bonus",
    "starting_spell_limit",
    "lab_total",
    "virtue_points",
    "flaw_points",
    "every_roll",
    "stress_roll",
    "personality",
    "fatigue_roll",
    "fatigue_penalty",
    "wound_penalty",
    "recovery",
    "seasons_of_work",
    "seasons_of_worship",
    "source_quality",
    "advancement_total",
    "experience_gained",
    "vis_to_study",
]


#: What a season's study is worked out in, in the book's three steps (DE p. 376).
STUDY_TOTALS: Final[frozenset[TotalKind]] = frozenset(
    {"source_quality", "advancement_total", "experience_gained"}
)


#: What experience may come of in a season (DE pp. 376-378). `writing` teaches
#: nobody: it is what an author gives the Quality of a book (DE p. 379).
StudySource = Literal[
    "exposure",
    "adventure",
    "practice",
    "training",
    "worship",
    "teaching",
    "reading",
    "vis",
    "writing",
]


#: Whose study an entry changes: its holder's own, or that of whoever learns
#: from them or from a book they wrote.
StudyRole = Literal["learner", "teacher"]
#: The sources that somebody else gives.
TAUGHT_SOURCES: Final[frozenset[StudySource]] = frozenset(
    {"training", "teaching", "reading", "writing"}
)


#: `score` is what a rule's own formula is worked from, as a Casting Score is,
#: and `total` what that formula makes of it (DE p. 214).
ModifierAim = Literal["total", "botch_dice", "score"]


#: How a ratio changes a whole total: to that much of it, rounded down, or by
#: that much more, rounded up (DE pp. 6, 69, 91, 125).
RatioChange = Literal["multiply", "increase"]


#: What is added to any roll made, or to any made with a stress die, whatever
#: else it is a roll of (DE pp. 115, 130).
ROLL_TOTALS: Final[frozenset[TotalKind]] = frozenset({"every_roll", "stress_roll"})


#: The totals that keep apart what is added to the score and to the total.
SCORED_TOTALS: Final[frozenset[TotalKind]] = frozenset({"formulaic_casting"})


#: The totals whose rule works a ratio. Another joins once its rule does, so no
#: entry can ask for one that would go unheeded.
RATIO_TOTALS: Final[frozenset[TotalKind]] = frozenset(
    {"soak", "formulaic_casting", "lab_total", "vis_to_study", *STUDY_TOTALS}
)


#: Those that add Arts, so a ratio may be of the ones that add a certain Art.
ART_TOTALS: Final[frozenset[TotalKind]] = frozenset({"formulaic_casting", "lab_total"})


#: Those no amount is added to by what a character holds.
RATIO_ONLY: Final[frozenset[TotalKind]] = frozenset({"lab_total", "vis_to_study"})


#: The most either number of a ratio may be. The books print none past 10.
MOST_IN_RATIO: Final[int] = 10


#: Bounds a single `botch_dice` Modifier at load so a pack cannot ask the roll
#: engine to throw an unbounded number of botch dice.
MOST_BOTCH_MODIFIER: Final[int] = 100


#: The kinds of total worked out once for each creation stage, whose target is
#: the stage's catalog id.
STAGE_TOTALS: Final[frozenset[TotalKind]] = frozenset(
    {"creation_xp", "creation_yearly_xp"}
)


AbilityType = Literal[
    "general",
    "academic",
    "arcane",
    "martial",
    "spell_mastery",
    "supernatural",
]


ABILITY_TYPES: Final[tuple[AbilityType, ...]] = get_args(AbilityType)


#: How a weapon is used. A shield is one to defend with (DE pp. 400-401).
WeaponType = Literal["melee", "missile", "shield"]
WEAPON_TYPES: Final[tuple[WeaponType, ...]] = get_args(WeaponType)


#: What a piece of gear costs, in the book's words (DE pp. 400-401).
CostClass = Literal["inexpensive", "standard", "expensive"]
COST_CLASSES: Final[tuple[CostClass, ...]] = get_args(CostClass)


ArtKind = Literal["technique", "form"]


VirtueKind = Literal["virtue", "flaw"]


#: How a Hermetic House titles its head (DE pp. 13-17); empty when none is named.
LeaderTitle = Literal["", "Prima", "Primus", "Prima / Primus"]

#: The three open slot keys of House Ex Miscellanea that a magical tradition
#: may answer (DE pp. 46, 243-245).
HouseSlotKey = Literal["minor_virtue", "major_virtue", "major_flaw"]
HOUSE_SLOT_KEYS: Final[tuple[HouseSlotKey, ...]] = get_args(HouseSlotKey)


#: The structural rules an entry may name; `rules/structural.py` holds each.
HandlerName = Literal["lowest_art_again"]


#: A way of working magic that a character may be trained in;
#: `rules/traditions.py` holds the rule each has for who may work it.
Tradition = Literal["hermetic_magic"]


#: What a held entry may stop its holder doing, though their training allows it.
Barrable = Literal[
    Tradition,
    "improving_arts",
    "parma_magica",
    "studying_arts_alone",
    "reading_latin",
]


#: The kinds of being a Virtue or Flaw may be about (DE p. 139).
BeingKind = Literal[
    "mundane_humans",
    "animals",
    "divine_beings",
    "faeries",
    "demons",
    "magical_creatures",
]


#: How others feel The Gift, first as most have it, or what is like it.
GiftManner = Literal[
    "the_gift",
    "gentle_gift",
    "blatant_gift",
    "magical_air",
    "blatant_magical_air",
    "inoffensive",
]


VirtueSize = Literal["free", "minor", "major"]


#: Whether the book says "must" or "should" (ADR 0052), or that a Social Status
#: may be held with another, where one is otherwise the most (DE p. 63).
Strength = Literal["must", "should", "may_be_held_with"]


VirtueCategory = Literal[
    "general",
    "hermetic",
    "supernatural",
    "social_status",
    "personality",
    "story",
    "special",
    "mythic_companion",
]


#: What a blank asks for: the id of one of these, one of a list the book prints,
#: or words of the player's own.
BlankKind = Literal[
    "ability",
    "art",
    "form",
    "technique",
    "characteristic",
    "realm",
    "house",
    "list",
    "words",
]


#: The ids that fill a blank of each kind whose ids are the same everywhere.
BLANK_IDS: Final[Mapping[BlankKind, tuple[str, ...]]] = MappingProxyType(
    {
        "art": ARTS,
        "form": FORMS,
        "technique": TECHNIQUES,
        "characteristic": CHARACTERISTICS,
        "realm": SUPERNATURAL_REALMS,
    }
)


#: The blank that asks which type an entry the book prints as "one or the other"
#: is taken as. No entry declares it, since its types say so.
TYPE_BLANK: Final = "type"

#: What an `Answer` names to be asked of the realm a Supernatural entry is held
#: with. No entry declares it and no copy saves it as a choice.
REALM_BLANK: Final = "associated with"


#: What sort of Social Status the book speaks of as one: those normally kept to
#: men that a woman can pay for the right to (DE p. 100). One the book says she
#: can't pay for isn't of it, such as a Templar's or an office of the Church's.
StatusClass = Literal["rights_of_men"]


ColumnType = Literal["text", "number"]


TableCell = str | int


TableMeasure = Literal[
    "ease_factor",
    "characteristic_benchmark",
    "ability_benchmark",
    "personality_ease_factor",
    "reputation_type",
    "creation_ability_cap",
    "usual_dominion_rating",
]


TableMultiplicity = Literal["one", "several"]


@dataclass(frozen=True, slots=True, kw_only=True)
class TableMeasureSpec:
    """How many tables a measure holds, and what each must declare."""

    multiplicity: TableMultiplicity
    required_columns: Mapping[str, ColumnType] = MappingProxyType({})
    #: Whether each row is one Ease Factor a roll may be made against, and so
    #: a single number and never a range.
    ease_factors: bool = False
    #: Whether one may have no rows, for what the book names and gives none.
    may_be_empty: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "required_columns", MappingProxyType(dict(self.required_columns))
        )


#: Known table measures: single-table measures are found by what they measure
#: (`Catalog.table_for`), never by entry id; multi-table measures are found by
#: id (`Catalog.table`).
TABLE_MEASURES: Final[Mapping[TableMeasure, TableMeasureSpec]] = MappingProxyType(
    {
        "ease_factor": TableMeasureSpec(
            multiplicity="one", required_columns={"label": "text"}
        ),
        "characteristic_benchmark": TableMeasureSpec(
            multiplicity="one", required_columns={"label": "text"}
        ),
        "ability_benchmark": TableMeasureSpec(
            multiplicity="one", required_columns={"label": "text"}
        ),
        "personality_ease_factor": TableMeasureSpec(
            multiplicity="one", required_columns={"general": "text"}, ease_factors=True
        ),
        # Its rows are by age.
        "creation_ability_cap": TableMeasureSpec(
            multiplicity="one", required_columns={"cap": "number"}
        ),
        "usual_dominion_rating": TableMeasureSpec(
            multiplicity="one", required_columns={"label": "text"}
        ),
        # One table for each type of Reputation, its rows by Ease Factor.
        "reputation_type": TableMeasureSpec(
            multiplicity="several",
            required_columns={"distance": "text"},
            ease_factors=True,
            may_be_empty=True,
        ),
    }
)


#: How an entry opens a multi-year creation stage as a prorated share:
#: `ongoing` counts from apprenticeship to current age; `abandoned` counts to
#: `abandoned_at` and resumes Later Life afterwards (DE pp. 70, 119).
StageShare = Literal["ongoing", "abandoned"]


#: What a condition may ask that a Virtue or Flaw gives.
GiftKind = Literal["personality_trait", "bad_reputation"]
