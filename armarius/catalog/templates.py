"""The book's ready-to-play characters (DE pp. 31-42), each as its page prints
it.

Pattern: Prototype. An entry is plain data that a new character is copied from
once, and the character keeps no link to it.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Final

from ..records import (
    ARTS,
    CHARACTERISTICS,
    AbilityKey,
    ArmorCoverage,
    Art,
    CharacterType,
    GearItem,
    GearPlace,
    NonBlankText,
    check_catalog_id,
    check_gear,
    check_trait_score,
)
from .shapes import (
    Authored,
    CatalogEntry,
    EntryRef,
    check_counts,
    check_non_blank,
    check_texts,
    naming,
)

#: What stands for the answer to a blank in the words of a template.
_ANSWER: Final = re.compile(r"\{([a-z]+)\}")


@dataclass(frozen=True, slots=True, kw_only=True)
class TemplateBlank(Authored):
    """Something the book leaves open. `{key}` stands for its answer in an
    Ability's detail or in what fills a Virtue's or Flaw's blank."""

    key: str
    #: What it is asked for by.
    label: str
    example: str

    def __post_init__(self) -> None:
        for name in ("key", "label", "example"):
            with naming(name):
                check_non_blank(getattr(self, name), name)
        check_texts(self, "label", "example")
        if not _ANSWER.fullmatch(f"{{{self.key}}}"):
            with naming("key"):
                raise ValueError("one lower-case word")


@dataclass(frozen=True, slots=True, kw_only=True)
class TemplateAbility(Authored):
    """An Ability at its printed score, without what a Puissant Virtue adds."""

    id: str
    score: int
    specialty: str
    detail: str = ""
    #: The experience printed beyond the score.
    xp: int = 0

    def __post_init__(self) -> None:
        check_catalog_id(self.id, "Ability id")
        check_counts(self, "score", least=1)
        check_counts(self, "xp")
        check_texts(self, "specialty", "detail")


@dataclass(frozen=True, slots=True, kw_only=True)
class TemplateArt(Authored):
    """An Art at its printed score, without what a Puissant Virtue adds."""

    art: Art
    score: int
    #: The experience printed beyond the score.
    xp: int = 0
    #: What was spent on it, where the book says so because other Arts share
    #: theirs with it (DE p. 77).
    spent: int | None = None

    def __post_init__(self) -> None:
        check_counts(self, "score", "spent", least=1)
        check_counts(self, "xp")


@dataclass(frozen=True, slots=True, kw_only=True)
class TemplateTrait(Authored):
    name: str
    score: int

    def __post_init__(self) -> None:
        with naming("name"):
            check_non_blank(self.name, "name")
        check_texts(self, "name")
        with naming("score"):
            check_trait_score(self.score)


@dataclass(frozen=True, slots=True, kw_only=True)
class TemplateGear(Authored):
    """A piece of printed gear: a weapon, shield or armor by its entry, or
    anything else by name, which weighs nothing worth counting."""

    entry: str | None = None
    name: str = ""
    description: str = ""
    place: GearPlace = "carried"
    coverage: ArmorCoverage | None = None

    def __post_init__(self) -> None:
        check_texts(self, "name", "description")
        self.piece()

    def piece(self) -> GearItem:
        """What a character made from the template has, with no id yet."""
        return GearItem(
            entry=self.entry,
            name=self.name,
            description=self.description,
            place=self.place,
            coverage=self.coverage,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class TemplatePick(Authored):
    """What answers one of the House's choices: the printed entries with an
    asterisk."""

    choice: str
    entry: EntryRef


@dataclass(frozen=True, slots=True, kw_only=True)
class CharacterTemplate(CatalogEntry):
    """One of the book's templates, as printed."""

    type: CharacterType
    age: int
    #: The age apprenticeship began at. None for anyone never apprenticed.
    apprenticed_at: int | None = None
    house: str | None = None
    house_picks: tuple[TemplatePick, ...] = ()
    #: Each as printed, in the order of `CHARACTERISTICS`.
    characteristics: tuple[int, ...]
    #: All but those the type or the House gives outright.
    virtues_and_flaws: tuple[EntryRef, ...]
    abilities: tuple[TemplateAbility, ...]
    arts: tuple[TemplateArt, ...] = ()
    spells: tuple[str, ...] = ()
    #: Which of the spells its printed scores count as within its Magical Focus.
    within_focus: tuple[str, ...] = ()
    traits: tuple[TemplateTrait, ...]
    #: All but the ways to fight unarmed that the page lists with it.
    gear: tuple[TemplateGear, ...]
    #: The gear as the page words it, for Private Notes.
    gear_note: str
    #: The page's notes on changing the template, shortened.
    advice: str
    asks: tuple[TemplateBlank, ...] = ()

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        check_counts(self, "age", "apprenticed_at", least=1)
        if self.apprenticed_at is not None and self.apprenticed_at > self.age:
            with naming("apprenticed_at"):
                raise ValueError("no later than their age")
        for name in ("gear_note", "advice"):
            with naming(name):
                check_non_blank(getattr(self, name), name)
        check_texts(self, "gear_note", "advice")
        with naming("gear"):
            check_gear([each.piece() for each in self.gear])
        with naming("characteristics"):
            if len(self.characteristics) != len(CHARACTERISTICS):
                raise ValueError("one score for each Characteristic")
        for name, named in (
            ("abilities", [AbilityKey(a.id, a.detail) for a in self.abilities]),
            ("arts", [a.art for a in self.arts]),
            ("spells", self.spells),
            ("within_focus", self.within_focus),
            ("traits", [NonBlankText(a.name) for a in self.traits]),
            ("asks", [a.key for a in self.asks]),
        ):
            with naming(name):
                if len(set(named)) != len(named):
                    raise ValueError("names one twice")
        with naming("within_focus"):
            if not set(self.within_focus) <= set(self.spells):
                raise ValueError("names only its spells")
        with naming("asks"):
            used = {key for words in self._words() for key in _ANSWER.findall(words)}
            if used != {ask.key for ask in self.asks}:
                raise ValueError("asks for just what its words leave blank")
            if any(set("{}") & set(_ANSWER.sub("", words)) for words in self._words()):
                raise ValueError("a blank is one lower-case word in braces")

    def _words(self) -> Iterator[str]:
        """All its words that an answer may stand in."""
        yield from (ability.detail for ability in self.abilities)
        picked = (pick.entry for pick in self.house_picks)
        for ref in (*picked, *self.virtues_and_flaws):
            for chosen in ref.choices:
                yield from (chosen.value, chosen.detail)

    @property
    def best_arts(self) -> tuple[TemplateArt, ...]:
        """Its Arts, the highest first and then in the book's order."""
        return tuple(sorted(self.arts, key=lambda a: (-a.score, ARTS.index(a.art))))


def with_answers(words: str, answers: Mapping[str, str]) -> str:
    """`words` with each blank's answer in its place. An answer's own braces
    are left as they are."""
    return _ANSWER.sub(lambda found: answers[found[1]], words)
