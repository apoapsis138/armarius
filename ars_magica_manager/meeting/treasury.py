"""Treasury and vis step."""

from __future__ import annotations

from ..form_spec import DialogField
from ..markup import escape
from ..models import Meeting, Saga, Tribunal
from ..sheets import tribunal as tribunal_sheet
from .base import Step, _join, _note_field, _note_text


class Treasury(Step):
    """The treasury as it stands, and the loans that fall due this year."""

    def _due(self, tribunal: Tribunal, meeting: Meeting) -> list[str]:
        year = meeting.get("year")
        return [
            f"{e.who or 'a loan'}: {tribunal_sheet.amount_text(e)}"
            for e in tribunal.treasury
            if e.kind == "loan" and not e.paid and e.due_year == year
        ]

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        found = [
            DialogField(f"balance_{n}", "", "info", f"{label}: {words}")
            for n, (label, words) in enumerate(tribunal_sheet.balance_lines(tribunal))
        ]
        due = self._due(tribunal, meeting)
        if due:
            found.append(DialogField("due", "", "info", "Loans due: " + "; ".join(due)))
        return [*found, _note_field(meeting, self.key)]

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            "The treasury's balance, and the loans that fall due this year.",
            "Nothing changes here: note anything paid or lent, and record it "
            "on the Treasury tab.",
        )

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        balance = [
            f"[$label]{escape(label)}:[/] {escape(words)}"
            for label, words in tribunal_sheet.balance_lines(tribunal)
        ]
        due = self._due(tribunal, meeting)
        return _join(
            *balance,
            f"[$label]Loans due:[/] {escape('; '.join(due))}" if due else "",
            _note_text(meeting, self.key),
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        due = self._due(tribunal, meeting)
        words = "The treasury was reckoned."
        if due:
            words += f" Loans due: {'; '.join(due)}."
        lines = tribunal_sheet.balance_lines(tribunal)
        return words, lines[0][1] if lines else ""
