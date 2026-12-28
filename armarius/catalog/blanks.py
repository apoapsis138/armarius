"""The blanks an entry leaves to whoever takes it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from ..records import BLANK_NAME, MAX_CHOICE_LENGTH, Chosen, check_plain_id
from .abilities import Ability
from .effects import Answer
from .entries import House
from .shapes import (
    Authored,
    BadField,
    CatalogEntry,
    check_counts,
    check_non_blank,
    check_texts,
    folded,
    naming,
)
from .vocabulary import BLANK_IDS, AbilityType, BlankKind

_NUMBERS: Final = ("two", "three", "four", "five", "six", "seven", "eight", "nine")


@dataclass(frozen=True, slots=True, kw_only=True)
class Option(Authored):
    """One of the few things the book lists for a blank."""

    id: str
    name: str

    def __post_init__(self) -> None:
        check_plain_id(self.id, "option id")
        check_non_blank(self.name, "option name")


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
    #: Whether Language Abilities are barred from filling an Ability blank.
    no_languages: bool = False
    #: Whether two copies with different answers to it are different choices.
    tells_apart: bool = True
    #: What must have been chosen for a list before it for this to be asked;
    #: anything, if None.
    if_chosen: Answer | None = None
    #: Whether one or more different Abilities fill it, each a choice of its own.
    several: bool = False
    #: How many must fill it, where it takes several; one or more, if None.
    count: int | None = None
    #: What to say while none fills it, where it may be left empty.
    or_none: str = ""
    #: The ids of the Abilities or Houses that may not fill it.
    leaves_out: tuple[str, ...] = ()
    #: The words it starts from, which stand for the answer of a copy saved
    #: with none.
    starts: str = ""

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
        if self.no_languages and self.kind != "ability":
            raise BadField("only an Ability can be a Language", "no_languages")
        if self.several and self.kind != "ability":
            raise BadField("only an Ability blank takes several", "several")
        if self.count is not None and not self.several:
            raise BadField("only a blank that takes several has a count", "count")
        check_counts(self, "count", least=2)
        check_texts(self, "or_none", "starts")
        any_number = self.several and self.count is None
        if self.or_none and not (any_number or self.kind == "house"):
            raise BadField(
                "only a blank for a House or any number may take none", "or_none"
            )
        if self.leaves_out and not self.asks_for_an_entry:
            raise BadField(
                "only a blank for an Ability or a House leaves some out", "leaves_out"
            )
        if len(set(self.leaves_out)) != len(self.leaves_out):
            raise BadField("each is named once", "leaves_out")
        if self.starts and self.kind != "words":
            raise BadField("only words start from some", "starts")
        if len(self.starts) > MAX_CHOICE_LENGTH:
            raise BadField("it is too long for a choice", "starts")

    @property
    def asks_for_an_entry(self) -> bool:
        """Whether what fills it is the id of a catalog entry."""
        return self.kind in ("ability", "house")

    def takes(self, entry: CatalogEntry | None) -> bool:
        """Whether a blank for a catalog entry may be filled with that one."""
        if entry is None or entry.id in self.leaves_out:
            return False
        if self.kind == "house":
            return isinstance(entry, House)
        return (
            isinstance(entry, Ability)
            and (not self.types or entry.type in self.types)
            and not (self.no_languages and entry.is_language)
        )

    @property
    def may_be_short(self) -> bool:
        """Whether a copy may be kept with fewer answers than it asks for."""
        return bool(self.count or self.or_none)

    @property
    def how_many(self) -> str:
        """Its `count` of Abilities, in words."""
        few = dict(enumerate(_NUMBERS, 2))
        return f"{few.get(self.count or 0, self.count)} Abilities"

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


def folded_choice(chosen: Chosen) -> tuple[str, str, str]:
    """`chosen` as it compares, whatever its spaces and case."""
    return chosen.blank, folded(chosen.value), folded(chosen.detail)
