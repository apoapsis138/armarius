"""Which fields of an entry each House rule form asks, and which it leaves.

Each form has a table beside its draft, keyed by the models the form reaches.
A field a form leaves alone keeps what the entry has stored.

Pattern: Value Object (`FieldSides`) in plain tables.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from ..catalog import LONG_TEXT

#: An entry's fields as a House rule is written.
Written = dict[str, object]


@dataclass(frozen=True, slots=True)
class FieldSides:
    """The fields of one model, each on one side."""

    #: Those the form's draft carries.
    asked: frozenset[str]
    #: Those a save keeps as stored.
    left: frozenset[str]

    def and_also(self, *, asked: str = "", left: str = "") -> FieldSides:
        """These and more, each given as names with spaces between."""
        return FieldSides(
            self.asked | frozenset(asked.split()), self.left | frozenset(left.split())
        )


NO_FIELDS: Final = FieldSides(frozenset(), frozenset())
#: What every entry has. A new entry's id is made for it.
EVERY_ENTRY: Final = NO_FIELDS.and_also(asked="name citation", left="id")
#: Of where it is printed, a form asks the page. Its source says the rest.
CITATION: Final = NO_FIELDS.and_also(asked="page", left="book verified pack")


def described(page: int | None, text: str, summary: str) -> Written:
    """What a form says of any entry last, as the entry has it."""
    said = text.strip()
    short = summary.strip() if len(said) > LONG_TEXT else ""
    return {"page": page, "text": said, "summary": short or None}
