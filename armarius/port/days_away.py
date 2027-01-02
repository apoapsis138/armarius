"""Who went, asked of everyone a storyguide runs at once: the days each of them
is away for in the season it is now."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from ..calendarium import SeasonYear, days_in, season_of
from ..catalog import Catalog
from ..commands import DaysAway, Went
from ..commands.season_work import plans_their_own
from ..records import Character, SagaInfo, SeasonPlan
from ..rules import (
    NO_AURA,
    RuleContext,
    activity_label,
    default_activity,
    has_days,
    subject_label,
    time_lost,
)
from ..seats import Viewer, readable
from ..store import SagaReads
from .creation import called, characters_by_name, number
from .forms import Act, Answer, Asked, FormRequest, Question, Ticked, actor_for
from .identity import TYPE_NAMES
from .sheet import Entry, SectionView

_DAYS, _WHO = "days", "who"
DAYS_AWAY = "Days Away"


def days_away_act(viewer: Viewer, season: SeasonYear) -> Act | None:
    """Saying who went; None for a player, who is told."""
    if viewer.role != "storyguide":
        return None
    return Act(label=DAYS_AWAY, form=DaysAwayForm(season=season))


@dataclass(frozen=True, slots=True, kw_only=True)
class DaysAwayForm:
    """None once the season its page showed is over."""

    season: SeasonYear

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        season = self.season
        with saga.snapshot():
            info = saga.info()
            plans = {
                each.record.character_id: each.record
                for each in saga.season_plans(in_season=(season.year, season.season))
            }
            characters = readable(saga, Character, viewer)
        if viewer.role != "storyguide" or season_of(info.date) != season:
            return None
        # Somebody else may run one of these, and isn't asked about them.
        may_go = tuple(
            each
            for each in characters_by_name(
                characters, viewer, {c.id for c in characters}
            )
            if viewer.runs(each.character)
            and has_days(each.character)
            and not ((plan := plans.get(each.character.id)) and plan.applied)
        )
        now = {who.character.id: 0 for who in may_go}
        now |= {who: plan.days_away for who, plan in plans.items() if who in now}
        listing = SectionView(
            key="who_went",
            title="Who Went",
            columns=("Went", "Name", "Kind", "Plan", "Days now"),
            entries=tuple(
                Entry(
                    key=(character := each.character).id,
                    alone=called(each),
                    cells=(
                        "",
                        called(each),
                        TYPE_NAMES[character.type],
                        _doing(info, character, plans.get(character.id), catalog),
                        str(now[character.id]),
                    ),
                )
                for each in may_go
            ),
            numeric_columns=("Days now",),
            empty="Nobody you run has a season to be away from.",
        )
        actor = actor_for(viewer)

        def asks(given: Mapping[str, Answer]) -> Asked:
            ticked, days = _ticked(given, now), number(given, _DAYS, 0)
            return Asked(
                questions=(
                    Question(
                        key=_DAYS,
                        label="Days away",
                        kind="number",
                        now=days,
                        note="This number replaces any days already on a plan.",
                    ),
                    Question(
                        key=_WHO,
                        label=f"Who Went ({len(ticked)})",
                        kind="ticks",
                        now=ticked,
                        listing=listing,
                    ),
                ),
                problem=f"{season} has {days_in(season)} days."
                if not 0 <= days <= days_in(season)
                else ""
                if ticked
                else "Tick who went.",
            )

        def build(given: Mapping[str, Answer]) -> DaysAway:
            return DaysAway(
                actor=actor,
                season=season,
                days=number(given, _DAYS, 0),
                who=tuple(Went(t.value, now[t.value]) for t in _ticked(given, now)),
            )

        return FormRequest(
            title=f"{DAYS_AWAY}: {season}", asks=asks, build=build, confirm="Save"
        )


def _ticked(
    given: Mapping[str, Answer], listed: Mapping[str, int]
) -> tuple[Ticked, ...]:
    said = given.get(_WHO, ())
    wanted = [t.value for t in said] if isinstance(said, tuple) else []
    return tuple(Ticked(value=who) for who in dict.fromkeys(wanted) if who in listed)


def _doing(
    info: SagaInfo, who: Character, plan: SeasonPlan | None, catalog: Catalog
) -> str:
    """What they do with the season, whether planned or by default."""
    context = RuleContext(saga=info, character=who, aura=NO_AURA, catalog=catalog)
    activity = plan.activity if plan else None
    if activity is None and not plans_their_own(who):
        season = season_of(info.date)
        lost = time_lost(who, season, plan.days_away if plan else 0)
        activity = default_activity(context, lost)
    if activity is None:
        return "No plan"
    subjects = ", ".join(subject_label(context, each) for each in activity.subjects)
    label = activity_label(activity.name)
    return f"{label}: {subjects}" if subjects else label
