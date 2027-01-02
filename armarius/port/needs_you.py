"""What waits for somebody at the table before their saga goes on: seasons with
no plan, plans that can't happen, Adventures with no Source Quality, requests to be
taught, Recovery rolls and days away to settle. It is gathered afresh each time it
is shown, and never saved.

Pattern: Strategy, as a plain tuple of functions. Whatever else may wait adds a
source to `NEEDS_YOU_SOURCES`, and the page that lists them stays as it is.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Final

from ..calendarium import SeasonYear, season_of
from ..catalog import Catalog
from ..commands import LacksPlan, asked_for, lacking_plans, status_between
from ..commands.season_work import order_of
from ..records import Character, SagaInfo, SeasonPlan, TeachingRequest
from ..rules import (
    NO_AURA,
    NOT_GIVEN,
    RuleContext,
    has_days,
    is_incapacitated,
    recoveries_due,
    time_lost,
)
from ..seats import SeenCharacter, Viewer, readable
from ..store import SagaReads
from .almanac import full_date
from .creation import called, characters_by_name
from .forms import Act
from .health_forms import wound_named
from .identity import TYPE_NAMES
from .plan_season import EditSeasonForm, PlanSeasonForm
from .recovery_forms import RecoveryRollForm
from .sheet import Entry, SectionView
from .teaching_requests import request_act, to_teach

_ROLL: Final = "Roll Recovery"
_NO_PLAN: Final = "No plan"
_NO_QUALITY: Final = "No Source Quality"


@dataclass(frozen=True, slots=True, kw_only=True)
class NeedsYouRow:
    character_id: str
    #: Name, type and why, with what settles it if the viewer may.
    entry: Entry


@dataclass(frozen=True, slots=True, kw_only=True)
class NeedsYouGroup:
    key: str
    title: str
    rows: tuple[NeedsYouRow, ...]
    columns: tuple[str, ...] = ("Name", "Kind", "Why")

    @property
    def listed(self) -> SectionView:
        return SectionView(
            key=self.key,
            title=self.title,
            columns=self.columns,
            entries=tuple(each.entry for each in self.rows),
        )


@dataclass(frozen=True, slots=True)
class WaitingRead:
    """What the sources look through, as one viewer may have it. A source names
    and counts only who is in `people`."""

    info: SagaInfo
    #: Everyone the viewer runs or plays, by name.
    people: tuple[SeenCharacter, ...]
    #: Each the season now ending waits for whom the viewer is told of.
    lacking: tuple[LacksPlan, ...]
    #: What each of `people` has planned for that season, by their id.
    plans: Mapping[str, SeasonPlan]
    #: Everyone the viewer may know of, by id.
    known: Mapping[str, SeenCharacter]
    #: Every request to be taught that waits and that the viewer may read.
    requests: tuple[TeachingRequest, ...]
    catalog: Catalog

    @property
    def season(self) -> SeasonYear:
        return season_of(self.info.date)


#: One thing that may wait for somebody; a group with no rows isn't shown.
type NeedsYouSource = Callable[[WaitingRead], NeedsYouGroup]


def _row(
    who: SeenCharacter, why: str, act: Act | None, *, key: str = ""
) -> NeedsYouRow:
    character = who.character
    entry = Entry(
        key=key or character.id,
        cells=(called(who), TYPE_NAMES[character.type], why),
        acts=(act,) if act else (),
    )
    return NeedsYouRow(character_id=character.id, entry=entry)


def _plan(who: SeenCharacter, season: SeasonYear, *, again: bool) -> Act | None:
    """What plans their season, or `again` changes its plan, for whoever may."""
    if not _is_theirs(who):
        return None
    label, form = ("Edit", EditSeasonForm) if again else ("Plan", PlanSeasonForm)
    return Act(
        label=label,
        form=form(character_id=who.character.id, season=season),
        in_full=f"{label} {season} for {called(who)}",
    )


def _unplanned(read: WaitingRead, why: str) -> tuple[NeedsYouRow, ...]:
    return tuple(
        _row(who, why, _plan(who, read.season, again=False))
        for each in read.lacking
        if not each.problem and (who := read.known.get(each.character_id))
    )


def _no_plan(read: WaitingRead) -> NeedsYouGroup:
    rows = _unplanned(read, f"Nothing planned for {read.season}")
    return NeedsYouGroup(key="no_plan", title="No plan", rows=rows)


def _cant_happen(read: WaitingRead) -> NeedsYouGroup:
    return NeedsYouGroup(
        key="cant_happen",
        title="A plan that can't happen",
        rows=tuple(
            _row(
                who,
                f"✘ {each.doing}: {each.problem}",
                _plan(who, read.season, again=True),
            )
            for each in read.lacking
            if each.problem
            and not each.lacks_quality
            and (who := read.known.get(each.character_id))
        ),
    )


def _not_given(read: WaitingRead, why: str) -> tuple[NeedsYouRow, ...]:
    return tuple(
        _row(who, why, _plan(who, read.season, again=True))
        for each in read.lacking
        if each.lacks_quality and (who := read.known.get(each.character_id))
    )


def _no_quality(read: WaitingRead) -> NeedsYouGroup:
    """Whoever the season doesn't wait for is here too, as they don't go on the
    Adventure without its number."""
    waited_for = {each.character_id for each in read.lacking}
    others = (
        _row(who, NOT_GIVEN.words, _plan(who, read.season, again=True))
        for who in read.people
        if who.character.id not in waited_for
        and has_days(who.character)
        and not is_incapacitated(who.character)
        and (plan := read.plans.get(who.character.id))
        and _is_adventure(plan)
        and plan.source_quality is None
        and not plan.applied
    )
    rows = (*_not_given(read, NOT_GIVEN.words), *others)
    return NeedsYouGroup(key="no_quality", title=_NO_QUALITY, rows=_by_name(rows))


def _is_adventure(plan: SeasonPlan) -> bool:
    return plan.activity is not None and plan.activity.name == "adventure"


def _by_name(rows: tuple[NeedsYouRow, ...]) -> tuple[NeedsYouRow, ...]:
    return tuple(sorted(rows, key=lambda each: each.entry.cells[0].casefold()))


def _teaching_requests(read: WaitingRead) -> NeedsYouGroup:
    return NeedsYouGroup(
        key="teaching_requests",
        title="Teaching requests",
        columns=("Asked by", "To teach", "Season", "Asked of"),
        rows=tuple(
            _asked(read, each, student, teacher)
            for each in sorted(read.requests, key=lambda x: order_of(asked_for(x)))
            if (student := read.known.get(each.student_id))
            and (teacher := read.known.get(each.teacher_id or ""))
            and _is_theirs(teacher)
        ),
    )


def _asked(
    read: WaitingRead,
    request: TeachingRequest,
    student: SeenCharacter,
    teacher: SeenCharacter,
) -> NeedsYouRow:
    context = RuleContext(
        saga=read.info, character=student.character, aura=NO_AURA, catalog=read.catalog
    )
    subject, season = to_teach(context, request.activity), str(asked_for(request))
    cells = (called(student), subject, season, called(teacher))
    return NeedsYouRow(
        character_id=student.character.id,
        entry=Entry(
            key=request.id,
            cells=cells,
            acts=(
                request_act(request, "Accept", f"Accept: {', '.join(cells)}"),
                request_act(request, "Decline", f"Decline: {', '.join(cells)}"),
            ),
        ),
    )


def _recovery(read: WaitingRead) -> NeedsYouGroup:
    return NeedsYouGroup(
        key="recovery",
        title="A recovery roll waiting",
        rows=tuple(
            _row(
                who,
                f"{wound_named(who.character, wound)}: roll due {full_date(when)}",
                Act(
                    label=_ROLL,
                    form=RecoveryRollForm(
                        character_id=who.character.id, wound_id=wound.id
                    ),
                    in_full=f"{_ROLL} for {called(who)}",
                ),
                key=f"{who.character.id} {wound.id}",
            )
            for who in read.people
            for when, wound in recoveries_due(who.character)
            if when <= read.info.date
        ),
    )


def _days_away(read: WaitingRead) -> NeedsYouGroup:
    season = read.season
    return NeedsYouGroup(
        key="days_away",
        title="Days away to settle",
        rows=tuple(
            _row(
                who,
                f"{plan.days_away} day{'s' * (plan.days_away != 1)} away: an "
                "Adventure, or a shortened season",
                _plan(who, season, again=plan.activity is not None),
            )
            for who in read.people
            if (plan := read.plans.get(who.character.id))
            and _is_to_settle(who.character, plan, season)
        ),
    )


def _is_to_settle(who: Character, plan: SeasonPlan, season: SeasonYear) -> bool:
    """Whether they were away long enough to lose a month of it, with the days
    they were hurt, and nobody has said since what comes of that (DE p. 379).
    Going on an Adventure says it."""
    return (
        not plan.applied
        and not _is_adventure(plan)
        and 0 < plan.days_away != plan.days_away_settled
        and has_days(who)
        and time_lost(who, season, plan.days_away).months > 0
    )


def _is_theirs(who: SeenCharacter) -> bool:
    return who.standing != "anyone"


#: What a season can't end without, first.
NEEDS_YOU_SOURCES: Final[tuple[NeedsYouSource, ...]] = (
    _no_plan,
    _cant_happen,
    _no_quality,
    _teaching_requests,
    _recovery,
    _days_away,
)


def needs_you(
    saga: SagaReads, viewer: Viewer, catalog: Catalog
) -> tuple[NeedsYouGroup, ...]:
    """All that waits for `viewer`, each group with something in it: for a player
    of their own characters alone, and for a storyguide of whoever they run and
    everyone the season waits for."""
    read = _read(saga, viewer, catalog, everyone=viewer.role == "storyguide")
    return tuple(group for each in NEEDS_YOU_SOURCES if (group := each(read)).rows)


def still_to_plan(saga: SagaReads, viewer: Viewer, catalog: Catalog) -> NeedsYouGroup:
    """Each the season now ending waits for, whoever plays them, by name."""
    read = _read(saga, viewer, catalog, everyone=True)
    rows = (
        *_unplanned(read, _NO_PLAN),
        *_cant_happen(read).rows,
        *_not_given(read, _NO_QUALITY),
    )
    return NeedsYouGroup(
        key="still_to_plan",
        title="Still to Plan",
        rows=_by_name(rows),
    )


def first_to_plan(
    saga: SagaReads, viewer: Viewer, catalog: Catalog
) -> tuple[str, Act | None] | None:
    """Who by name is the first the season now ending waits for, with what
    settles it if the viewer may; None if it waits for nobody."""
    rows = still_to_plan(saga, viewer, catalog).rows
    if not rows:
        return None
    name, _, why = rows[0].entry.cells
    said = {
        _NO_PLAN: f"{name} has no plan",
        _NO_QUALITY: f"{name}'s Adventure has no Source Quality",
    }.get(why, f"{name}'s plan can't happen")
    return said, next(iter(rows[0].entry.acts), None)


def _read(
    saga: SagaReads, viewer: Viewer, catalog: Catalog, *, everyone: bool
) -> WaitingRead:
    with saga.snapshot():
        info = saga.info()
        now = season_of(info.date)
        characters = readable(saga, Character, viewer)
        lacking = lacking_plans(saga, catalog)
        requests = readable(saga, TeachingRequest, viewer)
        plans = {
            each.record.character_id: each.record
            for each in saga.season_plans(in_season=(now.year, now.season))
        }
    # Judged by the whole record, since a viewer's own copy of one may leave out
    # whether the players know of them.
    whole = {each.id: each for each in characters}
    requests = [
        each
        for each in requests
        if status_between(
            each, now, whole.get(each.student_id), whole.get(each.teacher_id or "")
        )
        == "waiting"
    ]
    seen = characters_by_name(characters, viewer, {each.id for each in characters})
    people = tuple(each for each in seen if _is_theirs(each))
    theirs = {each.character.id for each in people}
    return WaitingRead(
        info=info,
        people=people,
        lacking=tuple(
            each for each in lacking if everyone or each.character_id in theirs
        ),
        plans={who: plan for who, plan in plans.items() if who in theirs},
        known={each.character.id: each for each in seen},
        requests=tuple(requests),
        catalog=catalog,
    )
