"""Where a character In Creation stands by the book's steps (ADR 0052).

Pattern: Strategy reduced to an open, ordered tuple of plain functions, one
check for each step. A check only says how things stand: it stops nothing,
and what it says is worked out each time and never saved.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Final, Literal

from ..catalog import DE_BOOK, Citation
from ..records import CHARACTERISTICS, Character, ordered
from .breakdown import Breakdown, Line
from .context import RuleContext
from .modifiers import collect_modifiers, held_entries
from .personality import PERSONALITY_CITATION, HeldTrait, held_traits, trait_limits
from .taking import as_created

#: A step done; a "must" broken, or left empty in a step already begun; what
#: nobody has got to; advice, for a "should", for points still to spend or
#: for what only a storyguide can have set.
Mark = Literal["✔", "✘", "○", "☞"]

#: From best to worst: a step stands as its worst part does.
_WORST: Final[tuple[Mark, ...]] = ordered(Mark, ("✔", "☞", "○", "✘"))

CHARACTERISTIC_POINTS_CITATION = Citation(book=DE_BOOK, page=48, verified=True)
CHARACTERISTIC_POINTS: Final = 7
#: What each score costs, less than 0 for one that gives points back
#: (DE p. 48): every score a character may have.
CHARACTERISTIC_COSTS: Final[Mapping[int, int]] = {
    3: 6,
    2: 3,
    1: 1,
    0: 0,
    -1: -1,
    -2: -3,
    -3: -6,
}

#: How far a Personality Trait normally goes from 0 (DE p. 28).
USUAL_TRAIT: Final = 3
STARTING_REPUTATION_CITATION = Citation(book=DE_BOOK, page=52, verified=True)


@dataclass(frozen=True, slots=True)
class Concern:
    """What a check says of one Virtue or Flaw they hold."""

    #: Which it is by its copy id, the same however its answers are saved.
    copy_id: str
    words: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Check:
    """How one step of creation stands."""

    step: str
    mark: Mark
    #: Empty where the mark and the step say it all.
    words: str
    citation: Citation
    #: What it says of each Virtue and Flaw they hold that it is about.
    about: tuple[Concern, ...] = ()
    #: The id of the creation budget it is about; empty if it is about none, or
    #: about more than one.
    stage: str = ""
    #: The step's points, its total being what is left, if it has any.
    budget: Breakdown | None = None
    #: The most the step allows, if it is a limit and not points to spend.
    limit: Breakdown | None = None
    #: What the step may bring with it, which is neither judged nor applied.
    pending: tuple[Line, ...] = ()
    #: How many of the step's points are still to spend.
    unspent: int = 0

    @property
    def is_unmet(self) -> bool:
        """Whether it keeps a character In Creation in a saga that enforces
        the rules, as a "must" broken or missing does. Points left to spend
        never do."""
        return self.mark == "✘" or (self.mark == "○" and not self.unspent)


#: One step's check of a character In Creation, or several for a step with
#: more than one thing to say; None for a step that isn't theirs to take.
CreationCheck = Callable[[RuleContext], Check | tuple[Check, ...] | None]


def worst(marks: Iterable[Mark]) -> Mark:
    return max(marks, key=_WORST.index)


def in_points(count: int) -> str:
    """How many points, in words: "1 point", "3 points"."""
    return f"{count} point{'' if count == 1 else 's'}"


def times(name: str, taken: int) -> str:
    """`name`, with how often it was taken if more than once."""
    return f"{name} \u00d7 {taken}" if taken > 1 else name


def is_unmet(checks: Iterable[Check]) -> bool:
    return any(check.is_unmet for check in checks)


def left_empty(*, begun: bool) -> Mark:
    """How a choice that must be made stands while it isn't: broken, once
    anything else in its step is chosen."""
    return "✘" if begun else "○"


def concept_begun(character: Character) -> bool:
    """Whether more of their concept is set than the type they were made with."""
    return character.year_of_birth is not None or character.apprenticed_at is not None


def characteristic_points(context: RuleContext) -> Breakdown:
    """The points left to buy Characteristics with (DE p. 48), less than 0 if
    too many are spent. It prices the scores as they are saved, whoever set
    them."""
    held = {name: getattr(context.character, name) for name in CHARACTERISTICS}
    modifiers, unknown = collect_modifiers(context, "characteristic_points")
    start = Line(
        source_id="characteristic_points",
        label="Points to spend",
        amount=CHARACTERISTIC_POINTS,
        citation=CHARACTERISTIC_POINTS_CITATION,
    )
    bought = tuple(
        Line(
            source_id=name,
            label=f"{name.capitalize()} {score:+d}",
            amount=-cost,
            citation=CHARACTERISTIC_POINTS_CITATION,
        )
        for name, score in held.items()
        if (cost := CHARACTERISTIC_COSTS[score])
    )
    return Breakdown(
        total_kind="characteristic_points",
        lines=(start, *modifiers, *bought),
        unknown=unknown,
    )


def check_characteristics(context: RuleContext) -> Check:
    """Whether the Characteristics are bought within their points."""
    budget = characteristic_points(context)
    left = budget.total
    points = in_points(abs(left))
    mark: Mark = "✔"
    words = f"{points} left to spend." if left else ""
    if left < 0:
        mark = "✘"
        words = f"{points} too many spent."
    elif left and any(getattr(context.character, n) for n in CHARACTERISTICS):
        mark = "☞"
    elif left:
        mark = "○"
        words = f"None bought yet. {words}"
    return Check(
        step="Characteristics",
        mark=mark,
        words=words,
        citation=CHARACTERISTIC_POINTS_CITATION,
        budget=budget,
        unspent=max(0, left),
    )


def check_personality_traits(context: RuleContext) -> Check:
    """Whether each Trait they chose is within the usual range, or a Major
    Personality Flaw goes with one that isn't."""
    traits = held_traits(context)
    held, _ = held_entries(context)
    beyond = _scores(
        trait
        for trait in traits
        if trait.given_by is None and abs(trait.score) > USUAL_TRAIT
    )
    major = any(
        (entry.kind, entry.size) == ("flaw", "major")
        and "personality" in entry.categories(taken)
        for entry, taken in held
    )
    mark: Mark = "✔"
    words = ""
    if beyond and not major:
        mark = "☞"
        words = (
            f"A Personality Trait is normally from -{USUAL_TRAIT} to +{USUAL_TRAIT}, "
            f"unless a Major Personality Flaw goes with it: {beyond}."
        )
    return Check(
        step="Personality Traits",
        mark=mark,
        words=words,
        citation=PERSONALITY_CITATION,
    )


def check_trait_limits(context: RuleContext) -> tuple[Check, ...]:
    """Each Virtue or Flaw that holds their Personality Traits to scores one of
    them isn't within, as Weak Personality does (DE p. 153)."""
    context = as_created(context)
    found: list[Check] = []
    for entry, taken, limit in trait_limits(context):
        beyond = _scores(t for t in held_traits(context) if not limit.allows(t.score))
        if not beyond:
            continue
        ends = [
            f"no {way} than {score:+d}"
            for way, score in (("lower", limit.least), ("higher", limit.most))
            if score is not None
        ]
        label = context.catalog.label(taken)
        words = (
            f"{label} holds every Personality Trait to {' and '.join(ends)}: {beyond}."
        )
        found.append(
            Check(
                step=f"What {label} requires",
                mark="✘",
                words=words,
                citation=entry.citation,
                about=(Concern(taken.copy_id, words),),
            )
        )
    return tuple(found)


def _scores(traits: Iterable[HeldTrait]) -> str:
    return ", ".join(f"{trait.name} {trait.score:+d}" for trait in traits)


def check_reputations(context: RuleContext) -> Check:
    """Whether every Reputation comes from a Virtue or Flaw, as the book has
    it. Only a storyguide can have added one by hand, so one is their ruling."""
    by_hand = ", ".join(held.content for held in context.character.reputations)
    return Check(
        step="Reputations",
        mark="☞" if by_hand else "✔",
        words=(
            f"A character normally starts with a Reputation only from a Virtue or "
            f"Flaw: {by_hand}."
            if by_hand
            else ""
        ),
        citation=STARTING_REPUTATION_CITATION,
    )
