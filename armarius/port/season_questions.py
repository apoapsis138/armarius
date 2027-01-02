"""What each thing a season may be spent at asks of whoever plans it.

Pattern: Strategy, a dict by activity. Each reads what it needs of the saga,
then adds its own questions to a form's, so that Plan Season knows none of them
by name.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..calendarium import SeasonYear
from ..catalog import Ability, Citation, StudySource
from ..commands import (
    OpenBook,
    PlanSeason,
    RecordsRead,
    Refusal,
    SourcesBefore,
    books_had,
    opened,
)
from ..commands.season_work import when
from ..records import (
    ARTS,
    FORMS,
    MOST_DAYS_IN_SEASON,
    TECHNIQUES,
    UNNAMED,
    Activity,
    ActivityName,
    Art,
    Book,
    BookWork,
    Character,
    Covenant,
    PlanSubject,
    SeasonPlan,
    TypedBook,
    TypedTeacher,
    is_same_activity,
    is_whole_number,
)
from ..rules import (
    ADVENTURE_CITATION,
    COPYING_CITATION,
    EXPOSURE_CITATION,
    IGNORANCE_CITATION,
    LAB_HELP_CITATION,
    NO_AURA,
    OPENING_CITATION,
    PRACTICE_CITATION,
    READING_CITATION,
    SPELLS_CITATION,
    TEACHING_CITATION,
    TRAINING_CITATION,
    VIS_STUDY_CITATION,
    WORSHIP_CITATION,
    WRITING_CITATION,
    ActingAura,
    Lesson,
    Making,
    RuleContext,
    ability_access,
    arts_hindrance,
    asks_presence,
    default_activity,
    has_the_gift,
    insight_picks,
    subject_label,
    subject_score,
    unread_subjects,
    untaught_closer,
    within_year,
)
from ..seats import Viewer, seen
from ..store import SagaReads
from .entry_choices import Asking, listed_ability
from .forms import Question
from .lessons import Lessons
from .reveals import Exposed
from .sheet import Entry, Fact, Group, SeasonKind, SectionView, Summary, with_text
from .subject import Subject


@dataclass(frozen=True, slots=True, kw_only=True)
class Planner:
    """Whoever plans a season, and whose season it is."""

    viewer: Viewer
    found: Subject
    #: What there is to join and who could teach them; None for what they do by
    #: default, which is never a lesson.
    lessons: Lessons | None = None
    #: What they had to learn from before play; None for a season in play.
    before: SourcesBefore | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Began:
    """What the questions start from: what they did before, or are to do."""

    activity: Activity | None = None
    book_id: str | None = None
    teacher_id: str | None = None
    #: Whether their Parma Magica covered their students.
    covers: bool = True
    #: What they did to a book they wrote or copied, the one it went on with or
    #: made, and what they copied.
    work: BookWork | None = None
    making_id: str | None = None
    source_ids: tuple[str, ...] = ()
    #: Where they spent it, and the Source Quality their storyguide gave it.
    place_id: str | None = None
    source_quality: int | None = None
    #: The teacher or the book that isn't in the saga, for a season before play.
    typed_teacher: TypedTeacher | None = None
    typed_book: TypedBook | None = None
    #: The plans being changed, whatever they are of: that season's, and those of
    #: its run if they change too. Empty for a season with nothing planned.
    changes: tuple[SeasonPlan, ...] = ()

    @property
    def keeps(self) -> bool:
        """Whether it starts from the plan being changed, which keeps whatever of
        it the asker isn't shown."""
        return self.activity is not None and bool(self.changes)


#: The lesson somebody would be in that season, with their plan at that Place.
type InLessonThen = Callable[[SeasonYear, str | None], Lesson | None]


@dataclass(frozen=True, slots=True, kw_only=True)
class Partner:
    """The other one in a lesson that is planned for its teacher and its student
    at once."""

    who: Subject
    plans: tuple[SeasonPlan, ...]
    lesson: InLessonThen
    #: What they would do as its student; None for its teacher.
    takes: Activity | None = None

    def with_both(self, mine: PlanSeason) -> PlanSeason:
        """`mine`, with what it plans for them as well."""
        both = replace(
            mine, read=RecordsRead({**mine.read.versions, **self.who.read.versions})
        )
        if self.takes is None:
            return both
        return replace(
            both,
            character_id=self.who.character.id,
            activity=self.takes,
            teacher_id=mine.character_id,
            teaches=mine.activity,
            teacher_ruling=mine.ruling,
            ruling=None,
        )

    def why_not(self, both: PlanSeason) -> Refusal | None:
        """What of theirs it would be refused for."""
        theirs = both if self.takes else both.teachers_half()
        refusal = theirs.why_not(
            self.who.context,
            self.plans,
            lambda plan: replace(
                as_planned(self.who.context, plan, self.plans),
                lesson=self.lesson(when(plan), plan.place_id),
            ),
        )
        name = self.who.character.name or UNNAMED
        return Refusal(f"{name}: {refusal}") if refusal else None


def as_planned(
    context: RuleContext, plan: SeasonPlan, plans: tuple[SeasonPlan, ...]
) -> RuleContext:
    """`context` with what its character studies earlier in the year of `plan`, by
    all their `plans`, and whether it takes them past a score they would stop at."""
    there = within_year(context, when(plan), plans)
    return replace(there, limit_lifted=plan.limit_lifted)


def _exposes_nobody(_: SeasonYear, __: str | None) -> Exposed:
    return Exposed()


@dataclass(frozen=True, slots=True, kw_only=True)
class Doing:
    """What the answers to an activity's questions come to."""

    #: None while one is missing or wrong.
    activity: Activity | None = None
    book: OpenBook | None = None
    #: False for a book they read or a teacher they have already, whom the asker
    #: isn't shown.
    knows_source: bool = True
    #: Whom they join; None for somebody they are with already.
    teacher_id: str | None = None
    #: The teacher or the book that isn't in the saga, for a season before play.
    typed_teacher: TypedTeacher | None = None
    typed_book: TypedBook | None = None
    #: Where a study of raw vis before play was, and what its stress die came to.
    vis_place_id: str | None = None
    stress_die: int | None = None
    botched: bool = False
    #: Whether it may be planned until done, which for a teacher or a Place that
    #: not everyone knows of would tell how long they go on.
    may_last: bool = True
    #: What their teacher is to be planned to give; None if that is planned.
    teaches: Activity | None = None
    #: Whether their Parma Magica covers their students; None for no teacher.
    covers: bool | None = None
    lesson: InLessonThen | None = None
    #: Where the lesson they join is; None if they may be anywhere.
    where: str | None = None
    partner: Partner | None = None
    #: What they do to a book they write or copy.
    work: BookWork | None = None
    #: The book they go on with and what they copy, as Plan Season is told of them:
    #: None for one they have already that the asker isn't shown.
    making_id: str | None = None
    source_ids: tuple[str, ...] | None = None
    #: All that bears on that work in a season.
    making: Callable[[SeasonYear], Making] | None = None
    #: The Source Quality their storyguide gives it, or gave it; None if nobody has.
    quality: int | None = None
    #: What it is worth if nobody gives it one; None if that is nothing.
    usual: int | None = None
    #: How strong the Divine aura is at each Place it may be at, and the one to
    #: start from, or empty for none; None for what may be anywhere.
    churches: Mapping[str, int] | None = None
    church: str = ""
    #: The aura of each Place as far as the asker may know it, if it bears on what
    #: they gain; None if it doesn't.
    auras: Mapping[str, ActingAura] | None = None
    #: As `RuleContext.most_pawns`.
    most_pawns: int | None = None
    #: Whether it is planned for no more than one season, unless until done.
    once: bool = False
    #: Whose names it would tell, if they were to spend that season so at that
    #: Place.
    exposes: Callable[[SeasonYear, str | None], Exposed] = _exposes_nobody
    #: Who would share that season with them at that Place.
    people: Callable[[SeasonYear, str | None], tuple[SectionView, ...]] | None = None
    #: What to know before answering, shown whatever is answered.
    tables: tuple[SectionView, ...] = ()

    @property
    def book_id(self) -> str | None:
        """As Plan Season is told of it: None keeps the one they read already."""
        return self.book.book.id if self.book and self.knows_source else None

    def around(
        self,
        context: RuleContext,
        season: SeasonYear,
        place_id: str | None = None,
        *,
        shared: bool,
    ) -> RuleContext:
        """`context` with the book as they would read it that season, in the lesson
        they would be in, with the book they would work on, in that church or in the
        aura there."""
        reading = self.book.reading(season, shared=shared) if self.book else None
        lesson = self.lesson(season, place_id) if self.lesson else None
        making = self.making(season) if self.making else None
        if making and self.work:
            making = replace(making, work=self.work)
        if self.churches is not None:
            quality = self.churches.get(place_id or "")
            context = replace(context, season_quality=quality)
        if self.auras is not None:
            aura = self.auras.get(place_id or "", NO_AURA)
            context = replace(context, aura=aura, most_pawns=self.most_pawns)
        return replace(context, reading=reading, lesson=lesson, making=making)


#: Asks what the activity must for a season.
type Asks = Callable[[Asking, SeasonYear], Doing]


#: What an activity asks of a planner. It is called inside its form's snapshot,
#: and what it gives reads no saga.
type Reads = Callable[[SagaReads, Planner, Began], Asks]


@dataclass(frozen=True, slots=True)
class Sort:
    """What kind of season an activity makes, and where the book has it."""

    kind: SeasonKind
    citation: Citation


#: Everything a season may be planned for, whether or not a form offers it.
SORTS: Final[Mapping[ActivityName, Sort]] = {
    "exposure": Sort("work", EXPOSURE_CITATION),
    "practice": Sort("study", PRACTICE_CITATION),
    "adventure": Sort("adventure", ADVENTURE_CITATION),
    "worship": Sort("other", WORSHIP_CITATION),
    "other": Sort("work", EXPOSURE_CITATION),
    "reading": Sort("study", READING_CITATION),
    "vis_study": Sort("study", VIS_STUDY_CITATION),
    "teaching": Sort("writing", TEACHING_CITATION),
    "taught": Sort("study", TEACHING_CITATION),
    "training": Sort("writing", TRAINING_CITATION),
    "trained": Sort("study", TRAINING_CITATION),
    "writing": Sort("writing", WRITING_CITATION),
    "copying": Sort("writing", COPYING_CITATION),
    "opening_the_arts": Sort("study", OPENING_CITATION),
    "learning_spells_from_teacher": Sort("study", SPELLS_CITATION),
    "lab_help": Sort("work", LAB_HELP_CITATION),
}


#: As `Reads`, for a default of everyone like the character in the context, who
#: is nobody, starting from what that default was.
type Usual = Callable[[RuleContext, Activity | None], Asks]


@dataclass(frozen=True, slots=True, kw_only=True)
class Offered:
    """One thing a season may be spent at, as a list to pick from has it."""

    about: str
    reads: Reads
    #: What it is called in the list; empty for what it is called anywhere.
    label: str = ""
    #: None for what can't be anybody's default.
    usual: Usual | None = None


def _exposure(_: SagaReads, planner: Planner, began: Began) -> Asks:
    context = planner.found.context
    start = began.activity or default_activity(context)
    had = start.subjects if start else ()
    subjects = learnable(context, had)
    return _exposure_to(had, subjects, subjects_listed(context, subjects))


def _usual_exposure(context: RuleContext, was: Activity | None) -> Asks:
    """Any Ability, and any Art for a magus: who can't learn it is passed over."""
    start = was or default_activity(context)
    had = start.subjects if start else ()
    arts = context.character.type == "magus"
    return _exposure_to(had, *anyones_subjects(context, had, arts=arts))


def anyones_subjects(
    context: RuleContext, had: tuple[PlanSubject, ...], *, arts: bool
) -> tuple[dict[str, PlanSubject], SectionView]:
    """What they `had`, every Ability, and the `arts` if so, by what each is picked
    by and as a list to pick from, for a default of more than one character."""
    every = (
        *had,
        *(
            PlanSubject(ability_id=each.id)
            for each in context.catalog.entries.values()
            if isinstance(each, Ability)
        ),
        *(PlanSubject(art=each) for each in ARTS if arts),
    )
    subjects = {subject_key(each): each for each in every}
    listed = subjects_listed(context, subjects)
    # Nobody has a score yet, so none is said.
    unscored = tuple(replace(each, alone="") for each in listed.entries)
    groups = tuple(
        replace(each, title="Abilities") if each.key == _MORE else each
        for each in listed.groups
    )
    return subjects, replace(listed, entries=unscored, groups=groups)


def _exposure_to(
    had: tuple[PlanSubject, ...],
    subjects: Mapping[str, PlanSubject],
    listed: SectionView,
) -> Asks:
    """The one or two of `subjects` it is to, starting from those it
    `had`."""

    def asks(asking: Asking, _: SeasonYear) -> Doing:
        made = asked_exposure(asking, had, subjects, listed, "Experience in")
        return Doing(
            activity=Activity(name="exposure", subjects=made) if made else None
        )

    return asks


def days_said(asking: Asking) -> int | None:
    """The days away ruled on the form, which it asks last; None while that is no
    number of them."""
    days = asking.given.get("days_away")
    if is_whole_number(days) and 0 <= days <= MOST_DAYS_IN_SEASON:
        return days
    return None


def asked_exposure(
    asking: Asking,
    had: tuple[PlanSubject, ...],
    subjects: Mapping[str, PlanSubject],
    listed: SectionView,
    label: str,
) -> tuple[PlanSubject, ...] | None:
    """The one or two of `subjects` a season exposes them to; None while either is
    missing, or if they are the same."""
    one = asking.picked(
        Question(
            key="first",
            label=label,
            kind="pick",
            now=subject_key(had[0]) if had else "",
            listing=listed,
            opens=label.title(),
        )
    )
    learnt = [which_subject(asking, "first", subjects.get(one))]
    other = asking.picked(
        Question(
            key="second",
            label="…and in",
            kind="pick",
            now=subject_key(had[1]) if len(had) > 1 else _ALONE,
            listing=replace(listed, entries=(_ONE_ONLY, *listed.entries)),
            opens="And In",
            note="One subject gets 2, or two get 1 each.",
        )
    )
    if other != _ALONE:
        learnt.append(which_subject(asking, "second", subjects.get(other)))
    made = tuple(each for each in learnt if each is not None)
    if len(made) < len(learnt):
        return None
    if len({each.key for each in made}) < len(made):
        asking.wrong("Pick two different subjects.")
        return None
    return made


#: The value of the book they read or the lesson they are in already, which the
#: asker isn't shown.
KEPT: Final = "(kept)"
_NO_BOOKS: Final = "They have no book to read."
_BOOK_COLUMNS: Final = ("Title", "Kind", "Level", "Quality", "Where", "Free")


@dataclass(frozen=True, slots=True)
class Shelf:
    """The books they have that the asker is shown, and where each is."""

    books: Mapping[str, OpenBook]
    where: Mapping[str, str]
    #: What everyone else who reads one is called, by id; none for somebody the
    #: asker isn't shown.
    readers: Mapping[str, str]

    def named(self) -> dict[str, str]:
        """Each to pick, said with where it is if another reads the same."""
        said = {id: _as_picked(each.book) for id, each in self.books.items()}
        every = list(said.values())
        return {
            id: f"{words}, {self.where[id]}" if every.count(words) > 1 else words
            for id, words in said.items()
        }

    def listed(self, season: SeasonYear, chosen: str) -> SectionView:
        entries: list[Entry] = []
        notes: list[str] = []
        for id, each in self.books.items():
            book = each.book
            taken = each.reading(season, shared=False).is_taken
            entries.append(
                Entry(
                    key=id,
                    cells=(
                        book.title,
                        book.kind.capitalize(),
                        "" if book.level is None else str(book.level),
                        str(book.quality),
                        self.where[id],
                        "✘ Taken" if taken else "Yes",
                    ),
                )
            )
            by = [self.readers.get(plan.character_id) for plan in each.readers(season)]
            notes += [
                f"{who} is to read {book.title} that season." for who in by if who
            ]
        return SectionView(
            key="books_to_read",
            title="Books They Can Read",
            columns=_BOOK_COLUMNS,
            numeric_columns=("Level", "Quality"),
            entries=tuple(entries),
            empty=_NO_BOOKS,
            notes=tuple(notes),
            chosen=chosen if chosen in self.books else "",
        )


def _as_picked(book: Book) -> str:
    level = "" if book.level is None else f"Level {book.level}, "
    return f"{book.title} ({book.kind}, {level}Quality {book.quality})"


def shelf_of(saga: SagaReads, viewer: Viewer, found: Subject) -> Shelf:
    with saga.snapshot():
        had = [
            e for e in books_had(saga, found.character.id) if seen(viewer, saga, e.id)
        ]
        had.sort(key=lambda each: (each.title.casefold(), each.id))
        books = {each.book.id: each for each in opened(saga, found.context, had)}
        home = seen(viewer, saga, found.character.covenant_id or "")
        library = "Their covenant's"
        if home is not None and isinstance(home.record, Covenant) and home.record.name:
            library = f"{home.record.name} library"
        readers: dict[str, str] = {}
        for each in {
            plan.character_id for one in books.values() for plan in one.others
        }:
            reader = seen(viewer, saga, each)
            if reader is not None and isinstance(reader.record, Character):
                readers[each] = reader.record.name or UNNAMED
        where = {e.id: "Their own" if e.character_id else library for e in had}
        return Shelf(books=books, where=_told_apart(had, where), readers=readers)


def _told_apart(had: list[Book], where: dict[str, str]) -> dict[str, str]:
    """`where` each book is, and which copy it is if more there are just like it."""
    alike: dict[tuple[str, str], list[str]] = {}
    for each in had:
        alike.setdefault((_as_picked(each), where[each.id]), []).append(each.id)
    return {
        id: f"{at}, copy {nth}" if len(ids) > 1 else at
        for (_, at), ids in alike.items()
        for nth, id in enumerate(ids, 1)
    }


def _reading(saga: SagaReads, planner: Planner, began: Began) -> Asks:
    viewer, found = planner.viewer, planner.found
    shelf = shelf_of(saga, viewer, found)
    named, now, kept = shelf.named(), began.book_id or "", None
    if began.keeps and now and seen(viewer, saga, now) is None:
        hidden = [
            each for each in books_had(saga, found.character.id) if each.id == now
        ]
        book = next(iter(opened(saga, found.context, hidden)), None)
        kept = Doing(activity=began.activity, book=book, knows_source=False)
        named, now = {KEPT: "The one they read already", **named}, KEPT
    before = began.activity
    was = subject_key(before.subjects[0]) if before else ""

    def asks(asking: Asking, season: SeasonYear) -> Doing:
        picked = asking.pick("book", "Book", named, now, unmade="(choose the book...)")
        tables = (shelf.listed(season, picked),)
        if not named:
            asking.wrong(_NO_BOOKS)
        if kept is not None and picked == KEPT:
            doing = kept
        elif picked in shelf.books:
            book = shelf.books[picked]
            learnt = learnt_from(asking, book.book, was)
            activity = Activity(name="reading", subjects=(learnt,)) if learnt else None
            doing = Doing(activity=activity, book=book)
        else:
            doing = Doing()
        reads = doing.activity
        if reads and reads.studies_art:
            reads = with_insight(asking, asking.context, reads, before)
            reads = in_presence(asking, reads, before, "reading")
        return replace(doing, activity=reads, tables=tables)

    return asks


def learnt_from(asking: Asking, book: Book, was: str) -> PlanSubject | None:
    """What they are to learn from it: what it is about, unless they can't read
    it and learn of something else for that."""
    instead = {
        subject_key(each): each for each in unread_subjects(asking.context, book)
    }
    if not instead:
        return book.subject
    context = asking.context
    picked = asking.pick(
        "instead",
        "Learn about",
        {key: subject_label(context, each) for key, each in instead.items()},
        was,
        note="They can't read this book, so it teaches them something spiritual "
        f"({context.catalog.cite(IGNORANCE_CITATION)}).",
        unmade="(choose the subject...)",
    )
    return instead.get(picked)


def with_insight(
    asking: Asking, context: RuleContext, doing: Activity, was: Activity | None
) -> Activity:
    """`doing`, the study of an Art by whoever `context` is of, with the others
    they pick beside it, if what they hold lets them. It starts from what they
    picked before, for what it `was`."""
    subject = doing.subjects[0]
    picking = insight_picks(context, subject)
    had = was.secondary_insight_arts if was else ()
    others: tuple[Art, ...] = FORMS if subject.art in TECHNIQUES else TECHNIQUES
    named = {str(each): each.capitalize() for each in others}
    picks: list[Art] = []
    for nth in range(picking.most if picking else 0):
        picked = asking.pick(
            f"insight_{nth}",
            "…and" if nth or not picking else picking.label,
            named,
            had[nth] if nth < len(had) else "",
            unmade="(choose the Art...)",
        )
        picks.extend(each for each in others if each == picked)
    if picking and len(set(picks)) < len(picks):
        asking.wrong(picking.asked)
        return doing
    return replace(doing, secondary_insight_arts=tuple(picks))


def in_presence(
    asking: Asking, doing: Activity, was: Activity | None, source: StudySource
) -> Activity:
    """`doing`, with whether the Art they study from `source` is present, asked only
    of one for whom that changes anything."""
    cite, subject = asking.context.catalog.cite, doing.subjects[0]
    was_there = was is not None and was.in_presence_of_art
    if not (why := asks_presence(asking.context, source)):
        return doing
    present = asking.yes(
        f"presence_{subject.art}",
        "In the presence of the Art",
        " ".join(f"{label} ({cite(citation)})." for label, citation in why),
        was_there and is_same_activity(was, doing),
    )
    return replace(doing, in_presence_of_art=present)


#: The value of one subject only, and how it is listed.
_ALONE: Final = "alone"
_ONE_ONLY: Final = Entry(key=_ALONE, cells=("(one subject only)",))
_KNOWN, _ARTS, _MORE = "known", "arts", "more"


def subject_key(subject: PlanSubject) -> str:
    """What a list of subjects picks it by."""
    return subject.art or f"{subject.ability_id} {subject.detail.casefold()}".rstrip()


def subject_as_named(asking: Asking, key: str, picked: PlanSubject) -> PlanSubject:
    """The subject picked, with which kind of the Ability it is if that was said."""
    detail = asking.given.get(f"{key}:{picked.ability_id}")
    if picked.detail or picked.ability_id is None or not isinstance(detail, str):
        return picked
    try:
        return replace(picked, detail=detail.strip())
    except ValueError:
        return picked


def which_subject(
    asking: Asking, key: str, picked: PlanSubject | None
) -> PlanSubject | None:
    """The subject picked, once which kind of the Ability it is has been said."""
    if picked is None or picked.ability_id is None or picked.detail:
        return picked
    ability = asking.context.catalog.get(picked.ability_id)
    if not isinstance(ability, Ability) or not ability.has_blank:
        return picked
    detail = asking.words(
        f"{key}:{ability.id}",
        f"Which {ability.blank}",
        "",
        f"Say which {ability.blank}.",
    )
    if not detail:
        return None
    try:
        return replace(picked, detail=detail)
    except ValueError as error:
        asking.wrong(str(error))
        return None


def learnable(
    context: RuleContext,
    began: tuple[PlanSubject, ...],
    *,
    taught: bool = False,
) -> dict[str, PlanSubject]:
    """All they could put a season's experience into, `taught` by somebody or not,
    by what it is picked by: what they know first, then the Arts, then any other
    Ability open to them. What they `began` with is among them even if it isn't
    open any more, so that the form can say why."""
    who = context.character
    known = [
        PlanSubject(ability_id=each.id, detail=each.detail)
        for each in who.abilities
        if each.xp and isinstance(context.catalog.get(each.id), Ability)
    ]
    magi = has_the_gift(context) and arts_hindrance(context) is None
    arts = [PlanSubject(art=each) for each in ARTS] if magi else []
    more = [
        PlanSubject(ability_id=each.id)
        for each in context.catalog.entries.values()
        if isinstance(each, Ability)
    ]
    open_to = (each for each in (*known, *more) if is_open(context, each, taught))
    return {subject_key(each): each for each in (*began, *open_to, *arts)}


def is_open(context: RuleContext, subject: PlanSubject, taught: bool = False) -> bool:
    """Whether they may learn it, from a teacher if `taught`. One whose kind is
    still to be said counts as open, since only some kinds may be closed."""
    ability = context.catalog.get(subject.ability_id or "")
    if not isinstance(ability, Ability):
        return False
    if not ability_access(context, ability, "in_play", subject.detail or None).allowed:
        return False
    if taught or (ability.has_blank and not subject.detail):
        return True
    return not untaught_closer(context, ability, subject.detail)


def subjects_listed(
    context: RuleContext, subjects: Mapping[str, PlanSubject]
) -> SectionView:
    """The `subjects` as a long list to pick one from."""
    return SectionView(
        key="Subjects",
        title="Subjects",
        columns=("Name", "Type"),
        entries=tuple(
            sorted(
                (_entry(context, key, each) for key, each in subjects.items()),
                # The Arts stay in the book's order.
                key=lambda each: (
                    "" if each.group == _ARTS else each.cells[0].casefold()
                ),
            )
        ),
        groups=(
            Group(key=_KNOWN, title="Known Already"),
            Group(key=_ARTS, title="Arts"),
            Group(key=_MORE, title="Other Abilities"),
        ),
    )


def _entry(context: RuleContext, key: str, subject: PlanSubject) -> Entry:
    catalog, name = context.catalog, subject_label(context, subject)
    alone = f"{name} (score {subject_score(context, subject)})"
    if subject.art is not None:
        art = catalog.art(subject.art)
        facets = (
            Fact(label="Type", value="Art"),
            *(
                [Fact(label="Book", value=catalog.book_code(art.citation))]
                if art
                else []
            ),
        )
        return Entry(
            key=key,
            cells=(name, "Art"),
            alone=alone,
            group=_ARTS,
            facets=facets,
            citation=art.citation if art else None,
            details=with_text(Summary(title=name), art) if art else None,
        )
    ability = catalog.get(subject.ability_id or "")
    if not isinstance(ability, Ability):
        return Entry(key=key, cells=(name,), group=_MORE)
    listed = listed_ability(ability, catalog)
    if ability.has_blank and not subject.detail:
        return replace(listed, key=key, group=_MORE)
    knows = any(held.key == subject.key for held in context.character.abilities)
    return replace(
        listed,
        key=key,
        cells=(name, *listed.cells[1:]),
        alone=alone,
        group=_KNOWN if knows else _MORE,
    )


#: Each thing a season may be spent at with nobody else, in the order they are
#: offered.
SOLITARY: Final[Mapping[ActivityName, Offered]] = {
    "exposure": Offered(
        about="What a season teaches whoever spends it at their work, or at "
        "nothing that teaches them more: 2 experience in one Art or Ability, "
        "or 1 in each of two.",
        reads=_exposure,
        usual=_usual_exposure,
    ),
    "reading": Offered(
        about="A season with a summa or a tractatus gives as much experience as "
        "the book's Quality. A summa teaches up to its Level, and a tractatus "
        "teaches a reader once.",
        reads=_reading,
    ),
}
