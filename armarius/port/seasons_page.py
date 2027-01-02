"""The Seasons page as one viewer may have it: a chapter for each year played,
and what everyone they may know of did with each season of the one turned to.
It is worked out afresh each time, and nothing in it says that somebody was left
out.

Pattern: Strategy, as a plain tuple of functions. Whatever else a season may say
adds a part to `SEASON_PARTS`, and the page stays as it is.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..calendarium import SeasonYear, order_of, season_of
from ..catalog import Catalog
from ..commands.season_work import plans_their_own, when
from ..records import (
    HERMETIC_LESSONS,
    Book,
    Character,
    Covenant,
    PlanGain,
    SagaInfo,
    SeasonPlan,
)
from ..rules import (
    ability_held,
    activity_label,
    add_experience,
    recoveries_due,
    subject_label,
    subject_score,
)
from ..seats import SeenCharacter, Viewer, known_by_name, readable
from ..store import SagaReads
from .creation import called, characters_by_name, covenants_by_name
from .downtime import DowntimeStopped, downtime_stopped
from .forms import Act, DowntimeRun
from .health_forms import wound_named
from .identity import TYPE_NAMES
from .move_forms import date_panel
from .plan_before import about
from .planning import gains_named
from .recovery_forms import RecoveryRollForm
from .saga import byline, seasons_over
from .season_plans import name_of
from .sheet import Entry, Fact, PageView, SectionView, SeenContext, Summary

#: How many years fold into one chapter, and the most that have one each.
DECADE: Final = 10
_NO_SCORES: Final = "None"


@dataclass(frozen=True, slots=True, kw_only=True)
class YearsChapter:
    """One chapter of the page: a year, or ten finished ones."""

    #: "1219", or "1208\u20131217".
    title: str
    #: Those of them played, the first first.
    years: tuple[int, ...]
    is_decade: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class PlayedPart:
    """One part of what a season says: links to follow, or a list."""

    key: str
    title: str
    links: tuple[Act, ...] = ()
    #: Each entry's key is its character's id.
    listed: SectionView | None = None
    #: Whether only its title is shown until it is opened.
    is_folded: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class PlayedSeason:
    title: str
    parts: tuple[PlayedPart, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class SeasonsView(PageView):
    subtitle: str
    summary: Summary
    #: The last years first. Empty if nothing was played.
    chapters: tuple[YearsChapter, ...]
    #: The year turned to, one of a chapter's; None if there is none.
    shown: int | None
    #: The seasons of that year that were played, the last first.
    seasons: tuple[PlayedSeason, ...]
    #: Where the last run of downtime stopped, while that waits for something.
    downtime_stopped: DowntimeStopped | None


@dataclass(frozen=True, slots=True)
class SeasonRead:
    """What the parts look through: one season as one viewer may have it. All
    in it is of characters the viewer may read."""

    info: SagaInfo
    catalog: Catalog
    season: SeasonYear
    #: Everyone the viewer may read, by name.
    people: tuple[SeenCharacter, ...]
    #: What each of them did with it, by their id.
    plans: Mapping[str, SeasonPlan]
    #: What each book and teacher in those is called, by its id; empty for one
    #: the viewer may not know of.
    names: Mapping[str, str]
    #: What every season since has given whoever the viewer plays or runs, by
    #: their id, if they did something planned with this one.
    since: Mapping[str, tuple[PlanGain, ...]]

    def context(self, who: SeenCharacter) -> SeenContext:
        return SeenContext(saga=self.info, seen=who, catalog=self.catalog)


#: One part of a played season; None if it has nothing to say.
type SeasonPart = Callable[[SeasonRead], PlayedPart | None]


def _to_settle(read: SeasonRead) -> PlayedPart | None:
    """What fell due in the season and still waits for whoever may settle it."""
    links = tuple(
        Act(
            label=f"\u261e {called(who)}: {wound_named(who.character, wound)}, "
            "a Recovery roll waiting",
            form=RecoveryRollForm(character_id=who.character.id, wound_id=wound.id),
        )
        for who in read.people
        if who.standing != "anyone"
        for due, wound in recoveries_due(who.character)
        if due <= read.info.date and season_of(due) == read.season
    )
    if not links:
        return None
    return PlayedPart(key="to_settle", title="To settle", links=links)


def _table(read: SeasonRead) -> PlayedPart | None:
    columns = ("Name", "What they did", "What it gave", "Scores that rose")
    rows = [
        (
            who,
            _did(read, who, plan),
            _gave(read, who, plan),
            _rose(read, who, plan),
        )
        for who, plan in _spent(read, by_default=False)
    ]
    if not rows:
        return None
    title = f"What was done in {read.season}"
    return PlayedPart(
        key="table", title=title, listed=_listed(read, "table", title, columns, rows)
    )


def _others(read: SeasonRead) -> PlayedPart | None:
    columns = ("Name", "Kind", "What they did", "What it gave")
    rows = [
        (
            who,
            TYPE_NAMES[who.character.type],
            _did(read, who, plan),
            _gave(read, who, plan),
        )
        for who, plan in _spent(read, by_default=True)
    ]
    if not rows:
        return None
    many = len(rows)
    title = f"{many} other{'s' * (many != 1)} followed their default plan"
    listed = _listed(read, "others", title, columns, rows)
    return PlayedPart(key="others", title=title, listed=listed, is_folded=True)


def _listed(
    read: SeasonRead,
    key: str,
    title: str,
    columns: tuple[str, ...],
    rows: Iterable[tuple[SeenCharacter, *tuple[str, ...]]],
) -> SectionView:
    """A list of that season's own: who each row is of, then what it says under
    every column after their name."""
    return SectionView(
        key=f"{key} {read.season}",
        title=title,
        columns=columns,
        entries=tuple(
            Entry(
                key=who.character.id,
                cells=(name := called(who), *said),
                details=Summary(
                    title=name,
                    subtitle=str(read.season),
                    facts=tuple(
                        Fact(label=label, value=value)
                        for label, value in zip(columns[1:], said, strict=True)
                        if value
                    ),
                ),
            )
            for who, *said in rows
        ),
    )


#: In the order they are shown.
SEASON_PARTS: Final[tuple[SeasonPart, ...]] = (_to_settle, _table, _others)


def _spent(
    read: SeasonRead, *, by_default: bool
) -> Iterable[tuple[SeenCharacter, SeasonPlan]]:
    for who in read.people:
        plan = read.plans.get(who.character.id)
        if plan and _is_default(who.character, plan) == by_default:
            yield who, plan


def _is_default(who: Character, plan: SeasonPlan) -> bool:
    """Whether the season was worked out with nothing planned for it. It is then
    marked as work, and holds nothing that only planning it sets."""
    activity = plan.activity
    return (
        not plans_their_own(who)
        and plan.work_excused
        and not (plan.missed or plan.run_id or plan.goal or plan.source_quality)
        and activity is not None
        and not activity.is_only_planned
    )


def _did(read: SeasonRead, who: SeenCharacter, plan: SeasonPlan) -> str:
    activity = plan.activity
    if activity is None:
        return ""
    label = activity_label(activity.name)
    hermetic = activity.name in HERMETIC_LESSONS
    if plan.missed:
        return f"{label}: couldn't be done"
    if activity.is_given:
        taught = ", ".join(about(read.context(who).rules, activity))
        return f"{activity_label('teaching') if hermetic else label}: {taught}"
    theirs = who.standing != "anyone"
    book_id = plan.book_id
    if activity.makes_book:
        book_id = plan.making_id if theirs else None
        copied = [read.names.get(each, "") for each in dict.fromkeys(plan.source_ids)]
        if theirs and len(copied) > 1 and all(copied):
            return f"{label}: {', '.join(copied)}"
    about_book = activity.is_reading or activity.makes_book
    source = book_id if about_book else plan.teacher_id
    if not (named := read.names.get(source or "", "")):
        return label
    if about_book or hermetic:
        return f"{label}: {named}"
    return f"{'Taught' if activity.name == 'taught' else 'Training'} by {named}"


def _gave(read: SeasonRead, who: SeenCharacter, plan: SeasonPlan) -> str:
    """Empty for somebody the viewer neither plays nor runs."""
    if who.standing == "anyone":
        return ""
    return gains_named(read.context(who).rules, plan.gains) or "Nothing"


def _rose(read: SeasonRead, who: SeenCharacter, plan: SeasonPlan) -> str:
    """Each score the season raised, as their experience has it less what they
    had since. Empty as above."""
    if who.standing == "anyone":
        return ""
    after = read.context(who).rules
    after = replace(
        after, character=_less(after.character, read.since[who.character.id])
    )
    before = replace(after, character=_less(after.character, plan.gains))
    rose = [
        f"{subject_label(after, gain.subject)} {was} \u2192 {now}"
        for gain in plan.gains
        if (was := subject_score(before, gain.subject))
        < (now := subject_score(after, gain.subject))
    ]
    return ", ".join(rose) or _NO_SCORES


def _less(character: Character, gains: Iterable[PlanGain]) -> Character:
    """The character without that experience, or as much of it as they have
    that wasn't given free."""
    for gain in gains:
        xp, of = gain.xp, gain.subject
        if of.ability_id is not None:
            held = ability_held(character, of.ability_id, of.detail)
            xp = min(xp, held.xp - held.granted_xp)
        character = add_experience(character, of, -xp)
    return character


type _Plans = Mapping[str, SeasonPlan]


def _past(
    saga: SagaReads, people: Iterable[SeenCharacter], seasons: Iterable[SeasonYear]
) -> dict[SeasonYear, _Plans]:
    """What each of `people` did with each of the seasons, by their id."""
    ids = {each.character.id for each in people}
    return {
        at: {
            plan.character_id: plan
            for stored in saga.season_plans(in_season=(at.year, at.season))
            if (plan := stored.record).applied and plan.character_id in ids
        }
        for at in seasons
    }


def _names(saga: SagaReads, viewer: Viewer, past: Iterable[_Plans]) -> dict[str, str]:
    plans = [plan for plans in past for plan in plans.values()]
    books = {
        each
        for plan in plans
        for each in (plan.book_id, plan.making_id, *plan.source_ids)
        if each
    }
    teachers = {plan.teacher_id for plan in plans if plan.teacher_id}
    return {each: name_of(saga, viewer, each, Book) for each in books} | {
        each: name_of(saga, viewer, each, Character)
        or known_by_name(viewer, saga, each)
        for each in teachers
    }


def _since(
    saga: SagaReads, people: Iterable[SeenCharacter], past: Mapping[SeasonYear, _Plans]
) -> dict[SeasonYear, dict[str, tuple[PlanGain, ...]]]:
    """What every season after each of those has given whoever the viewer plays
    or runs, by their id, if they did something planned with it."""
    found: dict[SeasonYear, dict[str, tuple[PlanGain, ...]]] = {at: {} for at in past}
    for who in people:
        seasons = [
            at
            for at, plans in past.items()
            if who.standing != "anyone"
            and (plan := plans.get(who.character.id))
            and not _is_default(who.character, plan)
        ]
        if not seasons:
            continue
        every = [
            each.record for each in saga.season_plans(character_id=who.character.id)
        ]
        for at in seasons:
            found[at][who.character.id] = tuple(
                gain
                for plan in every
                if order_of(when(plan)) > order_of(at)
                for gain in plan.gains
            )
    return found


def chapters_of(years: Collection[int]) -> tuple[YearsChapter, ...]:
    """A chapter for each of the years played, the last first. Counted from the
    first of them, every ten fold into one while another has begun, so no more
    than ten have a chapter each."""
    if not years:
        return ()
    played = sorted(set(years))
    first, last = played[0], played[-1]
    unfolded = first + (last - first) // DECADE * DECADE
    single = [each for each in reversed(played) if each >= unfolded]
    found = [YearsChapter(title=str(each), years=(each,)) for each in single]
    for start in range(unfolded - DECADE, first - 1, -DECADE):
        span = range(start, start + DECADE)
        if within := tuple(each for each in played if each in span):
            title = f"{start}\u2013{span[-1]}"
            found.append(YearsChapter(title=title, years=within, is_decade=True))
    return tuple(found)


def seasons_view(
    saga: SagaReads,
    viewer: Viewer,
    catalog: Catalog,
    *,
    year: int | None = None,
    downtime: DowntimeRun | None = None,
) -> SeasonsView:
    """The page turned to `year`, or to the last one played for None or for one
    in which nobody the viewer may read had a season. `downtime` is the last run
    the viewer asked for."""
    with saga.snapshot():
        info, panel = saga.info(), date_panel(saga, viewer)
        characters = readable(saga, Character, viewer)
        covenants = readable(saga, Covenant, viewer)
        now = season_of(info.date)
        played = seasons_over(saga, characters, now)
        years = {each.year for each in played}
        shown = year if year in years else max(years, default=None)
        known = {each.id for each in (*characters, *covenants)}
        people = tuple(characters_by_name(characters, viewer, known))
        past = _past(saga, people, [each for each in played if each.year == shown])
        names = _names(saga, viewer, past.values())
        since = _since(saga, people, past)
        stopped = downtime_stopped(saga, viewer, catalog, downtime)
    subtitle = f"{info.name}  \u00b7  {now}"
    return SeasonsView(
        saga_name=info.name,
        season=now.season,
        year=now.year,
        panel=panel,
        book_codes=catalog.codes,
        medallions=info.medallions,
        subtitle=subtitle,
        summary=Summary(
            title=info.name,
            subtitle=byline(info),
            facts=(
                Fact(
                    label="Covenants",
                    value=str(len(covenants_by_name(covenants, viewer, known))),
                ),
                Fact(label="Characters", value=str(len(people))),
            ),
        ),
        chapters=chapters_of(years),
        shown=shown,
        downtime_stopped=stopped,
        seasons=tuple(
            PlayedSeason(
                title=str(each.season),
                parts=tuple(part for of in SEASON_PARTS if (part := of(each))),
            )
            for each in (
                SeasonRead(
                    info=info,
                    catalog=catalog,
                    season=at,
                    people=people,
                    plans=plans,
                    names=names,
                    since=since[at],
                )
                for at, plans in past.items()
            )
        ),
    )
