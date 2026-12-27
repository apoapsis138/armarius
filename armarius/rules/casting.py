"""Casting a Formulaic spell (DE p. 213)."""

from __future__ import annotations

from dataclasses import replace

from ..catalog import DE_BOOK, Citation, Spell
from ..records import TECHNIQUES, Art, Form, Technique
from .arts import applicable_art, art_total
from .auras import aura_on_magic
from .breakdown import Breakdown, Line
from .characteristics import characteristic_total
from .context import RuleContext
from .modifiers import collect_modifiers, collect_ratios
from .structural import magical_focus

CASTING_CITATION = Citation(book=DE_BOOK, page=213, verified=True)


def casting_score(
    context: RuleContext, spell: Spell, *, within_focus: bool
) -> Breakdown:
    """Casting Score (DE p. 213): Technique + Form + Stamina - Encumbrance +
    Aura Modifier, for a firm voice and bold gestures (DE p. 216). The caster
    says whether the spell is `within_focus`."""
    arts = tuple(
        applicable_art(context, art, spell.requisites, CASTING_CITATION)
        for art in (spell.technique, spell.form)
    )
    return _casting(context, arts, within_focus=within_focus)


def bare_casting_score(
    context: RuleContext, technique: Technique, form: Form
) -> Breakdown:
    """The Casting Score of any Formulaic spell of that Technique and Form that
    has no requisites and is outside a focus (DE p. 213)."""
    arts = tuple(art_total(context, art, CASTING_CITATION) for art in (technique, form))
    return _casting(context, arts, within_focus=False)


def casting_total(context: RuleContext, score: Breakdown) -> Breakdown:
    """The Casting Total before the die (DE p. 213): that Casting Score, and
    what changes the total of a Formulaic spell and not its score."""
    on_total, _ = collect_modifiers(context, "formulaic_casting")
    ratios = collect_ratios(context, "formulaic_casting")
    return replace(score, on_total=on_total, ratios=ratios)


def _casting(
    context: RuleContext, arts: tuple[Breakdown, ...], *, within_focus: bool
) -> Breakdown:
    character = context.character
    stamina = characteristic_total(context, "stamina", CASTING_CITATION)
    lines = [*(line for art in arts for line in art.lines), *stamina.lines]
    if character.encumbrance:
        lines.append(
            _casting_line("encumbrance", "Encumbrance", -character.encumbrance)
        )
    aura, botch_dice = aura_on_magic(context)
    lines += aura
    if within_focus:
        lines += magical_focus(context, arts)
    on_score, unknown = collect_modifiers(context, "formulaic_casting", affects="score")
    return Breakdown(
        total_kind="formulaic_casting",
        lines=(*lines, *on_score),
        botch_dice=(*stamina.botch_dice, *botch_dice),
        unknown=unknown,
        passed_over=tuple(line for art in arts for line in art.passed_over),
    )


def _casting_line(source_id: str, label: str, amount: int) -> Line:
    return Line(
        source_id=source_id, label=label, amount=amount, citation=CASTING_CITATION
    )


def short_arts(
    technique: Technique, form: Form, requisites: tuple[Art, ...] = ()
) -> str:
    """A spell's Arts in the book's short form, as CrIg: the first two
    letters of each (DE p. 313), with requisites in brackets after their own
    kind of Art, as In(Cr)Vi(Im)."""

    def part(primary: Art) -> str:
        kind = primary in TECHNIQUES
        same = [a[:2].capitalize() for a in requisites if (a in TECHNIQUES) == kind]
        return primary[:2].capitalize() + (f"({', '.join(same)})" if same else "")

    return part(technique) + part(form)
