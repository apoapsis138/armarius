"""What a supernatural aura does to magic (DE p. 411, Realm Interaction)."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import replace
from fractions import Fraction

from ..catalog import DE_BOOK, AttunedTo, Citation, VirtueOrFlaw
from ..records import Realm
from .breakdown import Line
from .context import RuleContext
from .modifiers import facts_in_force
from .options import REALM_INTERACTION_CITATION, is_on
from .scores import round_down

#: What each point of an aura adds to a magic power. The mundane realm has no
#: aura, so it has no row.
MAGIC_PER_POINT: Mapping[Realm, Fraction] = {
    "magic": Fraction(1),
    "faerie": Fraction(1, 2),
    "divine": Fraction(-3),
    "infernal": Fraction(-1),
}


ATTUNED_CITATION = Citation(book=DE_BOOK, page=236, verified=True)
#: A power used in a regio of another realm (DE p. 422).
REGIO_CITATION = Citation(book=DE_BOOK, page=422, verified=True)


def attunements(context: RuleContext) -> Iterator[tuple[VirtueOrFlaw, Realm, Citation]]:
    """Each realm whose auras they are attuned to, after what makes them so and
    before where that is printed: the rule's own page for one of the core book's
    (DE p. 236). None while Realm Interaction is switched off."""
    if not is_on(context.saga, "realm_interaction"):
        return
    for entry, _, fact in facts_in_force(context, AttunedTo):
        core = entry.citation.book == DE_BOOK
        yield entry, fact.realm, ATTUNED_CITATION if core else entry.citation


def aura_on_magic(context: RuleContext) -> tuple[tuple[Line, ...], tuple[Line, ...]]:
    """The Aura Modifier of a magic power used in the context's aura, and the
    botch dice it adds: one for each point of an aura of another realm, twice
    that in a regio. One they are attuned to counts as Magic's own does (DE
    p. 236). Neither while Realm Interaction is switched off.

    A line names only what of the aura may be told. One that doesn't name the
    realm cites the same page whatever they are attuned to."""
    aura = context.aura
    per_point = MAGIC_PER_POINT.get(aura.realm)
    if per_point is None or not is_on(context.saga, "realm_interaction"):
        return (), ()

    label = "Aura"
    if aura.realm_told:
        label = f"{aura.realm.capitalize()} aura {aura.rating}"
        if aura.because_of:
            label += f" ({' and '.join(aura.because_of)})"

    def line(amount: int, page: Citation = REALM_INTERACTION_CITATION) -> Line:
        shown = page if aura.realm_told else REALM_INTERACTION_CITATION
        return Line(source_id="aura", label=label, amount=amount, citation=shown)

    if aura.realm == "magic":
        return (line(aura.rating),), ()
    for _, realm, page in attunements(context):
        if realm == aura.realm:
            return (line(aura.rating, page),), ()
    dice = line(aura.rating)
    if aura.in_regio:
        dice = replace(dice, amount=2 * aura.rating)
        if aura.realm_told and aura.regio_told:
            named = f"{label}, in a regio"
            dice = replace(dice, label=named, citation=REGIO_CITATION)
    return (line(round_down(per_point * aura.rating)),), (dice,)
