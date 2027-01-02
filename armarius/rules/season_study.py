"""What a whole season's study of one thing gives: its own gain, and what single
Virtues and Flaws give beside it or stop (DE pp. 77, 92, 106-107 and 136-137)."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace

from ..calendarium import SeasonYear, season_of
from ..catalog import (
    BarredFrom,
    Citation,
    GivesInsight,
    ImprovesOnceAYear,
    StudiesTogether,
    StudySource,
)
from ..records import (
    SEASONS,
    TECHNIQUES,
    AbilityKey,
    Activity,
    Art,
    PlanGain,
    PlanSubject,
    SeasonPlan,
)
from .breakdown import Breakdown
from .context import RuleContext, StudyPart
from .ledger import joined
from .modifiers import collect_modifiers, facts_in_force
from .study import (
    STUDY_CITATION,
    Study,
    StudyGain,
    room_to,
    source_quality,
    stopped_at,
    study_gain,
)
from .subjects import closed, is_first_learned, subject_label
from .time_lost import NO_TIME_LOST, TimeLost
from .traditions import Hindrance, barred


@dataclass(frozen=True, slots=True, kw_only=True)
class InsightPicks:
    """How many Arts of the other kind they pick to gain 1 in each, and the
    Virtue that lets them (DE pp. 106-107)."""

    most: int
    kind: str
    label: str
    citation: Citation

    @property
    def asked(self) -> str:
        return f"Pick {self.most} different {self.kind} for {self.label}."


def own_gain(
    context: RuleContext,
    study: Study,
    subject: PlanSubject,
    lost: TimeLost = NO_TIME_LOST,
    *,
    gain_limit: int | None = None,
) -> tuple[Breakdown, StudyGain]:
    """The Source Quality of a season given to `subject` alone, and what comes of
    it in that subject."""
    source = source_quality(context, study)
    return source, study_gain(
        context, study, subject, source.total, gain_limit=gain_limit, lost=lost
    )


def studied(
    context: RuleContext,
    study: Study,
    subject: PlanSubject,
    lost: TimeLost,
    *,
    gain_limit: int | None = None,
    least: int = 1,
    insight: tuple[Art, ...] = (),
) -> tuple[PlanGain, ...]:
    """What a season given to `subject` alone gives: nothing at all unless that is
    `least` experience in it. Nothing raises or lowers what comes beside it, since
    "if a source directly grants experience points, nothing modifies the number"
    (DE p. 376)."""
    if subject.key in context.improved_this_year:
        return ()
    source, gain = own_gain(context, study, subject, lost, gain_limit=gain_limit)
    quality = source.total
    if gain.xp < least:
        return ()
    gains = {subject.key: PlanGain(subject=subject, xp=gain.xp)}
    for each in _linked(context, subject):
        if quality > 0 and _can_take(context, each, study):
            xp = (quality + 1) // 2
            if stops := stopped_at(context, each):
                xp = room_to(context, each, xp, stops.line.amount)
            if xp:
                gains.setdefault(each.key, PlanGain(subject=each, xp=xp))
    picks = insight_picks(context, subject)
    for art in insight[: picks.most if picks else 0]:
        gains.setdefault(art, PlanGain(subject=PlanSubject(art=art), xp=1))
    return tuple(gains.values())


def insight_picks(context: RuleContext, subject: PlanSubject) -> InsightPicks | None:
    """What they pick as they study `subject` from a book, a teacher or vis; None
    if nothing."""
    if subject.art is None:
        return None
    of_forms = subject.art in TECHNIQUES
    every = (
        InsightPicks(
            most=fact.forms if of_forms else fact.techniques,
            label=context.catalog.label(taken),
            citation=entry.citation,
            kind="Forms" if of_forms else "Techniques",
        )
        for entry, taken, fact in facts_in_force(context, GivesInsight)
    )
    return max(every, key=lambda each: each.most, default=None)


def insight_hindrance(context: RuleContext, activity: Activity) -> Hindrance | None:
    """That the Arts they picked beside their study aren't as many as they are to
    pick; None if they are."""
    picks = (
        insight_picks(context, activity.subjects[0]) if activity.studies_art else None
    )
    if len(activity.secondary_insight_arts) == (picks.most if picks else 0):
        return None
    if picks:
        return Hindrance(words=picks.asked, citation=picks.citation)
    words = "Nothing they hold lets them pick other Arts to learn of."
    return Hindrance(words=words, citation=STUDY_CITATION)


def asks_presence(
    context: RuleContext, source: StudySource
) -> tuple[tuple[str, Citation], ...]:
    """Each thing they hold that turns on whether an Art they study from `source`
    is present, and where it is printed (DE pp. 110 and 145)."""
    away, there = (
        collect_modifiers(
            replace(context, study=StudyPart(source, "learner", present)),
            "source_quality",
        )[0]
        for present in (False, True)
    )
    helps = ((e.label, e.citation) for e in there if e not in away)
    needs = (
        (context.catalog.label(taken), entry.citation)
        for entry, taken, fact in facts_in_force(context, BarredFrom)
        if fact.target == "studying_arts_alone"
    )
    return (*helps, *needs)


def away_from_art(context: RuleContext, activity: Activity) -> Hindrance | None:
    """What keeps them from studying an Art that isn't present from a book or vis
    (DE p. 145)."""
    if activity.in_presence_of_art or not activity.studies_art:
        return None
    does = "reading of an Art" if activity.is_reading else "studying vis of an Art"
    return barred(context, "studying_arts_alone", f"{does} away from its presence")


def improved_already(context: RuleContext, activity: Activity) -> Hindrance | None:
    """That a study earlier in the year improved what they are to study, where
    they hold what allows one a year. A lesson they give and work on a book go on all
    the same, and the Exposure gives nothing."""
    if activity.is_given:
        return None
    again = [e for e in activity.subjects if e.key in context.improved_this_year]
    held = next(facts_in_force(context, ImprovesOnceAYear), None)
    if held is None or not again:
        return None
    entry, taken, _ = held
    named = joined([subject_label(context, each) for each in again])
    label = context.catalog.label(taken)
    words = f"{label} lets them improve {named} by study only once a year."
    return Hindrance(words=words, citation=entry.citation)


def improves_once_a_year(context: RuleContext) -> bool:
    """Whether study improves each thing they learn in one season a year."""
    return any(True for _ in facts_in_force(context, ImprovesOnceAYear))


def within_year(
    context: RuleContext, season: SeasonYear, plans: Iterable[SeasonPlan]
) -> RuleContext:
    """`context` with what their `plans` earlier in the year of `season` improve by
    study, or did, for one who may improve each once a year. Anyone else's is as it
    was. A season gone by that was never worked out gave them nothing."""
    if not improves_once_a_year(context):
        return context
    found: set[Art | AbilityKey] = set()
    now = season_of(context.saga.date)
    for each in plans:
        doing = each.activity
        if doing is None or each.missed or each.year != season.year:
            continue
        if not each.applied and _is_before(each, now):
            continue
        if SEASONS.index(each.season) >= SEASONS.index(season.season):
            continue
        gained = {gain.subject.key for gain in each.gains}
        found |= {
            one.key for one in each.learnt if not each.applied or one.key in gained
        }
    return replace(context, improved_this_year=frozenset(found))


def _is_before(plan: SeasonPlan, now: SeasonYear) -> bool:
    at, of_now = (SEASONS.index(each.season) for each in (plan, now))
    return (plan.year, at) < (now.year, of_now)


def studied_twice(
    context: RuleContext, new: Sequence[SeasonPlan], others: Iterable[SeasonPlan]
) -> Hindrance | None:
    """What keeps them from both one of their `new` plans and another of their
    plans, that year; None if nothing does. Any of `others` for a season of one
    that is new makes way for it."""
    if not improves_once_a_year(context):
        return None
    seasons = {(each.year, each.season) for each in new}
    kept = [each for each in others if (each.year, each.season) not in seasons]
    for each in (*new, *kept):
        if each.activity is None or each.applied:
            continue
        before = (*new, *kept) if (each.year, each.season) in seasons else new
        at = within_year(context, SeasonYear(each.season, each.year), before)
        if stops := improved_already(at, each.activity):
            return stops
    return None


def _linked(context: RuleContext, subject: PlanSubject) -> Iterator[PlanSubject]:
    """What they learn of whenever they study `subject`, each once."""
    found: dict[object, PlanSubject] = {}
    for entry, taken, fact in facts_in_force(context, StudiesTogether):
        group = [PlanSubject(art=each) for each in fact.arts]
        group += [
            PlanSubject(ability_id=each.value, detail=each.detail)
            for blank in fact.abilities
            for each in context.catalog.all_aimed_at(entry, taken, blank)
        ]
        if any(each.key == subject.key for each in group):
            found |= {each.key: each for each in group}
    found.pop(subject.key, None)
    yield from found.values()


def _can_take(context: RuleContext, subject: PlanSubject, study: Study) -> bool:
    """Whether experience in it from that study isn't lost on them (DE p. 92)."""
    taught = study.source in ("teaching", "training")
    return closed(context, subject, taught=taught) is None and not is_first_learned(
        context, subject
    )
