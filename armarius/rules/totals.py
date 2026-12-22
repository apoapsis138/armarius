"""Definitive Edition totals composed from typed inputs and catalog modifiers
(ADR 0002, ADR 0003)."""

from __future__ import annotations

from ..catalog import DE_BOOK, Citation
from .breakdown import Breakdown, Line
from .context import RuleContext
from .modifiers import collect_modifiers

SOAK_CITATION = Citation(book=DE_BOOK, page=394)


def soak_total(context: RuleContext) -> Breakdown:
    """Soak Total (DE p. 394): Stamina + Armor Protection + modifiers.

    Form Bonus for magi is added when Arts land; Wound Penalties do not apply
    to Soak (DE p. 395).
    """
    character = context.character
    base: list[Line] = [
        Line(
            source_id="stamina",
            label="Stamina",
            amount=character.stamina,
            citation=SOAK_CITATION,
        ),
    ]
    if character.armor_protection:
        base.append(
            Line(
                source_id="armor_protection",
                label="Armor Protection",
                amount=character.armor_protection,
                citation=SOAK_CITATION,
            )
        )
    mod_lines, unknown = collect_modifiers(context, "soak")
    return Breakdown(
        total_kind="soak",
        lines=(*base, *mod_lines),
        unknown=unknown,
    )
