"""What an entry adds to a total, and what decides whether it does (ADR 0002)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from types import MappingProxyType
from typing import Annotated, ClassVar, Final, Literal, get_args

from ..records import (
    ARTS,
    CHARACTERISTICS,
    check_catalog_id,
    check_int,
    check_plain_id,
    choices_text,
)
from .abilities import Ability
from .asking import Answer, Holds, IsOfType
from .shapes import (
    BY_KIND,
    Authored,
    BadField,
    ByKind,
    CatalogEntry,
    check_counts,
    check_trimmed,
    naming,
)
from .vocabulary import (
    ART_TOTALS,
    MOST_BOTCH_MODIFIER,
    MOST_IN_RATIO,
    RATIO_ONLY,
    RATIO_TOTALS,
    ROLL_TOTALS,
    SCORED_TOTALS,
    STAGE_TOTALS,
    STUDY_TOTALS,
    TAUGHT_SOURCES,
    BeingKind,
    BlankKind,
    CostClass,
    ModifierAim,
    RatioChange,
    StudyRole,
    StudySource,
    TotalKind,
    Tradition,
)


def check_target(total: TotalKind, target: str | None, detail: str = "") -> None:
    """Validate `target` and `detail` for `total`, without echoing rejected
    text."""
    if total in STAGE_TOTALS:
        with naming("target"):
            check_catalog_id(target, "target")
        if detail:
            raise BadField("this total takes no detail", "detail")
        return
    spec = TARGETS.get(total)
    if spec is None:
        if target is not None:
            raise BadField("this total takes no target", "target")
        if detail:
            raise BadField("this total takes no detail", "detail")
        return
    if target is None:
        if spec.required:
            assert spec.allowed is not None
            raise BadField(
                f"target should be one of {', '.join(spec.allowed)}", "target"
            )
        if detail:
            raise BadField("detail requires a target", "detail")
        return
    if spec.allowed is not None:
        if target not in spec.allowed:
            raise BadField(
                f"target should be one of {', '.join(spec.allowed)}", "target"
            )
    else:
        with naming("target"):
            check_catalog_id(target, "target")
    if detail:
        if not spec.allows_detail:
            raise BadField("this total takes no detail", "detail")
        with naming("detail"):
            check_trimmed(detail, "detail")


def check_modifier_aim(total: TotalKind, affects: ModifierAim) -> None:
    """Require `affects` to be a valid aim supported by `total`."""
    if affects not in get_args(ModifierAim):
        raise ValueError(f"affects should be {choices_text(ModifierAim)}")
    if affects == "botch_dice" and total not in ROLL_TOTALS:
        spec = TARGETS.get(total)
        if spec is None or not spec.allows_botch_dice:
            raise ValueError("this total takes no botch_dice modifier")
    if affects == "score" and total not in SCORED_TOTALS:
        raise ValueError("this total has no score apart from it")


def check_modifier_amount(affects: ModifierAim, amount: int) -> None:
    """Require an exact integer amount, bounded when aimed at botch dice."""
    check_int(amount, "Modifier amount")
    if affects == "botch_dice" and abs(amount) > MOST_BOTCH_MODIFIER:
        raise ValueError(
            f"botch_dice amount must be from -{MOST_BOTCH_MODIFIER} "
            f"to {MOST_BOTCH_MODIFIER}"
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class HasState(Authored):
    """True while the character holds `state` (a plain id)."""

    kind: ClassVar[Literal["character_state"]] = "character_state"
    state: str

    def __post_init__(self) -> None:
        with naming("state"):
            check_plain_id(self.state, "state")


#: Circumstances that only say who the other person is, which a roll's With does.
SAID_BY_WITH: Final = frozenset(
    {
        "social_interaction",
        "social_interaction_with_faeries",
        "influencing_animals",
        "influencing_faeries",
        "influencing_magical_beings",
        "social_with_jerbiton_magi",
    }
)


@dataclass(frozen=True, slots=True, kw_only=True)
class InCircumstance(Authored):
    """True on a roll whose roller claims `circumstance` (a plain id), such as
    one that involves sight (DE p. 88, Keen Vision)."""

    kind: ClassVar[Literal["circumstance"]] = "circumstance"
    circumstance: str

    def __post_init__(self) -> None:
        with naming("circumstance"):
            check_plain_id(self.circumstance, "circumstance")
            if self.circumstance in SAID_BY_WITH:
                raise ValueError("who a roll is with is an other_person condition")


@dataclass(frozen=True, slots=True, kw_only=True)
class OtherPersonIs(Authored):
    """True on a roll made with another person, or only with a being of kind
    `is_a` (DE p. 139) or a member of `of_house` (DE p. 121)."""

    kind: ClassVar[Literal["other_person"]] = "other_person"
    is_a: BeingKind | None = None
    #: Whoever has The Gift and that training counts as well: Alluring to
    #: Magical Beings can affect Hermetic magi (DE p. 69).
    or_trained_in: Tradition | None = None
    #: Whether a Parma Magica of theirs protects them from it (DE p. 69).
    parma_protects: bool = False
    #: The id of the one House it is for, in place of an `is_a`.
    of_house: str | None = None

    def __post_init__(self) -> None:
        if self.or_trained_in and self.is_a is None:
            raise BadField("it is for anyone without an is_a", "or_trained_in")
        if self.of_house is not None:
            with naming("of_house"):
                check_catalog_id(self.of_house, "House id")
                if self.is_a:
                    raise ValueError("it is for a kind of being or a House, not both")


@dataclass(frozen=True, slots=True, kw_only=True)
class UsesGear(Authored):
    """True while they have a weapon or shield in hand, or wear armor, of any
    cost but one (DE p. 141, Primitive Equipment)."""

    kind: ClassVar[Literal["gear_in_use"]] = "gear_in_use"
    gear: Literal["weapon", "armor"]
    cost_other_than: CostClass


@dataclass(frozen=True, slots=True, kw_only=True)
class Studying(Authored):
    """True as a season's study from one of `sources` is worked out, or from any
    if it names none."""

    kind: ClassVar[Literal["studying"]] = "studying"
    sources: tuple[StudySource, ...] = ()
    role: StudyRole = "learner"
    #: Whether it is so only where the Art they study is present (DE p. 110).
    in_presence_of_art: bool = False

    def __post_init__(self) -> None:
        if self.in_presence_of_art and self.role != "learner":
            raise BadField("only the learner is in an Art's presence", "role")
        if len(set(self.sources)) != len(self.sources):
            raise BadField("each is named once", "sources")
        if self.role == "learner" and "writing" in self.sources:
            raise BadField("nobody learns from writing a book", "sources")
        if self.role == "teacher":
            if not self.sources:
                raise BadField("name what they teach or write", "sources")
            if not TAUGHT_SOURCES.issuperset(self.sources):
                raise BadField("nobody else gives one of those", "sources")


#: When a `Modifier` counts.
Condition = (
    HasState | InCircumstance | OtherPersonIs | UsesGear | IsOfType | Holds | Studying
)


@dataclass(frozen=True, slots=True, kw_only=True)
class AnyModifier(Authored):
    """What each way an entry may change a number has (ADR 0002)."""

    total: TotalKind
    when: Annotated[Condition, BY_KIND] | None = None
    #: What must have been chosen as the entry was taken; anything, if None.
    if_chosen: Answer | None = None

    def __post_init__(self) -> None:
        if (self.total in STUDY_TOTALS) != isinstance(self.when, Studying):
            raise BadField(
                "a total of study, and no other, takes a studying condition", "when"
            )
        if (
            isinstance(self.when, Studying)
            and "writing" in self.when.sources
            and self.total != "source_quality"
        ):
            raise BadField("writing a book has only a Source Quality", "when")

    @property
    def circumstance(self) -> str:
        """The circumstance a roller must claim for it, or "" for none."""
        return self.when.circumstance if isinstance(self.when, InCircumstance) else ""


@dataclass(frozen=True, slots=True, kw_only=True)
class AmountModifier(AnyModifier):
    """What each that adds an amount has."""

    #: Which of that kind it changes, such as a Characteristic or an Ability.
    target: str | None = None
    #: Which kind of a blanked entry it matches, such as a region for Area Lore.
    detail: str = ""
    #: The blank whose answer is what it changes, in place of a `target`.
    chosen: str = ""
    #: Whether it changes the total itself, the score that total is worked out
    #: from or its stress-roll botch dice.
    affects: ModifierAim = "total"
    amount: int

    def __post_init__(self) -> None:
        AnyModifier.__post_init__(self)
        if self.total in RATIO_ONLY:
            raise BadField("only a ratio changes this total", "total")
        if self.chosen:
            self._check_chosen()
        else:
            check_target(self.total, self.target, self.detail)
        with naming("affects"):
            check_modifier_aim(self.total, self.affects)
        with naming("amount"):
            check_modifier_amount(self.affects, self.amount)
        # How many are thrown would tell the roller what they may not read.
        if self.affects == "botch_dice" and isinstance(self.when, OtherPersonIs):
            raise BadField("botch dice don't turn on the other person", "when")

    def _check_chosen(self) -> None:
        if self.total not in AIMED_BY:
            raise BadField("this total takes no target", "chosen")
        if self.target is not None or self.detail:
            raise BadField("use 'chosen' or 'target', not both", "chosen")

    @property
    def limit(self) -> int | None:
        """The furthest score it raises, lowers or holds a Characteristic to."""
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class Modifier(AmountModifier):
    """An amount that adds to every other. It needs no `kind`."""

    kind: ClassVar[Literal["add"]] = "add"
    #: The end furthest from 0 of an amount the book prints as a range, which
    #: starts at `amount`: the storyguide picks within it for each roll.
    amount_to: int | None = None
    #: The least that one taking some away may leave of botch dice, or of an
    #: Advancement Total that was no less without it.
    floor: int = 0
    #: Its limits on a Characteristic. One that raises it is for a saved score of
    #: at least `least_score`, and raises it to `most_score` at most, counting
    #: what others with a limit add. One that lowers it is for at most
    #: `most_score`, and lowers it to `least_score` at least. One of 0 holds the
    #: whole Characteristic to `most_score`.
    least_score: int | None = None
    most_score: int | None = None

    def __post_init__(self) -> None:
        AmountModifier.__post_init__(self)
        for name in ("least_score", "most_score"):
            if getattr(self, name) is not None and self.total != "characteristic":
                raise BadField("this total has no saved score", name)
        least, most = self.least_score, self.most_score
        holds = most is not None and least is None and not (self.chosen or self.when)
        if self.amount == 0 and not holds:
            raise ValueError("0 only holds one Characteristic to a most_score, always")
        if self.affects == "botch_dice" and self.limit is not None:
            raise ValueError("botch dice are raised or lowered to no score")
        if least is not None and most is not None and most < least:
            raise BadField("it is less than the least", "most_score")
        check_counts(self, "floor")
        floored = self.affects == "botch_dice" or self.total == "advancement_total"
        if self.floor and not (floored and self.amount < 0):
            raise BadField(
                "only what takes botch dice or an Advancement Total away has a floor",
                "floor",
            )
        if self.amount_to is not None:
            self._check_range(self.amount_to)

    def _check_range(self, to: int) -> None:
        with naming("amount_to"):
            check_modifier_amount(self.affects, to)
            if self.amount * to <= 0 or abs(to) <= abs(self.amount):
                raise ValueError("it should be further from 0 than the amount")
            if not self.circumstance:
                raise ValueError("a range is picked from in a circumstance")
            if self.limit is not None:
                raise ValueError("a range takes no most_score")
            if self.floor:
                raise ValueError("a range takes no floor")

    @property
    def limit(self) -> int | None:
        return self.least_score if self.amount < 0 else self.most_score

    @property
    def amounts(self) -> range:
        """Every amount it may be."""
        ends = self.amount, self.amount if self.amount_to is None else self.amount_to
        return range(min(ends), max(ends) + 1)


@dataclass(frozen=True, slots=True, kw_only=True)
class Unstacked(AmountModifier):
    """A bonus that doesn't add to every other."""

    kind: ClassVar[Literal["unstacked"]] = "unstacked"
    #: The bonuses to that total, or to its score, only the best of which
    #: counts, as only one Potent Magic does (DE p. 104). Empty is one that adds
    #: to no other bonus to its total, as Spell Improvisation's does (DE p. 109):
    #: it counts if it is more than all of them together, and then they don't.
    among: str = ""

    def __post_init__(self) -> None:
        AmountModifier.__post_init__(self)
        if self.total in ROLL_TOTALS:
            raise BadField("what is added to any roll always adds up", "total")
        if self.total in STUDY_TOTALS:
            raise BadField("what is added to a season's study always adds up", "total")
        if self.affects == "botch_dice":
            raise BadField("botch dice always add up", "affects")
        if self.amount < 1:
            raise BadField("it is a bonus, so above 0", "amount")
        if self.among:
            with naming("among"):
                check_plain_id(self.among, "among")


@dataclass(frozen=True, slots=True, kw_only=True)
class Ratio(AnyModifier):
    """A part that a whole total is brought to, as a Deficiency halves it (DE
    p. 125), or that it is increased by, as an Affinity does by half (DE p. 69)."""

    kind: ClassVar[Literal["ratio"]] = "ratio"
    affects: ClassVar[ModifierAim] = "total"
    change: RatioChange
    numerator: int
    denominator: int
    #: The blank that names the one Art a total must add to be changed, or the
    #: Art or Ability studied; empty for any total of its kind.
    chosen: str = ""
    #: The ids of the `AbilityGroup`s it changes the study of every Ability of.
    ability_groups: tuple[str, ...] = ()
    #: Whether it changes the study of all but what it names. With nothing yet
    #: in its blank, it changes none.
    all_but: bool = False

    def __post_init__(self) -> None:
        if self.total not in RATIO_TOTALS:
            raise BadField("no ratio changes this total", "total")
        AnyModifier.__post_init__(self)
        self._check_subject()
        check_counts(self, "numerator", "denominator", least=1)
        for name in ("numerator", "denominator"):
            if getattr(self, name) > MOST_IN_RATIO:
                raise BadField(f"it is {MOST_IN_RATIO} at most", name)
        if self.change == "multiply" and self.numerator == self.denominator:
            raise ValueError("it changes nothing")

    def _check_subject(self) -> None:
        if self.total == "source_quality":
            for name in ("chosen", "ability_groups"):
                if getattr(self, name):
                    raise BadField("a Source Quality is the whole season's", name)
        studied = self.total in STUDY_TOTALS
        if self.chosen and not (studied or self.total in ART_TOTALS):
            raise BadField("this total adds no Art", "chosen")
        if self.ability_groups:
            with naming("ability_groups"):
                if not studied:
                    raise ValueError("this total is of no Ability studied")
                if self.chosen:
                    raise ValueError("use 'chosen' or 'ability_groups', not both")
                if len(set(self.ability_groups)) != len(self.ability_groups):
                    raise ValueError("each is named once")
                for group in self.ability_groups:
                    check_catalog_id(group, "ability_groups")
        if self.all_but and not (studied and (self.chosen or self.ability_groups)):
            raise BadField("it names nothing studied to leave out", "all_but")

    @property
    def may_be_chosen(self) -> frozenset[BlankKind]:
        """The kinds of blank that may name what it changes."""
        arts = AIMED_BY["art"]
        return arts | AIMED_BY["ability"] if self.total in STUDY_TOTALS else arts

    @property
    def part(self) -> Fraction:
        return Fraction(self.numerator, self.denominator)


#: Each way an entry may change a number, by the `kind` it is written with.
NumberChange = Annotated[Modifier | Unstacked | Ratio, ByKind(unsaid=Modifier.kind)]


@dataclass(frozen=True, slots=True, kw_only=True)
class TargetSpec:
    """How a `TotalKind` accepts `Modifier.target`, `detail`, and `affects`."""

    #: Closed list of allowed names, or None when targets are catalog entry ids
    #: checked against `entry_kind` by the loader's cross-reference pass.
    allowed: tuple[str, ...] | None = None
    entry_kind: type[CatalogEntry] | None = None
    required: bool = True
    allows_detail: bool = False
    allows_botch_dice: bool = False


#: What a `Modifier` may name as its target, for each kind of total that takes
#: one (required or optional). Any other kind takes none.
TARGETS: Final[Mapping[TotalKind, TargetSpec]] = MappingProxyType(
    {
        "art": TargetSpec(allowed=ARTS, required=True),
        "characteristic": TargetSpec(
            allowed=CHARACTERISTICS, required=True, allows_botch_dice=True
        ),
        "ability": TargetSpec(
            entry_kind=Ability,
            required=False,
            allows_detail=True,
            allows_botch_dice=True,
        ),
        "creation_ability_cap": TargetSpec(
            entry_kind=Ability, required=False, allows_detail=True
        ),
        "specialty_bonus": TargetSpec(
            entry_kind=Ability, required=False, allows_detail=True
        ),
    }
)


#: The kinds of blank a `Modifier` of each total may be aimed by.
AIMED_BY: Final[Mapping[TotalKind, frozenset[BlankKind]]] = MappingProxyType(
    {
        "art": frozenset({"art", "form", "technique"}),
        "characteristic": frozenset({"characteristic"}),
        "ability": frozenset({"ability"}),
        "creation_ability_cap": frozenset({"ability"}),
        "specialty_bonus": frozenset({"ability"}),
    }
)
