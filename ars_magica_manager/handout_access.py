"""Who may read, change and Share a Handout (ADR 0038): one rule, asked by
the host's own window, by seat_view (what a seat is sent), by the host's
check of a seat's change (players.guard_changes) and by its fold of a
storyguide's whole-saga save (saga_delta).

A Handout's owner is the storyguide ("") or a Player. Its owner changes
it, Shares it (gives each other Player Reads or Edits) and deletes it; a
Player given Edits changes it too; whoever is given Reads or Edits reads
it, and so does every storyguide. No one else is told it exists.

Pattern: Protection Proxy, reduced to a few plain functions every reader
and writer goes through."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any, Final, cast

from . import handouts, references, shapes, viewing
from .models import STATIONERY, Handout, Saga
from .models.saga import GRANTS

#: Why a grant that is neither Reads nor Edits is refused.
NOT_A_GRANT = "A Handout gives a Player Reads or Edits."
#: What a Handout's owner gives a Player: to read it, or to read and change it.
READS: Final = "reads"
EDITS: Final = "edits"
#: The most Handouts one Player may own.
MOST_OWNED = 100


#: Why a Player past their most may not write another.
TOO_MANY = f"A Player keeps at most {MOST_OWNED} Handouts."


def new_owner(viewer: viewing.Viewer) -> str:
    """Whose a Handout `viewer` writes is: a Player's own, else the
    storyguide's (""), a Storyguide-role Player's too (ADR 0015)."""
    player = viewer.player
    return player.id if player and player.role != viewing.STORYGUIDE else ""


def why_not_more(saga: Saga, owner: str) -> str | None:
    """Why `owner` may not have one more Handout, or None: a Player keeps
    at most MOST_OWNED; the storyguide, any number."""
    owned = sum(1 for h in saga.handouts if h.owner == owner) if owner else 0
    return TOO_MANY if owned >= MOST_OWNED else None


def why_not_write(saga: Saga, viewer: viewing.Viewer) -> str | None:
    """Why `viewer` may not write a new Handout, or None: it is theirs
    (new_owner), so one at the table's Player view writes none, and a
    Player has fewer than their most."""
    owner = new_owner(viewer)
    if not owns(viewer, Handout(id="", owner=owner)):
        return "A Handout is written by a Player or the storyguide."
    return why_not_more(saga, owner)


def owns(viewer: viewing.Viewer, handout: Handout) -> bool:
    """Whether `handout` is `viewer`'s: the storyguide's for any storyguide,
    a Player's for that Player."""
    if not handout.owner:
        return viewer.is_storyguide
    return viewer.player is not None and viewer.player.id == handout.owner


def _grant(viewer: viewing.Viewer, handout: Handout) -> str:
    return handout.grants.get(viewer.player.id, "") if viewer.player else ""


def may_read(viewer: viewing.Viewer, handout: Handout) -> bool:
    """Whether `viewer` reads `handout`: any storyguide, its owner, or a
    Player given Reads or Edits."""
    return (
        viewer.is_storyguide or owns(viewer, handout) or bool(_grant(viewer, handout))
    )


def may_edit(viewer: viewing.Viewer, handout: Handout) -> bool:
    """Whether `viewer` changes `handout`: its owner, or a Player given Edits."""
    return owns(viewer, handout) or _grant(viewer, handout) == EDITS


def may_share(viewer: viewing.Viewer, handout: Handout) -> bool:
    """Whether `viewer` changes who reads `handout`, or deletes it: its owner."""
    return owns(viewer, handout)


def why_not_change(
    viewer: viewing.Viewer, before: Handout | None, after: Handout | None
) -> str | None:
    """Why `viewer` may not turn `before` into `after` (None: written new,
    or deleted), or None: a new one must be their own, only its owner
    deletes it or changes its grants, only its owner or an editor changes
    the rest, and no one hands it to another owner."""
    if before is None:
        if after is None or not owns(viewer, after):
            return "A new Handout is its writer's own."
        return None
    if after is None:
        return (
            None if may_share(viewer, before) else "Only its owner deletes a Handout."
        )
    if after.owner != before.owner:
        return "A Handout's owner can't be changed."
    if after.grants != before.grants and not may_share(viewer, before):
        return "Only its owner Shares a Handout."
    if after != before and not may_edit(viewer, before):
        return "Only its owner, or a Player given Edits, changes a Handout."
    return None


def shared_since(grants: Mapping[str, str], was: Mapping[str, str]) -> set[str]:
    """The Players whose grant a Share changed from `was` to `grants`: given
    Reads or Edits anew, or the other one. Their grant is then the Share's,
    not a Show's (shows.take_back leaves it)."""
    return {p for p, grant in grants.items() if was.get(p) != grant}


def handout_from(data: object) -> Handout | None:
    """A Handout from plain data another computer sent, its shape checked
    before it is built (shapes.check_raw); None for data that isn't one."""
    try:
        shapes.check_raw(data, Handout, strict=True)
    except ValueError:
        return None
    return Handout.from_dict(cast(dict[str, Any], data))


def exported(handouts: list[Handout]) -> list[Handout]:
    """What an export or pack carries of `handouts`: the storyguide's own
    written ones, each a copy with no grants or Shows, since it carries no
    Player; none made by a Show of a record or picture, which lives only
    in its saga (ADR 0038)."""
    return [
        replace(h, grants={}, shows=[])
        for h in handouts
        if not h.owner and not h.source
    ]


def readable(viewer: viewing.Viewer, saga: Saga) -> list[Handout]:
    """The Handouts of `saga` that `viewer` reads, in order."""
    return [h for h in saga.handouts if may_read(viewer, h)]


def shown(viewer: viewing.Viewer, saga: Saga) -> set[str]:
    """The records (by references.key) a Show made a Handout of that
    `viewer` reads: each is in their seat's saga, for the Handout to be
    drawn from, though they may not read the record itself."""
    return {h.source for h in readable(viewer, saga) if h.source and not h.owner}


def in_view(
    viewer: viewing.Viewer, record: object, saga: Saga, shown_keys: set[str]
) -> bool:
    """Whether `record` is in `viewer`'s seat's saga: one they read, or one
    of `shown_keys` (`shown`). A seat that names any other is answered as
    if it weren't there."""
    if viewing.readable(viewer, record, saga):
        return True
    found = references.ref(record)
    return found is not None and references.key(found) in shown_keys


def why_not_sent(
    saga: Saga, viewer: viewing.Viewer, before: Handout | None, sent: object
) -> str | None:
    """Why `viewer` may not turn `saga`'s own `before` (None: written new)
    into `sent`, plain data another computer sent (None: deleted), or None:
    it must be a Handout the app reads, a change handout_access allows, and
    one the app can keep (why_not_handout). `before` is always the host's,
    never what the other computer says it was."""
    after = handout_from(sent) if sent is not None else None
    if sent is not None and after is None:
        return UNREADABLE
    # A stray grant is refused here; the Handout as built has dropped it.
    if after is not None:
        sent_grants = cast(dict[str, Any], sent).get("grants")
        if isinstance(sent_grants, dict) and len(sent_grants) != len(after.grants):
            return NOT_A_GRANT
    why = why_not_change(viewer, before, after)
    if why is None and after is not None:
        owner = before.owner if before is not None else after.owner
        why = why_not_handout(saga, after, owner=owner, kept=before)
    return why


#: Why plain data from another computer isn't taken as a Handout.
UNREADABLE = "That isn't a Handout this app can read."


def why_not_handout(
    saga: Saga, handout: Handout, *, owner: str, kept: Handout | None = None
) -> str | None:
    """Why `handout`, as another computer sent it, can't be kept, or None:
    it must be `owner`'s, made of what it was and with the Shows it had
    (shows.py writes those), its grants each Reads or Edits for another Player
    of the saga, its Stationery one of the app's, its text as any Handout's
    (handouts.why_not), its pictures ones the saga already has, and what it
    is about one of the saga's characters. What it `kept` from the saga's
    own record stands, though a Player, character or picture it names has
    since gone."""
    if handout.owner != owner:
        return "A Handout's owner can't be changed."
    # What it was made of and the Shows that gave Reads on it are the
    # host's alone to write (shows.py).
    if handout.source != (kept.source if kept is not None else ""):
        return "What a Handout was shown of can't be changed."
    if handout.shows != (kept.shows if kept is not None else []):
        return "A Handout's Shows are made at the table."
    players = {p.id for p in saga.players}
    held = kept.grants if kept is not None else {}
    for player_id, grant in handout.grants.items():
        if held.get(player_id) == grant:
            continue
        if player_id not in players:
            return "A Handout is Shared only with a Player of the saga."
        if player_id == owner:
            return "A Handout's owner isn't given Reads or Edits: it is theirs."
        if grant not in GRANTS:
            return NOT_A_GRANT
    if handout.stationery not in STATIONERY:
        return "That isn't a Stationery the app has."
    if len(handout.links) > handouts.MOST_LINKS:
        return f"A Handout links at most {handouts.MOST_LINKS} records."
    about_kept = kept is not None and handout.about == kept.about
    if handout.about and not about_kept and saga.character(handout.about) is None:
        return "A Handout is about a character of the saga."
    # A picture's holder, when it names one, is a map or character with that
    # file, or the one it was kept with. Each file may come without one too:
    # an older seat's Handout names none.
    known = {ref for _, _, ref in handouts.picture_choices(saga)}
    known |= {handouts.picture_ref(p) for p in (kept.pictures if kept else [])}
    known |= {handouts.file_ref(ref) for ref in known}
    if any(handouts.picture_ref(p) not in known for p in handout.pictures):
        return "A Handout's pictures are ones the saga already has."
    return handouts.why_not(handout.title, handout.text, len(handout.pictures))
