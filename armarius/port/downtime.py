"""Run Downtime at the port: how far to run, whether to run over ten years, and
what is said on the saga's pages of a run that stopped early.

The window keeps what its last run came to and sends it with each page it asks
for. The page works out afresh whether anything still waits.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Final

from ..calendarium import (
    SeasonYear,
    first_morning,
    next_season,
    season_before,
    season_of,
)
from ..catalog import Catalog
from ..commands import (
    Applied,
    Refused,
    RunDowntime,
    Stopped,
    WholeSaga,
    enters_dice_for,
    may_fall_short,
    seasons_between,
    why_no_run,
)
from ..records import LAST_YEAR, SEASONS, Character, SagaDate, Season
from ..seats import DESKTOP, Viewer, readable
from ..store import SagaReads
from .almanac import almanac, day_and_month
from .creation import number
from .forms import (
    Act,
    ActForm,
    Asked,
    Choice,
    DowntimeRun,
    FormRequest,
    Given,
    Question,
    Told,
    actor_for,
)
from .move_forms import dice_asked, enters_dice, names_told, settling, told_of_move
from .needs_you import first_to_plan
from .recovery_forms import first_waiting_roll
from .sheet import Fact

RUN_DOWNTIME = "Run Downtime"
#: The most seasons a run plays without being asked about.
_UNASKED: Final = 40
_SEASON, _YEAR = "season", "year"
#: What stopped a run that left nothing to settle.
_WHY: Final[dict[Stopped, str]] = {
    "something due": "Something fell due that needs a storyguide",
    "confidence": "A roll was made that can take Confidence",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class DowntimeForm:
    """How far to run. None once the season its page showed is over."""

    season: SeasonYear

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[ActForm] | None:
        with saga.snapshot():
            days, setting = almanac(saga, viewer, catalog), saga.info().who_rolls
            bound = viewer == DESKTOP and any(
                viewer.runs(each) and may_fall_short(saga, catalog, each)
                for each in readable(saga, Character, viewer)
            )
        now = season_of(days.now)
        if viewer.role != "storyguide" or now != self.season:
            return None

        def until(given: Given) -> SeasonYear:
            named: dict[str, Season] = {each: each for each in SEASONS}
            season = named.get(str(given.get(_SEASON)), now.season)
            return SeasonYear(season, number(given, _YEAR, now.year + 1))

        def asks(given: Given) -> Asked:
            to = until(given)
            why_not, played = why_no_run(now, to), seasons_between(now, to)
            dice = ()
            if not why_not:
                due = [each for each in days.due if each.date <= first_morning(to)]
                later = bound and played > 1
                dice = dice_asked(viewer, setting, due, later=later)(given)
            length = Fact(label="To be played", value=_seasons(played))
            return Asked(
                questions=(
                    Question(
                        key=_SEASON,
                        label="Run until",
                        kind="pick",
                        now=to.season,
                        choices=tuple(Choice(value=s, label=s) for s in SEASONS),
                    ),
                    Question(key=_YEAR, label="Year", kind="number", now=to.year),
                    *dice,
                ),
                facts=(
                    Fact(label="Now", value=str(now)),
                    *(() if why_not else (length,)),
                ),
                says="It stops early when something needs you.",
                problem=why_not,
            )

        def build(given: Given) -> ActForm:
            return DowntimeCheck(
                began=days.now, until=until(given), own_dice=enters_dice(given)
            )

        return FormRequest[ActForm](
            title=RUN_DOWNTIME, asks=asks, build=build, confirm="Run"
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class DowntimeCheck:
    """The run, asked about first where it is over ten years. One that can't
    begin isn't asked about, and says what it waits for."""

    began: SagaDate
    until: SeasonYear
    own_dice: bool

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            read, moved_at = WholeSaga(saga.change_counter), saga.undoable_at or 0
            info, names = saga.info(), names_told(saga, viewer)
            settled = settling(saga, viewer)
            # In the order that the run is refused for them.
            by_hand = enters_dice_for(viewer, info, asked=self.own_dice)
            dice = by_hand and first_waiting_roll(saga, viewer, catalog)
            waits = dice or first_to_plan(saga, viewer, catalog)
        now = info.date
        if viewer.role != "storyguide" or now != self.began:
            return None
        ran, until = season_of(now), self.until
        seasons = seasons_between(ran, until)
        asks = seasons > _UNASKED and not waits
        says = (
            f"This plays {_seasons(seasons)}, {ran} to {season_before(until)}, and "
            f"stops at {until}.\nOne Undo Advance takes back the whole run."
        )
        command = RunDowntime(
            actor=actor_for(viewer), read=read, until=until, own_dice=self.own_dice
        )
        told = told_of_move(now, names, f"{until} has begun.")

        def done(given: Given, applied: Applied) -> Told | None:
            said, move = told(given, applied), applied.move
            if said is None or move is None:
                return said
            run = DowntimeRun(
                until=until,
                began=now,
                reached=move.reached,
                stopped=move.stopped,
                moved_at=said.moved_at or 0,
            )
            return replace(said, downtime=run)

        def refused(result: Refused) -> Told | None:
            if result.reason != "invalid" or not waits:
                return None
            run = DowntimeRun(
                until=until,
                began=now,
                reached=now,
                stopped="dice due" if dice else "plans",
                moved_at=moved_at,
            )
            return Told(title=RUN_DOWNTIME, words=result.words, downtime=run)

        return FormRequest(
            title="Run over Ten Years?" if asks else RUN_DOWNTIME,
            asks=lambda _: Asked(questions=(), says=says if asks else ""),
            build=lambda _: command,
            confirm="Run",
            done=done,
            refused=refused,
            then=settled,
            takes_long=True,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class DowntimeStopped:
    """Where a run stopped early and why, with what settles it if the viewer
    may."""

    facts: tuple[Fact, ...]
    act: Act | None


def downtime_act(viewer: Viewer, season: SeasonYear) -> Act | None:
    """Running downtime; None for a player, who never moves the date."""
    if viewer.role != "storyguide" or next_season(season).year > LAST_YEAR:
        return None
    form = DowntimeForm(season=season)
    return Act(label=RUN_DOWNTIME, form=form, moves_date=True)


def downtime_stopped(
    saga: SagaReads, viewer: Viewer, catalog: Catalog, run: DowntimeRun | None
) -> DowntimeStopped | None:
    """What to say of `run`; None once another move of the date is the last, or
    what stopped it is settled."""
    if run is None or viewer.role != "storyguide" or run.stopped == "target":
        return None
    with saga.snapshot():
        if (saga.undoable_at or 0) != run.moved_at or saga.info().date != run.reached:
            return None
        why, act = _WHY.get(run.stopped, ""), None
        if not why:
            found = first_to_plan if run.stopped == "plans" else first_waiting_roll
            if (waits := found(saga, viewer, catalog)) is None:
                return None
            why, act = waits
    return DowntimeStopped(
        facts=(
            Fact(label="Asked for", value=str(run.until)),
            Fact(label="Played", value=_played(run)),
            Fact(label="Stopped at", value=_stopped_at(run)),
            Fact(label="Why", value=f"\N{HEAVY BALLOT X} {why}", problem=True),
        ),
        act=act,
    )


def _played(run: DowntimeRun) -> str:
    first, last = season_of(run.began), run.last_played
    if last is None:
        stayed = run.reached == run.began
        return "No season: the date has not moved" if stayed else "No season"
    return f"{first} to {last} ({_seasons(seasons_between(first, last) + 1)})"


def _stopped_at(run: DowntimeRun) -> str:
    season = season_of(run.reached)
    if run.reached == run.began:
        return str(season)
    if run.reached == first_morning(season):
        return f"{season}, not yet played"
    return f"{season}, on {day_and_month(run.reached)}"


def _seasons(count: int) -> str:
    return f"{count} season{'' if count == 1 else 's'}"
