"""The saga's records: frozen dataclasses the core reads and the store keeps.

A record knows nothing of how it is stored. `Kept` carries the settings the
store's door checks everything it keeps against (no unknown field, no value
of the wrong type), as a plain dict so the core never imports pydantic.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import Field, dataclass, field, replace
from enum import StrEnum
from types import MappingProxyType, UnionType
from typing import (
    Any,
    ClassVar,
    Final,
    Literal,
    TypeAliasType,
    TypeGuard,
    Union,
    cast,
    get_args,
    get_origin,
)

Season = Literal["Spring", "Summer", "Autumn", "Winter"]
SEASONS: tuple[Season, ...] = get_args(Season)

MedallionSet = Literal[
    "stained_glass",
    "illuminated",
    "wax_seal",
    "enamel",
    "book_of_hours",
    "pen_and_wash",
]
MEDALLION_SETS: tuple[MedallionSet, ...] = get_args(MedallionSet)
STAINED_GLASS: Final[MedallionSet] = "stained_glass"

WhoRolls = Literal["app", "allowed", "every"]
WHO_ROLLS_VALUES: tuple[WhoRolls, ...] = get_args(WhoRolls)
WHO_ROLLS_APP: Final[WhoRolls] = "app"
WHO_ROLLS_LABELS: Final[Mapping[WhoRolls, str]] = {
    "app": "The app rolls",
    "allowed": "Entered dice allowed",
    "every": "Every die entered",
}


def who_rolls_named(said: str) -> WhoRolls | None:
    """Match an exact stored `WhoRolls` key, or None."""
    for choice in WHO_ROLLS_VALUES:
        if said == choice:
            return choice
    return None


def medallion_named(said: str) -> MedallionSet | None:
    """The medallion set those words name, if they name one."""
    for style in MEDALLION_SETS:
        if said == style:
            return style
    return None


@dataclass(frozen=True, slots=True)
class MedallionStyle:
    """One set of season and figure medallions: its display name and look."""

    name: str
    looks: str


MEDALLION_STYLES: Final[Mapping[MedallionSet, MedallionStyle]] = {
    "stained_glass": MedallionStyle(
        "Stained glass",
        "Leaded panes with light through them, the season worked in its own glass.",
    ),
    "illuminated": MedallionStyle(
        "As an illuminated letter",
        "The initial's lapis and vermilion, white pen-work, a gold plait and ivy.",
    ),
    "wax_seal": MedallionStyle(
        "A wax seal",
        "Coloured wax, the season's Latin name and the year.",
    ),
    "enamel": MedallionStyle(
        "Limoges enamel",
        "Gilt copper, a jewelled ring and enamel.",
    ),
    "book_of_hours": MedallionStyle(
        "A Book of Hours roundel",
        "A calendar page's little landscape: the season's sky and tree.",
    ),
    "pen_and_wash": MedallionStyle(
        "Pen and wash",
        "The quietest: inked and hatched over a wash.",
    ),
}

Characteristic = Literal[
    "intelligence",
    "perception",
    "presence",
    "communication",
    "strength",
    "stamina",
    "dexterity",
    "quickness",
]
CHARACTERISTICS: tuple[Characteristic, ...] = get_args(Characteristic)

#: The kinds of player character, as the book writes them (DE pp. 25-26).
CharacterType = Literal["magus", "companion", "Mythic Companion", "grog"]
#: Whether a character is still being made by the book's steps.
PlayState = Literal["In Creation", "In Play"]
Handedness = Literal["right", "left", "ambidextrous"]

Technique = Literal["creo", "intellego", "muto", "perdo", "rego"]
TECHNIQUES: tuple[Technique, ...] = get_args(Technique)
Form = Literal[
    "animal",
    "aquam",
    "auram",
    "corpus",
    "herbam",
    "ignem",
    "imaginem",
    "mentem",
    "terram",
    "vim",
]
FORMS: tuple[Form, ...] = get_args(Form)
Art = Literal[Technique, Form]
ARTS: tuple[Art, ...] = (*TECHNIQUES, *FORMS)

#: The realms a power comes from (DE p. 64).
SupernaturalRealm = Literal["magic", "faerie", "divine", "infernal"]
SUPERNATURAL_REALMS: tuple[SupernaturalRealm, ...] = get_args(SupernaturalRealm)


def realm_named(said: str) -> SupernaturalRealm | None:
    """The realm those words name, if they name one."""
    for realm in SUPERNATURAL_REALMS:
        if said == realm:
            return realm
    return None


#: The realms a place may be in (DE p. 410).
Realm = Literal["mundane", SupernaturalRealm]
REALMS: tuple[Realm, ...] = get_args(Realm)

#: What a creation budget can buy.
Purchase = Literal["abilities", "arts", "spells"]
Role = Literal["player", "storyguide"]
ROLES: tuple[Role, ...] = get_args(Role)


def closed_words(alias: object) -> tuple[str, ...]:
    """Words of a closed `Literal`, `StrEnum`, union of them, or `type` alias."""
    if isinstance(alias, TypeAliasType):
        return closed_words(alias.__value__)
    if isinstance(alias, type) and issubclass(alias, StrEnum):
        return tuple(member.value for member in alias)
    origin = get_origin(alias)
    if origin is Literal:
        args = get_args(alias)
        return (
            tuple(dict.fromkeys(args))
            if args and all(isinstance(item, str) for item in args)
            else ()
        )
    if origin not in (Union, UnionType):
        return ()
    words: list[str] = []
    for item in get_args(alias):
        nested = closed_words(item)
        if not nested:
            return ()
        words.extend(nested)
    return tuple(dict.fromkeys(words))


def ordered[T: str](alias: object, items: tuple[T, ...]) -> tuple[T, ...]:
    """`items` as a tuple of `alias`'s words, checked to hold every word once."""
    expected = closed_words(alias)
    if not expected or len(items) != len(expected) or set(items) != set(expected):
        raise ValueError(f"{items!r} does not match {alias}")
    return items


def choices_text(alias: object) -> str:
    """Format the words of a closed `Literal` or `StrEnum` alias for an error."""
    words = [repr(w) for w in closed_words(alias)]
    if not words:
        raise ValueError(f"{alias!r} has no closed string choices")
    if len(words) == 1:
        return words[0]
    return f"{', '.join(words[:-1])} or {words[-1]}"


#: The host's own id, which a record they run names as its storyguide.
HOST = "host"
#: The `owner` of a character every Player in the troupe plays.
TROUPE = "troupe"
#: What a record may name in place of a Player, so no Player's id is one.
NOT_PLAYER_IDS = frozenset({"", HOST, TROUPE})
#: What a record with no name is called.
UNNAMED = "(unnamed)"

#: Plain id (ADR 0028).
PLAIN_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,199}$")
#: Maximum length of any id, prefixed catalog ids included (ADR 0028).
MAX_ID_LENGTH = 200
#: Maximum length of a Content pack's name, its entries' prefix, leaving room for `:name`.
MAX_PACK_NAME_LENGTH = 64
#: The longest name of a Player or their computer.
MAX_SEAT_NAME_LENGTH = 120


#: What a blank is called, in an entry's name and in what is saved of it.
BLANK_NAME = re.compile(r"[a-z]+(?: [a-z]+)*")
#: Maximum length of what fills one, and of what the blank is called.
MAX_CHOICE_LENGTH = 200


def check_plain_id(value: object, what: str = "id") -> str:
    """Require a plain id (ADR 0028) without echoing rejected text."""
    if not isinstance(value, str) or not PLAIN_ID.fullmatch(value):
        raise ValueError(f"{what} must be a plain id.")
    return value


def check_pack_name(value: object, what: str = "pack name") -> str:
    """Require a plain id short enough to serve as a `<pack>:` prefix."""
    if (
        not isinstance(value, str)
        or len(value) > MAX_PACK_NAME_LENGTH
        or not PLAIN_ID.fullmatch(value)
    ):
        raise ValueError(
            f"{what} must be a plain id of at most {MAX_PACK_NAME_LENGTH} characters."
        )
    return value


@dataclass(frozen=True, slots=True)
class CatalogId:
    """A catalog entry id: an optional pack prefix and an entry name (ADR 0049)."""

    prefix: str | None
    name: str

    def __post_init__(self) -> None:
        if self.prefix is not None:
            check_pack_name(self.prefix, "pack prefix")
        check_plain_id(self.name, "entry name")
        if len(str(self)) > MAX_ID_LENGTH:
            raise ValueError(
                "catalog id must be a catalog id (a plain id or pack:name)."
            )

    def __str__(self) -> str:
        return f"{self.prefix}:{self.name}" if self.prefix is not None else self.name


def parse_catalog_id(value: object, what: str = "catalog id") -> CatalogId:
    """Read a catalog entry id: a plain id, or `<pack>:<name>` where the
    prefix is a valid pack name, the name is a plain id, and the whole is at
    most `MAX_ID_LENGTH` characters. Raises ValueError without echoing
    rejected text."""
    if not isinstance(value, str) or len(value) > MAX_ID_LENGTH:
        raise ValueError(f"{what} must be a catalog id (a plain id or pack:name).")
    prefix, sep, name = value.partition(":")
    if not sep:
        if not PLAIN_ID.fullmatch(value):
            raise ValueError(f"{what} must be a catalog id (a plain id or pack:name).")
        return CatalogId(prefix=None, name=value)
    if (
        len(prefix) > MAX_PACK_NAME_LENGTH
        or not PLAIN_ID.fullmatch(prefix)
        or not PLAIN_ID.fullmatch(name)
    ):
        raise ValueError(f"{what} must be a catalog id (a plain id or pack:name).")
    return CatalogId(prefix=prefix, name=name)


def check_catalog_id(value: object, what: str = "catalog id") -> str:
    """Require a catalog id without echoing rejected text."""
    return str(parse_catalog_id(value, what))


def fold_text(text: str) -> str:
    """Canonical comparison key: collapse whitespace runs and case-fold."""
    return " ".join(text.split()).casefold()


@dataclass(frozen=True, slots=True, eq=False)
class NonBlankText:
    """Trimmed non-blank display text whose equality and hashing use its
    canonical whitespace-collapsed, case-folded identity."""

    text: str

    def __post_init__(self) -> None:
        if not isinstance(cast(object, self.text), str):
            raise ValueError("Value must be text.")
        cleaned = self.text.strip()
        if not cleaned:
            raise ValueError("Value must not be empty.")
        object.__setattr__(self, "text", cleaned)

    @property
    def canonical(self) -> str:
        return fold_text(self.text)

    def __str__(self) -> str:
        return self.text

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, NonBlankText):
            return NotImplemented
        return self.canonical == other.canonical

    def __hash__(self) -> int:
        return hash(self.canonical)


@dataclass(frozen=True, slots=True, eq=False)
class AbilityKey:
    """Canonical identity of an Ability (catalog id + optional detail).

    Trims leading and trailing whitespace while preserving display casing, and
    defines equality and hashing by `(ability_id, fold_text(detail))`.
    """

    ability_id: str
    detail: str = ""

    def __post_init__(self) -> None:
        check_catalog_id(self.ability_id, "Ability id")
        if not isinstance(cast(object, self.detail), str):
            raise ValueError("detail must be text.")
        object.__setattr__(self, "detail", self.detail.strip())

    @property
    def canonical(self) -> tuple[str, str]:
        return (self.ability_id, fold_text(self.detail))

    def matches(self, other: AbilityKey) -> bool:
        """Whether this key matches `other`, treating an empty `self.detail`
        as matching any detail of the same `ability_id`."""
        return self.ability_id == other.ability_id and (
            not self.detail or self.canonical[1] == other.canonical[1]
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, AbilityKey):
            return NotImplemented
        return self.canonical == other.canonical

    def __hash__(self) -> int:
        return hash(self.canonical)


def is_whole_number(value: object) -> TypeGuard[int]:
    """Whether `value` is an integer and not a `bool`."""
    return isinstance(value, int) and not isinstance(value, bool)


def check_int(value: object, what: str, *, minimum: int | None = None) -> int:
    """Require an exact integer (not a bool or float), optionally >= `minimum`."""
    if not is_whole_number(value):
        raise ValueError(f"{what} must be an integer.")
    if minimum is not None and value < minimum:
        if minimum == 1:
            raise ValueError(f"{what} must be a positive integer.")
        if minimum == 0:
            raise ValueError(f"{what} must not be negative.")
        raise ValueError(f"{what} must be at least {minimum}.")
    return value


def _check_flag(value: object, what: str) -> None:
    if not isinstance(value, bool):
        raise ValueError(f"{what} must be true or false.")


def _check_trimmed(value: str, what: str) -> None:
    if value != value.strip():
        raise ValueError(f"{what} must not start or end with spaces.")


def _check_words(value: object, what: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{what} must not be empty.")
    _check_trimmed(value, what)


def _check_measure(value: object, what: str) -> None:
    if value is None:
        return
    if not (is_whole_number(value) or isinstance(value, float)) or not (
        math.isfinite(value) and value >= 0
    ):
        raise ValueError(f"{what} must be a number that is not negative.")


def _check_distinct(keys: Sequence[object], what: str) -> None:
    if len(set(keys)) != len(keys):
        raise ValueError(f"{what} must not contain duplicate entries.")


class BadField(ValueError):
    """A refusal that says which field it is about, as a path from the shape
    that refuses."""

    def __init__(self, words: str, *path: str | int) -> None:
        super().__init__(words)
        self.path = path


class Kept:
    """Something the saga keeps: a frozen dataclass checked at the door."""

    __slots__ = ()
    __dataclass_fields__: ClassVar[dict[str, Field[Any]]]
    __pydantic_config__: ClassVar[dict[str, Any]] = {
        "extra": "forbid",
        "strict": True,
        "revalidate_instances": "always",
    }


#: The years a Saga date may have. The calendar has no year 0.
FIRST_YEAR: Final = 1
LAST_YEAR: Final = 9999


def days_in_month(year: int, month: int) -> int:
    """How many days a month of the Julian calendar has: every fourth year is
    a leap year."""
    if month == 2:
        return 28 if year % 4 else 29
    return 30 if month in (4, 6, 9, 11) else 31


#: What a day someone names is to the rules: a holy day or an evil day (DE pp.
#: 415, 418), or no more than a name.
DayMark = Literal["holy_day", "evil_day", "neither"]
#: The longest name such a day has.
MOST_DAY_NAME: Final = 120

#: What a day may count as for the realms (DE pp. 409-410, 415, 418).
DayKind = Literal["sunday", "holy_day", "evil_day", "easter_saturday", "night"]
DAY_KINDS: Final[tuple[DayKind, ...]] = get_args(DayKind)
#: The most a kind of day raises or lowers an aura in a saga.
MOST_AURA_CHANGE: Final = 9
#: A year with every day a month can have.
LEAP_YEAR: Final = 4


@dataclass(frozen=True, slots=True, order=True, kw_only=True)
class SagaDate(Kept):
    """A day of the Julian calendar, by day or by night. They sort in order of
    time, a day before its night. `calendarium.py` works out all there is to
    say of one, its season included.

    Pattern: Value Object."""

    year: int
    month: int
    day: int
    night: bool = False

    def __post_init__(self) -> None:
        if not FIRST_YEAR <= check_int(self.year, "year") <= LAST_YEAR:
            raise ValueError(f"A year is from {FIRST_YEAR} to {LAST_YEAR}.")
        if not 1 <= check_int(self.month, "month") <= 12:
            raise ValueError("A month is from 1 to 12.")
        last = days_in_month(self.year, self.month)
        if not 1 <= check_int(self.day, "day") <= last:
            raise ValueError(f"That month has days from 1 to {last}.")
        _check_flag(self.night, "night")


@dataclass(frozen=True, slots=True)
class SeasonYear(Kept):
    """A season and the year it belongs to, such as Winter 1220."""

    season: Season
    year: int

    def __str__(self) -> str:
        return f"{self.season} {self.year}"


Weekday = Literal[
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"
]
WEEKDAYS: Final[tuple[Weekday, ...]] = get_args(Weekday)
#: 1 January of the year 1, which `day_number` counts from.
_FIRST_WEEKDAY: Final = WEEKDAYS.index("saturday")


def day_number(date: SagaDate) -> int:
    """How many days `date` is after 1 January of the year 1."""
    years = date.year - 1
    months = sum(days_in_month(date.year, month) for month in range(1, date.month))
    return years * 365 + years // 4 + months + date.day - 1


def days_until(start: SagaDate, weekday: Weekday) -> int:
    """How many days after `start` the first such weekday is; 0 if `start` is one."""
    began = day_number(start) + _FIRST_WEEKDAY
    return (WEEKDAYS.index(weekday) - began) % len(WEEKDAYS)


def date_in(year: int, month: int, day: int) -> SagaDate:
    """The morning of that day in `year`. 29 February is the 28th in a year
    without one."""
    if (month, day) == (2, 29):
        day = days_in_month(year, month)
    return SagaDate(year=year, month=month, day=day)


def first_weekday_from(start: SagaDate, weekday: Weekday) -> SagaDate | None:
    """The morning of the first such weekday on or after `start`; None past the
    end of the calendar."""
    year, month = start.year, start.month
    day = start.day + days_until(start, weekday)
    if day > (length := days_in_month(year, month)):
        turned, month = divmod(month, 12)
        year, month, day = year + turned, month + 1, day - length
    return None if year > LAST_YEAR else SagaDate(year=year, month=month, day=day)


#: How an event comes round: once, every year on a date or so many days from
#: Easter Sunday, every year or every month on a weekday of the month, or every
#: year on the first weekday on or after a date.
Recurs = Literal[
    "once", "yearly", "easter", "yearly_weekday", "monthly_weekday", "weekday_from"
]
#: Which of a month's weekdays. No fifth, as only some months have one.
#: The number is a plain int, as pydantic takes `true` and 1.0 for a 1 in a
#: `Literal` even when strict.
Which = int | Literal["last"]
WHICH: Final[tuple[Which, ...]] = (1, 2, 3, 4, "last")

#: How far from Easter an event may be. Easter is from 22 March to 25 April,
#: so each year has the day exactly once.
LEAST_EASTER_OFFSET: Final = -80
MOST_EASTER_OFFSET: Final = 250

#: The fields each way needs. It refuses the others, but for the first and last
#: years of any way that comes more than once.
NEEDS: Final[dict[Recurs, tuple[str, ...]]] = {
    "once": ("year", "month", "day"),
    "yearly": ("month", "day"),
    "easter": ("easter_offset",),
    "yearly_weekday": ("month", "weekday", "which"),
    "monthly_weekday": ("weekday", "which"),
    "weekday_from": ("month", "day", "weekday"),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Recurrence(Kept):
    """How an event on the calendar comes round, and the first and last years
    it does. `calendarium.py` works out its days. BadField names the field
    refused.

    Pattern: Value Object."""

    recurs: Recurs
    year: int | None = None
    month: int | None = None
    #: 29 February is the 28th in a year without one.
    day: int | None = None
    weekday: Weekday | None = None
    which: Which | None = None
    #: Days after Easter Sunday, or before it if below 0.
    easter_offset: int | None = None
    #: They go by the year a day falls in, not the year it was counted from.
    first_year: int | None = None
    last_year: int | None = None

    def __post_init__(self) -> None:
        if self.recurs not in closed_words(Recurs):
            raise BadField(f"recurs is {choices_text(Recurs)}.", "recurs")
        self._check_asked()
        self._check_within("year", self.year, FIRST_YEAR, LAST_YEAR)
        self._check_within("month", self.month, 1, 12)
        if self.month is not None:
            year = LEAP_YEAR if self.year is None else self.year
            self._check_within("day", self.day, 1, days_in_month(year, self.month))
        if self.weekday is not None and self.weekday not in WEEKDAYS:
            raise BadField(f"weekday is {choices_text(Weekday)}.", "weekday")
        if self.which not in (None, "last") and not (
            is_whole_number(self.which) and self.which in WHICH
        ):
            raise BadField("which is from 1 to 4, or last.", "which")
        self._check_within(
            "easter_offset", self.easter_offset, LEAST_EASTER_OFFSET, MOST_EASTER_OFFSET
        )
        self._check_within("first_year", self.first_year, FIRST_YEAR, LAST_YEAR)
        self._check_within("last_year", self.last_year, FIRST_YEAR, LAST_YEAR)
        first, last = self.years
        if last < first:
            raise BadField("last_year is before first_year.", "last_year")
        if first == last and not self._comes_in(first):
            raise BadField(
                "It never comes in the years it has.",
                "first_year" if self.last_year is None else "last_year",
            )

    def _check_asked(self) -> None:
        needs = NEEDS[self.recurs]
        for name in ("year", "month", "day", "weekday", "which", "easter_offset"):
            given = getattr(self, name) is not None
            if given and name not in needs:
                raise BadField(f"{name} has no use when recurs is {self.recurs}.", name)
            if name in needs and not given:
                raise BadField(f"{name} is needed when recurs is {self.recurs}.", name)
        for name in ("first_year", "last_year"):
            if self.recurs == "once" and getattr(self, name) is not None:
                raise BadField(f"{name} has no use when recurs is once.", name)

    @staticmethod
    def _check_within(name: str, value: int | None, least: int, most: int) -> None:
        if value is not None and not (
            is_whole_number(value) and least <= value <= most
        ):
            raise BadField(f"{name} is a whole number from {least} to {most}.", name)

    @property
    def years(self) -> tuple[int, int]:
        """The first and last years it may fall in."""
        if self.year is not None:
            return self.year, self.year
        first = FIRST_YEAR if self.first_year is None else self.first_year
        return first, LAST_YEAR if self.last_year is None else self.last_year

    def _comes_in(self, year: int) -> bool:
        """Whether any day of `year` is one of its. Only a weekday counted from
        late December can miss a year, by landing in the next."""
        if self.recurs != "weekday_from":
            return True
        assert self.month is not None and self.day is not None
        assert self.weekday is not None
        for counted in range(max(year - 1, FIRST_YEAR), year + 1):
            start = date_in(counted, self.month, self.day)
            found = first_weekday_from(start, self.weekday)
            if found is not None and found.year == year:
                return True
        return False


class Record(Kept):
    """One of the saga's records, which others link to by its `id`. Who may
    read and change each field is declared in `seats/fields.py`; a field left
    out of it reaches no seat."""

    __slots__ = ()
    id: str
    #: Whether the players know of it. A new record is hidden until it's said
    #: to be known.
    known: bool
    #: The storyguide who runs it (ADR 0015); empty when it is unassigned.
    storyguide_id: str


def owner_of(record: Record) -> str:
    """The owning Player id of `record`, or empty when `record` carries no
    `owner` field or its owner is a non-Player sentinel (`NOT_PLAYER_IDS`)."""
    if "owner" not in record.__dataclass_fields__:
        return ""
    owner: object = getattr(record, "owner", None)
    if isinstance(owner, str) and owner not in NOT_PLAYER_IDS:
        return owner
    return ""


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleChoice(Kept):
    """The storyguide's choice to have one rule in `rules/options.py` on or
    off. A key that list no longer has is kept and does nothing."""

    key: str
    on: bool

    def __post_init__(self) -> None:
        check_plain_id(self.key, "rule key")


@dataclass(frozen=True, slots=True, kw_only=True)
class AuraChange(Kept):
    """How much one kind of day raises or lowers one realm's auras in a saga.
    The book says which way, and gives no figure (DE pp. 415, 418)."""

    realm: SupernaturalRealm
    day_kind: DayKind
    amount: int

    def __post_init__(self) -> None:
        _check_up_to(
            self.amount, "An aura's change", -MOST_AURA_CHANGE, MOST_AURA_CHANGE
        )
        if not self.amount:
            raise ValueError("An aura's change is never 0.")


def aura_changes_in_order(changes: Iterable[AuraChange]) -> tuple[AuraChange, ...]:
    """`changes` by realm and kind of day, so that two lists of the same ones
    are equal."""
    return tuple(
        sorted(changes, key=lambda each: (each.realm, DAY_KINDS.index(each.day_kind)))
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class SagaInfo(Kept):
    """The saga itself: its name, the date it has reached and the rules it
    plays by."""

    name: str
    #: Its season, and the year that season belongs to, are the reckoning's to
    #: say (`calendarium.season_of`): Winter 1220 has days in 1221.
    date: SagaDate
    #: Who runs it, by name; empty when no one has said. It gives no one a
    #: storyguide's rights, which a Remote seat's role does.
    storyguide: str = ""
    #: What it is about, in the storyguide's own words, for all to read.
    description: str = ""
    #: Which set of roundels draws every season and figure medallion.
    medallions: MedallionSet = STAINED_GLASS
    #: Who rolls the saga's dice: the app, roll by roll, or every die entered.
    who_rolls: WhoRolls = WHO_ROLLS_APP
    #: Only the rules someone chose about; the others are as the list has them.
    rule_choices: tuple[RuleChoice, ...] = ()
    #: Catalog ids of magical traditions the storyguide switched off for pickers.
    #: Existing members keep them and stay checked; an id no longer loaded does
    #: nothing.
    unoffered_traditions: tuple[str, ...] = ()
    #: At most one for each realm on each kind of day.
    aura_changes: tuple[AuraChange, ...] = ()
    default_plans: DefaultPlans = field(default_factory=lambda: DefaultPlans())

    def __post_init__(self) -> None:
        _check_distinct(
            [(each.realm, each.day_kind) for each in self.aura_changes], "aura_changes"
        )
        object.__setattr__(
            self, "aura_changes", aura_changes_in_order(self.aura_changes)
        )
        _check_distinct([choice.key for choice in self.rule_choices], "rule_choices")
        for tradition_id in self.unoffered_traditions:
            check_catalog_id(tradition_id, "unoffered tradition id")
        _check_distinct(self.unoffered_traditions, "unoffered_traditions")


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceEntry(Kept):
    """One House rule of a Saga source, written as a pack's file writes it."""

    #: Its catalog id, `<prefix>:<name>`.
    id: str
    #: The entry as the saga has it, as JSON.
    entry: str
    #: The entry as its Content pack delivered it, as JSON; None for one that is
    #: the saga's alone.
    delivered: str | None = None

    def __post_init__(self) -> None:
        check_catalog_id(self.id, "entry id")


@dataclass(frozen=True, slots=True, kw_only=True)
class SagaSource(Kept):
    """A named group of House rules the saga holds as its own, put in or out of
    play together. Its entries' own shape is the catalog's to check."""

    #: Lasting, whatever else about it changes; empty until the writer gives it.
    id: str
    #: What every id of its entries starts with: the name of its Content pack.
    prefix: str
    title: str
    #: What its entries cite, as a book's code is cited.
    abbreviation: str
    in_play: bool
    entries: tuple[SourceEntry, ...]
    #: The ids of entries the saga deleted or moved out, which no copy brings back.
    deleted_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.id:
            check_plain_id(self.id, "source id")
        check_pack_name(self.prefix, "prefix")
        _check_words(self.title, "title")
        _check_words(self.abbreviation, "abbreviation")
        ids = [entry.id for entry in self.entries]
        _check_distinct(ids, "entries")
        _check_distinct([*self.deleted_ids], "deleted_ids")
        for each_of, named in (("entries", ids), ("deleted_ids", self.deleted_ids)):
            if any(parse_catalog_id(each).prefix != self.prefix for each in named):
                raise ValueError(f"{each_of} must each carry the source's prefix.")
        if not set(ids).isdisjoint(self.deleted_ids):
            raise ValueError("deleted_ids must name no entry the source has.")

    def with_entries(self, entries: tuple[SourceEntry, ...]) -> SagaSource:
        """The source with exactly `entries`. One that was deleted and is back
        is deleted no longer."""
        back = {entry.id for entry in entries}
        deleted = tuple(each for each in self.deleted_ids if each not in back)
        return replace(self, entries=entries, deleted_ids=deleted)


@dataclass(frozen=True, slots=True, kw_only=True)
class Secret(Kept):
    """Something about a record only its storyguide knows until it is
    revealed."""

    id: str
    title: str
    text: str
    #: When the players learnt it; None while it is hidden.
    revealed: SagaDate | None = None

    def __post_init__(self) -> None:
        check_plain_id(self.id, "Secret id")


#: The book has no limit to these; they keep a hostile message small.
MOST_PLACE_NAME: Final = 200
MOST_DAY_RATINGS: Final = 50
#: The strongest an aura may be (DE p. 410).
STRONGEST_AURA: Final = 10


@dataclass(frozen=True, slots=True, kw_only=True)
class DayRating(Kept):
    """What an aura rates on one kind of day, or one event, in place of
    its usual rating. Names exactly one of the three; 0 is no aura that day."""

    rating: int
    day_kind: DayKind | None = None
    #: The id of a Calendar entry of the saga's.
    entry_id: str | None = None
    #: The id of an event in the catalog.
    event: str | None = None

    def __post_init__(self) -> None:
        _check_up_to(self.rating, "An aura's rating for a day", 0, STRONGEST_AURA)
        if sum(each is not None for each in self.day) != 1:
            raise ValueError("An aura's rating for a day names one day.")
        if self.entry_id is not None:
            check_plain_id(self.entry_id, "Calendar entry id")
        if self.event is not None:
            check_catalog_id(self.event, "event id")

    @property
    def day(self) -> tuple[DayKind | None, str | None, str | None]:
        """What tells it from the aura's other ratings, one to a day."""
        return self.day_kind, self.entry_id, self.event


@dataclass(frozen=True, slots=True, kw_only=True)
class Aura(Kept):
    """One realm's influence over a Place (DE p. 410)."""

    realm: SupernaturalRealm
    #: 0 for one that is there only on days it has a rating above 0 for.
    rating: int
    known: bool = True
    day_ratings: tuple[DayRating, ...] = ()

    def __post_init__(self) -> None:
        _check_up_to(self.rating, "An aura's usual rating", 0, STRONGEST_AURA)
        if not self.rating and not any(each.rating for each in self.day_ratings):
            raise ValueError("An aura of 0 needs a rating of its own for some day.")
        if len(self.day_ratings) > MOST_DAY_RATINGS:
            raise ValueError(
                f"An aura has at most {MOST_DAY_RATINGS} ratings for days."
            )
        _check_distinct([each.day for each in self.day_ratings], "day_ratings")


#: How a Place sits in the one it is inside: as a part of it, or as a regio
#: level above it (DE p. 420).
PlaceRelation = Literal["inside", "regio"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Place(Record):
    """Somewhere things can be. It alone keeps the auras there: what stands on
    it, or is inside it with none of its own, has them from it."""

    id: str
    name: str
    parent_id: str | None = None
    relation: PlaceRelation = "inside"
    #: In the order that settles which of two equally strong holds sway.
    auras: tuple[Aura, ...] = ()
    #: Whether it has no aura, whatever the Place it is inside has.
    mundane: bool = False
    known: bool = False
    storyguide_id: str = ""

    def __post_init__(self) -> None:
        _check_words(self.name, "A Place's name")
        if len(self.name) > MOST_PLACE_NAME:
            raise ValueError("A Place's name is too long.")
        if self.parent_id is not None and self.parent_id == self.id:
            raise ValueError("A Place can't be inside itself.")
        _check_distinct([aura.realm for aura in self.auras], "auras")
        if self.mundane and self.auras:
            raise ValueError("A mundane Place has no auras.")
        if self.relation == "regio" and not self.auras:
            raise ValueError("A regio needs an aura of its own.")


def one_line(name: str) -> str:
    """A name with each run of spaces and line ends in it as one space."""
    return " ".join(name.split())


def place_name(covenant_name: str) -> str:
    """What a covenant's own Place is called: the covenant's name on one line,
    cut to the most a Place's may have, as a covenant's has no such limits."""
    return one_line(covenant_name)[:MOST_PLACE_NAME].strip() or UNNAMED


@dataclass(frozen=True, slots=True, kw_only=True)
class Covenant(Record):
    id: str
    name: str
    known: bool = False
    storyguide_id: str = ""
    secrets: tuple[Secret, ...] = ()
    #: The Place it stands on, which a Command that makes a covenant makes too.
    #: None for a reader who may not know of it.
    place_id: str | None = None

    def __post_init__(self) -> None:
        _check_distinct([secret.id for secret in self.secrets], "secrets")


@dataclass(frozen=True, slots=True, kw_only=True)
class CalendarEntry(Record):
    """An event the storyguide marks on the saga's calendar. The players
    see one once it is `known`; until then it is closed, and counts all the
    same for what kind of day it is."""

    id: str
    name: str
    recurrence: Recurrence
    day_kind: DayMark
    known: bool = False
    storyguide_id: str = ""

    def __post_init__(self) -> None:
        _check_words(self.name, "A Calendar entry's name")
        if len(self.name) > MOST_DAY_NAME:
            raise ValueError("A Calendar entry's name is too long.")


#: What a character can spend a season at.
ActivityName = Literal[
    "exposure",
    "teaching",
    "taught",
    "training",
    "trained",
    "reading",
    "writing",
    "copying",
    "vis_study",
    "practice",
    "adventure",
    "worship",
    "other",
    "opening_the_arts",
    "learning_spells_from_teacher",
    "lab_help",
]

#: The lessons only a magus gives (DE pp. 251, 270), which have one name for both
#: who gives one and who takes it. Whoever gives it is exposed to something.
HERMETIC_LESSONS: Final[frozenset[ActivityName]] = frozenset(
    ("opening_the_arts", "learning_spells_from_teacher")
)
#: What a season goes to only before play.
ONLY_BEFORE_PLAY: Final[frozenset[ActivityName]] = frozenset(
    (*HERMETIC_LESSONS, "lab_help")
)
#: The most spells one season of them teaches: more than any Lab Total holds.
MOST_SPELLS_TAUGHT: Final = 50

#: Each way of giving a lesson, and what its students do (DE pp. 377-378).
LESSONS: Mapping[ActivityName, ActivityName] = MappingProxyType(
    {"teaching": "taught", "training": "trained"}
)

#: The longest run of seasons planned at once, how far ahead of the saga's own
#: year one may be planned, and the highest score a run may be made to reach. Far
#: past any use, they bound what one Command can add to a saga.
MOST_SEASONS_IN_RUN = 40
MOST_YEARS_AHEAD = 25
MOST_GOAL = 100

#: The Abilities and Arts one season's Exposure can be split between (DE p. 376).
MOST_SUBJECTS = 2

#: The activities whose Source Quality is shared out as its player says (DE pp.
#: 376-378), and the most subjects one season of any is shared among: more than the
#: points any of them has.
SHARED_OUT: Final[frozenset[ActivityName]] = frozenset(
    ("practice", "adventure", "worship")
)
MOST_SHARES: Final = 20

#: The Source Qualities a storyguide may give, where the book leaves it to them
#: (DE pp. 376-377).
RULED_QUALITY: Final[Mapping[ActivityName, tuple[int, int]]] = MappingProxyType(
    {"practice": (4, 8), "adventure": (5, 10)}
)

#: The activities that are all Exposure, split between up to `MOST_SUBJECTS`.
_EXPOSES: Final[frozenset[ActivityName]] = frozenset(("exposure", "other", "lab_help"))

#: The longest that Other work is described.
MOST_WORK_WORDS: Final = 200

#: The tractatus one season of quick copying makes copies of (DE p. 380).
MOST_COPIES = 3


@dataclass(frozen=True, slots=True, kw_only=True)
class PlanSubject(Kept):
    """What a season's experience goes into: an Art or an Ability, never both."""

    art: Art | None = None
    #: The Ability's catalog id, and what fills the blank in its name.
    ability_id: str | None = None
    detail: str = ""

    def __post_init__(self) -> None:
        if (self.art is None) == (self.ability_id is None):
            raise ValueError("A season's subject is either an Art or an Ability.")
        if self.ability_id is not None:
            check_catalog_id(self.ability_id, "Ability id")
        elif self.detail:
            raise ValueError("An Art has no detail.")
        _check_trimmed(self.detail, "detail")
        if len(self.detail) > MAX_CHOICE_LENGTH:
            raise ValueError("What fills an Ability's blank is too long.")

    @property
    def key(self) -> Art | AbilityKey:
        if self.art is not None:
            return self.art
        assert self.ability_id is not None
        return AbilityKey(self.ability_id, self.detail)


BookKind = Literal["summa", "tractatus"]
#: The most books one holder has, and the most a book's words and figures run to.
#: Far past any use, they bound what one seat can add to a saga.
MOST_BOOKS: Final = 500
MOST_BOOK_WORDS: Final = 200
MOST_BOOK_FIGURE: Final = 100
#: The most a typed stress die may have come to: a 10 after six throws of 1.
MOST_STRESS_DIE: Final = 640
MOST_BOOK_POINTS: Final = 1000


@dataclass(frozen=True, slots=True, kw_only=True)
class Book(Record):
    """One work, in one copy (DE p. 378). Three tractatus bound together are
    three of these. Who may read it, and who changes it, is asked of whoever
    holds it."""

    id: str
    title: str
    kind: BookKind
    subject: PlanSubject
    quality: int
    #: How far a summa takes its reader; None for a tractatus.
    level: int | None = None
    #: What a language Ability has in its blank, such as "Latin".
    language: str
    author: str = ""
    #: The character of the saga who wrote it; None for anyone else, or for a
    #: reader who may not know of them.
    author_id: str | None = None
    #: Who holds it: one of these two, never both.
    character_id: str | None = None
    covenant_id: str | None = None
    #: Whether it was miscopied, which leaves it useless (DE p. 380).
    corrupted: bool = False
    #: What has been put toward a summa still being written or copied; None once
    #: it is finished.
    points: int | None = None
    #: Who is writing or copying it until then, who needn't be its author; None for
    #: a finished book, or for a reader who may not know of them.
    maker_id: str | None = None
    #: Whether the work on it until then is copying, which takes a book to copy.
    is_copy: bool = False
    #: A book has neither of its own: its holder's are what count.
    known: bool = False
    storyguide_id: str = ""

    def __post_init__(self) -> None:
        _check_words(self.title, "A book's title")
        _check_words(self.language, "A book's language")
        _check_trimmed(self.author, "author")
        if max(map(len, (self.title, self.language, self.author))) > MOST_BOOK_WORDS:
            raise ValueError("A book's title, language or author is too long.")
        _check_up_to(self.quality, "A book's Quality", 0, MOST_BOOK_FIGURE)
        if self.kind == "summa":
            _check_up_to(self.level, "A summa's Level", 1, MOST_BOOK_FIGURE)
        elif self.level is not None or self.points is not None:
            raise ValueError("Only a summa has a Level, or is written by points.")
        if (self.character_id is None) == (self.covenant_id is None):
            raise ValueError("A book is held by a character or a covenant.")
        _check_flag(self.corrupted, "corrupted")
        _check_flag(self.is_copy, "is_copy")
        if self.points is not None:
            _check_up_to(self.points, "A book's points", 0, MOST_BOOK_POINTS)
        elif self.maker_id is not None or self.is_copy:
            raise ValueError("Nobody is still writing a finished book.")
        if self.known or self.storyguide_id:
            raise ValueError("A book is read as its holder is.")

    @property
    def holder_id(self) -> str:
        held_by = self.character_id or self.covenant_id
        assert held_by is not None
        return held_by


@dataclass(frozen=True, slots=True, kw_only=True)
class NewBook(Kept):
    """A book somebody is to begin writing (DE p. 379)."""

    title: str
    kind: BookKind
    subject: PlanSubject
    #: How far a summa is to take its reader; None for a tractatus.
    level: int | None = None
    #: What a language Ability has in its blank, such as "Latin".
    language: str
    #: Whether it is on the part of its subject that its author has an Academic
    #: Concentration in (DE p. 69); None if nobody said.
    in_their_subject: bool | None = None

    def __post_init__(self) -> None:
        _check_words(self.title, "A book's title")
        _check_words(self.language, "A book's language")
        if max(len(self.title), len(self.language)) > MOST_BOOK_WORDS:
            raise ValueError("A book's title or language is too long.")
        if self.kind == "summa":
            _check_up_to(self.level, "A summa's Level", 1, MOST_BOOK_FIGURE)
        elif self.level is not None:
            raise ValueError("Only a summa has a Level.")
        if self.in_their_subject is not None:
            _check_flag(self.in_their_subject, "in_their_subject")


@dataclass(frozen=True, slots=True, kw_only=True)
class BookWork(Kept):
    """What one who writes or copies a book is to do in a season. An `Activity`
    says only which of the two it is, as everyone who reads the plan reads that,
    and a book that isn't finished is for its maker alone."""

    #: What the work exposes them to (DE p. 376).
    exposure: tuple[PlanSubject, ...]
    #: What they begin to write; None to go on with a book, or to copy one.
    begins: NewBook | None = None
    #: Whether they go on with a book they have begun. If that is gone they have
    #: nothing to do, and never begin it again by themselves.
    goes_on: bool = False
    #: Whether they copy three times as fast, and a little worse (DE p. 380).
    quickly: bool = False
    #: Whether its run of seasons lasts until the book is finished.
    until_done: bool = False

    def __post_init__(self) -> None:
        if not 1 <= len(self.exposure) <= MOST_SUBJECTS:
            raise ValueError(
                f"Work on a book gives Exposure to 1 to {MOST_SUBJECTS} subjects."
            )
        _check_distinct([each.key for each in self.exposure], "exposure")
        _check_flag(self.goes_on, "goes_on")
        _check_flag(self.quickly, "quickly")
        _check_flag(self.until_done, "until_done")
        if self.begins is not None and (self.goes_on or self.quickly):
            raise ValueError("A book is either begun, gone on with or copied.")


@dataclass(frozen=True, slots=True, kw_only=True)
class VisPawns(Kept):
    """How many pawns are to be used of one lot of raw vis its holder has. The lot
    may since be gone."""

    lot_id: str
    pawns: int

    def __post_init__(self) -> None:
        check_plain_id(self.lot_id, "A lot of vis's id")
        _check_up_to(self.pawns, "The pawns used of a lot", 1, MOST_PAWNS)


@dataclass(frozen=True, slots=True, kw_only=True)
class Activity(Kept):
    """What a season is spent at, and what it is spent learning."""

    name: ActivityName
    #: Empty for work on a book, which its plan's `BookWork` tells of.
    subjects: tuple[PlanSubject, ...] = ()
    #: What one who teaches is exposed to themself meanwhile: Teaching, the
    #: language they teach in, or both (DE p. 378).
    exposure: tuple[PlanSubject, ...] = ()
    #: Whether their specialty in Teaching applies to the lesson.
    with_specialty: bool = False
    #: Whether what one who trains another trains them in is the subject they
    #: have an Academic Concentration in (DE p. 69); None if nobody said.
    in_their_subject: bool | None = None
    #: The raw vis they study from, each lot once; empty while none is chosen.
    vis: tuple[VisPawns, ...] = ()
    #: How many points of its Source Quality go to each of `subjects`, in their
    #: order. Empty where nothing is shared out, as in Practice of one subject,
    #: which has them all.
    shares: tuple[int, ...] = ()
    #: What Other work is, in its player's words; empty for anything else.
    what: str = ""
    #: The Arts of the other kind that Secondary Insight gives them one experience
    #: in each of, beside the Art they study (DE pp. 106-107).
    secondary_insight_arts: tuple[Art, ...] = ()
    #: Whether they study an Art from a book or vis where it is present (DE p.
    #: 110), as a fire is for Ignem.
    in_presence_of_art: bool = False
    #: The spells their teacher teaches them, each once (DE p. 251).
    spells: tuple[TakenEntry, ...] = ()

    def __post_init__(self) -> None:
        if self.makes_book or self.name in HERMETIC_LESSONS:
            if self.subjects:
                raise ValueError(
                    "Work on a book has its subjects in its plan, and opening the "
                    "Arts or teaching spells has none."
                )
        else:
            # Nobody says what an Adventure taught before they know what it gives.
            least = 0 if self.name == "adventure" else 1
            most = MOST_SHARES if self.name in SHARED_OUT else MOST_SUBJECTS
            if not least <= len(self.subjects) <= most:
                raise ValueError(f"A season is spent on {least} to {most} subjects.")
        _check_distinct([each.key for each in self.subjects], "subjects")
        self._check_shares()
        if self.name == "other":
            _check_words(self.what, "What the work is")
            if len(self.what) > MOST_WORK_WORDS:
                raise ValueError("What the work is, is too long.")
            if self.what != one_line(self.what):
                raise ValueError("What the work is must be on one line.")
        elif self.what:
            raise ValueError("Only Other work is described.")
        splits = self.name in SHARED_OUT or self.name in _EXPOSES
        if not splits and len(self.subjects) > 1:
            raise ValueError("A lesson or a book has one subject.")
        is_training = self.name in ("training", "trained")
        if is_training and any(each.art for each in self.subjects):
            raise ValueError("Nobody is trained in an Art.")
        teaches = self.name == "teaching"
        most = MOST_SUBJECTS if teaches or self.name in HERMETIC_LESSONS else 0
        if not teaches <= len(self.exposure) <= most:
            raise ValueError(
                "One who teaches, and nobody else, says what exposes them."
            )
        _check_distinct([each.key for each in self.exposure], "exposure")
        _check_flag(self.with_specialty, "with_specialty")
        if self.with_specialty and self.name != "teaching":
            raise ValueError("Only one who teaches uses a specialty in Teaching.")
        if self.in_their_subject is not None:
            _check_flag(self.in_their_subject, "in_their_subject")
            if self.name != "training":
                raise ValueError(
                    "Only one who trains another says whose subject it is."
                )
        self._check_vis()
        self._check_spells()
        self._check_insight()
        _check_flag(self.in_presence_of_art, "in_presence_of_art")
        if self.in_presence_of_art and not (self.studies_art and not self.is_taken):
            raise ValueError(
                "Only one who studies an Art from a book or vis is in its presence."
            )

    def _check_vis(self) -> None:
        if not self.studies_vis:
            if self.vis:
                raise ValueError("Only one who studies raw vis says which.")
            return
        if self.subjects[0].art is None:
            raise ValueError("Raw vis teaches only an Art.")
        if len(self.vis) > MOST_VIS_LOTS:
            raise ValueError(f"A season uses at most {MOST_VIS_LOTS} lots of vis.")
        _check_distinct([each.lot_id for each in self.vis], "vis")

    def _check_spells(self) -> None:
        most = MOST_SPELLS_TAUGHT if self.name == "learning_spells_from_teacher" else 0
        if not min(most, 1) <= len(self.spells) <= most:
            raise ValueError("A season of learning spells, and no other, says which.")
        _check_distinct([each.id for each in self.spells], "spells")
        if any(
            each.choices or each.grant or each.copy_id or each.realm
            for each in self.spells
        ):
            raise ValueError("A spell taught is no Virtue or Flaw.")

    @property
    def studies_vis(self) -> bool:
        return self.name == "vis_study"

    @property
    def pawns_of_vis(self) -> int:
        return sum(each.pawns for each in self.vis)

    def _check_insight(self) -> None:
        picks = self.secondary_insight_arts
        _check_distinct(picks, "secondary_insight_arts")
        if not picks:
            return
        if not self.studies_art:
            raise ValueError("Only one who studies an Art picks others beside it.")
        others = FORMS if self.subjects[0].art in TECHNIQUES else TECHNIQUES
        if not set(picks) <= set(others):
            raise ValueError(
                "The Arts picked are of the other kind than the one studied."
            )

    @property
    def studies_art(self) -> bool:
        """Whether it is learning an Art from a book, a teacher or raw vis."""
        learns = self.name in ("reading", "taught", "vis_study")
        return learns and self.subjects[0].art is not None

    @property
    def learnt(self) -> tuple[PlanSubject, ...]:
        """What it teaches whoever does it. Work on a book has that in its plan."""
        return self.exposure or self.subjects

    def _check_shares(self) -> None:
        shared = self.name == "adventure" or (
            self.name in SHARED_OUT and len(self.subjects) > 1
        )
        if len(self.shares) != (len(self.subjects) if shared else 0):
            raise ValueError("Each subject a season is shared among has its points.")
        for each in self.shares:
            _check_up_to(each, "A subject's points", 1, MOST_SHARES)

    @property
    def is_given(self) -> bool:
        """Whether it is giving a lesson to others."""
        if self.name in HERMETIC_LESSONS:
            return bool(self.exposure)
        return self.name in LESSONS

    @property
    def is_taken(self) -> bool:
        """Whether it is being a student in another's lesson."""
        if self.name in HERMETIC_LESSONS:
            return not self.exposure
        return self.name in LESSONS.values()

    @property
    def is_reading(self) -> bool:
        return self.name == "reading"

    @property
    def makes_book(self) -> bool:
        """Whether it gives them or their covenant a book, `BookWork` saying which."""
        return self.name in ("writing", "copying")

    @property
    def turns_on_others(self) -> bool:
        """Whether more than their own record can keep them from it: nobody gives
        the lesson then, the book they read or work on isn't theirs to use, or the
        Divine no longer holds sway where they worship."""
        return (
            self.is_taken
            or self.is_reading
            or self.makes_book
            or self.name == "worship"
        )

    @property
    def is_only_planned(self) -> bool:
        """Whether nobody does it by default, as it needs something said of the one
        season."""
        says_more = (
            self.studies_vis
            or self.name == "adventure"
            or self.name in ONLY_BEFORE_PLAY
        )
        return self.is_given or self.turns_on_others or says_more

    def is_lesson_of(self, taken: Activity) -> bool:
        """Whether it gives what one who does `taken` is to learn."""
        if self.name in HERMETIC_LESSONS:
            return (
                self.name == taken.name
                and self.spells == taken.spells
                and bool(self.exposure)
                and not taken.exposure
            )
        return LESSONS.get(self.name) == taken.name and (
            self.subjects[0].key == taken.subjects[0].key
        )


def is_same_activity(one: Activity | None, other: Activity | None) -> bool:
    """Whether the two are spent alike, however it is shared out and in whatever
    order. An Adventure is the same one whatever it is said to have taught."""
    if one is None or other is None:
        return False
    if one.name == other.name == "adventure":
        return True
    return (
        (one.name, one.is_given) == (other.name, other.is_given)
        and {each.key for each in one.subjects} == {each.key for each in other.subjects}
        and set(one.spells) == set(other.spells)
    )


def _check_default(activity: Activity | None) -> None:
    if activity and activity.is_only_planned:
        raise ValueError("That is planned for one season or run, not by default.")


@dataclass(frozen=True, slots=True, kw_only=True)
class DefaultPlans(Kept):
    """What characters without a player do with each season nobody planned, by
    what they are, unless they have a default of their own; None for what the
    rule says."""

    magi: Activity | None = None
    companions: Activity | None = None
    grogs: Activity | None = None

    def __post_init__(self) -> None:
        for default in (self.magi, self.companions, self.grogs):
            _check_default(default)


@dataclass(frozen=True, slots=True, kw_only=True)
class PlanGain(Kept):
    """The experience a season gave in one of its subjects."""

    subject: PlanSubject
    xp: int

    def __post_init__(self) -> None:
        check_int(self.xp, "A season's experience", minimum=0)


#: How high Great Characteristics may take a typed teacher's Communication.
MOST_TYPED_COMMUNICATION: Final = 5


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoreThen(Kept):
    """How high a teacher's score in one thing was."""

    #: None for Communication.
    subject: PlanSubject | None
    score: int

    def __post_init__(self) -> None:
        least = 0 if self.subject else -MOST_CHARACTERISTIC
        most = MOST_BOOK_FIGURE if self.subject else MOST_CHARACTERISTIC
        _check_up_to(self.score, "A score", least, most)


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoresThen(Kept):
    """What of a parens's scores was lower in one year before play than it is
    today."""

    year: int
    scores: tuple[ScoreThen, ...]

    def __post_init__(self) -> None:
        _check_up_to(self.year, "A year", FIRST_YEAR, LAST_YEAR)
        keys = [each.subject.key if each.subject else None for each in self.scores]
        _check_distinct(keys, "scores")


@dataclass(frozen=True, slots=True, kw_only=True)
class TypedLabTotal(Kept):
    """A typed teacher's Lab Total in one Technique and Form (DE p. 251)."""

    technique: Technique
    form: Form
    total: int

    def __post_init__(self) -> None:
        if self.technique not in TECHNIQUES or self.form not in FORMS:
            raise ValueError("A Lab Total is of a Technique and a Form.")
        _check_up_to(self.total, "A teacher's Lab Total", 0, MOST_BOOK_FIGURE)


@dataclass(frozen=True, slots=True, kw_only=True)
class TypedTeacher(Kept):
    """Who taught a character in a season before play, where nobody in the saga
    did: what of them the lesson turns on (DE pp. 251, 270, 377-378)."""

    name: str
    #: Their score in what they taught; None for one who opened Arts or taught
    #: spells.
    score: int | None = None
    #: What one who taught a class had to teach with; None for one who trained.
    communication: int | None = None
    teaching: int | None = None
    #: Whether their own Parma Magica keeps a student's Gift from them (DE p. 146).
    has_parma: bool = False
    #: The Arts one who opened a student's was below 5 in.
    below_five: tuple[Art, ...] = ()
    #: The Lab Total of one who taught spells in each Technique and Form they did.
    lab_totals: tuple[TypedLabTotal, ...] = ()

    def __post_init__(self) -> None:
        _check_typed_name(self.name, "A teacher's name")
        _check_flag(self.has_parma, "Whether a teacher has Parma Magica")
        if self.score is not None:
            _check_up_to(self.score, "A teacher's score", 1, MOST_BOOK_FIGURE)
        if not set(self.below_five) <= set(ARTS):
            raise ValueError("A teacher is below 5 only in an Art.")
        _check_distinct(self.below_five, "below_five")
        _check_distinct(
            [(each.technique, each.form) for each in self.lab_totals], "lab_totals"
        )
        if (self.communication is None) != (self.teaching is None):
            raise ValueError("A teacher has both Communication and Teaching.")
        if self.communication is not None:
            least, most = -MOST_CHARACTERISTIC, MOST_TYPED_COMMUNICATION
            _check_up_to(self.communication, "Communication", least, most)
            _check_up_to(self.teaching, "Teaching", 0, MOST_BOOK_FIGURE)


@dataclass(frozen=True, slots=True, kw_only=True)
class TypedBook(Kept):
    """What a character read in a season before play, where the saga has no such
    book. It is about what they read it for."""

    title: str
    kind: BookKind
    quality: int
    #: How far a summa takes its reader; None for a tractatus.
    level: int | None = None

    def __post_init__(self) -> None:
        _check_typed_name(self.title, "A book's title")
        _check_up_to(self.quality, "A book's Quality", 0, MOST_BOOK_FIGURE)
        if self.kind == "summa":
            _check_up_to(self.level, "A summa's Level", 1, MOST_BOOK_FIGURE)
        elif self.level is not None:
            raise ValueError("Only a summa has a Level.")


def _check_typed_name(name: str, what: str) -> None:
    _check_words(name, what)
    if len(name) > MOST_BOOK_WORDS:
        raise ValueError(f"{what} is too long.")
    if name != one_line(name):
        raise ValueError(f"{what} must be on one line.")


@dataclass(frozen=True, slots=True, kw_only=True)
class SeasonPlan(Record):
    """What a character is to do with one season, and once `applied`, what they
    did with it. Who may read it, and who changes it, is as for the character."""

    id: str
    character_id: str
    year: int
    season: Season
    #: None while all that is said of a season to come is that they are away.
    activity: Activity | None
    #: Where the season is spent; None if nowhere is said, or for a reader who
    #: may not know of it, as for the two links below.
    place_id: str | None = None
    teacher_id: str | None = None
    #: What they read.
    book_id: str | None = None
    #: Who taught them, or what they read, in a season before play that no teacher
    #: or book of the saga's is linked to.
    typed_teacher: TypedTeacher | None = None
    typed_book: TypedBook | None = None
    #: What the stress die for their study of raw vis before play came to, and
    #: whether it botched; None until somebody types it.
    stress_die: int | None = None
    botched: bool = False
    #: What a lesson before play gave them from a parens since deleted; None for any
    #: other season.
    gains_kept: tuple[PlanGain, ...] | None = None
    #: The book they write or the copy they make, once it is begun. A season that
    #: made several names the first.
    making_id: str | None = None
    #: What they copy: one book, or up to three tractatus copied quickly. A book
    #: named twice is copied twice. One of a book since deleted is left as it was.
    source_ids: tuple[str, ...] = ()
    #: What they do to the book they write or copy; None for any other activity,
    #: or for a reader who may not know of the book.
    work: BookWork | None = None
    #: What the plans made together as one run share; empty for one on its own.
    run_id: str = ""
    #: The score that ends a run made "until done", in each subject.
    goal: int | None = None
    #: Whether the season ended with it. It is never worked out again.
    applied: bool = False
    #: Whether they could do neither this nor anything else, so that `activity` is
    #: only what was planned.
    missed: bool = False
    gains: tuple[PlanGain, ...] = ()
    #: How many days of it their storyguide says they are away, such as on an
    #: adventure, apart from any they are badly hurt for.
    days_away: int = 0
    #: How many days away there were when it was last planned knowing of them.
    #: While `days_away` is any other number, somebody is still to say what comes
    #: of them.
    days_away_settled: int = 0
    #: Whether their storyguide lets it count as a season of work they owe.
    work_excused: bool = False
    #: Whether one who teaches protects as many students as they can with their
    #: Parma Magica.
    parma_covers_students: bool = True
    #: Whether their storyguide lets them read a book another is reading too.
    book_shared: bool = False
    #: The Source Quality their storyguide gives it: an Adventure's, or one of
    #: Practice that the book lets be other than the usual. None if they gave none.
    source_quality: int | None = None
    #: Whether their storyguide lets it take them past a score that something
    #: they hold stops them at.
    limit_lifted: bool = False
    #: A plan has neither of its own: its character's are what count.
    known: bool = False
    storyguide_id: str = ""

    @property
    def learnt(self) -> tuple[PlanSubject, ...]:
        if self.work is not None:
            return self.work.exposure
        return self.activity.learnt if self.activity else ()

    def is_joined_by(self, student: SeasonPlan) -> bool:
        """Whether whoever has the plan `student` is to be in the lesson that
        this one, saved or not, gives."""
        return bool(
            not student.applied
            and student.teacher_id == self.character_id
            and self.activity
            and student.activity
            and self.activity.is_lesson_of(student.activity)
            and (student.year, student.season) == (self.year, self.season)
            and student.place_id == self.place_id
        )

    def __post_init__(self) -> None:
        _check_up_to(self.year, "A plan's year", FIRST_YEAR - 1, LAST_YEAR)
        if self.goal is not None:
            _check_up_to(self.goal, "A run's goal", 1, MOST_GOAL)
            if not self.run_id:
                raise ValueError("Only a run has a goal.")
        if self.run_id:
            check_plain_id(self.run_id, "run_id")
        _check_flag(self.applied, "applied")
        _check_flag(self.missed, "missed")
        for days in (self.days_away, self.days_away_settled):
            _check_up_to(days, "A plan's days away", 0, MOST_DAYS_IN_SEASON)
        if self.activity is None and (
            not self.days_away
            or self.applied
            or self.run_id
            or self.teacher_id
            or self.place_id
            or self.book_id
            or self.book_shared
            or self.work_excused
            or self.limit_lifted
            or self.work
        ):
            raise ValueError(
                "Only a season to come that they are away for has no activity."
            )
        makes_book = self.activity is not None and self.activity.makes_book
        if not makes_book and (self.work or self.making_id or self.source_ids):
            raise ValueError("Only one who writes or copies a book has one to make.")
        if len(self.source_ids) > MOST_COPIES:
            raise ValueError(f"A season makes at most {MOST_COPIES} copies.")
        for each in self.source_ids:
            check_plain_id(each, "source id")
        self._check_typed()
        self._check_die()
        if self.gains_kept is not None and not (
            self.activity
            and self.activity.is_taken
            and self.teacher_id is None
            and self.typed_teacher is None
            and not self.applied
        ):
            raise ValueError("Only a lesson with no teacher left has its gains kept.")
        _check_flag(self.work_excused, "work_excused")
        _check_flag(self.parma_covers_students, "parma_covers_students")
        _check_flag(self.book_shared, "book_shared")
        if self.source_quality is not None:
            ruled = RULED_QUALITY.get(self.activity.name) if self.activity else None
            if ruled is None:
                raise ValueError("Only an Adventure or Practice is given a quality.")
            _check_up_to(self.source_quality, "Its Source Quality", *ruled)
        _check_flag(self.limit_lifted, "limit_lifted")
        if self.gains and not self.applied:
            raise ValueError("Only a season that is over has given experience.")
        if self.missed and (self.gains or not self.applied):
            raise ValueError("A missed season is over, and gave no experience.")
        _check_distinct([each.subject.key for each in self.gains], "gains")
        if self.known or self.storyguide_id:
            raise ValueError("A plan is read as its character is.")

    def _check_die(self) -> None:
        _check_flag(self.botched, "botched")
        if self.stress_die is not None:
            _check_up_to(self.stress_die, "A stress die", 0, MOST_STRESS_DIE)
            if not (self.activity and self.activity.studies_vis):
                raise ValueError("Only a study of raw vis has a stress die typed.")
        if self.botched and self.stress_die != 0:
            raise ValueError("Only a stress die of 0 botches.")

    def _check_typed(self) -> None:
        doing = self.activity
        if (who := self.typed_teacher) is not None:
            if not (doing and doing.is_taken) or self.teacher_id:
                raise ValueError("Only a student with no other teacher has one typed.")
            if (doing.name == "taught") != (who.teaching is not None):
                raise ValueError("Only one who teaches a class has Teaching typed.")
            if (doing.name in HERMETIC_LESSONS) != (who.score is None):
                raise ValueError("A teacher of a subject has a score in it.")
            if who.has_parma and doing.name in HERMETIC_LESSONS:
                raise ValueError("Parma Magica bears on no such lesson.")
            if who.below_five and doing.name != "opening_the_arts":
                raise ValueError("Only one who opened Arts has any below 5 typed.")
            if bool(who.lab_totals) != bool(doing.spells):
                raise ValueError("Only one who teaches spells has Lab Totals typed.")
        reads_typed = doing and doing.is_reading and not self.book_id
        if self.typed_book is not None and not reads_typed:
            raise ValueError("Only a reader with no other book has one typed.")


#: What was done about a request to be taught. Whether one left `waiting` can still
#: be answered is asked of its season and its characters.
RequestStatus = Literal["waiting", "accepted", "declined", "withdrawn"]

#: How many requests one character may have waiting and still ask, and how many
#: that are over are kept. Far past any use, it bounds what one seat can add.
MOST_REQUESTS: Final = 20


@dataclass(frozen=True, slots=True, kw_only=True)
class TeachingRequest(Record):
    """A character's request to be given one lesson in one season. Who may read it
    is asked of both of them."""

    id: str
    student_id: str
    #: Who was asked; None once they are deleted, or for a reader who may not know
    #: of them.
    teacher_id: str | None
    year: int
    season: Season
    #: What the student would do, which says how they are taught and in what.
    activity: Activity
    status: RequestStatus = "waiting"
    #: A request has neither of its own: its characters' are what count.
    known: bool = False
    storyguide_id: str = ""

    def __post_init__(self) -> None:
        _check_up_to(self.year, "A request's year", FIRST_YEAR - 1, LAST_YEAR)
        if not self.activity.is_taken:
            raise ValueError("Only a lesson is asked for.")
        if self.teacher_id == self.student_id:
            raise ValueError("Nobody asks themself to teach them.")
        if self.status not in get_args(RequestStatus):
            raise ValueError("That is no way for a request to stand.")
        if self.known or self.storyguide_id:
            raise ValueError("A request is read as its characters are.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Grant(Kept):
    """Why a character has something they didn't take themselves, and where
    the book says so."""

    #: How it was gained after creation, such as "gained In Play"; empty for
    #: what they started with.
    gained: str = ""

    #: The catalog id of what gave it, such as a House's catalog id; empty when
    #: nothing the character holds did.
    by: str = ""
    #: Whether `by` is a House, kept here so it is known once the catalog no
    #: longer has that House.
    by_house: bool = False
    #: Whether `by` is a kind of Mythic Companion, kept for the same reason.
    by_kind: bool = False
    #: Whether `by` is a magical tradition that added this required entry.
    by_tradition: bool = False
    #: The `copy_id` of the held Virtue or Flaw that gave it, which it goes
    #: with; empty when a House, a kind, a tradition or nothing they hold did.
    by_copy: str = ""
    #: The choice it fills, by its key in the giver's catalog entry; empty for
    #: what was given outright.
    choice: str = ""
    reason: str
    book: str
    page: int | None = None

    def __post_init__(self) -> None:
        if self.by:
            check_catalog_id(self.by, "giver")
        for value, what in (
            (self.choice, "choice"),
            (self.by_copy, "giving copy's id"),
        ):
            if value:
                check_plain_id(value, what)
        givers = (self.by_house, self.by_kind, self.by_tradition, bool(self.by_copy))
        if (self.choice or any(givers)) and not self.by:
            raise ValueError(
                "A choice, a House, a kind, a tradition or a copy needs the giver's id."
            )
        if sum(givers) > 1:
            raise ValueError(
                "What gave it is a House, a kind, a tradition or a held copy, not two."
            )
        _check_trimmed(self.gained, "how it was gained")
        for value, what in ((self.reason, "reason"), (self.book, "book")):
            if not value.strip():
                raise ValueError(f"{what} must not be empty.")
        if self.page is not None:
            check_int(self.page, "page", minimum=1)


@dataclass(frozen=True, slots=True, kw_only=True)
class Chosen(Kept):
    """What fills one blank of a Virtue or Flaw."""

    #: The blank it fills, by the name the catalog entry gives it.
    blank: str
    #: The id of what was chosen, or the words written where the blank asks for
    #: words. Whether it fits is asked as it is taken and not as it is read, so
    #: one the catalog has no more is kept and adds nothing.
    value: str
    #: What fills the blank of an Ability chosen, such as Area Lore's region.
    detail: str = ""

    def __post_init__(self) -> None:
        if not BLANK_NAME.fullmatch(self.blank):
            raise ValueError("A blank is named in lower-case words.")
        _check_words(self.value, "What is chosen")
        _check_trimmed(self.detail, "detail")
        if max(map(len, (self.blank, self.value, self.detail))) > MAX_CHOICE_LENGTH:
            raise ValueError("What is chosen is too long.")


def in_order(choices: Iterable[Chosen]) -> tuple[Chosen, ...]:
    """`choices` by blank, so that two lists of the same ones are equal. How
    many a blank may have is for its entry to say, as with what may fill it."""
    return tuple(sorted(choices, key=lambda c: (c.blank, c.value, c.detail)))


@dataclass(frozen=True, slots=True, kw_only=True)
class TakenEntry(Kept):
    """One catalog entry held by a character, named by its catalog id."""

    id: str
    #: What fills the blank in a spell's name. A Virtue or Flaw has `choices`,
    #: but one saved before those were kept may still have its answer here.
    detail: str = ""
    #: What fills each blank of a Virtue or Flaw. Always empty on a spell.
    choices: tuple[Chosen, ...] = ()
    #: What gave it, if something did; None if they took it themselves.
    grant: Grant | None = None
    #: Which held copy of a Virtue or Flaw this is, by a random id the writer
    #: gives it; empty until then, and always empty on a spell.
    copy_id: str = ""
    #: The realm a Supernatural Virtue or Flaw is of (DE p. 64). None on any
    #: other, on a spell, and on one the catalog lacked as it was taken.
    realm: SupernaturalRealm | None = None
    #: Whether the player says a spell is within their Magical Focus (DE p. 94),
    #: which counts only while they hold one. Never on a Virtue or Flaw.
    within_focus: bool = False

    def __post_init__(self) -> None:
        check_catalog_id(self.id, "entry id")
        if self.copy_id:
            check_plain_id(self.copy_id, "copy id")
        if self.realm is not None and self.realm not in SUPERNATURAL_REALMS:
            raise ValueError("That is no supernatural realm.")
        _check_trimmed(self.detail, "detail")
        object.__setattr__(self, "choices", in_order(self.choices))


@dataclass(frozen=True, slots=True, kw_only=True)
class ArtXp(Kept):
    art: Art
    xp: int

    def __post_init__(self) -> None:
        check_int(self.xp, "Art xp", minimum=0)


@dataclass(frozen=True, slots=True, kw_only=True)
class AbilityXp(Kept):
    #: The Ability's catalog id.
    id: str
    #: What fills the blank in its name, such as the region of an Area Lore.
    detail: str = ""
    #: All of it, `granted_xp` included.
    xp: int
    specialty: str = ""
    #: How much of `xp` was given for free, once however many gave it, and
    #: everything that did.
    granted_xp: int = 0
    grants: tuple[Grant, ...] = ()

    def __post_init__(self) -> None:
        check_catalog_id(self.id, "Ability id")
        _check_trimmed(self.detail, "detail")
        check_int(self.xp, "Ability xp", minimum=0)
        _check_trimmed(self.specialty, "specialty")
        check_int(self.granted_xp, "granted_xp", minimum=0)
        if self.granted_xp > self.xp:
            raise ValueError("granted_xp must not be more than xp.")
        if (self.granted_xp > 0) != bool(self.grants):
            raise ValueError("granted_xp needs a grant, and a grant needs it.")

    @property
    def key(self) -> AbilityKey:
        return AbilityKey(self.id, self.detail)


@dataclass(frozen=True, slots=True, kw_only=True)
class CreationSpend(Kept):
    """One line of a character's creation ledger: what a creation budget paid
    for. What it bought is on the character already, and what is left of the
    budget is worked out from these lines."""

    #: The catalog id of the budget, such as a creation stage's.
    budget: str
    #: What kind of thing was bought, kept here so it is known once the catalog
    #: no longer has it.
    buys: Purchase = "abilities"
    #: What was bought: an Ability's or a spell's catalog id, or an Art's name.
    target: str
    #: What fills the blank in the target's name.
    detail: str = ""
    #: The experience points spent, or the spell's levels.
    amount: int
    #: The age they reached in the year the points are from, for a budget
    #: that gives each year's apart.
    age: int | None = None
    note: str = ""

    def __post_init__(self) -> None:
        check_catalog_id(self.budget, "budget")
        check_catalog_id(self.target, "target")
        if self.buys == "arts" and self.target not in ARTS:
            raise ValueError("target must be an Art.")
        _check_trimmed(self.detail, "detail")
        check_int(self.amount, "amount", minimum=1)
        if self.age is not None:
            check_int(self.age, "age", minimum=0)
        _check_trimmed(self.note, "note")

    @property
    def ability_key(self) -> AbilityKey:
        return AbilityKey(self.target, self.detail)


@dataclass(frozen=True, slots=True, kw_only=True)
class LabSeasons(Kept):
    """A line of a character's creation ledger that spends nothing: how many
    seasons of one year before play went on lab work (DE p. 51)."""

    #: The catalog id of the budget the year's points are from.
    budget: str
    #: The age they reached in that year.
    age: int
    seasons: int

    def __post_init__(self) -> None:
        check_catalog_id(self.budget, "budget")
        check_int(self.age, "age", minimum=0)
        if not 1 <= check_int(self.seasons, "seasons") <= len(SEASONS):
            raise ValueError("A year has from 1 to 4 seasons of lab work, or none.")


#: The most Fatigue levels of one kind a character keeps. The book has no limit;
#: this keeps a mistyped number out.
MOST_FATIGUE = 100

#: The furthest a person's bought Characteristic is from 0 (DE p. 48). What a
#: Virtue, a Flaw or childhood changes is worked out on top of it.
MOST_CHARACTERISTIC = 3
#: The furthest a Personality Trait goes from 0, which only a Major Personality
#: Flaw justifies (DE p. 28).
MOST_TRAIT = 6


def check_trait_score(value: object) -> int:
    """Require a score a Personality Trait may have."""
    score = check_int(value, "Personality Trait score")
    if abs(score) > MOST_TRAIT:
        raise ValueError(f"A Personality Trait is from -{MOST_TRAIT} to +{MOST_TRAIT}.")
    return score


@dataclass(frozen=True, slots=True, kw_only=True)
class PersonalityTrait(Kept):
    """How the character tends to behave, such as Brave +3 (DE p. 28)."""

    name: str
    score: int

    def __post_init__(self) -> None:
        _check_words(self.name, "A Personality Trait's name")
        check_trait_score(self.score)

    @property
    def key(self) -> NonBlankText:
        return NonBlankText(self.name)


@dataclass(frozen=True, slots=True, kw_only=True)
class Reputation(Kept):
    """What the character is known for, and among whom (DE p. 28). One that a
    Virtue or Flaw gives isn't kept here: it is worked out from the entry."""

    content: str
    #: The catalog id of the table that says what counts as distance for it.
    type: str
    #: Whether it is a bad one, which changes no roll.
    bad: bool
    #: Its score is worked out from this (DE p. 386).
    xp: int
    #: How far it is known, in the troupe's own words; empty while not said.
    reach: str = ""
    #: The content and type of the bad one it is meant to replace (DE p. 386);
    #: both empty for none.
    replaces: str = ""
    replaces_type: str = ""

    def __post_init__(self) -> None:
        _check_words(self.content, "A Reputation's content")
        check_catalog_id(self.type, "Reputation type")
        check_int(self.xp, "Reputation xp", minimum=0)
        _check_trimmed(self.reach, "How far a Reputation is known")
        _check_trimmed(self.replaces, "The Reputation one replaces")
        if self.replaces_type:
            check_catalog_id(self.replaces_type, "Reputation type")
        if bool(self.replaces) != bool(self.replaces_type):
            raise ValueError("A Reputation replaces one of a type.")
        if self.replaces_key == self.key:
            raise ValueError("A Reputation replaces one of another name or type.")

    @property
    def key(self) -> tuple[NonBlankText, str]:
        return NonBlankText(self.content), self.type

    @property
    def replaces_key(self) -> tuple[NonBlankText, str] | None:
        """The `key` of the one it is meant to replace; None for none."""
        if not self.replaces:
            return None
        return NonBlankText(self.replaces), self.replaces_type


#: The longest name and note a Condition has, and the most one character has.
MOST_CONDITION_NAME = 100
MOST_CONDITION_NOTE = 500
MOST_CONDITIONS = 50


@dataclass(frozen=True, slots=True, kw_only=True)
class Condition(Kept):
    """A named state a spell or effect leaves on a character. It changes no
    roll.

    Pattern: Value Object."""

    #: Tells it from another of the same name.
    id: str
    name: str
    note: str = ""
    #: The last day it holds, all that night too; None until someone removes it.
    last_day: SagaDate | None = None

    def __post_init__(self) -> None:
        check_plain_id(self.id, "A Condition's id")
        _check_words(self.name, "A Condition's name")
        if len(self.name) > MOST_CONDITION_NAME:
            raise ValueError("A Condition's name is too long.")
        _check_trimmed(self.note, "A Condition's note")
        if len(self.note) > MOST_CONDITION_NOTE:
            raise ValueError("A Condition's note is too long.")
        if self.last_day is not None and self.last_day.night:
            raise ValueError("A Condition's last day is a day, not a night.")


def _check_conditions(conditions: tuple[Condition, ...]) -> None:
    _check_distinct([held.id for held in conditions], "conditions")
    if len(conditions) > MOST_CONDITIONS:
        raise ValueError(f"A character has at most {MOST_CONDITIONS} Conditions.")


#: The longest words a Goal has, the highest score one is for, and the most one
#: character has. Far past any use, they keep a hostile message small.
MOST_GOAL_WORDS: Final = 200
MOST_GOAL_SCORE: Final = 100
MOST_GOALS: Final = 50


@dataclass(frozen=True, slots=True, kw_only=True)
class Goal(Kept):
    """Something a character is working toward. It gives them nothing.

    Pattern: Value Object."""

    #: Tells it from another in the same words.
    id: str
    words: str
    #: Whether everyone who reads the character reads it, or only their player and
    #: storyguide.
    shared: bool = False
    #: What they mean to be good at, and the score to reach in it: both or neither.
    subject: PlanSubject | None = None
    target_score: int | None = None
    #: The year they mean to have done it by the end of.
    target_year: int | None = None

    def __post_init__(self) -> None:
        check_plain_id(self.id, "A Goal's id")
        _check_words(self.words, "A Goal's words")
        if len(self.words) > MOST_GOAL_WORDS:
            raise ValueError(f"A Goal is at most {MOST_GOAL_WORDS} characters.")
        _check_flag(self.shared, "Whether a Goal is shared")
        if (self.subject is None) != (self.target_score is None):
            raise ValueError(
                "A Goal has both an Art or Ability and a score, or neither."
            )
        if self.target_score is not None:
            _check_up_to(self.target_score, "A Goal's score", 1, MOST_GOAL_SCORE)
        if self.target_year is not None:
            _check_up_to(self.target_year, "A Goal's year", FIRST_YEAR, LAST_YEAR)


def _check_goals(goals: tuple[Goal, ...]) -> None:
    _check_distinct([goal.id for goal in goals], "goals")
    if len(goals) > MOST_GOALS:
        raise ValueError(f"A character has at most {MOST_GOALS} Goals.")


#: The most pawns one lot of raw vis is, the most lots one character has, and the
#: longest words on one. The book has no limit; these keep a hostile message
#: small.
MOST_PAWNS: Final = 1000
#: Spring and Summer have as many.
MOST_DAYS_IN_SEASON: Final = 92
MOST_VIS_LOTS: Final = 200
MOST_VIS_WORDS: Final = 500


@dataclass(frozen=True, slots=True, kw_only=True)
class DaysHurt(Kept):
    """How many days of one season somebody was badly hurt, which costs them
    some or all of it (DE p. 405).

    Pattern: Value Object."""

    #: How far they are counted, whose season they are of. Nights before it are
    #: not counted again if the date is set back within that season. To be hurt in
    #: any other season starts anew, as only one is kept.
    until: SagaDate
    #: At a Wound Penalty of -3 to -5.
    moderate: int = 0
    #: At one of -6 or worse, or Incapacitated.
    severe: int = 0

    def __post_init__(self) -> None:
        for name in ("moderate", "severe"):
            check_int(getattr(self, name), name, minimum=0)
        if not 1 <= self.moderate + self.severe <= MOST_DAYS_IN_SEASON:
            raise ValueError(
                f"From 1 to {MOST_DAYS_IN_SEASON} days of a season are spent hurt."
            )


@dataclass(frozen=True, slots=True, kw_only=True)
class VisLot(Kept):
    """Some pawns of raw vis of one Art, kept apart from any other lot even if
    they are alike (DE p. 212).

    Pattern: Value Object."""

    #: Tells it from another that is alike.
    id: str
    art: Art
    pawns: int
    #: What it is held in, or anything else said of it.
    words: str = ""
    #: The catalog's entry for what taints it (DE p. 422).
    taint: str | None = None
    #: Whether the players know of the taint.
    taint_known: bool = False

    def __post_init__(self) -> None:
        check_plain_id(self.id, "A lot of vis's id")
        if self.art not in ARTS:
            raise ValueError("Vis is of one Technique or Form.")
        _check_up_to(self.pawns, "A lot's pawns", 1, MOST_PAWNS)
        _check_trimmed(self.words, "What is said of vis")
        if len(self.words) > MOST_VIS_WORDS:
            raise ValueError(
                f"Vis is described in at most {MOST_VIS_WORDS} characters."
            )
        if self.taint is not None:
            check_catalog_id(self.taint, "A Taint's id")
        _check_flag(self.taint_known, "Whether the players know of the taint")
        if self.taint_known and self.taint is None:
            raise ValueError("Vis with no Taint has none for the players to know of.")


#: The most pawns tainted by one thing that a character is counted as having used.
MOST_VIS_USED: Final = 1_000_000


@dataclass(frozen=True, slots=True, kw_only=True)
class TaintedVisUsed(Kept):
    """How many pawns of vis with one Taint a character has ever used.

    Pattern: Value Object."""

    #: The catalog's entry for it.
    taint: str
    pawns: int

    def __post_init__(self) -> None:
        check_catalog_id(self.taint, "A Taint's id")
        _check_up_to(self.pawns, "The pawns used", 1, MOST_VIS_USED)


@dataclass(frozen=True, slots=True, kw_only=True)
class VisHunger(Kept):
    """How a character's hunger for vis of one Form stands (DE p. 133). It is
    kept after they lose the Flaw, as they may have it again in a season that a
    pawn has covered.

    Pattern: Value Object."""

    form: Form
    #: The last season they consumed a pawn of it in.
    last_season_covered: SeasonYear | None = None
    #: The last season that ended without one, and took a level if they had one
    #: to lose.
    last_season_hungry: SeasonYear | None = None
    #: How many of their Long-Term levels only such a pawn gives back.
    levels_lost: int = 0

    def __post_init__(self) -> None:
        if self.form not in FORMS:
            raise ValueError("A hunger for vis is for one Form.")
        for season in (self.last_season_covered, self.last_season_hungry):
            if season is not None:
                # January and February are of the Winter before.
                first = FIRST_YEAR - (season.season == "Winter")
                _check_up_to(season.year, "A season's year", first, LAST_YEAR)
        _check_up_to(self.levels_lost, "The levels a hunger took", 0, MOST_FATIGUE)


#: Where a piece of gear is. All but what is left behind counts for Load.
GearPlace = Literal["in_hand", "worn", "carried", "left_behind"]
#: How much of the body a suit of armor covers (DE p. 400).
ArmorCoverage = Literal["partial", "full"]
#: The most of each a character may have. The book has no limit; these keep a
#: hostile message small.
MOST_GEAR_PIECES: Final = 200
MOST_GEAR_QUANTITY: Final = 1000
MOST_GEAR_LOAD: Final = 100
MOST_GEAR_WORDS: Final = MOST_VIS_WORDS


@dataclass(frozen=True, slots=True, kw_only=True)
class GearItem(Kept):
    """A piece of gear, or several alike: a weapon, shield or suit of armor by
    catalog id, or anything else by its name and typed Load.

    Pattern: Value Object. Nothing worked out from it is saved: Load, Burden
    and Encumbrance are `rules/gear.py`'s."""

    #: Random, and given by the writer; empty until it is.
    id: str = ""
    #: The weapon, shield or armor it is, by catalog id; None for a plain item.
    entry: str | None = None
    #: What a plain item is called, or a weapon's or armor's own name, if it
    #: has one.
    name: str = ""
    #: The Load of each of a plain item.
    load: int = 0
    quantity: int = 1
    description: str = ""
    place: GearPlace = "carried"
    #: For armor alone.
    coverage: ArmorCoverage | None = None

    def __post_init__(self) -> None:
        if self.id:
            check_plain_id(self.id, "gear id")
        if self.entry is None:
            self._check_plain()
        else:
            check_catalog_id(self.entry, "Weapon or armor id")
            if self.load:
                raise ValueError("A weapon or armor has the catalog's Load.")
            _check_trimmed(self.name, "A piece of gear's name")
        if len(self.name) > MAX_CHOICE_LENGTH:
            raise ValueError("A piece of gear's name is too long.")
        if not 1 <= check_int(self.quantity, "Quantity") <= MOST_GEAR_QUANTITY:
            raise ValueError(f"Quantity must be from 1 to {MOST_GEAR_QUANTITY}.")
        _check_trimmed(self.description, "A description of gear")
        if len(self.description) > MOST_GEAR_WORDS:
            raise ValueError(
                f"Gear is described in at most {MOST_GEAR_WORDS} characters."
            )
        if self.place == "worn" and (self.coverage is None or self.quantity > 1):
            raise ValueError("Only one suit of armor is worn.")
        if self.place == "in_hand" and self.coverage is not None:
            raise ValueError("Armor is worn, not in hand.")

    def _check_plain(self) -> None:
        _check_words(self.name, "A piece of gear's name")
        if check_int(self.load, "Load", minimum=0) > MOST_GEAR_LOAD:
            raise ValueError(f"Load must be at most {MOST_GEAR_LOAD}.")
        if self.coverage is not None or self.place in ("in_hand", "worn"):
            raise ValueError("Only a weapon, shield or armor is in hand or worn.")


def check_gear(gear: Sequence[GearItem]) -> None:
    """Refuse what no one character can have all of."""
    if len(gear) > MOST_GEAR_PIECES:
        raise ValueError(f"A character has at most {MOST_GEAR_PIECES} gear lines.")
    _check_distinct([piece.id for piece in gear if piece.id], "gear ids")
    if sum(piece.place == "worn" for piece in gear) > 1:
        raise ValueError("Only one suit of armor is worn.")


#: The kinds of wound a character lives with, least first (DE p. 404).
WoundLevel = Literal["Light", "Medium", "Heavy", "Incapacitating"]
WOUND_LEVELS: Final[tuple[WoundLevel, ...]] = get_args(WoundLevel)
#: What a wound came of. Who tends it, and with which Ability, turns on this.
WoundCause = Literal["injury", "disease", "poison"]
#: How a night's sleep goes for someone who may not sleep soundly.
Sleep = Literal["sound", "bad"]
#: The book limits none of these; they keep a hostile message small.
MOST_WOUNDS: Final = 100
#: The most a medic tends: every wound, and an aggravated Lingering Injury.
MOST_TENDED: Final = MOST_WOUNDS + 1
MOST_DAMAGE: Final = 1000
MOST_EPITAPH: Final = 500
MOST_MEDIC_SCORE: Final = 100
MOST_AID: Final = 100


@dataclass(frozen=True, slots=True, kw_only=True)
class Wound(Kept):
    """One wound a character has.

    Pattern: Value Object. What it takes from a roll, and when it is next rolled
    for, are worked out and never saved."""

    #: Random, and given by the writer.
    id: str
    level: WoundLevel
    cause: WoundCause
    day_taken: SagaDate
    #: When the time to its next Recovery roll is counted from.
    interval_from: SagaDate
    #: What its Recovery rolls so far have added to the next (DE p. 405).
    bonus: int = 0

    def __post_init__(self) -> None:
        check_plain_id(self.id, "wound id")
        check_int(self.bonus, "bonus", minimum=0)


def _check_up_to(value: object, what: str, least: int, most: int) -> None:
    if not least <= check_int(value, what) <= most:
        raise ValueError(f"{what} is from {least} to {most}.")


def _check_short_name(value: str, what: str) -> None:
    _check_trimmed(value, what)
    if not value:
        raise ValueError(f"{what} needs a name.")
    if len(value) > MAX_CHOICE_LENGTH:
        raise ValueError(f"{what}'s name is too long.")


#: How much of a record somebody has been told of. "aware" is its name alone.
Degree = Literal["aware"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Disclosure:
    """What a Player has been told of a record they can't read. It is no part of
    that record, and lasts whatever becomes of it until it is forgotten."""

    record_id: str
    #: A Player's id, or TROUPE for every Player there is or will be.
    player_id: str
    degree: Degree = "aware"

    def __post_init__(self) -> None:
        check_plain_id(self.record_id, "disclosed record's id")
        check_plain_id(self.player_id, "id of who it is disclosed to")
        if self.player_id in NOT_PLAYER_IDS - {TROUPE}:
            raise ValueError("A record is disclosed to a Player, or to every one.")
        if self.degree not in get_args(Degree):
            raise ValueError(f"A degree must be {choices_text(Degree)}.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Medic(Kept):
    """Who tends someone's wounds: a character of the saga, the patient
    included, or an outsider by name and score.

    Pattern: Value Object. A character's score is worked out on the day of the
    roll and never saved."""

    character_id: str | None = None
    name: str = ""
    #: An outsider's score in the Ability they tend with.
    score: int = 0
    #: The id of each of the patient's wounds their specialization is in. One that
    #: has healed names nothing.
    specialization_fits: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if len(self.specialization_fits) > MOST_TENDED:
            raise ValueError(f"A specialization fits at most {MOST_TENDED} wounds.")
        for wound_id in self.specialization_fits:
            check_plain_id(wound_id, "wound id")
        _check_distinct(self.specialization_fits, "wounds a specialization fits")
        _check_up_to(self.score, "A medic's score", 0, MOST_MEDIC_SCORE)
        if self.character_id is None:
            _check_short_name(self.name, "A medic")
            return
        check_plain_id(self.character_id, "medic's id")
        if self.name or self.score:
            raise ValueError("A medic is a character or an outsider, not both.")


@dataclass(frozen=True, slots=True, kw_only=True)
class MagicalAid(Kept):
    """Magic that helps someone recover (DE p. 406).

    Pattern: Value Object."""

    name: str
    bonus: int
    first_day: SagaDate
    last_day: SagaDate

    def __post_init__(self) -> None:
        _check_short_name(self.name, "Magical aid")
        _check_up_to(self.bonus, "Magical aid's bonus", 1, MOST_AID)
        if self.first_day.night or self.last_day.night:
            raise ValueError("Magical aid runs from one day to another.")
        if self.last_day < self.first_day:
            raise ValueError("Magical aid ends no earlier than it begins.")


@dataclass(frozen=True, slots=True, kw_only=True)
class BoundCheck(Kept):
    """The last season someone Bound to (Realm) rolled for, and how it went (DE
    p. 121).

    Pattern: Value Object."""

    season: Season
    year: int
    failed: bool

    def __post_init__(self) -> None:
        _check_up_to(self.year, "A season's year", FIRST_YEAR - 1, LAST_YEAR)
        _check_flag(self.failed, "Whether the roll failed")


@dataclass(frozen=True, slots=True, kw_only=True)
class Character(Record):
    id: str
    name: str
    covenant_id: str | None = None
    #: The Remote seat that plays the character, or TROUPE; empty for the
    #: storyguide.
    owner: str = ""
    #: The kept Picture of the character, by name.
    portrait: str | None = None
    concept: str = ""
    type: CharacterType = "companion"
    play_state: PlayState = "In Play"
    #: Their Hermetic House, by catalog id; None if they have none.
    house: str | None = None
    #: Their listed magical tradition, by catalog id; None if quick or none.
    tradition_id: str | None = None
    #: The typed name of a quick tradition on this character alone; mutually
    #: exclusive with `tradition_id`.
    tradition_name: str = ""
    #: The kind of Mythic Companion they are, by catalog id; None if they are
    #: none.
    mythic_kind: str | None = None
    #: None while it isn't known. Their age is worked out from it.
    year_of_birth: int | None = None
    #: The age a magus was apprenticed at; None while it isn't known.
    apprenticed_at: int | None = None
    #: Age they were abandoned; stays saved if the Flaw is dropped, and only
    #: applies while an abandoned apprenticeship is open.
    abandoned_at: int | None = None
    #: The age from which each season before play is planned (DE p. 55); None while
    #: every creation stage gives experience by its years.
    seasons_start_age: int | None = None
    #: Characteristics (DE p. 44).
    intelligence: int = 0
    perception: int = 0
    presence: int = 0
    communication: int = 0
    strength: int = 0
    stamina: int = 0
    dexterity: int = 0
    quickness: int = 0
    arts: tuple[ArtXp, ...] = ()
    abilities: tuple[AbilityXp, ...] = ()
    #: What each creation budget was spent on, in the order it was, and the
    #: lab seasons of each year, once a year.
    creation_ledger: tuple[CreationSpend | LabSeasons, ...] = ()
    #: The Formulaic spells the character knows, by catalog id.
    spells: tuple[TakenEntry, ...] = ()
    #: Virtues and Flaws held by the character, by catalog id.
    virtues_and_flaws: tuple[TakenEntry, ...] = ()
    #: The character who holds this one's voting sigil (DE p. 16). None while a
    #: member of the Order holds their own, as each does at first, and for
    #: anyone else, who has none.
    sigil_holder_id: str | None = None
    #: The distinctive mark left on a magus's spells (DE p. 224); empty while
    #: none has been recorded.
    wizard_sigil: str = ""
    #: The magus in the saga who trained this one; None for one named in words,
    #: or for nobody. Who a magus trained is read from these, never saved.
    parens_id: str | None = None
    #: A parens who isn't in the saga, and the catalog id of their House if it
    #: is known. Empty while `parens_id` names one, whose own are read instead.
    parens_name: str = ""
    parens_house: str | None = None
    #: Confidence Points the storyguide has awarded and those spent since the
    #: character began, and how often their Score was raised (DE p. 29). The
    #: Score and the Points left are worked out from these.
    confidence_gained: int = 0
    confidence_spent: int = 0
    confidence_raises: int = 0
    #: Fatigue levels lost, each kind apart (DE pp. 403-404). Together they are
    #: the place on the six levels, and may pass Unconscious.
    short_term_fatigue: int = 0
    long_term_fatigue: int = 0
    #: What a passing day does to their Fatigue. Each stays until taken off.
    not_resting: bool = False
    travelling_hard: bool = False
    travelling_on_foot: bool = False
    #: Whether what their Baneful Circumstances names is so of them.
    baneful_circumstances: bool = False
    #: The last moment whose rest or hard travel is counted already; None while
    #: neither is to come.
    fatigue_counts_from: SagaDate | None = None
    #: How a roll said they sleep tonight, for the morning to act on. None for a
    #: night nobody rolled for, which is sound.
    tonights_sleep: Sleep | None = None
    #: The morning they wake from the day and night a string of terrors ends in
    #: (DE p. 139); None unless they are asleep for it.
    night_terrors_sleeping_until: SagaDate | None = None
    #: Whether they are drawing on their Reserves of Strength, and the last day
    #: they did (DE p. 106).
    reserves_on: bool = False
    reserves_used_on: SagaDate | None = None
    #: In the order they were taken.
    wounds: tuple[Wound, ...] = ()
    #: Who tends their injuries, and who their diseases and poisonings; None for
    #: nobody.
    chirurgeon: Medic | None = None
    physician: Medic | None = None
    magical_aid: MagicalAid | None = None
    #: Their Lingering Injury while it is aggravated, kept as the Light Wound it
    #: recovers as (DE p. 135). It isn't one of their wounds.
    lingering_injury_aggravated: Wound | None = None
    #: What their Recovery rolls so far take from the next while Incapacitated
    #: (DE p. 405).
    incapacitated_penalty: int = 0
    #: None while they have never rolled for living outside the aura they are
    #: bound to.
    last_bound_check: BoundCheck | None = None
    #: When they died, of what, and by how much the damage passed their Soak;
    #: all None while they live.
    dead_on: SagaDate | None = None
    death_cause: WoundCause | None = None
    death_past_soak: int | None = None
    #: What is written over them once dead, if anything.
    epitaph: str = ""
    #: Whether the condition put on their death has been met (DE p. 75).
    death_prophecy_met: bool = False
    gear: tuple[GearItem, ...] = ()
    personality_traits: tuple[PersonalityTrait, ...] = ()
    reputations: tuple[Reputation, ...] = ()
    #: Active states on the character that conditional modifiers read (plain ids).
    states: tuple[str, ...] = ()
    #: Changed by Commands of their own, and by the date as it moves.
    conditions: tuple[Condition, ...] = ()
    raw_vis: tuple[VisLot, ...] = ()
    #: Of the last season any day was; None if none ever was. Those of another
    #: season than the one asked about count for nothing.
    days_hurt: DaysHurt | None = None
    #: For their storyguide alone: what they used of each Taint that has a
    #: warning, whether or not the players knew of it.
    tainted_vis_used: tuple[TaintedVisUsed, ...] = ()
    vis_hungers: tuple[VisHunger, ...] = ()
    #: How low their scores were in years they taught an apprentice before play, where
    #: no season of theirs says.
    scores_then: tuple[ScoresThen, ...] = ()
    #: A character someone plays is known, whatever this says.
    known: bool = False
    storyguide_id: str = ""
    #: What the storyguide has them do with each season nobody planned; None for
    #: what the rule says.
    default_plan: Activity | None = None
    secrets: tuple[Secret, ...] = ()
    #: For the character's player and storyguide alone.
    private_notes: str = ""
    #: Each one not shared is for the same two alone.
    goals: tuple[Goal, ...] = ()
    #: Who plays them, as the troupe writes it. It gives nobody a right to the
    #: character: `owner` does.
    player_name: str = ""
    birth_name: str = ""
    race_nationality: str = ""
    place_of_origin: str = ""
    religion: str = ""
    title_profession: str = ""
    #: In whatever units the troupe uses; None while it isn't known.
    height: float | None = None
    weight: float | None = None
    hair: str = ""
    eyes: str = ""
    handedness: Handedness = "right"
    appearance: str = ""
    biography: str = ""

    def __post_init__(self) -> None:
        for name in (
            "player_name",
            "birth_name",
            "race_nationality",
            "place_of_origin",
            "religion",
            "title_profession",
            "hair",
            "eyes",
        ):
            _check_trimmed(getattr(self, name), name)
        _check_measure(self.height, "height")
        _check_measure(self.weight, "weight")
        for name in CHARACTERISTICS:
            if abs(check_int(getattr(self, name), name)) > MOST_CHARACTERISTIC:
                raise ValueError(
                    f"{name.capitalize()} must be from -{MOST_CHARACTERISTIC} "
                    f"to +{MOST_CHARACTERISTIC}."
                )
        for name in ("apprenticed_at", "abandoned_at", "seasons_start_age"):
            if getattr(self, name) is not None:
                check_int(getattr(self, name), name, minimum=0)
        for name in ("confidence_gained", "confidence_spent", "confidence_raises"):
            check_int(getattr(self, name), name, minimum=0)
        for name in ("short_term_fatigue", "long_term_fatigue"):
            if check_int(getattr(self, name), name, minimum=0) > MOST_FATIGUE:
                raise ValueError(f"At most {MOST_FATIGUE} Fatigue levels of a kind.")
        for name in (
            "not_resting",
            "travelling_hard",
            "travelling_on_foot",
            "baneful_circumstances",
            "reserves_on",
            "death_prophecy_met",
        ):
            _check_flag(getattr(self, name), name)
        self._check_wounds_and_death()
        # One not yet kept has an empty id, and a link to nothing is the store's
        # to refuse.
        if self.id and self.sigil_holder_id == self.id:
            raise ValueError("A character can't be their own voting sigil's holder.")
        self._check_parens()
        if self.house is not None:
            check_catalog_id(self.house, "House id")
        if self.tradition_id is not None:
            check_catalog_id(self.tradition_id, "Magical tradition id")
        _check_trimmed(self.tradition_name, "tradition_name")
        if len(self.tradition_name) > MAX_CHOICE_LENGTH:
            raise ValueError("A tradition's name is too long.")
        if self.tradition_id is not None and self.tradition_name:
            raise ValueError(
                "A character can't have both a listed tradition and a typed tradition name."
            )
        if self.mythic_kind is not None:
            check_catalog_id(self.mythic_kind, "Mythic Companion kind id")
        for state in self.states:
            check_plain_id(state, "state")
        _check_distinct(self.states, "states")
        _check_distinct([held.art for held in self.arts], "arts")
        _check_distinct([each.year for each in self.scores_then], "scores_then")
        _check_distinct([known.id for known in self.spells], "spells")
        if any(known.copy_id for known in self.spells):
            raise ValueError("A spell has no copy id.")
        if any(known.realm for known in self.spells):
            raise ValueError("A spell is of no realm.")
        if any(known.choices for known in self.spells):
            raise ValueError("A spell has no choices.")
        if any(held.within_focus for held in self.virtues_and_flaws):
            raise ValueError("Only a spell is within a Magical Focus.")
        copies = [held.copy_id for held in self.virtues_and_flaws if held.copy_id]
        _check_distinct(copies, "copy ids")
        check_gear(self.gear)
        _check_distinct([held.key for held in self.abilities], "abilities")
        _check_distinct(
            [trait.key for trait in self.personality_traits], "personality_traits"
        )
        _check_distinct([held.key for held in self.reputations], "reputations")
        _check_conditions(self.conditions)
        self._check_vis()
        self._check_written()
        self._check_seasons()

    def _check_written(self) -> None:
        _check_distinct([secret.id for secret in self.secrets], "secrets")
        _check_goals(self.goals)

    def _check_seasons(self) -> None:
        worked = [x for x in self.creation_ledger if isinstance(x, LabSeasons)]
        _check_distinct([(x.budget, x.age) for x in worked], "years of lab seasons")
        _check_default(self.default_plan)

    def _check_vis(self) -> None:
        _check_distinct([lot.id for lot in self.raw_vis], "raw_vis")
        if len(self.raw_vis) > MOST_VIS_LOTS:
            raise ValueError(f"A character has at most {MOST_VIS_LOTS} lots of vis.")
        _check_distinct([used.taint for used in self.tainted_vis_used], "taints used")
        _check_distinct([hunger.form for hunger in self.vis_hungers], "vis_hungers")
        hungry = sum(hunger.levels_lost for hunger in self.vis_hungers)
        if hungry > self.long_term_fatigue:
            raise ValueError("A hunger takes only Long-Term levels that are lost.")

    def _check_parens(self) -> None:
        if self.id and self.parens_id == self.id:
            raise ValueError("A magus can't be their own parens.")
        _check_trimmed(self.parens_name, "parens_name")
        if len(self.parens_name) > MAX_CHOICE_LENGTH:
            raise ValueError("A parens's name is too long.")
        if self.parens_id is not None and self.parens_name:
            raise ValueError("A parens is a magus in the saga or a name, not both.")
        if self.parens_house is not None:
            check_catalog_id(self.parens_house, "The parens's House id")
            if not self.parens_name:
                raise ValueError("A parens's House goes with their name.")

    def _check_wounds_and_death(self) -> None:
        if len(self.wounds) > MOST_WOUNDS:
            raise ValueError(f"A character has at most {MOST_WOUNDS} wounds.")
        held = self.lingering_injury_aggravated
        if held and (held.level, held.cause) != ("Light", "injury"):
            raise ValueError("A Lingering Injury recovers as a Light Wound does.")
        tended = (*self.wounds, held) if held else self.wounds
        _check_distinct([wound.id for wound in tended], "wounds")
        dying = any(wound.level == "Incapacitating" for wound in self.wounds)
        check_int(self.incapacitated_penalty, "incapacitated_penalty", minimum=0)
        if self.incapacitated_penalty and not dying:
            raise ValueError("Only the Incapacitated have a penalty for it.")
        if (self.dead_on is None) != (self.death_cause is None):
            raise ValueError("A death has both a day and a cause.")
        if self.death_past_soak is not None and self.dead_on is None:
            raise ValueError("Only the dead have the damage that killed them.")
        if self.death_past_soak is not None:
            check_int(self.death_past_soak, "death_past_soak", minimum=1)
        _check_trimmed(self.epitaph, "An epitaph")
        if len(self.epitaph) > MOST_EPITAPH:
            raise ValueError(f"An epitaph is at most {MOST_EPITAPH} characters.")
        if self.epitaph and self.dead_on is None:
            raise ValueError("Only the dead have an epitaph.")
