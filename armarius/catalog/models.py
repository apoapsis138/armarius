"""Immutable catalog value types (ADR 0002, ADR 0049).

These are frozen dataclasses with no pydantic import; `loader.py` validates
authored JSON at the boundary and hands these types to the core.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field, fields
from types import MappingProxyType
from typing import Final, Literal, get_args

from ..records import (
    ARTS,
    CHARACTERISTICS,
    SUPERNATURAL_REALMS,
    Art,
    CharacterType,
    Form,
    Purchase,
    SupernaturalRealm,
    Technique,
    check_catalog_id,
    check_int,
    check_pack_name,
    check_plain_id,
)

DE_BOOK: Final[str] = "Ars Magica Fifth Edition: Definitive Edition"

#: Short codes for books, keyed by the exact title a pack writes. A title
#: not listed here is cited in full.
BOOK_CODES: Final[Mapping[str, str]] = MappingProxyType(
    {
        DE_BOOK: "DE",
        "Art & Academe": "A&A",
        "Ancient Magic": "AM",
        "Antagonists": "Ant",
        "Apprentices": "App",
        "Against the Dark: The Transylvanian Tribunal": "AtD",
        "Blood and Sand: The Levant Tribunal": "B&S",
        "Between Sand and Sea: Mythic Africa": "BS&S",
        "City & Guild": "C&G",
        "Calebais: The Broken Covenant": "Cal",
        "Covenants": "Covenants",
        "The Dragon and the Bear: The Novgorod Tribunal": "D&B",
        "Dies Irae": "DI",
        "Faith & Flame: The Provençal Tribunal": "F&F",
        "The Grand Grimoire of Hermetic Spells": "GGHS",
        "Guardians of the Forests: The Rhine Tribunal": "GotF",
        "Grogs": "Grogs",
        "Hedge Magic, Revised Edition": "HMRE",
        "Houses of Hermes: Mystery Cults": "HoH:MC",
        "Houses of Hermes: Societates": "HoH:S",
        "Houses of Hermes: True Lineages": "HoH:TL",
        "Hooks": "Hooks",
        "Hermetic Projects": "HP",
        "Heirs to Merlin: The Stonehenge Tribunal": "HtM",
        "The Lion and the Lily: The Normandy Tribunal": "L&L",
        "Legends of Hermes": "LoH",
        "Land of Fire and Ice": "LFI",
        "Lands of the Nile": "LotN",
        "Lords of Men": "LoM",
        "Mythic Locations": "ML",
        "Mythic Christianity": "MC",
        "Magi of Hermes": "MoH",
        "Rival Magic": "RM",
        "Realms of Power: The Divine": "RoP:D",
        "Realms of Power: Faerie": "RoP:F",
        "Realms of Power: The Infernal": "RoP:I",
        "Realms of Power: Magic": "RoP:M",
        "Secrets in Sand": "SiS",
        "Sanctuary of Ice: The Greater Alps Tribunal": "SoI",
        "The Church": "TC",
        "The Cradle and the Crescent": "TC&TC",
        "The Contested Isle: The Hibernian Tribunal": "TCI",
        "Transforming Mythic Europe": "TME",
        "The Mysteries, Revised Edition": "TMRE",
        "Tales of Mythic Europe": "ToME",
        "Tales of Power": "ToP",
        "The Sundered Eagle: The Theban Tribunal": "TSE",
        "Through the Aegis": "TtA",
        "Thrice-Told Tales": "TTT",
    }
)

#: The furthest an Ease Factor may be from 0. The book has no limit; this keeps
#: a mistyped number from being used.
MOST_EASE_FACTOR: Final = 1000

NAME_BLANK: Final = re.compile(r"\{([a-z]+(?: [a-z]+)*)\}")


def check_blank(text: str) -> str:
    """`text`, holding at most one `{blank}`. ValueError for any other brace."""
    rest = NAME_BLANK.sub("", text, count=1)
    if "{" in rest or "}" in rest:
        raise ValueError("may hold one {blank} in lower-case words")
    return text


def fill_blank(text: str, detail: str) -> str:
    """`text` with its blank filled by `detail`, or by the blank's own word
    while there is none."""
    return NAME_BLANK.sub(lambda blank: detail or blank[1], text)


TotalKind = Literal[
    "soak",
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
    "starting_spell_limit",
    "virtue_points",
    "flaw_points",
]
ModifierAim = Literal["total", "botch_dice"]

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
VirtueKind = Literal["virtue", "flaw"]
#: The structural rules an entry may name; `rules/structural.py` holds each.
HandlerName = Literal["lowest_art_again"]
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
        # One table for each type of Reputation, its rows by Ease Factor.
        "reputation_type": TableMeasureSpec(
            multiplicity="several",
            required_columns={"distance": "text"},
            ease_factors=True,
        ),
    }
)


def _check_non_blank(value: object, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{what} must not be empty.")
    return value


def folded(text: str) -> str:
    """`text` as it compares, whatever its spaces and case."""
    return " ".join(text.split()).casefold()


def check_trimmed(value: object, what: str) -> str:
    """Require text with no leading or trailing spaces."""
    if not isinstance(value, str):
        raise ValueError(f"{what} must be text")
    if value != value.strip():
        raise ValueError(f"{what} must not start or end with spaces")
    return value


def validate_specialties(specialties: tuple[str, ...]) -> tuple[str, ...]:
    """Require distinct, non-empty, trimmed specialty strings."""
    for item in specialties:
        if not item.strip() or item != item.strip():
            raise ValueError("each specialty must be non-empty and trimmed")
    if len(set(specialties)) != len(specialties):
        raise ValueError("specialties must not contain duplicates")
    return specialties


def check_target(total: TotalKind, target: str | None, detail: str = "") -> None:
    """Validate `target` and `detail` for `total`, without echoing rejected
    text."""
    if total in STAGE_TOTALS:
        check_catalog_id(target, "target")
        if detail:
            raise ValueError("this total takes no detail")
        return
    spec = TARGETS.get(total)
    if spec is None:
        if target is not None:
            raise ValueError("this total takes no target")
        if detail:
            raise ValueError("this total takes no detail")
        return
    if target is None:
        if spec.required:
            assert spec.allowed is not None
            raise ValueError(f"target should be one of {', '.join(spec.allowed)}")
        if detail:
            raise ValueError("detail requires a target")
        return
    if spec.allowed is not None:
        if target not in spec.allowed:
            raise ValueError(f"target should be one of {', '.join(spec.allowed)}")
    else:
        check_catalog_id(target, "target")
    if detail:
        if not spec.allows_detail:
            raise ValueError("this total takes no detail")
        check_trimmed(detail, "detail")


def check_modifier_aim(total: TotalKind, affects: ModifierAim) -> None:
    """Require `affects` to be a valid aim supported by `total`."""
    if affects not in get_args(ModifierAim):
        raise ValueError("affects should be 'total' or 'botch_dice'")
    if affects == "botch_dice":
        spec = TARGETS.get(total)
        if spec is None or not spec.allows_botch_dice:
            raise ValueError("this total takes no botch_dice modifier")


def check_modifier_amount(affects: ModifierAim, amount: int) -> None:
    """Require an exact integer amount, bounded when aimed at botch dice."""
    check_int(amount, "Modifier amount")
    if affects == "botch_dice" and abs(amount) > MOST_BOTCH_MODIFIER:
        raise ValueError(
            f"botch_dice amount must be from -{MOST_BOTCH_MODIFIER} "
            f"to {MOST_BOTCH_MODIFIER}"
        )


def _check_bool(value: object, what: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{what} must be a bool.")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class Citation:
    """Where a rule or catalog entry is printed, and whether it is verified."""

    book: str
    page: int
    verified: bool

    def __post_init__(self) -> None:
        _check_non_blank(self.book, "Citation book")
        check_int(self.page, "Citation page", minimum=1)
        _check_bool(self.verified, "Citation verified")

    @property
    def printed(self) -> str:
        """As a screen cites it: the book's code, or its full title, then
        the page."""
        book = BOOK_CODES.get(self.book) or f"{self.book},"
        return f"{book} p. {self.page}"


@dataclass(frozen=True, slots=True, kw_only=True)
class HasState:
    """True while the character holds `state` (a plain id)."""

    state: str

    def __post_init__(self) -> None:
        check_plain_id(self.state, "state")


@dataclass(frozen=True, slots=True, kw_only=True)
class InCircumstance:
    """True on a roll whose roller claims `circumstance` (a plain id), such as
    one that involves sight (DE p. 88, Keen Vision)."""

    circumstance: str

    def __post_init__(self) -> None:
        check_plain_id(self.circumstance, "circumstance")


#: When a `Modifier` counts.
Condition = HasState | InCircumstance


@dataclass(frozen=True, slots=True, kw_only=True)
class Modifier:
    """One data-driven numeric effect carried by a catalog entry (ADR 0002)."""

    total: TotalKind
    #: Which of that kind it changes, such as a Characteristic or an Ability.
    target: str | None = None
    #: Which kind of a blanked entry it matches, such as a region for Area Lore.
    detail: str = ""
    #: Whether it changes the total itself or its stress-roll botch dice.
    affects: ModifierAim = "total"
    amount: int
    when: Condition | None = None

    def __post_init__(self) -> None:
        check_target(self.total, self.target, self.detail)
        check_modifier_aim(self.total, self.affects)
        check_modifier_amount(self.affects, self.amount)

    @property
    def circumstance(self) -> str:
        """The circumstance a roller must claim for it, or "" for none."""
        return self.when.circumstance if isinstance(self.when, InCircumstance) else ""


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogEntry:
    """What every authored entry has. Its `name` may hold one `{blank}` that
    whoever holds the entry fills in, as `Area Lore: {region}` does."""

    id: str
    name: str
    citation: Citation

    @property
    def verified(self) -> bool:
        return self.citation.verified

    @property
    def has_blank(self) -> bool:
        return NAME_BLANK.search(self.name) is not None

    @property
    def blank(self) -> str:
        """The word in the name's blank; empty if it has none."""
        found = NAME_BLANK.search(self.name)
        return found[1] if found else ""

    def label(self, detail: str = "") -> str:
        """The name with its blank filled by `detail`."""
        return fill_blank(self.name, detail)


@dataclass(frozen=True, slots=True, kw_only=True)
class GivenReputation:
    """A Reputation that whoever holds an entry has because of it, at a score
    of its own (DE p. 52)."""

    #: The catalog id of its type, a table measuring `reputation_type`.
    type: str
    #: Whether it is a bad one. No default, as the book doesn't always print it.
    bad: bool
    score: int
    #: What the character is known for. It may hold one `{blank}`, which the
    #: detail kept with the held entry fills.
    content: str

    def __post_init__(self) -> None:
        check_catalog_id(self.type, "Reputation type")
        check_int(self.score, "Reputation score", minimum=1)
        check_blank(_check_non_blank(self.content, "Reputation content"))


def check_given(given: Iterable[GivenReputation]) -> None:
    """ValueError if one entry could give the same Reputation twice: a blank
    may be filled with any words, so it needs a type of its own."""
    by_type: dict[str, list[str]] = {}
    for reputation in given:
        by_type.setdefault(reputation.type, []).append(reputation.content)
    for contents in by_type.values():
        blank = any(NAME_BLANK.search(content) for content in contents)
        if len(contents) > 1 and (blank or len(set(contents)) != len(contents)):
            raise ValueError("the same Reputation could be given twice")


def check_copies(most: int | None, alike: int | None, *, blank: bool) -> None:
    """ValueError unless an entry could be taken `most` times in all and
    `alike` times with one detail. With no `blank`, every copy is alike."""
    for limit in (most, alike):
        if limit is not None:
            check_int(limit, "Times it may be taken", minimum=1)
    if most is not None and (alike is None or alike > most):
        raise ValueError("most_alike can't be more than most_copies")
    if most != alike and not blank:
        raise ValueError("most_copies and most_alike differ and the name has no blank")


@dataclass(frozen=True, slots=True, kw_only=True)
class VirtueFlawAllowance(CatalogEntry):
    """What Virtues and Flaws one type of character may start with (DE p. 63)."""

    character_type: CharacterType
    #: The most points of Flaws, and the most Minor Flaws if there is a limit.
    flaw_points: int
    minor_flaws: int | None = None
    #: What each point of Flaws pays for, and the most they can ever pay for.
    virtue_points_per_flaw_point: int
    virtue_points: int
    #: The most points of each that should be Tainted, if there is any advice
    #: (DE p. 66).
    tainted_flaw_points: int | None = None
    tainted_virtue_points: int | None = None
    barred_sizes: tuple[VirtueSize, ...] = ()
    barred_categories: tuple[VirtueCategory, ...] = ()
    #: What every character of the type must and should hold.
    requires: tuple[Requirement, ...] = ()

    def __post_init__(self) -> None:
        check_steps([need.name for need in self.requires])
        check_status(None, None, self.requires)
        check_int(self.flaw_points, "Flaw points", minimum=0)
        if self.minor_flaws is not None:
            check_int(self.minor_flaws, "Minor Flaws", minimum=0)
        rate = self.virtue_points_per_flaw_point
        check_int(rate, "Virtue points per Flaw point", minimum=0)
        check_int(self.virtue_points, "Virtue points", minimum=0)
        for most in (self.tainted_flaw_points, self.tainted_virtue_points):
            if most is not None:
                check_int(most, "Tainted points", minimum=0)


@dataclass(frozen=True, slots=True, kw_only=True)
class Ability(CatalogEntry):
    type: AbilityType
    #: Whether a character with no experience in it can't use it at all, as
    #: the book's asterisk says (DE p. 157).
    needs_experience: bool
    #: Suggested specialties printed on the entry's page (DE p. 157).
    specialties: tuple[str, ...] = ()
    #: Whether one with experience in it has a specialty; None for as its type
    #: says.
    takes_specialization: bool | None = None
    #: The id of the one House whose members alone ever learn it.
    house: str | None = None
    #: The realm a Supernatural one is of, if the book says.
    realm: SupernaturalRealm | None = None
    #: Whether its score is how well a language is known.
    is_language: bool = False
    #: Whether using a Supernatural one may take getting through Magic
    #: Resistance, and whether being given such a one opens this to its holder
    #: (DE p. 158).
    may_penetrate: bool = False
    opened_by_penetrating: bool = False
    #: The book's whole description, word for word, as Markdown.
    text: str = ""
    #: A short version of a long `text`, in the app's words, to show first.
    summary: str = ""

    def __post_init__(self) -> None:
        validate_specialties(self.specialties)
        if self.house is not None:
            check_catalog_id(self.house, "House id")
        check_supernatural(self.type, self.realm, may_penetrate=self.may_penetrate)
        check_trimmed(self.text, "text")
        check_trimmed(self.summary, "summary")

    @property
    def own_realm(self) -> SupernaturalRealm | None:
        """The realm a Supernatural one is of: Magic, if the book doesn't say
        (DE p. 159). None for any other."""
        return (self.realm or "magic") if self.type == "supernatural" else None


def check_supernatural(
    type: AbilityType, realm: SupernaturalRealm | None, *, may_penetrate: bool
) -> None:
    """ValueError if what only a Supernatural Ability says is said of another."""
    if type != "supernatural" and (realm is not None or may_penetrate):
        raise ValueError("only a Supernatural Ability is of a realm or may penetrate")


@dataclass(frozen=True, slots=True, kw_only=True)
class AbilityTypeEntry(CatalogEntry):
    """Who may learn one type of Ability, and what the type asks of whoever
    does (DE pp. 157-159). A `Fact` that opens or closes the whole type names
    this entry's id."""

    type: AbilityType
    #: The only character types who may ever learn one; empty for any.
    character_types: tuple[CharacterType, ...] = ()
    #: The languages one of which learning it normally takes, and at what score.
    languages: tuple[str, ...] = ()
    language_score: int = 0
    takes_specialization: bool = True
    #: The book's words, and a short version of them if they are long.
    text: str = ""
    summary: str = ""

    def __post_init__(self) -> None:
        check_languages(self.languages, self.language_score)
        check_trimmed(self.text, "text")
        check_trimmed(self.summary, "summary")


def check_languages(languages: Collection[str], score: int) -> None:
    """ValueError unless each language is named once, and a score is asked of
    them if there are any."""
    named = {folded(check_trimmed(each, "language")) for each in languages}
    if not all(named) or len(named) != len(languages):
        raise ValueError("each language is named, and only once")
    check_int(score, "language_score", minimum=0)
    if bool(languages) != bool(score):
        raise ValueError("languages need a score, and a score its languages")


@dataclass(frozen=True, slots=True, kw_only=True)
class TargetSpec:
    """How a `TotalKind` accepts `Modifier.target`, `detail`, and `affects`."""

    #: Closed list of allowed names, or None when targets are catalog entry ids
    #: checked against `entry_kind` by the loader's cross-reference pass.
    allowed: tuple[str, ...] | None = None
    entry_kind: type[CatalogEntry] | None = None
    required: bool = True
    allows_detail: bool = False
    allows_botch_dice: bool = False


#: What a `Modifier` may name as its target, for each kind of total that takes
#: one (required or optional). Any other kind takes none.
TARGETS: Final[Mapping[TotalKind, TargetSpec]] = MappingProxyType(
    {
        "art": TargetSpec(allowed=ARTS, required=True),
        "characteristic": TargetSpec(allowed=CHARACTERISTICS, required=True),
        "ability": TargetSpec(
            entry_kind=Ability,
            required=False,
            allows_detail=True,
            allows_botch_dice=True,
        ),
    }
)


@dataclass(frozen=True, slots=True, kw_only=True)
class EntryRef:
    """A catalog entry named by another, with what fills its name's blank."""

    id: str
    detail: str = ""

    def __post_init__(self) -> None:
        check_catalog_id(self.id, "entry id")
        if self.detail != self.detail.strip():
            raise ValueError("detail must not start or end with spaces.")


@dataclass(frozen=True, slots=True, kw_only=True)
class PickOne:
    """A free entry chosen from a few the book names."""

    key: str
    name: str
    options: tuple[EntryRef, ...]

    def __post_init__(self) -> None:
        check_plain_id(self.key, "choice key")
        _check_non_blank(self.name, "choice name")
        if len(self.options) < 2 or len(set(self.options)) != len(self.options):
            raise ValueError("a choice needs two or more different options")


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenSlot:
    """A free entry of the player's own finding, of the kind described."""

    key: str
    name: str
    kind: VirtueKind
    size: VirtueSize
    #: The category it must be in, or the one it must not be in.
    category: VirtueCategory | None = None
    outside_category: VirtueCategory | None = None
    #: How many Minor ones fill it in place of one Major; 0 if none do.
    or_minors: int = 0
    #: What else it must be, in words, for the troupe to judge.
    about: str = ""

    def __post_init__(self) -> None:
        check_plain_id(self.key, "choice key")
        _check_non_blank(self.name, "choice name")
        if self.about != self.about.strip():
            raise ValueError("about must not start or end with spaces.")
        check_int(self.or_minors, "or_minors", minimum=0)
        if self.or_minors and self.size != "major":
            raise ValueError("only a Major slot can take Minor ones instead")


@dataclass(frozen=True, slots=True, kw_only=True)
class RequiredFlaw:
    """A Flaw that comes with what gives it, unless the troupe agrees on
    another in its place."""

    key: str
    name: str
    entry: EntryRef
    #: Its size, which a substitute must have too.
    size: VirtueSize
    #: Whether the book lets another take its place.
    substitute: bool = False

    def __post_init__(self) -> None:
        check_plain_id(self.key, "choice key")
        _check_non_blank(self.name, "choice name")


Choice = PickOne | OpenSlot | RequiredFlaw


@dataclass(frozen=True, slots=True, kw_only=True)
class Grants:
    """What an entry gives whoever chooses it."""

    entries: tuple[EntryRef, ...] = ()
    picks: tuple[PickOne, ...] = ()
    slots: tuple[OpenSlot, ...] = ()
    flaws: tuple[RequiredFlaw, ...] = ()
    #: Abilities given at a score of 1.
    abilities: tuple[EntryRef, ...] = ()
    #: Reputations its holder has while they hold it.
    reputations: tuple[GivenReputation, ...] = ()

    def __post_init__(self) -> None:
        check_given(self.reputations)
        keys = [choice.key for choice in self.choices]
        for named, what in (
            (keys, "choice keys"),
            (self.entries, "entries"),
            (self.abilities, "abilities"),
        ):
            if len(set(named)) != len(named):
                raise ValueError(f"{what} must not repeat")

    @property
    def choices(self) -> tuple[Choice, ...]:
        return (*self.picks, *self.slots, *self.flaws)


#: What a Virtue or Flaw may say is so of its holder, each read by a rule: that
#: they have no Confidence, that they may choose or learn the entry it names
#: though their type alone couldn't, that they can't learn the Abilities it
#: names whatever opens them, that they may be in the state it names, that they
#: have The Gift, and that they can't have a good Reputation.
FactName = Literal[
    "removes_confidence",
    "opens",
    "closes",
    "may_enter",
    "has_the_gift",
    "bars_positive_reputation",
]
#: Whether each names a target (a catalog id for `opens` and `closes`, a plain
#: state id for `may_enter`).
FACTS: Final[Mapping[FactName, bool]] = MappingProxyType(
    {
        "removes_confidence": False,
        "opens": True,
        "closes": True,
        "may_enter": True,
        "has_the_gift": False,
        "bars_positive_reputation": False,
    }
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Fact:
    """Something a held entry makes so, which is no number."""

    name: FactName
    target: str | None = None
    #: The one kind meant of an Ability it opens or closes; empty for every one.
    detail: str = ""
    #: The one creation stage at which it opens an Ability, whatever Abilities
    #: the stage lists; None for any time.
    stage: str | None = None
    #: Whether it closes an Ability only until play begins.
    creation_only: bool = False
    #: When it is so; always, if it doesn't say.
    when: Asked | None = None

    def __post_init__(self) -> None:
        check_trimmed(self.detail, "detail")
        if self.detail and self.name not in ("opens", "closes"):
            raise ValueError(f"{self.name} takes no detail")
        if self.stage is not None:
            if self.name != "opens":
                raise ValueError(f"{self.name} takes no stage")
            check_catalog_id(self.stage, "stage")
        if self.creation_only and self.name != "closes":
            raise ValueError(f"{self.name} is never for creation only")
        if FACTS[self.name] != (self.target is not None):
            needs = "needs a" if FACTS[self.name] else "takes no"
            raise ValueError(f"{self.name} {needs} target")
        if self.target is not None:
            if self.name in ("opens", "closes"):
                check_catalog_id(self.target, "target")
            else:
                check_plain_id(self.target, "target")
        # Either could make a fact wait on itself.
        asked = leaves(self.when) if self.when else ()
        if self.name == "may_enter" and states_named(asked):
            raise ValueError("being in one state can't let them be in another")
        if any(isinstance(leaf, HasFact) for leaf in asked):
            raise ValueError("a fact can't depend on a fact")

    @property
    def said(self) -> tuple[FactName, str | None, str, str | None]:
        """What it says, whenever it is so, as two of them compare."""
        return self.name, self.target, folded(self.detail), self.stage


@dataclass(frozen=True, slots=True, kw_only=True)
class IsOfType:
    """True of a character of `type`."""

    type: CharacterType


@dataclass(frozen=True, slots=True, kw_only=True)
class HasFact:
    """True of whoever holds a Virtue or Flaw that makes `fact` so."""

    fact: Fact

    def __post_init__(self) -> None:
        if self.fact.when is not None:
            raise ValueError("a fact asked for has no condition of its own")


@dataclass(frozen=True, slots=True, kw_only=True)
class Holds:
    """True of whoever holds from `least` to `most` Virtues and Flaws of one
    sort, those they were given for free included. The sort is one entry, or
    all that are like each of the others, any of which may be left out."""

    entry: str | None = None
    of_kind: VirtueKind | None = None
    size: VirtueSize | None = None
    category: VirtueCategory | None = None
    status_class: StatusClass | None = None
    #: A total that each changes at all times, as Large does Size.
    changes: TotalKind | None = None
    least: int = 0
    most: int | None = None

    def __post_init__(self) -> None:
        sort = (
            self.of_kind,
            self.size,
            self.category,
            self.status_class,
            self.changes,
        )
        if self.entry is not None:
            check_catalog_id(self.entry, "entry")
        if (self.entry is None) == (set(sort) == {None}):
            raise ValueError("holding needs an entry or a sort, and not both")
        check_int(self.least, "least", minimum=0)
        if self.most is not None:
            check_int(self.most, "most", minimum=self.least)
        elif not self.least:
            raise ValueError("holding needs a least or a most")

    def is_of(self, entry: VirtueOrFlaw) -> bool:
        """Whether `entry` is of the sort."""
        return (
            self.entry in (None, entry.id)
            and self.of_kind in (None, entry.kind)
            and self.size in (None, entry.size)
            and self.category in (None, entry.category)
            and self.status_class in (None, entry.status_class)
            and (self.changes is None or self.changes in entry.always_changes)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class IsOfHouse:
    """True of whoever is of that House."""

    house: str

    def __post_init__(self) -> None:
        check_catalog_id(self.house, "house")


@dataclass(frozen=True, slots=True, kw_only=True)
class HoldsKindVirtue:
    """True of whoever holds the Virtue that names the kind of Mythic Companion
    they chose (DE p. 63)."""


#: What a condition asks that is made of no other.
Leaf = HasState | IsOfType | IsOfHouse | HasFact | Holds | HoldsKindVirtue


@dataclass(frozen=True, slots=True, kw_only=True)
class Not:
    """True while `condition` is not."""

    condition: Leaf

    def __post_init__(self) -> None:
        if isinstance(self.condition, Holds) and self.condition.most is not None:
            raise ValueError("not holding takes a least alone")


@dataclass(frozen=True, slots=True, kw_only=True)
class AnyOf:
    """True while any of `conditions` is."""

    conditions: tuple[Leaf | Not, ...]

    def __post_init__(self) -> None:
        if len(self.conditions) < 2:
            raise ValueError("any of needs at least two conditions")


#: What a `Requirement` asks, or a `Fact` needs to be so. Neither turns on what
#: a roller claims.
Asked = Leaf | Not | AnyOf


def leaves(condition: Asked) -> tuple[Leaf, ...]:
    """Each thing `condition` asks, whether it is to be so or not."""
    parts = condition.conditions if isinstance(condition, AnyOf) else (condition,)
    return tuple(part.condition if isinstance(part, Not) else part for part in parts)


def states_named(asked: Iterable[Leaf]) -> tuple[str, ...]:
    """The id of each state any of `asked` names."""
    return tuple(leaf.state for leaf in asked if isinstance(leaf, HasState))


def entries_named(condition: Asked) -> tuple[str, ...]:
    """The id of each Virtue and Flaw `condition` names."""
    asked = leaves(condition)
    return tuple(leaf.entry for leaf in asked if isinstance(leaf, Holds) and leaf.entry)


def houses_named(condition: Asked) -> tuple[str, ...]:
    """The id of each House `condition` names."""
    asked = leaves(condition)
    return tuple(leaf.house for leaf in asked if isinstance(leaf, IsOfHouse))


def check_facts(facts: Collection[Fact]) -> None:
    """ValueError if one entry says the same thing twice, whenever it is so."""
    if len({fact.said for fact in facts}) != len(facts):
        raise ValueError("the same fact is given twice")


def check_steps(names: Collection[str]) -> None:
    """ValueError unless each step an allowance asks has a name of its own."""
    if not all(names) or len(set(names)) != len(names):
        raise ValueError("each requirement needs a name of its own")


@dataclass(frozen=True, slots=True, kw_only=True)
class Requirement:
    """What must or should be so of whoever holds an entry, or of a character
    of one type, or which other Social Status one may be held with. What an
    entry can't be held with is read of both, whichever of them says it."""

    condition: Asked
    strength: Strength = "must"
    #: What to say of it while it isn't so. Only a type an entry is barred to
    #: needs no words.
    words: str = ""
    #: The step of creation it is, for one that an allowance asks.
    name: str = ""
    citation: Citation

    def __post_init__(self) -> None:
        check_trimmed(self.words, "words")
        check_trimmed(self.name, "name")
        if states_named(leaves(self.condition)):
            raise ValueError("what is required can't be a state they are in")
        if self.allows_beside:
            asks = self.condition
            if not isinstance(asks, Holds) or (asks.least, asks.most) != (1, None):
                raise ValueError("what it may be held with is one or more of a sort")
        elif not self.words and not self.bars_a_type:
            raise ValueError("a requirement needs words")

    @property
    def allows_beside(self) -> bool:
        """Whether it asks nothing, and says what may be held with it."""
        return self.strength == "may_be_held_with"

    @property
    def bars_a_type(self) -> bool:
        """Whether it says only which types an entry is for."""
        asks = self.condition
        asks = asks.condition if isinstance(asks, Not) else asks
        return self.strength == "must" and isinstance(asks, IsOfType)


def check_status(
    category: VirtueCategory | None,
    status_class: StatusClass | None,
    requires: Iterable[Requirement],
) -> None:
    """ValueError if what only a Social Status says is said of anything else."""
    says = status_class is not None or any(need.allows_beside for need in requires)
    if says and category != "social_status":
        raise ValueError("only a Social Status has a class or may be held with one")


def check_realm(realm: SupernaturalRealm | None, *, tainted: bool) -> None:
    """ValueError if a Tainted entry says it is of a realm but the Infernal."""
    if tainted and realm not in (None, "infernal"):
        raise ValueError("a Tainted entry is always of the Infernal realm")


@dataclass(frozen=True, slots=True, kw_only=True)
class VirtueOrFlaw(CatalogEntry):
    kind: VirtueKind
    size: VirtueSize
    category: VirtueCategory
    status_class: StatusClass | None = None
    #: How many times it may be taken in all, and with the same detail. None is
    #: no limit. DE p. 63: only once, unless the entry says otherwise.
    most_copies: int | None = 1
    most_alike: int | None = 1
    #: The one realm it is ever of, if the book says. A Tainted one needn't
    #: say, as it is always of the Infernal (DE pp. 64, 66).
    realm: SupernaturalRealm | None = None
    tainted: bool = False
    modifiers: tuple[Modifier, ...] = ()
    #: The structural rule that works out what a `Modifier` can't say.
    handler: HandlerName | None = None
    #: What it gives its holder for free, for as long as they hold it.
    grants: Grants = Grants()
    #: What is so of its holder that is no number.
    facts: tuple[Fact, ...] = ()
    #: What must or should be so of whoever holds it, all of it.
    requires: tuple[Requirement, ...] = ()

    def __post_init__(self) -> None:
        check_facts(self.facts)
        check_copies(self.most_copies, self.most_alike, blank=self.has_blank)
        check_status(self.category, self.status_class, self.requires)
        check_realm(self.realm, tainted=self.tainted)

    def has_room(self, detail: str, held: Collection[str]) -> bool:
        """Whether one more may be taken with `detail`, beside copies with the
        details in `held`."""
        alike = sum(folded(each) == folded(detail) for each in held)
        return (self.most_copies is None or len(held) < self.most_copies) and (
            self.most_alike is None or alike < self.most_alike
        )

    @property
    def own_realm(self) -> SupernaturalRealm | None:
        """The one realm it is ever of, whatever is saved of it, if it has one."""
        return "infernal" if self.tainted else self.realm

    def realm_for(self, asked: SupernaturalRealm | None) -> SupernaturalRealm | None:
        """The realm it is held with by whoever asks for that one: only a
        Supernatural one has any, and it is Magic if neither they nor the book
        say (DE p. 64). ValueError for one it can't be of."""
        own = self.own_realm
        if self.category != "supernatural":
            if asked is not None:
                raise ValueError("Only a Supernatural Virtue or Flaw is of a realm.")
            return None
        if asked is not None and asked not in SUPERNATURAL_REALMS:
            raise ValueError("No Virtue or Flaw is of that realm.")
        if own and asked not in (None, own):
            raise ValueError(f"That is always of the {own.capitalize()} realm.")
        return own or asked or "magic"

    @property
    def always_changes(self) -> frozenset[TotalKind]:
        """Each total it adds to or takes from whatever else is so."""
        return frozenset(
            each.total
            for each in self.modifiers
            if each.when is None and each.affects == "total"
        )

    def facts_named(self, name: FactName) -> tuple[Fact, ...]:
        """Its facts called `name`, in the order the entry gives them, whether
        or not each is so now."""
        return tuple(fact for fact in self.facts if fact.name == name)


@dataclass(frozen=True, slots=True, kw_only=True)
class PendingWarping:
    """Warping Points a character starts with under a condition nothing here
    judges."""

    points: int
    condition: str
    citation: Citation

    def __post_init__(self) -> None:
        check_int(self.points, "Warping Points", minimum=1)
        _check_non_blank(self.condition, "condition")


@dataclass(frozen=True, slots=True, kw_only=True)
class House(CatalogEntry):
    """A Hermetic House (DE pp. 45-46). Its `name` leaves out "House"."""

    grants: Grants = Grants()
    warping: PendingWarping | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoreOf(EntryRef):
    """A score in an Ability, named by its catalog id."""

    score: int

    def __post_init__(self) -> None:
        EntryRef.__post_init__(self)
        check_int(self.score, "score", minimum=1)


@dataclass(frozen=True, slots=True, kw_only=True)
class KindPoints:
    """The points a Mythic Companion kind's own text gives, as it prints
    them, in place of what its holder's type allows."""

    #: Points of Virtues that no Flaw pays for.
    free_virtue_points: int = 0
    #: Points of Flaws that pay for the Virtues the kind requires. With none,
    #: the Flaws it requires pay for just those.
    flaws_owed: int = 0
    #: Points of Flaws they may take as well, and the points of Virtues each
    #: of those is worth.
    further_flaws: int = 0
    virtue_points_per_flaw_point: int = 2

    def __post_init__(self) -> None:
        check_int(self.free_virtue_points, "free_virtue_points", minimum=0)
        check_int(self.flaws_owed, "flaws_owed", minimum=0)
        check_int(self.further_flaws, "further_flaws", minimum=0)
        rate = self.virtue_points_per_flaw_point
        check_int(rate, "virtue_points_per_flaw_point", minimum=1)


@dataclass(frozen=True, slots=True, kw_only=True)
class MythicCompanionKind(CatalogEntry):
    """A kind of Mythic Companion (DE pp. 55-58)."""

    #: The Free Virtue that says they are of this kind, one of `free.entries`.
    type_virtue: str
    #: What it gives at no cost.
    free: Grants
    #: What whoever is of the kind must have, counted at its size.
    required: Grants = Grants()
    #: The least they have of each Ability by the end of creation.
    minimums: tuple[ScoreOf, ...] = ()
    #: None if its text gives no points of its own.
    points: KindPoints | None = None
    #: The book's whole description, word for word, as Markdown.
    text: str = ""
    #: A short version of a long `text`, in the app's words, to show first.
    summary: str = ""

    def __post_init__(self) -> None:
        check_trimmed(self.text, "text")
        check_trimmed(self.summary, "summary")
        if self.type_virtue not in {entry.id for entry in self.free.entries}:
            raise ValueError("type_virtue must be one of the free entries")
        # The two share one set of entries, Abilities and choice keys.
        Grants(
            **{
                part.name: (
                    *getattr(self.free, part.name),
                    *getattr(self.required, part.name),
                )
                for part in fields(Grants)
            }
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class StageAdvice:
    """What the book advises on a creation stage's Abilities and doesn't ask
    for, with its own page."""

    citation: Citation
    recommended: tuple[ScoreOf, ...] = ()
    #: The most that all but a few buy with the stage's experience.
    seldom_above: tuple[ScoreOf, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class LabWork:
    """What a season of lab work takes from a year's points, and the vis a
    year of it may use, with its own page."""

    citation: Citation
    season_points: int
    #: Pawns for each point of the stage's `lab_ability`.
    vis_per_score: int

    def __post_init__(self) -> None:
        check_int(self.season_points, "season_points", minimum=1)
        check_int(self.vis_per_score, "vis_per_score", minimum=1)


@dataclass(frozen=True, slots=True, kw_only=True)
class CreationStage(CatalogEntry):
    """A part of a character's life before play and the points it gives them
    (DE pp. 48-51), which is one creation budget, or one for each year of it.
    A point is one experience point, or one level of a spell."""

    #: The character types it is for; empty for any. A Virtue or Flaw that
    #: `opens` the stage lets its holder in as well.
    character_types: tuple[CharacterType, ...] = ()
    buys: tuple[Purchase, ...] = ("abilities",)
    #: Points whatever their age, and more for each year past `after_age`.
    xp: int = 0
    yearly_xp: int = 0
    after_age: int = 0
    #: How many years it takes, if it always takes as many.
    years: int = 0
    #: The stage that ends this one's years once it begins, for whoever it is
    #: open to.
    until: str | None = None
    #: The stage this one's years come after. Each of them is then a budget of
    #: its own, and a spend says which year it is from.
    follows: str | None = None
    lab_work: LabWork | None = None
    #: Ids of the only Abilities it may be spent on; empty for any.
    abilities: tuple[str, ...] = ()
    ability_types: tuple[AbilityType, ...] = ABILITY_TYPES
    #: Whether all of it goes into one Ability.
    one_ability: bool = False
    #: A stage whose Abilities this one can't be spent on.
    apart_from: str | None = None
    #: What can't fill the blank in the name of an Ability it buys, in any
    #: case, as Latin is nobody's native language (DE p. 164).
    refused_details: tuple[str, ...] = ()
    #: The id of the Ability a magus works magic by, which the limit on the
    #: level of a spell the stage buys counts, and the specialty in it that
    #: adds 1 (DE p. 50).
    lab_ability: str | None = None
    lab_specialty: str = ""
    #: The Abilities whoever goes through the stage must have.
    minimums: tuple[ScoreOf, ...] = ()
    advice: StageAdvice | None = None

    def __post_init__(self) -> None:
        check_int(self.xp, "xp", minimum=0)
        check_int(self.yearly_xp, "yearly xp", minimum=0)
        check_int(self.after_age, "after_age", minimum=0)
        if not self.xp and not self.yearly_xp:
            raise ValueError("a creation stage needs xp or yearly_xp")
        if not self.buys:
            raise ValueError("a creation stage needs something to buy")
        if len(set(self.buys)) < len(self.buys):
            raise ValueError("a creation stage buys each thing once")
        for ability in self.abilities:
            check_catalog_id(ability, "Ability id")
        if self.lab_ability is not None:
            check_catalog_id(self.lab_ability, "Ability id")
        elif self.lab_specialty:
            raise ValueError("a specialty needs its Ability")
        elif "spells" in self.buys:
            raise ValueError("a stage that buys spells needs the Ability they count")
        if not self.ability_types:
            raise ValueError("a creation stage needs an Ability type")
        for other in (self.apart_from, self.until, self.follows):
            if other is not None:
                check_catalog_id(other, "stage id")
                if other == self.id:
                    raise ValueError("a creation stage can't name itself")
        check_int(self.years, "years", minimum=0)
        if self.follows and (self.xp or self.after_age or self.until):
            raise ValueError("a stage that follows another gives only yearly_xp")
        if self.lab_work and not (self.follows and self.lab_ability):
            raise ValueError("lab work needs a stage to follow and an Ability")
        for detail in self.refused_details:
            _check_non_blank(detail, "refused detail")

    @property
    def unit(self) -> str:
        """What one of its points is."""
        if self.buys == ("spells",):
            return "spell level"
        return "point" if "spells" in self.buys else "experience point"

    def refuses(self, detail: str) -> bool:
        return folded(detail) in {folded(each) for each in self.refused_details}


@dataclass(frozen=True, slots=True, kw_only=True)
class CharacteristicEntry(CatalogEntry):
    """One of the eight Characteristics. Its id is the name a character's
    record keeps it under."""

    description: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Spell(CatalogEntry):
    """An authored spell. The catalog has only Formulaic ones so far: nothing
    here says whether a spell is a Ritual."""

    technique: Technique
    form: Form
    requisites: tuple[Art, ...] = ()
    level: int


def _check_table_cell(value: object, column: str) -> TableCell:
    if isinstance(value, str):
        return _check_non_blank(value, f"column {column!r}")
    return check_int(value, f"column {column!r}")


def validate_row_bounds(
    low: int | None, high: int | None
) -> tuple[int | None, int | None]:
    """Validate inclusive row bounds: exact integers, at least one bound, and
    `low <= high`."""
    if low is not None:
        check_int(low, "row low bound")
    if high is not None:
        check_int(high, "row high bound")
    if low is None and high is None:
        raise ValueError("each row needs at least one bound")
    if low is not None and high is not None and low > high:
        raise ValueError("row low bound must not exceed high bound")
    return low, high


def validate_row_values(
    values: Mapping[str, object],
) -> MappingProxyType[str, TableCell]:
    """Validate non-empty row cells with plain-id column names and non-blank
    text or exact integer values."""
    if not values:
        raise ValueError("each row must hold at least one value")
    checked: dict[str, TableCell] = {}
    for name, cell in values.items():
        check_plain_id(name, "column name")
        checked[name] = _check_table_cell(cell, name)
    return MappingProxyType(checked)


def _measure_spec(measures: TableMeasure) -> TableMeasureSpec:
    spec = TABLE_MEASURES.get(measures)
    if spec is None:
        raise ValueError("unknown table measure")
    return spec


def validate_table(
    measures: TableMeasure,
    columns: Mapping[str, ColumnType],
    rows: Iterable[tuple[tuple[int | None, int | None], Mapping[str, TableCell]]],
) -> MappingProxyType[str, ColumnType]:
    """Validate a table's measure, column schema, row cells and disjointness,
    returning its frozen column map."""
    spec = _measure_spec(measures)
    if not columns:
        raise ValueError("a table must declare at least one column")
    checked: dict[str, ColumnType] = {}
    for name, col_type in columns.items():
        check_plain_id(name, "column name")
        if col_type not in ("text", "number"):
            raise ValueError("column type must be 'text' or 'number'")
        checked[name] = col_type
    for req_name, req_type in spec.required_columns.items():
        if checked.get(req_name) != req_type:
            raise ValueError(
                f"tables measuring {measures!r} need {req_type} column {req_name!r}"
            )
    expected = checked.keys()
    bounds: list[tuple[int | None, int | None]] = []
    for row_bounds, values in rows:
        if values.keys() != expected:
            raise ValueError("every row must hold the table's declared columns")
        for col_name, col_type in checked.items():
            if (col_type == "text") != isinstance(values[col_name], str):
                raise ValueError(f"column {col_name!r} must hold {col_type} values")
        if spec.ease_factors:
            low, high = row_bounds
            if low is None or low != high or abs(low) > MOST_EASE_FACTOR:
                raise ValueError(
                    f"each row must be one Ease Factor from -{MOST_EASE_FACTOR} "
                    f"to {MOST_EASE_FACTOR}"
                )
        bounds.append(row_bounds)
    if not bounds:
        raise ValueError("a table must hold at least one row")
    ordered = sorted(bounds, key=lambda pair: (pair[0] is not None, pair[0] or 0))
    for (_, prev_high), (curr_low, _) in itertools.pairwise(ordered):
        if prev_high is None or curr_low is None or curr_low <= prev_high:
            raise ValueError("table rows must not overlap")
    return MappingProxyType(checked)


@dataclass(frozen=True, slots=True, kw_only=True)
class TableRow:
    """One row of a `CitedTable`: an inclusive bound (open on at most one end)
    mapped to named text or integer cells."""

    low: int | None = None
    high: int | None = None
    values: Mapping[str, TableCell]
    _hash: int = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        validate_row_bounds(self.low, self.high)
        frozen = validate_row_values(self.values)
        object.__setattr__(self, "values", frozen)
        object.__setattr__(
            self,
            "_hash",
            hash((self.low, self.high, tuple(sorted(frozen.items())))),
        )

    def __hash__(self) -> int:
        return self._hash

    def matches(self, value: int) -> bool:
        """True when `value` falls within this row's inclusive bounds."""
        check_int(value, "table lookup value")
        if self.low is not None and value < self.low:
            return False
        return self.high is None or value <= self.high

    def text(self, column: str) -> str:
        cell = self.values[column]
        if not isinstance(cell, str):
            raise ValueError(f"Column {column!r} holds a number, not text.")
        return cell

    def number(self, column: str) -> int:
        cell = self.values[column]
        if isinstance(cell, str):
            raise ValueError(f"Column {column!r} holds text, not a number.")
        return cell


@dataclass(frozen=True, slots=True, kw_only=True)
class CitedTable(CatalogEntry):
    """A book's lookup table: numbers or ranges mapped to named text or
    integer columns, found by what it `measures`."""

    measures: TableMeasure
    columns: Mapping[str, ColumnType]
    rows: tuple[TableRow, ...]
    _hash: int = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        check_catalog_id(self.id, "entry id")
        _check_non_blank(self.name, "CitedTable name")
        frozen = validate_table(
            self.measures,
            self.columns,
            (((row.low, row.high), row.values) for row in self.rows),
        )
        object.__setattr__(self, "columns", frozen)
        object.__setattr__(
            self,
            "_hash",
            hash(
                (
                    self.id,
                    self.name,
                    self.citation,
                    self.measures,
                    tuple(sorted(frozen.items())),
                    self.rows,
                )
            ),
        )

    def __hash__(self) -> int:
        return self._hash

    @property
    def is_only_one(self) -> bool:
        """Whether this table's measure allows at most one table per catalog."""
        return TABLE_MEASURES[self.measures].multiplicity == "one"

    def lookup(self, value: int) -> TableRow | None:
        """The unique row matching `value`, or None if none matches."""
        check_int(value, "table lookup value")
        for row in self.rows:
            if row.matches(value):
                return row
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class PackInfo:
    """The manifest of one loaded homebrew pack (`pack.json`, ADR 0049)."""

    name: str
    format_version: int

    def __post_init__(self) -> None:
        check_pack_name(self.name, "pack name")
        check_int(self.format_version, "format_version", minimum=1)


@dataclass(frozen=True, slots=True)
class Catalog:
    """Read-only lookup over loaded catalog entries, keyed by catalog id."""

    entries: Mapping[str, CatalogEntry]
    packs: Mapping[str, PackInfo] = field(default_factory=lambda: MappingProxyType({}))
    _hash: int = field(init=False, repr=False, compare=False)
    _tables_by_measure: Mapping[TableMeasure, tuple[CitedTable, ...]] = field(
        init=False, repr=False, compare=False
    )
    _allowances: Mapping[CharacterType, VirtueFlawAllowance] = field(
        init=False, repr=False, compare=False
    )
    _ability_types: Mapping[AbilityType, AbilityTypeEntry] = field(
        init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        frozen = MappingProxyType(dict(self.entries))
        frozen_packs = MappingProxyType(dict(self.packs))
        for pack_key, pack_info in frozen_packs.items():
            if pack_key != pack_info.name:
                raise ValueError(
                    f"Catalog pack key {pack_key!r} does not match pack name "
                    f"{pack_info.name!r}."
                )
        allowances: dict[CharacterType, VirtueFlawAllowance] = {}
        ability_types: dict[AbilityType, AbilityTypeEntry] = {}
        by_measure: dict[TableMeasure, list[CitedTable]] = {}
        for key, entry in frozen.items():
            if key != entry.id:
                raise ValueError(
                    f"Catalog key {key!r} does not match entry id {entry.id!r}."
                )
            if isinstance(entry, CitedTable):
                group = by_measure.setdefault(entry.measures, [])
                if entry.is_only_one and group:
                    raise ValueError(
                        f"Measure {entry.measures!r} holds only one table."
                    )
                group.append(entry)
            if isinstance(entry, VirtueFlawAllowance):
                if entry.character_type in allowances:
                    raise ValueError(
                        f"A {entry.character_type} has only one allowance."
                    )
                allowances[entry.character_type] = entry
            if isinstance(entry, AbilityTypeEntry):
                if entry.type in ability_types:
                    raise ValueError(f"The type {entry.type!r} has only one entry.")
                ability_types[entry.type] = entry
        object.__setattr__(self, "entries", frozen)
        object.__setattr__(self, "packs", frozen_packs)
        object.__setattr__(self, "_allowances", MappingProxyType(allowances))
        object.__setattr__(self, "_ability_types", MappingProxyType(ability_types))
        object.__setattr__(
            self,
            "_tables_by_measure",
            MappingProxyType({key: tuple(items) for key, items in by_measure.items()}),
        )
        object.__setattr__(
            self,
            "_hash",
            hash((tuple(sorted(frozen.items())), tuple(sorted(frozen_packs.items())))),
        )

    def __hash__(self) -> int:
        return self._hash

    def get(self, entry_id: str) -> CatalogEntry | None:
        return self.entries.get(entry_id)

    def allowance_for(self, kind: CharacterType) -> VirtueFlawAllowance | None:
        """What Virtues and Flaws that type may start with, or None if no
        entry says."""
        return self._allowances.get(kind)

    def ability_type(self, type: AbilityType) -> AbilityTypeEntry | None:
        """Who may learn that type of Ability, or None if no entry says."""
        return self._ability_types.get(type)

    def table_for(self, measures: TableMeasure) -> CitedTable | None:
        """The single table for a measure that holds one, or None if unloaded."""
        if _measure_spec(measures).multiplicity != "one":
            raise ValueError(
                f"Measure {measures!r} holds several tables; look one up by id."
            )
        found = self._tables_by_measure.get(measures)
        return found[0] if found else None

    def table(self, entry_id: str, *, measures: TableMeasure) -> CitedTable | None:
        """A loaded table by id, for a measure that holds several."""
        if _measure_spec(measures).multiplicity != "several":
            raise ValueError(
                f"Measure {measures!r} holds one table; look it up with table_for."
            )
        entry = self.entries.get(entry_id)
        if isinstance(entry, CitedTable) and entry.measures == measures:
            return entry
        return None

    def __contains__(self, entry_id: object) -> bool:
        return entry_id in self.entries

    def __len__(self) -> int:
        return len(self.entries)
