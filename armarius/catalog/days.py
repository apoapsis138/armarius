"""Named days: the feasts and other days of the year a Content pack or a Saga
source gives a saga's calendar."""

from __future__ import annotations

from dataclasses import dataclass

from ..records import (
    LEAP_YEAR,
    LEAST_EASTER_OFFSET,
    MOST_DAY_NAME,
    MOST_EASTER_OFFSET,
    DayMark,
    Recurrence,
    check_int,
    days_in_month,
)
from .shapes import CatalogEntry, check_trimmed, naming


def _check_from(value: int, what: str, least: int, most: int) -> None:
    with naming(what):
        if not least <= check_int(value, what) <= most:
            raise ValueError(f"{what} is from {least} to {most}")


@dataclass(frozen=True, slots=True, kw_only=True)
class NamedDay(CatalogEntry):
    """A day that comes round every year, on a fixed date or so many days from
    Easter Sunday."""

    month: int | None = None
    day: int | None = None
    #: Days after Easter Sunday, or before it if below 0.
    easter_offset: int | None = None
    day_kind: DayMark

    def __post_init__(self) -> None:
        CatalogEntry.__post_init__(self)
        with naming("name"):
            check_trimmed(self.name, "name")
            if self.has_blank:
                raise ValueError("a named day has no blank in its name")
            if len(self.name) > MOST_DAY_NAME:
                raise ValueError(f"at most {MOST_DAY_NAME} characters")
        if self.easter_offset is not None:
            with naming("easter_offset"):
                if self.month is not None or self.day is not None:
                    raise ValueError("give it or month and day, not both")
            _check_from(
                self.easter_offset,
                "easter_offset",
                LEAST_EASTER_OFFSET,
                MOST_EASTER_OFFSET,
            )
            return
        if self.month is None and self.day is None:
            raise ValueError("a named day needs month and day, or easter_offset")
        if self.month is None or self.day is None:
            with naming("month" if self.month is None else "day"):
                raise ValueError("month and day go together")
        _check_from(self.month, "month", 1, 12)
        _check_from(self.day, "day", 1, days_in_month(LEAP_YEAR, self.month))

    @property
    def recurrence(self) -> Recurrence:
        """Its day, as the calendar's date questions ask for it."""
        if self.easter_offset is not None:
            return Recurrence(recurs="easter", easter_offset=self.easter_offset)
        return Recurrence(recurs="yearly", month=self.month, day=self.day)
