"""How many seasons of a year a character owes to work, and whether what they
plan leaves enough of them (DE p. 376)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

from ..catalog import DE_BOOK, Citation, HeldByTurns
from ..records import SEASONS, UNNAMED, Activity
from .breakdown import Breakdown, Line
from .context import RuleContext
from .modifiers import collect_modifiers, facts_in_force
from .seasons import season_use
from .taking import also_holding

WORK_CITATION: Final = Citation(book=DE_BOOK, page=376, verified=True)
#: "A character can never have more than four free seasons in a year."
MOST_FREE_CITATION: Final = Citation(book=DE_BOOK, page=91, verified=True)
SEASONS_IN_YEAR: Final = len(SEASONS)


@dataclass(frozen=True, slots=True)
class YearsWork:
    """What a year asks of a character before any season of it is theirs."""

    work: Breakdown
    worship: Breakdown

    @property
    def free(self) -> int:
        return max(SEASONS_IN_YEAR - self.work.total - self.worship.total, 0)


def seasons_of_work(context: RuleContext, year: int) -> YearsWork:
    """The seasons of work and of worship they owe in `year`."""
    context = also_holding(context, _held_in(context, year))
    of_type = context.allowance
    owed = Line(
        source_id="seasons_of_work",
        label=f"Being a {of_type.name}" if of_type else "No type known",
        amount=of_type.seasons_of_work if of_type else 0,
        citation=WORK_CITATION,
    )
    added, unknown = collect_modifiers(context, "seasons_of_work")
    lines = (owed, *added)
    total = sum(line.amount for line in lines)
    if over := min(max(total, 0), SEASONS_IN_YEAR) - total:
        held = Line(
            source_id="seasons_in_a_year",
            label="The four seasons of a year",
            amount=over,
            citation=MOST_FREE_CITATION,
        )
        lines += (held,)
    worship, _ = collect_modifiers(context, "seasons_of_worship")
    return YearsWork(
        work=Breakdown(total_kind="seasons_of_work", lines=lines, unknown=unknown),
        worship=Breakdown(total_kind="seasons_of_worship", lines=worship),
    )


def _held_in(context: RuleContext, year: int) -> list[str]:
    """The id of each entry they count as holding in that year and not the next."""
    turns = (fact.entries for *_, fact in facts_in_force(context, HeldByTurns))
    return [entries[year % len(entries)] for entries in turns]


@dataclass(frozen=True, slots=True)
class WorkShort:
    """Too few seasons of a year left for the work they owe."""

    #: How many more of them it takes.
    seasons: int
    words: str


def too_little_work(
    context: RuleContext,
    year: int,
    activity: Activity,
    times: int = 1,
    others: Iterable[Activity] = (),
) -> WorkShort | None:
    """Why `times` seasons of `activity`, beside what the `others` of that year
    go to, leave too few seasons of work; None if they don't. A season with
    nothing planned counts as work."""
    use = season_use(context, activity)
    if use == "work":
        return None
    uses = [*(season_use(context, each) for each in others), *[use] * times]
    owed = seasons_of_work(context, year)
    beside = min(owed.worship.total, SEASONS_IN_YEAR - owed.work.total)
    worship = min(uses.count("worship"), beside)
    taken = len(uses) - uses.count("work") - worship
    if taken <= owed.free:
        return None
    name = context.character.name or UNNAMED
    asks = _seasons(owed.work.total, "work")
    if owed.worship.total:
        asks += f" and {_seasons(owed.worship.total, 'worship')}"
    left = SEASONS_IN_YEAR - taken
    words = f"{name} owes {asks} in {year}, and this would leave {left or 'none'}."
    return WorkShort(taken - owed.free, words)


def _seasons(count: int, of: str) -> str:
    return f"{count} season{'' if count == 1 else 's'} of {of}"
