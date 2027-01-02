"""The forms that plan a character's seasons before play, and that say whether they
are planned one by one at all (DE p. 55).

Pattern: Builder, as Plan Season in play is, from the same questions.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import NamedTuple

from ..calendarium import SeasonYear
from ..catalog import Catalog, Spell
from ..commands import (
    Command,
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
from ..commands.creation_replay import is_others_to_plan, reader_of
from ..commands.creation_seasons import refuse_lived, refuse_start
from ..commands.season_plans import BookTaken, TooLittleWork
from ..commands.season_work import when
from ..records import (
    HERMETIC_LESSONS,
    RULED_QUALITY,
    UNNAMED,
    Activity,
    ActivityName,
    Character,
    SeasonPlan,
)
from ..rules import (
    RuleContext,
    SeasonBefore,
    count,
    joined,
    lesson_quality,
    season_label,
    seasons_before,
    subject_label,
)
from ..seats import Viewer, as_seen, seen
from ..store import SagaReads
from .creation import called
from .entry_choices import Asking
from .form_box import ticking
from .forms import Answer, Asked, FormRequest
from .hermetic_questions import (
    deficiencies_left,
    offered_before,
    opening_says,
    spells_say,
)
from .parens import filii, parens_told
from .places import places_known
from .plan_season import (
    RULING,
    answered,
    ask_to_lift,
    asks_of,
    began_from,
    pick_activity,
)
from .season_questions import Asks, Doing, Offered, Planner
from .shared_questions import CHURCH, QUALITY_NOTES, quality_key
from .sheet import SeenContext
from .subject import Subject, character_read, subject
from .teacher_scores import LoweredBy, lowered_by
from .vis_questions import vis_says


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
            found, _ = read
            sources = sources_for(saga, found.context, reader_of(found.character))
            plans = tuple(sources.planned())
            spent = seasons_before(found.context, plans, sources.place)
            began = next((each for each in spent if each.season == self.season), None)
            # A lesson they give an apprentice is planned for the apprentice.
            if began is None or (began.plan and not began.plan.id):
                return None
            told, hidden = None, hidden_parens(saga, viewer, self.character_id)
            if began.plan and began.plan.gains_kept is not None:
                told = found.character.parens_name or UNNAMED
                told = parens_told(saga, viewer, found.character, catalog) or told
            elif began.plan and began.plan.teacher_id in (
                hidden | _parens_not_planned(saga, viewer, found.character)
            ):
                told = parens_told(saga, viewer, found.character, catalog)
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
            offered = offered_before(began)
            asks = asks_of(
                saga,
                Planner(
                    viewer=viewer, found=replace(found, viewed=viewed), before=sources
                ),
                began_from(
                    held.activity if held else None, held, (held,) if held else ()
                ),
                offered,
            )
            places = places_known(saga, viewer, catalog)
            lowers = lowered_by(saga, viewer, found, self.season, catalog)
        planning = _Before(
            found=found,
            plans=plans,
            began=began,
            sources=sources.known(),
            places=places,
            offered=offered,
            asks=asks,
            parens_kept=told,
            knows_parens=not hidden,
            lowers=lowers,
        )

        return FormRequest(
            title="Plan Season",
            asks=lambda given: planning.worked_out(given)[0],
            build=lambda given: answered(planning.worked_out(given)[1]),
            confirm="Save",
            tick=lambda _given, _key, value, _others: ticking(value),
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
    offered: Mapping[ActivityName, Offered]
    asks: Mapping[ActivityName, Asks]
    #: Who the parens who teaches them that season is, if the asker can't read them
    #: or doesn't plan their seasons.
    parens_kept: str | None = None
    #: Whether the asker can read their parens.
    knows_parens: bool = True
    #: Their parens, if the asker may lower the parens's scores for that year.
    lowers: LoweredBy | None = None

    def _kept(
        self, asking: Asking, lesson: Activity
    ) -> tuple[Asked, PlanSeasonBefore | None]:
        """A lesson from a parens whom the asker doesn't plan for, which they may
        only keep or do something else in place of."""
        command = PlanSeasonBefore(
            actor=self.found.actor,
            read=self.found.read,
            character_id=self.found.character.id,
            season=self.began.season,
            activity=lesson,
        )
        spent = self._spent(command)
        if isinstance(spent, Refusal):
            asking.wrong(str(spent))
        elif lesson.name == "opening_the_arts":
            opening_says(asking, spent[0])
        else:
            said = expected(spent[0], knows_source=self.knows_parens)
            asking.says.append(said)
        does = f"teaches {joined(about(self.found.context, lesson))}"
        if lesson.name == "opening_the_arts":
            does = "opens their Arts"
        return replace(asking.asked(), intro=f"{self.parens_kept} {does}."), command

    def worked_out(
        self, given: Mapping[str, Answer]
    ) -> tuple[Asked, PlanSeasonBefore | None]:
        """What is asked after `given`, and what the answers come to; None while
        one is missing."""
        asking, season = Asking(self.began.context, given), self.began.season
        held = self.began.plan.activity if self.began.plan else None
        now = held.name if held else ""
        name = pick_activity(asking, self.plans, now, offered=self.offered)
        if self.parens_kept is not None and held and name == now:
            return self._kept(asking, held)
        doing = self.asks[name](asking, season) if name else Doing()
        place_id = None
        if doing.churches is not None:
            named = {id: self.places[id] for id in self.places if id in doing.churches}
            place_id = asking.pick(
                CHURCH, "Place", named, doing.church, unmade="(choose the Place...)"
            )
        times = 1
        if name not in HERMETIC_LESSONS and name != "vis_study":
            times = asking.number("times", "Seasons in a row", 1)
        before = len(asking.questions)
        rules = self.found.standing == "storyguide"
        if rules and name and name in RULED_QUALITY and doing.quality is not None:
            asking.number(
                quality_key(name), "Source Quality", doing.quality, QUALITY_NOTES[name]
            )
        command, advice = None, ""
        if doing.activity is not None and not asking.problem:
            command = PlanSeasonBefore(
                actor=self.found.actor,
                read=self.found.read,
                character_id=self.found.character.id,
                season=season,
                activity=doing.activity,
                times=times,
                place_id=place_id or doing.vis_place_id or None,
                teacher_id=doing.teacher_id,
                book_id=doing.book_id,
                typed_teacher=doing.typed_teacher,
                typed_book=doing.typed_book,
                stress_die=doing.stress_die,
                botched=doing.botched,
            )
            if rules:
                command = self._ruled(asking, command, doing)
            if isinstance(stops := self._spent(command), Refusal):
                asking.wrong(str(stops))
            elif doing.activity.is_taken:
                advice = _comes_to(asking, stops[0])
            elif doing.activity.studies_vis:
                vis_says(asking, stops[0])
        if len(asking.questions) > before:
            first = asking.questions[before]
            asking.questions[before] = replace(first, heading=RULING)
        asked = replace(asking.asked(), tables=doing.tables, advice=advice)
        if self.lowers and doing.activity and doing.teacher_id == self.lowers.id:
            act = self.lowers.act(self.began.context, doing.activity, season.year)
            asked = replace(asked, aside=act, aside_returns=True)
        return asked, command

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


def hidden_parens(saga: SagaReads, viewer: Viewer, character_id: str) -> frozenset[str]:
    """The id of their parens, if `viewer` can't read them: nobody or one. What the
    viewer may read of the character has no such id, so it is never sent on."""
    with saga.snapshot():
        parens_id = saga.get(Character, character_id).record.parens_id
        if parens_id is None or seen(viewer, saga, parens_id) is not None:
            return frozenset()
    return frozenset((parens_id,))


def _parens_not_planned(
    saga: SagaReads, viewer: Viewer, who: Character
) -> frozenset[str]:
    """The id of a parens that `viewer` reads but doesn't plan for."""
    found = seen(viewer, saga, who.parens_id) if who.parens_id else None
    parens = found.record if found else None
    if isinstance(parens, Character) and is_others_to_plan(parens, viewer):
        return frozenset((parens.id,))
    return frozenset()


def _comes_to(asking: Asking, done: SeasonBefore) -> str:
    """Say what comes of a lesson, for whoever may read its teacher. What is given
    back is to beware of."""
    advice, doing = "", done.activity
    if doing and doing.name == "opening_the_arts":
        opening_says(asking, done)
        advice = deficiencies_left(done)
        if advice and done.is_typed:
            asking.says.append(advice)
            advice = ""
    elif doing and doing.spells:
        spells_say(asking, done)
    else:
        asking.says += [_quality(done), expected(done, knows_source=True)]
    if done.awaits:
        asking.says.append(f"✘ {done.awaits.words}")
    return advice


def _quality(done: SeasonBefore) -> str:
    """What makes up the Source Quality of a lesson, for whoever may read its
    teacher."""
    assert done.activity is not None
    lines = lesson_quality(done.context, done.activity)
    parts = " + ".join(f"{each.label} {each.amount}" for each in lines)
    return f"Source Quality {sum(each.amount for each in lines)}: {parts}."


def expected(done: SeasonBefore, *, knows_source: bool) -> str:
    """What it gives in all, for somebody who may, or may not, read their teacher."""
    if done.activity and done.activity.spells:
        return f"Expected gain: {count(levels_learnt(done), 'level')}."
    gain = f"Expected gain: {sum(each.xp for each in done.gains)} experience."
    return f"{gain} {done.told_fewer(knows_source=knows_source)}".rstrip()


def levels_learnt(done: SeasonBefore) -> int:
    """How many levels of spells it teaches, or taught, them."""
    if done.activity is None or done.activity.is_given or done.is_wasted:
        return 0
    catalog = done.context.catalog
    spells = (catalog.get(each.id) for each in done.activity.spells)
    return sum(each.level for each in spells if isinstance(each, Spell))


def about(context: RuleContext, activity: Activity) -> list[str]:
    """What it is about, each in a few words: "Pilum of Fire (20)"."""
    if activity.name == "opening_the_arts":
        return ["All fifteen Arts"]
    catalog = context.catalog
    spells = ((each, catalog.get(each.id)) for each in activity.spells)
    return [
        *(subject_label(context, each) for each in activity.subjects),
        *(
            f"{each.label()} ({each.level})" if isinstance(each, Spell) else held.id
            for held, each in spells
        ),
    ]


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
    #: Whether another age may be said, as for a magus made as they were when they
    #: took an apprentice.
    asks_age: bool = False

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
            took = _took(saga, viewer, found, catalog) if self.asks_age else None
        if why_not_by_seasons(found, plans, self.start_age):
            return None
        if not self.asks_age or self.start_age is None:
            return self._switch(found, plans, undone=undone)
        first, note, name = self.start_age, "", called(found.seen)
        born = found.character.year_of_birth
        if took is not None and born is not None:
            first = max(first, took.year - born)
            note = f"The year {took.name}'s apprenticeship began: {took.year}."

        def asks(given: Mapping[str, Answer]) -> tuple[Asked, Command | None]:
            asking = Asking(found.context, given)
            label = f"{name}'s seasons start at age"
            form = replace(
                self, start_age=asking.number("start_age", label, first, note)
            )
            if wrong := why_not_by_seasons(found, plans, form.start_age):
                asking.wrong(wrong)
                return asking.asked(), None
            switch = form._switch(found, plans, undone=undone)
            asking.says += [says] if (says := switch.asked({}).says) else []
            return asking.asked(), switch.command({})

        return FormRequest(
            title="Season by season",
            asks=lambda given: asks(given)[0],
            build=lambda given: answered(asks(given)[1]),
            confirm="Start",
        )

    def _switch(
        self, found: Subject, plans: list[SeasonPlan], *, undone: bool
    ) -> FormRequest:
        context = found.context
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


class _Took(NamedTuple):
    """An apprentice, and the year their apprenticeship began."""

    is_made: bool
    year: int
    name: str


def _took(
    saga: SagaReads, viewer: Viewer, found: Subject, catalog: Catalog
) -> _Took | None:
    """The last apprentice they took, as far as `viewer` may know of any. One still
    being made comes before those whose creation is over."""
    took: list[_Took] = []
    for entry in filii(saga, viewer, found.character, catalog):
        if read := character_read(saga, viewer, entry.key, catalog):
            who = read[0].character
            if who.year_of_birth is not None and who.apprenticed_at is not None:
                year = who.year_of_birth + who.apprenticed_at
                made = who.play_state == "In Creation"
                took.append(_Took(made, year, called(read[0].seen)))
    return max(took, default=None)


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
