"""Lessons: Teaching, Training, and learning a Supernatural Ability (DE pp.
377-378 and 383).

A student's season is worked out from the whole lesson, in `RuleContext.lesson`:
who teaches, and who else is there. Nothing of it is saved on the student.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from typing import Final, NamedTuple

from ..catalog import DE_BOOK, Ability, Citation
from ..records import (
    HERMETIC_LESSONS,
    LESSONS,
    UNNAMED,
    AbilityKey,
    Activity,
    PlanGain,
    PlanSubject,
)
from .abilities import ability_held, specialty_in_use
from .ability_use import ability_score_total, halved_outside_specialty
from .arts import ARTS
from .breakdown import Line
from .characteristics import characteristic_total
from .condition import has_days, is_incapacitated
from .context import InLesson, Lesson, RuleContext
from .counted_xp import ability_score, art_score
from .exposure import FIRST_LEARNED_CITATION, unexposed
from .modifiers import collect_modifiers, has_the_gift
from .season_study import studied
from .study import Study
from .subjects import closed, is_first_learned, is_language, subject_score
from .the_gift import gift_line, other_person, usable_parma
from .time_lost import Effort, TimeLost, kept_from, time_lost
from .traditions import Hindrance, hermetic_arts_open

TRAINING_CITATION: Final = Citation(book=DE_BOOK, page=377, verified=True)
TEACHING_CITATION: Final = Citation(book=DE_BOOK, page=378, verified=True)
CONCENTRATION_CITATION: Final = Citation(book=DE_BOOK, page=69, verified=True)

#: What is added to the master's score, or to Communication and Teaching.
LESSON_QUALITY: Final = 3
#: What a class of so many adds; a larger one adds nothing.
CLASS_BONUS: Final = {1: 6, 2: 3}
STUDENTS_PER_POINT: Final = 5
#: The least score that can be passed on.
LEAST_ABILITY: Final = 2
LEAST_ART: Final = 5
#: What open Arts take from first learning a Supernatural Ability at the least,
#: and the least experience that learns one at all (DE p. 383).
LEAST_FOR_ARTS: Final = 15
LEAST_FIRST_XP: Final = 5

#: What Academic Concentration asks of a use of the Ability: whose subject it is.
_THEIR_SUBJECT: Final = "their_subject"
_ANOTHER_SUBJECT: Final = "another_subject"

NO_LESSON: Final = Hindrance(
    words="Their teacher doesn't give this lesson now.",
    citation=TEACHING_CITATION,
    about_another=True,
)
NO_PLACE_LEFT: Final = Hindrance(
    words="The lesson has no place left.",
    citation=TEACHING_CITATION,
    about_another=True,
)


def lesson_effort(context: RuleContext, activity: Activity) -> Effort:
    """Training somebody in a craft is working at it. All else in a lesson is
    study, which wounds alone don't stop (DE p. 405)."""
    if not activity.subjects:
        return "study"
    ability = _ability(context, activity.subjects[0])
    crafts = ability is not None and ability.is_craft
    return "labor" if activity.name == "training" and crafts else "study"


def teacher_hindrance(context: RuleContext, activity: Activity) -> Hindrance | None:
    """What of their own stops them giving the lesson, whoever comes to it."""
    if activity.name in HERMETIC_LESSONS:
        if not (has_the_gift(context) and hermetic_arts_open(context)):
            words = "They have no Hermetic Arts of their own."
            return Hindrance(words=words, citation=TEACHING_CITATION)
        return unexposed(context, activity.exposure)
    subject = activity.subjects[0]
    teaches = activity.name == "teaching"
    least = LEAST_ART if subject.art else LEAST_ABILITY
    cited = TEACHING_CITATION if teaches else TRAINING_CITATION
    if subject.ability_id is not None and _ability(context, subject) is None:
        return Hindrance(words="The catalog has no such Ability.", citation=cited)
    if subject_score(context, subject) < least:
        words = f"They need a score of {least} in it to teach it."
        return Hindrance(words=words, citation=cited)
    if teaches:
        stops = _no_exposure(context, activity) or _no_teaching(context, activity)
    else:
        stops = _no_subject_said(context, activity)
    return stops or unexposed(context, activity.learnt)


def unattended(context: RuleContext, activity: Activity) -> Hindrance | None:
    """That nobody is to come to the lesson they are to give."""
    if not activity.is_given or (context.lesson and context.lesson.students):
        return None
    return Hindrance(words="Nobody has joined this lesson.", citation=TEACHING_CITATION)


def learner_hindrance(context: RuleContext, activity: Activity) -> Hindrance | None:
    """What stops them learning from the lesson. That it is full comes last, so
    where that is all, they could have joined it."""
    lesson = context.lesson
    if stops := closed(context, activity.subjects[0], taught=True):
        return stops
    if lesson is None:
        return NO_LESSON
    if stops := not_given(lesson) or _unsuited(lesson, context):
        return stops
    if lesson.activity.name == "teaching" and not _languages(lesson, context):
        return _about_lesson("The teacher and the whole class need one language.")
    places = places_in(lesson.teacher.context, lesson.activity)
    return None if len(lesson.students) < places else NO_PLACE_LEFT


def lesson_quality(context: RuleContext, activity: Activity) -> tuple[Line, ...]:
    """What makes up the Source Quality of the lesson they are in."""
    lesson = context.lesson
    if lesson is None:
        return ()
    return (
        *_given(lesson, context),
        *_gifts(lesson, context),
        *_first_learning(context, activity.subjects[0]),
    )


def learner_gains(
    context: RuleContext, activity: Activity, lost: TimeLost
) -> tuple[PlanGain, ...]:
    """What the lesson gives one whom nothing stops: no score above their
    teacher's (DE p. 376), and nothing of a new Supernatural Ability unless it is
    enough to learn it. The months they lost and those their teacher did are taken
    to be the same ones, as far as they go."""
    lesson = context.lesson
    if lesson is None:
        return ()
    subject, teacher = activity.subjects[0], lesson.teacher.context
    months = max(lost.months, _lost(lesson, lesson.teacher).months)
    study = Study(
        source="teaching" if lesson.activity.name == "teaching" else "training",
        quality=lesson_quality(context, activity),
        teacher=teacher,
    )
    return studied(
        context,
        study,
        subject,
        replace(lost, months=months),
        gain_limit=subject_score(teacher, subject),
        least=LEAST_FIRST_XP if is_first_learned(context, subject) else 1,
        insight=activity.secondary_insight_arts,
    )


def with_teacher_there(context: RuleContext) -> RuleContext:
    """`context` with a teacher who loses none of the season, as they needn't the
    next ones of a run."""
    lesson = context.lesson
    if lesson is None:
        return context
    teacher = lesson.teacher.context
    unhurt = replace(teacher.character, days_hurt=None)
    there = InLesson(context=replace(teacher, character=unhurt))
    return replace(context, lesson=replace(lesson, teacher=there))


def places_in(teacher: RuleContext, activity: Activity) -> int:
    """How many students it can have: one for an Art or in Training, and five for
    each point of Teaching, or one with none. ValueError if `teacher_hindrance`
    stops its teacher."""
    if activity.name != "teaching" or activity.subjects[0].art:
        return 1
    score = sum(line.amount for line in _teaching(teacher, activity))
    return max(1, STUDENTS_PER_POINT * score)


def as_taken(given: Activity) -> Activity:
    """What a student in that lesson does."""
    return Activity(name=LESSONS[given.name], subjects=given.subjects)


def teaching_exposures(context: RuleContext) -> tuple[PlanSubject, ...]:
    """What giving a class may expose them to: Teaching, and any language they
    have, less whatever they are kept from."""
    teaching = context.catalog.teaching()
    every = (
        *((PlanSubject(ability_id=teaching.id),) if teaching else ()),
        *(
            PlanSubject(ability_id=each.id, detail=each.detail)
            for each in context.character.abilities
            if each.xp and is_language(context, each.id)
        ),
    )
    return tuple(each for each in every if not unexposed(context, (each,)))


def could_give(context: RuleContext, subject: PlanSubject | None) -> Iterator[Activity]:
    """Every lesson in what they know, or in `subject`, for the rules to judge."""
    exposures, teaching = teaching_exposures(context), context.catalog.teaching()
    if teaching and exposures and exposures[0].ability_id == teaching.id:
        # Any lesson may have that one. The languages are for those kept from it.
        exposures = exposures[:1]
    known = (
        *(
            PlanSubject(ability_id=each.id, detail=each.detail)
            for each in context.character.abilities
        ),
        *(PlanSubject(art=art) for art in ARTS),
    )
    for each in (subject,) if subject else known:
        for exposure in exposures:
            yield Activity(name="teaching", subjects=(each,), exposure=(exposure,))
        if each.art is None:
            # Whoever plans it says whose subject it is: this is only to judge it by.
            yield Activity(name="training", subjects=(each,), in_their_subject=False)


def asks_whose_subject(context: RuleContext, subject: PlanSubject) -> bool:
    """Whether something they hold makes them better at one part of the Ability
    and worse at the rest, so that training another in it, or writing about it,
    asks which it is."""
    if subject.ability_id is None:
        return False
    asked = frozenset((_THEIR_SUBJECT, _ANOTHER_SUBJECT))
    lines, _ = collect_modifiers(
        replace(context, claimed_circumstances=asked),
        "ability",
        subject.ability_id,
        detail=subject.detail,
    )
    return any(line.circumstance in asked for line in lines)


def _about_lesson(words: str) -> Hindrance:
    return Hindrance(words=words, citation=TEACHING_CITATION, about_another=True)


def _ability(context: RuleContext, subject: PlanSubject) -> Ability | None:
    found = context.catalog.get(subject.ability_id) if subject.ability_id else None
    return found if isinstance(found, Ability) else None


def _no_exposure(context: RuleContext, activity: Activity) -> Hindrance | None:
    """A teacher is exposed to "Teaching or the language of instruction"."""
    teaching = context.catalog.teaching()
    others = [
        each
        for each in activity.exposure
        if teaching is None or each.ability_id != teaching.id
    ]
    if len(others) > 1 or not all(
        each.ability_id and is_language(context, each.ability_id) for each in others
    ):
        words = "Teaching exposes them to Teaching, or the one language they teach in."
        return Hindrance(words=words, citation=TEACHING_CITATION)
    if any(not subject_score(context, each) for each in others):
        words = "They need a score in the language they teach in."
        return Hindrance(words=words, citation=TEACHING_CITATION)
    return None


def _no_teaching(context: RuleContext, activity: Activity) -> Hindrance | None:
    ability = context.catalog.teaching()
    if ability is None:
        words = "The catalog has no Ability to teach with."
        return Hindrance(words=words, citation=TEACHING_CITATION)
    if activity.with_specialty and not specialty_in_use(
        context, ability_held(context.character, ability.id, "")
    ):
        words = "They have no specialty in Teaching."
        return Hindrance(words=words, citation=TEACHING_CITATION)
    try:
        ability_score_total(context, ability)
    except ValueError as why:
        return Hindrance(words=str(why), citation=ability.citation)
    return None


def _no_subject_said(context: RuleContext, activity: Activity) -> Hindrance | None:
    if activity.in_their_subject is not None or not asks_whose_subject(
        context, activity.subjects[0]
    ):
        return None
    words = "Say whether the lesson is in the subject they concentrate on."
    return Hindrance(words=words, citation=CONCENTRATION_CITATION)


def not_given(lesson: Lesson) -> Hindrance | None:
    """What stops its teacher, for a student."""
    teacher = lesson.teacher.context
    if not _is_about(lesson.teacher):
        return _about_lesson("Their teacher can't teach anyone.")
    if lesson.teacher_busy:
        return _about_lesson(lesson.teacher_busy)
    lost = _lost(lesson, lesson.teacher)
    stops = teacher_hindrance(teacher, lesson.activity) or kept_from(
        lesson_effort(teacher, lesson.activity), lost
    )
    name = teacher.character.name or UNNAMED
    return _about_lesson(f"{name} can't teach it: {stops.words}") if stops else None


def _unsuited(lesson: Lesson, student: RuleContext) -> Hindrance | None:
    """What of the two of them keeps one student from learning from it."""
    subject = lesson.activity.subjects[0]
    if subject_score(lesson.teacher.context, subject) > subject_score(student, subject):
        return None
    return _about_lesson("Their teacher needs a higher score in it than theirs.")


def _is_about(person: InLesson) -> bool:
    who = person.context.character
    return has_days(who) and not is_incapacitated(who)


def _lost(lesson: Lesson, person: InLesson) -> TimeLost:
    return time_lost(person.context.character, lesson.season, person.days_away)


def _class(lesson: Lesson, context: RuleContext) -> list[RuleContext]:
    """The one whose season it is, and each other student whom nothing of their
    own keeps from coming."""
    subject = lesson.activity.subjects[0]
    return [
        context,
        *(
            each.context
            for each in lesson.students
            if _is_about(each)
            and closed(each.context, subject, taught=True) is None
            and subject.key not in each.context.improved_this_year
            and _unsuited(lesson, each.context) is None
            and kept_from("study", _lost(lesson, each)) is None
        ),
    ]


def _languages(lesson: Lesson, context: RuleContext) -> frozenset[AbilityKey]:
    """Every language the lesson can be given in: one that all of them have a
    score in, and if it exposes the teacher to one, that one alone."""
    teacher = lesson.teacher.context
    shared = _spoken(teacher)
    exposed = frozenset(
        AbilityKey(each.ability_id, each.detail)
        for each in lesson.activity.exposure
        if each.ability_id and is_language(teacher, each.ability_id)
    )
    if exposed:
        shared &= exposed
    return shared.intersection(*(_spoken(each) for each in _class(lesson, context)))


def _spoken(context: RuleContext) -> frozenset[AbilityKey]:
    return frozenset(
        held.key
        for held in context.character.abilities
        if is_language(context, held.id) and ability_score(context, held) > 0
    )


def _given(lesson: Lesson, context: RuleContext) -> Iterator[Line]:
    """What the lesson itself gives to its Source Quality."""
    teacher, activity = lesson.teacher.context, lesson.activity
    if activity.name == "training":
        yield from _mastery(teacher, activity)
        yield _line("lesson", "Training", LESSON_QUALITY, TRAINING_CITATION)
        return
    told = characteristic_total(teacher, "communication", TEACHING_CITATION).total
    told += lesson.great_communication
    yield _line("communication", "Communication", told, TEACHING_CITATION)
    yield from _teaching(teacher, activity)
    yield _line("lesson", "Teaching", LESSON_QUALITY, TEACHING_CITATION)
    if bonus := CLASS_BONUS.get(len(_class(lesson, context))):
        yield _line("class_size", "Small class", bonus, TEACHING_CITATION)


def _teaching(teacher: RuleContext, activity: Activity) -> Iterator[Line]:
    """Their Teaching as they use it, which whatever counts only when an Ability
    is used adds to (DE p. 105)."""
    ability = teacher.catalog.teaching()
    if ability is None:
        return
    score = ability_score_total(teacher, ability, specialty=activity.with_specialty)
    # A student may be shown these lines, and a specialty names what it is in.
    for line in score.lines:
        is_specialty = line.source_id == "specialty"
        yield replace(line, label="Specialty") if is_specialty else line
    if not activity.with_specialty:
        key = AbilityKey(ability.id, "")
        if halved := halved_outside_specialty(teacher, key, score.total):
            yield halved


def _mastery(master: RuleContext, activity: Activity) -> Iterator[Line]:
    """Their score in what they train another in. Only whose subject it is
    changes it, since the Ability is passed on and not used (DE pp. 69, 105)."""
    subject = activity.subjects[0]
    score = subject_score(master, subject)
    yield _line("mastery", "Master's score", score, TRAINING_CITATION)
    yield from concentration(master, subject, activity.in_their_subject)


def concentration(
    context: RuleContext, subject: PlanSubject, in_their_subject: bool | None
) -> Iterator[Line]:
    """What `asks_whose_subject` changes of their score, once that is said."""
    if in_their_subject is None or subject.ability_id is None:
        return
    said = _THEIR_SUBJECT if in_their_subject else _ANOTHER_SUBJECT
    lines, _ = collect_modifiers(
        replace(context, claimed_circumstances=frozenset((said,))),
        "ability",
        subject.ability_id,
        detail=subject.detail,
    )
    yield from (line for line in lines if line.circumstance == said)


def _gifts(lesson: Lesson, context: RuleContext) -> Iterator[Line]:
    """What The Gift of each takes from it, unless the other is protected."""
    teacher = lesson.teacher.context
    lines = (
        None if _is_covered(lesson, context) else _felt(teacher, by=context),
        _felt(context, by=teacher),
    )
    yield from (line for line in lines if line and line.amount)


def _felt(context: RuleContext, *, by: RuleContext) -> Line | None:
    return gift_line(replace(context, other=other_person(by)))


class _Named(NamedTuple):
    name: str
    id: str


def _is_covered(lesson: Lesson, context: RuleContext) -> bool:
    """Whether the teacher's Parma Magica is taken to protect them: it goes to
    those of the class it changes anything for, by name, while it lasts."""
    if not lesson.parma_covers_students:
        return False
    teacher = lesson.teacher.context
    bothered = sorted(
        _Named((each.character.name or UNNAMED).casefold(), each.character.id)
        for each in _class(lesson, context)
        if (line := _felt(teacher, by=each)) and line.amount
    )
    covered = bothered[: people_covered(teacher)]
    return any(each.id == context.character.id for each in covered)


def people_covered(teacher: RuleContext) -> int:
    """How many others their Parma Magica can protect: one for each point, if
    they can use it (DE p. 169)."""
    parma = usable_parma(teacher)
    return max(0, ability_score_total(teacher, parma).total) if parma else 0


def _first_learning(context: RuleContext, subject: PlanSubject) -> Iterator[Line]:
    """What their other powers, and their Arts if those are open, take from first
    learning a Supernatural Ability (DE p. 383)."""
    if not is_first_learned(context, subject):
        return
    others = 0
    for held in context.character.abilities:
        ability = context.catalog.get(held.id)
        if isinstance(ability, Ability) and ability.type == "supernatural":
            others += ability_score(context, held)
    if others:
        label = "Other Supernatural Abilities"
        yield _line("other_powers", label, -others, FIRST_LEARNED_CITATION)
    if hermetic_arts_open(context):
        arts = max(LEAST_FOR_ARTS, sum(art_score(context, art) for art in ARTS))
        yield _line("open_arts", "Open Arts", -arts, FIRST_LEARNED_CITATION)


def _line(source_id: str, label: str, amount: int, citation: Citation) -> Line:
    return Line(source_id=source_id, label=label, amount=amount, citation=citation)
