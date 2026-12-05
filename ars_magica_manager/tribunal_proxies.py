"""Who holds a magus's voting sigil by proxy and how it is to be cast, and
disowning a free proxy's vote (HoH: TL p. 48).

A magus may give their sigil to a magus who attends, to cast at their
residential Tribunal: a directed proxy follows the owner's directions
case by case, a free proxy votes with its holder, and a proxy may be both
(the directions name some cases, the rest are the holder's). Not following
the directions is a high crime; the owner of a free proxy may disown a
vote they don't agree with afterwards, which takes the legal
responsibility from them and insults the holder.

The one rule for setting a holder and directions is `why_not_direct`, the
one for disowning `why_not_disown`, asked by the host's own window and by
the host of a Remote seat's ask alike (remote/proxy_directing.py). A
record the asker can't read gets the same refusal as one that isn't there
(UNKNOWN); what they can see is wrong gets a plain reason.

Pattern: a plain predicate and a `why_not` function, as aegis_invites is;
a seat asks through the Remote Proxy at_table.Table.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import players, storage, viewing
from .models import CASE_OPEN, Character, Player, Saga, Tribunal, TribunalDiaryEntry

#: The directions a magus may give for a case: the holder casts the sigil
#: for it, against it, or (in the Rhine) with the owner's gild. A case
#: given none is the holder's choice.
FOR, AGAINST, GILD = "for", "against", "gild"
DIRECTIONS = (FOR, AGAINST, GILD)
#: Each direction as a form and a sheet say it ("" is a free proxy's).
DIRECTION_WORDS = {
    "": "Holder's choice",
    FOR: "For",
    AGAINST: "Against",
    GILD: "With gild",
}
#: The package whose magi may direct a vote cast with their gild.
GILD_PACKAGE = "rhine"

#: The refusal for a record that isn't there or that the asker can't read,
#: and for a magus they may not act as.
UNKNOWN = "There is no such magus, case or entry."
UNREAD = "The saga can't be read just now."
UNSAVED = "The proxy couldn't be saved."
#: The longest list of directions a seat may send, in characters.
DIRECTIONS_MAX = 2000


@dataclass(frozen=True)
class ProxyCall:
    """Who holds `magus_id`'s sigil ("" for no one: they cast it
    themselves, or a Tremere's parens holds it) and the directions for
    it, each a case id with FOR, AGAINST or GILD, in order."""

    magus_id: str
    holder_id: str = ""
    directions: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class DisownCall:
    """`magus_id` disowns the vote their free proxy cast, as the vote's
    minutes entry `entry_id` records it."""

    magus_id: str
    entry_id: str


def directions_text(directions: tuple[tuple[str, str], ...]) -> str:
    """The directions as a message carries them: "case:for,case2:gild"."""
    return ",".join(f"{case}:{how}" for case, how in directions)


def read_directions(text: str) -> tuple[tuple[str, str], ...] | None:
    """The directions a message carries (directions_text), or None for
    text not of that shape."""
    if not text:
        return ()
    found: list[tuple[str, str]] = []
    for part in text.split(","):
        case, sep, how = part.partition(":")
        if not sep or not case or not how:
            return None
        found.append((case, how))
    return tuple(found)


def _plays(viewer: viewing.Viewer, character: Character) -> bool:
    return viewer.player is not None and players.plays(
        character.background, viewer.player
    )


def _readable(saga: Saga, viewer: viewing.Viewer, record: object) -> bool:
    return record is not None and viewing.readable(viewer, record, saga)


def may_act_as(saga: Saga, viewer: viewing.Viewer, magus: Character) -> bool:
    """Whether `viewer` may set `magus`'s proxy, or disown its vote: a
    magus they may read, and play or may change."""
    return _readable(saga, viewer, magus) and (
        _plays(viewer, magus) or players.may_change_as(saga, viewer, magus)
    )


def residence(saga: Saga, magus: Character) -> Tribunal | None:
    """The magus's residential Tribunal, the one place their sigil may be
    cast by proxy (HoH: TL p. 48): their covenant's."""
    covenant = saga.covenant(magus.covenant_id or None)
    if covenant is None:
        return None
    return saga.tribunal(covenant.tribunal_id or None)


def why_not_direct(saga: Saga, viewer: viewing.Viewer, call: ProxyCall) -> str | None:
    """Why `viewer` may not make `call`, or None."""
    magus = saga.character(call.magus_id or None)
    if magus is None or magus.type != "magus" or not may_act_as(saga, viewer, magus):
        return UNKNOWN
    if call.holder_id:
        holder = saga.character(call.holder_id)
        if holder is None or not _readable(saga, viewer, holder):
            return UNKNOWN
        if holder is magus:
            return f"{magus.name} casts their own sigil: name another to hold it."
        if holder.type != "magus":
            return f"{holder.name} is not a magus: only a magus may hold a sigil."
        if holder.wounds.dead:
            return f"{holder.name} is dead."
    if not call.directions:
        return None
    tribunal = residence(saga, magus)
    if tribunal is None or not _readable(saga, viewer, tribunal):
        return UNKNOWN
    docket = {c.id for c in tribunal.cases if c.status == CASE_OPEN}
    if len(call.directions) > len(docket):
        return "There are more directions than cases on the docket."
    seen: set[str] = set()
    for case_id, how in call.directions:
        if case_id not in docket:
            return UNKNOWN
        if case_id in seen:
            return "Each case takes one direction."
        seen.add(case_id)
        if how not in DIRECTIONS:
            return f"{how[:20]!r} is not a direction: For, Against or With gild."
        if how == GILD and not package_has_gilds(tribunal):
            return "Only a magus of the Rhine votes with a gild."
    return None


def carry_out_direct(saga: Saga, call: ProxyCall) -> None:
    """Make `call` (checked already): the holder, and the directions in
    place of any before."""
    magus = saga.character(call.magus_id)
    if magus is None:
        return
    magus.hermetic.sigil_holder = call.holder_id
    magus.hermetic.proxy_directions = dict(call.directions)


def _entry(saga: Saga, entry_id: str) -> tuple[Tribunal, TribunalDiaryEntry] | None:
    for tribunal in saga.tribunals:
        for entry in tribunal.diary:
            if entry.id == entry_id:
                return tribunal, entry
    return None


def why_not_disown(saga: Saga, viewer: viewing.Viewer, call: DisownCall) -> str | None:
    """Why `viewer` may not make `call`, or None: only a vote the entry
    records as cast by a free proxy of a magus they play may be disowned,
    and only once."""
    magus = saga.character(call.magus_id or None)
    found = _entry(saga, call.entry_id) if call.entry_id else None
    if (
        magus is None
        or found is None
        or not may_act_as(saga, viewer, magus)
        or not _readable(saga, viewer, found[0])
        or magus.id not in found[1].free_proxies
    ):
        return UNKNOWN
    if magus.id in found[1].disowned:
        return f"{magus.name} has disowned that vote already."
    return None


def carry_out_disown(saga: Saga, call: DisownCall) -> None:
    """Make `call` (checked already): the minutes say so."""
    magus = saga.character(call.magus_id)
    found = _entry(saga, call.entry_id)
    if magus is None or found is None:
        return
    entry = found[1]
    entry.disowned.append(magus.id)
    holder = saga.character(entry.free_proxies.get(magus.id) or None)
    by = holder.name if holder is not None else "their proxy"
    entry.details = (
        f"{entry.details} {magus.name} disowns the vote {by} cast with their sigil."
    ).strip()


def disownable(
    saga: Saga, viewer: viewing.Viewer, entry: TribunalDiaryEntry
) -> list[Character]:
    """The magi `viewer` may disown `entry`'s vote for: free proxies it
    records of magi they may act as, not disowned yet."""
    found = []
    for owner_id in entry.free_proxies:
        magus = saga.character(owner_id)
        if (
            magus is not None
            and owner_id not in entry.disowned
            and may_act_as(saga, viewer, magus)
        ):
            found.append(magus)
    return found


Call = ProxyCall | DisownCall


def why_not(saga: Saga, viewer: viewing.Viewer, call: Call) -> str | None:
    if isinstance(call, ProxyCall):
        return why_not_direct(saga, viewer, call)
    return why_not_disown(saga, viewer, call)


def carry_out(saga: Saga, call: Call) -> None:
    if isinstance(call, ProxyCall):
        carry_out_direct(saga, call)
    else:
        carry_out_disown(saga, call)


def at_host(saga_id: str, player_id: str, call: Call) -> Saga | str:
    """Player `player_id`'s `call`, made at the host: its saga read afresh,
    checked as that Player sees it, changed and saved in their name. The
    saga as saved, or why not (UNKNOWN for a Player who isn't there)."""
    try:
        saga = storage.load_saga(saga_id)
    except OSError, ValueError:
        return UNREAD
    player = players.player_by_id(saga, player_id)
    if player is None:
        return UNKNOWN
    if why := why_not(saga, viewing.viewer_for(player), call):
        return why
    carry_out(saga, call)
    try:
        # Checked above (why_not): saved in the Player's name with no
        # further guard, as a seat's change is.
        storage.save_saga(saga, storage.Saver(player.name))
    except OSError, ValueError:
        return UNSAVED
    return saga


def at_window(saga: Saga, player: Player, call: Call) -> str | None:
    """`call` from the host's own window, by `player`: made at the host
    (`at_host`) and shown in the window's own saga. None, or why not."""
    saved = at_host(saga.id, player.id, call)
    if isinstance(saved, str):
        return saved
    if isinstance(call, ProxyCall):
        ours, theirs = saga.character(call.magus_id), saved.character(call.magus_id)
        if ours is not None and theirs is not None:
            ours.hermetic.sigil_holder = theirs.hermetic.sigil_holder
            ours.hermetic.proxy_directions = dict(theirs.hermetic.proxy_directions)
        return None
    found, kept = _entry(saga, call.entry_id), _entry(saved, call.entry_id)
    if found is not None and kept is not None:
        found[1].details = kept[1].details
        found[1].disowned = list(kept[1].disowned)
    return None


def package_has_gilds(tribunal: Tribunal | None) -> bool:
    """Whether a magus of `tribunal` may direct a vote with their gild."""
    return tribunal is not None and tribunal.package == GILD_PACKAGE
