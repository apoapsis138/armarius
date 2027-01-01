"""Raw vis as a character has it, lot by lot (DE pp. 212, 422)."""

from __future__ import annotations

import secrets
from dataclasses import replace

from ..records import Character, VisLot, is_whole_number


def vis_words(lot: VisLot) -> str:
    """As "3 pawns of Ignem vis (golden acorns)". It never says what taints it:
    what it says may be read by someone who isn't to know."""
    pawns = "1 pawn" if lot.pawns == 1 else f"{lot.pawns} pawns"
    held_in = f" ({lot.words})" if lot.words else ""
    return f"{pawns} of {lot.art.capitalize()} vis{held_in}"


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
