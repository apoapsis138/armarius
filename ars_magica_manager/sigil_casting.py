"""How each sigil in the hall is cast on a case, seat by seat.

Each seat goes down one chain, the first link with an answer deciding it:

1. the side the storyguide fixed for the seat by hand (the Hall's bulk
   fixes);
2. for a sigil held by proxy, its owner's direction for the case: For or
   Against, or (in the Rhine) with the owner's gild. A direction the
   storyguide marked betrayed is cast the other way, a high crime (HoH: TL
   p. 48). A case with no direction is the holder's choice (a free proxy):
   the chain goes on with the holder as the magus casting it;
3. the magus's standing leaning: for or against a covenant, whenever it
   is a party;
4. their bloc's stance on the case (blocs.py), unless the bloc takes its
   own stance and the storyguide set their covenant's leaning by hand;
5. their covenant's leaning (meeting.leaning_why: the app's reading of its
   attitude to the parties, not a rule);
6. undecided.

The debate's victor then sways the undecided seats (and from a
Triumphant Victory some of the other side's) seat by seat in the order of
the roll. A seat fixed by hand, directed, or abstaining is never swayed.
A named magus who casts their own sigil against the side their bloc asks
is a rebel (Guardians of the Forests p. 27: a gild member who votes
against it is shunned); a held sigil is its holder's doing. Once the vote
is held, each seat stands as it was cast then.

Pattern: Chain of Responsibility, reduced to one function (`cast`): each
link is a few lines in order, so no handler classes are needed.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from . import blocs as bloc_rules
from .blocs import ABSTAIN, AGAINST, FOR, SIDES, UNDECIDED, other_side, party_side
from .models import Bloc, Case, Character, Meeting, Saga, Tribunal
from .tribunal_packages import Sigil
from .tribunal_proxies import AGAINST as DIRECT_AGAINST
from .tribunal_proxies import FOR as DIRECT_FOR
from .tribunal_proxies import GILD as DIRECT_GILD

#: The link of the chain that cast a seat (HELD: as recorded when the vote
#: was held).
HELD = "held"
FIXED = "fixed"
DIRECTED = "directed"
STANDING = "standing"
BLOC = "bloc"
COVENANT = "covenant"
NONE = "none"


@dataclass(frozen=True)
class Cast:
    """One seat's vote: its key (seat_key), its side (blocs.SIDES), why,
    and the link of the chain that cast it. `swayable` says whether the
    debate may move it. `bloc` names the bloc whose stance the seat is
    judged by and `asked` the side it asked ("" for none, or a free vote);
    `rebel` marks a named magus who voted against it. A held seat names
    its `owner_id` and `holder_id`; `free` marks one cast as the holder
    chose, `betrayed` one cast against the owner's direction."""

    key: str
    side: str
    why: str
    link: str
    swayable: bool = True
    bloc: str = ""
    asked: str = ""
    rebel: bool = False
    owner_id: str = ""
    holder_id: str = ""
    free: bool = False
    betrayed: bool = False
    swayed: bool = False


@dataclass(frozen=True)
class Room:
    """What every seat is cast from: the case, each voter's leaning (by
    covenant or envoy id) and why, the Tribunal's blocs, and the voters
    whose leaning the storyguide set by hand."""

    saga: Saga
    tribunal: Tribunal
    meeting: Meeting
    case: Case
    lean: dict[str, str]
    whys: dict[str, str]
    blocs: list[Bloc]
    by_hand: frozenset[str] = frozenset()


def seat_key(sigil: Sigil, index: int) -> str:
    """A seat's key in the meeting's fixes: its magus's id, or for an
    unnamed magus or a proxy without one its voter's id and its place
    among the voter's seats."""
    return sigil.magus_id or f"{sigil.voter}#{index}"


def _covenant_id(magus: Character | None, voter: str) -> str:
    return (magus.covenant_id or voter) if magus is not None else voter


def _judge(room: Room, magus: Character | None, voter: str) -> tuple[str, str, bool]:
    """The bloc `magus` (or a nameless seat of `voter`) votes with, the
    side it asks ("" for a free vote), and whether the storyguide chose
    that stance: ("", "", False) with none."""
    who = magus.id if magus is not None else ""
    bloc = bloc_rules.bloc_of(room.blocs, who, _covenant_id(magus, voter))
    if bloc is None:
        return "", "", False
    chosen = bloc_rules.stance(room.saga, room.tribunal, room.meeting, room.case, bloc)
    asked = bloc_rules.resolved(chosen, room.lean) or ""
    return bloc.name, asked, bloc_rules.chosen(room.meeting, room.case, bloc)


def _direction(room: Room, owner: Character, key: str, holder_id: str) -> Cast | None:
    """Link 2: the owner's direction for the case, if one decides it."""
    how = owner.hermetic.proxy_directions.get(room.case.id, "")
    bloc, asked, _chosen = _judge(room, owner, "")
    side: str | None = None
    why = ""
    if how == DIRECT_FOR:
        side, why = FOR, f"{owner.name} directed it For"
    elif how == DIRECT_AGAINST:
        side, why = AGAINST, f"{owner.name} directed it Against"
    elif how == DIRECT_GILD and asked and asked != UNDECIDED:
        side, why = asked, f"{owner.name} directed it with the {bloc}"
    if side is None:
        return None
    betrayed = room.case.id in room.meeting.get("betray", {}).get(owner.id, [])
    if betrayed and side in (FOR, AGAINST):
        side = other_side(side)
        why = f"{why}, but its holder betrays the direction"
    else:
        betrayed = False
    return Cast(
        key,
        side,
        why,
        DIRECTED,
        swayable=False,
        bloc=bloc,
        asked=asked,
        owner_id=owner.id,
        holder_id=holder_id,
        betrayed=betrayed,
    )


def _standing(room: Room, magus: Character) -> tuple[str, str] | None:
    """Link 3: the magus's standing leaning toward a party, if any."""
    for covenant_id, feeling in magus.hermetic.standing_leanings.items():
        covenant = room.saga.covenant(covenant_id or None)
        if covenant is None or feeling not in (FOR, AGAINST):
            continue
        party = party_side(covenant, room.case)
        if party is None:
            continue
        if feeling == FOR:
            return party, f"{magus.name} stands with {covenant.name}"
        return other_side(party), f"{magus.name} stands against {covenant.name}"
    return None


def cast(room: Room, sigil: Sigil, index: int) -> Cast:
    """How the seat `sigil` (the `index`th of its voter's) is cast before
    the debate: the first link of the chain with an answer. Once the vote
    is held, as it was cast then (the meeting's record, which every seat
    sees, while the betrayal marks stay with the storyguide)."""
    kept = room.meeting.get("votes", {}).get(room.case.id, {})
    if "for" in kept and "casts" not in kept:
        return _by_leaning(room, sigil, index)
    found = _cast(room, sigil, index)
    side = kept.get("casts", {}).get(found.key, "")
    if side not in SIDES:
        return found
    return replace(
        found,
        side=side,
        why="as cast when the vote was held",
        link=HELD,
        swayable=False,
        betrayed=found.betrayed and side == found.side,
        swayed=found.key in kept.get("swayed", []),
    )


def _by_leaning(room: Room, sigil: Sigil, index: int) -> Cast:
    """A seat of a vote held before each seat's cast was kept: as its
    covenant leaned, as every seat was cast then (the debate's sway
    follows, as it did)."""
    key = seat_key(sigil, index)
    leans = room.lean.get(sigil.voter, UNDECIDED)
    why = room.whys.get(sigil.voter, "")
    if leans != UNDECIDED:
        return Cast(key, leans, why, COVENANT)
    return Cast(key, UNDECIDED, why or "no settled view", NONE)


def _cast(room: Room, sigil: Sigil, index: int) -> Cast:
    key = seat_key(sigil, index)
    fixed = room.meeting.get("fixes", {}).get(room.case.id, {}).get(key, "")
    saga = room.saga
    owner = saga.character(sigil.magus_id or None)
    holder = saga.character(sigil.holder_id or None)
    acting = owner
    free = False
    if holder is not None:
        acting = holder
        if owner is not None:
            directed = _direction(room, owner, key, holder.id)
            if directed is not None:
                return directed if not fixed else _fixed(directed, fixed)
            # With gild and no gild side is the holder's choice, but still
            # directed: no free proxy for the owner to disown.
            free = not owner.hermetic.proxy_directions.get(room.case.id)
    bloc, asked, chosen = _judge(room, acting, sigil.voter)
    if asked and not chosen and sigil.voter in room.by_hand:
        # The storyguide's hand on the covenant beats the bloc's own lean.
        asked = ""
    held = {
        "owner_id": owner.id if owner is not None and holder is not None else "",
        "holder_id": holder.id if holder is not None else "",
        "free": free,
        "bloc": bloc,
        "asked": asked,
    }
    if fixed in SIDES:
        return Cast(
            key,
            fixed,
            "set by hand",
            FIXED,
            swayable=fixed == UNDECIDED,
            **held,
        )
    if acting is not None:
        standing = _standing(room, acting)
        if standing is not None:
            return Cast(key, standing[0], standing[1], STANDING, **held)
    if asked:
        return Cast(
            key,
            asked,
            f"the {bloc} asks it",
            BLOC,
            swayable=asked != ABSTAIN,
            **held,
        )
    leans = room.lean.get(sigil.voter, UNDECIDED)
    why = room.whys.get(sigil.voter, "")
    if leans != UNDECIDED:
        return Cast(key, leans, why, COVENANT, **held)
    return Cast(key, UNDECIDED, why or "no settled view", NONE, **held)


def _fixed(found: Cast, side: str) -> Cast:
    """A directed seat the storyguide fixed by hand all the same."""
    if side not in SIDES:
        return found
    return replace(
        found,
        side=side,
        why="set by hand",
        link=FIXED,
        swayable=side == UNDECIDED,
        betrayed=False,
    )


def may_be_betrayed(found: Cast) -> bool:
    """Whether the holder of a seat could cast it against its owner's
    direction: one the direction decides, For or Against (a seat fixed by
    hand is cast as fixed, and only For and Against turn the other way)."""
    return found.link == DIRECTED and found.side in (FOR, AGAINST)


def counts(casts: list[Cast], hostile: str) -> tuple[int, int]:
    """The swayable seats the debate may move: the undecided, and those on
    the `hostile` side."""
    neutral = sum(1 for c in casts if c.swayable and c.side == UNDECIDED)
    against = sum(1 for c in casts if c.swayable and c.side == hostile)
    return neutral, against


def sway(
    casts: list[Cast], side: str, from_neutral: int, from_hostile: int
) -> list[Cast]:
    """`casts` with the debate's victor, `side`, winning `from_neutral` of
    the undecided seats and `from_hostile` of the other side's, the first
    called first."""
    hostile = other_side(side)
    found = []
    for each in casts:
        if each.swayable and each.side == UNDECIDED and from_neutral > 0:
            from_neutral -= 1
            each = replace(each, side=side, swayed=True)
        elif each.swayable and each.side == hostile and from_hostile > 0:
            from_hostile -= 1
            each = replace(each, side=side, swayed=True)
        found.append(each)
    return found


def with_rebels(casts: list[Cast]) -> list[Cast]:
    """`casts` with each named magus who cast their own sigil against the
    side their bloc asked marked a rebel (a held sigil is its holder's
    doing, a betrayed one most of all)."""
    found = []
    for each in casts:
        named = "#" not in each.key  # seat_key: a nameless seat's has one
        rebel = (
            named
            and not each.holder_id
            and each.side in (FOR, AGAINST)
            and each.asked in (FOR, AGAINST)
            and each.side != each.asked
        )
        found.append(replace(each, rebel=rebel) if rebel != each.rebel else each)
    return found
