"""The vis a Longevity Ritual is paid with (DE p. 261).

"Normally, only Creo, Corpus, and Vim vis may be used", any of them, so a
mix of the three. With the troupe's or storyguide's approval a magus may
substitute vis his magic is strongly associated with: the saga setting
`options.LONGEVITY_SUBSTITUTE_VIS` opens every Art, and the season's record
names the substitutes.

A ritual is paid in one Art (`vis_art`), with pawns of other Arts beside
it (`vis_mix`, "Also paid in"); `vis_art` pays the rest.
"""

from __future__ import annotations

from collections.abc import Mapping

from ..arts import ARTS, Art, is_art
from ..models import Saga
from . import options

SOURCE = (
    "Ars Magica Definitive Edition, Chapter Eight: The Laboratory, Longevity "
    "Rituals, p. 261; The Mysteries Revised Edition p. 42; Errata p. 29"
)

#: The Arts a Longevity Ritual's vis may be, by the book.
LONGEVITY_VIS_ARTS: tuple[Art, ...] = ("Creo", "Corpus", "Vim")
_BY_THE_BOOK = "Creo, Corpus or Vim"


def vis_arts(saga: Saga | None) -> tuple[Art, ...]:
    """The Arts a ritual's vis may be in `saga`: Creo, Corpus and Vim, or
    every Art while the troupe allows substitutes."""
    if options.is_on(saga, options.LONGEVITY_SUBSTITUTE_VIS):
        return ARTS
    return LONGEVITY_VIS_ARTS


def payment(
    saga: Saga | None, pawns: int, vis_art: str, vis_mix: Mapping[Art, int]
) -> tuple[str | None, dict[Art, int]]:
    """The pawns of each Art a ritual taking `pawns` is paid with: the
    other vis first, then `vis_art` for the rest (Art -> pawns). Or why it
    can't be paid that way. `vis_art` matters only when there is a rest."""
    arts = vis_arts(saga)
    cost: dict[Art, int] = {}
    for art, count in vis_mix.items():
        if art not in arts:
            return (
                f"{art} vis can't pay for a Longevity Ritual: only "
                f"{_BY_THE_BOOK}, unless the troupe allows substitutes (Saga "
                "Settings)."
            ), {}
        if count < 0:
            return "Other vis can't be negative.", {}
        if count:
            cost[art] = cost.get(art, 0) + count
    other = sum(cost.values())
    if other > pawns:
        return (
            f"The other vis ({other} pawns) is more than the ritual takes ({pawns})."
        ), {}
    if other == pawns and cost:
        return None, cost
    if not is_art(vis_art) or vis_art not in arts:
        named = _BY_THE_BOOK if arts == LONGEVITY_VIS_ARTS else "an Art"
        return f"Choose the vis to pay with: {named}.", {}
    cost[vis_art] = cost.get(vis_art, 0) + pawns - other
    return None, cost


def paid_text[A: str](cost: Mapping[A, int]) -> str:
    """ "3 pawn(s) of Corpus, 2 pawn(s) of Creo", or "no" for none."""
    return ", ".join(f"{n} pawn(s) of {art}" for art, n in cost.items()) or "no"


def substitutes[A: str](cost: Mapping[A, int]) -> dict[A, int]:
    """The pawns paid in Arts the book doesn't name: troupe-approved
    substitutes."""
    return {art: n for art, n in cost.items() if n and art not in LONGEVITY_VIS_ARTS}


def substitute_note[A: str](cost: Mapping[A, int]) -> str:
    """The season's record of substitute vis, a clause ("" for none):
    "2 pawn(s) of Ignem substituted with the troupe's approval (DE p. 261)"."""
    found = substitutes(cost)
    if not found:
        return ""
    return f"{paid_text(found)} substituted with the troupe's approval (DE p. 261)"
