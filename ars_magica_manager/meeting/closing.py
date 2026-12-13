"""Closing step."""

from __future__ import annotations

from ..form_spec import DialogField
from ..markup import escape
from ..models import Meeting, Saga, Tribunal
from ..sheets import tribunal as tribunal_sheet
from .base import Step, _next, _note_field


class Closing(Step):
    """Ends the meeting: each case with a ruling is decided, the meeting
    goes into the Diary, and the next one is set."""

    def needs_answer(self, saga: Saga, tribunal: Tribunal, meeting: Meeting) -> bool:
        # Closing can't be undone: the storyguide closes the meeting.
        return True

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return [
            DialogField("what", "", "info", closing_text(saga, tribunal, meeting)),
            _note_field(meeting, self.key),
        ]

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return escape(closing_text(saga, tribunal, meeting))

    def save_label(self):
        return "Close"

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            closing_text(saga, tribunal, meeting),
            "Closing ends the meeting; its steps can't be held again afterwards.",
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            f"The Tribunal closed; it meets again in "
            f"{meeting.get('season', 'Summer')} {_next(tribunal, meeting)}.",
            "",
        )


def closing_text(saga: Saga, tribunal: Tribunal, meeting: Meeting) -> str:
    """What closing the meeting does."""
    decided = sum(bool(c.outcome.strip()) for c in tribunal_sheet.heard_cases(tribunal))
    words = f"{decided} case{'' if decided == 1 else 's'}"
    return (
        f"Closing ends the meeting: {words} with a ruling are decided (their "
        f"fines owed to the treasury, and into the Code as the rulings say), "
        f"the Acta goes into the Diary, and the next meeting is set for "
        f"{meeting.get('season', 'Summer')} {_next(tribunal, meeting)}."
    )
