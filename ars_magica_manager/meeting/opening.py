"""Opening and the oaths step."""

from __future__ import annotations

from typing import Any

from .. import tribunals
from ..form_spec import DialogField
from ..markup import escape
from ..models import Meeting, Saga, Tribunal
from ..sheets import tribunal as tribunal_sheet
from .base import Step, _join, day_of, days


class Opening(Step):
    """The day count, where it is held, and the day each case is heard."""

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        cases = tribunal_sheet.heard_cases(tribunal)
        found = [
            DialogField(
                "place",
                "Held at",
                "text",
                meeting.get("place", ""),
                placeholder=tribunal.meeting_place.strip() or "a covenant",
            ),
            DialogField(
                "days",
                "Days",
                "int",
                days(meeting),
                required=True,
                hint="How long the meeting lasts; the last day is kept for "
                "the rulings and the closing.",
            ),
        ]
        if cases:
            found.append(DialogField("days_note", "", "info", "The day each is heard:"))
        found += [
            DialogField(
                f"day_{c.id}", c.title, "int", day_of(meeting, c), required=True
            )
            for c in cases
        ]
        return found

    def validate(self, meeting: Meeting, values: dict[str, Any]):
        count = values.get("days") or 0
        if count < 1:
            return "A meeting lasts at least a day."
        for key, value in values.items():
            if key.startswith("day_") and not 1 <= (value or 0) <= count:
                return f"Each case is heard on a day from 1 to {count}."
        return None

    def apply(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        meeting["place"] = values.get("place", "")
        meeting["days"] = values["days"]
        meeting["day_of"] = {
            key.removeprefix("day_"): value
            for key, value in values.items()
            if key.startswith("day_")
        }

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        roll = ", ".join(c.name for c in tribunals.covenants_of(saga, tribunal))
        return _join(
            f"[$label]Held at:[/] {escape(meeting.get('place') or '(not set)')}",
            f"[$label]Days:[/] {days(meeting)}",
            f"[$label]The roll of covenants:[/] {escape(roll or '(none recorded)')}",
        )

    def save_label(self):
        return "Open"

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            "Each case and motion is spread over the days but the last, in "
            "the order of the docket; the last day is kept for the rulings "
            "and the closing.",
            "Held at names the place in the Acta. Days sets how long the "
            "meeting lasts, and the day you give a case is the day its "
            "hearing and vote come in the order of business.",
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        roll = ", ".join(c.name for c in tribunals.covenants_of(saga, tribunal))
        place = meeting.get("place") or ""
        at = f" at {place}" if place else ""
        count = days(meeting)
        words = f"The Tribunal opened{at} and the oaths were sworn."
        if roll:
            words += f" The roll of covenants was read: {roll}."
        return words, f"{count} day{'' if count == 1 else 's'}"
