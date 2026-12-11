"""The Laboratory and its features."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, get_args

from ..arts import ARTS, TECHNIQUES, Art
from .common import Season, known_fields, load_id
from .traits import ScoredTrait, VirtueFlawInstance, give_load_ids, new_instance_id


@dataclass
class LabCharacteristics:
    """The 8 Laboratory Characteristics' manual (base) component only.

    Each Characteristic's effective total is manual + virtue_sum +
    flaw_sum (see rules.lab_stats.lab_characteristic_total) -- virtue_sum and
    flaw_sum are derived from the lab's attached Virtues/Flaws, never stored
    here.
    """

    size: int = 0
    refinement: int = 0
    general_quality: int = 0
    upkeep: int = 0
    safety: int = 0
    warping: int = 0
    health: int = 0
    aesthetics: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LabCharacteristics:
        return cls(**known_fields(cls, data))


@dataclass
class NamedDescription:
    """A name + a free-text description -- shared shape for a Laboratory's
    Rooms and its Inventory "items that influence the lab"."""

    name: str
    description: str = ""


@dataclass
class ArcaneConnection:
    """An Arcane Connection kept in a laboratory: what it
    connects to, and whether it has been fixed (made permanent by a season
    of lab work and a pawn of Vim) or lasts only a while."""

    id: str
    #: Whom or what it connects to ("a lock of Banna's hair").
    to: str
    fixed: bool = False
    #: A temporary one: how long it lasts, as typed ("until Summer 1222").
    lasts: str = ""
    #: A temporary one: the last season it is active, when known (fixing
    #: needs it active as the season starts, DE p. 250).
    lasts_season: Season | Literal[""] = ""
    lasts_year: int | None = None
    #: Where it came from.
    source: str = ""
    description: str = ""
    #: When it was fixed, if the app fixed it.
    fixed_year: int | None = None
    fixed_season: Season | Literal[""] = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ArcaneConnection:
        return cls(**known_fields(cls, data))


#: What a laboratory Diary entry can record, for its Activity Type: the lab
#: activities, then the rest of a
#: season's lab work, and Other. A Diary entry's `activity` is one of these
#: or "" (not set -- every entry written before Activity Type existed).
LabActivity = Literal[
    "Invent Spell",
    "Learn Spell from Teacher",
    "Extract Vis",
    "Fix Arcane Connection",
    "Open Item for Enchantment",
    "Instill Effect (Invested Device)",
    "Lesser Enchantment",
    "Charged Item",
    "Longevity Ritual",
    "Bind Familiar",
    "Empower Familiar Bond",
    "Train Apprentice",
    "Translate Lab Text",
    "Arcane Experimentation",
    "Arcane Discovery",
    "Laboratory Mishap",
    "Study",
    "Refine Laboratory",
    "Build/Modify Laboratory",
    "Other",
]
LAB_ACTIVITIES: tuple[LabActivity, ...] = get_args(LabActivity)


#: The 8 Activity Specializations a laboratory can have (ArM5 p.115); with
#: the 15 Arts they make
#: every Specialization.
LabActivitySpecialization = Literal[
    "Experimentation",
    "Familiar",
    "Items",
    "Longevity Rituals",
    "Spells",
    "Teaching",
    "Texts",
    "Vis Extraction",
]
LAB_ACTIVITY_SPECIALIZATIONS: tuple[LabActivitySpecialization, ...] = get_args(
    LabActivitySpecialization
)
LabSpecialization = LabActivitySpecialization | Art
LAB_SPECIALIZATIONS: tuple[LabSpecialization, ...] = (
    *LAB_ACTIVITY_SPECIALIZATIONS,
    *ARTS,
)


#: The lab Virtues a Feature is built on, and the points each gives it.
FEATURE_VIRTUE_POINTS: dict[str, int] = {
    "labvf_lesser_feature": 1,
    "labvf_greater_feature": 3,
}
#: The Focus Flaws, each with the Feature Virtue it goes with and the extra
#: points it gives that Feature.
FOCUS_FLAWS: dict[str, tuple[str, int]] = {
    "labvf_lesser_focus": ("labvf_lesser_feature", 2),
    "labvf_greater_focus": ("labvf_greater_feature", 4),
}


@dataclass
class LabFeatureDef:
    """A catalog Laboratory Feature (Altar, Cauldron...): what it is and the
    Specializations its points may go to. "Any Technique" in the source is
    stored as the five Techniques."""

    id: str
    name: str
    description: str
    specializations: tuple[str, ...]
    #: The book(s) it's from (sourcebooks); every entry so far is Covenants'.
    source: str = "Covenants"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LabFeatureDef:
        specializations: list[str] = []
        for name in data["specializations"]:
            specializations += TECHNIQUES if name == "Any Technique" else [name]
        unknown = set(specializations) - set(LAB_SPECIALIZATIONS)
        if unknown:
            raise ValueError(f"Unknown Specializations {unknown} for {data['id']!r}")
        return cls(
            data["id"],
            data["name"],
            data["description"],
            tuple(specializations),
            data.get("source", "Covenants"),
        )


@dataclass
class LabSpecialtyGrant:
    """Points a Feature (or its Focus) puts into one Specialization."""

    specialization: LabSpecialization
    points: int


@dataclass
class LabFeature:
    """A Feature installed in a laboratory, built on one of its Lesser or
    Greater Feature Virtues (`virtue_id`, a VirtueFlawInstance.id; None when
    it has none yet, e.g. converted from old notes). `feature_id` is the
    catalog Feature, None for a custom one; `name` is the user's own label
    ("Large Brass Cauldron"). `allocations` spend the Virtue's points; with
    `focus` (the lab's Focus Flaw is built around it) `focus_allocations`
    spend the Focus's."""

    id: str
    name: str
    feature_id: str | None = None
    virtue_id: str | None = None
    allocations: list[LabSpecialtyGrant] = field(default_factory=list)
    focus: bool = False
    focus_allocations: list[LabSpecialtyGrant] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LabFeature:
        d = dict(data)
        d["allocations"] = [
            LabSpecialtyGrant(**known_fields(LabSpecialtyGrant, g))
            for g in d.get("allocations", [])
        ]
        d["focus_allocations"] = [
            LabSpecialtyGrant(**known_fields(LabSpecialtyGrant, g))
            for g in d.get("focus_allocations", [])
        ]
        return cls(**known_fields(cls, d))


#: The lab Virtues a magic item is installed as: a Magic Item kept in the
#: lab, or an Enchantment on the lab itself (Covenants, Laboratory Virtues;
#: DE ch. 8). Each is Free; a Magic Item with VERY_LARGE in its params is
#: Minor, taking space.
ITEM_VIRTUES: tuple[str, ...] = ("labvf_magic_item", "labvf_enchantment")
#: An item Virtue's params: the device it is, and whether it is very large.
ITEM_DEVICE_PARAM = "device"
ITEM_SIZE_PARAM = "size"
VERY_LARGE = "very large"


@dataclass
class LabCharacteristicGrant:
    """Points a magic item adds to one of LAB_CHARACTERISTICS."""

    characteristic: str
    points: int


@dataclass
class LabItemBenefit:
    """What one effect of a magic item gives its laboratory, installed as
    the lab's Magic Item or Enchantment Virtue `virtue_id` (a
    VirtueFlawInstance.id). Either it duplicates a lab Virtue or Flaw and
    grants it (`granted_id`, the instance it added, which takes no space and
    costs no Build Points), or it buys points by its level: a Specialization
    point per 10 levels, a Characteristic point per 20. `name` is the
    device's name when it was saved, for where the points come from."""

    id: str
    device_id: str
    effect_id: str
    virtue_id: str | None = None
    name: str = ""
    granted_id: str | None = None
    specializations: list[LabSpecialtyGrant] = field(default_factory=list)
    characteristics: list[LabCharacteristicGrant] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LabItemBenefit:
        d = dict(data)
        d["specializations"] = [
            LabSpecialtyGrant(**known_fields(LabSpecialtyGrant, g))
            for g in d.get("specializations", [])
        ]
        d["characteristics"] = [
            LabCharacteristicGrant(**known_fields(LabCharacteristicGrant, g))
            for g in d.get("characteristics", [])
        ]
        return cls(**known_fields(cls, d))


def _feature_from_old_text(
    text: str, feature_names: Mapping[str, str], *, id: str = ""
) -> LabFeature:
    """An older save's free-text Feature as a LabFeature named with the text,
    of the catalog Feature named in it (by whole word, a plural too: "Big
    windows" is a Window), else custom. `feature_names` maps catalog names
    to ids."""
    feature_id = None
    for name in sorted(feature_names, key=len, reverse=True):
        if re.search(rf"\b{re.escape(name)}s?\b", text, re.IGNORECASE):
            feature_id = feature_names[name]
            break
    return LabFeature(id=id or new_instance_id(), name=text, feature_id=feature_id)


def link_unlinked_features(lab: Laboratory) -> None:
    """Give each Feature without a Virtue the first Lesser/Greater Feature
    Virtue no other Feature has (old notes carry no link)."""
    taken = {f.virtue_id for f in lab.features if f.virtue_id}
    free = [
        vf.id
        for vf in lab.virtues_flaws
        if vf.vf_id in FEATURE_VIRTUE_POINTS and vf.id not in taken
    ]
    for feature in lab.features:
        if feature.virtue_id is None and free:
            feature.virtue_id = free.pop(0)


@dataclass
class LabSpecialtyEntry:
    """Points in one Specialization from a source the app doesn't work out
    itself (a Virtue/Flaw such as Subterranean, a magical effect...), typed
    in by the user. `specialization` is one of LAB_SPECIALIZATIONS, or ""
    for old free text that named none (the text is kept in `source`)."""

    specialization: str
    points: int = 1
    source: str = ""


def _parse_old_specialty(text: str) -> LabSpecialtyEntry:
    """An older save's free-text Specialty ("Terram +1") as an entry: the
    Specialization it names, its number (1 when there isn't one), the source
    "(from old notes)". Text that names no Specialization becomes a 0-point
    entry keeping the text, for the user to fix."""
    words = text.split()
    points = 1
    if words and re.fullmatch(r"[+-]?\d+", words[-1]):
        points = int(words.pop())
    name = " ".join(words).casefold()
    for specialization in LAB_SPECIALIZATIONS:
        if specialization.casefold() == name:
            return LabSpecialtyEntry(specialization, points, "(from old notes)")
    return LabSpecialtyEntry("", 0, text)


@dataclass
class DiaryEntry:
    """One entry of a laboratory's or a character's Diary."""

    year: int
    season: Season = "Spring"
    name: str = ""
    details: str = ""
    #: A lab Diary: one of LAB_ACTIVITIES. A character's Diary: the season
    #: activity's label (rules.activities.ACTIVITIES). "" when not set.
    activity: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DiaryEntry:
        d = dict(data)
        if d.get("activity") == "Original Research":
            # Ars Magica Definitive Edition's name for it.
            d["activity"] = "Arcane Discovery"
        return cls(**known_fields(cls, d))


@dataclass
class Laboratory:
    id: str
    #: None while the lab isn't assigned to a covenant (a legal state).
    covenant_id: str | None
    name: str
    owner_id: str | None = None
    location: str = ""
    #: Manual adjustment on top of the covenant's aura this lab inherits
    #: (e.g. from Virtues) -- see rules.lab_stats.lab_aura_total().
    aura_modifier: int = 0
    #: The place it is in and which level, when not its covenant's (a lab
    #: built in a regio; places.py).
    place_id: str | None = None
    place_level: int = 0
    characteristics: LabCharacteristics = field(default_factory=LabCharacteristics)
    features: list[LabFeature] = field(default_factory=list)
    #: What its magic items give it (rules.lab_items).
    item_benefits: list[LabItemBenefit] = field(default_factory=list)
    #: Specialization points from sources entered by hand (see
    #: laboratories.lab_specializations for the totals).
    specialties: list[LabSpecialtyEntry] = field(default_factory=list)
    #: Specializations the user turned off (or that arrived over a cap);
    #: they keep their points but don't count.
    dropped_specializations: list[str] = field(default_factory=list)
    #: Personality Traits a Warping laboratory has, their scores adding up
    #: to its Warping (DE p. 289).
    personality_traits: list[ScoredTrait] = field(default_factory=list)
    #: Whether the sanctum's boundary is marked (Code of Hermes).
    sanctum_marked: bool = False
    rooms: list[NamedDescription] = field(default_factory=list)
    inventory_items: list[NamedDescription] = field(default_factory=list)
    raw_vis: dict[str, int] = field(default_factory=dict)  # Art -> pawns
    diary: list[DiaryEntry] = field(default_factory=list)
    virtues_flaws: list[VirtueFlawInstance] = field(default_factory=list)
    arcane_connections: list[ArcaneConnection] = field(default_factory=list)
    #: Moving it by mundane means: the seasons done so far (0: not
    #: moving; pack, then two reassembling).
    move_seasons: int = 0
    #: One of its covenant's starting laboratories: its Build
    #: Points count against the covenant's at creation.
    starting: bool = False
    #: Being created by the book: the creation checks run and
    #: the Creation Worksheet is offered. New records start In Creation;
    #: older saves load In Play (False).
    in_creation: bool = False

    @classmethod
    def from_dict(
        cls, data: dict[str, Any], feature_names: Mapping[str, str] | None = None
    ) -> Laboratory:
        """`feature_names` (the catalog Features' names to their ids) names
        an older save's free-text Features; without it they load as
        custom ones."""
        d = dict(data)
        d.pop("aura", None)  # moved to Covenant.aura -- discard the old per-lab value
        legacy_size = d.pop("size", None)
        if "characteristics" not in d:
            d["characteristics"] = LabCharacteristics(size=legacy_size or 0)
        else:
            d["characteristics"] = LabCharacteristics.from_dict(d["characteristics"])
        d["rooms"] = [
            NamedDescription(**known_fields(NamedDescription, r))
            for r in d.get("rooms", [])
        ]
        d["inventory_items"] = [
            NamedDescription(**known_fields(NamedDescription, i))
            for i in d.get("inventory_items", [])
        ]
        d["arcane_connections"] = [
            ArcaneConnection.from_dict(c) for c in d.get("arcane_connections", [])
        ]
        d["diary"] = [DiaryEntry.from_dict(entry) for entry in d.get("diary", [])]
        d["personality_traits"] = [
            ScoredTrait(**known_fields(ScoredTrait, t))
            for t in d.get("personality_traits", [])
        ]
        d["virtues_flaws"] = [
            VirtueFlawInstance.from_dict(vf) for vf in d.get("virtues_flaws", [])
        ]
        owner = str(d.get("id") or "")
        give_load_ids(d["virtues_flaws"], owner, "vf")
        old_features = [f for f in d.get("features", []) if isinstance(f, str)]
        saved_ids = {
            str(f["id"])
            for f in d.get("features", [])
            if isinstance(f, dict) and f.get("id")
        }
        d["features"] = [
            _feature_from_old_text(
                f,
                feature_names or {},
                id=load_id(f"{owner}-feature{i}", owner, i, f, saved_ids),
            )
            if isinstance(f, str)  # older saves' free text
            else LabFeature.from_dict(f)
            for i, f in enumerate(d.get("features", []))
        ]
        d["item_benefits"] = [
            LabItemBenefit.from_dict(b) for b in d.get("item_benefits", [])
        ]
        d["specialties"] = [
            _parse_old_specialty(s)
            if isinstance(s, str)  # older saves' free text
            else LabSpecialtyEntry(**known_fields(LabSpecialtyEntry, s))
            for s in d.get("specialties", [])
        ]
        lab = cls(**known_fields(cls, d))
        # An old save's vis below none loads as none: no stock holds less.
        # Vis that isn't a number is left for the shape check to refuse.
        lab.raw_vis = {
            art: max(0, n) if isinstance(n, int) else n
            for art, n in lab.raw_vis.items()
        }
        if old_features:
            link_unlinked_features(lab)
        return lab
