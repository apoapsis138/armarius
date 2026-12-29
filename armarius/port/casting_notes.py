"""What to know of a character's Casting Scores that no one score says: which
Casting Totals are halved, what a Magical Focus does, what else changes them,
and which auras help."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import replace
from fractions import Fraction
from typing import Final

from ..catalog import VirtueOrFlaw
from ..catalog.entries import art_kind
from ..records import Art
from ..rules import (
    Line,
    RatioLine,
    RuleContext,
    attunements,
    casting_changes,
    halved_arts,
    held_focus,
)
from .creation import Subject
from .sheet import SectionView

_MARKS: Final[Mapping[Fraction, str]] = {Fraction(1, 2): "½", Fraction(1, 4): "¼"}


def _mark(ratios: tuple[RatioLine, ...]) -> str:
    part = Fraction(1)
    for ratio in ratios:
        part *= ratio.part if ratio.change == "multiply" else 1 + ratio.part
    return _MARKS.get(part, f"×{part}")


def marked(total: int, ratios: tuple[RatioLine, ...]) -> str:
    """A Casting Score, with what its Casting Total is then multiplied by."""
    return f"{total} {_mark(ratios)}" if ratios else str(total)


def with_casting_notes(found: Subject, listed: SectionView) -> SectionView:
    return replace(listed, notes=tuple(_notes(found.context)))


def _notes(context: RuleContext) -> Iterator[str]:
    cite = context.catalog.cite
    for art, ratios in halved_arts(context).items():
        for ratio in ratios:
            yield (
                f"{art.capitalize()}: Casting Totals are {_changed(ratio)} after the "
                f"die, marked {_mark((ratio,))} "
                f"({_kind_of(context, ratio, art)}, {cite(ratio.citation)})."
            )
    if (focus := held_focus(context)) is not None:
        entry, taken = focus
        within = ", ".join(each.value for each in taken.choices) or taken.detail
        named = f": {within}" if within else ""
        yield (
            f"Magical Focus{named}. Where a spell is within it, the lowest "
            f"applicable Art counts again ({cite(entry.citation)})."
        )
    for affects, change in casting_changes(context):
        what = f"Casting {affects.capitalize()}"
        if isinstance(change, Line):
            said = f"{_amount(change)} to the {what}"
        else:
            said = f"{what}s are {_changed(change)}"
        when = " when it applies" if change.circumstance else ""
        yield f"{change.label}: {said}{when} ({cite(change.citation)})."
    for entry, realm, page in attunements(context):
        yield (
            f"{context.catalog.with_tier(entry, entry.name)}: "
            f"{_article(realm)} {realm.capitalize()} aura "
            "helps as much as a Magic one, and neither adds botch dice "
            f"({cite(page)})."
        )


def _amount(line: Line) -> str:
    """What it adds, or the ends of the range the storyguide picks it from."""
    ends = (line.picked_from[0], line.picked_from[-1]) if line.picked_from else ()
    said = " to ".join(f"{each:+}" for each in sorted(ends, key=abs))
    return (said or f"{line.amount:+}").replace("-", "−")


def _article(realm: str) -> str:
    return "an" if realm == "infernal" else "a"


def _changed(ratio: RatioLine) -> str:
    if ratio.change == "increase":
        return f"increased by {ratio.part}"
    return "halved" if ratio.part == Fraction(1, 2) else f"multiplied by {ratio.part}"


def _kind_of(context: RuleContext, ratio: RatioLine, art: Art) -> str:
    """What does so, named for the kind of Art it is about: "Deficient Form"."""
    entry = context.catalog.get(ratio.source_id)
    if isinstance(entry, VirtueOrFlaw):
        return entry.label(art_kind(art).capitalize())
    return ratio.label
