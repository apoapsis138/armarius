"""Houses, kinds of Mythic Companion, cultures, Characteristics and spells."""

from __future__ import annotations

from dataclasses import dataclass, field, fields, replace

from ..records import (
    CHARACTERISTICS,
    TECHNIQUES,
    Art,
    Form,
    Technique,
    check_catalog_id,
)
from .abilities import ScoreOf
from .grants import Grants, check_chosen
from .shapes import (
    LONG_TEXT,
    Authored,
    CatalogEntry,
    Citation,
    check_bool,
    check_counts,
    check_non_blank,
    check_texts,
    naming,
)
from .vocabulary import ArtKind, LeaderTitle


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
    #: The page where the House's book description starts, when it differs from
    #: `citation.page` (where its creation grants are printed).
    text_page: int | None = None
    #: The book's whole description, word for word, as Markdown.
    text: str = ""
    #: A short version of a long `text`, in the app's words, to show first.
    summary: str = ""

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        check_chosen(self, "grants")
        check_texts(self, "leader", "domus_magna", "tribunal", "text", "summary")
        check_counts(self, "text_page", least=1)
        if bool(self.leader) != bool(self.leader_title):
            with naming("leader" if self.leader_title else "leader_title"):
                raise ValueError("leader and leader_title must be given together")
        if self.tribunal and not self.domus_magna:
            with naming("tribunal"):
                raise ValueError("tribunal requires domus_magna")
        with naming("summary"):
            if len(self.summary) > LONG_TEXT:
                raise ValueError(f"at most {LONG_TEXT} characters")
            if len(self.text) > LONG_TEXT and not self.summary:
                raise ValueError(f"a text over {LONG_TEXT} characters needs one")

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
        with naming("summary"):
            if len(self.summary) > LONG_TEXT:
                raise ValueError(f"at most {LONG_TEXT} characters")
            if len(self.text) > LONG_TEXT and not self.summary:
                raise ValueError(f"a text over {LONG_TEXT} characters needs one")
