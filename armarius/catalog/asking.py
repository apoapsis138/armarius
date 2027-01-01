"""What may be asked of a character, each thing by itself."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, Literal

from ..records import (
    Characteristic,
    CharacterType,
    SupernaturalRealm,
    check_catalog_id,
    check_int,
)
from .abilities import ScoreOf
from .shapes import Authored, BadField, Held, check_counts, check_non_blank
from .vocabulary import (
    GiftKind,
    StatusClass,
    TotalKind,
    VirtueCategory,
    VirtueKind,
    VirtueSize,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Answer(Authored):
    """One answer to one blank of the entry that has it."""

    blank: str
    value: str

    def __post_init__(self) -> None:
        check_non_blank(self.blank, "the blank an answer is to")
        check_non_blank(self.value, "an answer")

    @property
    def key(self) -> tuple[str, str]:
        return self.blank, self.value

    def was_given(self, held: Held) -> bool:
        """Whether that blank of `held` is filled with that value."""
        return any((c.blank, c.value) == self.key for c in held.choices)


def never_both(one: Answer | None, other: Answer | None) -> bool:
    """Whether those are two answers to one blank, which no copy has both of."""
    return bool(one and other and one.blank == other.blank and one != other)


@dataclass(frozen=True, slots=True, kw_only=True)
class IsOfType(Authored):
    """True of a character of `type`."""

    kind: ClassVar[Literal["character_type"]] = "character_type"
    type: CharacterType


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
    #: The realm each is of as it is held; one that is of none is of no realm.
    realm: SupernaturalRealm | None = None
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
            self.realm,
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


@dataclass(frozen=True, slots=True, kw_only=True)
class HoldsShare(Authored):
    """True while no more than one in `share` of all they hold of its kind,
    Virtues or Flaws, is that entry."""

    kind: ClassVar[Literal["holds_share"]] = "holds_share"
    entry: str
    share: int

    def __post_init__(self) -> None:
        check_catalog_id(self.entry, "entry")
        check_int(self.share, "share", minimum=2)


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
class WasAnswered(Authored):
    """True of a copy of the entry asking that has `answer` to one of its
    blanks."""

    kind: ClassVar[Literal["answered"]] = "answered"
    answer: Answer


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
