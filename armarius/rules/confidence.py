"""Confidence: its Score, its Points and what changes them (DE p. 29 and
p. 52)."""

from __future__ import annotations

from dataclasses import replace

from ..catalog import DE_BOOK, Citation
from ..records import Character, check_int
from .breakdown import Breakdown, Line, entry_line
from .context import RuleContext
from .modifiers import collect_modifiers, held_virtues_and_flaws
from .rolls import CONFIDENCE_CITATION, Roll

GROG_CITATION = Citation(book=DE_BOOK, page=52, verified=True)

#: What every character with Confidence starts with (DE p. 29).
STARTING_SCORE = 1
STARTING_POINTS = 3
#: The most points one award may give. The book has no limit; this keeps a
#: mistyped number from being used.
MOST_AWARDED = 100


def no_confidence(context: RuleContext) -> Line | None:
    """Why the character has no Confidence, as a line that adds nothing; None
    if they have it."""
    if context.character.type == "grog":
        return Line(
            source_id="grog",
            label="Grogs have no Confidence",
            amount=0,
            citation=GROG_CITATION,
        )
    held, _ = held_virtues_and_flaws(context)
    for entry, label in held:
        if entry.removes_confidence:
            return entry_line(entry, f"{label}: no Confidence", 0)
    return None


def confidence_score(context: RuleContext) -> Breakdown:
    """The Confidence Score: 1, what the character's Virtues and Flaws change,
    and each raise since (DE p. 29)."""
    raises = context.character.confidence_raises
    lines, unknown = collect_modifiers(context, "confidence_score")
    return _breakdown(
        context,
        Breakdown(
            total_kind="confidence_score",
            lines=(
                _line("starting", "Starting Confidence Score", STARTING_SCORE),
                *lines,
                *_unless_none("raised", "Raised by story events", raises),
            ),
            unknown=unknown,
        ),
    )


def confidence_points(context: RuleContext) -> Breakdown:
    """The Confidence Points left: 3, what the character's Virtues and Flaws
    change, those gained and those spent (DE p. 29)."""
    character = context.character
    lines, unknown = collect_modifiers(context, "confidence_points")
    return _breakdown(
        context,
        Breakdown(
            total_kind="confidence_points",
            lines=(
                _line("starting", "Starting Confidence Points", STARTING_POINTS),
                *lines,
                *_unless_none("gained", "Gained", character.confidence_gained),
                *_unless_none("spent", "Spent", -character.confidence_spent),
            ),
            unknown=unknown,
        ),
    )


def spend_confidence(
    context: RuleContext, made: Roll, points: int
) -> tuple[Character, Roll]:
    """The character with `points` fewer, and `made` with 3 more for each (DE
    p. 29). ValueError for a roll that botched or stands for a whole season,
    for more on one roll than the Confidence Score, or for more points than
    are left."""
    _require_confidence(context)
    check_int(points, "points", minimum=1)
    if made.botched:
        raise ValueError("Confidence can't be spent on a roll that botched.")
    if made.whole_season:
        raise ValueError("Confidence can't be spent on a whole season's roll.")
    character, on_it = context.character, made.confidence_points + points
    if on_it > confidence_score(context).total:
        raise ValueError(
            "A roll takes no more Confidence Points than the Confidence Score."
        )
    if points > confidence_points(context).total:
        raise ValueError(f"{character.name} hasn't that many Confidence Points left.")
    return (
        replace(character, confidence_spent=character.confidence_spent + points),
        replace(made, confidence_points=on_it),
    )


def award_confidence(
    context: RuleContext, points: int, *, difficult_task: int, bonus: int
) -> Character:
    """The character with `points` more, of which so many are for success in a
    `difficult_task` and so many a `bonus`: one of each at most (DE p. 29).
    ValueError for more, or for `points` that don't cover them."""
    _require_confidence(context)
    if check_int(points, "points", minimum=1) > MOST_AWARDED:
        raise ValueError(f"One award is at most {MOST_AWARDED} Confidence Points.")
    if check_int(difficult_task, "difficult_task", minimum=0) > 1:
        raise ValueError("An award has at most one point for a difficult task.")
    if check_int(bonus, "bonus", minimum=0) > 1:
        raise ValueError("An award has at most one bonus point.")
    if difficult_task + bonus > points:
        raise ValueError("An award's points include those for each reason.")
    character = context.character
    return replace(character, confidence_gained=character.confidence_gained + points)


def raise_confidence_score(context: RuleContext) -> Character:
    """The character with a Confidence Score one higher, for a long-term story
    event (DE p. 29)."""
    _require_confidence(context)
    character = context.character
    return replace(character, confidence_raises=character.confidence_raises + 1)


def _require_confidence(context: RuleContext) -> None:
    if (none := no_confidence(context)) is not None:
        raise ValueError(f"{none.label}.")


def _breakdown(context: RuleContext, whole: Breakdown) -> Breakdown:
    none = no_confidence(context)
    if none is None:
        return whole
    return replace(whole, lines=(none,), notes=(f"{none.label}.",))


def _line(source_id: str, label: str, amount: int) -> Line:
    return Line(
        source_id=source_id, label=label, amount=amount, citation=CONFIDENCE_CITATION
    )


def _unless_none(source_id: str, label: str, amount: int) -> tuple[Line, ...]:
    return (_line(source_id, label, amount),) if amount else ()
