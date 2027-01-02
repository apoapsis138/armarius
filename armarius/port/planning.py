"""What a character does with their seasons, as their sheet shows it: the one
under way, those ahead, and a calendar of every one that is planned or over.

Pattern: Read Model. Each season is worked out once and the three sections read
it; the acts name the forms of `plan_season`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import partial
from typing import Final

from ..calendarium import SeasonYear, next_season, order_of, season_of
from ..commands.season_work import plans_their_own, when
from ..records import (
    LAST_YEAR,
    MOST_YEARS_AHEAD,
    SEASONS,
    Activity,
    PlanGain,
    SeasonPlan,
)
from ..rules import (
    NO_TIME_LOST,
    RuleContext,
    activity_label,
    chosen_default,
    default_activity,
    has_days,
    subject_label,
    time_lost,
    within_year,
)
from ..store import Stored
from .forms import Act
from .plan_season import (
    WORK_OWED,
    DefaultPlanForm,
    DropSeasonForm,
    EditSeasonForm,
    PlanSeasonForm,
    last_before,
    work_owed,
)
from .season_plans import PlannedSeason, PlansRead, drawn, drawn_plans
from .season_questions import SORTS
from .sheet import (
    Entry,
    Fact,
    Remark,
    SeasonMark,
    Section,
    SectionView,
    SeenContext,
    Summary,
)
from .subject import Subject
from .teaching_requests import ShownRequest

#: How many seasons to come are shown, whether or not anything is planned.
_SHOWN_AHEAD: Final = 3
_UNPLANNED, _NOWHERE = "Nothing planned", "—"
_PLAN, _EDIT, _DROP = "Plan", "Edit", "Drop"
_SAME, _DEFAULT = "Same as Last Season", "Default Plan"
_ONLY_STORYGUIDE: Final = "Only their storyguide can drop this plan."
_NONE_BEFORE: Final = "They have done nothing yet that could be done again."


@dataclass(frozen=True, slots=True)
class _Season:
    """One season, with what is planned or was done, or the default; neither of
    an idle one."""

    at: SeasonYear
    plan: PlannedSeason | None = None
    default: PlannedSeason | None = None
    #: How many days of it they are away for, if nothing is planned.
    unplanned_away: int = 0

    @property
    def spent(self) -> PlannedSeason | None:
        return self.plan or self.default

    def is_kept(self, standing: str) -> bool:
        """Whether whoever plans it may not drop it, as their storyguide has said
        that they are away."""
        plan = self.plan
        return (
            standing == "player"
            and plan is not None
            and plan.days_away > 0
            and not plan.applied
        )


@dataclass(frozen=True, slots=True)
class _Seasons:
    """Every season of theirs the sheet shows, in order."""

    context: RuleContext
    character_id: str
    standing: str
    now: SeasonYear
    plans: tuple[SeasonPlan, ...]
    planned: tuple[PlannedSeason, ...]
    this: _Season
    ahead: tuple[_Season, ...]
    #: Whom they wait on to teach them this season, and what.
    waiting_on: str


def _read(
    viewed: SeenContext, read: PlansRead, made: tuple[ShownRequest, ...]
) -> _Seasons:
    context, who = viewed.rules, viewed.character
    now = season_of(viewed.saga.date)
    planned = drawn_plans(viewed, read)
    by_season = {each.season: each for each in planned}
    idle = plans_their_own(who) or viewed.standing == "anyone" or not has_days(who)
    first = None if idle else default_activity(context)
    plans = [each.record for each in read.plans]
    away = {
        when(each.record): each.record.days_away
        for each in read.plans
        if each.record.activity is None
    }

    def at(season: SeasonYear) -> _Season:
        if plan := by_season.get(season):
            return _Season(season, plan=plan)
        days = away.get(season, 0)
        lost = time_lost(who, season, days)
        there = within_year(context, season, plans)
        as_ever = idle or (there is context and lost == NO_TIME_LOST)
        usual = first if as_ever else default_activity(there, lost)
        if usual is None:
            return _Season(season, unplanned_away=days)
        made = SeasonPlan(
            id="",
            character_id=who.id,
            year=season.year,
            season=season.season,
            activity=usual,
            days_away=days,
        )
        plans.append(made)
        around = replace(read, around={**read.around, made.id: there})
        given = drawn(viewed, around, Stored(made, 0), usual)
        default = replace(given, place=read.home)
        return _Season(season, default=default, unplanned_away=days)

    ahead: list[SeasonYear] = []
    season = now
    while len(ahead) < _SHOWN_AHEAD and (season := next_season(season)).year <= (
        LAST_YEAR
    ):
        ahead.append(season)
    last = order_of(season)
    ahead += (each for each in by_season if order_of(each) > last)
    return _Seasons(
        context=context,
        character_id=who.id,
        standing=viewed.standing,
        now=now,
        plans=tuple(each.record for each in read.plans),
        planned=planned,
        this=at(now),
        ahead=tuple(at(each) for each in ahead),
        waiting_on="; ".join(
            f"{each.teacher}: {each.subject}"
            for each in made
            if each.status == "waiting" and each.season == now
        ),
    )


def _subjects(context: RuleContext, activity: Activity) -> str:
    return ", ".join(subject_label(context, each) for each in activity.subjects)


def gains_named(
    context: RuleContext,
    gained: tuple[PlanGain, ...],
    *,
    named: bool = True,
    by_die: bool = False,
) -> str:
    """ "+1 xp, +1 xp", or "Latin +1 xp, Magic Theory +1 xp". What is still to be
    settled `by_die` is "Ignem about +6 xp"."""
    about = "about " if by_die else ""
    return ", ".join(
        f"{subject_label(context, each.subject)} {about}+{each.xp} xp"
        if named
        else f"{about}+{each.xp} xp"
        for each in gained
    )


def _gives(context: RuleContext, spent: PlannedSeason, *, named: bool = True) -> str:
    return gains_named(context, spent.gained, named=named, by_die=spent.is_by_die)


def _called(season: _Season) -> str:
    """What is done with it, as a default says that it is one."""
    if season.spent is None:
        return _UNPLANNED
    label = activity_label(season.spent.activity.name)
    return f"Default: {label}" if season.default else label


def _this_season(all_of: _Seasons, _: Subject, view: SectionView) -> SectionView:
    season, context = all_of.this, all_of.context
    facts = [("Activity", _called(season))]
    if all_of.waiting_on and not season.plan:
        if not season.default:
            facts = [("Activity", "No plan yet")]
        facts.append(("Waiting on", all_of.waiting_on))
    if spent := season.spent:
        gained = _gives(context, spent, named=not season.default)
        after = len(facts) + 1
        gives = "Gave" if spent.applied else "Would give"
        about = _subjects(context, spent.activity)
        facts += [
            *([("Subject", about)] if about else []),
            (gives, f"✘ {spent.problem}" if spent.problem else gained or _NOWHERE),
            ("Place", spent.place or _NOWHERE),
        ]
        for label, of in (("Book", spent.book), ("Teacher", spent.teacher)):
            if of:
                facts.insert(after, (label, of))
    if all_of.standing != "anyone":
        if season.default:
            facts.append(("Set by", _set_by(context, season, season.default.activity)))
        else:
            facts.append((WORK_OWED, work_owed(context, season.at.year, whose=True)))
        if season.unplanned_away or season.is_kept(all_of.standing):
            facts.append(("Days away", _days_away(season, all_of.standing)))
    first, *rest = (Entry(key=each[0], cells=each) for each in facts)
    if season.plan:
        first = replace(first, season=_mark(season.plan))
    return replace(
        view,
        title=f"This Season ({season.at})",
        entries=(first, *rest),
        acts=(*_acts(all_of, season), *_default_act(all_of)),
    )


def _set_by(context: RuleContext, season: _Season, default: Activity) -> str:
    lost = time_lost(context.character, season.at, season.unplanned_away)
    if context.character.default_plan == default:
        return "Their own default"
    saga_s = chosen_default(context, lost) == default
    return "The saga's default" if saga_s else "As the rules suggest"


def _acts(all_of: _Seasons, season: _Season) -> tuple[Act, ...]:
    """What the viewer may do with that season."""
    if all_of.standing == "anyone" or not has_days(all_of.context.character):
        return ()
    who, at, same = all_of.character_id, season.at, _same(all_of, season.at)
    if season.plan is None:
        plan = PlanSeasonForm(character_id=who, season=at)
        return Act(label=_PLAN, form=plan, in_full=f"Plan {at}"), same
    if season.plan.applied:
        return ()
    return (
        Act(
            label=_EDIT,
            form=EditSeasonForm(character_id=who, season=at),
            in_full=f"Edit {at}",
        ),
        Act(
            label=_DROP,
            form=DropSeasonForm(character_id=who, season=at),
            in_full=f"Drop {at}",
            intent="take_off",
            why_not=_ONLY_STORYGUIDE if season.is_kept(all_of.standing) else "",
        ),
        same,
    )


def _same(all_of: _Seasons, at: SeasonYear) -> Act:
    return Act(
        label=_SAME,
        form=PlanSeasonForm(character_id=all_of.character_id, season=at, repeats=True),
        in_full=f"{_SAME}, for {at}",
        why_not="" if last_before(at, all_of.plans) else _NONE_BEFORE,
    )


def _default_act(all_of: _Seasons) -> tuple[Act, ...]:
    if all_of.standing != "storyguide" or not has_days(all_of.context.character):
        return ()
    return (
        Act(label=_DEFAULT, form=DefaultPlanForm(character_id=all_of.character_id)),
    )


def _seasons_ahead(all_of: _Seasons, _: Subject, view: SectionView) -> SectionView:
    context = all_of.context
    listed: list[Entry] = []
    for season in all_of.ahead:
        spent = season.spent
        cells = (str(season.at), _called(season), "", "", _NOWHERE)
        if spent:
            subjects = _subjects(context, spent.activity)
            cells = (
                str(season.at),
                _called(season),
                f"✘ {spent.problem}" if spent.problem else subjects,
                # Who teaches or makes a book learns something else than that is on.
                _gives(
                    context,
                    spent,
                    named=bool(spent.activity.exposure) or spent.activity.makes_book,
                ),
                spent.place or _NOWHERE,
            )
        listed.append(
            Entry(
                key=str(season.at),
                cells=cells,
                details=_details(context, season, all_of.standing),
                acts=_acts(all_of, season),
            )
        )
    view = replace(view, entries=tuple(listed))
    free = _first_free(all_of)
    if free is None or not (acts := _acts(all_of, _Season(free))):
        return view
    plan, same = acts
    return replace(view, acts=(plan,), entry_acts=(_EDIT, _DROP), then=(same,))


def _first_free(all_of: _Seasons) -> SeasonYear | None:
    """The first season ahead with nothing planned."""
    planned = {each.season for each in all_of.planned}
    season = next_season(all_of.now)
    while season in planned:
        season = next_season(season)
    last = min(all_of.now.year + MOST_YEARS_AHEAD, LAST_YEAR)
    return season if season.year <= last else None


def _days_away(season: _Season, standing: str) -> str:
    """How many days of it they are away, and whether that keeps its plan; empty
    for none."""
    away = season.plan.days_away if season.plan else season.unplanned_away
    days = str(away or "")
    return f"{days}. {_ONLY_STORYGUIDE}" if season.is_kept(standing) else days


def _details(context: RuleContext, season: _Season, standing: str) -> Summary:
    """All of that season, for the Inspector."""
    spent = season.spent
    if spent is None:
        days = _days_away(season, standing)
        facts = (Fact(label="Days away", value=days),) if days else ()
        return Summary(title=str(season.at), subtitle=_UNPLANNED, facts=facts)
    said = _called(season)
    gained = _gives(context, spent)
    facts = (
        ("Subject", _subjects(context, spent.activity)),
        ("Book", spent.book),
        ("Teacher", spent.teacher),
        ("Gave" if spent.applied else "Would give", gained),
        ("Place", spent.place),
        ("Until", f"a score of {spent.goal}" if spent.goal else ""),
        ("Days away", _days_away(season, standing)),
    )
    cited = context.catalog.cite(SORTS[spent.activity.name].citation)
    excused = ("It counts as work they owe.",) if spent.work_excused else ()
    notes = (spent.lost, *excused)
    label = activity_label(spent.activity.name)
    return Summary(
        title=str(season.at),
        subtitle=said if spent.applied or season.default else f"{said} · Planned",
        facts=tuple(Fact(label=each, value=value) for each, value in facts if value),
        remarks=(Remark(mark="✘", words=spent.problem),) if spent.problem else (),
        description=" ".join(filter(None, notes)),
        note=f"{cited}: {label}.",
    )


def _calendar(all_of: _Seasons, _: Subject, view: SectionView) -> SectionView:
    """The newest year first, and its seasons in order."""
    latest_first = sorted(
        all_of.planned,
        key=lambda each: (-each.season.year, SEASONS.index(each.season.season)),
    )
    return replace(
        view,
        entries=tuple(
            _marked(all_of.context, each, all_of.standing) for each in latest_first
        ),
    )


def _marked(context: RuleContext, plan: PlannedSeason, standing: str) -> Entry:
    label = activity_label(plan.activity.name)
    xp = sum(each.xp for each in plan.gained)
    about = "about " if plan.is_by_die else ""
    return Entry(
        key=str(plan.season),
        cells=(
            str(plan.season),
            f"✘ {label}" if plan.problem else label,
            _subjects(context, plan.activity)
            if plan.problem
            else f"{about}+{xp} xp"
            if xp
            else "",
        ),
        details=_details(context, _Season(plan.season, plan=plan), standing),
        season=_mark(plan),
    )


def _mark(plan: PlannedSeason) -> SeasonMark:
    return SeasonMark(
        season=plan.season.season,
        year=plan.season.year,
        kind=SORTS[plan.activity.name].kind,
        planned=not plan.applied,
    )


_READS: Final = ("default_plan", "play_state", "dead_on")


def _filled_later(context: SeenContext) -> tuple[Entry, ...]:
    return ()


#: The Planning chapter's sections by key. What they list takes more of the saga
#: than the character, so `planning_added` fills them.
PLANNING: Final[dict[str, Section]] = {
    "this_season": Section(
        title="This Season",
        columns=("Fact", "Value"),
        reads=_READS,
        entries=_filled_later,
        given=lambda context: has_days(context.character),
    ),
    "seasons_ahead": Section(
        title="Seasons Ahead",
        columns=("Season", "Activity", "Subject", "Would give", "Place"),
        reads=_READS,
        entries=_filled_later,
        given=lambda context: has_days(context.character),
    ),
    "seasons": Section(
        title="Seasons",
        columns=("Season", "Activity", "Would give"),
        reads=_READS,
        entries=_filled_later,
        empty="No season has been planned yet.",
        given=lambda context: context.character.play_state == "In Play",
    ),
}


def planning_added(
    viewed: SeenContext, read: PlansRead, made: tuple[ShownRequest, ...]
) -> dict[str, Callable[[Subject, SectionView], SectionView]]:
    """What fills each of `PLANNING`, from the plans as the viewer has them and the
    requests to be taught that the character has `made`."""
    all_of = _read(viewed, read, made)
    return {
        "this_season": partial(_this_season, all_of),
        "seasons_ahead": partial(_seasons_ahead, all_of),
        "seasons": partial(_calendar, all_of),
    }
