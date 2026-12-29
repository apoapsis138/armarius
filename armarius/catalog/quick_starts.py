"""The book's quick ways to begin a character: which Virtues and Flaws one of a
sort is to have (DE pp. 47, 56-58), and what a sample childhood taught them (DE
p. 48).

Pattern: Prototype. Each is plain data that a form is filled in from, and the
character keeps no link to it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..records import CharacterType, check_catalog_id
from .shapes import (
    Authored,
    CatalogEntry,
    check_counts,
    check_non_blank,
    check_texts,
    naming,
)
from .templates import TemplateBlank
from .vocabulary import AbilityType, BlankKind, VirtueCategory, VirtueKind, VirtueSize


@dataclass(frozen=True, slots=True, kw_only=True)
class QuickSlot(Authored):
    """A Virtue or Flaw of the player's choosing."""

    name: str
    kind: VirtueKind
    size: VirtueSize
    #: What it may be, by any one of its types.
    categories: tuple[VirtueCategory, ...] = ()
    #: The ids of all it may be, where the book names them.
    options: tuple[str, ...] = ()
    #: What is taken beside it in the Ability it gives, which it must then.
    beside: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        with naming("name"):
            check_non_blank(self.name, "name")
        check_texts(self, "name")
        if bool(self.categories) == bool(self.options):
            raise ValueError("a choice has either its types or its options")


@dataclass(frozen=True, slots=True, kw_only=True)
class QuickBlank(Authored):
    """One answer that fills the blank of everything it `takes`, such as the
    Ability of both a Puissant and an Affinity."""

    name: str
    kind: BlankKind
    takes: tuple[str, ...]
    #: Which Abilities may answer it: those of these types, or of these groups.
    types: tuple[AbilityType, ...] = ()
    ability_groups: tuple[str, ...] = ()
    #: The blank before it whose answer it can't have.
    differs_from: str = ""
    note: str = ""

    def __post_init__(self) -> None:
        with naming("name"):
            check_non_blank(self.name, "name")
        check_texts(self, "name", "note")
        if not self.takes:
            with naming("takes"):
                raise ValueError("it needs something to fill")
        if (self.types or self.ability_groups) and self.kind != "ability":
            raise ValueError("only an Ability has a type or a group")


@dataclass(frozen=True, slots=True, kw_only=True)
class QuickVersion(Authored):
    """What one of its versions has, where the book offers several."""

    name: str = ""
    entries: tuple[str, ...] = ()
    blanks: tuple[QuickBlank, ...] = ()

    def __post_init__(self) -> None:
        before = {""}
        for blank in self.blanks:
            if blank.differs_from not in before:
                with naming("blanks"):
                    raise ValueError("a blank differs from one before it")
            before.add(blank.name)


@dataclass(frozen=True, slots=True, kw_only=True)
class QuickStart(CatalogEntry):
    """The Virtues and Flaws of someone of that sort, some of them chosen."""

    type: CharacterType
    concept: str
    advice: str = ""
    #: The kind of Mythic Companion they are, which has choices of its own.
    mythic_kind: str | None = None
    #: What to know of each Flaw that kind requires, in its order.
    flaw_notes: tuple[str, ...] = ()
    #: The Social Status the book has them start from, unless their type or
    #: kind gives them theirs.
    social_status: str | None = None
    #: What its versions are picked by.
    version_label: str = ""
    versions: tuple[QuickVersion, ...] = ()
    slots: tuple[QuickSlot, ...] = ()
    #: How many more of each may be taken with it.
    more_virtues: int
    more_flaws: int

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        with naming("concept"):
            check_non_blank(self.concept, "concept")
        check_texts(self, "concept", "advice", "version_label")
        check_counts(self, "more_virtues", "more_flaws")
        names = [version.name for version in self.versions]
        several = len(names) > 1
        with naming("versions"):
            if len(set(names)) != len(names) or any(bool(n) != several for n in names):
                raise ValueError("each of several versions has a name of its own")
            if several != bool(self.version_label):
                raise ValueError("several versions need a label to pick them by")


@dataclass(frozen=True, slots=True, kw_only=True)
class ChildhoodAbility(Authored):
    """An Ability at the score a childhood gives it."""

    id: str
    score: int
    #: Which one it is, in words where `{key}` stands for an answer.
    detail: str = ""

    def __post_init__(self) -> None:
        check_catalog_id(self.id, "Ability id")
        check_counts(self, "score", least=1)
        check_texts(self, "detail")


@dataclass(frozen=True, slots=True, kw_only=True)
class SampleChildhood(CatalogEntry):
    """What a sort of childhood taught, beside a Native Language."""

    #: The creation stage whose experience it takes the place of.
    stage: str
    abilities: tuple[ChildhoodAbility, ...]
    asks: tuple[TemplateBlank, ...] = ()

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        check_catalog_id(self.stage, "stage id")
        with naming("asks"):
            details = " ".join(ability.detail for ability in self.abilities)
            if set(re.findall(r"\{(.*?)\}", details)) != {a.key for a in self.asks}:
                raise ValueError("asks for just what its words leave blank")
