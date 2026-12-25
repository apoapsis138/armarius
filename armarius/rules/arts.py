"""An Art's score in use, which every total that adds an Art reads."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace

from ..catalog import DE_BOOK, Citation
from ..records import TECHNIQUES, Art, Character
from .breakdown import Breakdown, Line
from .context import RuleContext
from .modifiers import collect_modifiers
from .scores import ART_STEP, art_score, xp_for_score

REQUISITE_CITATION = Citation(book=DE_BOOK, page=312, verified=True)


def art_total(context: RuleContext, art: Art, citation: Citation) -> Breakdown:
    """The score its experience has bought and what adds to it whenever the
    Art is used, as Puissant Art does (DE p. 105). `citation` is the page that
    adds the Art to the larger total."""
    score = Line(
        source_id=art,
        label=art.capitalize(),
        amount=art_score(context.character, art),
        citation=citation,
    )
    modifiers, unknown = collect_modifiers(context, "art", art)
    return Breakdown(total_kind="art", lines=(score, *modifiers), unknown=unknown)


def next_art_score_xp(character: Character, art: Art) -> int:
    """The experience points its next score costs in all (DE p. 49,
    Advancement Table)."""
    return xp_for_score(art_score(character, art) + 1, ART_STEP)


def applicable_art(
    context: RuleContext, primary: Art, requisites: Iterable[Art], citation: Citation
) -> Breakdown:
    """The Art a spell uses: the lowest of the primary and the requisites of
    its kind, Technique or Form (DE p. 312), the primary on a tie. What adds
    to an Art counts when they are compared (DE p. 105), so what was claimed
    on the others is kept as `passed_over`."""
    same: list[Art] = [
        a for a in requisites if (a in TECHNIQUES) == (primary in TECHNIQUES)
    ]
    totals = {art: art_total(context, art, citation) for art in (primary, *same)}
    art = min(totals, key=lambda a: totals[a].total)
    passed_over = tuple(
        line
        for other, total in totals.items()
        if other != art
        for line in total.lines
        if line.circumstance
    )
    used = replace(totals[art], passed_over=passed_over)
    if art == primary:
        return used
    score, *added = used.lines
    named = replace(
        score, label=f"{score.label} (requisite)", citation=REQUISITE_CITATION
    )
    return replace(used, lines=(named, *added))
