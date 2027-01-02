"""The forms that plan a character's seasons before play, and that say whether they
are planned one by one at all (DE p. 55).

Pattern: Builder, as Plan Season in play is, from the same questions.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace

from ..calendarium import SeasonYear
from ..catalog import Catalog
from ..commands import (
    KnownSources,
    PlanSeasonBefore,
    RecordsRead,
    Refusal,
    SeasonRuling,
    SetSeasonsStartAge,
    plans_before,
    sources_for,
    spent_on_stages,
    undo_brings_back,
)
from ..commands.creation_replay import reader_of
from ..commands.creation_seasons import refuse_lived, refuse_start
from ..commands.season_plans import BookTaken, TooLittleWork
from ..commands.season_work import when
from ..records import RULED_QUALITY, ActivityName, SeasonPlan
from ..rules import (
    RuleContext,
    SeasonBefore,
    count,
    joined,
    season_label,
    seasons_before,
)
from ..seats import Viewer, as_seen
from ..store import SagaReads
from .before_questions import BEFORE_OFFERED
from .creation import called
from .entry_choices import Asking
from .forms import Answer, Asked, FormRequest
from .plan_season import (
    RULING,
    answered,
    ask_to_lift,
    asks_of,
    began_from,
    pick_activity,
    places_known,
)
from .season_questions import Asks, Doing, Planner
from .shared_questions import CHURCH, QUALITY_NOTES, quality_key
from .sheet import SeenContext
from .subject import Subject, subject


def planner_before(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> tuple[Subject, tuple[SeasonPlan, ...]] | None:
    """The character as one who may plan their seasons before play read them, with
    every plan they have; None for anyone else, and once those seasons are lived."""
    with saga.snapshot():
        found = subject(saga, viewer, character_id, catalog, "In Creation")
        if found is None:
            return None
        stored = saga.season_plans(character_id=character_id)
    if any(each.record.applied for each in stored):
        return None
    versions = {each.record.id: each.version for each in stored}
    read = RecordsRead({**found.read.versions, **versions})
    return replace(found, read=read), tuple(each.record for each in stored)


@dataclass(frozen=True, slots=True, kw_only=True)
class PlanBeforeForm:
    """What a character did with a season before play, and with those after it."""

    character_id: str
    season: SeasonYear

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            read = planner_before(saga, viewer, self.character_id, catalog)
            if read is None:
                return None
            found, plans = read
            sources = sources_for(saga, found.context, reader_of(found.character))
            spent = seasons_before(found.context, plans, sources.place)
            began = next((each for each in spent if each.season == self.season), None)
            if began is None:
                return None
            # The seasons after it are worked out again on every answer.
            for each in plans:
                sources.place(found.context, each)
            held, then = began.plan, began.context
            viewed = SeenContext(
                saga=then.saga,
                # It is made of what the asker reads of them already.
                seen=as_seen(then.character, found.standing, lambda _: True),
                catalog=catalog,
            )
            asks = asks_of(
                saga,
                Planner(
                    viewer=viewer, found=replace(found, viewed=viewed), before=sources
                ),
                began_from(
                    held.activity if held else None, held, (held,) if held else ()
                ),
                BEFORE_OFFERED,
            )
            places = places_known(saga, viewer, catalog)
        planning = _Before(
            found=found,
            plans=plans,
            began=began,
            sources=sources.known(),
            places=places,
            asks=asks,
        )

        return FormRequest(
            title="Plan Season",
            asks=lambda given: planning.worked_out(given)[0],
            build=lambda given: answered(planning.worked_out(given)[1]),
            confirm="Save",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class _Before:
    """All the form starts from, read in one snapshot."""

    found: Subject
    plans: tuple[SeasonPlan, ...]
    #: The season as it is spent so far.
    began: SeasonBefore
    sources: KnownSources
    places: Mapping[str, str]
    asks: Mapping[ActivityName, Asks]

    def worked_out(
        self, given: Mapping[str, Answer]
    ) -> tuple[Asked, PlanSeasonBefore | None]:
        """What is asked after `given`, and what the answers come to; None while
        one is missing."""
        asking, season = Asking(self.began.context, given), self.began.season
        held = self.began.plan
        now = held.activity.name if held and held.activity else ""
        name = pick_activity(asking, self.plans, now, offered=BEFORE_OFFERED)
        doing = self.asks[name](asking, season) if name else Doing()
        place_id = None
        if doing.churches is not None:
            named = {id: self.places[id] for id in self.places if id in doing.churches}
            place_id = asking.pick(
                CHURCH, "Place", named, doing.church, unmade="(choose the Place...)"
            )
        times = asking.number("times", "Seasons in a row", 1)
        before = len(asking.questions)
        rules = self.found.standing == "storyguide"
        if rules and name and name in RULED_QUALITY and doing.quality is not None:
            asking.number(
                quality_key(name), "Source Quality", doing.quality, QUALITY_NOTES[name]
            )
        command = None
        if doing.activity is not None and not asking.problem:
            command = PlanSeasonBefore(
                actor=self.found.actor,
                read=self.found.read,
                character_id=self.found.character.id,
                season=season,
                activity=doing.activity,
                times=times,
                place_id=place_id or None,
                teacher_id=doing.teacher_id,
                book_id=doing.book_id,
                typed_teacher=doing.typed_teacher,
                typed_book=doing.typed_book,
            )
            if rules:
                command = self._ruled(asking, command, doing)
            if isinstance(stops := self._spent(command), Refusal):
                asking.wrong(str(stops))
        if len(asking.questions) > before:
            first = asking.questions[before]
            asking.questions[before] = replace(first, heading=RULING)
        return replace(asking.asked(), tables=doing.tables), command

    def _spent(self, command: PlanSeasonBefore) -> list[SeasonBefore] | Refusal:
        """What would come of each season it is for, or why it can't stand."""
        try:
            return command.would_spend(
                self.found.context, self.plans, self.sources.place
            )
        except Refusal as refusal:
            return refusal

    def _ruled(
        self, asking: Asking, command: PlanSeasonBefore, doing: Doing
    ) -> PlanSeasonBefore:
        """It with what their storyguide rules, who is asked only what would
        otherwise stop it, starting from what they ruled before."""
        held = self.began.plan
        unsaid = doing.quality == doing.usual and not (held and held.source_quality)
        quality = None if unsaid else doing.quality
        ruling = SeasonRuling(shares_book=False, source_quality=quality)

        def ruled(**said: bool | None) -> PlanSeasonBefore:
            return replace(command, ruling=replace(ruling, **said))

        stops = self._spent(ruled())
        if isinstance(stops, BookTaken):
            still = self._spent(ruled(shares_book=None))
            shares = asking.yes(
                "shared",
                "Allow sharing the book",
                str(stops),
                not isinstance(still, BookTaken),
            )
            ruling = replace(ruling, shares_book=shares)
            stops = self._spent(ruled())
        if isinstance(stops, TooLittleWork):
            still = self._spent(ruled(work_excused=None))
            excused = asking.yes(
                "excused",
                "Allow too few seasons of work",
                str(stops),
                not isinstance(still, TooLittleWork),
            )
            ruling = replace(ruling, work_excused=excused)
            stops = self._spent(ruled())
        if not isinstance(stops, Refusal) and (first := stops[0]).activity:
            lifts = ask_to_lift(asking, first.context, first.activity)
            ruling = replace(ruling, lifts_limit=lifts)
        return ruled()


@dataclass(frozen=True, slots=True, kw_only=True)
class DropBeforeForm:
    """Whether to drop what is planned for a season before play."""

    character_id: str
    season: SeasonYear

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        read = planner_before(saga, viewer, self.character_id, catalog)
        if read is None:
            return None
        found, plans = read
        held = next((each for each in plans if when(each) == self.season), None)
        if held is None or held.activity is None:
            return None
        doing = season_label(found.context, held.activity)
        says = f"{doing} won't be planned for {self.season} any more."
        command = PlanSeasonBefore(
            actor=found.actor,
            read=found.read,
            character_id=self.character_id,
            season=self.season,
            activity=None,
        )
        return FormRequest(
            title=f"Drop {self.season}?",
            asks=lambda _: Asked(questions=(), says=says),
            build=lambda _: command,
            confirm="Drop",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SeasonBySeasonForm:
    """Whether to plan a character's life season by season from the age a step of it
    begins at, or none of it so. It is done as soon as it is asked unless something
    is lost by it."""

    character_id: str
    #: None to plan none of it so.
    start_age: int | None

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            found = subject(saga, viewer, self.character_id, catalog, "In Creation")
            if found is None:
                return None
            plans = plans_before(saga, self.character_id)
            undone = viewer.role == "storyguide" and undo_brings_back(
                saga, self.character_id
            )
        context = found.context
        if why_not_by_seasons(found, plans, self.start_age):
            return None
        command = SetSeasonsStartAge(
            actor=found.actor,
            read=found.read,
            character_id=self.character_id,
            start_age=self.start_age,
        )
        ends = (
            "Only Undo Advance may bring it back, and it undoes everything else done "
            "since the date was last moved (see Help)."
            if undone
            else "This can't be undone."
        )
        name, lines = called(found.seen), ()
        dropped = len(command.dropped(context, plans))
        them = "them" if dropped > 1 else "it"
        if self.start_age is not None:
            title, confirm = "Plan season by season?", "Replace"
            lines = _spending_lost(context, name, self.start_age)
            drops = f"Planning from age {self.start_age} drops {them}."
        else:
            title, confirm = "Drop the planned seasons?", "Drop"
            drops = f"Going back to experience by stage drops {them}."
        if dropped:
            what = "season" if self.start_age is None else "earlier season"
            has = f"{name} has {count(dropped, what)} planned."
            lines = (*lines, f"{has} {drops}")
        if not lines:
            return FormRequest(
                title=title,
                asks=lambda _: Asked(questions=()),
                build=lambda _: command,
            )
        return FormRequest(
            title=title,
            asks=lambda _: Asked(questions=(), says="\n".join((*lines, ends))),
            build=lambda _: replace(command, replaces=True),
            confirm=confirm,
        )


def _spending_lost(context: RuleContext, name: str, start_age: int) -> tuple[str, ...]:
    """What is said of the experience that planning from that age takes back; nothing
    if it takes none."""
    lost = [
        f"{amount} experience spent in {stage.label()}"
        for id, amount in spent_on_stages(context, start_age).items()
        if (stage := context.budget(id))
    ]
    if not lost:
        return ()
    return (
        f"{name} has {joined(lost)}. Planning season by season replaces it.",
        "Later stages will also be calculated season by season.",
    )


def why_not_by_seasons(
    found: Subject, plans: list[SeasonPlan], start_age: int | None
) -> str:
    """Why their life can't be planned season by season from that age, or back by
    stages for None; empty if it can."""
    try:
        refuse_lived(plans)
        if start_age is not None:
            refuse_start(found.context, start_age)
    except Refusal as refusal:
        return str(refusal)
    return ""
