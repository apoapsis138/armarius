"""What is asked of a season before play in which a master opens an apprentice's
Arts, has them help in the laboratory or teaches them spells (DE pp. 251, 270-272),
and what it says each would come to.

Pattern: Strategy, more of the entries of `before_questions`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import replace
from typing import Final

from ..calendarium import SeasonYear
from ..catalog import Spell
from ..records import (
    ARTS,
    MOST_SPELLS_TAUGHT,
    UNNAMED,
    Activity,
    ActivityName,
    Art,
    Form,
    TakenEntry,
    Technique,
    TypedLabTotal,
    TypedTeacher,
)
from ..rules import (
    SeasonBefore,
    below_five,
    default_activity,
    in_apprenticeship,
    joined,
    learning_limit,
    less_of,
    spells_taught,
    teacher_hindrance,
    teaching_exposures,
)
from ..store import SagaReads
from .before_questions import (
    BEFORE_OFFERED,
    NOT_HERE,
    TYPED,
    could_have_taught,
    had_before,
    teacher_named,
)
from .entry_choices import Asking
from .forms import Question, Ticked
from .season_questions import (
    Asks,
    Began,
    Doing,
    Offered,
    Planner,
    Reads,
    asked_exposure,
    learnable,
    subjects_listed,
)
from .sheet import Entry, SectionView
from .spell_choices import SpellChoices, spells_offered
from .spell_focus import WITHIN, spell_focus
from .vis_questions import VIS_BEFORE

_CHOOSE_TEACHER: Final = "(choose the teacher...)"
#: What a typed teacher's Lab Total starts at.
_A_LAB_TOTAL: Final = 20


def _from_a_magus(
    name: ActivityName,
    typed: Callable[[Asking, Began], Doing],
    of_the_saga: Callable[[Asking, Began], Doing],
) -> Reads:
    """Ask who gives it: a magus of the saga, or one who is `typed`."""

    def reads(saga: SagaReads, planner: Planner, began: Began) -> Asks:
        context = planner.found.context
        magi: dict[str, str] = {}
        for theirs in could_have_taught(
            saga, planner.viewer, context, had_before(planner)
        ):
            exposures = teaching_exposures(theirs)
            gives = Activity(
                name=name,
                exposure=exposures[:1],
                spells=_ANY if name == "learning_spells_from_teacher" else (),
            )
            if exposures and teacher_hindrance(theirs, gives) is None:
                magi[theirs.character.id] = theirs.character.name or UNNAMED
        named = {TYPED: NOT_HERE}
        named |= dict(sorted(magi.items(), key=lambda each: each[1].casefold()))
        now = began.teacher_id or TYPED

        def asks(asking: Asking, _: SeasonYear) -> Doing:
            picked = asking.pick(
                "teacher", "Teacher", named, now, unmade=_CHOOSE_TEACHER
            )
            if picked == TYPED:
                return typed(asking, began)
            if not picked:
                return Doing()
            doing = of_the_saga(asking, began)
            return Doing(activity=doing.activity, teacher_id=picked)

        return asks

    return reads


#: Who may teach spells doesn't turn on which.
_ANY: Final = (TakenEntry(id="any"),)


# --- Opening the Arts -------------------------------------------------------------


def _opened_by_typed(asking: Asking, began: Began) -> Doing:
    held = began.typed_teacher
    who = teacher_named(asking, held)
    low = _arts_below(asking, held.below_five if held else ())
    typed = TypedTeacher(name=who, below_five=low) if who else None
    return Doing(activity=_OPENING if typed else None, typed_teacher=typed)


_OPENING: Final = Activity(name="opening_the_arts")


def _opened(_: Asking, __: Began) -> Doing:
    return Doing(activity=_OPENING)


def _arts_below(asking: Asking, had: tuple[Art, ...]) -> tuple[Art, ...]:
    key = "below_five"
    given = asking.given.get(key, tuple(Ticked(value=each) for each in had))
    ticked = {each.value for each in given} if isinstance(given, tuple) else set[str]()
    arts: tuple[Art, ...] = tuple(each for each in ARTS if each in ticked)
    asking.questions.append(
        Question(
            key=key,
            label="Arts they were below 5 in",
            kind="several",
            now=tuple(Ticked(value=each) for each in arts),
            listing=SectionView(
                key=key,
                title="Arts",
                columns=("Name",),
                entries=tuple(
                    Entry(key=each, cells=(each.capitalize(),)) for each in ARTS
                ),
            ),
            may_be_empty=True,
            opens="Choose Arts",
            example="None",
            ticked=", ".join(each.capitalize() for each in arts),
        )
    )
    return arts


def opening_says(asking: Asking, done: SeasonBefore) -> None:
    """What it gives them, and the Arts their master was too weak in."""
    name = done.context.character.name or UNNAMED
    asking.says.append(f"{name} gets 0 in all fifteen Arts. Nothing else is learned.")


def deficiencies_left(done: SeasonBefore) -> str:
    """The Deficiencies it leaves, in a sentence for whoever may read their master;
    empty if it leaves none."""
    lesson = done.context.lesson
    low = below_five(lesson) if lesson else ()
    if lesson is None or not low:
        return ""
    name = done.context.character.name or UNNAMED
    master = lesson.teacher.context.character.name or UNNAMED
    those = {1: "it", 2: "both"}.get(len(low), "all of them")
    arts = joined([each.capitalize() for each in low])
    return f"{master} is below 5 in {arts}: {name} will be Deficient in {those}."


# --- Learning spells --------------------------------------------------------------


def _typed_spells(asking: Asking, began: Began) -> Doing:
    held = began.typed_teacher
    who = teacher_named(asking, held)
    activity = _spells_asked(asking, began).activity
    was = {
        (each.technique, each.form): each.total
        for each in (held.lab_totals if held else ())
    }
    totals: list[TypedLabTotal] = []
    for technique, form in _combinations(asking, activity):
        total = asking.number(
            f"lab_total:{technique}:{form}",
            f"Their Lab Total for {technique.capitalize()} {form.capitalize()}",
            was.get((technique, form), _A_LAB_TOTAL),
        )
        try:
            totals.append(TypedLabTotal(technique=technique, form=form, total=total))
        except ValueError as error:
            asking.wrong(str(error))
            return Doing()
    if not who or activity is None:
        return Doing()
    typed = TypedTeacher(name=who, lab_totals=tuple(totals))
    return Doing(activity=activity, typed_teacher=typed)


def _combinations(
    asking: Asking, activity: Activity | None
) -> Iterator[tuple[Technique, Form]]:
    """Each Technique and Form among the spells picked, once."""
    spells = (
        asking.context.catalog.get(each.id)
        for each in (activity.spells if activity else ())
    )
    found: dict[tuple[Technique, Form], None] = {}
    for each in spells:
        if isinstance(each, Spell):
            found[each.technique, each.form] = None
    yield from found


def _spells_asked(asking: Asking, began: Began) -> Doing:
    """Which spells, each with the most this character may learn it at."""
    context, key = asking.context, "entries"
    knows = {each.id for each in context.character.spells}
    choices = SpellChoices(
        catalog=context.catalog,
        offered=spells_offered(context.catalog, knows),
        limit_of=lambda spell, within: learning_limit(
            context, spell, within_focus=within
        ),
        focus=spell_focus(context),
    )
    had = began.activity.spells if began.activity else ()
    given = {
        key: tuple(
            Ticked(value=each.id).saying(WITHIN, yes=each.within_focus) for each in had
        ),
        **asking.given,
    }
    (question,) = choices.asked(given).questions
    names = [choices.offered[each.value].label() for each in choices.ticked(given)]
    example, opens = "(choose the spells...)", "Choose Spells"
    asking.questions.append(
        replace(question, opens=opens, example=example, ticked=", ".join(names))
    )
    if not names:
        asking.wrong("Spells: choose at least one.")
        return Doing()
    if len(names) > MOST_SPELLS_TAUGHT:
        asking.wrong(f"A season teaches at most {MOST_SPELLS_TAUGHT} spells.")
        return Doing()
    within = choices.within(given)
    spells = tuple(
        TakenEntry(id=each.value, within_focus=each.value in within)
        for each in choices.ticked(given)
    )
    return Doing(activity=Activity(name="learning_spells_from_teacher", spells=spells))


def spells_say(asking: Asking, done: SeasonBefore) -> None:
    """How many levels it teaches of how many it could, for whoever may read their
    teacher."""
    lesson, doing = done.context.lesson, done.activity
    if lesson is None or doing is None:
        return
    name = done.context.character.name or UNNAMED
    teacher = lesson.teacher.context.character.name or UNNAMED
    taught = spells_taught(done.context, lesson, doing)
    asking.says.append(
        f"{taught.levels} of {taught.most} levels ({teacher}'s highest Lab Total "
        f"among these{less_of(taught)})."
    )
    asking.says += (
        f"{each.arts}: {each.levels} of {each.most} from {teacher}; each spell within "
        f"{name}'s Lab Total of {each.own}."
        for each in taught.by_arts
    )


# --- Lab help ---------------------------------------------------------------------


def _helping(_: SagaReads, planner: Planner, began: Began) -> Asks:
    context = planner.found.context
    start = began.activity or default_activity(context)
    had = start.subjects if start else ()
    subjects = learnable(context, had)
    listed = subjects_listed(context, subjects)

    def asks(asking: Asking, _: SeasonYear) -> Doing:
        made = asked_exposure(asking, had, subjects, listed, "Experience in")
        helps = Activity(name="lab_help", subjects=made) if made else None
        return Doing(activity=helps)

    return asks


_HERMETIC: Final[Mapping[ActivityName, Offered]] = {
    "vis_study": VIS_BEFORE,
    "opening_the_arts": Offered(
        about="A season in which their master opens all fifteen Arts to an "
        "apprentice. It teaches nothing else.",
        reads=_from_a_magus("opening_the_arts", _opened_by_typed, _opened),
    ),
    "learning_spells_from_teacher": Offered(
        label="Learning spells from a teacher",
        about="A season in which another magus teaches them spells: as many levels "
        "as the teacher's Lab Total, each within their own.",
        reads=_from_a_magus(
            "learning_spells_from_teacher", _typed_spells, _spells_asked
        ),
    ),
    "lab_help": Offered(
        about="A season of helping their master in the laboratory. It gives Exposure.",
        reads=_helping,
    ),
}


def offered_before(began: SeasonBefore) -> Mapping[ActivityName, Offered]:
    """Each thing that season may go to, in the order they are offered: to a magus,
    what only an apprentice or a magus does as well."""
    context, now = began.context, began.plan.activity if began.plan else None
    offered = dict(BEFORE_OFFERED)
    if context.character.type != "magus":
        return offered
    serves = in_apprenticeship(context)
    may = {
        "opening_the_arts": serves and context.arts_unopened,
        "vis_study": not context.arts_unopened,
        "learning_spells_from_teacher": True,
        "lab_help": serves,
    }
    offered |= {
        name: each
        for name, each in _HERMETIC.items()
        if may[name] or (now and now.name == name)
    }
    return offered
