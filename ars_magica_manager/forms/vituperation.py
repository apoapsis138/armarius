"""Completing Vituperation after its Aging roll (RoP: The Infernal p. 95)."""

from .. import commands, diaries, viewing
from ..markup import escape
from ..models import Character, Saga
from ..rules import realm_warping

TITLE = "Complete Vituperation"


def _award_text(score_before: int, rise: int, points: int) -> str:
    if points and rise:
        return (
            f"Award {points} Confidence Points and raise Confidence Score "
            f"from {score_before} to {score_before + rise}."
        )
    if points:
        return f"Award {points} Confidence Points."
    if rise:
        return f"Raise Confidence Score from {score_before} to {score_before + rise}."
    return "No Confidence award is due."


def complete(saga: Saga, character: Character) -> commands.Command:
    if not viewing.offers("complete_vituperation"):
        return commands.Refuse(TITLE, "Only the storyguide may complete Vituperation.")
    awards = character.aging.vituperation_awards
    if not awards:
        return commands.Refuse(TITLE, "There is no Vituperation to complete.")
    award = awards[0]
    rise, points = realm_warping.vituperation_award_due(character, award)
    preview = _award_text(character.background.confidence_score, rise, points)

    def finish() -> list[str]:
        score_before = character.background.confidence_score
        done = realm_warping.complete_vituperation(character, award.id)
        if done is None:
            return ["This Vituperation has already been completed."]
        applied_rise, applied_points = done
        text = _award_text(score_before, applied_rise, applied_points)
        diaries.write_ruled(
            saga, character, "Vituperation completed", text, "RoP: The Infernal p. 95"
        )
        return [text]

    return commands.Confirm(
        f"Has {escape(character.name)} finished Vituperation and made the Aging roll?\n\n{preview}",
        finish,
        title=TITLE,
        yes_label="Award Confidence" if points or rise else "Complete",
    )
