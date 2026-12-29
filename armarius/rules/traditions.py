"""Who may work the magic of a tradition (DE pp. 119, 146, 203).

Pattern: Strategy, as a plain dict of functions. An entry names the tradition
it trains its holder in as data, and each tradition has its own rule here, so
another one adds a name and a function and changes no other.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from ..catalog import DE_BOOK, Barrable, BarredFrom, Citation, Tradition, TrainedIn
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
    return _barred(context, "hermetic_magic", "Hermetic magic")


def _barred(context: RuleContext, target: Barrable, called: str) -> Hindrance | None:
    for entry, taken, fact in facts_in_force(context, BarredFrom):
        if fact.target == target:
            label = context.catalog.label(taken)
            words = f"{label} bars {context.character.name} from {called}"
            return Hindrance(words=words, citation=entry.citation)
    return None


TRADITIONS: Mapping[Tradition, MayWork] = {"hermetic_magic": _hermetic}


def hindrance(context: RuleContext, tradition: Tradition) -> Hindrance | None:
    """What stops them working that tradition's magic; None if nothing does."""
    return TRADITIONS[tradition](context)


def arts_hindrance(context: RuleContext) -> Hindrance | None:
    """What stops them improving a Hermetic Art; None if nothing does."""
    return hindrance(context, "hermetic_magic") or _barred(
        context, "improving_arts", "improving Hermetic Arts"
    )


def hermetic_arts_open(context: RuleContext) -> bool:
    """Whether the character's Hermetic Arts are open (DE pp. 270-271).

    True for a magus, for a character with The Gift and Hermetic training
    (Hermetic Magus, Apprentice, Abandoned Apprentice), or for anyone already
    holding Hermetic Art experience or spells. An unopened Gifted companion
    returns False.
    """
    character = context.character
    if (
        character.type == "magus"
        or any(art.xp for art in character.arts)
        or bool(character.spells)
    ):
        return True
    if not has_the_gift(context):
        return False
    taught = (fact.target for *_, fact in facts_in_force(context, TrainedIn))
    return "hermetic_magic" in taught
