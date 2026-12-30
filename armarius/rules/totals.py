"""Definitive Edition totals composed from typed inputs and catalog modifiers
(ADR 0002, ADR 0003)."""

from __future__ import annotations

from ..catalog import DE_BOOK, Citation
from .breakdown import Breakdown, entry_line
from .characteristics import characteristic_total
from .context import RuleContext
from .gear import worn_armor
from .modifiers import collect_modifiers, collect_ratios

SOAK_CITATION = Citation(book=DE_BOOK, page=394, verified=True)


def soak_total(context: RuleContext) -> Breakdown:
    """Soak Total (DE p. 394): Stamina + the Protection of worn
    armor + modifiers
    (without Form Bonus). Wound Penalties do not apply to Soak (DE p. 395)."""
    base = list(characteristic_total(context, "stamina", SOAK_CITATION).lines)
    worn = worn_armor(context)
    notes: tuple[str, ...] = ()
    lacking: tuple[str, ...] = ()
    if worn and worn.uncounted:
        notes = (f"{worn.label}: {worn.uncounted}",)
        lacking = tuple(
            each
            for each in (worn.piece.entry,)
            if each and not context.catalog.known(each)
        )
    elif worn and worn.entry and worn.covers and worn.covers.protection:
        base.append(entry_line(worn.entry, worn.label, worn.covers.protection))
    mod_lines, unknown = collect_modifiers(context, "soak")
    return Breakdown(
        total_kind="soak",
        lines=(*base, *mod_lines),
        ratios=collect_ratios(context, "soak"),
        unknown=tuple(dict.fromkeys((*unknown, *lacking))),
        notes=notes,
    )
