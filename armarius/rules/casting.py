"""Casting a Formulaic spell (DE p. 213)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from fractions import Fraction

from ..catalog import DE_BOOK, Citation, ModifierAim, Spell
from ..records import ARTS, TECHNIQUES, Art, Form, Technique
from .arts import applicable_art, art_total, arts_added
from .auras import aura_on_magic
from .breakdown import Breakdown, Line, RatioLine
from .characteristics import characteristic_total
from .context import RuleContext
from .gear import encumbrance_total
from .modifiers import collect_modifiers, collect_ratios, declared_circumstances
from .scores import round_up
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
    what changes the total of a Formulaic spell and not its score, some of it
    only with an Art the score adds (DE p. 125)."""
    on_total, _ = collect_modifiers(context, "formulaic_casting")
    ratios = collect_ratios(context, "formulaic_casting", arts_added(score))
    return replace(score, on_total=on_total, ratios=ratios)


def casting_changes(
    context: RuleContext,
) -> Iterator[tuple[ModifierAim, Line | RatioLine]]:
    """What changes a Formulaic spell's Casting Total and isn't in the bare
    Casting Scores, whatever its Arts, each beside whether it changes the
    `score` or the `total`: what always does, then what each circumstance would
    if it alone were claimed. One that a better one leaves with nothing to add
    is left out."""
    for claimed in ("", *sorted(declared_circumstances(context))):
        then = replace(
            context, claimed_circumstances=frozenset({claimed} if claimed else ())
        )
        aims: tuple[ModifierAim, ...] = ("score", "total") if claimed else ("total",)
        for affects in aims:
            added, _ = collect_modifiers(then, "formulaic_casting", affects=affects)
            for line in added:
                if line.amount and line.circumstance == claimed:
                    yield affects, line
        for ratio in collect_ratios(then, "formulaic_casting"):
            if ratio.circumstance == claimed:
                yield "total", ratio


def halved_arts(context: RuleContext) -> dict[Art, tuple[RatioLine, ...]]:
    """What always changes a Formulaic spell's whole Casting Total for adding
    an Art, by the Art (DE p. 125)."""
    then = replace(context, claimed_circumstances=frozenset())
    always = collect_ratios(then, "formulaic_casting")
    changed: dict[Art, tuple[RatioLine, ...]] = {
        art: tuple(
            each
            for each in collect_ratios(then, "formulaic_casting", (art,))
            if each not in always
        )
        for art in ARTS
    }
    return {art: ratios for art, ratios in changed.items() if ratios}


def _casting(
    context: RuleContext, arts: tuple[Breakdown, ...], *, within_focus: bool
) -> Breakdown:
    burdened = encumbrance_total(context)
    stamina = characteristic_total(context, "stamina", CASTING_CITATION)
    lines = [*(line for art in arts for line in art.lines), *stamina.lines]
    if burdened.total:
        lines.append(_casting_line("encumbrance", "Encumbrance", -burdened.total))
    aura, botch_dice = aura_on_magic(context)
    lines += aura
    if within_focus:
        lines += magical_focus(context, arts)
    on_score, unknown = collect_modifiers(context, "formulaic_casting", affects="score")
    return Breakdown(
        total_kind="formulaic_casting",
        lines=(*lines, *on_score),
        botch_dice=(*stamina.botch_dice, *botch_dice),
        unknown=tuple(dict.fromkeys((*unknown, *burdened.unknown))),
        notes=burdened.notes,
        passed_over=tuple(line for art in arts for line in art.passed_over),
    )


def _casting_line(source_id: str, label: str, amount: int) -> Line:
    return Line(
        source_id=source_id, label=label, amount=amount, citation=CASTING_CITATION
    )


def magnitude(level: int) -> int:
    """A spell's magnitude: a fifth of its level, rounded up (DE p. 301)."""
    return round_up(Fraction(level, 5))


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
