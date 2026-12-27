"""Who may work the magic of a tradition (DE pp. 119, 146, 203).

Pattern: Strategy, as a plain dict of functions. An entry names the tradition
it trains its holder in as data, and each tradition has its own rule here, so
another one adds a name and a function and changes no other.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from ..catalog import DE_BOOK, BarredFrom, Citation, Tradition, TrainedIn
from .context import RuleContext
from .modifiers import facts_in_force, has_the_gift

TAUGHT_CITATION = Citation(book=DE_BOOK, page=203, verified=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class Hindrance:
    """Why a character can't work a tradition's magic, and where it is printed."""

    words: str
    citation: Citation


MayWork = Callable[[RuleContext], Hindrance | None]


def _hermetic(context: RuleContext) -> Hindrance | None:
    """Only the Gifted can be taught Hermetic magic, and not all of them learn
    it (DE p. 203). Something held may stop one who has (DE p. 146)."""
    name = context.character.name
    if not has_the_gift(context):
        words = f"Without The Gift, {name} can't cast a Hermetic spell"
        return Hindrance(words=words, citation=TAUGHT_CITATION)
    taught = (fact.target for *_, fact in facts_in_force(context, TrainedIn))
    if "hermetic_magic" not in taught:
        words = f"{name} has no training in Hermetic magic"
        return Hindrance(words=words, citation=TAUGHT_CITATION)
    for entry, taken, fact in facts_in_force(context, BarredFrom):
        if fact.target == "hermetic_magic":
            label = context.catalog.label(taken)
            words = f"{label} bars {name} from Hermetic magic"
            return Hindrance(words=words, citation=entry.citation)
    return None


TRADITIONS: Mapping[Tradition, MayWork] = {"hermetic_magic": _hermetic}


def hindrance(context: RuleContext, tradition: Tradition) -> Hindrance | None:
    """What stops them working that tradition's magic; None if nothing does."""
    return TRADITIONS[tradition](context)
