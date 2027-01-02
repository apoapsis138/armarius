"""What being badly hurt takes from a season (DE pp. 379, 405)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Final, Literal

from ..calendarium import SeasonYear, days_in, nights_between, season_of
from ..catalog import DE_BOOK, Citation
from ..records import Character, DaysHurt, SagaDate
from .breakdown import RatioLine
from .condition import has_days, is_incapacitated
from .context import RuleContext
from .ledger import joined
from .traditions import Hindrance
from .wounds import wound_penalty

#: The Wound Penalties at which a season suffers, and is lost (DE p. 405).
MODERATE: Final = -3
SEVERE: Final = -6
WOUNDS_CITATION: Final = Citation(book=DE_BOOK, page=405, verified=True)
DISTRACTION_CITATION: Final = Citation(book=DE_BOOK, page=379, verified=True)
#: The book counts months lost, of which a season has three (DE p. 379). It
#: gives none a length in days: 30 is how Armarius reads it.
DAYS_IN_MONTH: Final = 30
MONTHS_IN_SEASON: Final = 3
#: What a season's activity asks of a body: study, work in a laboratory or at a
#: craft, or nothing that time lost ever keeps anyone from.
Effort = Literal["study", "labor", "none"]


@dataclass(frozen=True, slots=True, kw_only=True)
class TimeLost:
    """What wounds and days away take from one season. No day counts twice: one
    they are away for is lost, however hurt they are."""

    months: int = 0
    #: Whether wounds halve all they would learn.
    halved: bool = False
    #: Whether wounds kept them from labor for a month of it.
    no_labor: bool = False
    #: How many months wounds alone took.
    months_hurt: int = 0
    #: Whether wounds would halve it, had they been away for none of it.
    hurt_halves: bool = False

    @property
    def all_to_wounds(self) -> bool:
        """Whether wounds alone left them no month of it."""
        return self.months_hurt >= MONTHS_IN_SEASON

    @property
    def to_wounds_alone(self) -> TimeLost:
        """It without the days they were away."""
        return replace(self, months=self.months_hurt, halved=self.hurt_halves)

    @property
    def ratios(self) -> tuple[RatioLine, ...]:
        """What each changes of an Advancement Total: half of it, if halved, and
        then a third less for each month lost, rounded up (DE pp. 379, 405)."""
        found: list[RatioLine] = []
        if self.halved:
            found.append(
                RatioLine(
                    source_id="wounds",
                    label="Wounds",
                    change="multiply",
                    part=Fraction(1, 2),
                    citation=WOUNDS_CITATION,
                )
            )
        if self.months:
            found.append(
                RatioLine(
                    source_id="months_lost",
                    label="Months lost",
                    change="left",
                    part=Fraction(MONTHS_IN_SEASON - self.months, MONTHS_IN_SEASON),
                    citation=DISTRACTION_CITATION,
                )
            )
        return tuple(found)

    @property
    def words(self) -> str:
        """Why they learned less, in sentences; empty if nothing was lost."""
        said: list[str] = []
        if self.halved:
            said.append("Their wounds halved what they could learn.")
        if self.months:
            lost = "1 month" if self.months == 1 else f"{self.months} months"
            said.append(f"They lost {lost} of it.")
        return " ".join(said)


NO_TIME_LOST: Final = TimeLost()


def time_lost(character: Character, season: SeasonYear, days_away: int = 0) -> TimeLost:
    """What that season has lost so far, with the days their storyguide says they
    are away."""
    hurt = days_hurt_in(character, season)
    moderate, severe = (hurt.moderate, hurt.severe) if hurt else (0, 0)
    whole = days_in(season)
    lost = min(severe + days_away, whole)
    return TimeLost(
        months=min(lost // DAYS_IN_MONTH, MONTHS_IN_SEASON),
        halved=min(moderate, whole - lost) >= DAYS_IN_MONTH,
        no_labor=moderate + severe >= DAYS_IN_MONTH,
        months_hurt=min(severe // DAYS_IN_MONTH, MONTHS_IN_SEASON),
        hurt_halves=min(moderate, whole - min(severe, whole)) >= DAYS_IN_MONTH,
    )


def kept_from(effort: Effort, lost: TimeLost) -> Hindrance | None:
    """What the time lost stops them doing; None if nothing."""
    if effort == "none":
        return None
    if effort == "labor" and lost.no_labor:
        words = "They were too badly hurt for a month of it to work so."
        return Hindrance(words=words, citation=WOUNDS_CITATION)
    if lost.months >= MONTHS_IN_SEASON:
        words = "They lost all three months of it."
        return Hindrance(words=words, citation=DISTRACTION_CITATION)
    return None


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
