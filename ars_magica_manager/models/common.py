"""Shared types, constants and the Modifier record every model uses."""

from __future__ import annotations

import hashlib
import re
import uuid
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, fields
from typing import (
    Any,
    Final,
    Literal,
    NotRequired,
    TypedDict,
    TypeIs,
    cast,
    get_args,
)

from ..shapes import is_plain_id
from ..totals import validate_modifier_type

#: The app's safety limit on a count the rules multiply or loop over
#: (bushels, pawns, paces): no saga comes near it (shapes.limit).
COUNT_LIMIT: Final = 1_000_000

#: A Mythic Companion is a companion with a Free Mythic Companion Virtue
#: (DE ch. 4): it counts as a companion except where Virtues and Flaws are
#: chosen (see COMPANION_TYPES).
CharacterType = Literal["magus", "companion", "mythic companion", "grog"]
#: The character types that count as a companion (Covenant Inhabitants).
COMPANION_TYPES: tuple[CharacterType, ...] = ("companion", "mythic companion")


def as_character_type(value: str) -> CharacterType:
    """`value` as a character type, or ValueError saying which is unknown."""
    if value not in get_args(CharacterType):
        raise ValueError(f"unknown character type {value!r}")
    return cast(CharacterType, value)


VirtueFlawType = Literal["Virtue", "Flaw"]
#: A character catalog entry's type: Qualities and Inferiorities are the
#: non-human counterparts of Virtues and Flaws (RoP:Magic magic characters,
#: HoH:Mystery Cults animals and heartbeasts).
CharacterVirtueFlawType = Literal["Virtue", "Flaw", "Quality", "Inferiority"]
VirtueFlawTier = Literal["Free", "Minor", "Major"]
BoonHookType = Literal["Boon", "Hook"]
Handedness = Literal["right", "left", "ambidextrous"]
FatigueLevel = Literal["fresh", "winded", "weary", "tired", "dazed", "unconscious"]


class SetChange(TypedDict):
    """Set `after` at `path` within a record, keeping `before` (and
    `absent` when the key was new, so undoing takes it out again)."""

    op: Literal["set"]
    record: str
    id: str
    path: list[Any]
    before: Any
    after: Any
    absent: NotRequired[bool]


class AppendChange(TypedDict):
    """Append `value` to the list at `path` within a record."""

    op: Literal["append"]
    record: str
    id: str
    path: list[Any]
    value: Any


class ReasonChange(TypedDict):
    """Give a record's attitude toward `covenant_id` a reason (a Reason's
    fields)."""

    op: Literal["reason"]
    record: str
    id: str
    covenant_id: str
    reason: dict[str, Any]


#: One change the yearly step made (world_turns.py), kept with the saga
#: so deleting its entry undoes it.
Change = SetChange | AppendChange | ReasonChange


class ArmsData(TypedDict, total=False):
    """A covenant's or neighbour's arms as saved (arms.Arms.to_dict); empty
    for none."""

    field: str
    division: str
    second: str
    charge: str
    charge_tincture: str
    motto: str
    count: int


#: The Fatigue Levels in the character sheet's order, from least to most
#: fatigued.
FATIGUE_LEVELS: tuple[FatigueLevel, ...] = get_args(FatigueLevel)

#: Where a wound came from: an injury heals with Chirurgy, the rest with
#: Medicine (DE p. 405).
WoundSource = Literal["injury", "disease", "poison", "deprivation"]
WOUND_SOURCES: tuple[WoundSource, ...] = get_args(WoundSource)


def wound_sources_fit(sources: object) -> bool:
    """Whether `sources` is a list of WOUND_SOURCES, each at most once."""
    return (
        isinstance(sources, list)
        and all(s in WOUND_SOURCES for s in sources)
        and len(set(sources)) == len(sources)
    )


# Point magnitude for each tier, per the core rules: Major Virtues cost, and
# Major Flaws grant, three points; Minor is one point; Free is zero either
# way. A catalog entry's `cost` sign follows `type` (positive for a Virtue's
# cost, negative for a Flaw's grant) but must match this magnitude for its
# `tier` -- enforced in VirtueFlawDef.__post_init__ so a typo in the catalog
# JSON fails loudly at load time instead of silently giving a wrong total.
VIRTUE_FLAW_TIER_COST: dict[VirtueFlawTier, int] = {"Free": 0, "Minor": 1, "Major": 3}

#: The side of the ledger each character catalog type falls on: a Quality
#: is bought like a Virtue and listed with them, an Inferiority with Flaws.
VIRTUE_FLAW_SIDE: dict[CharacterVirtueFlawType, VirtueFlawType] = {
    "Virtue": "Virtue",
    "Quality": "Virtue",
    "Flaw": "Flaw",
    "Inferiority": "Flaw",
}

#: The kinds of character a Virtue/Flaw can be restricted to
#: (VirtueFlawDef.audience); an entry with no audience is for anyone. All
#: but the last are non-human; "mythic companion" marks the Free Virtues
#: that make a character a Mythic Companion (Devil Child, Nephilim...).
VirtueFlawAudience = Literal[
    "faerie", "magic being", "corrupted beast", "animal", "mythic companion"
]
VIRTUE_FLAW_AUDIENCES: tuple[VirtueFlawAudience, ...] = get_args(VirtueFlawAudience)


def known_fields(cls: type, data: dict[str, Any]) -> dict[str, Any]:
    """`data` filtered down to keys that are still fields of `cls`, so
    `cls(**known_fields(cls, data))` tolerates a stale key from an older save
    (a field since removed) instead of raising a TypeError."""
    names = {f.name for f in fields(cls)}
    return {k: v for k, v in data.items() if k in names}


def is_whole(value: object) -> TypeIs[int]:
    """Whether a saved value is a whole number (an int, not a bool). A
    load's clamp or migration acts only on one, and leaves any other kind
    for the shape check to refuse by its field (shapes.check_built)."""
    return isinstance(value, int) and not isinstance(value, bool)


#: The heading older saves and packs wrote a record's secrets under, at the
#: end of its summary or notes; a record now keeps them in `secrets`.
SECRETS_HEADING = "Secrets"

_SECRETS_LINE = re.compile(r"(?:\A|\n\s*\n)[ \t]*\**Secrets:?\**[ \t]*\n")

#: The line the book packs put in a covenant's notes to point at the
#: secrets under it; with them moved out, it points at nothing.
_SECRETS_POINTER = "What the players do not know."


def split_secrets(text: str) -> tuple[str, str]:
    """`text` before a line reading only "Secrets" (after a blank line,
    or at the start), and what follows it; `text` and "" without one."""
    found = _SECRETS_LINE.search(text)
    if found is None:
        return text, ""
    return text[: found.start()].rstrip(), text[found.end() :].strip()


def _new_secret_id() -> str:
    return uuid.uuid4().hex[:12]


@dataclass
class Secret:
    """One of a record's Secrets: a short title, its words, and the season
    and year the storyguide revealed it to the troupe (no year: not
    revealed). Only the storyguide reads one not revealed (viewing.py).

    `id` names it among its record's Secrets (the hosted merge matches it
    by id); it isn't compared,
    like an instance's. `part_of`: the ids of the stories it is a Tied
    line of."""

    title: str = ""
    text: str = ""
    revealed_year: int | None = None
    revealed_season: Season | Literal[""] = ""
    id: str = field(default_factory=_new_secret_id, compare=False)
    part_of: list[str] = field(default_factory=list)

    @property
    def revealed(self) -> bool:
        return self.revealed_year is not None

    @classmethod
    def from_dict(
        cls, data: object, record: str = "", at: int = 0, owner: str = ""
    ) -> Secret:
        """A Secret as saved; one saved without an id (an older save) is
        given one made from its record's id (`owner`), its place and its
        words, the same at every load, so two copies of the saga agree on
        it until it is saved."""
        if not isinstance(data, dict):
            raise ValueError(f"{record}: a secret should be a record, not {data!r}.")
        d = known_fields(cls, cast(dict[str, Any], data))
        for key in ("title", "text", "revealed_season", "id"):
            if not isinstance(d.get(key, ""), str):
                raise ValueError(f"{record}: a secret's {key} should be words.")
        year = d.get("revealed_year")
        if year is not None and (not isinstance(year, int) or isinstance(year, bool)):
            raise ValueError(f"{record}: a secret's revealed year should be a number.")
        part_of = d.get("part_of", [])
        if not isinstance(part_of, list) or not all(
            isinstance(s, str) for s in cast(list[object], part_of)
        ):
            raise ValueError(f"{record}: a secret's Part of should be a list of ids.")
        d["part_of"] = list(cast(list[str], part_of))
        if not d.get("id"):
            d["id"] = _given_id(
                owner, at, str(d.get("title", "")), str(d.get("text", ""))
            )
        return cls(**d)


def _given_id(owner: str, at: int, title: str, text: str) -> str:
    """An id for an older save's Secret: from its record's id, its place
    among that record's Secrets and its words, so every load gives the
    same one and two records' Secrets of the same words differ."""
    made = hashlib.sha256(f"{owner}\0{at}\0{title}\0{text}".encode()).hexdigest()
    return made[:12]


def load_id(
    older_id: str, owner: str, at: int, words: str = "", taken: Collection[str] = ()
) -> str:
    """An id the load gives a record saved without one, the same at every
    load: `older_id`, the one an older version gave it (so one already
    saved or linked to stays), when that is a plain id not already
    `taken`; else one made from its record's id (`owner`), its place, that
    older id and its words."""
    if is_plain_id(older_id) and older_id not in taken:
        return older_id
    return _given_id(owner, at, older_id, words)


def read_secrets(
    value: object, record: str = "", owner: str = "", start: int = 0
) -> list[Secret]:
    """A record's saved secrets as a list: an older save's words (one
    untitled secret, none when blank) or the list itself. `owner`: the
    record's id, which an older Secret's id is made from, with its place
    counted from `start` (after the Secrets already read)."""
    if value is None or isinstance(value, str):
        words = value.strip() if value else ""
        given = _given_id(owner, start, "", words)
        return [Secret(text=words, id=given)] if words else []
    if isinstance(value, list):
        return [
            v if isinstance(v, Secret) else Secret.from_dict(v, record, at, owner)
            for at, v in enumerate(cast(list[object], value), start)
        ]
    raise ValueError(f"{record}: its secrets should be a list, not {value!r}.")


def secret_words(secrets: list[Secret]) -> str:
    """Every secret's words, a blank line between: what a pack adds to,
    and what Find looks in."""
    return "\n\n".join(
        part
        for s in secrets
        if (part := "\n".join(w for w in (s.title, s.text) if w.strip()).strip())
    )


def as_secrets(text: str) -> list[Secret]:
    """`text` as a record's secrets: one untitled secret, none when blank
    (how a pack writes what a book says is secret)."""
    return [Secret(text=text.strip())] if text.strip() else []


def move_secrets(data: dict[str, Any], *keys: str) -> dict[str, Any]:
    """`data` (a record as saved) with what follows a Secrets heading in
    each of its `keys` moved to its secrets, and its secrets read as a
    list (read_secrets): an older save's words are one untitled secret,
    the words moved joining it (or, after a list, a secret of their own)."""
    saved = data.get("secrets")
    found = [saved if isinstance(saved, str) else ""]
    for key in keys:
        if isinstance(data.get(key), str):
            shown, hidden = split_secrets(data[key])
            if hidden:
                shown = "\n\n".join(
                    part
                    for part in re.split(r"\n[ \t]*\n", shown)
                    if part.strip() != _SECRETS_POINTER
                )
            data[key] = shown
            found.append(hidden)
    words = "\n\n".join(part for part in found if part.strip())
    record = str(data.get("name") or data.get("id") or "a record")
    owner = str(data.get("id") or "")
    if isinstance(saved, list):
        kept = read_secrets(saved, record, owner)
        data["secrets"] = kept + read_secrets(words, record, owner, len(kept))
    else:
        data["secrets"] = read_secrets(words, record, owner)
    return data


#: The four seasons of the year, which begins in Spring.
Season = Literal["Spring", "Summer", "Autumn", "Winter"]
SEASONS: tuple[Season, ...] = get_args(Season)


def is_season(word: object) -> TypeIs[Season]:
    """Whether `word` (read from text or a form) is one of the seasons."""
    return word in SEASONS


def season_or[T: Season | Literal[""]](word: object, otherwise: T) -> Season | T:
    """`word` when it is a season (read from text or a form), else
    `otherwise`."""
    return word if is_season(word) else otherwise


def is_one_of[T: str](word: object, words: Collection[T]) -> TypeIs[T]:
    """Whether `word` (read from text or a form) is one of `words`, a
    closed set's tuple or dict. (Collection, not tuple[T, ...]: pyright
    widens a tuple's Literal members to str when solving T.)"""
    return word in words


def value_for[K: str, V, D](table: Mapping[K, V], word: object, default: D) -> V | D:
    """`table`'s value for `word` (read from text or a form), or `default`
    when `word` isn't one of its keys."""
    return table[word] if is_one_of(word, table) else default


def value_of[K: str, V](table: Mapping[K, V], word: object) -> V:
    """`table`'s value for `word` (read from text or a form); KeyError when
    `word` isn't one of its keys."""
    if not is_one_of(word, table):
        raise KeyError(word)
    return table[word]


#: The four realms an aura or a power can belong to (DE Chapter Twelve).
Realm = Literal["Magic", "Divine", "Faerie", "Infernal"]
REALMS: tuple[Realm, ...] = get_args(Realm)
#: The realms an aura (a place's, a regio level's, a covenant's, a
#: scene's) may have: the four, and Lunar while Dies Irae is in play (DI
#: p. 36; rules.realms.AURA_REALMS).
AuraRealm = Realm | Literal["Lunar"]
AURA_REALMS: tuple[AuraRealm, ...] = (*REALMS, "Lunar")

#: The 8 "Laboratory Characteristics" (ArM5 Covenants, Chapter 9) -- unlike human
#: Characteristics these start at 0 and are cheap to change. Each name here
#: doubles as a LabCharacteristics field name and a `lab_characteristic`
#: Modifier's target.
LabCharacteristic = Literal[
    "size",
    "refinement",
    "general_quality",
    "upkeep",
    "safety",
    "warping",
    "health",
    "aesthetics",
]
LAB_CHARACTERISTICS: tuple[LabCharacteristic, ...] = get_args(LabCharacteristic)
#: What a laboratory Virtue or Flaw may ask for as it is added: a whole
#: number its effect is read from ("intelligence"), and a grog standing in
#: for it ("servant": the grog's id; the grog's Intelligence is used).
LabVfParameter = Literal["servant", "intelligence", "illusory", "cost"]
LAB_VF_PARAMETERS: tuple[LabVfParameter, ...] = get_args(LabVfParameter)
#: "Hedge Art": a hedge tradition's Arts (Hedge Magic), learned like
#: Supernatural Abilities, advanced on the Ability xp table.
AbilityCategory = Literal[
    "General", "Academic", "Martial", "Arcane", "Supernatural", "Hedge Art"
]
ABILITY_CATEGORIES: tuple[AbilityCategory, ...] = get_args(AbilityCategory)
#: The Ability categories that are supernatural powers: a Virtue grants
#: them, and they mark their holder as more than mundane.
SUPERNATURAL_CATEGORIES: tuple[AbilityCategory, ...] = ("Supernatural", "Hedge Art")
#: The xp tables an Ability can advance on: the Ability table (5 xp a
#: step), or the Art table (1 xp a step) that Accelerated Abilities and
#: most hedge Arts use (Hedge Magic RE, Ch. 1).
XpTable = Literal["ability", "art"]
XP_TABLES: tuple[XpTable, ...] = get_args(XpTable)


@dataclass
class Modifier:
    """A structured effect a Virtue/Flaw has on a Total or resource flow.

    `applies_to` names a modifier type from totals.MODIFIER_TYPES (e.g.
    "lab_total", "casting_total", "study_total", "aging_roll", "art_xp_gain").
    `target` optionally narrows the modifier to a specific Art/Ability named
    by one of the catalog entry's `parameters` (e.g. "{art}"); a target
    ending in "*" covers every name it begins ("Craft: *").

    `activity` optionally narrows it further to one specific activity within
    that type -- e.g. two modifiers both applying to "lab_total" but one
    scoped to "invent_spells" and the other to "extract_vis", each with its
    own amount. A single Virtue/Flaw can carry several such modifiers (it's
    a list on VirtueFlawDef), so different amounts for different activities
    from the same source are just multiple Modifier entries, disambiguated
    by `activity`. See totals.ACTIVITIES_BY_TYPE for the valid activities
    per type; both fields are validated against that registry so a typo or
    an unmodeled type/activity fails loudly at load time rather than
    silently disappearing from a future totals calculation.
    """

    applies_to: str
    amount: float | None = None
    multiplier: float | None = None
    target: str | None = None
    activity: str | None = None
    #: Applies only when the instance's parameters have these values
    #: ({"realm": "divine"}): an entry whose effect depends on a choice
    #: (Student of (Realm), a Faerie Blood's heritage) carries one modifier
    #: per choice.
    when: dict[str, str] | None = None
    #: The amount is read from the instance's parameter of this name, a
    #: whole number, divided by `amount_divisor` and rounded up: Servant's
    #: "+(servant's Intelligence / 2, rounding up) Safety" is
    #: amount_param "intelligence", amount_divisor 2. Used instead of
    #: `amount`; an instance that hasn't entered the number gets nothing.
    amount_param: str | None = None
    amount_divisor: int = 1

    def __post_init__(self) -> None:
        validate_modifier_type(self.applies_to, self.activity)
        if self.amount_param is not None and self.amount is not None:
            raise ValueError(
                f"A modifier has both an amount and amount_param "
                f"{self.amount_param!r}; it reads one or the other"
            )
        if self.amount_divisor < 1:
            raise ValueError(
                f"amount_divisor must be 1 or more, not {self.amount_divisor}"
            )


#: What an experimental effect came from: the Extraordinary Results
#: chart's side effect (5-6), modified effect (11), or the storyguide's
#: change to the creation on a special result (9).
ExperimentalKind = Literal["side", "modified", "special"]
EXPERIMENTAL_KINDS: tuple[ExperimentalKind, ...] = get_args(ExperimentalKind)
_KIND_LABELS: dict[ExperimentalKind, str] = {
    "side": "Side effect",
    "modified": "Modified effect",
}


@dataclass
class ExperimentalEffect:
    """One thing an experiment left on its creation (a spell, an instilled
    effect, a bond power, a Longevity Ritual), "warts and all". The level
    never changes and no requisite is added, whatever it does.

    `result` is the sub-table's wording ("major side benefit"); the
    storyguide's `description` says what it actually is. A modified effect
    may give the creation a new Range, Duration or Target ("" leaves it as
    it was) or change its potency by whole steps (each step moves the Lab
    Total behind it by 5; a Longevity Ritual's modifier by 1). `fatal` marks
    a fatal flaw. `magic_theory` is the experimenter's Magic Theory that
    season, for recreating the creation without its flaws."""

    kind: ExperimentalKind = "side"
    result: str = ""
    description: str = ""
    range: str = ""
    duration: str = ""
    target: str = ""
    potency: int = 0
    fatal: bool = False
    year: int | None = None
    season: Season | Literal[""] = ""
    magic_theory: int | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any] | str) -> ExperimentalEffect:
        if isinstance(data, str):
            # Older saves kept a label ("Side effect: minor flaw").
            kind, _, result = data.partition(": ")
            for key, label in _KIND_LABELS.items():
                if kind == label:
                    return cls(kind=key, result=result.strip())
            return cls(kind="special", result=data.strip())
        return cls(**known_fields(cls, data))

    @property
    def label(self) -> str:
        """ "Side effect: minor flaw", or the result alone."""
        kind = _KIND_LABELS.get(self.kind, "")
        return f"{kind}: {self.result}" if kind and self.result else self.result


def experimental_effects(items: Any) -> list[ExperimentalEffect]:
    """A saved list of experimental effects (records, or an older save's
    labels) as records."""
    return [
        item
        if isinstance(item, ExperimentalEffect)
        else ExperimentalEffect.from_dict(item)
        for item in items or []
    ]


def _validate_vf_tier_cost(id_: str, tier: str, cost: float) -> None:
    """Shared by VirtueFlawDef and LabVirtueFlawDef: cost's magnitude must
    match VIRTUE_FLAW_TIER_COST[tier] (0/1/3 for Free/Minor/Major)."""
    if tier not in VIRTUE_FLAW_TIER_COST:
        raise ValueError(
            f"Unknown tier {tier!r} for {id_!r}; "
            f"must be one of {sorted(VIRTUE_FLAW_TIER_COST)}"
        )
    expected_magnitude = VIRTUE_FLAW_TIER_COST[tier]
    if isinstance(cost, bool) or not isinstance(cost, (int, float)):
        raise ValueError(f"{id_!r}'s cost should be a number, not {cost!r}")
    if abs(cost) != expected_magnitude:
        raise ValueError(
            f"{id_!r} is {tier!r} tier (should cost "
            f"{expected_magnitude} points) but has cost {cost!r}"
        )
