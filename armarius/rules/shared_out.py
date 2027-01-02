"""Practice, Adventure and Worship, whose Source Quality is shared out among what
they teach (DE pp. 376-378).

What gives them that number is outside the character: their storyguide, or the
church they worship in. It is `RuleContext.season_quality`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Final

from ..catalog import DE_BOOK, Ability, Citation
from ..records import Activity, ActivityName, PlanGain, PlanSubject
from .breakdown import Line
from .context import RuleContext
from .exposure import unexposed
from .season_study import studied
from .study import Study, source_quality, study_gain
from .subjects import is_language, subject_label, subject_score
from .time_lost import Effort, TimeLost
from .traditions import Hindrance

ADVENTURE_CITATION: Final = Citation(book=DE_BOOK, page=376, verified=True)
MOST_EACH_CITATION: Final = Citation(book=DE_BOOK, page=377, verified=True)
PRACTICE_CITATION: Final = Citation(book=DE_BOOK, page=377, verified=True)
WORSHIP_CITATION: Final = Citation(book=DE_BOOK, page=378, verified=True)

#: What Practice is worth, but for a few cases that its Ability names.
PRACTICE_QUALITY: Final = 4
#: The score at which a language practiced among its own people is worth that too.
NATIVE_LIMIT: Final = 5
#: The most points of an Adventure that go to one subject.
MOST_EACH: Final = 5

#: What is said of Worship to one who may not read the Place's aura, whatever of it
#: stops them.
NOT_THERE: Final = "They can't worship as planned."
NO_CHURCH: Final = Hindrance(
    words="Worship needs a Place where the Divine holds sway.",
    citation=WORSHIP_CITATION,
    about_another=True,
    instead=NOT_THERE,
)
NOT_GIVEN: Final = Hindrance(
    words="The storyguide hasn't given this Adventure a Source Quality.",
    citation=ADVENTURE_CITATION,
)


def practice_hindrance(context: RuleContext, activity: Activity) -> Hindrance | None:
    if any(each.art for each in activity.subjects):
        words = "Practice alone can't increase an Art."
        return Hindrance(words=words, citation=PRACTICE_CITATION)
    return (
        unexposed(context, activity.subjects)
        or _worth_less(context, activity)
        or unshared(context, activity)
    )


def practice_gains(
    context: RuleContext, activity: Activity, lost: TimeLost
) -> tuple[PlanGain, ...]:
    """No language gets past the score at which those who speak it have no more to
    teach them, in a season worth more for being among them."""
    native = practice_quality(context, activity.subjects) > PRACTICE_QUALITY

    def limit(subject: PlanSubject) -> int | None:
        speaks = subject.ability_id and is_language(context, subject.ability_id)
        return NATIVE_LIMIT if native and speaks else None

    return _gains(context, activity, lost, limit)


def practice_effort(context: RuleContext, activity: Activity) -> Effort:
    """Practice at a craft is work at it, which wounds stop (DE p. 405)."""
    found = (_ability(context, each) for each in activity.subjects)
    return "labor" if any(each and each.is_craft for each in found) else "study"


def practice_quality(context: RuleContext, subjects: tuple[PlanSubject, ...]) -> int:
    """The Source Quality of Practice shared among `subjects`: "based on the lowest"
    of what each would have (DE p. 377)."""
    given = context.season_quality or PRACTICE_QUALITY
    return min(_worth(context, each, given) for each in subjects)


def adventure_hindrance(context: RuleContext, activity: Activity) -> Hindrance | None:
    """What stops them learning from it as it is shared out so far."""
    if activity.subjects and context.season_quality is None:
        return NOT_GIVEN
    if any(each > MOST_EACH for each in activity.shares):
        words = f"An Adventure gives at most {MOST_EACH} points to one subject."
        return Hindrance(words=words, citation=MOST_EACH_CITATION)
    return unexposed(context, activity.subjects)


def adventure_gains(
    context: RuleContext, activity: Activity, lost: TimeLost
) -> tuple[PlanGain, ...]:
    return _gains(context, activity, lost)


def worship_hindrance(context: RuleContext, activity: Activity) -> Hindrance | None:
    for each in activity.subjects:
        if not is_learned_in_worship(context, each):
            label = subject_label(context, each)
            words = f"Worship doesn't teach them {label}."
            return Hindrance(words=words, citation=WORSHIP_CITATION)
    if context.season_quality is None:
        return NO_CHURCH
    if stops := unexposed(context, activity.subjects):
        return stops
    # How many points there are is how strong the aura is.
    stops = unshared(context, activity)
    return replace(stops, about_another=True, instead=NOT_THERE) if stops else None


def worship_gains(
    context: RuleContext, activity: Activity, lost: TimeLost
) -> tuple[PlanGain, ...]:
    return _gains(context, activity, lost)


def is_learned_in_worship(context: RuleContext, subject: PlanSubject) -> bool:
    """Whether it is Church Lore, Concentration, Music, or a Supernatural Ability
    "aligned to the Divine that the character already has a Score in". Hermetic Arts
    aren't (DE p. 378)."""
    ability = _ability(context, subject)
    if ability is None:
        return False
    if ability.is_worship:
        named = subject.detail.casefold().removeprefix("the ")
        return named == ability.worship_detail.casefold()
    return ability.own_realm == "divine" and subject_score(context, subject) > 0


def quality_to_share(context: RuleContext, activity: Activity) -> int:
    """The whole Source Quality of the season, with what their Virtues and Flaws
    make of it; 0 if nobody has given it one."""
    study = _study(context, activity)
    return max(0, source_quality(context, study).total) if study else 0


def unshared(context: RuleContext, activity: Activity) -> Hindrance | None:
    """That the points aren't shared out to the last one."""
    shares_out = activity.name == "adventure" or len(activity.subjects) > 1
    if not shares_out:
        return None
    left = quality_to_share(context, activity) - sum(activity.shares)
    words = points_left(left)
    return Hindrance(words=words, citation=_CITATIONS[activity.name]) if words else None


def points_left(left: int) -> str:
    """That `left` points are still to be shared, or too many are if it is below 0;
    empty if none are."""
    count = f"{abs(left)} point{'' if abs(left) == 1 else 's'}"
    if not left:
        return ""
    return f"{count} to share." if left > 0 else f"{count} too many shared."


def unready_adventure(context: RuleContext, activity: Activity) -> Hindrance | None:
    """What is still to be said of an Adventure before its season can end."""
    if activity.name != "adventure":
        return None
    if context.season_quality is None:
        return NOT_GIVEN
    return unshared(context, activity)


_CITATIONS: Final[Mapping[ActivityName, Citation]] = {
    "practice": PRACTICE_CITATION,
    "adventure": ADVENTURE_CITATION,
    "worship": WORSHIP_CITATION,
}


def _study(context: RuleContext, activity: Activity) -> Study | None:
    """What they learn from, as `study` has it; None if nobody has given it a
    Source Quality."""
    amount = context.season_quality
    if activity.name == "practice":
        name, label = "practice", "Practice"
        amount = practice_quality(context, activity.subjects)
    elif activity.name == "adventure":
        name, label = "adventure", "Adventure"
    else:
        name, label = "worship", "Divine aura"
    if amount is None:
        return None
    line = Line(
        source_id=name,
        label=label,
        amount=amount,
        citation=_CITATIONS[activity.name],
    )
    return Study(source=name, quality=(line,))


def _gains(
    context: RuleContext,
    activity: Activity,
    lost: TimeLost,
    limit: Callable[[PlanSubject], int | None] = lambda _: None,
) -> tuple[PlanGain, ...]:
    """Each subject has an Advancement Total of its own, "based on the assigned
    Source Quality" (DE p. 377). One that has all of it has the whole season."""
    study = _study(context, activity)
    if study is None:
        return ()
    whole = quality_to_share(context, activity)
    shares = activity.shares or (whole,)
    if len(activity.subjects) == 1 and shares == (whole,):
        (alone,) = activity.subjects
        return studied(context, study, alone, lost, gain_limit=limit(alone))
    return tuple(
        PlanGain(subject=each, xp=gain.xp)
        for each, share in zip(activity.subjects, shares, strict=False)
        if each.key not in context.improved_this_year
        and (
            gain := study_gain(
                context, study, each, share, gain_limit=limit(each), lost=lost
            )
        ).xp
    )


def _ability(context: RuleContext, subject: PlanSubject) -> Ability | None:
    found = context.catalog.get(subject.ability_id) if subject.ability_id else None
    return found if isinstance(found, Ability) else None


def _worth(context: RuleContext, subject: PlanSubject, given: int) -> int:
    """What Practice of it alone is worth, where their storyguide gave `given`."""
    ability = _ability(context, subject)
    if ability is None:
        return PRACTICE_QUALITY
    if ability.is_language and subject_score(context, subject) >= NATIVE_LIMIT:
        return PRACTICE_QUALITY
    most = (each for each in ability.practice_qualities if each <= given)
    return max(most, default=PRACTICE_QUALITY)


def _worth_less(context: RuleContext, activity: Activity) -> Hindrance | None:
    """That the book lets Practice of none of it be worth what was given."""
    given = context.season_quality
    if given in (None, PRACTICE_QUALITY):
        return None
    found = [_ability(context, each) for each in activity.subjects]
    if any(each and given in each.practice_qualities for each in found):
        return None
    words = f"Practice in that isn't worth a Source Quality of {given}."
    return Hindrance(words=words, citation=PRACTICE_CITATION)
