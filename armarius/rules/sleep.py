"""The roll for a night's sleep, for those who may not sleep soundly (DE pp.
138-139, 144)."""

from __future__ import annotations

from typing import Final

from ..catalog import DE_BOOK, Citation, SleepsPoorly
from ..records import UNNAMED, check_int
from .breakdown import Breakdown, Line
from .context import RuleContext
from .fatigue import fatigue_penalty, has_night_terrors
from .modifiers import facts_in_force

TERRORS_CITATION = Citation(book=DE_BOOK, page=138, verified=True)
TIRED_CITATION = Citation(book=DE_BOOK, page=139, verified=True)
POOR_SLEEP_CITATION = Citation(book=DE_BOOK, page=144, verified=True)

TERRORS_EASE_FACTOR: Final = 9
SLEEP_EASE_FACTOR: Final = 6
#: The Long-Term levels at which sheer exhaustion lets them sleep (DE p. 144).
EXHAUSTED_AT: Final = 3
#: The most a storyguide takes from a roll against terrors after eerie or
#: terrifying events (DE p. 138).
MOST_TERRIFIED: Final = 3


def sleep_roll(context: RuleContext, events: int) -> tuple[Breakdown, Line]:
    """What is added to the die to sleep soundly tonight, and what it has to
    reach. `events` is what the storyguide takes from it for what they faced, 0
    or below. ValueError if they have no such roll to make."""
    character = context.character
    name = character.name or UNNAMED
    if -MOST_TERRIFIED > check_int(events, "events") or events > 0:
        raise ValueError(f"Recent events take from 0 to {MOST_TERRIFIED} from it.")
    if character.tonights_sleep is not None:
        raise ValueError(f"{name}'s sleep tonight is already rolled for.")
    if has_night_terrors(context):
        if character.night_terrors_sleeping_until is not None:
            raise ValueError(f"{name} is in a deep, dreamless sleep.")
        return _against_terrors(context, events)
    if not any(True for _ in facts_in_force(context, SleepsPoorly)):
        raise ValueError(f"{name} sleeps soundly without a roll.")
    if events:
        raise ValueError("Recent events change only a roll against terrors.")
    if character.long_term_fatigue >= EXHAUSTED_AT:
        raise ValueError(f"{name} sleeps through the night from sheer exhaustion.")
    terms = Breakdown(total_kind="sleep_disorder", lines=())
    return terms, _ease_factor(SLEEP_EASE_FACTOR, "Ease Factor", POOR_SLEEP_CITATION)


def _against_terrors(context: RuleContext, events: int) -> tuple[Breakdown, Line]:
    faced = Line(
        source_id="recent_events",
        label="Eerie or terrifying events",
        amount=events,
        citation=TERRORS_CITATION,
    )
    terms = Breakdown(total_kind="night_terrors", lines=(faced,) if events else ())
    tired = fatigue_penalty(context).total
    if not tired:
        return terms, _ease_factor(TERRORS_EASE_FACTOR, "Ease Factor", TERRORS_CITATION)
    label = "Ease Factor, less their Fatigue penalty"
    return terms, _ease_factor(TERRORS_EASE_FACTOR + tired, label, TIRED_CITATION)


def _ease_factor(amount: int, label: str, page: Citation) -> Line:
    return Line(source_id="ease_factor", label=label, amount=amount, citation=page)
