"""Sharing a Handout (ADR 0038): its owner gives each other Player Reads,
Edits or nothing, and during a Session the Players newly given it are told
in the Chronicle ("handout shared"), by name.

`share` is a window's own (the Share form). In the host's copy it tells
the Chronicle itself; a seat's Share reaches the host as a change to the
Handout (seat_changes.py, saga_delta.py), and the host tells the
Chronicle of it with `told_of_changes`, so both write the same line.

Pattern: Command (one Share) behind handout_access's Protection Proxy.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

from . import chronicle, handout_access, viewing
from .handout_access import NOT_A_GRANT
from .models import Handout, Saga
from .models.common import is_one_of
from .models.saga import GRANTS, Grant


class ShareRefused(Exception):
    """The Share isn't one its sharer may make (handout_access)."""


def _granted(grants: Mapping[str, str]) -> dict[str, Grant] | None:
    """`grants` as Reads or Edits by Player id; None if one is neither."""
    found: dict[str, Grant] = {}
    for player_id, grant in grants.items():
        if not is_one_of(grant, GRANTS):
            return None
        found[player_id] = grant
    return found


def share(
    saga: Saga, handout: Handout, grants: Mapping[str, str], *, viewer: viewing.Viewer
) -> None:
    """Share `saga`'s `handout` as `viewer` (who sits at this copy), as
    `grants` gives (Player id: Reads or Edits); in the host's copy, the
    Chronicle is told during a Session. Raises ShareRefused when `viewer`
    doesn't own it or the grants aren't ones it may have, changing nothing."""
    why = why_not_share(saga, handout, grants, viewer=viewer)
    granted = _granted(grants)
    if why is not None or granted is None:
        raise ShareRefused(why or NOT_A_GRANT)
    before = replace(handout, grants=dict(handout.grants))
    handout.grants = granted
    claimed = handout_access.shared_since(handout.grants, before.grants)
    for shown in handout.shows:
        shown.granted = [p for p in shown.granted if p not in claimed]
    if viewer.hosts:
        by = viewer.player.id if viewer.player is not None else viewing.HOST
        told(saga, before, handout, by=by)


def why_not_share(
    saga: Saga, handout: Handout, grants: Mapping[str, str], *, viewer: viewing.Viewer
) -> str | None:
    """Why `viewer` may not Share `handout` as `grants` gives, or None
    (handout_access: only its owner, and each grant Reads or Edits for
    another Player of the saga)."""
    granted = _granted(grants)
    if granted is None:
        return NOT_A_GRANT
    after = replace(handout, grants=granted)
    why = handout_access.why_not_change(viewer, handout, after)
    return why or handout_access.why_not_handout(
        saga, after, owner=handout.owner, kept=handout
    )


def told_of_changes(was: Saga, now: Saga, *, by: str) -> None:
    """Tell the Chronicle of each Handout of `now` Shared with someone it
    wasn't Shared with in `was` (a seat's change, as the host saved it)."""
    before = {h.id: h for h in was.handouts}
    for handout in now.handouts:
        told(now, before.get(handout.id), handout, by=by)


def told(saga: Saga, before: Handout | None, after: Handout, *, by: str) -> None:
    """Tell the Chronicle of the Session under way, if any, that `after`
    (once `before`; None: new) is Shared with Players who didn't read it
    before: a line for them, the sharer and the storyguide. Nothing when no
    one new reads it."""
    session = chronicle.under_way(saga)
    was = before.grants if before is not None else {}
    newly = [p for p in after.grants if p not in was]
    if session is None or not newly:
        return
    names = {p.id: p.name for p in saga.players}
    body = {
        "handout": after.id,
        "title": after.title,
        "by_name": names.get(after.owner, "") if after.owner else "",
        "to": newly,
        "to_names": [names.get(p, "") for p in newly],
    }
    sharer = (by,) if by in names else ()
    audience = chronicle.chosen(*newly, *sharer)
    chronicle.read(saga, session).add(chronicle.HANDOUT_SHARED, by, audience, body)
