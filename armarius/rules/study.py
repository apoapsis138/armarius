"""What a season's study gives, in the book's three steps (DE p. 376): a Source
Quality, the Advancement Total it makes, and the experience gained of that.

Pattern: Interpreter. Each step is a `Breakdown` of what Virtues and Flaws say
of it as data, so a source of study brings only its own lines.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import DE_BOOK, Citation, StudyRole, StudySource, TotalKind
from ..records import Character, PlanSubject
from .abilities import ABILITY_STEP, ability_held, ability_key
from .breakdown import Breakdown, Line, RatioLine
from .context import RuleContext, StudyPart
from .counted_xp import counted_art_xp, counted_xp
from .experience import with_ability, with_art_xp
from .modifiers import collect_modifiers, collect_ratios
from .scores import ART_STEP, xp_for_score
from .time_lost import NO_TIME_LOST, TimeLost

STUDY_CITATION: Final = Citation(book=DE_BOOK, page=376, verified=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class Study:
    """One thing studied from one source. What is split between two is two of
    them, each with its share of the quality."""

    source: StudySource
    subject: PlanSubject
    #: What the source itself gives to its Source Quality.
    quality: tuple[Line, ...]
    #: The score it can take them no further than, if it has one.
    gain_limit: int | None = None
    #: Who teaches them, or wrote what they read.
    teacher: RuleContext | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class StudyGain:
    """Each step of it, and the experience that is theirs to keep."""

    source_quality: Breakdown
    advancement_total: Breakdown
    #: Its `most` is what its Gain Limit leaves room for, if that is less.
    experience_gained: Breakdown
    xp: int


def study_gain(
    context: RuleContext, study: Study, lost: TimeLost = NO_TIME_LOST
) -> StudyGain:
    """What they gain of it, with what the time lost takes from its Advancement
    Total (DE pp. 379, 405)."""
    quality = _step(context, study, "source_quality", study.quality)
    advancement = _step(
        context,
        study,
        "advancement_total",
        (_carried("source_quality", "Source Quality", quality),),
        lost.ratios,
    )
    gained = _step(
        context,
        study,
        "experience_gained",
        (_carried("advancement_total", "Advancement Total", advancement),),
    )
    xp = max(0, gained.total)
    if study.gain_limit is not None:
        room = _room(context, study.subject, xp, study.gain_limit)
        if room < xp:
            xp = room
            held = _line("gain_limit", f"Gain Limit of {study.gain_limit}", room)
            gained = replace(gained, most=held)
    return StudyGain(
        source_quality=quality,
        advancement_total=advancement,
        experience_gained=gained,
        xp=xp,
    )


def add_experience(character: Character, subject: PlanSubject, xp: int) -> Character:
    """The character with that much more experience in it."""
    if subject.art is not None:
        return with_art_xp(character, subject.art, xp)
    assert subject.ability_id is not None
    held = ability_held(character, subject.ability_id, subject.detail)
    return with_ability(character, replace(held, xp=held.xp + xp))


def _line(source_id: str, label: str, amount: int) -> Line:
    return Line(
        source_id=source_id, label=label, amount=amount, citation=STUDY_CITATION
    )


def _carried(source_id: str, label: str, step: Breakdown) -> Line:
    return _line(source_id, label, step.total)


def _step(
    context: RuleContext,
    study: Study,
    total_kind: TotalKind,
    lines: tuple[Line, ...],
    ratios: tuple[RatioLine, ...] = (),
) -> Breakdown:
    """`lines`, and what the learner and their teacher each change of it."""
    subject = study.subject
    arts = (subject.art,) if subject.art is not None else ()
    ability = (
        ability_key(subject.ability_id, subject.detail)
        if subject.ability_id is not None
        else None
    )
    parts: list[tuple[RuleContext, StudyRole]] = [(context, "learner")]
    if study.teacher is not None:
        parts.append((study.teacher, "teacher"))
    unknown: tuple[str, ...] = ()
    for whose, role in parts:
        whose = replace(whose, study=StudyPart(study.source, role))
        added, missing = collect_modifiers(whose, total_kind)
        lines += added
        unknown += missing
        ratios += collect_ratios(whose, total_kind, arts, ability)
    found = Breakdown(
        total_kind=total_kind, lines=lines, ratios=ratios, unknown=unknown
    )
    return _held_up(found)


def _held_up(step: Breakdown) -> Breakdown:
    """`step`, with each line that has a floor taking no more than leaves the
    whole total that, once every ratio has changed it. A total that is under the
    floor without the line is left as it is."""

    def of(lines: Sequence[Line]) -> Breakdown:
        return replace(step, lines=tuple(lines))

    kept = [line for line in step.lines if not line.floor]
    floored = [line for line in step.lines if line.floor]
    for line in sorted(floored, key=lambda each: each.floor, reverse=True):
        least = min(line.floor, of(kept).total)

        def leaves(taken: int, line: Line = line, least: int = least) -> bool:
            return of([*kept, replace(line, amount=-taken)]).total >= least

        if taken := _most(-line.amount, leaves):
            kept.append(replace(line, amount=-taken))
    return of(kept)


def _room(context: RuleContext, subject: PlanSubject, xp: int, limit: int) -> int:
    """How much of `xp` takes what they have in it to a score of `limit`, and no
    further towards the next (DE p. 376)."""

    def fits(more: int) -> bool:
        who = add_experience(context.character, subject, more)
        after = replace(context, character=who)
        if subject.art is not None:
            return counted_art_xp(after, subject.art) <= ceiling
        assert subject.ability_id is not None
        held = ability_held(who, subject.ability_id, subject.detail)
        return counted_xp(after, held) <= ceiling

    ceiling = xp_for_score(limit, ABILITY_STEP if subject.art is None else ART_STEP)
    return _most(xp, fits)


def _most(most: int, fits: Callable[[int], bool]) -> int:
    """The highest number up to `most` that `fits`, where each under one that
    does so too; 0 if none."""
    low, high = 0, most
    while low < high:
        middle = (low + high + 1) // 2
        low, high = (middle, high) if fits(middle) else (low, middle - 1)
    return low
