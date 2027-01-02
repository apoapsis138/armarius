"""What a season's study gives, in the book's three steps (DE p. 376): a Source
Quality, the Advancement Total it makes, and the experience gained of that.

Pattern: Interpreter. Each step is a `Breakdown` of what Virtues and Flaws say
of it as data, so a source of study brings only its own lines.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import DE_BOOK, Citation, StopsAt, StudyRole, StudySource, TotalKind
from ..records import AbilityKey, Character, PlanSubject
from .abilities import ABILITY_STEP, ability_held, ability_key
from .breakdown import Breakdown, Line, RatioLine
from .context import RuleContext, StudyPart
from .counted_xp import counted_art_xp, counted_xp
from .experience import with_ability, with_art_xp
from .modifiers import collect_modifiers, collect_ratios, facts_in_force
from .scores import ART_STEP, xp_for_score
from .time_lost import NO_TIME_LOST, TimeLost

STUDY_CITATION: Final = Citation(book=DE_BOOK, page=376, verified=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class Study:
    """A season's study from one source, of one thing or several, or the writing
    of a book for others to study."""

    source: StudySource
    #: What the source itself gives to its Source Quality.
    quality: tuple[Line, ...]
    #: Who teaches them, or wrote what they read. A line of theirs names what
    #: they hold, which not everyone who reads the gain may know.
    teacher: RuleContext | None = None
    #: Whether they study an Art where it is present.
    in_presence_of_art: bool = False

    def __post_init__(self) -> None:
        if self.source == "writing" and self.teacher is not None:
            raise ValueError("An author writes alone.")


@dataclass(frozen=True, slots=True, kw_only=True)
class StudyGain:
    """What a share of a Source Quality makes."""

    advancement_total: Breakdown
    #: Its `most` is what its Gain Limit leaves room for, if that is less.
    experience_gained: Breakdown

    @property
    def xp(self) -> int:
        """The experience to keep: never less than none, nor more than its Gain
        Limit has room for."""
        gained, most = self.experience_gained.total, self.experience_gained.most
        return max(0, gained if most is None else min(gained, most.amount))


@dataclass(frozen=True, slots=True, kw_only=True)
class StudyStop:
    """The score that something they hold lets study take them no further than."""

    subject: PlanSubject
    #: The score, as a line.
    line: Line
    #: What the Virtue or Flaw is called.
    by: str
    #: When their storyguide may allow more.
    unless: str


def source_quality(context: RuleContext, study: Study) -> Breakdown:
    """The Source Quality of the whole season, to be shared out among what they
    study in it, or the Quality of what they write in it."""
    return _step(context, study, None, "source_quality", study.quality)


def evenly(total: int, among: int) -> tuple[int, ...]:
    """A `total` in that many shares, any odd points to the first of them."""
    each, odd = divmod(total, among)
    return tuple(each + (at < odd) for at in range(among))


def study_gain(
    context: RuleContext,
    study: Study,
    subject: PlanSubject,
    share: int,
    *,
    gain_limit: int | None = None,
    lost: TimeLost = NO_TIME_LOST,
) -> StudyGain:
    """What they gain in a subject given that `share` of the Source Quality, with
    what the time lost takes from its Advancement Total (DE pp. 379, 405).
    `gain_limit` is the score it can take them no further than, if any."""
    if study.source == "writing":
        raise ValueError("Nobody learns from writing a book.")
    advancement = _step(
        context,
        study,
        subject,
        "advancement_total",
        (_line("source_quality", "Source Quality", share),),
        lost.ratios,
    )
    gained = _step(
        context,
        study,
        subject,
        "experience_gained",
        (_line("advancement_total", "Advancement Total", advancement.total),),
    )
    limits = [stops.line] if (stops := stopped_at(context, subject)) else []
    if gain_limit is not None:
        limits.append(_line("gain_limit", f"Gain Limit of {gain_limit}", gain_limit))
    if limits:
        least = min(limits, key=lambda each: each.amount)
        room = room_to(context, subject, max(0, gained.total), least.amount)
        if room < gained.total:
            gained = replace(gained, most=replace(least, amount=room))
    return StudyGain(advancement_total=advancement, experience_gained=gained)


def stopped_at(context: RuleContext, subject: PlanSubject) -> StudyStop | None:
    """What keeps study from taking them past a score in it; None if nothing does,
    or their storyguide allows more."""
    if subject.ability_id is None or context.limit_lifted:
        return None
    ability = ability_key(subject.ability_id, subject.detail)
    found = [
        StudyStop(
            subject=subject,
            line=Line(
                source_id=entry.id,
                label=f"Stopped at {fact.most} by {label}",
                amount=fact.most,
                citation=entry.citation,
            ),
            by=label,
            unless=fact.unless,
        )
        for entry, taken, fact in facts_in_force(context, StopsAt)
        if fact.names(ability) and (label := context.catalog.label(taken))
    ]
    return min(found, key=lambda each: each.line.amount, default=None)


def add_experience(character: Character, subject: PlanSubject, xp: int) -> Character:
    """The character with that much more experience in it."""
    if not xp:
        return character
    if subject.art is not None:
        return with_art_xp(character, subject.art, xp)
    assert subject.ability_id is not None
    held = ability_held(character, subject.ability_id, subject.detail)
    return with_ability(character, replace(held, xp=held.xp + xp))


def _line(source_id: str, label: str, amount: int) -> Line:
    return Line(
        source_id=source_id, label=label, amount=amount, citation=STUDY_CITATION
    )


def _step(
    context: RuleContext,
    study: Study,
    subject: PlanSubject | None,
    total_kind: TotalKind,
    lines: tuple[Line, ...],
    ratios: tuple[RatioLine, ...] = (),
) -> Breakdown:
    """`lines`, and what the learner, or whoever writes, and their teacher each
    change of it. What the catalog lacks of the teacher's isn't told as unknown. Every ratio
    is of what there is, so a total that is not above 0 has none."""
    arts: tuple[str, ...] = ()
    ability: AbilityKey | None = None
    if subject is not None:
        if subject.art is not None:
            arts = (subject.art,)
        if subject.ability_id is not None:
            ability = ability_key(subject.ability_id, subject.detail)
    own: StudyRole = "teacher" if study.source == "writing" else "learner"
    parts: list[tuple[RuleContext, StudyRole]] = [(context, own)]
    if study.teacher is not None:
        parts.append((study.teacher, "teacher"))
    unknown: tuple[str, ...] = ()
    for whose, role in parts:
        part = StudyPart(study.source, role, study.in_presence_of_art)
        whose = replace(whose, study=part)
        added, missing = collect_modifiers(whose, total_kind)
        scaled = collect_ratios(whose, total_kind, arts, ability)
        if role == own:
            unknown = missing
        else:
            added = tuple(replace(each, from_teacher=True) for each in added)
            scaled = tuple(replace(each, from_teacher=True) for each in scaled)
        lines += added
        ratios += scaled
    found = Breakdown(
        total_kind=total_kind, lines=lines, ratios=ratios, unknown=unknown
    )
    held = _held_up(found)
    above = sum(line.amount for line in held.lines) > 0
    return held if above else replace(held, ratios=())


def _held_up(step: Breakdown) -> Breakdown:
    """`step`, with each line that has a floor taking no more than leaves the
    whole total that, once every ratio has changed it. A total that is no more
    than the floor without the line is left as it is."""

    def of(lines: Sequence[Line]) -> Breakdown:
        return replace(step, lines=tuple(lines))

    kept = [line for line in step.lines if not line.floor]
    floored = [line for line in step.lines if line.floor]
    for line in sorted(floored, key=lambda each: each.floor, reverse=True):
        if of(kept).total <= line.floor:
            continue

        def leaves(taken: int, line: Line = line) -> bool:
            return of([*kept, replace(line, amount=-taken)]).total >= line.floor

        if taken := _most(-line.amount, leaves):
            kept.append(replace(line, amount=-taken))
    return of(kept)


def room_to(context: RuleContext, subject: PlanSubject, xp: int, limit: int) -> int:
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
