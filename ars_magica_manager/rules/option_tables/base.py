"""Shared schema and headings for the per-family optional rule tables."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, get_args

#: Where the core book suggests house rules: the two options citing it are
#: house rules it offers as examples, not rules of the game.
SOURCE = (
    "Ars Magica Definitive Edition, Chapter Sixteen: Sagas, Rules Questions "
    "(house rules), p. 524"
)

#: How an entry stands to the Definitive Edition's rule on its subject.
Kind = Literal["adds", "extends", "replaces"]
KINDS: tuple[Kind, ...] = get_args(Kind)

Family = Literal[
    "Dice and shared rules",
    "Body, aging and Warping",
    "Creation and advancement",
    "Casting, certamen and auras",
    "Lab and enchanted items",
    "Learning and books",
    "Combat and war",
    "Covenant and vis",
    "Hedge traditions and Mysteries",
    "Tribunal and law",
    "Beings and realms",
    "Faith and Church",
    "Society, trade and land",
    "Travel, places and projects",
]
FAMILIES: tuple[Family, ...] = get_args(Family)


@dataclass(frozen=True)
class Subject:
    """What a rule settles, which code asks the list about."""

    description: str
    #: Where the Definitive Edition settles it ("" where it is silent).
    de: str


def de(where: str) -> str:
    return f"Ars Magica Definitive Edition, {where}"


#: The headings of Saga Settings' optional rules, in order.
DICE = "Dice and Combat"
MAGI = "Magi and Characters"
REALMS = "Realms and Auras"
LIBRARY = "Books and the Library"
COVENANTS = "Covenants and Charters"
GROUPS = (DICE, MAGI, REALMS, LIBRARY, COVENANTS)


@dataclass(frozen=True)
class RuleOption:
    key: str
    label: str
    #: What it does in a few words, for its card on Saga Settings.
    brief: str
    #: The heading it comes under on Saga Settings.
    group: str
    #: What turning it on does, in full.
    effect: str
    #: The rule it changes, as cited in the rules reference.
    source: str
    chapter: str
    #: Its printed pages in that book ("45-62").
    pages: str
    family: Family
    kind: Kind
    subject: str
    #: The sourcebook it comes from ("" for the core book): offered, and
    #: on, only while the saga has that book in play.
    book: str = ""
    #: Whether it's on in a saga that hasn't chosen: a house rule of the
    #: app's own that most troupes want starts on.
    default: bool = False
    system: str = ""
    needed_by: tuple[str, ...] = ()
    #: The app's own reading where its book doesn't say.
    own_reading: bool = False
    #: The entries it can't run without, where its book says so: while one
    #: of them is held by a clash, this one is held with it.
    needs: tuple[str, ...] = ()
    #: A rule its book calls an Optional Rule: switched on its book's sheet
    #: but off until the troupe picks it.
    optional: bool = False

    def __post_init__(self) -> None:
        if not self.system:
            object.__setattr__(self, "system", self.key)

    @property
    def starts_on(self) -> bool:
        """Whether it's on in a saga that hasn't chosen: its default, or
        any book's own rule (on_sheet) but its Optional Rules."""
        return self.default or (self.on_sheet and not self.optional)

    @property
    def on_sheet(self) -> bool:
        """Whether it is switched on its book's sheet: a supplement's own
        rule, which starts on the first time its book goes In play. The
        app's own readings stay in Saga Settings, off until picked."""
        return bool(self.book) and not self.own_reading

    @property
    def replaces(self) -> bool:
        """Whether it settles its subject in place of the Definitive
        Edition's rule, one per subject; the others apply beside it."""
        return self.kind == "replaces"
