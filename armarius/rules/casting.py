"""Casting a Formulaic spell (DE p. 213)."""

from __future__ import annotations

from collections.abc import Iterable

from ..catalog import DE_BOOK, Citation, Spell
from ..records import TECHNIQUES, Art
from .auras import aura_on_magic
from .breakdown import Breakdown, Line
from .context import RuleContext
from .modifiers import collect_modifiers
from .options import is_on
from .scores import art_score
from .structural import structural_line

CASTING_CITATION = Citation(book=DE_BOOK, page=213, verified=True)
REQUISITE_CITATION = Citation(book=DE_BOOK, page=312, verified=True)


def casting_score(
    context: RuleContext, spell: Spell, *, within_focus: bool
) -> Breakdown:
    """Casting Score (DE p. 213): Technique + Form + Stamina - Encumbrance +
    Aura Modifier, and what adds to a Formulaic spell's Casting Total. The
    caster says whether the spell is `within_focus`."""
    character = context.character
    techniques: list[Art] = [a for a in spell.requisites if a in TECHNIQUES]
    forms: list[Art] = [a for a in spell.requisites if a not in TECHNIQUES]
    arts = (
        _applicable(context, spell.technique, techniques),
        _applicable(context, spell.form, forms),
    )
    lines = [*arts, _casting_line("stamina", "Stamina", character.stamina)]
    if character.encumbrance:
        lines.append(
            _casting_line("encumbrance", "Encumbrance", -character.encumbrance)
        )
    aura, botch_dice = aura_on_magic(context)
    lines += aura
    if within_focus and is_on(context.saga, "magical_focus"):
        lines += structural_line(context, "lowest_art_again", arts)
    modifiers, unknown = collect_modifiers(context, "formulaic_casting")
    return Breakdown(
        total_kind="formulaic_casting",
        lines=(*lines, *modifiers),
        botch_dice=botch_dice,
        unknown=unknown,
    )


def _casting_line(source_id: str, label: str, amount: int) -> Line:
    return Line(
        source_id=source_id, label=label, amount=amount, citation=CASTING_CITATION
    )


def _applicable(context: RuleContext, primary: Art, requisites: Iterable[Art]) -> Line:
    """The Art a spell is cast with: the lowest of the primary and its
    requisites (DE p. 312), the primary on a tie."""
    art = min((primary, *requisites), key=lambda a: art_score(context.character, a))
    amount = art_score(context.character, art)
    if art == primary:
        return _casting_line(art, art.capitalize(), amount)
    return Line(
        source_id=art,
        label=f"{art.capitalize()} (requisite)",
        amount=amount,
        citation=REQUISITE_CITATION,
    )
