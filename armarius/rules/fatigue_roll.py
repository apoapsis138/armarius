"""The Fatigue roll (DE p. 403)."""

from __future__ import annotations

from typing import Final

from .breakdown import Breakdown, Line
from .characteristics import characteristic_total
from .context import RuleContext
from .fatigue import FATIGUE_CITATION
from .gear import encumbrance_total
from .modifiers import collect_modifiers

#: What a Fatigue roll has to reach (DE p. 403).
FATIGUE_EASE_FACTOR: Final = 6


def fatigue_roll(context: RuleContext) -> tuple[Breakdown, Line]:
    """What is added to the die to keep from tiring, and what it has to reach
    (DE p. 403)."""
    stamina = characteristic_total(context, "stamina", FATIGUE_CITATION)
    carried = encumbrance_total(context).total
    hindered = Line(
        source_id="encumbrance",
        label="Encumbrance",
        amount=-carried,
        citation=FATIGUE_CITATION,
    )
    added, unknown = collect_modifiers(context, "fatigue_roll")
    terms = Breakdown(
        total_kind="fatigue_roll",
        lines=(*stamina.lines, *((hindered,) if carried else ()), *added),
        botch_dice=stamina.botch_dice,
        unknown=unknown,
        notes=stamina.notes,
    )
    target = Line(
        source_id="ease_factor",
        label="Ease Factor",
        amount=FATIGUE_EASE_FACTOR,
        citation=FATIGUE_CITATION,
    )
    return terms, target


def fatigue_cost(*, met: bool, botched: bool) -> int:
    """The Short-Term levels a Fatigue roll costs (DE p. 403). A botch costs two
    even where 0 meets what the roll had to reach."""
    return 2 if botched else 0 if met else 1
