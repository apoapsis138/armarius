"""Abilities, their types and their groups, and how a shape names some of them."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass

from ..records import (
    MAX_CHOICE_LENGTH,
    RULED_QUALITY,
    AbilityKey,
    CharacterType,
    NonBlankText,
    SupernaturalRealm,
    WoundCause,
    check_catalog_id,
    check_int,
)
from .shapes import (
    BadField,
    CatalogEntry,
    EntryRef,
    NotApplied,
    check_counts,
    check_texts,
    check_trimmed,
    naming,
)
from .vocabulary import AbilityType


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
    #: Whether nobody ever rolls it (DE p. 87).
    never_rolled: bool = False
    #: Whether one who can use it is protected from The Gift of others (DE p. 169).
    protects_from_the_gift: bool = False
    #: Whether it is what a magus learns in a season nobody planned for them.
    magus_default: bool = False
    #: Whether it is what teaching a class uses (DE p. 378).
    is_teaching: bool = False
    #: Whether a score in it lets them read and write (DE p. 378).
    is_literacy: bool = False
    #: The realm it is the Lore of, if it is a Realm Lore (DE p. 381).
    lore_of: SupernaturalRealm | None = None
    #: What fills its blank in the one a book is copied with, such as the "Scribe"
    #: of a Profession (DE p. 380); empty if copying uses none of it.
    copying_detail: str = ""
    #: Whether working at it is labor, which wounds stop (DE p. 405).
    is_craft: bool = False
    #: The Source Qualities a storyguide may give its Practice beside the usual one
    #: (DE p. 377).
    practice_qualities: tuple[int, ...] = ()
    #: Whether Worship teaches it, and what fills its blank then, such as the
    #: "Church" of an Organization Lore (DE p. 378).
    is_worship: bool = False
    worship_detail: str = ""
    #: Whether using a Supernatural one may take getting through Magic
    #: Resistance, and whether being given such a one opens this to its holder
    #: (DE p. 158).
    may_penetrate: bool = False
    opened_by_penetrating: bool = False
    #: What causes the wounds it is used to help others recover from (DE pp.
    #: 405-406).
    tends: tuple[WoundCause, ...] = ()
    #: The book's whole description, word for word, as Markdown.
    text: str = ""
    #: A short version of a long `text`, in the app's words, to show first.
    summary: str = ""
    #: What the text says that nothing here applies.
    not_applied: tuple[NotApplied, ...] = ()

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        with naming("specialties"):
            validate_specialties(self.specialties)
        with naming("tends"):
            if len({*self.tends}) != len(self.tends):
                raise ValueError("must not name one cause twice")
        with naming("practice_qualities"):
            least, most = RULED_QUALITY["practice"]
            for quality in self.practice_qualities:
                if not least <= check_int(quality, "a Source Quality") <= most:
                    raise ValueError(f"a Source Quality is from {least} to {most}")
            if len({*self.practice_qualities}) != len(self.practice_qualities):
                raise ValueError("must not name one twice")
        with naming("worship_detail"):
            check_trimmed(self.worship_detail, "worship_detail")
            if len(self.worship_detail) > MAX_CHOICE_LENGTH:
                raise ValueError(f"at most {MAX_CHOICE_LENGTH} characters")
        if self.worship_detail and not self.is_worship:
            raise ValueError("only what Worship teaches has a worship_detail")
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
class ScoreOf(EntryRef):
    """A score in an Ability, named by its catalog id."""

    score: int

    def __post_init__(self) -> None:
        EntryRef.__post_init__(self)
        if self.choices:
            raise BadField("an Ability has a detail and no choices", "choices")
        check_int(self.score, "score", minimum=1)
