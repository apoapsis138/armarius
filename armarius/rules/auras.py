"""What a supernatural aura does to magic (DE p. 411, Realm Interaction)."""

from __future__ import annotations

from collections.abc import Mapping
from fractions import Fraction

from ..catalog import DE_BOOK, AttunedTo, Citation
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


def aura_on_magic(context: RuleContext) -> tuple[tuple[Line, ...], tuple[Line, ...]]:
    """The Aura Modifier of a magic power used in the context's place, and
    the botch dice it adds: one for each point of an aura of another realm.
    One they are attuned to counts as Magic's own does (DE p. 236). Neither
    while Realm Interaction is switched off."""
    place = context.place
    per_point = MAGIC_PER_POINT.get(place.realm)
    if per_point is None or not is_on(context.saga, "realm_interaction"):
        return (), ()

    def line(amount: int) -> Line:
        return Line(
            source_id="aura",
            label=f"{place.realm.capitalize()} aura {place.aura}",
            amount=amount,
            citation=REALM_INTERACTION_CITATION,
        )

    attuned = (fact.realm for *_, fact in facts_in_force(context, AttunedTo))
    if place.realm in {"magic", *attuned}:
        return (line(place.aura),), ()
    return (line(round_down(per_point * place.aura)),), (line(place.aura),)
