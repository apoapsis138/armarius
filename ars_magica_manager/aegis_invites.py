"""Who may invite someone into a covenant's Aegis of the Hearth or revoke
an invitation, and doing so (DE p. 371).

Only a participating magus gives a token or revokes one
(aegis.participating_magi). Whoever may change the covenant (the
storyguide, or a Player with covenant rights: players.may_change_as) acts as
any of them; a Player without covenant rights only as a participating
magus they play. The one rule is `why_not`, asked by the host's own window
and by the host of a Remote seat's ask alike (remote/aegis_inviting.py).
Each record a call names must be one the asker may read: one they can't
read gets the same refusal as one that isn't there (UNKNOWN), so a
refusal tells nothing hidden. What may have changed since the asker's copy
(no Aegis up, a magus no longer taking part, someone native already, an
invitation gone) gets a plain reason.

A Player without covenant rights never changes the covenant as a record
(players.guard_changes would take it back): the host carries out their
call on its own saga and saves it in their name (`at_host`), as it does a
seat's.

Pattern: a plain predicate and a `why_not` function, as
chronicle.why_not_dice is; a seat asks through the Remote Proxy
at_table.Table.aegis.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from . import aegis, players, storage, viewing
from .models import AegisInvitation, Character, Covenant, Player, Saga

#: What an AegisCall does: give a token, or revoke an invitation.
Kind = Literal["invite", "revoke"]
INVITE: Kind = "invite"
REVOKE: Kind = "revoke"
#: The refusal for a record that isn't there or that the asker can't read,
#: and for a magus they may not act as.
UNKNOWN = "There is no such covenant, magus or character."
UNREAD = "The saga can't be read just now."
UNSAVED = "The invitation couldn't be saved."


@dataclass(frozen=True)
class AegisCall:
    """An invitation into a covenant's Aegis or its revocation: `kind`
    INVITE or REVOKE, the covenant, the character invited, and the
    participating magus who gives the token or revokes it, each by id."""

    kind: Kind
    covenant_id: str
    invited_id: str
    magus_id: str


def magi_for(saga: Saga, covenant: Covenant, viewer: viewing.Viewer) -> list[Character]:
    """The participating magi `viewer` may act as for `covenant`'s Aegis:
    every one with the right to change the covenant, else those their
    Player plays."""
    magi = aegis.participating_magi(saga, covenant)
    if players.may_change_as(saga, viewer, covenant):
        return magi
    return [m for m in magi if _plays(viewer, m) and _readable(saga, viewer, m)]


def may_invite(saga: Saga, covenant: Covenant, viewer: viewing.Viewer) -> bool:
    """Whether `viewer` may invite into `covenant`'s Aegis and revoke from
    it: an Aegis is up and they may act as a participating magus of it."""
    return bool(covenant.aegis_of_the_hearth) and bool(magi_for(saga, covenant, viewer))


def _plays(viewer: viewing.Viewer, character: Character) -> bool:
    return viewer.player is not None and players.plays(
        character.background, viewer.player
    )


def _readable(saga: Saga, viewer: viewing.Viewer, record: object) -> bool:
    return record is not None and viewing.readable(viewer, record, saga)


def why_not(saga: Saga, viewer: viewing.Viewer, call: AegisCall) -> str | None:
    """Why `viewer` may not make `call`, or None."""
    covenant = saga.covenant(call.covenant_id)
    magus = saga.character(call.magus_id)
    invited = saga.character(call.invited_id)
    if (
        call.kind not in (INVITE, REVOKE)
        or covenant is None
        or magus is None
        or (invited is None and not _dangling(covenant, call))
        or not all(_readable(saga, viewer, r) for r in (covenant, magus))
        or (invited is not None and not _readable(saga, viewer, invited))
        or not (players.may_change_as(saga, viewer, covenant) or _plays(viewer, magus))
    ):
        return UNKNOWN
    if not covenant.aegis_of_the_hearth:
        return f"{covenant.name} has no Aegis of the Hearth up."
    if magus not in aegis.participating_magi(saga, covenant):
        return (
            f"{magus.name} is not a participating magus of its Aegis: one who "
            "took part in its casting, with The Gift opened to the Arts."
        )
    if invited is None:
        return None  # a REVOKE of someone gone (_dangling)
    if call.kind == INVITE and invited.id in aegis.natives(covenant):
        return f"{invited.name} is native to the Aegis already."
    if call.kind == REVOKE and not any(
        i.character_id == invited.id for i in covenant.aegis_invited
    ):
        return f"{invited.name} is not invited into the Aegis."
    return None


def _dangling(covenant: Covenant, call: AegisCall) -> bool:
    """Whether `call` revokes an invitation of someone no longer in the
    saga: the list still names them, so it may be cleared."""
    return call.kind == REVOKE and any(
        i.character_id == call.invited_id for i in covenant.aegis_invited
    )


def carry_out(saga: Saga, call: AegisCall) -> None:
    """Make `call` (checked already), with its Diary line."""
    covenant = saga.covenant(call.covenant_id)
    if covenant is None:
        return
    if call.kind == INVITE:
        invite(saga, covenant, call.invited_id, call.magus_id)
    else:
        revoke(saga, covenant, call.invited_id)


def _name(saga: Saga, character_id: str) -> str:
    character = saga.character(character_id)
    return character.name if character is not None else "(gone)"


def invite(saga: Saga, covenant: Covenant, invited_id: str, giver_id: str) -> None:
    """`giver_id` gives `invited_id` a token of `covenant`'s Aegis, making
    them a native; the Diary says so."""
    covenant.aegis_invited.append(AegisInvitation(invited_id, giver_id))
    aegis.write_diary(
        saga,
        covenant,
        f"{_name(saga, giver_id)} gave {_name(saga, invited_id)} a token of the "
        "Aegis of the Hearth.",
        invited_id,
        giver_id,
    )


def revoke(saga: Saga, covenant: Covenant, invited_id: str) -> None:
    """`invited_id` is native to `covenant`'s Aegis no more; the Diary
    says so."""
    name = _name(saga, invited_id)
    covenant.aegis_invited = [
        i for i in covenant.aegis_invited if i.character_id != invited_id
    ]
    aegis.write_diary(
        saga,
        covenant,
        f"{name}'s invitation into the Aegis of the Hearth was revoked.",
        invited_id,
    )


def at_host(saga_id: str, player_id: str, call: AegisCall) -> Saga | str:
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


def at_window(saga: Saga, player: Player, call: AegisCall) -> str | None:
    """`call` from the host's own window, where `player` sits without the
    right to change the covenant: made at the host (`at_host`) and shown in
    the window's own saga. None, or why not."""
    saved = at_host(saga.id, player.id, call)
    if isinstance(saved, str):
        return saved
    ours, theirs = saga.covenant(call.covenant_id), saved.covenant(call.covenant_id)
    if ours is not None and theirs is not None:
        ours.aegis_invited = list(theirs.aegis_invited)
        ours.diary = list(theirs.diary)
    return None
