"""More's Story Experience on a grog's This Season: the experience a story
gives a grog, applied at once and noted in the Diary, and counted against
the year's update (Grogs p. 67): each award takes a season of it, in the
order exposure, vocational, practice, exposure.

The award is an Adventure's: a Source Quality of 5 to 10, split among the
Abilities the story used, at most 5 to any one (DE p. 376).
"""

from __future__ import annotations

from typing import Any

from ..adventure_subjects import ADVENTURE_SUBJECTS, entries_of, subjects_field
from ..commands import Command, Form, Refuse, notes
from ..form_spec import DialogField
from ..markup import escape
from ..models import Character, DiaryEntry, GrogYear, Saga
from ..rules import activities
from ..seasons.character_effects import _add_xp

TITLE = "Story Experience"
HELP_ID = "grog-story-xp"
SOURCE = (
    "Grogs p. 67 (story experience for grogs); Ars Magica Definitive "
    "Edition, Adventure, p. 376"
)


def fields(character: Character) -> list[DialogField]:
    names = sorted({a.name for a in character.abilities})
    options = [(escape(n), activities.ability_subject(n)) for n in names]
    return [
        DialogField(
            "story",
            "The story",
            "text",
            "",
            placeholder="e.g. The wolves of the high pasture",
        ),
        subjects_field(
            options,
            {},
            [],
            hint="The Abilities the story used: the award is split among "
            "them, at most 5 to one (DE p. 376).",
        ),
    ]


def gains(values: dict[str, Any]) -> list[tuple[str, int]]:
    """(subject, xp) the award gives, as the form lists them."""
    return entries_of(values.get(ADVENTURE_SUBJECTS))


def problem(values: dict[str, Any]) -> str | None:
    given = gains(values)
    if not given:
        return "Choose an Ability and the experience it gains."
    if any(xp > activities.ADVENTURE_PER_SUBJECT for _, xp in given):
        return (
            f"At most {activities.ADVENTURE_PER_SUBJECT} experience goes to one "
            "Ability from a story (DE p. 376)."
        )
    total = sum(xp for _, xp in given)
    if total > activities.ADVENTURE_MAX:
        return (
            f"A story gives {activities.ADVENTURE_MIN} to "
            f"{activities.ADVENTURE_MAX} experience in all (DE p. 376); this "
            f"is {total}."
        )
    return None


def apply(saga: Saga, character: Character, values: dict[str, Any]) -> list[str]:
    given = gains(values)
    for subject, xp in given:
        _add_xp(character, subject, xp)
    if character.grog_year is None:
        character.grog_year = GrogYear()
    character.grog_year.story_awards += 1
    awards = character.grog_year.story_awards
    summary = ", ".join(
        f"{escape(activities.subject_label(s, {}))} +{xp}" for s, xp in given
    )
    lines = [
        f"{escape(character.name)} gains {summary}.",
        f"{awards} story award{'s' if awards > 1 else ''} this year: the Winter "
        "update loses a season for each (Grogs p. 67).",
    ]
    story = str(values.get("story") or "").strip() or "a story"
    character.diary.append(
        DiaryEntry(
            saga.current_year,
            saga.current_season,
            f"Story experience: {story}",
            "\n".join([*lines, f"Rules: {SOURCE}"]),
            activity="Adventure",
        )
    )
    return notes(*lines)


def story_form(saga: Saga, character: Character | None) -> Command:
    if character is None:
        return Refuse(TITLE, "Choose a character first.")
    if activities.is_planned(character):
        return Refuse(
            TITLE,
            f"{escape(character.name)} plans seasons: plan an Adventure on This "
            "Season instead.",
        )
    return Form(
        f"{TITLE}: {escape(character.name)}",
        lambda: fields(character),
        lambda values: apply(saga, character, values),
        validate=problem,
        help_id=HELP_ID,
    )
