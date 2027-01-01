"""Raw vis as a character has it, lot by lot (DE pp. 212, 422)."""

from __future__ import annotations

import secrets
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import NamedTuple

from ..catalog import Catalog, Taint
from ..records import (
    MOST_VIS_USED,
    Character,
    TaintedVisUsed,
    VisLot,
    is_whole_number,
    parse_catalog_id,
)


def pawns_in_words(pawns: int) -> str:
    return "1 pawn" if pawns == 1 else f"{pawns} pawns"


def vis_words(lot: VisLot) -> str:
    """As "3 pawns of Ignem vis (golden acorns)". It never says what taints it:
    what it says may be read by someone who isn't to know."""
    held_in = f" ({lot.words})" if lot.words else ""
    return f"{pawns_in_words(lot.pawns)} of {lot.art.capitalize()} vis{held_in}"


def has_warning(taint: str | None, catalog: Catalog) -> bool:
    """Whether something is to be said before vis with that Taint is used. One
    whose source is out of play still has its warning."""
    entry = catalog.known(taint) if taint else None
    return isinstance(entry, Taint) and entry.warning != ""


def names_of_taints(taints: Iterable[str | None], catalog: Catalog) -> str:
    """Each Taint once, as "Faerie or Infernal", by its id if no source the saga
    has names it. Only for whoever may know of them."""
    entries = {taint: catalog.known(taint) for taint in taints if taint}
    return " or ".join(
        sorted(entry.name if entry else taint for taint, entry in entries.items())
    )


def vis_in_order(lots: Iterable[VisLot], catalog: Catalog) -> tuple[VisLot, ...]:
    """The order to offer `lots` in, or to take them where nobody chooses: any
    not known to be tainted, then those that are, then those whose Taint has a
    warning, the book's Taints before any other and the oldest lot first. It is
    the same whoever asks, so that nothing in it says that a lot has a hidden
    Taint."""

    def place(lot: VisLot) -> tuple[bool, bool, bool]:
        if lot.taint is None or not lot.taint_known:
            return False, False, False
        from_elsewhere = parse_catalog_id(lot.taint).prefix is not None
        return True, has_warning(lot.taint, catalog), from_elsewhere

    return tuple(sorted(lots, key=place))


class SpentVis(NamedTuple):
    character: Character
    #: How many of the pawns had each Taint, known to the players or not.
    taints: Mapping[str, int]


def spend_vis(
    character: Character, pawns: Mapping[str, int], catalog: Catalog
) -> SpentVis:
    """The character once they have used so many `pawns` of each lot, by its id.
    A lot with none left goes. It counts nothing toward what a season allows.
    ValueError unless they have that many of each."""
    held = {lot.id: lot for lot in character.raw_vis}
    if not pawns:
        raise ValueError("Say which vis is used.")
    taints: Counter[str] = Counter()
    for lot_id, used in pawns.items():
        lot = held.get(lot_id)
        if lot is None or not is_whole_number(used) or not 1 <= used <= lot.pawns:
            raise ValueError("Only vis that they have can be used.")
        if lot.taint is not None:
            taints[lot.taint] += used
    left = tuple(
        replace(lot, pawns=lot.pawns - pawns.get(lot.id, 0))
        for lot in character.raw_vis
        if lot.pawns > pawns.get(lot.id, 0)
    )
    after = replace(character, raw_vis=left)
    counted = {used.taint: used.pawns for used in after.tainted_vis_used}
    for taint, used in taints.items():
        if has_warning(taint, catalog):
            now = min(MOST_VIS_USED, counted.get(taint, 0) + used)
            after = with_vis_used(after, taint, now)
    return SpentVis(after, taints)


def with_vis_used(character: Character, taint: str, pawns: int) -> Character:
    """The character with the count of what they have used of one Taint at
    `pawns`. Of 0 nothing is kept. ValueError for a count a saga can't keep."""
    none = is_whole_number(pawns) and pawns == 0
    now = None if none else TaintedVisUsed(taint=taint, pawns=pawns)
    counts = character.tainted_vis_used
    if now and all(used.taint != taint for used in counts):
        return replace(character, tainted_vis_used=(*counts, now))
    kept = tuple(now if used.taint == taint else used for used in counts)
    return replace(character, tainted_vis_used=tuple(filter(None, kept)))


def vis_handed_over(
    giver: Character, lot: VisLot, pawns: int, receiver: Character
) -> tuple[Character, Character]:
    """Both of them once `pawns` of the giver's `lot` are the receiver's: a lot of
    its own, whatever they have already, with all that was said of it and its
    Taint. What is left keeps its id and its place. ValueError unless the giver
    has that many of it."""
    enough = is_whole_number(pawns) and 1 <= pawns <= lot.pawns
    if lot not in giver.raw_vis or not enough:
        raise ValueError("Only pawns that they have can be given.")
    left = lot.pawns - pawns
    kept = tuple(
        replace(each, pawns=left) if each == lot else each
        for each in giver.raw_vis
        if left or each != lot
    )
    given = replace(lot, id=secrets.token_hex(16), pawns=pawns)
    return (
        replace(giver, raw_vis=kept),
        replace(receiver, raw_vis=(*receiver.raw_vis, given)),
    )
