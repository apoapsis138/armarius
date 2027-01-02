"""The steps of the Creation Worksheet that are planned season by season: the switch
that says so, and each season, folded into its year (DE p. 55).

Pattern: Read Model, as the Worksheet is. Every season is worked out once for all
the steps.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from itertools import groupby
from typing import Final

from ..calendarium import SeasonYear, next_season
from ..catalog import Catalog, CreationStage
from ..commands import plans_before, sources_for
from ..commands.creation_replay import reader_of
from ..records import UNNAMED, Activity, Book, Character, Place, SeasonPlan
from ..rules import (
    SEASON_BY_SEASON_CITATION,
    RuleContext,
    SeasonBefore,
    activity_label,
    apprenticeship_stage,
    begins_at,
    count,
    deficiencies,
    is_by_seasons,
    is_theirs,
    seasons_before,
    step_at,
    step_planned,
    subject_label,
)
from ..seats import Viewer, seen
from ..store import SagaReads
from .forms import Act
from .parens import parens_told
from .plan_before import (
    DropBeforeForm,
    PlanBeforeForm,
    SeasonBySeasonForm,
    about,
    hidden_parens,
    levels_learnt,
    why_not_by_seasons,
)
from .season_plans import typed_source
from .season_questions import SORTS
from .sheet import Entry, Fact, Group, Remark, SectionView, Summary
from .subject import Subject

BY_SEASONS: Final = "Season by season"
COLUMNS: Final = ("Year", "Age", "Activity", "Subject", "Gain")
_NOTHING: Final = "-"
_NO_MASTER: Final = "Nothing from the master"


@dataclass(frozen=True, slots=True, kw_only=True)
class StepSeasons:
    """Whether a step is planned season by season, and the seasons it has."""

    is_on: bool
    #: What switches it over.
    switch: Act
    #: The page of the rule, as it is printed.
    cited: str
    #: From when to when its seasons are, and how many.
    span: str = ""
    #: Each year as a group of its seasons, and as an entry with the same key. None
    #: where it has no seasons.
    listed: SectionView | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SeasonsRead:
    """Their seasons before play as whoever asks may read them. It reads no saga."""

    plans: tuple[SeasonPlan, ...]
    spent: tuple[SeasonBefore, ...]
    #: What each teacher, book and church that the viewer may know of is called.
    names: dict[str, str]
    #: Who trained them, as far as the viewer may know.
    parens: str = ""
    #: Any of those named that the viewer can't read, and is told no more of.
    hidden: frozenset[str] = frozenset()

    def knows(self, done: SeasonBefore) -> bool:
        """Whether the viewer may read all it came from."""
        return _source(self, done.plan)[1]


def seasons_read(
    saga: SagaReads, viewer: Viewer, found: Subject, catalog: Catalog
) -> SeasonsRead:
    """There are none for a life planned by stages, whose lived seasons are all of
    play."""
    with saga.snapshot():
        plans = plans_before(saga, found.character.id)
        if found.character.seasons_start_age is None:
            return SeasonsRead(plans=tuple(plans), spent=(), names={})
        sources = sources_for(saga, found.context, reader_of(found.character))
        plans = sources.planned()
        parens = parens_told(saga, viewer, found.character, catalog)
        hidden = hidden_parens(saga, viewer, found.character.id)
        names = dict.fromkeys(hidden, parens)
        used = [(each.teacher_id, each.book_id, each.place_id) for each in plans]
        for record_id in {each for of in used for each in of if each}:
            known = seen(viewer, saga, record_id)
            match known and known.record:
                case Character(name=name) | Place(name=name) | Book(title=name):
                    names[record_id] = name or UNNAMED
                case _:
                    pass
        spent = tuple(seasons_before(found.context, plans, sources.place))
    return SeasonsRead(
        plans=tuple(plans), spent=spent, names=names, parens=parens, hidden=hidden
    )


def step_seasons(
    found: Subject, read: SeasonsRead, stage: CreationStage, shown: Iterable[str]
) -> StepSeasons | None:
    """Those of the step of `stage`, where `shown` are the ids of the stages that
    have a step; None if it isn't planned so, nor may be."""
    context = found.context
    is_on = _is_on(context, stage)
    begins = begins_at(context, stage)
    spent = _of_step(found, read, stage, [*shown])
    if not is_on and (begins is None or not is_theirs(context, stage)):
        return None
    start = None if is_on else begins
    asks_age = bool(
        start is not None and stage.follows and context.character.type == "magus"
    )
    switch = Act(
        label=BY_SEASONS,
        form=SeasonBySeasonForm(
            character_id=found.character.id, start_age=start, asks_age=asks_age
        ),
        in_full=f"{BY_SEASONS}: {stage.label()}",
        why_not=why_not_by_seasons(found, [*read.plans], start),
    )
    made = StepSeasons(
        is_on=is_on,
        switch=switch,
        cited=context.catalog.cite(SEASON_BY_SEASON_CITATION),
    )
    born = found.character.year_of_birth
    if not spent or born is None:
        return made
    first, after = spent[0].season, next_season(spent[-1].season)
    span = f"Age {first.year - born} in {first} to {after}: "
    span += f"{count(len(spent), 'season')}."
    if read.parens and begins is not None and stage == apprenticeship_stage(context):
        span = f"Apprentice to {read.parens} from Spring {born + begins}."
    return replace(
        made,
        span=span,
        listed=_listed(found, read, stage, spent, born),
    )


def _is_on(context: RuleContext, stage: CreationStage) -> bool:
    return is_by_seasons(context, stage) or step_planned(context) == stage


def _of_step(
    found: Subject, read: SeasonsRead, stage: CreationStage, shown: list[str]
) -> list[SeasonBefore]:
    """The seasons of that step. Those of a stage with no step of its own are the
    first step's that is planned so."""
    context, born = found.context, found.character.year_of_birth
    if born is None:
        return []
    stages = context.catalog.creation_stages
    other = next(
        (each.id for each in stages if each.id in shown and _is_on(context, each)),
        "",
    )

    def of(year: int) -> str:
        at = step_at(context, year - born)
        return at.id if at and at.id in shown else other

    by_year = {year: of(year) for year in {each.season.year for each in read.spent}}
    return [each for each in read.spent if by_year[each.season.year] == stage.id]


def _listed(
    found: Subject,
    read: SeasonsRead,
    stage: CreationStage,
    spent: list[SeasonBefore],
    born: int,
) -> SectionView:
    entries: list[Entry] = []
    groups: list[Group] = []
    lived = any(each.plan and each.plan.applied for each in spent)
    trains = not lived and stage == apprenticeship_stage(found.context)
    for year, those in groupby(spent, key=lambda each: each.season.year):
        seasons = [*those]
        groups.append(Group(key=str(year), title=str(year)))
        alone = trains and not any(each.is_from_master for each in seasons)
        entries.append(_year(found, seasons, year, year - born, alone=alone))
        entries += (_season(found, read, each) for each in seasons)
    return SectionView(
        key=f"seasons:{stage.id}",
        title=f"{stage.label()}: {BY_SEASONS}",
        columns=COLUMNS,
        numeric_columns=("Age", "Gain"),
        entries=tuple(entries),
        groups=tuple(groups),
        entry_acts=("Edit", "Drop"),
    )


def _about(found: Subject, done: SeasonBefore) -> list[str]:
    return about(found.context, done.activity) if done.activity else []


def _year(
    found: Subject,
    seasons: list[SeasonBefore],
    year: int,
    at_age: int,
    *,
    alone: bool,
) -> Entry:
    """One of an apprentice's that is `alone` has no season from their master, as
    each should (DE p. 270)."""
    did = Counter(_did(each.activity) for each in seasons if each.activity)
    subjects = dict.fromkeys(name for each in seasons for name in _about(found, each))
    xp = sum(gain.xp for each in seasons for gain in each.gains)
    levels = sum(map(levels_learnt, seasons))
    activities = ", ".join(f"{name} x{times}" for name, times in did.items())
    if alone and not any(each.plan for each in seasons):
        activities = _NO_MASTER
    return Entry(
        key=str(year),
        cells=(
            str(year),
            str(at_age),
            activities or _NOTHING,
            ", ".join(subjects),
            _gain(xp, levels),
        ),
        is_broken=any(each.problem for each in seasons),
        is_advised=alone,
        details=Summary(
            title=str(year),
            subtitle=f"Age {at_age}",
            facts=(
                Fact(label="Activities", value=activities or _NOTHING),
                Fact(label="Experience", value=str(xp)),
            ),
            remarks=(Remark(mark="☞", words=f"{_NO_MASTER}."),) if alone else (),
        ),
    )


def _season(found: Subject, read: SeasonsRead, done: SeasonBefore) -> Entry:
    plan, at = done.plan, done.season
    label = _did(done.activity) if done.activity else "Nothing"
    source, knows = _source(read, plan)
    said = label
    if plan is None:
        said = f"{label} (default)" if done.activity else label
    elif source:
        said = f"{label}: {source}"
    elif done.activity and done.activity.what:
        said = f"{label}: {done.activity.what}"
    xp = sum(each.xp for each in done.gains)
    opens = done.activity and done.activity.name == "opening_the_arts" and not xp
    lesson = done.context.lesson if opens and knows and not done.is_wasted else None
    gain = "0" if opens and not done.is_wasted else _gain(xp, levels_learnt(done))
    return Entry(
        key=str(at),
        group=str(at.year),
        cells=(at.season, "", said, ", ".join(_about(found, done)), gain),
        alone=str(at),
        is_broken=bool(done.problem),
        is_advised=bool(lesson and deficiencies(found.context, lesson)),
        details=_details(found, done, said, knows=knows),
        acts=_acts(found, done, at),
    )


def _did(activity: Activity) -> str:
    """Whoever opens another's Arts or teaches them spells is teaching."""
    return activity_label("teaching" if activity.is_given else activity.name)


def _gain(xp: int, levels: int) -> str:
    """What was learnt, as "9", "20 levels" or both."""
    each = [str(xp)] if xp else []
    return ", ".join([*each, count(levels, "level")] if levels else each) or _NOTHING


def _source(read: SeasonsRead, plan: SeasonPlan | None) -> tuple[str, bool]:
    """What they learnt from or worshipped at is called, and whether the viewer
    may read it."""
    if plan is None:
        return "", True
    if typed := "".join(typed_source(plan)):
        return typed, True
    if plan.gains_kept is not None:
        return read.parens, True
    had = [each for each in (plan.teacher_id, plan.book_id, plan.place_id) if each]
    named = [read.names[each] for each in had if each in read.names]
    knows = len(named) == len(had) and read.hidden.isdisjoint(had)
    return ", ".join(named), knows


def _details(found: Subject, done: SeasonBefore, said: str, *, knows: bool) -> Summary:
    """One who `knows` may read whatever it came from."""
    context, problem = found.context, done.told(knows_source=knows)
    gained = ", ".join(
        f"{subject_label(context, each.subject)} +{each.xp} xp" for each in done.gains
    )
    learnt = levels_learnt(done)
    gives = gained or (count(learnt, "level") if learnt else "")
    facts = (("Subject", ", ".join(_about(found, done))), ("Gives", gives))
    note = ""
    if done.activity:
        cited = context.catalog.cite(SORTS[done.activity.name].citation)
        note = f"{cited}: {_did(done.activity)}."
    return Summary(
        title=str(done.season),
        subtitle=said,
        facts=tuple(Fact(label=each, value=value) for each, value in facts if value),
        remarks=(Remark(mark="✘", words=problem),) if problem else (),
        note=f"{note} {done.told_fewer(knows_source=knows)}".strip(),
    )


def _acts(found: Subject, done: SeasonBefore, at: SeasonYear) -> tuple[Act, ...]:
    """Nothing is planned again once it is lived, and a lesson they give an
    apprentice is planned for the apprentice."""
    who, plan = found.character.id, done.plan
    if plan and (plan.applied or not plan.id):
        return ()
    edit = Act(
        label="Edit",
        form=PlanBeforeForm(character_id=who, season=at),
        in_full=f"Edit {at}",
        in_menu="Edit…",
    )
    if plan is None:
        return (edit,)
    drop = Act(
        label="Drop",
        form=DropBeforeForm(character_id=who, season=at),
        in_full=f"Drop {at}",
        intent="take_off",
    )
    return edit, drop
