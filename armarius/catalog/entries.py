"""Houses, kinds of Mythic Companion, cultures, Characteristics and spells."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, fields, replace
from typing import Final

from ..records import (
    CHARACTERISTICS,
    TECHNIQUES,
    Art,
    Form,
    Technique,
    check_catalog_id,
)
from .abilities import ScoreOf
from .grants import Grants, OpenSlot, check_chosen
from .shapes import (
    LONG_TEXT,
    Authored,
    CatalogEntry,
    Citation,
    EntryRef,
    check_bool,
    check_counts,
    check_non_blank,
    check_texts,
    naming,
)
from .vocabulary import HOUSE_SLOT_KEYS, ArtKind, HouseSlotKey, LeaderTitle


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
            check_non_blank(self.condition, "condition")


def _check_summary(text: str, summary: str) -> None:
    with naming("summary"):
        if len(summary) > LONG_TEXT:
            raise ValueError(f"at most {LONG_TEXT} characters")
        if len(text) > LONG_TEXT and not summary:
            raise ValueError(f"a text over {LONG_TEXT} characters needs one")
        if len(text) <= LONG_TEXT and summary:
            raise ValueError(f"summary given for text within {LONG_TEXT} characters")


#: The exact three open slots a House declaring `has_traditions` must offer,
#: shared with the loader check for `MagicalTradition.house_gifts`.
TRADITION_HOUSE_SLOTS: Final[Mapping[HouseSlotKey, OpenSlot]] = {
    "minor_virtue": OpenSlot(
        key="minor_virtue",
        name="Minor Hermetic Virtue",
        kind="virtue",
        size="minor",
        category="hermetic",
    ),
    "major_virtue": OpenSlot(
        key="major_virtue",
        name="Major non-Hermetic Virtue",
        kind="virtue",
        size="major",
        outside_category="hermetic",
    ),
    "major_flaw": OpenSlot(
        key="major_flaw",
        name="Major Hermetic Flaw",
        kind="flaw",
        size="major",
        category="hermetic",
    ),
}


def _slot_matches(actual: OpenSlot, expected: OpenSlot) -> bool:
    return (
        actual.kind == expected.kind
        and actual.size == expected.size
        and actual.category == expected.category
        and actual.outside_category == expected.outside_category
        and actual.or_minors == expected.or_minors
        and actual.entry == expected.entry
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class House(CatalogEntry):
    """A Hermetic House (DE pp. 13-17, 45-46). Its `name` leaves out "House"."""

    grants: Grants = field(default_factory=Grants)
    warping: PendingWarping | None = None
    #: How the House titles its head and who holds the post in 1220 (DE pp. 13-17).
    leader_title: LeaderTitle = ""
    leader: str = ""
    #: The House's domus magna and the Tribunal it sits in (DE pp. 13-17).
    domus_magna: str = ""
    tribunal: str = ""
    #: Whether members of this House may choose a magical tradition whose three
    #: House entries fill its open slots (House Ex Miscellanea, DE pp. 46, 243).
    has_traditions: bool = False
    #: The page where the House's book description starts, when it differs from
    #: `citation.page` (where its creation grants are printed).
    text_page: int | None = None
    #: The book's whole description, word for word, as Markdown.
    text: str = ""
    #: A short version of a long `text` (for the twelve Houses, their opening
    #: paragraphs) to show first.
    summary: str = ""

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        check_chosen(self, "grants")
        check_texts(self, "leader", "domus_magna", "tribunal", "text", "summary")
        check_counts(self, "text_page", least=1)
        with naming("has_traditions"):
            check_bool(self.has_traditions, "has_traditions")
            if self.has_traditions:
                slots = {slot.key: slot for slot in self.grants.slots}
                if (
                    len(self.grants.choices) != len(TRADITION_HOUSE_SLOTS)
                    or set(slots) != set(TRADITION_HOUSE_SLOTS)
                    or any(
                        not _slot_matches(slots[key], expected)
                        for key, expected in TRADITION_HOUSE_SLOTS.items()
                    )
                ):
                    raise ValueError(
                        "a House with traditions must declare exactly the three "
                        "Ex Miscellanea slots"
                    )
        if bool(self.leader) != bool(self.leader_title):
            with naming("leader" if self.leader_title else "leader_title"):
                raise ValueError("leader and leader_title must be given together")
        if self.tribunal and not self.domus_magna:
            with naming("tribunal"):
                raise ValueError("tribunal requires domus_magna")
        _check_summary(self.text, self.summary)

    @property
    def text_citation(self) -> Citation:
        """Where the House's description is printed, or its own citation if none
        is said."""
        if self.text_page is None:
            return self.citation
        return replace(self.citation, page=self.text_page)

    @property
    def domus_magna_in_full(self) -> str:
        """Its domus magna, with its Tribunal when one is named."""
        if self.domus_magna and self.tribunal:
            return f"{self.domus_magna}, {self.tribunal}"
        return self.domus_magna


@dataclass(frozen=True, slots=True, kw_only=True)
class TraditionGift(Authored):
    """One of a magical tradition's three free House entries (DE pp. 243-245)."""

    slot: HouseSlotKey
    entry: EntryRef
    #: If non-empty, another Virtue or Flaw of the same kind, size and category
    #: may take its place, in words for the troupe to judge (DE p. 245).
    or_similar: str = ""

    def __post_init__(self) -> None:
        check_texts(self, "or_similar")


@dataclass(frozen=True, slots=True, kw_only=True)
class MagicalTradition(CatalogEntry):
    """A magical tradition a character may belong to (DE pp. 203, 243-246)."""

    #: The tradition's description, as Markdown; a short summary when over 750 chars.
    text: str = ""
    summary: str = ""
    founder: str = ""
    history: str = ""
    #: Optional descriptive words that no rule reads.
    year_founded: str = ""
    culture: str = ""
    favored_tribunals: str = ""
    #: The three free House entries for members with House Ex Miscellanea's
    #: benefits; empty for a tradition with no House package.
    house_gifts: tuple[TraditionGift, ...] = ()
    #: Entries that a House Ex Miscellanea member of this tradition must also
    #: hold, counted at their normal cost (DE p. 243).
    required: Grants = field(default_factory=Grants)
    #: Optional Virtues and Flaws offered as normal paid choices on joining.
    suggested: tuple[EntryRef, ...] = ()

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        check_chosen(self, "required")
        check_texts(
            self,
            "text",
            "summary",
            "founder",
            "history",
            "year_founded",
            "culture",
            "favored_tribunals",
        )
        _check_summary(self.text, self.summary)
        if self.house_gifts:
            with naming("house_gifts"):
                slots = [gift.slot for gift in self.house_gifts]
                if len(slots) != len(HOUSE_SLOT_KEYS) or set(slots) != set(
                    HOUSE_SLOT_KEYS
                ):
                    raise ValueError(
                        "house_gifts must fill all three House slots or none"
                    )
                if len({gift.entry for gift in self.house_gifts}) != len(
                    self.house_gifts
                ):
                    raise ValueError("house_gifts must not repeat an entry")
        if len(set(self.suggested)) != len(self.suggested):
            with naming("suggested"):
                raise ValueError("suggested must not repeat an entry")
        # House gifts and required outright entries must not duplicate one another.
        Grants(
            entries=(
                *(gift.entry for gift in self.house_gifts),
                *self.required.entries,
            )
        )
        if any(choice.key in HOUSE_SLOT_KEYS for choice in self.required.choices):
            with naming("required"):
                raise ValueError("required choice keys must not reuse a House slot key")

    def house_gift(self, slot: HouseSlotKey) -> TraditionGift | None:
        """The House entry answering `slot`, if the tradition declares one."""
        return next((gift for gift in self.house_gifts if gift.slot == slot), None)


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
    required: Grants = field(default_factory=Grants)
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
            check_non_blank(self.description, "description")


def art_kind(art: Art) -> ArtKind:
    """Whether `art` is a Technique or a Form (DE p. 206)."""
    return "technique" if art in TECHNIQUES else "form"


@dataclass(frozen=True, slots=True, kw_only=True)
class ArtEntry(CatalogEntry):
    """One of the fifteen Hermetic Arts (DE pp. 206-209). Resolved by `art`,
    never by entry id."""

    art: Art
    type: ArtKind
    abbreviation: str
    meaning: str
    pronunciation: str
    text: str
    summary: str = ""

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        expected_name = self.art.capitalize()
        if self.name != expected_name:
            with naming("name"):
                raise ValueError(f"name must be {expected_name!r} for {self.art}")
        expected_type = art_kind(self.art)
        if self.type != expected_type:
            with naming("type"):
                raise ValueError(f"{self.art} is a {expected_type}, not a {self.type}")
        expected_abbr = expected_name[:2]
        if self.abbreviation != expected_abbr:
            with naming("abbreviation"):
                raise ValueError(
                    f"abbreviation must be {expected_abbr!r} for {self.art}"
                )
        for field_name in ("meaning", "pronunciation", "text"):
            with naming(field_name):
                check_non_blank(getattr(self, field_name), field_name)
        check_texts(
            self,
            "meaning",
            "pronunciation",
            "text",
            "summary",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Spell(CatalogEntry):
    """An authored spell, with the facts printed at its head (DE pp.
    313-314)."""

    technique: Technique
    form: Form
    requisites: tuple[Art, ...] = ()
    level: int
    #: Each by its full name, `Concentration` for Conc. A book may print one of
    #: its own, so any words are taken.
    range: str
    duration: str
    target: str
    ritual: bool = False
    #: The book's whole description and design line, word for word, as Markdown.
    text: str = ""
    #: A short version of a long `text`, in the app's words, to show first.
    summary: str = ""

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        check_counts(self, "level", least=1)
        with naming("requisites"):
            if len(set(self.requisites)) != len(self.requisites):
                raise ValueError("each is named once")
            if not {self.technique, self.form}.isdisjoint(self.requisites):
                raise ValueError("none is the spell's own Technique or Form")
        for name in ("range", "duration", "target"):
            with naming(name):
                check_non_blank(getattr(self, name), name)
        check_texts(self, "range", "duration", "target", "text", "summary")
        with naming("ritual"):
            check_bool(self.ritual, "ritual")
        _check_summary(self.text, self.summary)
