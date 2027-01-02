"""Planning a character's years before play season by season, as Commands (DE
p. 55). What a season gave them is worked out each time it is asked for, and saved
only once their creation is finished."""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass, replace
from itertools import takewhile
from typing import Final, get_args

from ..calendarium import SeasonYear, next_season, order_of, season_of
from ..catalog import Catalog, CreationStage
from ..records import (
    HERMETIC_LESSONS,
    LESSONS,
    MOST_SEASONS_IN_RUN,
    UNNAMED,
    Activity,
    ActivityName,
    Character,
    LabSeasons,
    Place,
    PlanSubject,
    ScoresThen,
    ScoreThen,
    SeasonPlan,
    TypedBook,
    TypedTeacher,
    is_same_activity,
    is_whole_number,
)
from ..rules import (
    BOOK_TAKEN,
    Placing,
    RuleContext,
    SeasonBefore,
    WorkShort,
    age,
    count,
    experience_left,
    is_by_seasons,
    is_odd_teaching,
    may_start_at,
    refund_xp,
    season_label,
    seasons_before,
    seasons_begin,
    subject_label,
    subject_score,
    uncountable_before,
)
from ..seats import seen
from ..store import SagaReads
from .character_command import CharacterCommand
from .command import Change, Command, RecordsRead, Refusal, refuse_others_read
from .creation import being_made
from .creation_replay import (
    as_lived,
    is_being_made,
    is_others_to_plan,
    lessons_given,
    plans_before,
    reader_of,
    sources_for,
)
from .reading import books_had
from .season_plans import (
    NO_SUCH_BOOK,
    NO_SUCH_LESSON,
    BookTaken,
    SeasonRuling,
    TooLittleWork,
    refuse_odd_quality,
)
from .season_work import when

#: What a season before play may go to. To teach or to make a book takes somebody or
#: something in the saga that the season would change.
BEFORE_PLAY: Final[tuple[ActivityName, ...]] = tuple(
    each
    for each in get_args(ActivityName)
    if each not in LESSONS and each not in ("writing", "copying")
)
_NOT_BY_SEASONS = "Their years before play aren't planned season by season."


def spent_on_stages(context: RuleContext, start: int) -> dict[str, int]:
    """What they have spent from each step, by its id, that planning season by season
    from the age of `start` takes the place of. All of a step's is, where the years
    it has left no longer give as much."""
    then = replace(
        context, character=replace(context.character, seasons_start_age=start)
    )

    def is_replaced(stage: CreationStage) -> bool:
        left = experience_left(then, stage).total
        return is_by_seasons(then, stage) or (
            left < min(0, experience_left(context, stage).total)
        )

    budgets = {each.budget for each in context.character.creation_ledger}
    stages = {id: stage for id in budgets if (stage := context.budget(id))}
    replaced = {id for id, stage in stages.items() if is_replaced(stage)}
    spent: dict[str, int] = {}
    for line in context.character.creation_ledger:
        stage = stages.get(line.budget)
        if stage is not None and line.budget in replaced:
            amount = 0 if isinstance(line, LabSeasons) else line.amount
            spent[stage.id] = spent.get(stage.id, 0) + amount
    return spent


def _without_spending(who: Character, ids: Collection[str]) -> Character:
    for at in reversed(range(len(who.creation_ledger))):
        if who.creation_ledger[at].budget in ids:
            who = refund_xp(who, at, keep_paid=True)
    return who


@dataclass(frozen=True, slots=True, kw_only=True)
class SetSeasonsStartAge(Command):
    """Plan a character's life season by season from the age a step of it begins at,
    or by the experience each step gives again."""

    line_kind = "creation"
    read: RecordsRead
    character_id: str
    #: None to plan none of it so.
    start_age: int | None
    #: Whether whoever asked knows that what they spent is taken back, and that the
    #: seasons they planned are dropped.
    replaces: bool = False

    def apply(self, change: Change) -> str:
        context = being_made(change.saga, change.catalog, self.read, self.character_id)
        who = context.character
        name = who.name or UNNAMED
        plans = plans_before(change.saga, who.id)
        refuse_lived(plans)
        spent: dict[str, int] = {}
        if self.start_age is not None:
            refuse_start(context, self.start_age)
            spent = spent_on_stages(context, self.start_age)
        dropped = self.dropped(context, plans)
        if dropped and not self.replaces:
            raise Refusal(f"This would drop {count(len(dropped), 'planned season')}.")
        if spent and not self.replaces:
            raise Refusal(f"This would take back experience {name} has spent.")
        for each in dropped:
            change.write.delete(SeasonPlan, each.id)
        who = _without_spending(who, spent)
        change.write.put(replace(who, seasons_start_age=self.start_age))
        if self.start_age is None:
            return f"{name}'s life before play is planned step by step."
        return f"{name}'s life is planned season by season from age {self.start_age}."

    def dropped(
        self, context: RuleContext, plans: Iterable[SeasonPlan]
    ) -> list[SeasonPlan]:
        """Those of `plans` that are of no season it leaves them to plan."""
        who = replace(context.character, seasons_start_age=self.start_age)
        first = seasons_begin(replace(context, character=who))
        return [
            each
            for each in plans
            if first is None or order_of(when(each)) < order_of(first)
        ]


def refuse_lived(plans: Iterable[SeasonPlan]) -> None:
    """Refuse to change seasons that have already given what they gave. They have,
    for whoever is moved back In Creation."""
    if any(each.applied for each in plans):
        raise Refusal("They have already lived their seasons before play.")


def refuse_start(context: RuleContext, start: int) -> None:
    """Refuse an age their seasons can't be planned from."""
    who = context.character
    no_step = "No step of their life begins at that age."
    if start < 0:
        raise Refusal(no_step)
    planned = replace(context, character=replace(who, seasons_start_age=start))
    if wrong := uncountable_before(planned):
        raise Refusal(wrong)
    if who.year_of_birth is None:
        raise Refusal("Set their year of birth first: it says which seasons they had.")
    reached = age(context)
    if not may_start_at(context, start):
        raise Refusal(no_step)
    if reached is None or reached < start:
        raise Refusal(f"They haven't reached age {start}.")


@dataclass(frozen=True, slots=True, kw_only=True)
class PlanSeasonBefore(Command):
    """Say all of what a character In Creation did with a season before play, and
    with `times` of them in a row. `read` holds the plan it changes."""

    line_kind = "creation"
    read: RecordsRead
    character_id: str
    season: SeasonYear
    #: None to drop the plan.
    activity: Activity | None
    times: int = 1
    #: Where they worshipped, or studied raw vis.
    place_id: str | None = None
    #: None keeps the teacher of a lesson they are in already, whom whoever asks may
    #: not know of.
    teacher_id: str | None = None
    book_id: str | None = None
    typed_teacher: TypedTeacher | None = None
    typed_book: TypedBook | None = None
    #: What came of the die for the raw vis they study; None if nobody has thrown it.
    stress_die: int | None = None
    botched: bool = False
    #: None leaves what was ruled of it, unless they did something else.
    ruling: SeasonRuling | None = None

    def apply(self, change: Change) -> str:
        context = being_made(change.saga, change.catalog, self.read, self.character_id)
        who = context.character
        name = who.name or UNNAMED
        self._refuse_unknown_source(change, context)
        sources = sources_for(change.saga, context)
        plans = sources.planned()
        new = self.would_plan(context, plans, sources.place)
        self._refuse_busy_parens(change, context, new)
        # So that whatever is done to them by who last read other plans is stale.
        change.write.put(who)
        if self.activity is None:
            (held,) = (each for each in plans if when(each) == self.season)
            change.write.delete(SeasonPlan, held.id)
            return f"{name} has no plan for {self.season} now."
        for each in new:
            if each.id:
                change.write.put(each)
            else:
                change.write.create(each)
        span = str(self.season)
        if self.times > 1:
            span = f"{self.times} seasons from {span} to {when(new[-1])}"
        return f"{name} spent {span} in {season_label(context, self.activity)}."

    def would_plan(
        self, context: RuleContext, plans: Iterable[SeasonPlan], placing: Placing
    ) -> list[SeasonPlan]:
        """Every plan it would save for the character in `context`, whose plans are
        `plans`; none if it drops one. Refusal for any they couldn't have carried out
        after the seasons before it. A later one it breaks is left to be marked."""
        spent = self.would_spend(context, plans, placing)
        return [each.plan for each in spent if each.plan is not None]

    def would_spend(
        self, context: RuleContext, plans: Iterable[SeasonPlan], placing: Placing
    ) -> list[SeasonBefore]:
        """What would come of each season `would_plan` has a plan for."""
        planned = {when(each): each for each in plans}
        refuse_lived(planned.values())
        seasons = self._seasons(context)
        held = planned.get(self.season)
        if held is not None and not held.id:
            name = context.character.name or UNNAMED
            raise Refusal(f"{name} teaches an apprentice in {self.season}.")
        if held is not None and held.id not in self.read.versions:
            raise Refusal(
                f"A plan was made for {self.season} since this was read.",
                reason="stale",
            )
        if self.activity is None:
            if held is None:
                raise Refusal(f"Nothing is planned for {self.season}.")
            return []
        self._refuse_odd(context)
        for season in seasons[1:]:
            if season in planned:
                name = context.character.name or UNNAMED
                raise Refusal(f"{name} already has a plan for {season}.")
        new = {season: self._made(season) for season in seasons[1:]}
        new[self.season] = self._made(self.season, held)
        spent = seasons_before(context, (planned | new).values(), placing)
        last, made = order_of(seasons[-1]), list[SeasonBefore]()
        for done in takewhile(lambda each: order_of(each.season) <= last, spent):
            if done.season not in new:
                continue
            made.append(done)
            if done.stops is None:
                continue
            if isinstance(done.stops, WorkShort):
                raise TooLittleWork(done.stops)
            if done.stops is BOOK_TAKEN:
                raise BookTaken(done.problem)
            kept = done.plan and done.plan.teacher_id != self.teacher_id
            raise Refusal(done.told(knows_source=not kept))
        return made

    def _seasons(self, context: RuleContext) -> list[SeasonYear]:
        """Those it is for. Refusal if any isn't one they had before play."""
        first, now = _first(context), season_of(context.saga.date)
        if wrong := uncountable_before(context):
            raise Refusal(wrong)
        if not is_whole_number(self.times) or not (
            1 <= self.times <= MOST_SEASONS_IN_RUN
        ):
            raise Refusal(f"A run is of 1 to {MOST_SEASONS_IN_RUN} seasons.")
        seasons = [self.season]
        while len(seasons) < self.times:
            seasons.append(next_season(seasons[-1]))
        if order_of(self.season) < order_of(first):
            raise Refusal(f"Their seasons are planned from {first}.")
        if order_of(seasons[-1]) >= order_of(now):
            raise Refusal(f"Their seasons before play end before {now}.")
        return seasons

    def _refuse_odd(self, context: RuleContext) -> None:
        doing = self.activity
        if doing is None or doing.name not in BEFORE_PLAY or doing.is_given:
            raise Refusal("A season before play isn't planned for that.")
        if is_odd_teaching(context, doing, self.typed_teacher):
            raise Refusal("A teacher's Teaching and their score in it are the same.")
        if self.place_id is not None and doing.name not in ("worship", "vis_study"):
            raise Refusal("Only where they worshipped or studied vis is asked for.")
        if doing.vis:
            raise Refusal("No raw vis of the saga's is used up before play.")
        if self.times > 1 and doing.name in (*HERMETIC_LESSONS, "vis_study"):
            raise Refusal("That is planned one season at a time.")
        if (self.teacher_id or self.typed_teacher) and not doing.is_taken:
            raise Refusal("Only a student in a lesson has a teacher.")
        if (self.book_id or self.typed_book) and not doing.is_reading:
            raise Refusal("Only a reader has a book.")
        if self.ruling is not None and self.ruling.days_away:
            raise Refusal("Nobody is away in a season before play.")
        refuse_odd_quality(doing, self.ruling)

    def _made(self, season: SeasonYear, held: SeasonPlan | None = None) -> SeasonPlan:
        """Its plan for that season, where `held` is the one it changes, if any."""
        ruled = self.ruling or SeasonRuling(work_excused=None)
        same = held if held and is_same_activity(held.activity, self.activity) else None
        learns = self.activity.learnt if self.activity else ()
        learnt_then = same is not None and (
            {each.key for each in same.learnt} == {each.key for each in learns}
        )

        def kept[T](said: T | None, had: T) -> T:
            return had if said is None else said

        quality = same.source_quality if same else None
        teacher_id = self.teacher_id
        if same and teacher_id is None and self.typed_teacher is None:
            teacher_id = same.teacher_id
        was_from = self.teacher_id or self.typed_teacher
        gains_kept = same.gains_kept if same and not was_from else None
        try:
            return SeasonPlan(
                id=held.id if held else "",
                character_id=self.character_id,
                year=season.year,
                season=season.season,
                activity=self.activity,
                place_id=self.place_id,
                teacher_id=teacher_id,
                book_id=self.book_id,
                typed_teacher=self.typed_teacher,
                typed_book=self.typed_book,
                stress_die=self.stress_die,
                botched=self.botched,
                gains_kept=gains_kept,
                work_excused=kept(ruled.work_excused, bool(same and same.work_excused)),
                book_shared=bool(self.book_id)
                and kept(
                    ruled.shares_book,
                    bool(same and same.book_shared and same.book_id == self.book_id),
                ),
                source_quality=kept(ruled.source_quality, quality),
                limit_lifted=kept(
                    ruled.lifts_limit, bool(same and same.limit_lifted and learnt_then)
                ),
            )
        except ValueError as error:
            raise Refusal(str(error)) from error

    def _refuse_busy_parens(
        self, change: Change, context: RuleContext, new: Iterable[SeasonPlan]
    ) -> None:
        """Refuse a lesson from a parens In Creation who teaches another apprentice
        then, one their own player doesn't know of included."""
        who = context.character
        if self.teacher_id is None or self.teacher_id != who.parens_id:
            return
        parens = change.saga.get(Character, self.teacher_id).record
        if not is_being_made(parens) or as_lived(change.saga, parens):
            return
        busy = {
            when(each)
            for filius, each in lessons_given(change.saga, parens, change.viewer)
            if filius.id != who.id
        }
        for each in new:
            if when(each) in busy:
                name = parens.name or UNNAMED
                raise Refusal(f"{name} already has a plan for {when(each)}.")

    def _refuse_unknown_source(self, change: Change, context: RuleContext) -> None:
        """Refuse a teacher, a book or a Place that whoever plays the character
        can't read. One the asker can't read either is refused as one that isn't
        there is."""
        who = context.character
        had = (
            {each.id for each in books_had(change.saga, who.id)}
            if self.book_id
            else frozenset[str]()
        )
        asked = (
            (self.teacher_id, NO_SUCH_LESSON, "teacher"),
            (self.book_id, NO_SUCH_BOOK, "book"),
            (self.place_id, "There is no such Place to spend a season at.", "Place"),
        )
        for record_id, missing, called in asked:
            if record_id is None:
                continue
            found = seen(change.viewer, change.saga, record_id)
            record = found.record if found else None
            fits = (
                (isinstance(record, Character) and record.id != who.id)
                if called == "teacher"
                else record_id in had
                if called == "book"
                else isinstance(record, Place)
            )
            if record is None or not fits:
                raise Refusal(missing)
            if record_id == who.parens_id:
                if isinstance(record, Character) and is_others_to_plan(
                    record, change.viewer
                ):
                    raise Refusal(
                        "Only whoever plans their parens's seasons plans these lessons."
                    )
                continue
            if seen(reader_of(who), change.saga, record_id) is None:
                whose = "Their player doesn't" if who.owner else "The players don't"
                raise Refusal(f"{whose} know of this {called}.")


def _first(context: RuleContext) -> SeasonYear:
    first = seasons_begin(context)
    if first is None:
        raise Refusal(_NOT_BY_SEASONS)
    return first


@dataclass(frozen=True, slots=True, kw_only=True)
class LowerTeacherScores(CharacterCommand):
    """Say how low a finished parens's scores were in a year they taught their
    apprentice, where no season of theirs says (our reading of DE p. 55). One as high
    as today's is lowered no more."""

    line_kind = "creation"
    called = "Lowering scores"

    year: int
    scores: tuple[ScoreThen, ...]

    def subject(self, saga: SagaReads, catalog: Catalog) -> RuleContext:
        context = CharacterCommand.subject(self, saga, catalog)
        refuse_others_read(self.character_id, self.read, self.called)
        if why := why_not_lowered(saga, context, SeasonYear("Spring", self.year)):
            raise Refusal(why)
        return context

    def changed(self, context: RuleContext) -> Character:
        who = context.character
        had = {each.year: each for each in who.scores_then}
        before = had.pop(self.year, None)
        scores = {each.subject: each for each in (before.scores if before else ())}
        for each in self.scores:
            today = score_today(context, each.subject)
            if each.score > today:
                called = subject_label(context, each.subject) if each.subject else None
                raise ValueError(f"{called or 'Communication'}: {today} or lower.")
            scores[each.subject] = each
        lower = tuple(
            each
            for each in scores.values()
            if each.score < score_today(context, each.subject)
        )
        if lower:
            had[self.year] = ScoresThen(year=self.year, scores=lower)
        return replace(who, scores_then=tuple(had.values()))

    def said(self, before: RuleContext, after: RuleContext) -> str:
        name = after.character.name or UNNAMED
        return f"{name}'s scores as a teacher in {self.year} were set."


def score_today(context: RuleContext, subject: PlanSubject | None) -> int:
    """Their score in it, or their Communication if it is None."""
    if subject is None:
        return context.character.communication
    return subject_score(context, subject)


def why_not_lowered(saga: SagaReads, context: RuleContext, season: SeasonYear) -> str:
    """Why the scores of whoever is in `context` can't be lowered for a lesson in
    that season; empty if they can. For use within a snapshot."""
    who = context.character
    name = who.name or UNNAMED
    if is_being_made(who):
        return f"{name} is still being made, so their own seasons say their scores."
    if season.year >= context.year:
        return "Scores are lowered only for a year before this one."
    lived = as_lived(saga, who)
    if lived and order_of(lived[0][0]) <= order_of(season):
        return f"{name}'s scores in {season.year} are recorded."
    return ""
