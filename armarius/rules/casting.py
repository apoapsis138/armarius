"""Casting a Formulaic spell (DE p. 213)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace

from ..catalog import DE_BOOK, Citation, Spell
from ..records import TECHNIQUES, Art, Character, Form, Technique
from .auras import aura_on_magic
from .breakdown import Breakdown, Line
from .characteristics import characteristic_total
from .context import RuleContext
from .modifiers import collect_modifiers
from .scores import art_score
from .structural import magical_focus

CASTING_CITATION = Citation(book=DE_BOOK, page=213, verified=True)
REQUISITE_CITATION = Citation(book=DE_BOOK, page=312, verified=True)


def casting_score(
    context: RuleContext, spell: Spell, *, within_focus: bool
) -> Breakdown:
    """Casting Score (DE p. 213): Technique + Form + Stamina - Encumbrance +
    Aura Modifier, and what adds to a Formulaic spell's Casting Total, for a
    firm voice and bold gestures (DE p. 216). The caster says whether the
    spell is `within_focus`."""
    character = context.character
    arts = (
        _applicable(character, spell.technique, spell.requisites),
        _applicable(character, spell.form, spell.requisites),
    )
    stamina = characteristic_total(context, "stamina", CASTING_CITATION)
    lines = [*arts, *stamina.lines]
    if character.encumbrance:
        lines.append(
            _casting_line("encumbrance", "Encumbrance", -character.encumbrance)
        )
    aura, botch_dice = aura_on_magic(context)
    lines += aura
    if within_focus:
        lines += magical_focus(context, arts)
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


def _applicable(character: Character, primary: Art, requisites: Iterable[Art]) -> Line:
    """The Art a spell is cast with: the lowest of the primary and the
    requisites of its kind, Technique or Form (DE p. 312), the primary on a
    tie."""
    same: list[Art] = [
        a for a in requisites if (a in TECHNIQUES) == (primary in TECHNIQUES)
    ]
    art = min((primary, *same), key=lambda a: art_score(character, a))
    line = _casting_line(art, art.capitalize(), art_score(character, art))
    if art == primary:
        return line
    return replace(line, label=f"{line.label} (requisite)", citation=REQUISITE_CITATION)
