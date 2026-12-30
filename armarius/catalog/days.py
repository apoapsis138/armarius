"""Named days: the feasts and other days of the year a Content pack or a Saga
source gives a saga's calendar."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from ..calendarium import days_later, easter
from ..records import (
    LEAP_YEAR,
    MOST_DAY_NAME,
    DayMark,
    SagaDate,
    check_int,
    days_in_month,
)
from .shapes import CatalogEntry, check_trimmed, naming

#: How far from Easter a named day may be. Easter is from 22 March to 25 April,
#: so each year has the day exactly once.
LEAST_EASTER_OFFSET: Final = -80
MOST_EASTER_OFFSET: Final = 250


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

    def in_year(self, year: int) -> SagaDate:
        """Its morning in `year`. 29 February is the 28th in a year without one."""
        if self.easter_offset is not None:
            return days_later(easter(year), self.easter_offset)
        assert self.month is not None and self.day is not None
        last = days_in_month(year, self.month)
        return SagaDate(year=year, month=self.month, day=min(self.day, last))
