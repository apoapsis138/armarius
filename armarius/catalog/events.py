"""Events: the feasts and other days a Content pack or a Saga source gives a
saga's calendar."""

from __future__ import annotations

from dataclasses import dataclass

from ..records import MOST_DAY_NAME, DayMark, Recurrence
from .shapes import CatalogEntry, check_trimmed, naming


@dataclass(frozen=True, slots=True, kw_only=True)
class Event(CatalogEntry):
    """A day that comes round as its `recurrence` says. An author writes the
    fields of the recurrence beside the event's own."""

    recurrence: Recurrence
    day_kind: DayMark

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        with naming("name"):
            check_trimmed(self.name, "name")
            if self.has_blank:
                raise ValueError("an event has no blank in its name")
            if len(self.name) > MOST_DAY_NAME:
                raise ValueError(f"at most {MOST_DAY_NAME} characters")
