"""Immutable catalog value types (ADR 0002, ADR 0049).

Each shape an author writes is defined here once: a frozen dataclass whose
fields say what may be written and whose own checks say what else must be so.
Nothing here imports pydantic; `loader.py` reads authored JSON into these types
at the boundary.
"""

from __future__ import annotations

import itertools
import re
from collections import Counter
from collections.abc import (
    Callable,
    Collection,
    Generator,
    Iterable,
    Iterator,
    Mapping,
)
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field, fields, replace
from fractions import Fraction
from types import MappingProxyType
from typing import Annotated, Any, ClassVar, Final, Literal, cast, get_args

from ..records import (
    ARTS,
    BLANK_NAME,
    CHARACTERISTICS,
    FORMS,
    MAX_CHOICE_LENGTH,
    SUPERNATURAL_REALMS,
    TECHNIQUES,
    AbilityKey,
    AbilityXp,
    Art,
    Characteristic,
    CharacterType,
    Chosen,
    Form,
    NonBlankText,
    Purchase,
    SupernaturalRealm,
    TakenEntry,
    Technique,
    check_catalog_id,
    check_int,
    check_pack_name,
    check_plain_id,
    check_trait_score,
    choices_text,
    fold_text,
    in_order,
    parse_catalog_id,
)


class Authored:
    """A shape an author writes in JSON, read as strictly as it is declared."""

    __slots__ = ()
    __pydantic_config__: ClassVar[dict[str, Any]] = {"extra": "forbid", "strict": True}


class BadField(ValueError):
    """A refusal that says which field it is about, as a path from the shape
    that refuses."""

    def __init__(self, words: str, *path: str | int) -> None:
        super().__init__(words)
        self.path = path


@contextmanager
def naming(*path: str | int) -> Generator[None]:
    """Say that whatever is refused inside is about the field at `path`."""
    try:
        yield
    except ValueError as error:
        inner = error.path if isinstance(error, BadField) else ()
        raise BadField(str(error), *path, *inner) from None


@dataclass(frozen=True, slots=True)
class AtLeast:
    """Marks an authored integer's least value, refused in pydantic's own words
    with no value repeated, as a wrong type is."""

    least: int

    def __get_pydantic_core_schema__(
        self, source: object, handler: Callable[[object], dict[str, Any]]
    ) -> dict[str, Any]:
        return {**handler(source), "ge": self.least}


@dataclass(frozen=True, slots=True)
class NotWritten:
    """Marks a shape whose field `key` an author can't write where it is used."""

    key: str

    def __get_pydantic_core_schema__(
        self, source: object, handler: Callable[[object], dict[str, Any]]
    ) -> dict[str, Any]:
        return {
            "type": "function-before",
            "function": {"type": "no-info", "function": self._refuse},
            "schema": handler(source),
        }

    def _refuse(self, raw: object) -> object:
        if isinstance(raw, dict) and self.key in raw:
            raise ValueError(f"{self.key} can't be written here")
        return cast(object, raw)


def written_kind(raw: object) -> str | None:
    """The `kind` an authored object says it is: None if it doesn't say, and
    empty, which is no kind, if what it says isn't text."""
    if not isinstance(raw, dict) or "kind" not in raw:
        return None
    kind = cast(dict[str, object], raw)["kind"]
    return kind if isinstance(kind, str) else ""


def _unlabelled(raw: Mapping[str, object]) -> dict[str, object]:
    return {key: value for key, value in raw.items() if key != "kind"}


class ByKind:
    """Marks a union of conditions, each written with its class's `kind`. The
    plain dict it answers with is how pydantic takes a schema."""

    def __get_pydantic_core_schema__(
        self, source: object, handler: Callable[[object], dict[str, Any]]
    ) -> dict[str, Any]:
        shapes = get_args(source)
        choices = {
            shape.kind: {
                "type": "function-before",
                "function": {"type": "no-info", "function": _unlabelled},
                "schema": handler(shape),
            }
            for shape in shapes
        }
        if len(choices) != len(shapes):
            raise TypeError("two conditions are written with one kind")
        return {
            "type": "tagged-union",
            "discriminator": written_kind,
            "choices": choices,
        }


BY_KIND: Final = ByKind()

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

NAME_BLANK: Final = re.compile(rf"\{{({BLANK_NAME.pattern})\}}")


def check_blank(text: str, *, several: bool = False) -> str:
    """`text`, holding at most one `{blank}` unless it may hold `several`.
    ValueError for any other brace."""
    rest = NAME_BLANK.sub("", text, count=0 if several else 1)
    if "{" in rest or "}" in rest:
        many = "only a" if several else "one"
        raise ValueError(f"may hold {many} {{blank}} in lower-case words")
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
    "specialty_bonus",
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
#: What a blank asks for: the id of one of these, one of a list the book prints,
#: or words of the player's own.
BlankKind = Literal[
    "ability",
    "art",
    "form",
    "technique",
    "characteristic",
    "realm",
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
        # One table for each type of Reputation, its rows by Ease Factor.
        "reputation_type": TableMeasureSpec(
            multiplicity="several",
            required_columns={"distance": "text"},
            ease_factors=True,
            may_be_empty=True,
        ),
    }
)


def _check_non_blank(value: object, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{what} must not be empty.")
    return value


def check_counts(shape: object, *names: str, least: int = 0) -> None:
    """Require each field named to be `least` or more, or None where it may be."""
    for name in names:
        if (value := getattr(shape, name)) is not None:
            with naming(name):
                check_int(value, name, minimum=least)


def check_texts(shape: object, *names: str) -> None:
    """Require each field named to be trimmed text."""
    for name in names:
        with naming(name):
            check_trimmed(getattr(shape, name), name)


def folded(text: str) -> str:
    """`text` as it compares, whatever its spaces and case."""
    return fold_text(text)


def check_trimmed(value: object, what: str) -> str:
    """Require text with no leading or trailing spaces."""
    if not isinstance(value, str):
        raise ValueError(f"{what} must be text")
    if value != value.strip():
        raise ValueError(f"{what} must not start or end with spaces")
    return value


def validate_specialties(specialties: tuple[str, ...]) -> tuple[str, ...]:
    """Require distinct, non-empty, trimmed specialty strings."""
    seen: set[NonBlankText] = set()
    for item in specialties:
        try:
            key = NonBlankText(item)
        except ValueError:
            raise ValueError("each specialty must be non-empty and trimmed") from None
        if item != key.text:
            raise ValueError("each specialty must be non-empty and trimmed")
        if key in seen:
            raise ValueError("specialties must not contain duplicates")
        seen.add(key)
    return specialties


def check_target(total: TotalKind, target: str | None, detail: str = "") -> None:
    """Validate `target` and `detail` for `total`, without echoing rejected
    text."""
    if total in STAGE_TOTALS:
        with naming("target"):
            check_catalog_id(target, "target")
        if detail:
            raise BadField("this total takes no detail", "detail")
        return
    spec = TARGETS.get(total)
    if spec is None:
        if target is not None:
            raise BadField("this total takes no target", "target")
        if detail:
            raise BadField("this total takes no detail", "detail")
        return
    if target is None:
        if spec.required:
            assert spec.allowed is not None
            raise BadField(
                f"target should be one of {', '.join(spec.allowed)}", "target"
            )
        if detail:
            raise BadField("detail requires a target", "detail")
        return
    if spec.allowed is not None:
        if target not in spec.allowed:
            raise BadField(
                f"target should be one of {', '.join(spec.allowed)}", "target"
            )
    else:
        with naming("target"):
            check_catalog_id(target, "target")
    if detail:
        if not spec.allows_detail:
            raise BadField("this total takes no detail", "detail")
        with naming("detail"):
            check_trimmed(detail, "detail")


def check_modifier_aim(total: TotalKind, affects: ModifierAim) -> None:
    """Require `affects` to be a valid aim supported by `total`."""
    if affects not in get_args(ModifierAim):
        raise ValueError(f"affects should be {choices_text(ModifierAim)}")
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
class Citation(Authored):
    """Where a rule or catalog entry is printed, and whether it is verified."""

    book: str
    page: Annotated[int, AtLeast(1)]
    verified: bool

    def __post_init__(self) -> None:
        with naming("book"):
            book = NonBlankText(self.book)
        object.__setattr__(self, "book", book.text)
        check_int(self.page, "Citation page", minimum=1)
        _check_bool(self.verified, "Citation verified")

    @property
    def printed(self) -> str:
        """As a screen cites it: the book's code, or its full title, then
        the page."""
        book = BOOK_CODES.get(self.book) or f"{self.book},"
        return f"{book} p. {self.page}"


@dataclass(frozen=True, slots=True, kw_only=True)
class HasState(Authored):
    """True while the character holds `state` (a plain id)."""

    kind: ClassVar[Literal["character_state"]] = "character_state"
    state: str

    def __post_init__(self) -> None:
        with naming("state"):
            check_plain_id(self.state, "state")


@dataclass(frozen=True, slots=True, kw_only=True)
class InCircumstance(Authored):
    """True on a roll whose roller claims `circumstance` (a plain id), such as
    one that involves sight (DE p. 88, Keen Vision)."""

    kind: ClassVar[Literal["circumstance"]] = "circumstance"
    circumstance: str

    def __post_init__(self) -> None:
        with naming("circumstance"):
            check_plain_id(self.circumstance, "circumstance")


#: When a `Modifier` counts.
Condition = HasState | InCircumstance


@dataclass(frozen=True, slots=True, kw_only=True)
class Answer(Authored):
    """One answer to one blank of the entry that has it."""

    blank: str
    value: str

    def __post_init__(self) -> None:
        _check_non_blank(self.blank, "the blank an answer is to")
        _check_non_blank(self.value, "an answer")

    @property
    def key(self) -> tuple[str, str]:
        return self.blank, self.value

    def was_given(self, held: Held) -> bool:
        """Whether that blank of `held` is filled with that value."""
        return any((c.blank, c.value) == self.key for c in held.choices)


@dataclass(frozen=True, slots=True, kw_only=True)
class Modifier(Authored):
    """One data-driven numeric effect carried by a catalog entry (ADR 0002)."""

    total: TotalKind
    #: Which of that kind it changes, such as a Characteristic or an Ability.
    target: str | None = None
    #: Which kind of a blanked entry it matches, such as a region for Area Lore.
    detail: str = ""
    #: Whether it changes the total itself or its stress-roll botch dice.
    affects: ModifierAim = "total"
    amount: int
    #: The end furthest from 0 of an amount the book prints as a range, which
    #: starts at `amount`: the storyguide picks within it for each roll.
    amount_to: int | None = None
    #: The fewest botch dice that one taking some away may leave.
    floor: int = 0
    when: Annotated[Condition, BY_KIND] | None = None
    #: The blank whose answer is what it changes, in place of a `target`.
    chosen: str = ""
    #: Its limits on a Characteristic. One that raises it is for a saved score of
    #: at least `least_score`, and raises it to `most_score` at most, counting
    #: what others with a limit add. One that lowers it is for at most
    #: `most_score`, and lowers it to `least_score` at least. One of 0 holds the
    #: whole Characteristic to `most_score`.
    least_score: int | None = None
    most_score: int | None = None
    #: What must have been chosen as the entry was taken; anything, if None.
    if_chosen: Answer | None = None

    def __post_init__(self) -> None:
        if self.chosen:
            self._check_chosen()
        else:
            check_target(self.total, self.target, self.detail)
        for name in ("least_score", "most_score"):
            if getattr(self, name) is not None and self.total != "characteristic":
                raise BadField("this total has no saved score", name)
        with naming("affects"):
            check_modifier_aim(self.total, self.affects)
        with naming("amount"):
            check_modifier_amount(self.affects, self.amount)
        least, most = self.least_score, self.most_score
        holds = most is not None and least is None and not (self.chosen or self.when)
        if self.amount == 0 and not holds:
            raise ValueError("0 only holds one Characteristic to a most_score, always")
        if self.affects == "botch_dice" and self.limit is not None:
            raise ValueError("botch dice are raised or lowered to no score")
        if least is not None and most is not None and most < least:
            raise BadField("it is less than the least", "most_score")
        check_counts(self, "floor")
        if self.floor and not (self.affects == "botch_dice" and self.amount < 0):
            raise BadField("only what takes botch dice away has a floor", "floor")
        if self.amount_to is not None:
            self._check_range(self.amount_to)

    def _check_range(self, to: int) -> None:
        with naming("amount_to"):
            check_modifier_amount(self.affects, to)
            if self.amount * to <= 0 or abs(to) <= abs(self.amount):
                raise ValueError("it should be further from 0 than the amount")
            if not self.circumstance:
                raise ValueError("a range is picked from in a circumstance")
            if self.limit is not None:
                raise ValueError("a range takes no most_score")
            if self.floor:
                raise ValueError("a range takes no floor")

    def _check_chosen(self) -> None:
        if self.total not in AIMED_BY:
            raise BadField("this total takes no target", "chosen")
        if self.target is not None or self.detail:
            raise BadField("use 'chosen' or 'target', not both", "chosen")

    @property
    def limit(self) -> int | None:
        """The furthest score it raises, lowers or holds a Characteristic to."""
        return self.least_score if self.amount < 0 else self.most_score

    @property
    def amounts(self) -> range:
        """Every amount it may be."""
        ends = self.amount, self.amount if self.amount_to is None else self.amount_to
        return range(min(ends), max(ends) + 1)

    @property
    def circumstance(self) -> str:
        """The circumstance a roller must claim for it, or "" for none."""
        return self.when.circumstance if isinstance(self.when, InCircumstance) else ""


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogEntry(Authored):
    """What every authored entry has. Its `name` may hold one `{blank}` that
    whoever holds the entry fills in, as `Area Lore: {region}` does."""

    id: str
    name: str
    citation: Citation

    #: Whether its name may hold several blanks, each of which it declares.
    several_blanks: ClassVar[bool] = False

    def __post_init__(self) -> None:
        with naming("id"):
            check_catalog_id(self.id, "entry id")
            if self.id in ARTS:  # A creation ledger names an Art by that.
                raise ValueError("an entry's id can't be the name of an Art")
        with naming("name"):
            check_blank(
                _check_non_blank(self.name, "name"), several=self.several_blanks
            )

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

    def unfilled(self, word: str = "") -> str:
        """The name with its blank's own word, or `word`, in brackets, which
        some names have around the blank already."""
        word = word or self.blank
        return self.label(word if "({" in self.name else f"({word})")


@dataclass(frozen=True, slots=True, kw_only=True)
class GivenReputation(Authored):
    """A Reputation that whoever holds an entry has because of it, at a score
    of its own (DE p. 52)."""

    #: The catalog id of its type, a table measuring `reputation_type`.
    type: str
    #: Whether it is a bad one. No default, as the book doesn't always print it.
    bad: bool
    score: int
    #: What the character is known for. It may hold one `{blank}` that the entry
    #: declares.
    content: str
    #: What must have been chosen as the entry was taken; anything, if None.
    if_chosen: Answer | None = None

    def __post_init__(self) -> None:
        check_catalog_id(self.type, "Reputation type")
        check_int(self.score, "Reputation score", minimum=1)
        check_blank(_check_non_blank(self.content, "Reputation content"))


def _never_both(one: Answer | None, other: Answer | None) -> bool:
    """Whether those are two answers to one blank, which no copy has both of."""
    return bool(one and other and one.blank == other.blank and one != other)


def check_given(given: Iterable[GivenReputation]) -> None:
    """ValueError if one entry could give the same Reputation twice: a blank
    may be filled with any words, so it needs a type of its own."""
    for one, other in itertools.combinations(given, 2):
        if _never_both(one.if_chosen, other.if_chosen):
            continue
        blank = NAME_BLANK.search(one.content) or NAME_BLANK.search(other.content)
        if one.type == other.type and (blank or one.content == other.content):
            raise ValueError("the same Reputation could be given twice")


@dataclass(frozen=True, slots=True, kw_only=True)
class GivenTrait(Authored):
    """A Personality Trait that whoever holds an entry has because of it."""

    #: It may hold one `{blank}` that the entry declares.
    name: str
    score: int
    #: Whether its holder may have the Trait further from 0 than this.
    or_more: bool = False

    def __post_init__(self) -> None:
        with naming("name"):
            _check_non_blank(self.name, "Personality Trait name")
            check_blank(check_trimmed(self.name, "Personality Trait name"))
        with naming("score"):
            if not check_trait_score(self.score):
                raise ValueError("a Personality Trait given isn't 0")


@dataclass(frozen=True, slots=True, kw_only=True)
class TraitLimit(Authored):
    """What an entry holds its holder's Personality Traits to."""

    #: The lowest and highest score of any of them.
    least: int | None = None
    most: int | None = None
    #: What a higher Personality roll counts as.
    most_roll: int | None = None

    def __post_init__(self) -> None:
        for name in ("least", "most"):
            if (score := getattr(self, name)) is not None:
                with naming(name):
                    check_trait_score(score)
        check_counts(self, "most_roll")
        if (self.least, self.most, self.most_roll) == (None, None, None):
            raise ValueError("it limits nothing")
        if self.least is not None and not self.allows(self.least):
            raise ValueError("least can't be more than most")

    def allows(self, score: int) -> bool:
        """Whether one of their Personality Traits may be at that score."""
        return (self.least is None or score >= self.least) and (
            self.most is None or score <= self.most
        )


def check_copies(most: int | None, alike: int | None, *, blank: bool) -> None:
    """ValueError unless an entry could be taken `most` times in all and
    `alike` times with the same choices. Without a `blank` that tells one copy
    from another, every copy is alike."""
    for limit in (most, alike):
        if limit is not None:
            check_int(limit, "Times it may be taken", minimum=1)
    if most is not None and (alike is None or alike > most):
        raise ValueError("most_alike can't be more than most_copies")
    if most != alike and not blank:
        raise ValueError("most_copies and most_alike differ and it has no blank")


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
        CatalogEntry.__post_init__(self)
        with naming("requires"):
            check_steps([need.name for need in self.requires])
            check_status((), None, self.requires)
            if any(need.if_chosen for need in self.requires):
                raise ValueError("a type of character has no blanks")
        check_counts(
            self,
            "flaw_points",
            "minor_flaws",
            "virtue_points_per_flaw_point",
            "virtue_points",
            "tainted_flaw_points",
            "tainted_virtue_points",
        )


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
        CatalogEntry.__post_init__(self)
        with naming("specialties"):
            validate_specialties(self.specialties)
        if self.house is not None:
            with naming("house"):
                check_catalog_id(self.house, "House id")
        check_texts(self, "text", "summary")
        check_supernatural(self.type, self.realm, may_penetrate=self.may_penetrate)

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
        CatalogEntry.__post_init__(self)
        check_counts(self, "language_score")
        check_texts(self, "text", "summary")
        _check_languages(self.languages, self.language_score)


@dataclass(frozen=True, slots=True, kw_only=True)
class AbilityGroup(CatalogEntry):
    """Abilities the book names together, such as its social ones (DE p. 107) and
    those that need logic (DE p. 119), and that no type of Ability holds.
    `Catalog.grouped` says all that are in one."""

    #: The id of each.
    abilities: tuple[str, ...]
    #: The id of a group these are in too, as a pack adds to one it didn't write.
    adds_to: str | None = None

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        with naming("abilities"):
            if not self.abilities:
                raise ValueError("it needs an Ability")
            if len(set(self.abilities)) != len(self.abilities):
                raise ValueError("each is named once")
            for ability in self.abilities:
                check_catalog_id(ability, "Ability id")
        if self.adds_to is not None:
            with naming("adds_to"):
                check_catalog_id(self.adds_to, "group id")


def _check_languages(languages: Collection[str], score: int) -> None:
    """ValueError unless each language is named once, and a score is asked of
    them if there are any."""
    try:
        named = {NonBlankText(check_trimmed(each, "language")) for each in languages}
    except ValueError:
        raise ValueError("each language is named, and only once") from None
    if len(named) != len(languages):
        raise ValueError("each language is named, and only once")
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
        "characteristic": TargetSpec(
            allowed=CHARACTERISTICS, required=True, allows_botch_dice=True
        ),
        "ability": TargetSpec(
            entry_kind=Ability,
            required=False,
            allows_detail=True,
            allows_botch_dice=True,
        ),
        "creation_ability_cap": TargetSpec(
            entry_kind=Ability, required=False, allows_detail=True
        ),
        "specialty_bonus": TargetSpec(
            entry_kind=Ability, required=False, allows_detail=True
        ),
    }
)


#: The kinds of blank a `Modifier` of each total may be aimed by.
AIMED_BY: Final[Mapping[TotalKind, frozenset[BlankKind]]] = MappingProxyType(
    {
        "art": frozenset({"art", "form", "technique"}),
        "characteristic": frozenset({"characteristic"}),
        "ability": frozenset({"ability"}),
        "creation_ability_cap": frozenset({"ability"}),
        "specialty_bonus": frozenset({"ability"}),
    }
)


@dataclass(frozen=True, slots=True, kw_only=True)
class EntryRef(Authored):
    """A catalog entry named by another, with what fills its name's blank: a
    `detail`, or for a Virtue or Flaw its `choices`."""

    id: str
    detail: str = ""
    choices: tuple[Chosen, ...] = ()

    def __post_init__(self) -> None:
        check_catalog_id(self.id, "entry id")
        if self.detail != self.detail.strip():
            raise ValueError("detail must not start or end with spaces.")
        object.__setattr__(self, "choices", in_order(self.choices))

    @property
    def ability_key(self) -> AbilityKey:
        return AbilityKey(self.id, self.detail)


#: A Virtue, a Flaw or a spell as someone holds it or is to be given it.
Held = TakenEntry | EntryRef


def entry_ids_in(
    answers: Iterable[Chosen | Answer], entry: CatalogEntry | None
) -> tuple[str, ...]:
    """Each value in `answers` that names a catalog entry on `entry`."""
    if not isinstance(entry, VirtueOrFlaw):
        return tuple(answer.value for answer in answers)
    asking = {blank.name for blank in entry.asks if blank.asks_for_an_entry}
    return tuple(answer.value for answer in answers if answer.blank in asking)


def ids_chosen(held: Held, entry: CatalogEntry | None) -> tuple[str, ...]:
    """As `Catalog.chosen_ids`, where `entry` is what `held` is one of."""
    return entry_ids_in(held.choices, entry)


@dataclass(frozen=True, slots=True, kw_only=True)
class PickOne(Authored):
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
class OpenSlot(Authored):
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
class RequiredFlaw(Authored):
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
class GivenAbility(EntryRef):
    """An Ability that whoever holds an entry is given, by its catalog id."""

    #: The blank of that entry, one for the player's own words, that fills the
    #: Ability's own; empty if `detail` says which it is or it has none.
    chosen: str = ""

    def __post_init__(self) -> None:
        EntryRef.__post_init__(self)
        if self.choices:
            raise BadField("an Ability has a detail and no choices", "choices")
        if self.chosen and self.detail:
            raise BadField("use 'chosen' or 'detail', not both", "chosen")


@dataclass(frozen=True, slots=True, kw_only=True)
class Grants(Authored):
    """What an entry gives whoever chooses it."""

    entries: tuple[EntryRef, ...] = ()
    picks: tuple[PickOne, ...] = ()
    slots: tuple[OpenSlot, ...] = ()
    flaws: tuple[RequiredFlaw, ...] = ()
    #: Abilities given at a score of 1.
    abilities: tuple[GivenAbility, ...] = ()
    #: Reputations its holder has while they hold it.
    reputations: tuple[GivenReputation, ...] = ()
    #: Personality Traits its holder has while they hold it.
    traits: tuple[GivenTrait, ...] = ()

    def __post_init__(self) -> None:
        with naming("reputations"):
            check_given(self.reputations)
        with naming("traits"):
            named = [NonBlankText(given.name) for given in self.traits]
            if len(set(named)) != len(named):
                raise ValueError("the same Personality Trait is given twice")
        keys = [choice.key for choice in self.choices]
        for named, what in (
            (keys, "choice keys"),
            (self.entries, "entries"),
            ([(ref.ability_key, ref.chosen) for ref in self.abilities], "abilities"),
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
#: have The Gift, that they can't have a good Reputation, that having no
#: experience in an Ability hinders them less, that any 0 they roll with the
#: Ability it names is a botch, and that no specialty of theirs counts.
FactName = Literal[
    "removes_confidence",
    "opens",
    "closes",
    "may_enter",
    "has_the_gift",
    "bars_positive_reputation",
    "uses_untrained",
    "zero_always_botches",
    "ignores_specialties",
]
#: Those about Abilities, which name them by catalog id or by a blank.
_OF_ABILITIES: Final[frozenset[FactName]] = frozenset(
    {"opens", "closes", "zero_always_botches"}
)
#: Whether each names a target (a catalog id for those of `_OF_ABILITIES`, a
#: plain state id for `may_enter`).
FACTS: Final[Mapping[FactName, bool]] = MappingProxyType(
    {
        "removes_confidence": False,
        "opens": True,
        "closes": True,
        "may_enter": True,
        "has_the_gift": False,
        "bars_positive_reputation": False,
        "uses_untrained": False,
        "zero_always_botches": True,
        "ignores_specialties": False,
    }
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Fact(Authored):
    """Something a held entry makes so, which is no number."""

    name: FactName
    target: str | None = None
    #: The one kind meant of an Ability it names; empty for every one.
    detail: str = ""
    #: The blank whose every answer is an Ability it is of, in place of a `target`.
    chosen: str = ""
    #: The one creation stage at which it opens an Ability, whatever Abilities
    #: the stage lists; None for any time.
    stage: str | None = None
    #: Whether it closes an Ability only until play begins.
    creation_only: bool = False
    #: The creation stage that still teaches an Ability it closes. What was
    #: learned there stays open.
    apart_from: str | None = None
    #: The highest score it opens an Ability to, and then only as they are made;
    #: None for any score, in play as well.
    most_score: int | None = None
    #: When it is so; always, if it doesn't say.
    when: Annotated[Asked, BY_KIND] | None = None
    #: What must have been chosen as the entry was taken; anything, if None.
    if_chosen: Answer | None = None

    def __post_init__(self) -> None:
        check_trimmed(self.detail, "detail")
        if self.detail and self.name not in _OF_ABILITIES:
            raise ValueError(f"{self.name} takes no detail")
        if self.chosen:
            if self.name not in _OF_ABILITIES - {"opens"}:
                raise BadField(f"{self.name} takes no blank", "chosen")
            if self.target is not None or self.detail:
                raise BadField("use 'chosen' or 'target', not both", "chosen")
        if self.stage is not None:
            if self.name != "opens":
                raise ValueError(f"{self.name} takes no stage")
            check_catalog_id(self.stage, "stage")
        if self.creation_only and self.name != "closes":
            raise ValueError(f"{self.name} is never for creation only")
        if self.apart_from is not None:
            if self.name != "closes":
                raise BadField(f"{self.name} is apart from no stage", "apart_from")
            check_catalog_id(self.apart_from, "apart_from")
        if self.most_score is not None:
            if self.name != "opens":
                raise ValueError(f"{self.name} takes no most_score")
            if self.stage is not None:
                raise ValueError("it has either a stage or a most_score")
            check_counts(self, "most_score", least=1)
        if FACTS[self.name] != (self.target is not None or bool(self.chosen)):
            needs = "needs a" if FACTS[self.name] else "takes no"
            raise ValueError(f"{self.name} {needs} target")
        if self.target is not None:
            if self.name in _OF_ABILITIES:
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
    def said(self) -> tuple[FactName, str | None, str, str, str | None]:
        """What it says, whenever it is so, as two of them compare."""
        return self.name, self.target, folded(self.detail), self.chosen, self.stage

    def names(self, ability: AbilityKey) -> bool:
        """Whether it is of that kind of the Ability itself."""
        return self.target is not None and AbilityKey(self.target, self.detail).matches(
            ability
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class IsOfType(Authored):
    """True of a character of `type`."""

    kind: ClassVar[Literal["character_type"]] = "character_type"
    type: CharacterType


@dataclass(frozen=True, slots=True, kw_only=True)
class HasFact(Authored):
    """True of whoever holds a Virtue or Flaw that makes `fact` so."""

    kind: ClassVar[Literal["fact"]] = "fact"
    fact: Annotated[
        Fact, NotWritten("when"), NotWritten("if_chosen"), NotWritten("chosen")
    ]

    def __post_init__(self) -> None:
        if self.fact.when or self.fact.if_chosen or self.fact.chosen:
            raise ValueError("a fact asked for has no condition of its own")


#: What a condition may ask that a Virtue or Flaw gives.
GiftKind = Literal["personality_trait", "bad_reputation"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Holds(Authored):
    """True of whoever holds from `least` to `most` Virtues and Flaws of one
    sort, those they were given for free included. The sort is one entry, or
    all that are like each of the others, any of which may be left out."""

    kind: ClassVar[Literal["holds"]] = "holds"
    entry: str | None = None
    #: What must have been chosen as that one entry was taken; anything, if None.
    if_chosen: Answer | None = None
    of_kind: VirtueKind | None = None
    size: VirtueSize | None = None
    category: VirtueCategory | None = None
    #: A category that none of them is in as well.
    outside_category: VirtueCategory | None = None
    status_class: StatusClass | None = None
    #: A total that each changes at all times, as Large does Size.
    changes: TotalKind | None = None
    #: What each gives its holder.
    gives: GiftKind | None = None
    least: int = 0
    most: int | None = None

    def __post_init__(self) -> None:
        sort = (
            self.of_kind,
            self.size,
            self.category,
            self.outside_category,
            self.status_class,
            self.changes,
            self.gives,
        )
        if self.entry is not None:
            check_catalog_id(self.entry, "entry")
        if (self.entry is None) == (set(sort) == {None}):
            raise ValueError("holding needs an entry or a sort, and not both")
        if self.if_chosen and self.entry is None:
            raise BadField("only one entry has that blank", "if_chosen")
        check_int(self.least, "least", minimum=0)
        if self.most is not None:
            check_int(self.most, "most", minimum=self.least)
        elif not self.least:
            raise ValueError("holding needs a least or a most")

    def is_of(self, entry: VirtueOrFlaw, held: Held) -> bool:
        """Whether `entry`, as `held` has it, is of the sort."""
        return (
            self.entry in (None, entry.id)
            and entry.was_chosen(self.if_chosen, held)
            and self.of_kind in (None, entry.kind)
            and self.size in (None, entry.size)
            and (self.category is None or self.category in entry.categories(held))
            and self.outside_category not in entry.categories(held)
            and self.status_class in (None, entry.status_class)
            and (self.changes is None or self.changes in entry.always_changes)
            and (self.gives is None or self.gives in entry.gifts(held))
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class IsOfHouse(Authored):
    """True of whoever is of that House."""

    kind: ClassVar[Literal["house"]] = "house"
    house: str

    def __post_init__(self) -> None:
        check_catalog_id(self.house, "house")


@dataclass(frozen=True, slots=True, kw_only=True)
class HoldsKindVirtue(Authored):
    """True of whoever holds the Virtue that names the kind of Mythic Companion
    they chose (DE p. 63)."""

    kind: ClassVar[Literal["kind_virtue"]] = "kind_virtue"


#: What a condition asks that is made of no other.
Leaf = HasState | IsOfType | IsOfHouse | HasFact | Holds | HoldsKindVirtue


@dataclass(frozen=True, slots=True, kw_only=True)
class Not(Authored):
    """True while `condition` is not."""

    kind: ClassVar[Literal["not"]] = "not"
    condition: Annotated[Leaf, BY_KIND]

    def __post_init__(self) -> None:
        if isinstance(self.condition, Holds) and self.condition.most is not None:
            raise ValueError("not holding takes a least alone")


@dataclass(frozen=True, slots=True, kw_only=True)
class AnyOf(Authored):
    """True while any of `conditions` is."""

    kind: ClassVar[Literal["any_of"]] = "any_of"
    conditions: tuple[Annotated[Leaf | Not, BY_KIND], ...]

    def __post_init__(self) -> None:
        if len(self.conditions) < 2:
            raise ValueError("any of needs at least two conditions")


#: What a `Requirement` asks, or a `Fact` needs to be so. Neither turns on what
#: a roller claims.
Asked = Leaf | Not | AnyOf


@dataclass(frozen=True, slots=True, kw_only=True)
class IsAged(Authored):
    """True of whoever is from `least` to `most` years old."""

    kind: ClassVar[Literal["age"]] = "age"
    least: int | None = None
    most: int | None = None
    #: A Characteristic that takes its score from `least`, as in "(30 – Int)
    #: years old".
    less: Characteristic | None = None

    def __post_init__(self) -> None:
        if self.least is None and self.most is None:
            raise ValueError("an age needs a least or a most")
        check_counts(self, "least", "most", least=1)
        if self.most is not None and self.most < (self.least or 0):
            raise BadField("it is less than the least", "most")
        if self.less and (self.least is None or self.most is not None):
            raise BadField("it is taken from a least alone", "less")


@dataclass(frozen=True, slots=True, kw_only=True)
class HasScore(Authored):
    """True of whoever has at least the score of any of these Abilities. One
    that leaves out its detail is of any kind of it. Nothing that adds to a
    score in use counts."""

    kind: ClassVar[Literal["score"]] = "score"
    any_of: tuple[ScoreOf, ...]

    def __post_init__(self) -> None:
        if not self.any_of:
            raise BadField("it needs an Ability", "any_of")


@dataclass(frozen=True, slots=True, kw_only=True)
class HasCharacteristic(Authored):
    """True of whoever has at least that score in a Characteristic."""

    kind: ClassVar[Literal["characteristic"]] = "characteristic"
    characteristic: Characteristic
    least: int

    def __post_init__(self) -> None:
        check_int(self.least, "least")


@dataclass(frozen=True, slots=True, kw_only=True)
class JudgedAtTable(Authored):
    """What no record of a character says, such as where they were born, so
    that a `Requirement` can only remind of it."""

    kind: ClassVar[Literal["at_table"]] = "at_table"


#: What a `Requirement` alone asks, as a character is made.
Measured = IsAged | HasScore | HasCharacteristic | JudgedAtTable


def leaves(condition: Asked | Measured) -> tuple[Leaf, ...]:
    """Each thing `condition` asks of what they are and hold, whether it is to
    be so or not."""
    if isinstance(condition, Measured):
        return ()
    parts = condition.conditions if isinstance(condition, AnyOf) else (condition,)
    return tuple(part.condition if isinstance(part, Not) else part for part in parts)


def states_named(asked: Iterable[Leaf]) -> tuple[str, ...]:
    """The id of each state any of `asked` names."""
    return tuple(leaf.state for leaf in asked if isinstance(leaf, HasState))


def entries_named(condition: Asked | Measured) -> tuple[str, ...]:
    """The id of each Virtue and Flaw `condition` names."""
    asked = leaves(condition)
    return tuple(leaf.entry for leaf in asked if isinstance(leaf, Holds) and leaf.entry)


def houses_named(condition: Asked | Measured) -> tuple[str, ...]:
    """The id of each House `condition` names."""
    asked = leaves(condition)
    return tuple(leaf.house for leaf in asked if isinstance(leaf, IsOfHouse))


def check_facts(facts: Collection[Fact]) -> None:
    """ValueError if one copy of an entry could say the same thing twice,
    whenever it is so."""
    for one, other in itertools.combinations(facts, 2):
        if one.said == other.said and not _never_both(one.if_chosen, other.if_chosen):
            raise ValueError("the same fact is given twice")


def check_steps(names: Collection[str]) -> None:
    """ValueError unless each step an allowance asks has a name of its own."""
    if not all(names) or len(set(names)) != len(names):
        raise ValueError("each requirement needs a name of its own")


@dataclass(frozen=True, slots=True, kw_only=True)
class Requirement(Authored):
    """What must or should be so of whoever holds an entry, or of a character
    of one type, or which other Social Status one may be held with. What an
    entry can't be held with is read of both, whichever of them says it."""

    condition: Annotated[Asked | Measured, BY_KIND]
    strength: Strength = "must"
    #: What must have been chosen for the entry to ask it; anything, if None.
    if_chosen: Answer | None = None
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
        if isinstance(self.condition, JudgedAtTable) and self.strength != "should":
            raise BadField("what is judged at the table is only advice", "strength")
        if self.if_chosen and (self.allows_beside or self.bars_a_type):
            raise BadField("that holds whatever was chosen", "if_chosen")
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
    categories: Collection[VirtueCategory],
    status_class: StatusClass | None,
    requires: Iterable[Requirement],
) -> None:
    """ValueError if what only a Social Status says is said of anything else."""
    says = status_class is not None or any(need.allows_beside for need in requires)
    if says and "social_status" not in categories:
        raise ValueError("only a Social Status has a class or may be held with one")


def check_realm(realm: SupernaturalRealm | None, *, tainted: bool) -> None:
    """ValueError if a Tainted entry says it is of a realm but the Infernal."""
    if tainted and realm not in (None, "infernal"):
        raise ValueError("a Tainted entry is always of the Infernal realm")


@dataclass(frozen=True, slots=True, kw_only=True)
class Option(Authored):
    """One of the few things the book lists for a blank."""

    id: str
    name: str

    def __post_init__(self) -> None:
        check_plain_id(self.id, "option id")
        _check_non_blank(self.name, "option name")


@dataclass(frozen=True, slots=True, kw_only=True)
class Blank(Authored):
    """Something an entry leaves to whoever takes it, and what fills it."""

    #: As the entry's name has it in braces, if it does.
    name: str
    kind: BlankKind
    #: What may fill it, for a list.
    options: tuple[Option, ...] = ()
    #: The types of Ability that may fill it, for an Ability; any, if none is said.
    types: tuple[AbilityType, ...] = ()
    #: Whether two copies with different answers to it are different choices.
    tells_apart: bool = True
    #: What must have been chosen for a list before it for this to be asked;
    #: anything, if None.
    if_chosen: Answer | None = None
    #: Whether one or more different Abilities fill it, each a choice of its own.
    several: bool = False

    def __post_init__(self) -> None:
        with naming("name"):
            if not BLANK_NAME.fullmatch(self.name):
                raise ValueError("a blank is named in lower-case words")
            if len(self.name) > MAX_CHOICE_LENGTH:
                raise ValueError("a blank's name is too long")
        ids = [option.id for option in self.options]
        with naming("options"):
            if (self.kind == "list") != bool(ids):
                raise ValueError("a list needs its options, and nothing else has any")
            if len(set(ids)) != len(ids):
                raise ValueError("each option has an id of its own")
        if self.types and self.kind != "ability":
            raise BadField("only an Ability has a type", "types")
        if self.several and self.kind != "ability":
            raise BadField("only an Ability blank takes several", "several")

    @property
    def asks_for_an_entry(self) -> bool:
        """Whether what fills it is the id of a catalog entry."""
        return self.kind == "ability"

    def takes(self, ability: Ability) -> bool:
        """Whether an Ability blank may be filled with that one."""
        return not self.types or ability.type in self.types

    @property
    def ids(self) -> tuple[str, ...]:
        """The ids that may fill it, if they are few and always the same."""
        return tuple(each.id for each in self.options) or BLANK_IDS.get(self.kind, ())

    def shown(self, value: str) -> str:
        """`value` as the book writes it."""
        for option in self.options:
            if option.id == value:
                return option.name
        return value.capitalize() if value in self.ids else value


@dataclass(frozen=True, slots=True, kw_only=True)
class NotApplied(Authored):
    """An effect the entry has that nothing here works out: which moment of the
    app brings it and with which rules, or why it stays with the troupe."""

    effect: str
    moment: str = ""
    rules: str = ""
    at_table: str = ""

    def __post_init__(self) -> None:
        with naming("effect"):
            _check_non_blank(self.effect, "effect")
        check_texts(self, "effect", "moment", "rules", "at_table")
        if bool(self.moment) != bool(self.rules):
            raise ValueError("an effect to come needs its moment and its rules")
        if bool(self.moment) == bool(self.at_table):
            raise ValueError("say what will apply it, or why it stays at the table")


def check_abilities(named: tuple[EntryRef, ...]) -> None:
    """BadField unless each is an Ability's one kind, or every kind, once."""
    if any(ref.choices for ref in named):
        raise BadField("an Ability has a detail and no choices", "abilities")
    if len({ref.ability_key for ref in named}) != len(named):
        raise BadField("each is named once", "abilities")


def is_among(refs: tuple[EntryRef, ...], ability: str, detail: str) -> bool:
    """Whether they name that kind of the Ability, or every kind of it."""
    asked = AbilityKey(ability, detail)
    return any(ref.ability_key.matches(asked) for ref in refs)


@dataclass(frozen=True, slots=True, kw_only=True)
class MustSpend(Authored):
    """Experience that whoever holds the entry must spend on certain Abilities
    from what anyone is made with. It opens them for that much and no more. None
    may be a Supernatural Ability: an `opens` with a `most_score` is for those."""

    xp: int
    #: The Abilities it may go into, each of the one kind it says if it says one.
    abilities: tuple[EntryRef, ...]

    def __post_init__(self) -> None:
        check_counts(self, "xp", least=1)
        if not self.abilities:
            raise ValueError("it needs an Ability to be spent on")
        check_abilities(self.abilities)


@dataclass(frozen=True, slots=True, kw_only=True)
class CreationXp(Authored):
    """The experience a Virtue or Flaw gives its holder to spend as they are
    made, over what the years of their life give (DE pp. 71-116)."""

    #: Points whatever they have done, and more for each of up to so many years.
    xp: int = 0
    yearly_xp: int = 0
    years: int = 0
    #: The blank that says how many of those years there were: a list whose ids
    #: are the numbers from 0 to all of them. Empty if there were always as many.
    years_chosen: str = ""
    #: What it may be spent on: the Abilities named, each of the one kind it
    #: says if it says one, and any of these types or `AbilityGroup`s.
    abilities: tuple[EntryRef, ...] = ()
    ability_types: tuple[AbilityType, ...] = ()
    ability_groups: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        check_counts(self, "xp", "yearly_xp", "years")
        if bool(self.yearly_xp) != bool(self.years):
            raise ValueError("yearly_xp and years go together")
        if self.years_chosen and not self.years:
            raise BadField("it gives nothing for a year", "years_chosen")
        if not self.most:
            raise ValueError("it needs xp or yearly_xp")
        if not (self.abilities or self.ability_types or self.ability_groups):
            raise ValueError("it needs an Ability, a type or a group to be spent on")
        check_abilities(self.abilities)
        for name, named in (
            ("ability_types", self.ability_types),
            ("ability_groups", self.ability_groups),
        ):
            if len(set(named)) != len(named):
                raise BadField("each is named once", name)

    @property
    def most(self) -> int:
        """All it can give."""
        return self.xp + self.yearly_xp * self.years


@dataclass(frozen=True, slots=True, kw_only=True)
class CreationChange(Authored):
    """What each change an entry makes to a rule of creation says it is of."""

    #: The blank whose answer is what it is of, or the ids of the
    #: `AbilityGroup`s it is of every Ability of.
    chosen: str = ""
    ability_groups: tuple[str, ...] = ()
    #: The creation stage that what it changes is left as it was for.
    apart_from: str | None = None

    def __post_init__(self) -> None:
        if self.chosen and self.ability_groups:
            raise ValueError("it is of a blank or of some groups, and not both")
        if len(set(self.ability_groups)) != len(self.ability_groups):
            raise BadField("each is named once", "ability_groups")
        for group in self.ability_groups:
            check_catalog_id(group, "ability_groups")
        if self.apart_from is not None:
            check_catalog_id(self.apart_from, "apart_from")

    @property
    def names_some(self) -> bool:
        """Whether it is of some alone, and not of every Ability."""
        return bool(self.chosen or self.ability_groups)


@dataclass(frozen=True, slots=True, kw_only=True)
class XpIncrease(CreationChange):
    """A part as much again that experience counts for once spent as its holder
    is made: a half for an Affinity (DE p. 69) and a quarter for a Linguist (p.
    91). It is taken of all that was spent on one Art or Ability, less what came
    from the stage it is `apart_from`, and rounded up."""

    numerator: int
    denominator: int

    def __post_init__(self) -> None:
        CreationChange.__post_init__(self)
        check_counts(self, "numerator", "denominator", least=1)
        if not self.names_some:
            raise ValueError("it needs a blank or some groups to be of")

    @property
    def part(self) -> Fraction:
        return Fraction(self.numerator, self.denominator)


@dataclass(frozen=True, slots=True, kw_only=True)
class AbilityCap(CreationChange):
    """One change to the highest score an Ability may start with (DE p. 48). An
    Ability they put any experience of the stage it is `apart_from` in is left
    as it was."""

    #: The score the book prints. For some Abilities, it takes the place of what
    #: their age allows; for every one, none may start above it.
    most: int | None = None
    #: Which way half of what their age allows is rounded.
    halved: Literal["up", "down"] | None = None
    #: Whether their age limits it no more.
    lifted: bool = False

    def __post_init__(self) -> None:
        CreationChange.__post_init__(self)
        if self.most is not None:
            check_counts(self, "most", least=1)
        if [self.most is not None, bool(self.halved), self.lifted].count(True) != 1:
            raise ValueError("it gives a most, halves the limit or lifts it")
        if self.apart_from and not self.names_some:
            raise BadField("only what is of some Abilities has one", "apart_from")


@dataclass(frozen=True, slots=True, kw_only=True)
class CreationRules(Authored):
    """What an entry changes of the rules its holder is made by."""

    xp_increases: tuple[XpIncrease, ...] = ()
    ability_caps: tuple[AbilityCap, ...] = ()
    #: Whether it halves the experience each stage gives, rounded down.
    halves_xp: bool = False

    def __post_init__(self) -> None:
        said = [(cap.chosen, cap.ability_groups) for cap in self.ability_caps]
        if len(set(said)) != len(said):
            raise BadField("two are of the same Abilities", "ability_caps")

    @property
    def changes(self) -> tuple[tuple[str, int, CreationChange], ...]:
        """Each change that names what it is of, with the field it is in and
        its place there."""
        return tuple(
            (name, index, change)
            for name, changes in (
                ("xp_increases", self.xp_increases),
                ("ability_caps", self.ability_caps),
            )
            for index, change in enumerate(changes)
        )


def folded_choice(chosen: Chosen) -> tuple[str, str, str]:
    """`chosen` as it compares, whatever its spaces and case."""
    return chosen.blank, folded(chosen.value), folded(chosen.detail)


@dataclass(frozen=True, slots=True, kw_only=True)
class VirtueOrFlaw(CatalogEntry):
    several_blanks: ClassVar[bool] = True

    kind: VirtueKind
    size: VirtueSize
    category: VirtueCategory
    #: The other types the book prints for it: those it is as well, or those it
    #: may be instead, whichever is chosen as it is taken.
    and_categories: tuple[VirtueCategory, ...] = ()
    or_categories: tuple[VirtueCategory, ...] = ()
    #: What whoever takes it chooses. Each blank in its name is one.
    blanks: tuple[Blank, ...] = ()
    #: Whether no two of its blanks may be filled with the same thing.
    choices_differ: bool = False
    #: The book's whole text, word for word, as Markdown, and a short version of
    #: a long one, in the app's words, to show first.
    text: str = ""
    summary: str = ""
    #: What the text says that nothing here applies.
    not_applied: tuple[NotApplied, ...] = ()
    status_class: StatusClass | None = None
    #: How many times it may be taken in all, and with the same choices. None is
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
    creation_xp: CreationXp | None = None
    #: The creation stages whose experience its own takes the place of.
    replaces_stages: tuple[str, ...] = ()
    must_spend: MustSpend | None = None
    trait_limit: TraitLimit | None = None
    creation: CreationRules = CreationRules()

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        with naming("grants"):
            if self.grants.flaws:
                raise ValueError(
                    "a Flaw that comes with it and counts goes in requires"
                )
        with naming("facts"):
            check_facts(self.facts)
        check_texts(self, "text", "summary")
        self._check_categories()
        self._check_blanks()
        self._check_creation()
        told = any(blank.tells_apart for blank in self.asks)
        check_copies(self.most_copies, self.most_alike, blank=told)
        check_status(self.all_categories, self.status_class, self.requires)
        if self.replaces_stages and self.creation_xp is None:
            raise BadField("it has no experience in their place", "replaces_stages")
        if len(set(self.replaces_stages)) != len(self.replaces_stages):
            raise BadField("each is named once", "replaces_stages")
        check_realm(self.realm, tainted=self.tainted)
        if self.creation_xp and (named := self.creation_xp.years_chosen):
            ids = {id for b in self.blanks if b.name == named for id in b.ids}
            if ids != {str(years) for years in range(self.creation_xp.years + 1)}:
                raise BadField(
                    "the ids of that blank's list aren't the numbers from 0 to all",
                    "creation_xp",
                    "years_chosen",
                )

    def _check_categories(self) -> None:
        if self.and_categories and self.or_categories:
            raise BadField("its types are joined one way", "or_categories")
        every = self.all_categories
        if len(set(every)) != len(every):
            joined = "and_categories" if self.and_categories else "or_categories"
            raise BadField("each type is named once", joined)

    def _check_creation(self) -> None:
        """ValueError for a rule of creation about a blank the entry hasn't, or
        that isn't always filled once, or that can't name what the rule is of."""
        kinds = {
            blank.name: blank.kind
            for blank in self.blanks
            if not (blank.several or blank.if_chosen)
        }
        for name, index, change in self.creation.changes:
            if not change.chosen:
                continue
            may_be = AIMED_BY["ability"]
            if isinstance(change, XpIncrease):
                may_be |= AIMED_BY["art"]
            with naming("creation", name, index, "chosen"):
                if change.chosen not in kinds:
                    raise ValueError("the entry has no such blank")
                if kinds[change.chosen] not in may_be:
                    raise ValueError("that blank can't name what the rule is of")

    def _check_blanks(self) -> None:
        """ValueError for a blank that its name, a Reputation or a Personality
        Trait has and it doesn't declare as filled once, whatever else is
        chosen, and for a `Modifier` or a `Fact` aimed by one it hasn't or that
        can't be what that is of."""
        kinds = {blank.name: blank.kind for blank in self.blanks}
        once = {b.name for b in self.blanks if not (b.several or b.if_chosen)}
        several = {b.name for b in self.blanks if b.several}
        with naming("blanks"):
            if len(kinds) != len(self.blanks) or TYPE_BLANK in kinds:
                raise ValueError(f"each needs a name of its own, not {TYPE_BLANK!r}")
        if self.choices_differ and len(kinds) < 2:
            raise BadField("it has no two blanks to tell apart", "choices_differ")
        written = [("name", self.name)]
        written += [("grants", given.content) for given in self.grants.reputations]
        written += [("grants", given.name) for given in self.grants.traits]
        for where, text in written:
            if not once >= set(NAME_BLANK.findall(text)):
                raise BadField("a {blank} in it isn't one of its blanks", where)
        self._check_aims()
        for index, fact in enumerate(self.facts):
            if fact.chosen and kinds.get(fact.chosen) != "ability":
                raise BadField(
                    "the entry has no such blank for an Ability",
                    "facts",
                    index,
                    "chosen",
                )
            if fact.name == "zero_always_botches" and fact.chosen in several:
                raise BadField(
                    f"{fact.name} is of one Ability", "facts", index, "chosen"
                )
        for index, given in enumerate(self.grants.abilities):
            if not given.chosen:
                continue
            with naming("grants", "abilities", index, "chosen"):
                if given.chosen not in once:
                    raise ValueError("the entry has no such blank")
                if kinds[given.chosen] != "words":
                    raise ValueError("that blank doesn't take the player's own words")
        ranges = {m.amounts for m in self.modifiers if m.amount_to is not None}
        if len(ranges) > 1:
            raise BadField("one range is picked from for all of them", "modifiers")
        answers: set[tuple[str, str]] = set()
        for index, blank in enumerate(self.asks):
            lead = blank.if_chosen
            if lead and (lead.blank not in once or lead.key not in answers):
                raise BadField(
                    "that isn't an answer to a list before it",
                    "blanks",
                    index,
                    "if_chosen",
                )
            answers |= {(blank.name, each) for each in blank.ids}
        for path, items in (
            (("facts",), self.facts),
            (("modifiers",), self.modifiers),
            (("grants", "reputations"), self.grants.reputations),
            (("requires",), self.requires),
        ):
            for index, item in enumerate(items):
                asked = item.if_chosen
                if asked and asked.key not in answers:
                    raise BadField(
                        "that isn't an answer to a list of the entry's",
                        *path,
                        index,
                        "if_chosen",
                    )

    def _check_aims(self) -> None:
        """ValueError for a `Modifier` aimed by a blank that may go unfilled
        while it counts, or that can't be what its total is of."""
        aims = {blank.name: blank for blank in self.blanks if not blank.several}
        for index, modifier in enumerate(self.modifiers):
            if not modifier.chosen:
                continue
            with naming("modifiers", index, "chosen"):
                blank = aims.get(modifier.chosen)
                if not blank or blank.if_chosen not in (None, modifier.if_chosen):
                    raise ValueError("the entry has no such blank")
                if blank.kind not in AIMED_BY[modifier.total]:
                    raise ValueError("that blank can't name what this total is of")

    @property
    def all_categories(self) -> tuple[VirtueCategory, ...]:
        """Each type the book prints for it, whichever it is taken as."""
        return (self.category, *self.and_categories, *self.or_categories)

    @property
    def asks(self) -> tuple[Blank, ...]:
        """Everything chosen as it is taken: its blanks, and which of its types
        it is if the book gives a choice."""
        if not self.or_categories:
            return self.blanks
        types = tuple(
            Option(id=each, name=each.replace("_", " ").title())
            for each in self.all_categories
        )
        chosen = Blank(name=TYPE_BLANK, kind="list", options=types, tells_apart=False)
        return (*self.blanks, chosen)

    def asked_of(self, held: Held) -> tuple[Blank, ...]:
        """Of all it asks, what it does ask while `held` so."""
        return tuple(b for b in self.asks if self.was_chosen(b.if_chosen, held))

    def answer(self, held: Held, blank: str) -> Chosen | None:
        """What fills that blank as `held` has it, if anything does."""
        return next((c for c in held.choices if c.blank == blank), None)

    def categories(self, held: Held) -> tuple[VirtueCategory, ...]:
        """Each type it counts as while it is held so."""
        if not self.or_categories:
            return (self.category, *self.and_categories)
        chosen = self.answer(held, TYPE_BLANK)
        return tuple(
            each for each in self.all_categories if chosen and each == chosen.value
        ) or (self.category,)

    def years_of(self, held: Held) -> int:
        """The years its experience counts, as `held` has it; none while that
        isn't chosen."""
        gives = self.creation_xp
        if gives is None or not gives.years_chosen:
            return gives.years if gives else 0
        chosen = self.answer(held, gives.years_chosen)
        every = range(gives.years + 1)
        return next((n for n in every if chosen and chosen.value == str(n)), 0)

    def are_alike(self, one: Held, other: Held) -> bool:
        """Whether two copies of it count as the same choice."""

        def told(copy: Held) -> list[tuple[str, str, str]]:
            telling = {blank.name for blank in self.asked_of(copy) if blank.tells_apart}
            return sorted(folded_choice(c) for c in copy.choices if c.blank in telling)

        return told(one) == told(other)

    def has_room(self, wanted: Held, held: Collection[Held]) -> bool:
        """Whether one more may be taken as `wanted` has it, beside `held`."""
        alike = sum(self.are_alike(each, wanted) for each in held)
        return (self.most_copies is None or len(held) < self.most_copies) and (
            self.most_alike is None or alike < self.most_alike
        )

    @property
    def own_realm(self) -> SupernaturalRealm | None:
        """The one realm it is ever of, whatever is saved of it, if it has one."""
        return "infernal" if self.tainted else self.realm

    def may_have_a_realm(self, held: Held) -> bool:
        return "supernatural" in self.categories(held)

    def realm_for(
        self, asked: SupernaturalRealm | None, held: Held
    ) -> SupernaturalRealm | None:
        """The realm it is `held` with by whoever asks for that one: only a
        Supernatural one has any, and it is Magic if neither they nor the book
        say (DE p. 64). ValueError for one it can't be of."""
        own = self.own_realm
        if not self.may_have_a_realm(held):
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
            if each.when is None and each.affects == "total" and not each.if_chosen
        )

    def was_chosen(self, asked: Answer | None, held: Held) -> bool:
        """Whether `held` has that answer to a blank it is asked now, or none is
        looked for."""
        if asked is None:
            return True
        led = next((b.if_chosen for b in self.asks if b.name == asked.blank), None)
        return asked.was_given(held) and self.was_chosen(led, held)

    def modifiers_of(self, held: Held) -> tuple[Modifier, ...]:
        """Its Modifiers that are for what was chosen, as it is held so."""
        return tuple(m for m in self.modifiers if self.was_chosen(m.if_chosen, held))

    def reputations(self, held: Held) -> tuple[GivenReputation, ...]:
        """The Reputations it gives while it is held so."""
        given = self.grants.reputations
        return tuple(each for each in given if self.was_chosen(each.if_chosen, held))

    def gifts(self, held: Held) -> frozenset[GiftKind]:
        """Which of the gifts a condition may ask of it gives as `held` has it."""
        found: set[GiftKind] = set()
        if self.grants.traits:
            found.add("personality_trait")
        if any(each.bad for each in self.reputations(held)):
            found.add("bad_reputation")
        return frozenset(found)

    def facts_named(self, name: FactName) -> tuple[Fact, ...]:
        """Its facts called `name`, in the order the entry gives them, whether
        or not each is so now."""
        return tuple(fact for fact in self.facts if fact.name == name)


@dataclass(frozen=True, slots=True, kw_only=True)
class PendingWarping(Authored):
    """Warping Points a character starts with under a condition nothing here
    judges."""

    points: int
    condition: str
    citation: Citation

    def __post_init__(self) -> None:
        check_counts(self, "points", least=1)
        with naming("condition"):
            _check_non_blank(self.condition, "condition")


def check_chosen(entry: CatalogEntry, *names: str) -> None:
    """ValueError if what a House or a kind of Mythic Companion gives has a
    Reputation or a Personality Trait in it, or an Ability named by a blank."""
    for name in names:
        with naming(name):
            given: Grants = getattr(entry, name)
            if given.reputations or given.traits:
                raise ValueError(
                    "only a Virtue or Flaw may give Reputations or Personality Traits"
                )
            if any(ability.chosen for ability in given.abilities):
                raise ValueError("it has no blanks for 'chosen' to name")


@dataclass(frozen=True, slots=True, kw_only=True)
class House(CatalogEntry):
    """A Hermetic House (DE pp. 45-46). Its `name` leaves out "House"."""

    grants: Grants = Grants()
    warping: PendingWarping | None = None

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        check_chosen(self, "grants")


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoreOf(EntryRef):
    """A score in an Ability, named by its catalog id."""

    score: int

    def __post_init__(self) -> None:
        EntryRef.__post_init__(self)
        if self.choices:
            raise BadField("an Ability has a detail and no choices", "choices")
        check_int(self.score, "score", minimum=1)


@dataclass(frozen=True, slots=True, kw_only=True)
class KindPoints(Authored):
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
        check_counts(self, "free_virtue_points", "flaws_owed", "further_flaws")
        check_counts(self, "virtue_points_per_flaw_point", least=1)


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
        CatalogEntry.__post_init__(self)
        check_chosen(self, "free", "required")
        check_texts(self, "text", "summary")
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
class Culture(CatalogEntry):
    """A society and the Social Statuses it offers (DE pp. 64-65). Nothing
    holds a character to theirs, and they keep no record of it."""

    #: The id of each, in the order the book lists them.
    statuses: tuple[str, ...]

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        with naming("statuses"):
            if not self.statuses:
                raise ValueError("a culture offers at least one")
            if len(set(self.statuses)) != len(self.statuses):
                raise ValueError("each is named once")
            for status in self.statuses:
                check_catalog_id(status, "status")


@dataclass(frozen=True, slots=True, kw_only=True)
class StageAdvice(Authored):
    """What the book advises on a creation stage's Abilities and doesn't ask
    for, with its own page."""

    citation: Citation
    recommended: tuple[ScoreOf, ...] = ()
    #: The most that all but a few buy with the stage's experience.
    seldom_above: tuple[ScoreOf, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class LabWork(Authored):
    """What a season of lab work takes from a year's points, and the vis a
    year of it may use, with its own page."""

    citation: Citation
    season_points: int
    #: Pawns for each point of the stage's `lab_ability`.
    vis_per_score: int

    def __post_init__(self) -> None:
        check_counts(self, "season_points", "vis_per_score", least=1)


@dataclass(frozen=True, slots=True, kw_only=True)
class CreationStage(CatalogEntry):
    """A part of a character's life before play and the points it gives them
    (DE pp. 48-51), which is one creation budget, or one for each year of it.
    A point is one experience point, or one level of a spell."""

    #: The character types it is for; empty for any. A Virtue or Flaw that
    #: `opens` the stage lets its holder in as well.
    character_types: tuple[CharacterType, ...] = ()
    #: Whether only what they hold opens it, whatever type they are.
    only_if_opened: bool = False
    #: Its name over a narrow column; empty for its whole name.
    short: str = ""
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
    #: The stage whose years stop for this one's and go on after them, for
    #: whoever this one is open to.
    interrupts: str | None = None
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
        CatalogEntry.__post_init__(self)
        check_texts(self, "short")
        check_counts(self, "xp", "yearly_xp", "after_age", "years")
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
        if self.only_if_opened and self.character_types:
            raise ValueError("a stage only an entry opens is for no type")
        for other in (self.apart_from, self.until, self.follows, self.interrupts):
            if other is not None:
                check_catalog_id(other, "stage id")
                if other == self.id:
                    raise ValueError("a creation stage can't name itself")
        others = self.xp or self.after_age or self.until or self.interrupts
        if self.follows and others:
            raise ValueError("a stage that follows another gives only yearly_xp")
        if self.interrupts and not self.years:
            raise ValueError("a stage that interrupts another takes some years")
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
        if not detail.strip():
            return False
        return NonBlankText(detail) in {
            NonBlankText(each) for each in self.refused_details
        }

    def lists(self, ability: Ability, detail: str) -> bool:
        """Whether that kind of the Ability is among those it may be spent on,
        as every one is of a stage that names none."""
        return not self.abilities or ability.id in self.abilities


@dataclass(frozen=True, slots=True, kw_only=True)
class GivenStage(CreationStage):
    """What a Virtue or Flaw gives its holders to spend, as a stage that only
    they have. Its id is the entry's, and no author writes one."""

    gives: CreationXp
    #: The id of every Ability in the groups it may be spent on.
    grouped: frozenset[str] = frozenset()

    def lists(self, ability: Ability, detail: str) -> bool:
        return (
            ability.type in self.gives.ability_types
            or ability.id in self.grouped
            or is_among(self.gives.abilities, ability.id, detail)
        )

    def kinds(self, ability: Ability) -> set[str]:
        """Each kind of the Ability it names."""
        return {
            ref.detail
            for ref in self.gives.abilities
            if ref.id == ability.id and ref.detail
        }


@dataclass(frozen=True, slots=True, kw_only=True)
class CharacteristicEntry(CatalogEntry):
    """One of the eight Characteristics. Its id is the name a character's
    record keeps it under."""

    description: str

    def __post_init__(self) -> None:
        with naming("id"):
            if self.id not in CHARACTERISTICS:
                raise ValueError("should be one of the eight Characteristics")
        CatalogEntry.__post_init__(self)
        with naming("description"):
            _check_non_blank(self.description, "description")


@dataclass(frozen=True, slots=True, kw_only=True)
class Spell(CatalogEntry):
    """An authored spell. The catalog has only Formulaic ones so far: nothing
    here says whether a spell is a Ritual."""

    technique: Technique
    form: Form
    requisites: tuple[Art, ...] = ()
    level: int

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        check_counts(self, "level", least=1)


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
        if col_type not in get_args(ColumnType):
            raise ValueError(f"column type must be {choices_text(ColumnType)}")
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
    if not bounds and not spec.may_be_empty:
        raise ValueError("a table must hold at least one row")
    ordered = sorted(bounds, key=lambda pair: (pair[0] is not None, pair[0] or 0))
    for (_, prev_high), (curr_low, _) in itertools.pairwise(ordered):
        if prev_high is None or curr_low is None or curr_low <= prev_high:
            raise ValueError("table rows must not overlap")
    return MappingProxyType(checked)


@dataclass(frozen=True, slots=True, kw_only=True)
class TableRow(Authored):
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
        CatalogEntry.__post_init__(self)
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
class PackInfo(Authored):
    """The manifest of one loaded Content pack (`pack.json`, ADR 0049)."""

    name: str
    format_version: int

    def __post_init__(self) -> None:
        with naming("name"):
            check_pack_name(self.name, "pack name")
        check_int(self.format_version, "format_version", minimum=1)


def _spelt_out(entry_id: str) -> str:
    """What an id no entry has is called: the name a Virtue or Flaw of the book
    is made from, and any other as it stands."""
    if not entry_id.startswith("vf_"):
        return entry_id
    words = entry_id.removeprefix("vf_").split("_")
    small = {"a", "and", "for", "in", "of", "the", "to", "with"}
    return " ".join(
        word if at and word in small else word.capitalize()
        for at, word in enumerate(words)
    )


def _bracketed(name: str, parts: Collection[str]) -> str:
    return f"{name} ({', '.join(parts)})" if parts else name


@dataclass(frozen=True, slots=True, kw_only=True)
class OutOfPlay:
    """A saga's own source as it stands while its entries take no part in play."""

    source_id: str
    prefix: str
    title: str
    #: Its entries by id, but for any this version can't read.
    entries: Mapping[str, CatalogEntry]
    #: Why it doesn't pass this version's checks; empty if it was only disabled.
    problem: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "entries", MappingProxyType(dict(self.entries)))


@dataclass(frozen=True, slots=True)
class Catalog:
    """Read-only lookup over loaded catalog entries, keyed by catalog id."""

    #: What is in play: all that may be taken, and all that has any effect.
    entries: Mapping[str, CatalogEntry]
    packs: Mapping[str, PackInfo] = field(default_factory=lambda: MappingProxyType({}))
    #: The saga's own sources that aren't. Only names and text are read from
    #: them, by `known`.
    out_of_play: tuple[OutOfPlay, ...] = ()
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
    _ability_groups: tuple[AbilityGroup, ...] = field(
        init=False, repr=False, compare=False
    )
    #: Every creation stage, in the order they are loaded.
    creation_stages: tuple[CreationStage, ...] = field(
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
        groups = tuple(e for e in frozen.values() if isinstance(e, AbilityGroup))
        object.__setattr__(self, "_ability_groups", groups)
        stages = tuple(e for e in frozen.values() if isinstance(e, CreationStage))
        object.__setattr__(self, "creation_stages", stages)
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
        """The entry in play with that id."""
        return self.entries.get(entry_id)

    def known(self, entry_id: str) -> CatalogEntry | None:
        """The entry with that id, in play or not: to say what a held one is
        called and what it reads, never for what it does."""
        if (entry := self.entries.get(entry_id)) is not None:
            return entry
        out = self.set_aside(entry_id)
        return None if out is None else out.entries.get(entry_id)

    def chosen_ids(self, held: Held) -> tuple[str, ...]:
        """The id of each entry that fills a blank of `held`. Words are no
        entry's id, whatever they say. While nothing says what `held` asks for,
        each answer may be one."""
        return ids_chosen(held, self.known(held.id))

    def set_aside(self, entry_id: str) -> OutOfPlay | None:
        """The source out of play that the id is from, if it is from one."""
        prefix = entry_id.partition(":")[0]
        return next(
            (out for out in self.out_of_play if out.prefix == prefix != entry_id), None
        )

    def without(self, prefixes: Collection[str]) -> Catalog:
        """The catalog as it is with none of the packs called `prefixes`."""
        return Catalog(
            {
                entry_id: entry
                for entry_id, entry in self.entries.items()
                if parse_catalog_id(entry_id).prefix not in prefixes
            },
            {name: info for name, info in self.packs.items() if name not in prefixes},
        )

    def budget(self, entry_id: str) -> CreationStage | None:
        """The creation budget with that id: a stage, or what the Virtue or Flaw
        gives its holders to spend. None if it is neither."""
        entry = self.get(entry_id)
        if isinstance(entry, VirtueOrFlaw) and (gives := entry.creation_xp):
            return GivenStage(
                id=entry.id,
                name=NAME_BLANK.sub(r"\1", entry.name),
                citation=entry.citation,
                xp=gives.most,
                gives=gives,
                grouped=self.grouped(*gives.ability_groups),
            )
        return entry if isinstance(entry, CreationStage) else None

    def grouped(self, *groups: str) -> frozenset[str]:
        """The id of every Ability in those `AbilityGroup`s, with those of each
        group that adds to one of them."""
        inside = [*groups]
        found: set[str] = set()
        for name in inside:  # It grows as what adds to each is found.
            for group in self._ability_groups:
                if group.id == name:
                    found.update(group.abilities)
                elif group.adds_to == name and group.id not in inside:
                    inside.append(group.id)
        return frozenset(found)

    def label(self, held: Held | AbilityXp) -> str:
        """What a held thing is called, each of its blanks filled by what was
        chosen and by the blank's own word while nothing is. What fills a blank
        its name leaves out follows in brackets, but for its type, for several
        answers to one blank and for an answer that only led to another."""
        entry = self.known(held.id)
        if entry is None:
            choices = () if isinstance(held, AbilityXp) else held.choices
            said = [held.detail, *(c.value for c in choices)]
            return _bracketed(_spelt_out(held.id), [each for each in said if each])
        if isinstance(held, AbilityXp) or not isinstance(entry, VirtueOrFlaw):
            return entry.label(held.detail)
        held = self.as_chosen(held)
        unsaid = {TYPE_BLANK, *NAME_BLANK.findall(entry.name)}
        asked = entry.asked_of(held)
        unsaid |= {blank.if_chosen.blank for blank in asked if blank.if_chosen}
        rest = [
            self._shown(entry, chosen)
            for blank in asked
            if blank.name not in unsaid
            and not blank.several
            and (chosen := entry.answer(held, blank.name))
        ]
        return _bracketed(self.filled(entry, held, entry.name), rest)

    def filled(self, entry: VirtueOrFlaw, held: Held, text: str) -> str:
        """`text` of that entry with its blanks filled as `held` has them."""

        def fill(blank: re.Match[str]) -> str:
            chosen = entry.answer(held, blank[1])
            return self._shown(entry, chosen) if chosen else blank[1]

        return NAME_BLANK.sub(fill, text)

    def answered(self, entry: VirtueOrFlaw, held: Held, text: str) -> str | None:
        """As `filled`; None while a blank in `text` has no answer."""
        if all(entry.answer(held, blank) for blank in NAME_BLANK.findall(text)):
            return self.filled(entry, held, text)
        return None

    def _shown(self, entry: VirtueOrFlaw, chosen: Chosen) -> str:
        for blank in entry.asks:
            if blank.name == chosen.blank and blank.kind != "ability":
                return blank.shown(chosen.value)
        ability = self.known(chosen.value)
        if not isinstance(ability, Ability):
            return chosen.value
        return ability.label(chosen.detail)

    def ref_of(self, held: Held) -> EntryRef:
        """What `held` is and what fills its blanks, however long ago it was
        saved, so that it can be told from what else may be taken or given."""
        now = self.as_chosen(held)
        return EntryRef(id=now.id, detail=now.detail, choices=now.choices)

    def as_chosen[H: Held](self, held: H) -> H:
        """`held` with its answers as choices. One saved before an entry said
        what its blank asks for has its one answer as its detail: words, which
        may be longer than a choice, or the name of what now has an id."""
        entry = self.known(held.id)
        if (
            held.choices
            or not held.detail
            or not isinstance(entry, VirtueOrFlaw)
            or len(entry.blanks) != 1
        ):
            return held
        [blank] = entry.blanks
        value = self._id_named(blank, held.detail)
        value = (value or held.detail)[:MAX_CHOICE_LENGTH].strip()
        chosen = (Chosen(blank=blank.name, value=value),)
        return replace(held, detail="", choices=chosen)

    def _id_named(self, blank: Blank, name: str) -> str:
        """The id of the first thing of that name that may fill `blank`, if there
        is one: a book's own is loaded before what a pack adds. An Ability with a
        blank of its own isn't found by its name."""
        named = {each: blank.shown(each) for each in blank.ids}
        if blank.kind == "ability":
            named = {
                each.id: each.name
                for each in self.entries.values()
                if isinstance(each, Ability) and not each.has_blank
            }
        found = (each for each, said in named.items() if folded(said) == folded(name))
        return next(found, "")

    def are_alike(self, one: Held, other: Held) -> bool:
        """Whether both are of one entry and count as the same choice of it."""
        entry = self.get(one.id)
        if one.id != other.id:
            return False
        if isinstance(entry, VirtueOrFlaw):
            return entry.are_alike(self.as_chosen(one), self.as_chosen(other))
        return [*map(folded_choice, one.choices)] == [
            *map(folded_choice, other.choices)
        ]

    def check_choices(
        self, held: Held, *, every: bool = True, kept: Collection[Chosen] = ()
    ) -> None:
        """ValueError unless what `held` chooses are answers its Virtue or Flaw
        may have, one for each blank it asks as `held` has it, or different ones
        for a blank that takes several, and none is missing where `every` one is
        needed. Those `kept` as they were saved may be any. Of one the catalog
        lacks, only that no blank is filled twice can be checked."""
        entry = self.get(held.id)
        blanks = entry.asked_of(held) if isinstance(entry, VirtueOrFlaw) else ()
        asks = {blank.name: blank for blank in blanks}
        several = {blank.name for blank in blanks if blank.several}

        def told(chosen: Chosen) -> tuple[str, ...]:
            return folded_choice(chosen) if chosen.blank in several else (chosen.blank,)

        given = [chosen.blank for chosen in held.choices]
        said = Counter(map(told, held.choices))
        new = tuple(Counter(held.choices) - Counter(kept))
        if any(said[told(chosen)] > 1 for chosen in new):
            raise ValueError("Each choice is made once.")
        if not isinstance(entry, VirtueOrFlaw):
            return
        if held.detail or not asks.keys() >= {chosen.blank for chosen in new}:
            raise ValueError(
                "That Virtue or Flaw has no such choice."
                if asks
                else "That Virtue or Flaw has nothing to fill in."
            )
        for chosen in new:
            self._check_choice(asks[chosen.blank], chosen)
        if entry.choices_differ:
            own = {blank.name for blank in entry.blanks if blank.name in asks}
            said = [folded_choice(c)[1:] for c in held.choices if c.blank in own]
            if any(said.count(folded_choice(c)[1:]) > 1 for c in new if c.blank in own):
                raise ValueError("Its choices must differ.")
        if missing := [name for name in asks if every and name not in given]:
            raise ValueError(
                f"That Virtue or Flaw needs its {' and its '.join(missing)} chosen."
            )

    def aimed_at(self, entry: VirtueOrFlaw, held: Held, blank: str) -> Chosen | None:
        """What `held` chose for that blank, for a `Modifier` to change. None if
        it chose nothing, or what the blank may no longer be filled with."""
        return next(self.all_aimed_at(entry, held, blank), None)

    def all_aimed_at(
        self, entry: VirtueOrFlaw, held: Held, name: str
    ) -> Iterator[Chosen]:
        """Each answer of `held` to that blank, if it asks it, that may still
        fill it."""
        for blank in entry.asked_of(held):
            for chosen in held.choices:
                if blank.name == name == chosen.blank:
                    with suppress(ValueError):
                        self._check_choice(blank, chosen)
                        yield chosen

    def _check_choice(self, blank: Blank, chosen: Chosen) -> None:
        ability = self.get(chosen.value) if blank.kind == "ability" else None
        if isinstance(ability, Ability):
            if not blank.takes(ability):
                types = " or ".join(each.capitalize() for each in blank.types)
                raise ValueError(
                    f"Its {blank.name} must be an Ability of type {types}."
                )
            if ability.has_blank and not chosen.detail:
                raise ValueError(f"Say which {ability.blank} the Ability is of.")
            if chosen.detail and not ability.has_blank:
                raise ValueError("That Ability has nothing to fill in.")
        elif chosen.detail:
            raise ValueError("Only an Ability that is chosen has more to say.")
        elif blank.kind != "words" and chosen.value not in blank.ids:
            raise ValueError(f"What is chosen can't be its {blank.name}.")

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
