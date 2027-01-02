"""What a character does with a season, and what it teaches them (DE p. 376).

Pattern: Strategy, a dict by activity. Each says whether a character can do it
and what it gives, and both planning a season and ending one ask the same two.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Literal

from ..catalog import Ability, PracticesTheirCraft, TeachesForWork
from ..diary_lines import Activity as DiaryActivity
from ..diary_lines import Brief
from ..records import (
    HERMETIC_LESSONS,
    Activity,
    ActivityName,
    Character,
    DefaultPlans,
    PlanGain,
    PlanSubject,
    SeasonPlan,
    TakenEntry,
)
from .abilities import ability_held
from .apprenticeship import (
    hermetic_lesson_gains,
    lab_help_hindrance,
    opening_hindrance,
    spells_hindrance,
    unopened,
)
from .context import RuleContext
from .counted_xp import ability_score
from .exposure import exposure, unexposed
from .ledger import joined, label_of
from .lessons import (
    learner_gains,
    learner_hindrance,
    lesson_effort,
    teacher_hindrance,
    unattended,
    with_teacher_there,
)
from .making import (
    copier_hindrance,
    maker_gains,
    writer_hindrance,
)
from .modifiers import facts_in_force
from .raw_vis import pawns_in_words
from .reading import reader_gains, reader_hindrance
from .season_study import improved_already
from .shared_out import (
    adventure_gains,
    adventure_hindrance,
    practice_effort,
    practice_gains,
    practice_hindrance,
    unready_adventure,
    worship_gains,
    worship_hindrance,
)
from .study import StudyStop, add_experience, stopped_at
from .subjects import is_language, subject_label, subject_score
from .time_lost import NO_TIME_LOST, Effort, TimeLost, kept_from
from .traditions import Hindrance
from .vis_study import unthrown, vis_gains, vis_hindrance

#: What a season goes to: the work they owe, the worship they owe, or what they
#: please.
SeasonUse = Literal["work", "worship", "free"]
#: Whom each of a saga's default plans is for.
DefaultGroup = Literal["magi", "companions", "grogs"]


@dataclass(frozen=True, slots=True)
class _Doing:
    name: str
    #: What the Diary calls it, with its subjects to fill in.
    label: str
    #: What a season of it counts as, for one who does it.
    use: Callable[[RuleContext], SeasonUse]
    #: What stops them; None if nothing does.
    hindrance: Callable[[RuleContext, Activity], Hindrance | None]
    #: What a season of it gives one whom nothing stops.
    gains: Callable[[RuleContext, Activity, TimeLost], tuple[PlanGain, ...]]
    effort: Callable[[RuleContext, Activity], Effort]
    #: Which of the Diary's Activities a season of it is found under.
    diary: DiaryActivity
    #: What the Diary says they did, if its label won't do, and what it calls the
    #: book or teacher they learned from for whoever doesn't know which.
    learned: str = ""
    unnamed: str = ""
    #: The same in short; its `name` if empty.
    brief: str = ""


def _work(_: RuleContext) -> SeasonUse:
    return "work"


def _free(_: RuleContext) -> SeasonUse:
    return "free"


def _worship(_: RuleContext) -> SeasonUse:
    return "worship"


def teaching_use(context: RuleContext) -> SeasonUse:
    """What a season spent teaching counts as: work, if they live by it."""
    teaches = any(True for _ in facts_in_force(context, TeachesForWork))
    return "work" if teaches else "free"


ACTIVITIES: Mapping[ActivityName, _Doing] = {
    "exposure": _Doing(
        name="Exposure",
        label="Exposure to {}",
        use=_work,
        hindrance=lambda context, doing: unexposed(context, doing.subjects),
        gains=lambda context, doing, lost: exposure(context, doing.subjects, lost),
        effort=lambda context, doing: "none",
        diary="Work",
    ),
    "teaching": _Doing(
        name="Teaching",
        label="Teaching {}",
        use=teaching_use,
        hindrance=teacher_hindrance,
        gains=lambda context, doing, lost: exposure(context, doing.exposure, lost),
        effort=lesson_effort,
        diary="Teaching & Writing",
    ),
    "taught": _Doing(
        name="Taught",
        label="Lessons in {}",
        use=_free,
        hindrance=learner_hindrance,
        gains=learner_gains,
        effort=lesson_effort,
        diary="Study",
        learned="in Lessons in {subjects} from {source}",
        unnamed="a teacher",
        brief="Lessons from {source}",
    ),
    "training": _Doing(
        name="Training",
        label="Training another in {}",
        # A master trains another while earning a living (DE p. 377).
        use=_work,
        hindrance=teacher_hindrance,
        gains=lambda context, doing, lost: exposure(context, doing.subjects, lost),
        effort=lesson_effort,
        diary="Teaching & Writing",
    ),
    "trained": _Doing(
        name="Trained",
        label="Training in {}",
        use=_free,
        hindrance=learner_hindrance,
        gains=learner_gains,
        effort=lesson_effort,
        diary="Study",
        learned="in Training in {subjects} from {source}",
        unnamed="a teacher",
        brief="Training from {source}",
    ),
    "reading": _Doing(
        name="Reading",
        label="Reading about {}",
        use=_free,
        hindrance=reader_hindrance,
        gains=reader_gains,
        effort=lambda context, doing: "study",
        diary="Study",
        learned="reading {source}",
        unnamed="a book",
        brief="Read {source}",
    ),
    "vis_study": _Doing(
        name="Vis study",
        label="Vis study of {}",
        use=_free,
        hindrance=vis_hindrance,
        gains=vis_gains,
        effort=lambda context, doing: "study",
        diary="Study",
        learned="studying {subjects} from {pawns} of raw vis",
    ),
    "writing": _Doing(
        name="Writing",
        label="Writing",
        use=_free,
        hindrance=lambda context, doing: writer_hindrance(context),
        gains=lambda context, doing, lost: maker_gains(context, lost),
        effort=lambda context, doing: "study",
        diary="Teaching & Writing",
    ),
    "copying": _Doing(
        name="Copying",
        label="Copying",
        use=_free,
        hindrance=lambda context, doing: copier_hindrance(context),
        gains=lambda context, doing, lost: maker_gains(context, lost),
        effort=lambda context, doing: "study",
        diary="Teaching & Writing",
    ),
    "practice": _Doing(
        name="Practice",
        label="Practice in {}",
        use=_free,
        hindrance=practice_hindrance,
        gains=practice_gains,
        effort=practice_effort,
        diary="Study",
    ),
    "adventure": _Doing(
        name="Adventure",
        label="Adventure, learning {}",
        use=_free,
        hindrance=adventure_hindrance,
        # Days away are those of the Adventure itself (DE p. 379).
        gains=lambda context, doing, lost: adventure_gains(
            context, doing, lost.to_wounds_alone
        ),
        effort=lambda context, doing: "none",
        diary="Adventure",
    ),
    "worship": _Doing(
        name="Worship",
        label="Worship, learning {}",
        use=_worship,
        hindrance=worship_hindrance,
        gains=worship_gains,
        effort=lambda context, doing: "study",
        diary="Other",
    ),
    "other": _Doing(
        name="Other work",
        label="Other work, with Exposure to {}",
        use=_work,
        hindrance=lambda context, doing: unexposed(context, doing.subjects),
        gains=lambda context, doing, lost: exposure(context, doing.subjects, lost),
        effort=lambda context, doing: "none",
        diary="Work",
    ),
    "opening_the_arts": _Doing(
        name="Opening the Arts",
        label="Opening the Arts",
        use=_free,
        hindrance=opening_hindrance,
        gains=hermetic_lesson_gains,
        effort=lesson_effort,
        diary="Study",
        learned="having their Arts opened by {source}",
        unnamed="a teacher",
        brief="Arts opened by {source}",
    ),
    "learning_spells_from_teacher": _Doing(
        name="Learning spells",
        label="Learning {}",
        use=_free,
        hindrance=spells_hindrance,
        gains=hermetic_lesson_gains,
        effort=lesson_effort,
        diary="Study",
        learned="learning {subjects} from {source}",
        unnamed="a teacher",
        brief="Spells from {source}",
    ),
    "lab_help": _Doing(
        name="Lab help",
        label="Lab help, with Exposure to {}",
        use=_free,
        hindrance=lab_help_hindrance,
        gains=lambda context, doing, lost: exposure(context, doing.subjects, lost),
        effort=lambda context, doing: "none",
        diary="Work",
    ),
}


def season_use(context: RuleContext, activity: Activity) -> SeasonUse:
    """What a season of it counts as. "A normal character works for two seasons
    of the year", which "generate Exposure experience" (DE p. 376)."""
    return ACTIVITIES[activity.name].use(context)


def season_hindrance(
    context: RuleContext, activity: Activity, lost: TimeLost = NO_TIME_LOST
) -> Hindrance | None:
    """What stops them spending a season so; None if nothing does."""
    doing = ACTIVITIES[activity.name]
    return (
        improved_already(context, activity)
        or doing.hindrance(context, activity)
        or kept_from(doing.effort(context, activity), lost)
    )


def unsettled(context: RuleContext, activity: Activity) -> Hindrance | None:
    """What they still need before the season ends, though they can plan it without:
    their Arts opened, a die thrown for the vis they study before play, somebody in the lesson they give, or the whole of an Adventure
    shared out."""
    return (
        unopened(context, activity)
        or unthrown(context, activity)
        or unattended(context, activity)
        or unready_adventure(context, activity)
    )


def words_of_lost(activity: Activity, lost: TimeLost) -> str:
    """Why they learned less, as `TimeLost.words`. An Adventure takes nothing for
    the days they were away on it."""
    counts = lost.to_wounds_alone if activity.name == "adventure" else lost
    return counts.words


def season_gains(
    context: RuleContext, activity: Activity, lost: TimeLost = NO_TIME_LOST
) -> tuple[PlanGain, ...]:
    """A subject that gets nothing of it is left out."""
    return ACTIVITIES[activity.name].gains(context, activity, lost)


def stopped(
    context: RuleContext, activity: Activity, lost: TimeLost = NO_TIME_LOST
) -> tuple[StudyStop, ...]:
    """What stops short something that a season of it would give, unless their
    storyguide allows more."""
    bound, free = (
        {
            each.subject.key: each
            for each in season_gains(
                replace(context, limit_lifted=lifted), activity, lost
            )
        }
        for lifted in (False, True)
    )
    limited = replace(context, limit_lifted=False)
    return tuple(
        stops
        for key, each in free.items()
        if (key not in bound or bound[key].xp < each.xp)
        and (stops := stopped_at(limited, each.subject))
    )


def with_gains(character: Character, gains: tuple[PlanGain, ...]) -> Character:
    for gain in gains:
        character = add_experience(character, gain.subject, gain.xp)
    return character


def with_season(character: Character, season: SeasonPlan) -> Character:
    """The character after what a season that is over gave them, spells included."""
    character = with_gains(character, season.gains)
    return replace(character, spells=(*character.spells, *_spells_learnt(season)))


def without_season(character: Character, season: SeasonPlan) -> Character:
    """The character before it."""
    character = without_gains(character, season.gains)
    learnt = {each.id for each in _spells_learnt(season)}
    left = tuple(each for each in character.spells if each.id not in learnt)
    return replace(character, spells=left)


def _spells_learnt(season: SeasonPlan) -> tuple[TakenEntry, ...]:
    doing = season.activity
    return doing.spells if doing and doing.is_taken and not season.missed else ()


def without_gains(character: Character, gains: tuple[PlanGain, ...]) -> Character:
    """The character before those `gains`, as far as they still have what was
    gained."""
    for gain in gains:
        lost, each = gain.xp, gain.subject
        if each.ability_id is not None:
            held = ability_held(character, each.ability_id, each.detail)
            lost = min(lost, held.xp - held.granted_xp)
        character = add_experience(character, each, -lost)
    return character


def default_group(character: Character) -> DefaultGroup:
    """Which of a saga's default plans is for somebody like them."""
    if character.type == "magus":
        return "magi"
    return "grogs" if character.type == "grog" else "companions"


def group_default(plans: DefaultPlans, group: DefaultGroup) -> Activity | None:
    each = {"magi": plans.magi, "companions": plans.companions, "grogs": plans.grogs}
    return each[group]


def chosen_default(
    context: RuleContext, lost: TimeLost = NO_TIME_LOST
) -> Activity | None:
    """What a storyguide set for a season nobody planned, if they could spend one
    so with that much of it lost: for them, or for everyone like them who has no
    player and has the Ability."""
    who = context.character
    saga_s = group_default(context.saga.default_plans, default_group(who))
    held = {each.key for each in who.abilities if each.xp}
    if who.owner or any(
        each.ability_id and each.key not in held
        for each in (saga_s.subjects if saga_s else ())
    ):
        saga_s = None
    for chosen in (who.default_plan, saga_s):
        if chosen and season_hindrance(context, chosen, lost) is None:
            return chosen
    return None


def default_activity(
    context: RuleContext, lost: TimeLost = NO_TIME_LOST
) -> Activity | None:
    """What they do with a season nobody planned: what a storyguide set, or
    Exposure to Magic Theory for a magus and to their best Ability that is no
    language for anyone else, or for a magus whom that could teach no more this
    year, the first by name of several as good. One whose master has them at a
    craft practices that. None if they have nothing they could learn so, with that
    much of it lost."""
    character = context.character
    if chosen := chosen_default(context, lost):
        return chosen
    theory = context.catalog.magus_default() if character.type == "magus" else None
    learns = PlanSubject(ability_id=theory.id) if theory else None
    likely = [Activity(name="exposure", subjects=(learns,))] if learns else []
    if character.type != "magus" or (
        learns and learns.key in context.improved_this_year
    ):
        best = _best_first(context)
        practices = any(True for _ in facts_in_force(context, PracticesTheirCraft))
        likely = [
            Activity(name="practice", subjects=(each,))
            for each in best
            if practices and _is_craft(context, each)
        ]
        likely += [Activity(name="exposure", subjects=(each,)) for each in best]
    return next((a for a in likely if not season_hindrance(context, a, lost)), None)


def _best_first(context: RuleContext) -> list[PlanSubject]:
    """Each Ability they have experience in that is no language."""
    held = sorted(
        (each for each in context.character.abilities if each.xp),
        key=lambda each: (
            -ability_score(context, each),
            label_of(context, "abilities", each.id, each.detail).casefold(),
        ),
    )
    return [
        PlanSubject(ability_id=each.id, detail=each.detail)
        for each in held
        if not is_language(context, each.id)
    ]


def _is_craft(context: RuleContext, subject: PlanSubject) -> bool:
    ability = context.catalog.get(subject.ability_id) if subject.ability_id else None
    return isinstance(ability, Ability) and ability.is_craft


def has_reached(context: RuleContext, activity: Activity, goal: int) -> bool:
    """Whether each subject they gain experience in has that score."""
    return all(subject_score(context, each) >= goal for each in activity.learnt)


def seasons_until(
    context: RuleContext, activity: Activity, goal: int, most: int
) -> int | None:
    """How many seasons of it, as they now are and with no time lost, take every
    subject to `goal`; None if it takes more than `most`."""
    context = with_teacher_there(context)
    for count in range(most + 1):
        if has_reached(context, activity, goal):
            return count
        if not (gains := season_gains(context, activity)):
            return None
        context = replace(context, character=with_gains(context.character, gains))
    return None


def gains_label(context: RuleContext, gains: tuple[PlanGain, ...]) -> str:
    """What a season gave, in a sentence: "1 experience in Magic Theory and 1 in
    Awareness". Empty if it gave nothing."""
    if not gains:
        return ""
    return joined(
        [
            f"{gain.xp}{' experience' if not at else ''} in "
            f"{subject_label(context, gain.subject)}"
            for at, gain in enumerate(gains)
        ]
    )


def activity_label(name: ActivityName) -> str:
    return ACTIVITIES[name].name


def season_label(context: RuleContext, activity: Activity) -> str:
    """What they do, in a sentence: "Exposure to Magic Theory and Awareness".
    Work on a book is only named, as not everyone who reads this may know of it."""
    doing = ACTIVITIES[activity.name]
    if activity.makes_book:
        return doing.label
    if activity.name in HERMETIC_LESSONS and activity.is_given:
        named = _subjects(context, activity) or doing.label
        return ACTIVITIES["teaching"].label.format(named)
    if not (activity.subjects or activity.spells):
        return doing.name
    said = doing.label.format(_subjects(context, activity))
    return f"{said} ({activity.what})" if activity.what else said


def _subjects(context: RuleContext, activity: Activity) -> str:
    spells = (label_of(context, "spells", each.id) for each in activity.spells)
    return joined(
        [*(subject_label(context, each) for each in activity.subjects), *spells]
    )


def diary_activity(name: ActivityName) -> DiaryActivity:
    return ACTIVITIES[name].diary


def season_told(context: RuleContext, activity: Activity, source: str | None) -> str:
    """How they spent a season, after "They spent Spring 1221": "reading The Lamp
    of Bonisagus". `source` is what the book or teacher they learned from is
    called, None for a reader who doesn't know."""
    doing = ACTIVITIES[activity.name]
    if not doing.learned or activity.is_given:
        return f"in {season_label(context, activity)}"
    return doing.learned.format(
        subjects=_subjects(context, activity),
        source=source or doing.unnamed,
        pawns=pawns_in_words(activity.pawns_of_vis),
    )


def season_brief(
    context: RuleContext,
    activity: Activity,
    source: str | None,
    gains: tuple[PlanGain, ...],
) -> Brief:
    """A season as a list of them says it: "Read The Lamp of Bonisagus" and "15 xp
    in Magic Theory". `source` is as `season_told` takes it."""
    doing = ACTIVITIES[activity.name]
    did, unnamed = (
        (doing.brief or doing.name).format(source=called)
        for called in (source or doing.unnamed, doing.unnamed)
    )
    total = sum(gain.xp for gain in gains)
    subjects = ", ".join(subject_label(context, gain.subject) for gain in gains)
    gained = f"{total} xp in {subjects}" if gains else "nothing gained"
    return Brief(did=did, unnamed=unnamed, gained=gained)


def gains_told(context: RuleContext, gains: tuple[PlanGain, ...]) -> str:
    """What a season gave, in all and in each subject: "2 xp: 1 in Magic Theory
    and 1 in Awareness"."""
    if not gains:
        return "nothing"
    each = [f"{gain.xp} in {subject_label(context, gain.subject)}" for gain in gains]
    return f"{sum(gain.xp for gain in gains)} xp: {joined(each)}"
