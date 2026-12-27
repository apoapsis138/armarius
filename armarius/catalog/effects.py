"""What an entry adds to a total, and what decides whether it does (ADR 0002)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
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
from .shapes import (
    BY_KIND,
    Authored,
    BadField,
    CatalogEntry,
    Held,
    check_counts,
    check_non_blank,
    check_trimmed,
    naming,
)
from .vocabulary import (
    MOST_BOTCH_MODIFIER,
    STAGE_TOTALS,
    BlankKind,
    ModifierAim,
    TotalKind,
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
    if affects == "botch_dice":
        spec = TARGETS.get(total)
        if spec is None or not spec.allows_botch_dice:
            raise ValueError("this total takes no botch_dice modifier")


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


@dataclass(frozen=True, slots=True, kw_only=True)
class InCircumstance(Authored):
    """True on a roll whose roller claims `circumstance` (a plain id), such as
    one that involves sight (DE p. 88, Keen Vision)."""

    kind: ClassVar[Literal["circumstance"]] = "circumstance"
    circumstance: str

    def __post_init__(self) -> None:
        with naming("circumstance"):
            check_plain_id(self.circumstance, "circumstance")


#: When a `Modifier` counts.
Condition = HasState | InCircumstance


@dataclass(frozen=True, slots=True, kw_only=True)
class Answer(Authored):
    """One answer to one blank of the entry that has it."""

    blank: str
    value: str

    def __post_init__(self) -> None:
        check_non_blank(self.blank, "the blank an answer is to")
        check_non_blank(self.value, "an answer")

    @property
    def key(self) -> tuple[str, str]:
        return self.blank, self.value

    def was_given(self, held: Held) -> bool:
        """Whether that blank of `held` is filled with that value."""
        return any((c.blank, c.value) == self.key for c in held.choices)


@dataclass(frozen=True, slots=True, kw_only=True)
class Modifier(Authored):
    """One data-driven numeric effect carried by a catalog entry (ADR 0002)."""

    total: TotalKind
    #: Which of that kind it changes, such as a Characteristic or an Ability.
    target: str | None = None
    #: Which kind of a blanked entry it matches, such as a region for Area Lore.
    detail: str = ""
    #: Whether it changes the total itself or its stress-roll botch dice.
    affects: ModifierAim = "total"
    amount: int
    #: The end furthest from 0 of an amount the book prints as a range, which
    #: starts at `amount`: the storyguide picks within it for each roll.
    amount_to: int | None = None
    #: The fewest botch dice that one taking some away may leave.
    floor: int = 0
    when: Annotated[Condition, BY_KIND] | None = None
    #: The blank whose answer is what it changes, in place of a `target`.
    chosen: str = ""
    #: Its limits on a Characteristic. One that raises it is for a saved score of
    #: at least `least_score`, and raises it to `most_score` at most, counting
    #: what others with a limit add. One that lowers it is for at most
    #: `most_score`, and lowers it to `least_score` at least. One of 0 holds the
    #: whole Characteristic to `most_score`.
    least_score: int | None = None
    most_score: int | None = None
    #: What must have been chosen as the entry was taken; anything, if None.
    if_chosen: Answer | None = None

    def __post_init__(self) -> None:
        if self.chosen:
            self._check_chosen()
        else:
            check_target(self.total, self.target, self.detail)
        for name in ("least_score", "most_score"):
            if getattr(self, name) is not None and self.total != "characteristic":
                raise BadField("this total has no saved score", name)
        with naming("affects"):
            check_modifier_aim(self.total, self.affects)
        with naming("amount"):
            check_modifier_amount(self.affects, self.amount)
        least, most = self.least_score, self.most_score
        holds = most is not None and least is None and not (self.chosen or self.when)
        if self.amount == 0 and not holds:
            raise ValueError("0 only holds one Characteristic to a most_score, always")
        if self.affects == "botch_dice" and self.limit is not None:
            raise ValueError("botch dice are raised or lowered to no score")
        if least is not None and most is not None and most < least:
            raise BadField("it is less than the least", "most_score")
        check_counts(self, "floor")
        if self.floor and not (self.affects == "botch_dice" and self.amount < 0):
            raise BadField("only what takes botch dice away has a floor", "floor")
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

    def _check_chosen(self) -> None:
        if self.total not in AIMED_BY:
            raise BadField("this total takes no target", "chosen")
        if self.target is not None or self.detail:
            raise BadField("use 'chosen' or 'target', not both", "chosen")

    @property
    def limit(self) -> int | None:
        """The furthest score it raises, lowers or holds a Characteristic to."""
        return self.least_score if self.amount < 0 else self.most_score

    @property
    def amounts(self) -> range:
        """Every amount it may be."""
        ends = self.amount, self.amount if self.amount_to is None else self.amount_to
        return range(min(ends), max(ends) + 1)

    @property
    def circumstance(self) -> str:
        """The circumstance a roller must claim for it, or "" for none."""
        return self.when.circumstance if isinstance(self.when, InCircumstance) else ""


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
