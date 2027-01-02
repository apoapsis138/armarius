"""Planning what a character does with their seasons, as Commands.

Whoever reads a plan's character reads the plan, so no refusal or Diary line
here says anything of a Place, which some of them may not know of."""

from __future__ import annotations

import secrets
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field, replace
from functools import partial

from ..calendarium import SeasonYear, days_in, next_season, order_of, season_of
from ..diary_lines import DiaryLine, DiarySource
from ..records import (
    LAST_YEAR,
    MOST_COPIES,
    MOST_GOAL,
    MOST_SEASONS_IN_RUN,
    MOST_YEARS_AHEAD,
    ONLY_BEFORE_PLAY,
    RULED_QUALITY,
    UNNAMED,
    Activity,
    BookWork,
    Character,
    Covenant,
    Place,
    SeasonPlan,
    is_same_activity,
    is_whole_number,
)
from ..rules import (
    BOOK_TAKEN,
    RuleContext,
    WorkShort,
    activity_label,
    has_days,
    has_reached,
    insight_hindrance,
    is_dead,
    joined,
    rereading_hindrance,
    season_hindrance,
    season_label,
    seasons_to_finish,
    seasons_until,
    studied_twice,
    time_lost,
    too_little_work,
    within_year,
)
from ..seats import Viewer, seen
from ..store import SagaReads
from .books import refuse_too_many
from .character_command import CharacterCommand, read_character
from .command import Change, Command, RecordsRead, Refusal
from .disclosing import AgreedNames, reveal_agreed, revealed_by_lesson
from .foresight import most_pawns, seasons_ahead
from .lessons import as_anyone_reads, lesson_given
from .making import book_begun, in_their_season
from .place_auras import church_quality
from .reading import books_had
from .season_work import may_go_on_with, spent_in, when

#: What a student who can't join is told, whatever of it isn't there or isn't for
#: whoever asked to know of.
NO_SUCH_LESSON = "There is no such lesson for them to join."
#: The same of a book that is gone, hidden from the asker or not theirs to read.
NO_SUCH_BOOK = "There is no such book for them to read."
#: The same of one they are to copy, or to go on writing or copying.
_NO_SUCH_SOURCE = "There is no such book for them to copy."
_NO_SUCH_WORK = "There is no such book for them to go on with."


@dataclass(frozen=True, slots=True, kw_only=True)
class SeasonRuling:
    """What a storyguide says of a season, every part each time. Nobody else may
    say anything of it."""

    #: How many days of it they are away, apart from any they are badly hurt for.
    #: It is of the first season alone.
    days_away: int = 0
    #: Whether it, and all planned with it, count as seasons of work they owe.
    #: None leaves each as it was, unless they are to do something else.
    work_excused: bool | None = False
    #: Whether they may read a book somebody else is reading too. None leaves that
    #: as it was, unless they are to read another.
    shares_book: bool | None = None
    #: The Source Quality of an Adventure, or of Practice the book lets be other than
    #: the usual. None leaves it as it was, unless they are to do something else.
    source_quality: int | None = None
    #: Whether they may learn past a score that something they hold stops them at.
    #: None leaves that as it was, unless they are to do something else.
    lifts_limit: bool | None = None


class TooLittleWork(Refusal):
    """A plan refused for the work it takes them from, which only a ruling of
    their storyguide's allows."""

    def __init__(self, short: WorkShort) -> None:
        super().__init__(short.words)
        #: How many more seasons of work it would take.
        self.seasons = short.seasons


class BookTaken(Refusal):
    """A plan refused because somebody else has the book, which only a ruling of
    their storyguide's allows."""


@dataclass(frozen=True, slots=True)
class _Placed:
    """A plan that is to be saved, where its lesson is if it is of one."""

    plan: SeasonPlan
    #: The character, in that lesson or with that book.
    context: RuleContext
    #: Whether the asker can read who teaches them, or each book they use.
    knows_source: bool


@dataclass(frozen=True, slots=True)
class _Said:
    """What somebody is to do. A saved book that `words` names is in `books`, so
    that only a reader who knows of it is told."""

    words: str
    unnamed: str
    books: frozenset[str] = frozenset()

    def line(self, before: str, after: str) -> DiaryLine:
        words, unnamed = (
            f"{before} {each}{after}" for each in (self.words, self.unnamed)
        )
        if not self.books:
            return DiaryLine(words, "plan")
        source = DiarySource(record_ids=self.books, unnamed=unnamed)
        return DiaryLine(words, "plan", source=source)


#: Puts a new plan in its lesson, given what it changes, if anything; None if
#: there is no such lesson, or no such book, for it.
type _Placing = Callable[[SeasonPlan, SeasonPlan | None], _Placed | None]


@dataclass(frozen=True, slots=True, kw_only=True)
class PlanSeason(Command):
    """Say what a character is to do with a season, and if `times` or `until`
    says so, with those after it. `read` holds every plan it changes."""

    line_kind = "plan"
    read: RecordsRead
    character_id: str
    season: SeasonYear
    #: None to drop the plan.
    activity: Activity | None
    #: None to leave a plan where it is, and to put a new one at their
    #: covenant's Place, if the asker is shown the covenant. They may not be shown
    #: the Place.
    place_id: str | None = None
    times: int = 1
    #: The score, in every subject, that a run made "until done" goes on to. None
    #: leaves the rest of a run its own, if it is still of the same activity.
    until: int | None = None
    #: Whether what is planned for the rest of the season's run changes too.
    later: bool = False
    #: None leaves what was ruled of a plan there is already as it is, unless they
    #: are to do something else, which ends its excuse.
    ruling: SeasonRuling | None = None

    #: Who teaches them, for a student in a lesson. None keeps whoever teaches
    #: them the same already, whom the asker may not be shown.
    teacher_id: str | None = None
    #: Whether one who teaches protects their students with their Parma Magica.
    #: None leaves it as it was, and has a new lesson do so.
    parma_covers_students: bool | None = None
    #: The lesson their teacher, who has nothing planned, is to give in the same
    #: seasons, for an asker who plans for both. `place_id` is then where.
    teaches: Activity | None = None
    #: Whether the teacher's side lets them into the lesson wherever it is, which
    #: may be a Place the asker isn't shown.
    let_in: bool = False
    #: What their storyguide says of the teacher's seasons then.
    teacher_ruling: SeasonRuling | None = None
    #: What they read. None keeps whatever they read already, which the asker may
    #: not be shown.
    book_id: str | None = None
    #: What they do to a book they write or copy. None keeps what they do to it
    #: already, if they are to do the same with the season.
    work: BookWork | None = None
    #: The book they go on with. None keeps it, as above.
    making_id: str | None = None
    #: What they copy, once for each copy. None keeps it, as above.
    source_ids: tuple[str, ...] | None = None
    agreed: AgreedNames = frozenset()

    def apply(self, change: Change) -> DiaryLine:
        self._refuse_odd_lesson()
        self._refuse_odd_work()
        self._refuse_odd_quality()
        if self.teaches is not None:
            # An entry of its own, since those who read of a student may not
            # know of their teacher.
            change.enter(self._giving(change).apply(change), ())
        return self._plan(change)

    def _plan(self, change: Change) -> DiaryLine:
        context = read_character(
            change.saga,
            change.catalog,
            self.read,
            self.character_id,
            before="their season was planned",
        )
        who = context.character
        name = who.name or UNNAMED
        plans = plans_read(change.viewer, change.saga, who)
        changing = self._open(context, plans)
        if self.activity is None:
            self._refuse_drop(change, who, changing)
            return DiaryLine(self._drop(change, name, changing), "plan")
        place_id = None if self.activity.is_taken else self._place(change, who)
        placed = partial(self._placed, change, context)
        made = self._made(who, self.activity, place_id)
        first = [
            self._checked(placed, self._changed(each, place_id), each)
            for each in changing or [made]
        ]
        teacher_id = first[0].plan.teacher_id
        taken_up = self.until or not changing or changing[0].teacher_id != teacher_id
        if teacher_id and taken_up and self._goal(changing):
            self._refuse_telling_run(change, who, first[0].plan)
        new = self._whole(first, changing, plans, placed)
        said = self._said(first[0])
        work = new[0].work
        if work and not work.goes_on:
            refuse_too_many(change, who)
        if self.later:
            span, aim = self._change_rest(change, new, changing)
            return said.line(
                f"{name} is now to spend {span} in", f"{aim}.{self._ruled()}"
            )
        stays = self._stays_in_run(changing, new[0], plans)
        run_id = self._run_kept(changing, new[0]) or _run_id(
            len(new), _is_endless(self.until, work)
        )
        for each in new:
            made = replace(each, run_id=run_id, goal=self.until)
            reveals = revealed_by_lesson(change.saga, made)
            if made.id:
                change.write.put(made)
            else:
                change.write.create(made)
            reveal_agreed(change, reveals, self.agreed)
        span = self._span([when(each) for each in new])
        aim = "" if stays else _aim(self.until, work)
        return said.line(f"{name} is to spend {span} in", f"{aim}.{self._ruled()}")

    def _said(self, first: _Placed) -> _Said:
        """What they do, and the same for a reader who can't know of its books."""
        assert self.activity is not None
        said, making = season_label(first.context, self.activity), first.context.making
        if making is None:
            return _Said(said, said)
        named = making.begun or making.work.begins
        titles = [each.title for each in making.sources] or [
            named.title if named else ""
        ]
        books = making.sources or ((making.begun,) if making.begun else ())
        return _Said(
            f"{said} {joined(list(dict.fromkeys(titles)))}",
            f"{said} a book",
            frozenset(each.id for each in books),
        )

    def why_not(
        self,
        context: RuleContext,
        plans: Iterable[SeasonPlan],
        around: Callable[[SeasonPlan], RuleContext] | None = None,
        *,
        knows_source: bool = True,
    ) -> Refusal | None:
        """Why `would_plan` refuses it; None if nothing would stop it."""
        try:
            self.would_plan(context, plans, around, knows_source=knows_source)
        except Refusal as refusal:
            return refusal
        return None

    def would_plan(
        self,
        context: RuleContext,
        plans: Iterable[SeasonPlan],
        around: Callable[[SeasonPlan], RuleContext] | None = None,
        *,
        knows_source: bool = True,
    ) -> list[SeasonPlan]:
        """Every plan it would save for the character in `context`, whose plans
        are `plans`; none if it drops them. A lesson or a book is judged as the one
        in what `around` gives for a plan, or in `context`; `knows_source` says
        whether the asker can read it. Refusal for all but what a Place or who asks
        could add."""

        def placed(new: SeasonPlan, _: SeasonPlan | None) -> _Placed:
            there = around(new) if around else context
            if new.source_quality is not None:
                there = replace(there, season_quality=new.source_quality)
            return _Placed(new, there, knows_source)

        by_season = {when(each): each for each in plans}
        self._refuse_odd_lesson()
        self._refuse_odd_work()
        self._refuse_odd_quality()
        changing = self._open(context, by_season)
        if self.activity is None:
            return []
        made = self._made(context.character, self.activity, self.place_id)
        first = [
            self._checked(placed, self._changed(each, self.place_id), each)
            for each in changing or [made]
        ]
        return self._whole(first, changing, by_season, placed)

    def _open(
        self, context: RuleContext, plans: dict[SeasonYear, SeasonPlan]
    ) -> list[SeasonPlan]:
        """The plans there are already that it changes. Refusal if the season
        can't be planned, whoever asks and whatever for."""
        self._refuse_outright(context)
        held = plans.get(self.season)
        if held is not None and held.applied:
            raise Refusal(f"What they did with {self.season} is already worked out.")
        changing = self._changing(held, plans)
        if self.activity is None and self.ruling is not None:
            raise Refusal("There is no plan for that to be said of.")
        for each in changing:
            # Days away with no plan are kept unless they are ruled on.
            is_unplanned = each.activity is None and self.ruling is None
            if each.id not in self.read.versions and not is_unplanned:
                raise Refusal(
                    f"A plan was made for {when(each)} since this was read.",
                    reason="stale",
                )
        return changing

    def _whole(
        self,
        first: list[_Placed],
        changing: list[SeasonPlan],
        plans: dict[SeasonYear, SeasonPlan],
        placed: _Placing,
    ) -> list[SeasonPlan]:
        """All it is for: `first`, which `changing` becomes if there is any, and
        for a new run every season after it.
        Refusal if it would give them nothing more or take them from work."""
        assert self.activity is not None
        context = first[0].context
        if self.until and has_reached(context, self.activity, self.until):
            raise Refusal("They have already come that far.")
        goal = self._goal(changing)
        many = len(first) > 1 or self.times > 1 or goal is not None
        if many and (stops := rereading_hindrance(context, goal)):
            raise Refusal(stops.told(knows_source=first[0].knows_source))
        if context.making and (many or _works_until_done(first[0].plan)):
            if not first[0].knows_source and self._asks_how_long(changing):
                raise Refusal("Only their storyguide can say how long this work lasts.")
            self._refuse_long_work(context)
        new = [each.plan for each in first]
        if not self.later and not self._stays_in_run(changing, new[0], plans):
            new += self._rest_of_run(context, new[0], plans, placed)
        if stops := studied_twice(context, new, plans.values()):
            raise Refusal(stops.words)
        owing = [when(each) for each in new if not each.work_excused]
        self._refuse_too_little_work(context, plans, owing)
        return new

    def _asks_how_long(self, old: list[SeasonPlan]) -> bool:
        """Whether it asks for more seasons of work on a book than there were."""
        endless = self.work is not None and self.work.until_done
        return self.times > 1 or (endless and not (old and _works_until_done(old[0])))

    def _stays_in_run(
        self,
        changing: list[SeasonPlan],
        new: SeasonPlan,
        plans: dict[SeasonYear, SeasonPlan],
    ) -> bool:
        """Whether one season of a run, changed alone to `new`, is still of it, as
        it is when the rest goes on with the same book."""
        if self.later or self.times > 1 or not self._run_kept(changing, new):
            return False
        old = changing[0]
        if _works_until_done(old) == _works_until_done(new):
            return True
        if any(
            each.run_id == old.run_id and order_of(season) > order_of(self.season)
            for season, each in plans.items()
        ):
            raise Refusal("How long a run lasts is changed for all that is left of it.")
        return False

    def _run_kept(self, changing: list[SeasonPlan], new: SeasonPlan) -> str:
        """The id of the run that `changing` is of, if `new` is work on the same
        book. By that id, the season that begins the book finds all that go on
        with it."""
        old = changing[0] if changing else None
        if old is None or new.work is None or old.activity != new.activity:
            return ""
        same = has_same_book(old, new.work, new.making_id, new.source_ids)
        return old.run_id if same else ""

    def _goal(self, old: list[SeasonPlan]) -> int | None:
        """The score its run goes on to: the one asked for, or for the rest of
        the run that is `old` its own, if it is still of the same activity."""
        if self.until is not None or not self.later or self.activity is None:
            return self.until
        return old[0].goal if is_same_activity(old[0].activity, self.activity) else None

    def _refuse_telling_run(
        self, change: Change, who: Character, plan: SeasonPlan
    ) -> None:
        """Refuse lessons "until done" whose length would tell a player of a
        teacher or a Place they can't read."""
        if not _knows_lesson(change, plan):
            raise Refusal("Only their storyguide can say how long these lessons last.")
        if not may_go_on_with(change.saga, who, plan.teacher_id):
            raise Refusal(
                "Their player doesn't know of this teacher, so plan these lessons "
                "for a number of seasons."
            )

    def _refuse_odd_lesson(self) -> None:
        """Refuse what is said of a lesson that nobody who does this is in."""
        doing = self.activity
        if any(
            each and each.name in ONLY_BEFORE_PLAY for each in (doing, self.teaches)
        ):
            raise Refusal("Only a season before play is planned for that.")
        if doing is None or not doing.is_taken:
            if self.teacher_id is not None or self.teaches is not None:
                raise Refusal("Only a student in a lesson has a teacher.")
        elif self.place_id is not None and self.teaches is None:
            raise Refusal("A lesson is held where its teacher is.")
        if self.teacher_ruling is not None and self.teaches is None:
            raise Refusal("Nothing is planned for a teacher to be ruled on.")
        if self.book_id is not None and not (doing and doing.is_reading):
            raise Refusal("Only a reader has a book.")
        gives = self.teaches or doing
        if self.parma_covers_students is not None and not (gives and gives.is_given):
            raise Refusal("Only one who gives a lesson protects its students.")
        if self.teaches is None or doing is None:
            return
        if self.teacher_id == self.character_id or not self.teaches.is_lesson_of(doing):
            raise Refusal("That isn't the lesson they are to learn.")
        if self.until is not None or self.later:
            raise Refusal(
                "A new lesson is planned with its teacher for a number of seasons."
            )

    def _refuse_odd_work(self) -> None:
        """Refuse what is said of a book that nobody who does this writes or
        copies, and a run that would use up the same raw vis each season."""
        doing, work, sources = self.activity, self.work, self.source_ids
        runs = self.times > 1 or self.until is not None or self.later
        if doing and doing.studies_vis and runs:
            raise Refusal("Raw vis is chosen for one season at a time.")
        if doing is None or not doing.makes_book:
            if work or self.making_id is not None or sources is not None:
                raise Refusal("Only one who writes or copies a book has one to make.")
            return
        if self.until is not None:
            raise Refusal(
                "Work on a book goes on until it is finished, not to a score."
            )
        if sources is not None and not 1 <= len(sources) <= MOST_COPIES:
            raise Refusal(f"A season makes 1 to {MOST_COPIES} copies.")
        if self.making_id is not None and not (work and work.goes_on):
            raise Refusal("Say that they go on with the book they have begun.")
        if doing.name == "writing":
            if sources is not None or (work and work.quickly):
                raise Refusal("Only one who copies a book has one to copy.")
        elif work and work.begins:
            raise Refusal("Only one who writes a book says what is in it.")
        if work and work.until_done and self.times > 1:
            raise Refusal("A run is of so many seasons, or until done, or as it was.")

    def _refuse_odd_quality(self) -> None:
        """Refuse a Source Quality the book doesn't leave to the storyguide, and an
        Adventure that goes on to a score, as what it teaches is known only after."""
        name = self.activity.name if self.activity else None
        if name == "adventure" and self.until is not None:
            raise Refusal("An Adventure is planned for a number of seasons.")
        if self.activity:
            refuse_odd_quality(self.activity, self.ruling)

    def _refuse_long_work(self, context: RuleContext) -> None:
        making = context.making
        assert making is not None
        if making.work.goes_on:
            return
        books = (making.work.begins, *making.sources)
        if any(each and each.kind == "tractatus" for each in books):
            raise Refusal("A tractatus takes one season.")

    def _giving(self, change: Change) -> PlanSeason:
        """The teacher's own half of it. Refusal if they have a plan already, even
        for that lesson, since joining one there is needs no such half."""
        if self.teacher_id is None:
            raise Refusal(NO_SUCH_LESSON)
        theirs = plans_of(change.saga, self.teacher_id)
        for season in _from(self.season, min(self.times, MOST_SEASONS_IN_RUN)):
            if (held := theirs.get(season)) and held.activity:
                raise Refusal(f"Their teacher already has a plan for {season}.")
        return self.teachers_half()

    def teachers_half(self) -> PlanSeason:
        """What of it is the teacher's, for one who plans for both."""
        assert self.teacher_id is not None
        return replace(
            self,
            character_id=self.teacher_id,
            activity=self.teaches,
            teacher_id=None,
            teaches=None,
            ruling=self.teacher_ruling,
            teacher_ruling=None,
        )

    def _changed(self, old: SeasonPlan, place_id: str | None) -> SeasonPlan:
        """`old` as it is to be, but for what joining a lesson or a run settles.
        A new one is left at `place_id`, and so is one that was or is to be in a
        lesson, which is where its teacher is."""
        assert self.activity is not None
        was = old.activity if old.id else None
        in_lesson = self.activity.is_taken or (was is not None and was.is_taken)
        moves = self.place_id is not None or was is None or in_lesson
        covers = self.parma_covers_students
        if covers is None:
            covers = not (was and was.is_given) or old.parma_covers_students
        days, settled = old.days_away, old.days_away_settled
        if when(old) == self.season:
            if self.ruling is not None:
                days = self._days_ruled(self.ruling)
            if self.ruling is not None or old.id in self.read.versions:
                # Whoever plans it knowing of them has settled what comes of them.
                settled = days
        work, making_id, source_ids = self._made_of(old)
        return replace(
            old,
            activity=self.activity,
            place_id=place_id if moves else old.place_id,
            teacher_id=None,
            book_id=self._book(old),
            book_shared=self._shares_book(old),
            days_away=days,
            days_away_settled=settled,
            work_excused=self._is_excused(old if old.id else None),
            source_quality=self._quality(old if old.id else None),
            limit_lifted=self.may_pass(old if old.id else None),
            work=work,
            making_id=making_id,
            source_ids=source_ids,
            # What it says for a student is their teacher's.
            parma_covers_students=covers or not self.activity.is_given,
        )

    def _made_of(
        self, old: SeasonPlan
    ) -> tuple[BookWork | None, str | None, tuple[str, ...]]:
        """The work on a book they write or copy, the one they go on with and what
        they copy, in a season that was planned as `old`."""
        keeps = old.id != "" and is_same_activity(old.activity, self.activity)
        if self.activity is None or not self.activity.makes_book:
            return None, None, ()
        work = self.work or (old.work if keeps else None)
        begun = self.making_id or (old.making_id if keeps else None)
        sources = self.source_ids or (old.source_ids if keeps else ())
        return work, begun if work and work.goes_on else None, sources

    def _joined(
        self, change: Change, new: SeasonPlan, old: SeasonPlan | None
    ) -> SeasonPlan | None:
        """`new` in its teacher's lesson, where that is. None alike for a teacher
        or a Place the asker can't read, for one that isn't there and for a
        teacher who gives no such lesson. Somebody already in the lesson stays in
        it, whoever asks, while it stays where it is. One who has just planned it
        for its teacher may join it where that put it, shown the Place or not, and so
        may one the teacher's side lets in."""
        stays = (
            self.teacher_id is None
            and old is not None
            and is_same_activity(old.activity, new.activity)
        )
        if stays and old:
            new = replace(new, teacher_id=old.teacher_id)
        elif self.teacher_id is not None:
            new = replace(new, teacher_id=self.teacher_id)
        given = lesson_given(change.saga, new)
        if given is None:
            return None
        where = given.place_id
        is_there = stays and old is not None and old.place_id == where
        new = replace(new, place_id=where)
        let_in = is_there or self.let_in or self.teaches is not None
        return new if let_in or _knows_lesson(change, new) else None

    def _placed(
        self,
        change: Change,
        context: RuleContext,
        new: SeasonPlan,
        old: SeasonPlan | None,
    ) -> _Placed | None:
        doing = new.activity
        if doing and doing.is_taken:
            joined = self._joined(change, new, old)
            if joined is None:
                return None
            new = joined
        elif (
            doing and doing.is_reading and not self._may_read(change, context, new, old)
        ):
            return None
        around = in_their_season(change.saga, context, new)
        if change.viewer.standing(context.character) == "anyone":
            known = plans_read(change.viewer, change.saga, context.character)
            around = within_year(around, when(new), known.values())
        if doing and doing.studies_vis and doing.subjects[0].art:
            ahead = seasons_ahead(change.saga, change.viewer, context)
            most = most_pawns(context, ahead, when(new), doing.subjects[0].art)
            around = replace(around, most_pawns=most)
        if doing and doing.makes_book:
            self._refuse_no_work(change, context, new, old)
            used = (*new.source_ids, *([new.making_id] if new.making_id else ()))
            return _Placed(new, around, all(_reads(change, each) for each in used))
        if doing and doing.name == "worship":
            # How strong an aura they can't read is, no plan may tell them: not how
            # many points there are, nor that some other number of them fits.
            known = church_quality(new.place_id, change.saga, change.viewer)
            if not _worships_there(old, new):
                return _Placed(new, replace(around, season_quality=known), True)
            return _Placed(new, around, known is not None)
        source_id = new.book_id if doing and doing.is_reading else new.teacher_id
        return _Placed(new, around, _reads(change, source_id))

    def _refuse_no_work(
        self,
        change: Change,
        context: RuleContext,
        new: SeasonPlan,
        old: SeasonPlan | None,
    ) -> None:
        """Refuse a book that isn't there for them to copy or to go on with, and
        one the asker can't read unless they were to use it already. None of these
        is told from another."""
        if new.work is None:
            raise Refusal("Say what they are to write or copy.")
        keeps = old.source_ids if old and self.source_ids is None else ()
        had = {each.id for each in books_had(change.saga, context.character.id)}
        for each in new.source_ids:
            if each not in had or not (each in keeps or _reads(change, each)):
                raise Refusal(_NO_SUCH_SOURCE)
        if new.activity and new.activity.name == "copying" and not new.source_ids:
            raise Refusal(_NO_SUCH_SOURCE)
        if not new.work.goes_on:
            return
        begun = book_begun(change.saga, new)
        kept = old.making_id if old and self.making_id is None else None
        if begun is None or not (begun.id == kept or _reads(change, begun.id)):
            raise Refusal(_NO_SUCH_WORK)

    def _book(self, old: SeasonPlan) -> str | None:
        """What they are to read, if anything."""
        return (self.book_id or old.book_id) if self._reads_book else None

    def _shares_book(self, held: SeasonPlan | None) -> bool:
        """Whether their storyguide lets them read, in a season that was planned
        as `held`, what another reads then."""
        if not self._reads_book:
            return False
        if self.ruling is not None and self.ruling.shares_book is not None:
            return self.ruling.shares_book
        if held is None:
            return False
        return held.book_shared and held.book_id == self._book(held)

    def _may_read(
        self,
        change: Change,
        context: RuleContext,
        new: SeasonPlan,
        old: SeasonPlan | None,
    ) -> bool:
        """Whether the book is there for them, and one the asker can read or that
        they were to read already. None of these is told from another."""
        keeps = self.book_id is None and old is not None and old.book_id == new.book_id
        if new.book_id is None or not (keeps or _reads(change, new.book_id)):
            return False
        had = books_had(change.saga, context.character.id)
        return any(each.id == new.book_id for each in had)

    def _checked(
        self, placed: _Placing, new: SeasonPlan, old: SeasonPlan | None = None
    ) -> _Placed:
        """`new` in its lesson or with its book. Refusal if it can't be carried
        out as everyone now is. `old` is what it is to change."""
        assert self.activity is not None
        found = placed(new, old)
        if found is None:
            raise Refusal(NO_SUCH_BOOK if self.activity.is_reading else NO_SUCH_LESSON)
        plan, context = found.plan, found.context
        lost = time_lost(context.character, when(plan), plan.days_away)
        # First, since which of a hidden book's hindrances it gave way to would tell
        # them apart.
        stops = insight_hindrance(context, self.activity) or season_hindrance(
            context, self.activity, lost
        )
        if stops:
            told = stops.told(knows_source=found.knows_source)
            raise BookTaken(told) if stops is BOOK_TAKEN else Refusal(told)
        return found

    def _rest_of_run(
        self,
        context: RuleContext,
        first: SeasonPlan,
        plans: dict[SeasonYear, SeasonPlan],
        placed: _Placing,
    ) -> list[SeasonPlan]:
        """The plans after the first of a new run. One made "until done" stops
        before a season they can't spend so, as one whose lesson they can't join or
        which they are away for the whole of, and goes on from there once it can."""
        assert self.activity is not None
        again = replace(
            first,
            id="",
            days_away=0,
            days_away_settled=0,
            work_excused=self._is_excused(None),
            source_quality=self._quality(None),
            limit_lifted=self.may_pass(None),
            book_shared=self._shares_book(None),
        )
        rest: list[SeasonPlan] = []
        for season in self._seasons(context)[1:]:
            new = replace(again, year=season.year, season=season.season)
            if (held := plans.get(season)) and held.activity is None:
                days, settled = held.days_away, held.days_away_settled
                new = replace(
                    new, id=held.id, days_away=days, days_away_settled=settled
                )
            # They go on with the book of the first, which the asker may not read.
            uses_book = self.activity.is_reading or self.activity.makes_book
            old = first if uses_book else None
            if _is_endless(self.until, first.work):
                found = placed(new, old)
                lost = time_lost(context.character, season, new.days_away)
                if not found or season_hindrance(found.context, self.activity, lost):
                    break
                before = (first, *rest, *plans.values())
                if studied_twice(context, [new], before):
                    break
            if held and held.activity:
                name = context.character.name or UNNAMED
                raise Refusal(f"{name} already has a plan for {season}.")
            rest.append(self._checked(placed, new, old).plan)
        return rest

    def _refuse_outright(self, context: RuleContext) -> None:
        """Refuse a season that can't be planned for the character, and a run of
        no such length."""
        who = context.character
        if who.play_state == "In Creation":
            raise Refusal("A character In Creation has no seasons to plan yet.")
        if is_dead(who):
            raise Refusal("The dead have no seasons to plan.")
        now = season_of(context.saga.date)
        if order_of(self.season) < order_of(now):
            raise Refusal(f"{self.season} is over, so nothing can be planned for it.")
        if self.activity is not None:
            self._refuse_too_far(self.season, now)
        if not 1 <= self.times <= MOST_SEASONS_IN_RUN:
            raise Refusal(f"A run is of 1 to {MOST_SEASONS_IN_RUN} seasons.")
        if self.until is not None and not 1 <= self.until <= MOST_GOAL:
            raise Refusal(f"A run goes on to a score from 1 to {MOST_GOAL}.")
        if self.times > 1 and (self.until is not None or self.later):
            raise Refusal("A run is of so many seasons, or until done, or as it was.")

    def _refuse_too_far(self, season: SeasonYear, now: SeasonYear) -> None:
        if season.year > min(now.year + MOST_YEARS_AHEAD, LAST_YEAR):
            raise Refusal(
                f"A season is planned at most {MOST_YEARS_AHEAD} years ahead."
            )

    def _days_ruled(self, ruling: SeasonRuling) -> int:
        _refuse_days(self.season, ruling.days_away)
        return ruling.days_away

    def _is_excused(self, held: SeasonPlan | None) -> bool:
        """Whether a season that was planned as `held` counts as work they owe,
        whatever they do with it."""
        if self.ruling is not None and self.ruling.work_excused is not None:
            return self.ruling.work_excused
        if held is None or self.activity is None:
            return False
        same_work = self.work is None or self.work == held.work
        return (
            held.work_excused
            and same_work
            and is_same_activity(held.activity, self.activity)
        )

    def _quality(self, held: SeasonPlan | None) -> int | None:
        """What their storyguide says a season that was planned as `held` is
        worth."""
        if self.ruling is not None and self.ruling.source_quality is not None:
            return self.ruling.source_quality
        if held is None or not is_same_activity(held.activity, self.activity):
            return None
        return held.source_quality

    def may_pass(self, held: SeasonPlan | None) -> bool:
        """Whether a season that was planned as `held` may take them past a score
        they would stop at."""
        if self.ruling is not None and self.ruling.lifts_limit is not None:
            return self.ruling.lifts_limit
        if held is None or self.activity is None:
            return False
        work = self.work or held.work
        learns = work.exposure if work else self.activity.learnt
        return (
            held.limit_lifted
            and is_same_activity(held.activity, self.activity)
            and {each.key for each in learns} == {each.key for each in held.learnt}
        )

    def _ruled(self) -> str:
        """What the Diary adds of a storyguide's ruling."""
        if self.ruling is None:
            return ""
        days = self.ruling.days_away
        away = f" They are away for {_days_of(self.season, days)}."
        excused = " It counts as work they owe."
        shared = " They may read it while another does."
        given = self.ruling.source_quality
        worth = f" Its Source Quality is {given}."
        lifted = " They may pass a score they would stop at."
        return (
            worth * (given is not None)
            + away * (days > 0)
            + excused * bool(self.ruling.work_excused)
            + shared * bool(self.ruling.shares_book and self._reads_book)
            + lifted * bool(self.ruling.lifts_limit)
        )

    @property
    def _reads_book(self) -> bool:
        return self.activity is not None and self.activity.is_reading

    def _refuse_drop(
        self, change: Change, who: Character, plans: list[SeasonPlan]
    ) -> None:
        """Only their storyguide drops a plan that says they are away."""
        if any(each.days_away for each in plans) and not change.viewer.runs(who):
            raise Refusal(
                "Their storyguide has said that they are away, so only the "
                "storyguide can drop that plan. You can still change it."
            )

    def _refuse_too_little_work(
        self,
        context: RuleContext,
        plans: dict[SeasonYear, SeasonPlan],
        seasons: list[SeasonYear],
    ) -> None:
        """Refuse what takes them from work they owe in any year of `seasons`."""
        assert self.activity is not None
        others = [each for season, each in plans.items() if season not in seasons]
        for year, count in Counter(each.year for each in seasons).items():
            spent = spent_in(year, others)
            if short := too_little_work(context, year, self.activity, count, spent):
                raise TooLittleWork(short)

    def _changing(
        self, held: SeasonPlan | None, plans: dict[SeasonYear, SeasonPlan]
    ) -> list[SeasonPlan]:
        """The plans there are already that this changes."""
        if held is None or held.activity is None:
            if self.activity is None or self.later:
                raise Refusal(f"Nothing is planned for {self.season}.")
            return [held] if held else []
        if not self.later or not held.run_id:
            return [held]
        return [
            each
            for season, each in plans.items()
            if each.run_id == held.run_id
            and not each.applied
            and order_of(season) >= order_of(self.season)
        ]

    def _drop(self, change: Change, name: str, plans: list[SeasonPlan]) -> str:
        for each in plans:
            change.write.delete(SeasonPlan, each.id)
        return f"{name} has no plan for {self._span([when(e) for e in plans])} now."

    def _change_rest(
        self,
        change: Change,
        plans: list[SeasonPlan],
        changing: list[SeasonPlan],
    ) -> tuple[str, str]:
        """Save what is left of a run, and say when it is and what it is to come to.
        It keeps its goal if they go on doing the same as in `changing`, which these
        were."""
        goal = self._goal(changing)
        # A new id, as a run that gets to its goal drops all that is left of it.
        work = plans[0].work
        run_id = self._run_kept(changing, plans[0]) or _run_id(
            len(plans), _is_endless(goal, work)
        )
        for each in plans:
            reveals = revealed_by_lesson(change.saga, each)
            change.write.put(replace(each, run_id=run_id, goal=goal))
            reveal_agreed(change, reveals, self.agreed)
        return self._span([when(each) for each in plans]), _aim(goal, work)

    def _place(self, change: Change, who: Character) -> str | None:
        """Refuse a Place the asker can't read, one that isn't there and any other
        kind of record in the same words."""
        if self.place_id is not None:
            stored = seen(change.viewer, change.saga, self.place_id)
            if stored is None or not isinstance(stored.record, Place):
                raise Refusal("There is no such Place to spend a season at.")
            return self.place_id
        return home_place(change.viewer, change.saga, who)

    def _seasons(self, context: RuleContext) -> list[SeasonYear]:
        """The seasons it is for, the first first."""
        assert self.activity is not None
        now = season_of(context.saga.date)
        endless = context.making is not None and context.making.work.until_done
        if self.until is None and not endless:
            seasons = list(_from(self.season, self.times))
            self._refuse_too_far(seasons[-1], now)
            return seasons
        most = MOST_SEASONS_IN_RUN
        if self.until is None:
            takes = min(seasons_to_finish(context) or most, most)
        else:
            takes = seasons_until(context, self.activity, self.until, most)
        seasons = _from(self.season, takes or most)
        last = min(now.year + MOST_YEARS_AHEAD, LAST_YEAR)
        return [each for each in seasons if each.year <= last]

    def _made(
        self, who: Character, activity: Activity, place_id: str | None
    ) -> SeasonPlan:
        return SeasonPlan(
            id="",
            character_id=who.id,
            year=self.season.year,
            season=self.season.season,
            activity=activity,
            place_id=place_id,
        )

    def _span(self, seasons: list[SeasonYear]) -> str:
        first, last = seasons[0], seasons[-1]
        if first == last:
            return str(first)
        return f"{len(seasons)} seasons from {first} to {last}"


def refuse_odd_quality(activity: Activity, ruling: SeasonRuling | None) -> None:
    """Refuse a ruled Source Quality that the book doesn't leave to the storyguide."""
    name, given = activity.name, ruling.source_quality if ruling else None
    if given is None:
        return
    if name not in RULED_QUALITY:
        raise Refusal("Only an Adventure or Practice is given a Source Quality.")
    least, most = RULED_QUALITY[name]
    if not is_whole_number(given) or not least <= given <= most:
        called = activity_label(name)
        raise Refusal(f"{called} has a Source Quality from {least} to {most}.")


def home_place(viewer: Viewer, saga: SagaReads, who: Character) -> str | None:
    """Where a new plan of theirs is if none is said. None for a covenant the
    asker isn't shown, which its Place would tell them of."""
    home = seen(viewer, saga, who.covenant_id) if who.covenant_id else None
    if home is None or not isinstance(home.record, Covenant):
        return None
    return home.record.place_id


def plans_of(saga: SagaReads, character_id: str) -> dict[SeasonYear, SeasonPlan]:
    return {
        when(stored.record): stored.record
        for stored in saga.season_plans(character_id=character_id)
    }


def plans_read(
    viewer: Viewer, saga: SagaReads, who: Character
) -> dict[SeasonYear, SeasonPlan]:
    """As `plans_of`, as `viewer` may read them. A teacher who lets `who` into a
    lesson is stopped by nothing they can't read, since being stopped would tell of
    it."""
    plans = plans_of(saga, who.id)
    if viewer.standing(who) != "anyone":
        return plans
    return {season: as_anyone_reads(each) for season, each in plans.items()}


def _reads(change: Change, record_id: str | None) -> bool:
    return bool(record_id) and seen(change.viewer, change.saga, record_id) is not None


def _knows_lesson(change: Change, plan: SeasonPlan) -> bool:
    """Whether the asker can read a student's teacher, and where the lesson is."""
    at = plan.place_id
    return _reads(change, plan.teacher_id) and (not at or _reads(change, at))


def _worships_there(old: SeasonPlan | None, new: SeasonPlan) -> bool:
    """Whether they were to worship at the same Place already, and alike."""
    return (
        old is not None
        and old.id != ""
        and old.activity == new.activity
        and old.place_id == new.place_id
    )


def _refuse_days(season: SeasonYear, days: int) -> None:
    if not is_whole_number(days) or not 0 <= days <= days_in(season):
        raise Refusal(f"{season} has {days_in(season)} days.")


def _days_of(season: SeasonYear, days: int) -> str:
    return f"{days} day{'s' * (days != 1)} of {season}"


def _aim(goal: int | None, work: BookWork | None) -> str:
    if work and work.until_done:
        return ", until it is finished"
    return f", until they have a score of {goal}" if goal else ""


def _works_until_done(plan: SeasonPlan) -> bool:
    return plan.work is not None and plan.work.until_done


def has_same_book(
    plan: SeasonPlan,
    work: BookWork,
    making_id: str | None,
    source_ids: tuple[str, ...] | None,
) -> bool:
    """Whether that `work` is on the book of `plan`, where None keeps its own."""
    was = plan.work
    return (
        was is not None
        and (was.begins, was.goes_on) == (work.begins, work.goes_on)
        and making_id in (None, plan.making_id)
        # A copy they have begun may be gone on with from another of the same book.
        and (work.goes_on or source_ids in (None, plan.source_ids))
    )


def _is_endless(goal: int | None, work: BookWork | None) -> bool:
    """Whether a run goes on until something is done."""
    return bool(goal) or (work is not None and work.until_done)


def _run_id(seasons: int, endless: bool) -> str:
    return secrets.token_hex(12) if seasons > 1 or endless else ""


def _from(season: SeasonYear, count: int) -> Iterator[SeasonYear]:
    for _ in range(count):
        yield season
        season = next_season(season)


@dataclass(frozen=True, slots=True)
class Went:
    """Somebody who was away, and how many days of the season were entered for
    them as it was read."""

    character_id: str
    instead_of: int


@dataclass(frozen=True, slots=True, kw_only=True)
class DaysAway(Command):
    """Say that each of them is away for so many days of the season it is now, in
    place of any said before. Somebody with no plan is left without one."""

    line_kind = "plan"
    #: Nothing, as each entry of its Diary is about everyone read, and a plan
    #: made meanwhile is no reason to refuse it: `who` says what it replaces.
    read: RecordsRead = field(init=False, default=RecordsRead({}))
    season: SeasonYear
    days: int
    who: tuple[Went, ...]

    def apply(self, change: Change) -> str:
        if self.season != season_of(change.saga.info().date):
            raise Refusal(f"It isn't {self.season} any more.", reason="stale")
        _refuse_days(self.season, self.days)
        ids = [each.character_id for each in self.who]
        if not ids or len(set(ids)) < len(ids):
            raise Refusal("Say who was away, each of them once.")
        told = ""
        for each in self.who:
            if each.instead_of == self.days:
                self._held(change, each)
                continue
            # An entry for each, as whoever reads of one may not know of another.
            if told:
                change.enter(DiaryLine(told, "plan"), ())
            told = self._say_away(change, each)
        return told

    def _held(self, change: Change, went: Went) -> tuple[Character, SeasonPlan | None]:
        """Who that is, and the plan they have. Refusal if they can't be away, or
        other days were entered for them since."""
        who = change.saga.get(Character, went.character_id).record
        name = who.name or UNNAMED
        if not has_days(who):
            raise Refusal(f"{name} has no season to be away from.")
        held = plans_of(change.saga, who.id).get(self.season)
        if held is not None and held.applied:
            raise Refusal(f"What {name} did with {self.season} is already worked out.")
        if (held.days_away if held else 0) != went.instead_of:
            raise Refusal(
                f"The days {name} is away changed since this was read.",
                reason="stale",
            )
        return who, held

    def _say_away(self, change: Change, went: Went) -> str:
        who, held = self._held(change, went)
        name = who.name or UNNAMED
        if held is None:
            change.write.create(
                SeasonPlan(
                    id="",
                    character_id=who.id,
                    year=self.season.year,
                    season=self.season.season,
                    activity=None,
                    days_away=self.days,
                )
            )
        elif held.activity is None and not self.days:
            change.write.delete(SeasonPlan, held.id)
        else:
            change.write.put(replace(held, days_away=self.days))
        if not self.days:
            return f"{name} isn't away in {self.season}."
        return f"{name} is away for {_days_of(self.season, self.days)}."


@dataclass(frozen=True, slots=True, kw_only=True)
class SetDefaultPlan(CharacterCommand):
    """Say what a character does with each season nobody planned, or None for what
    the rule says."""

    line_kind = "plan"
    called = "A default's change"
    activity: Activity | None

    def changed(self, context: RuleContext) -> Character:
        if self.activity and (stops := season_hindrance(context, self.activity)):
            raise ValueError(stops.words)
        return replace(context.character, default_plan=self.activity)

    def said(self, before: RuleContext, after: RuleContext) -> str:
        name = after.character.name or UNNAMED
        if self.activity is None:
            return f"{name} spends a season nobody planned as the rules say."
        did = season_label(after, self.activity)
        return f"{name} spends a season nobody planned in {did}."
