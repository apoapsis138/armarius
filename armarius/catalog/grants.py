"""What an entry gives whoever has it, and what it leaves them to choose."""

from __future__ import annotations

import itertools
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Annotated

from ..records import (
    NonBlankText,
    check_catalog_id,
    check_int,
    check_plain_id,
    check_trait_score,
)
from .conditions import Asked, HasFact, check_when
from .effects import Answer, never_both
from .shapes import (
    BY_KIND,
    NAME_BLANK,
    Authored,
    BadField,
    CatalogEntry,
    EntryRef,
    check_blank,
    check_counts,
    check_non_blank,
    check_trimmed,
    folded,
    naming,
)
from .vocabulary import VirtueCategory, VirtueKind, VirtueSize


@dataclass(frozen=True, slots=True, kw_only=True)
class GivenReputation(Authored):
    """A Reputation that whoever holds an entry has because of it, at a score
    of its own (DE p. 52)."""

    #: The catalog id of its type, a table measuring `reputation_type`.
    type: str
    #: Whether it is a bad one. No default, as the book doesn't always print it.
    bad: bool
    score: int
    #: The blank that says its type, and the one that says its score, each a list
    #: whose ids are those. The two above are for a copy saved with no answer.
    type_chosen: str = ""
    score_chosen: str = ""
    #: What the character is known for. It may hold one `{blank}` that the entry
    #: declares.
    content: str
    #: What must have been chosen as the entry was taken; anything, if None.
    if_chosen: Answer | None = None
    #: When they have it; always, if it doesn't say.
    when: Annotated[Asked, BY_KIND] | None = None

    def __post_init__(self) -> None:
        check_catalog_id(self.type, "Reputation type")
        check_int(self.score, "Reputation score", minimum=1)
        check_blank(check_non_blank(self.content, "Reputation content"))
        if any(isinstance(leaf, HasFact) for leaf in check_when(self.when)):
            raise BadField("a Reputation can't depend on a fact", "when")

    def could_be(self, other: GivenReputation) -> bool:
        """Whether this could be given in the same words as `other`, which any
        words may fill a blank of."""
        if NAME_BLANK.search(self.content) and NAME_BLANK.search(other.content):
            return True
        parts = map(re.escape, NAME_BLANK.split(folded(self.content))[::2])
        return re.fullmatch(".+".join(parts), folded(other.content)) is not None


def check_given(given: Iterable[GivenReputation]) -> None:
    """ValueError if one entry could give the same Reputation twice."""
    for one, other in itertools.combinations(given, 2):
        any_type = one.type_chosen or other.type_chosen
        if never_both(one.if_chosen, other.if_chosen) or (
            one.type != other.type and not any_type
        ):
            continue
        if one.could_be(other) or other.could_be(one):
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
            check_non_blank(self.name, "Personality Trait name")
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


@dataclass(frozen=True, slots=True, kw_only=True)
class PickOne(Authored):
    """A free entry chosen from a few the book names."""

    key: str
    name: str
    options: tuple[EntryRef, ...]

    def __post_init__(self) -> None:
        check_plain_id(self.key, "choice key")
        check_non_blank(self.name, "choice name")
        if len(self.options) < 2 or len(set(self.options)) != len(self.options):
            raise ValueError("a choice needs two or more different options")


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenSlot(Authored):
    """A free entry of the player's own finding, of the kind described."""

    key: str
    name: str
    kind: VirtueKind
    size: VirtueSize
    #: The single catalog entry that may fill it, when it has a blank of its own.
    entry: str | None = None
    #: The category it must be in, or the one it must not be in.
    category: VirtueCategory | None = None
    outside_category: VirtueCategory | None = None
    #: How many Minor ones fill it in place of one Major; 0 if none do.
    or_minors: int = 0
    #: What else it must be, in words, for the troupe to judge.
    about: str = ""

    def __post_init__(self) -> None:
        check_plain_id(self.key, "choice key")
        check_non_blank(self.name, "choice name")
        if self.about != self.about.strip():
            raise ValueError("about must not start or end with spaces.")
        check_int(self.or_minors, "or_minors", minimum=0)
        if self.or_minors and self.size != "major":
            raise ValueError("only a Major slot can take Minor ones instead")
        if self.entry is not None:
            with naming("entry"):
                check_catalog_id(self.entry, "slot entry")
            if self.or_minors:
                raise ValueError("a slot for one entry can't take Minor ones instead")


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
        check_non_blank(self.name, "choice name")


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


def check_chosen(entry: CatalogEntry, *names: str) -> None:
    """ValueError if what a House, a type of character or a kind of Mythic
    Companion gives has a Reputation or a Personality Trait in it, or an Ability
    named by a blank."""
    for name in names:
        with naming(name):
            given: Grants = getattr(entry, name)
            if given.reputations or given.traits:
                raise ValueError(
                    "only a Virtue or Flaw may give Reputations or Personality Traits"
                )
            if any(ability.chosen for ability in given.abilities):
                raise ValueError("it has no blanks for 'chosen' to name")
