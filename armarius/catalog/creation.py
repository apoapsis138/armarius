"""The stages of creation, and what an entry changes in how a character is
made."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from ..records import Art, CharacterType, NonBlankText, Purchase, check_catalog_id
from .abilities import Ability, ScoreOf, check_abilities, is_among
from .effects import Answer
from .shapes import (
    Authored,
    BadField,
    CatalogEntry,
    Citation,
    EntryRef,
    check_counts,
    check_non_blank,
    check_texts,
)
from .vocabulary import ABILITY_TYPES, AbilityType


@dataclass(frozen=True, slots=True, kw_only=True)
class MustSpend(Authored):
    """Experience that whoever holds the entry must spend on certain Abilities
    from what anyone is made with. It opens them for that much and no more. None
    may be a Supernatural Ability: an `opens` with a `most_score` is for those."""

    xp: int
    #: The Abilities it may go into, each of the one kind it says if it says one.
    abilities: tuple[EntryRef, ...]

    def __post_init__(self) -> None:
        check_counts(self, "xp", least=1)
        if not self.abilities:
            raise ValueError("it needs an Ability to be spent on")
        check_abilities(self.abilities)


@dataclass(frozen=True, slots=True, kw_only=True)
class AlsoSpentOn(Authored):
    """What else a choice lets the experience an entry gives be spent on."""

    #: The blank whose every answer is such an Ability.
    chosen: str = ""
    #: Or the answer that adds these `abilities`.
    if_chosen: Answer | None = None
    abilities: tuple[EntryRef, ...] = ()

    def __post_init__(self) -> None:
        if bool(self.chosen) == bool(self.if_chosen):
            raise ValueError("it is of a blank or of one answer, and not both")
        if bool(self.if_chosen) != bool(self.abilities):
            raise BadField(
                "one answer adds Abilities, and nothing else does", "abilities"
            )
        check_abilities(self.abilities)


@dataclass(frozen=True, slots=True, kw_only=True)
class CreationXp(Authored):
    """The experience a Virtue or Flaw gives its holder to spend as they are
    made, over what the years of their life give (DE pp. 71-116)."""

    #: Points whatever they have done, and more for each of up to so many years.
    xp: int = 0
    yearly_xp: int = 0
    years: int = 0
    #: The blank that says how many of those years there were: a list whose ids
    #: are the numbers from 0 to all of them. Empty if there were always as many.
    years_chosen: str = ""
    #: What it may be spent on: the Abilities named, each of the one kind it
    #: says if it says one, and any of these types or `AbilityGroup`s.
    abilities: tuple[EntryRef, ...] = ()
    ability_types: tuple[AbilityType, ...] = ()
    ability_groups: tuple[str, ...] = ()
    #: What else it may be spent on, by what was chosen for the entry.
    also: tuple[AlsoSpentOn, ...] = ()

    def __post_init__(self) -> None:
        check_counts(self, "xp", "yearly_xp", "years")
        if bool(self.yearly_xp) != bool(self.years):
            raise ValueError("yearly_xp and years go together")
        if self.years_chosen and not self.years:
            raise BadField("it gives nothing for a year", "years_chosen")
        if not self.most:
            raise ValueError("it needs xp or yearly_xp")
        if not (self.abilities or self.ability_types or self.ability_groups):
            raise ValueError("it needs an Ability, a type or a group to be spent on")
        check_abilities(self.abilities)
        for name, named in (
            ("ability_types", self.ability_types),
            ("ability_groups", self.ability_groups),
        ):
            if len(set(named)) != len(named):
                raise BadField("each is named once", name)

    @property
    def most(self) -> int:
        """All it can give."""
        return self.xp + self.yearly_xp * self.years


@dataclass(frozen=True, slots=True, kw_only=True)
class CreationChange(Authored):
    """What each change an entry makes to a rule of creation says it is of."""

    #: The blank whose answer is what it is of, or the ids of the
    #: `AbilityGroup`s it is of every Ability of.
    chosen: str = ""
    ability_groups: tuple[str, ...] = ()
    #: The creation stage that what it changes is left as it was for.
    apart_from: str | None = None

    def __post_init__(self) -> None:
        if self.chosen and self.ability_groups:
            raise ValueError("it is of a blank or of some groups, and not both")
        if len(set(self.ability_groups)) != len(self.ability_groups):
            raise BadField("each is named once", "ability_groups")
        for group in self.ability_groups:
            check_catalog_id(group, "ability_groups")
        if self.apart_from is not None:
            check_catalog_id(self.apart_from, "apart_from")

    @property
    def names_some(self) -> bool:
        """Whether it is of some alone, and not of every Ability."""
        return bool(self.chosen or self.ability_groups)


@dataclass(frozen=True, slots=True, kw_only=True)
class XpIncrease(CreationChange):
    """A part as much again that experience counts for once spent as its holder
    is made: a half for an Affinity (DE p. 69) and a quarter for a Linguist (p.
    91). It is taken of all that was spent on one Art or Ability, less what came
    from the stage it is `apart_from`, and rounded up."""

    numerator: int
    denominator: int

    def __post_init__(self) -> None:
        CreationChange.__post_init__(self)
        check_counts(self, "numerator", "denominator", least=1)
        if not self.names_some:
            raise ValueError("it needs a blank or some groups to be of")

    @property
    def part(self) -> Fraction:
        return Fraction(self.numerator, self.denominator)


@dataclass(frozen=True, slots=True, kw_only=True)
class SharedXp(Authored):
    """Arts that share what is spent on them as their holder is made: a part of
    what was spent on each, rounded up, counts for every other as well (DE p.
    77)."""

    arts: tuple[Art, ...]
    numerator: int
    denominator: int

    def __post_init__(self) -> None:
        check_counts(self, "numerator", "denominator", least=1)
        if len(self.arts) < 2:
            raise BadField("it needs two Arts or more", "arts")
        if len(set(self.arts)) != len(self.arts):
            raise BadField("each is named once", "arts")

    @property
    def part(self) -> Fraction:
        return Fraction(self.numerator, self.denominator)


@dataclass(frozen=True, slots=True, kw_only=True)
class AbilityCap(CreationChange):
    """One change to the highest score an Ability may start with (DE p. 48). An
    Ability they put any experience of the stage it is `apart_from` in is left
    as it was."""

    #: The score the book prints. For some Abilities, it takes the place of what
    #: their age allows; for every one, none may start above it.
    most: int | None = None
    #: Which way half of what their age allows is rounded.
    halved: Literal["up", "down"] | None = None
    #: Whether their age limits it no more.
    lifted: bool = False

    def __post_init__(self) -> None:
        CreationChange.__post_init__(self)
        if self.most is not None:
            check_counts(self, "most", least=1)
        if [self.most is not None, bool(self.halved), self.lifted].count(True) != 1:
            raise ValueError("it gives a most, halves the limit or lifts it")
        if self.apart_from and not self.names_some:
            raise BadField("only what is of some Abilities has one", "apart_from")


@dataclass(frozen=True, slots=True, kw_only=True)
class CreationRules(Authored):
    """What an entry changes of the rules its holder is made by."""

    xp_increases: tuple[XpIncrease, ...] = ()
    shared_xp: tuple[SharedXp, ...] = ()
    ability_caps: tuple[AbilityCap, ...] = ()
    #: Whether it halves the experience each stage gives, rounded down.
    halves_xp: bool = False

    def __post_init__(self) -> None:
        said = [(cap.chosen, cap.ability_groups) for cap in self.ability_caps]
        if len(set(said)) != len(said):
            raise BadField("two are of the same Abilities", "ability_caps")

    @property
    def changes(self) -> tuple[tuple[str, int, CreationChange], ...]:
        """Each change that names what it is of, with the field it is in and
        its place there."""
        return tuple(
            (name, index, change)
            for name, changes in (
                ("xp_increases", self.xp_increases),
                ("ability_caps", self.ability_caps),
            )
            for index, change in enumerate(changes)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class StageAdvice(Authored):
    """What the book advises on a creation stage's Abilities and doesn't ask
    for, with its own page."""

    citation: Citation
    recommended: tuple[ScoreOf, ...] = ()
    #: The most that all but a few buy with the stage's experience.
    seldom_above: tuple[ScoreOf, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class KnownAdvice(Authored):
    """Advice raised on a shared creation stage when a holder of this entry
    knows `ability` (DE p. 119)."""

    ability: str
    words: str

    def __post_init__(self) -> None:
        check_catalog_id(self.ability, "ability")
        check_non_blank(self.words, "words")


@dataclass(frozen=True, slots=True, kw_only=True)
class LabWork(Authored):
    """What a season of lab work takes from a year's points, and the vis a
    year of it may use, with its own page."""

    citation: Citation
    season_points: int
    #: Pawns for each point of the stage's `lab_ability`.
    vis_per_score: int

    def __post_init__(self) -> None:
        check_counts(self, "season_points", "vis_per_score", least=1)


@dataclass(frozen=True, slots=True, kw_only=True)
class CreationStage(CatalogEntry):
    """A part of a character's life before play and the points it gives them
    (DE pp. 48-51), which is one creation budget, or one for each year of it.
    A point is one experience point, or one level of a spell."""

    #: The character types it is for; empty for any. A Virtue or Flaw that
    #: `opens` the stage lets its holder in as well.
    character_types: tuple[CharacterType, ...] = ()
    #: Whether only what they hold opens it, whatever type they are.
    only_if_opened: bool = False
    #: Its name over a narrow column; empty for its whole name.
    short: str = ""
    buys: tuple[Purchase, ...] = ("abilities",)
    #: Points whatever their age, and more for each year past `after_age`.
    xp: int = 0
    yearly_xp: int = 0
    after_age: int = 0
    #: How many years it takes, if it always takes as many.
    years: int = 0
    #: The stage that ends this one's years once it begins, for whoever it is
    #: open to.
    until: str | None = None
    #: The stage this one's years come after. Each of them is then a budget of
    #: its own, and a spend says which year it is from.
    follows: str | None = None
    #: The stage whose years stop for this one's and go on after them, for
    #: whoever this one is open to.
    interrupts: str | None = None
    #: The multi-year stage during which this stage's points are earned, so a
    #: prorated share of that stage prorates this one by the same years.
    during: str | None = None
    lab_work: LabWork | None = None
    #: Ids of the only Abilities it may be spent on; empty for any.
    abilities: tuple[str, ...] = ()
    ability_types: tuple[AbilityType, ...] = ABILITY_TYPES
    #: Whether all of it goes into one Ability.
    one_ability: bool = False
    #: A stage whose Abilities this one can't be spent on.
    apart_from: str | None = None
    #: What can't fill the blank in the name of an Ability it buys, in any
    #: case, as Latin is nobody's native language (DE p. 164).
    refused_details: tuple[str, ...] = ()
    #: The id of the Ability a magus works magic by, which the limit on the
    #: level of a spell the stage buys counts, and the specialty in it that
    #: adds 1 (DE p. 50).
    lab_ability: str | None = None
    lab_specialty: str = ""
    #: The Abilities whoever goes through the stage must have.
    minimums: tuple[ScoreOf, ...] = ()
    advice: StageAdvice | None = None

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        check_texts(self, "short")
        check_counts(self, "xp", "yearly_xp", "after_age", "years")
        if not self.xp and not self.yearly_xp:
            raise ValueError("a creation stage needs xp or yearly_xp")
        if not self.buys:
            raise ValueError("a creation stage needs something to buy")
        if len(set(self.buys)) < len(self.buys):
            raise ValueError("a creation stage buys each thing once")
        for ability in self.abilities:
            check_catalog_id(ability, "Ability id")
        if self.lab_ability is not None:
            check_catalog_id(self.lab_ability, "Ability id")
        elif self.lab_specialty:
            raise ValueError("a specialty needs its Ability")
        elif "spells" in self.buys:
            raise ValueError("a stage that buys spells needs the Ability they count")
        if not self.ability_types:
            raise ValueError("a creation stage needs an Ability type")
        if self.only_if_opened and self.character_types:
            raise ValueError("a stage only an entry opens is for no type")
        for other in (
            self.apart_from,
            self.until,
            self.follows,
            self.interrupts,
            self.during,
        ):
            if other is not None:
                check_catalog_id(other, "stage id")
                if other == self.id:
                    raise ValueError("a creation stage can't name itself")
        others = (
            self.xp or self.after_age or self.until or self.interrupts or self.during
        )
        if self.follows and others:
            raise ValueError("a stage that follows another gives only yearly_xp")
        if self.during and self.years:
            raise ValueError("a stage earned during another takes no years of its own")
        if self.during and self.yearly_xp:
            raise ValueError("a stage earned during another gives no yearly_xp")
        if self.interrupts and not self.years:
            raise ValueError("a stage that interrupts another takes some years")
        if self.lab_work and not (self.follows and self.lab_ability):
            raise ValueError("lab work needs a stage to follow and an Ability")
        for detail in self.refused_details:
            check_non_blank(detail, "refused detail")

    @property
    def unit(self) -> str:
        """What one of its points is."""
        if self.buys == ("spells",):
            return "spell level"
        return "point" if "spells" in self.buys else "experience point"

    def refuses(self, detail: str) -> bool:
        if not detail.strip():
            return False
        return NonBlankText(detail) in {
            NonBlankText(each) for each in self.refused_details
        }

    def lists(self, ability: Ability, detail: str) -> bool:
        """Whether that kind of the Ability is among those it may be spent on,
        as every one is of a stage that names none."""
        return not self.abilities or ability.id in self.abilities


@dataclass(frozen=True, slots=True, kw_only=True)
class GivenStage(CreationStage):
    """What a Virtue or Flaw gives its holders to spend, as a stage that only
    they have. Its id is the entry's, and no author writes one."""

    gives: CreationXp
    #: The id of every Ability in the groups it may be spent on.
    grouped: frozenset[str] = frozenset()

    def lists(self, ability: Ability, detail: str) -> bool:
        return (
            ability.type in self.gives.ability_types
            or ability.id in self.grouped
            or is_among(self.gives.abilities, ability.id, detail)
        )

    def kinds(self, ability: Ability) -> set[str]:
        """Each kind of the Ability it names."""
        return {
            ref.detail
            for ref in self.gives.abilities
            if ref.id == ability.id and ref.detail
        }
