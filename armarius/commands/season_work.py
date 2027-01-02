"""What a season's end makes of what everyone was to do with it (DE p. 376)."""

from __future__ import annotations

import secrets
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from functools import partial

from ..calendarium import SeasonYear, last_night, next_season, order_of, season_of
from ..catalog import Catalog
from ..diary_lines import DiaryLine, DiarySource
from ..records import (
    LAST_YEAR,
    MOST_YEARS_AHEAD,
    UNNAMED,
    Activity,
    Book,
    Character,
    Covenant,
    Place,
    PlanGain,
    SeasonPlan,
)
from ..rules import (
    NO_AURA,
    NOT_GIVEN,
    Roll,
    RuleContext,
    TimeLost,
    activity_label,
    books_made,
    days_hurt_after,
    default_activity,
    diary_activity,
    gains_told,
    has_days,
    has_reached,
    insight_hindrance,
    is_incapacitated,
    joined,
    points_needed,
    season_brief,
    season_gains,
    season_hindrance,
    season_told,
    studied_twice,
    time_lost,
    too_little_work,
    unsettled,
    with_gains,
    words_of_lost,
)
from ..seats import TABLE, Viewer, can_read
from ..store import SagaReads
from .due import SeasonWorking
from .lessons import in_their_year, lesson_given
from .making import begins_same_book, in_their_season
from .place_auras import church_quality, season_aura
from .vis_study import VisThrow


def when(plan: SeasonPlan) -> SeasonYear:
    return SeasonYear(plan.season, plan.year)


def spent_in(year: int, plans: Iterable[SeasonPlan]) -> list[Activity]:
    """What they do with each season of that year that is planned or worked out,
    apart from any that count as work whatever they do. One in which they could do
    nothing is left out too: it took none of their free seasons."""
    return [
        each.activity
        for each in plans
        if each.activity
        and each.year == year
        and not each.missed
        and not each.work_excused
    ]


def plans_their_own(who: Character) -> bool:
    """Whether a player plans each of their seasons, as for every magus and
    companion who has one. Anyone else may be left to do as they do by default."""
    return who.owner != "" and who.type != "grog"


@dataclass(frozen=True, slots=True)
class _Spending:
    """Somebody the season is still to end for, and what they planned for it."""

    context: RuleContext
    plan: SeasonPlan | None
    lost: TimeLost
    #: Whether wounds leave them no month of it, if they last until it ends.
    lost_to_wounds: bool
    #: Why the plan can't be carried out; empty if it can, or if there is none.
    #: Every seat is told of it, so it says nothing of a teacher.
    problem: str

    @property
    def who(self) -> Character:
        return self.context.character

    @property
    def planned(self) -> Activity | None:
        """None too for one who is only said to be away."""
        return self.plan.activity if self.plan else None

    @property
    def is_waited_for(self) -> bool:
        """Whether the season can't end before they have a plan they can carry
        out: a player's magus or companion, unless they can do nothing at all
        or wounds took all of it."""
        return (
            plans_their_own(self.who)
            and not is_incapacitated(self.who)
            and not self.lost_to_wounds
        )


def _spending(saga: SagaReads, catalog: Catalog) -> list[_Spending]:
    """All whose season now ending is still to be worked out. A season that was
    worked out is over for them, whatever date the saga is put back to."""
    with saga.snapshot():
        info = saga.info()
        now = season_of(info.date)
        planned = {
            each.record.character_id: each.record
            for each in saga.season_plans(in_season=(now.year, now.season))
        }
        found: list[_Spending] = []
        for stored in saga.find(Character):
            who = stored.record
            plan = planned.get(who.id)
            if not has_days(who) or (plan and plan.applied):
                continue
            context = RuleContext(
                saga=info, character=who, aura=NO_AURA, catalog=catalog
            )
            if plan is not None:
                context = in_their_season(saga, context, plan)
                if plan.activity and plan.activity.studies_vis:
                    context = replace(context, aura=season_aura(plan.place_id, saga))
            else:
                context = in_their_year(saga, context, now)
            lost = time_lost(who, now, plan.days_away if plan else 0)
            hurt = days_hurt_after(context, last_night(now))
            gone = time_lost(replace(who, days_hurt=hurt), now).all_to_wounds
            doing = plan.activity if plan else None
            problem = season_problem(context, doing, now, lost) if doing else ""
            found.append(_Spending(context, plan, lost, gone, problem))
    return found


def season_problem(
    context: RuleContext,
    activity: Activity,
    season: SeasonYear,
    lost: TimeLost,
    *,
    knows_source: bool = False,
) -> str:
    """Why they can't spend that season so, as they are now, for somebody who may
    or may not read their teacher or the book they read or work on. Being
    Incapacitated says nothing of a later one, as they may be well again."""
    now = season_of(context.saga.date)
    if season == now and is_incapacitated(context.character):
        return "They are Incapacitated."
    stops = season_hindrance(context, activity, lost) or unsettled(context, activity)
    return stops.told(knows_source=knows_source) if stops else ""


@dataclass(frozen=True, slots=True)
class LacksPlan:
    """Somebody a season can't end for yet."""

    character_id: str
    name: str
    #: What stops them doing as planned; empty if nothing is planned.
    problem: str
    #: What is planned, such as "Exposure"; empty if nothing is.
    doing: str = ""
    #: Whether that is an Adventure stopped only by having no Source Quality.
    lacks_quality: bool = False

    @property
    def words(self) -> str:
        if self.problem:
            return f"{self.name} can't do what is planned for it: {self.problem}"
        return f"{self.name} has no plan for it."


def lacking_plans(saga: SagaReads, catalog: Catalog) -> tuple[LacksPlan, ...]:
    """Each the season that is now ending waits for, by name. All of them have a
    player, so every seat may know of them."""
    lacking = [
        LacksPlan(
            each.who.id,
            each.who.name or UNNAMED,
            each.problem,
            activity_label(each.planned.name) if each.planned else "",
            each.problem == NOT_GIVEN.words,
        )
        for each in _spending(saga, catalog)
        if each.is_waited_for and (each.planned is None or each.problem)
    ]
    return tuple(sorted(lacking, key=lambda each: each.name.casefold()))


def unready(saga: SagaReads, catalog: Catalog) -> str:
    """Why the season can't end. Empty if it can."""
    if not (lacking := lacking_plans(saga, catalog)):
        return ""
    ending = season_of(saga.info().date)
    return " ".join((f"{ending} can't end yet.", *(each.words for each in lacking)))


def season_throws(
    saga: SagaReads, viewer: Viewer, catalog: Catalog
) -> tuple[VisThrow, ...]:
    """Each die that the season now ending throws for those `viewer` runs, in the
    order it throws them. None says anything of the aura it is thrown in, which
    may be another storyguide's secret and changes no die."""
    return tuple(
        replace(each, context=replace(each.context, aura=NO_AURA))
        for each in _vis_throws(_spending(saga, catalog))
        if viewer.runs(each.who)
    )


def _vis_throws(spending: list[_Spending]) -> tuple[VisThrow, ...]:
    return tuple(
        VisThrow(each.context, each.planned)
        for each in sorted(spending, key=lambda one: one.who.id)
        if each.planned and each.planned.studies_vis and not each.problem
    )


def spend_season(working: SeasonWorking) -> None:
    """Give everyone what their season gave them. What each did is worked out
    from the saga as it stood before any of it is saved, so their order changes
    nothing but whose die is thrown first. Whoever has no plan they can carry out
    does as they do by default, unless they can do nothing. Any plan for the season
    is over either way. Every student is saved after every teacher, whose run theirs
    goes on with."""
    done: list[Callable[[], None]] = []
    spending = _spending(working.saga, working.catalog)
    studied: dict[str, tuple[VisThrow, Roll]] = {}
    for throw in _vis_throws(spending):
        made = throw.made(working.dice_for(throw.who.id))
        studied[throw.who.id] = throw, made
    for each in sorted(
        spending, key=lambda one: bool(one.planned and one.planned.is_taken)
    ):
        activity = None if each.problem else each.planned
        if activity is None:
            # What their storyguide ruled of it was for the plan alone.
            bound = replace(each.context, limit_lifted=False, season_quality=None)
            each = replace(each, context=bound)
        if activity is None and not is_incapacitated(each.who):
            activity = default_activity(each.context, each.lost)
        if activity is not None or each.planned is not None:
            done.append(_outcome(working, each, activity, studied.get(each.who.id)))
        elif each.plan is not None:
            done.append(partial(_idle, working, each.who, each.plan))
    for save in done:
        save()


def _idle(working: SeasonWorking, who: Character, away: SeasonPlan) -> None:
    """End the season of one who had nothing to do in it but be away."""
    working.drop(away)
    said = f"had no plan for {when(away)}, and did nothing."
    line = DiaryLine(f"{who.name or UNNAMED} {said}", "season", activity="Other")
    working.tell(line, (who.id,))


def _outcome(
    working: SeasonWorking,
    spending: _Spending,
    activity: Activity | None,
    studied: tuple[VisThrow, Roll] | None,
) -> Callable[[], None]:
    """What saves the season and tells of it, all of it worked out. `activity` is
    None for one who did nothing of what was planned, nor anything else, and
    `studied` is the die thrown for one who studied raw vis."""
    context, who = spending.context, spending.who
    asides: tuple[str, ...] = ()
    if studied:
        throw, made_for_vis = studied
        context = throw.after(made_for_vis)
        asides = throw.asides(made_for_vis)
    now = season_of(context.saga.date)
    gains = season_gains(context, activity, spending.lost) if activity else ()
    after = with_gains(context.character, gains)
    spent = spending.plan
    if spent is None or spending.planned is None or spending.problem:
        doing = activity or spending.planned
        assert doing is not None
        # Nothing else of a plan they couldn't carry out is true of what they did.
        spent = SeasonPlan(
            id=spent.id if spent else "",
            character_id=who.id,
            year=now.year,
            season=now.season,
            activity=doing,
            place_id=known_home(working.saga, who),
            days_away=spent.days_away if spent else 0,
            days_away_settled=spent.days_away_settled if spent else 0,
            # What they do by default counts as work, whatever it is.
            work_excused=activity is not None,
        )
    spent = replace(spent, applied=True, missed=activity is None, gains=gains)
    told = _told(working.saga, spending, activity, gains)
    carries_out = spending.planned is not None and not spending.problem
    made = books_made(context, spending.lost) if carries_out else ()

    def save() -> None:
        if after != who:
            working.put(after)
        kept = [_keep(working, book) for book in made]
        done = spent
        if kept:
            # Time lost may have left some of the copies unmade.
            copied = spent.source_ids[: len(kept)]
            done = replace(spent, making_id=kept[0].id, source_ids=copied)
        if spending.plan is None:
            working.plan(done)
        else:
            working.put(done)
        then = replace(context, character=after)
        line = told
        more = ""
        if kept:
            line = _with_made(told, done, kept)
            more = _go_on_with(working, then, done, kept[0])
        elif not spending.problem:
            more = _carry_on(working, then, done)
        source = line.source and replace(
            line.source, unnamed=f"{line.source.unnamed}{more}"
        )
        line = replace(line, words=f"{line.words}{more}", source=source)
        working.tell(line, (who.id,))
        for aside in asides:
            working.tell(DiaryLine(aside, "aside"), (who.id,))

    return save


def _keep(working: SeasonWorking, book: Book) -> Book:
    if book.id:
        working.put(book)
        return book
    return replace(book, id=working.add(book))


def _with_made(told: DiaryLine, spent: SeasonPlan, books: list[Book]) -> DiaryLine:
    """`told` with what became of the work on `books`, which only a reader who knows
    of them is told more of than how many were finished."""
    if books[0].points is not None:
        unnamed = " They worked on a book."
    elif len(books) == 1:
        unnamed = " They finished a book."
    else:
        unnamed = f" They finished {len(books)} copies."
    titles = tuple(dict.fromkeys(each.title for each in books))
    return replace(
        told,
        words=f"{told.words}{_made_words(spent, books)}",
        source=DiarySource(
            record_ids=frozenset(each.id for each in books),
            unnamed=f"{told.words}{unnamed}",
        ),
        brief=told.brief and replace(told.brief, titles=titles),
    )


def _made_words(spent: SeasonPlan, books: list[Book]) -> str:
    """What the Diary says of the work on `books`. It names no book but these."""
    first = books[0]
    copies = bool(spent.source_ids)
    if first.points is not None:
        called = f"Their copy of {first.title}" if copies else first.title
        takes = points_needed(first)
        said = f" {called} has {first.points} of the {takes} points it takes."
    elif not copies:
        said = f" They finished {first.title}."
    else:
        each = Counter(book.title for book in books)
        named = [
            f"{'a copy' if many == 1 else f'{many} copies'} of {title}"
            for title, many in each.items()
        ]
        said = f" They finished {joined(named)}."
    if any(book.corrupted for book in books):
        said += " Nobody can learn from a corrupted copy."
    return said


def _go_on_with(
    working: SeasonWorking, context: RuleContext, spent: SeasonPlan, book: Book
) -> str:
    """Have what is left of the run go on with `book`, or drop it if that is
    finished, and plan another season of one made "until done". What the Diary
    adds of it."""
    work, activity = spent.work, spent.activity
    assert work is not None
    assert activity is not None
    plans = _plans_of(working.saga, spent)
    left = _left_of_run(plans, spent)
    again = _begun_again(plans, spent, left, book)
    # One run from here on, so that whichever season finishes it drops the rest.
    runs = (spent.run_id, *(each.run_id for each in again))
    run_id = next(filter(None, runs), None) or secrets.token_hex(12)
    for each in [*left, *again]:
        if book.points is None:
            _leave(working, each)
        elif each.work and not each.work.goes_on:
            lasts = each.work.until_done or (each in again and work.until_done)
            going_on = replace(each.work, begins=None, goes_on=True, until_done=lasts)
            working.put(replace(each, work=going_on, making_id=book.id, run_id=run_id))
    if book.points is None:
        return ""
    if left or again or not work.until_done:
        return ""
    further = replace(spent, work=replace(work, begins=None, goes_on=True))
    more = _next_to_spend(working.saga, context, further, activity, plans)
    if more is None:
        return " They have no season free to go on with it."
    working.plan(more)
    return f" They are to go on with it in {when(more)}."


def _plans_of(saga: SagaReads, spent: SeasonPlan) -> list[SeasonPlan]:
    return [
        stored.record for stored in saga.season_plans(character_id=spent.character_id)
    ]


def _left_of_run(plans: list[SeasonPlan], spent: SeasonPlan) -> list[SeasonPlan]:
    return [
        each
        for each in plans
        if spent.run_id
        and each.run_id == spent.run_id
        and not each.applied
        and order_of(when(each)) > order_of(when(spent))
    ]


def _begun_again(
    plans: list[SeasonPlan], spent: SeasonPlan, left: list[SeasonPlan], book: Book
) -> list[SeasonPlan]:
    """The later plans outside its run for the `book` begun in `spent`, as it is one
    book however often it is planned. None once that is a finished tractatus: such
    a plan stays, and says that they have written it."""
    begins = spent.work.begins if spent.work else None
    if begins is None or (begins.kind == "tractatus" and book.points is None):
        return []
    return [
        each
        for each in plans
        if each.work
        and each.work.begins
        and begins_same_book(each.work.begins, begins)
        and not each.applied
        and each not in left
        and order_of(when(each)) > order_of(when(spent))
    ]


def _leave(working: SeasonWorking, plan: SeasonPlan) -> None:
    """Drop a plan that has nothing left to do. Only their storyguide says that
    they aren't away after all."""
    if not plan.days_away:
        working.drop(plan)
        return
    days_only = SeasonPlan(
        id=plan.id,
        character_id=plan.character_id,
        year=plan.year,
        season=plan.season,
        activity=None,
        days_away=plan.days_away,
    )
    working.put(days_only)


def known_home(saga: SagaReads, who: Character) -> str | None:
    """Where they are if nobody said: where their covenant stands. None for a
    covenant not every seat knows of, as whoever knows the Place would learn of
    it."""
    home = saga.look_up(who.covenant_id) if who.covenant_id else None
    if home is None or not isinstance(home.record, Covenant) or not home.record.known:
        return None
    return home.record.place_id


def _told(
    saga: SagaReads,
    spending: _Spending,
    activity: Activity | None,
    gains: tuple[PlanGain, ...],
) -> DiaryLine:
    """The Diary's line. It is for whoever reads their lines, who may not know of
    the Place they were at or who was with them, so it names neither. The book or
    teacher they learned from it names apart, for whoever knows that one."""
    context, name = spending.context, spending.who.name or UNNAMED
    now = season_of(context.saga.date)
    if activity is None:
        return DiaryLine(
            f"{name} couldn't do what was planned for {now}, and gained nothing.",
            "season",
            activity="Other",
        )
    as_planned = spending.plan if spending.planned and not spending.problem else None
    if as_planned:
        begins = f"{name} spent {now}"
    elif spending.planned:
        begins = f"{name} couldn't do what was planned for {now}, and spent it"
    else:
        begins = f"{name} had no plan for {now}, and spent it"
    lost = words_of_lost(activity, spending.lost)
    gained = f"They gained {gains_told(context, gains)}. {lost}"

    def line(source: str | None) -> str:
        did = season_told(context, activity, source)
        return f"{begins} {did}. {gained}".rstrip()

    learned_from = as_planned and (as_planned.book_id or as_planned.teacher_id)
    found = saga.look_up(learned_from) if learned_from else None
    unnamed, called, source = line(None), None, None
    titles: tuple[str, ...] = ()
    if found and isinstance(found.record, Book | Character):
        record = found.record
        if isinstance(record, Book):
            called, titles = record.title, (record.title,)
        else:
            called = record.name or UNNAMED
        source = DiarySource(record_ids=frozenset({record.id}), unnamed=unnamed)
    return DiaryLine(
        line(called),
        "season",
        source=source,
        activity=diary_activity(activity.name),
        brief=replace(season_brief(context, activity, called, gains), titles=titles),
    )


def _carry_on(working: SeasonWorking, context: RuleContext, spent: SeasonPlan) -> str:
    """Plan another season of a run made "until done" if it isn't and none is to
    come, and drop what is left of one that is, apart from any days away. What the
    Diary adds of it."""
    activity = spent.activity
    if spent.goal is None or activity is None:
        return ""
    plans = _plans_of(working.saga, spent)
    left = _left_of_run(plans, spent)
    if has_reached(context, activity, spent.goal):
        for each in left:
            _leave(working, each)
        return " That is as far as they meant to go."
    if left:
        return ""
    more = _next_to_spend(working.saga, context, spent, activity, plans)
    if more is None:
        # One line for every lesson, since why it ended may be a hidden teacher.
        if activity.is_taken:
            return " No more of these lessons are planned for them."
        if activity.is_reading:
            return " No more reading of it is planned for them."
        if activity.name == "worship":
            return " No more worship is planned for them."
        return " They have no season free to go on with it."
    working.plan(more)
    return f" They are to go on with it in {when(more)}."


def _next_to_spend(
    saga: SagaReads,
    context: RuleContext,
    spent: SeasonPlan,
    activity: Activity,
    plans: list[SeasonPlan],
) -> SeasonPlan | None:
    """A plan for the same in the first season after `spent` that isn't planned,
    and can go to it and leave them the work they owe. None if none can in all the
    years a season may be planned for. A student goes on only in a season their
    teacher gives the lesson in, a reader in one they have the book in, and a
    student only if the season told of says nothing of a
    teacher to a player who can't read them."""
    who = context.character
    if not may_go_on_with(saga, who, spent.teacher_id):
        return None
    if (
        activity.name == "worship"
        and can_read(TABLE, who)
        and church_quality(spent.place_id, saga, TABLE) is None
    ):
        # Going on would tell a player of an aura they don't know of.
        return None
    taken = {when(each) for each in plans}
    if insight_hindrance(context, activity):
        activity = replace(activity, secondary_insight_arts=())
    again = replace(
        spent,
        id="",
        activity=activity,
        applied=False,
        gains=(),
        days_away=0,
        days_away_settled=0,
        book_shared=False,
        # What its storyguide said of one season says nothing of another.
        source_quality=None,
    )
    season = next_season(when(spent))
    while season.year <= min(spent.year + MOST_YEARS_AHEAD, LAST_YEAR):
        others = spent_in(season.year, plans)
        more = replace(again, year=season.year, season=season.season)
        if activity.is_taken:
            more = _where_taught(saga, more)
        if (
            more is not None
            and season not in taken
            and not studied_twice(context, [more], plans)
            and (
                spent.work_excused
                or not too_little_work(context, season.year, activity, others=others)
            )
            and not (
                activity.turns_on_others
                and season_hindrance(in_their_season(saga, context, more), activity)
            )
        ):
            return more
        season = next_season(season)
    return None


def _where_taught(saga: SagaReads, plan: SeasonPlan) -> SeasonPlan | None:
    """A student's `plan` where its lesson is that season. None if there is none,
    or it is at a Place not every seat knows of, which going there would tell of."""
    given = lesson_given(saga, plan)
    if given is None:
        return None
    at = saga.look_up(given.place_id) if given.place_id else None
    if given.place_id and not (at and isinstance(at.record, Place) and at.record.known):
        return None
    return replace(plan, place_id=given.place_id)


def may_go_on_with(saga: SagaReads, who: Character, teacher_id: str | None) -> bool:
    """Whether a run of lessons may last as long as the teacher gives them. Its
    length would tell whoever reads the student of the teacher's seasons."""
    found = saga.look_up(teacher_id) if teacher_id else None
    if found is None or not isinstance(found.record, Character):
        return True
    return can_read(TABLE, found.record) or not can_read(TABLE, who)
