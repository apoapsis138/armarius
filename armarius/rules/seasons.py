"""What a character does with a season, and what it teaches them (DE p. 376).

Pattern: Strategy, a dict by activity. Each says whether a character can do it
and what it gives, and both planning a season and ending one ask the same two.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Final, Literal

from ..catalog import DE_BOOK, Ability, Citation, TeachesForWork
from ..records import (
    UNNAMED,
    Activity,
    ActivityName,
    Character,
    PlanGain,
    PlanSubject,
)
from .abilities import ability_held, blank_problem
from .access import ability_access
from .breakdown import Line
from .context import RuleContext
from .counted_xp import ability_score, art_score, counted_art_xp, counted_xp
from .ledger import joined, label_of
from .modifiers import facts_in_force, has_the_gift
from .study import Study, add_experience, evenly, source_quality, study_gain
from .time_lost import NO_TIME_LOST, Effort, TimeLost, kept_from
from .traditions import TAUGHT_CITATION, Hindrance, arts_hindrance

#: The Source Quality of Exposure, which may be split evenly between two
#: subjects (DE p. 376).
EXPOSURE_QUALITY: Final = 2
EXPOSURE_CITATION: Final = Citation(book=DE_BOOK, page=376, verified=True)


#: What a season goes to: the work they owe, the worship they owe, or what they
#: please.
SeasonUse = Literal["work", "worship", "free"]


@dataclass(frozen=True, slots=True)
class _Doing:
    name: str
    #: What a season of it counts as, for one who does it.
    use: Callable[[RuleContext], SeasonUse]
    #: What stops them; None if nothing does.
    hindrance: Callable[[RuleContext, Activity], Hindrance | None]
    #: What a season of it gives one whom nothing stops.
    gains: Callable[[RuleContext, Activity, TimeLost], tuple[PlanGain, ...]]
    effort: Effort = "none"


def _unexposed(context: RuleContext, activity: Activity) -> Hindrance | None:
    found = (_closed(context, each) for each in activity.subjects)
    return next((each for each in found if each), None)


def _exposure(
    context: RuleContext, activity: Activity, lost: TimeLost
) -> tuple[PlanGain, ...]:
    """Two subjects share the Source Quality, and each has an Advancement Total of
    its own, "based on a Source Quality of one" (DE p. 376)."""
    quality = Line(
        source_id="exposure",
        label="Exposure",
        amount=EXPOSURE_QUALITY,
        citation=EXPOSURE_CITATION,
    )
    study = Study(source="exposure", quality=(quality,))
    shares = evenly(source_quality(context, study).total, len(activity.subjects))
    return tuple(
        PlanGain(subject=each, xp=gain.xp)
        for each, share in zip(activity.subjects, shares, strict=True)
        if (gain := study_gain(context, study, each, share, lost=lost)).xp
    )


ACTIVITIES: Mapping[ActivityName, _Doing] = {
    "exposure": _Doing("Exposure", lambda _: "work", _unexposed, _exposure),
}


def _closed(context: RuleContext, subject: PlanSubject) -> Hindrance | None:
    """What keeps them from learning the subject in play; None if nothing does."""
    if subject.ability_id is None:
        if not has_the_gift(context):
            who = context.character.name or UNNAMED
            words = f"Without The Gift, {who} can't learn an Art."
            return Hindrance(words=words, citation=TAUGHT_CITATION)
        return arts_hindrance(context)
    ability = context.catalog.get(subject.ability_id)
    if not isinstance(ability, Ability):
        return Hindrance(
            words="The catalog has no such Ability.", citation=EXPOSURE_CITATION
        )
    if why := blank_problem(ability, subject.detail):
        return Hindrance(words=why, citation=ability.citation)
    access = ability_access(context, ability, "in_play", subject.detail)
    if access.allowed:
        return None
    return Hindrance(words=access.words, citation=access.citation)


def season_use(context: RuleContext, activity: Activity) -> SeasonUse:
    """What a season of it counts as. "A normal character works for two seasons
    of the year", which "generate Exposure experience" (DE p. 376)."""
    return ACTIVITIES[activity.name].use(context)


def teaching_use(context: RuleContext) -> SeasonUse:
    """What a season spent teaching counts as: work, if they live by it."""
    teaches = any(True for _ in facts_in_force(context, TeachesForWork))
    return "work" if teaches else "free"


def season_hindrance(
    context: RuleContext, activity: Activity, lost: TimeLost = NO_TIME_LOST
) -> Hindrance | None:
    """What stops them spending a season so; None if nothing does."""
    doing = ACTIVITIES[activity.name]
    return doing.hindrance(context, activity) or kept_from(doing.effort, lost)


def season_gains(
    context: RuleContext, activity: Activity, lost: TimeLost = NO_TIME_LOST
) -> tuple[PlanGain, ...]:
    """A subject that gets nothing of it is left out."""
    return ACTIVITIES[activity.name].gains(context, activity, lost)


def with_gains(character: Character, gains: tuple[PlanGain, ...]) -> Character:
    for gain in gains:
        character = add_experience(character, gain.subject, gain.xp)
    return character


def default_activity(context: RuleContext) -> Activity | None:
    """What they do with a season nobody planned: what the storyguide set, or
    Exposure to Magic Theory for a magus and to their best Ability that is no
    language for anyone else, the first by name of several as good. None if
    they have nothing they could learn so."""
    character = context.character
    if (own := character.default_plan) and season_hindrance(context, own) is None:
        return own
    if character.type == "magus":
        theory = context.catalog.magus_default()
        likely = [PlanSubject(ability_id=theory.id)] if theory else []
    else:
        likely = [
            PlanSubject(ability_id=held.id, detail=held.detail)
            for held in sorted(
                (each for each in character.abilities if each.xp),
                key=lambda each: (
                    -ability_score(context, each),
                    label_of(context, "abilities", each.id, each.detail).casefold(),
                ),
            )
            if not _is_language(context, held.id)
        ]
    each_alone = (Activity(name="exposure", subjects=(one,)) for one in likely)
    return next((a for a in each_alone if season_hindrance(context, a) is None), None)


def _is_language(context: RuleContext, ability_id: str) -> bool:
    ability = context.catalog.get(ability_id)
    return isinstance(ability, Ability) and ability.is_language


def subject_score(context: RuleContext, subject: PlanSubject) -> int:
    if subject.art is not None:
        return art_score(context, subject.art)
    assert subject.ability_id is not None
    held = ability_held(context.character, subject.ability_id, subject.detail)
    return ability_score(context, held)


def subject_xp(context: RuleContext, subject: PlanSubject) -> int:
    """What their experience in it counts for."""
    if subject.art is not None:
        return counted_art_xp(context, subject.art)
    assert subject.ability_id is not None
    held = ability_held(context.character, subject.ability_id, subject.detail)
    return counted_xp(context, held)


def has_reached(context: RuleContext, activity: Activity, goal: int) -> bool:
    return all(subject_score(context, each) >= goal for each in activity.subjects)


def seasons_until(
    context: RuleContext, activity: Activity, goal: int, most: int
) -> int | None:
    """How many seasons of it, as they now are, take every subject to `goal`;
    None if it takes more than `most`."""
    for count in range(most + 1):
        if has_reached(context, activity, goal):
            return count
        gains = season_gains(context, activity)
        context = replace(context, character=with_gains(context.character, gains))
    return None


def subject_label(context: RuleContext, subject: PlanSubject) -> str:
    if subject.ability_id is None:
        return str(subject.art).capitalize()
    return label_of(context, "abilities", subject.ability_id, subject.detail)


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
    """What they do, in a sentence: "Exposure to Magic Theory and Awareness"."""
    subjects = [subject_label(context, each) for each in activity.subjects]
    return f"{activity_label(activity.name)} to {joined(subjects)}"
