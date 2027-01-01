"""What being badly hurt takes from a season (DE pp. 379, 405)."""

from __future__ import annotations

from typing import Final

from ..calendarium import SeasonYear, nights_between, season_of
from ..records import Character, DaysHurt, SagaDate
from .condition import has_days, is_incapacitated
from .context import RuleContext
from .ledger import joined
from .wounds import wound_penalty

#: The Wound Penalties at which a season suffers, and is lost (DE p. 405).
MODERATE: Final = -3
SEVERE: Final = -6


def days_hurt_in(character: Character, season: SeasonYear) -> DaysHurt | None:
    """Their days hurt in that season; None if there were none."""
    days = character.days_hurt
    return days if days and season_of(days.until) == season else None


def days_hurt_after(context: RuleContext, date: SagaDate) -> DaysHurt | None:
    """Their days hurt in the saga's season once `date`, which is in it, comes
    with the wounds they have."""
    who, now = context.character, context.saga.date
    days = days_hurt_in(who, season_of(now))
    if not has_days(who):
        return days
    penalty = wound_penalty(context).total
    severe = penalty <= SEVERE or is_incapacitated(who)
    if not severe and penalty > MODERATE:
        return days
    begins = max(now, days.until) if days else now
    more = nights_between(begins, date) if begins < date else 0
    if not more:
        return days
    return DaysHurt(
        until=date,
        moderate=(days.moderate if days else 0) + (0 if severe else more),
        severe=(days.severe if days else 0) + (more if severe else 0),
    )


def days_hurt_words(days: DaysHurt) -> str:
    """What the Diary says of them, after a name."""
    at = [
        f"{_days(count)} at {penalty}"
        for count, penalty in (
            (days.moderate, f"{MODERATE} to {SEVERE + 1}"),
            (days.severe, f"{SEVERE} or worse"),
        )
        if count
    ]
    return f"has been badly hurt in {season_of(days.until)}: {joined(at)}."


def _days(count: int) -> str:
    return "1 day" if count == 1 else f"{count} days"
