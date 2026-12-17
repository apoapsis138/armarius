"""A change a Remote seat sends: one record, merged back onto the full saga
(ADR 0010).

A seat holds its Seat view (seat_view.py), so the record a Player edits
lacks what is hidden from them. A change carries the record twice, as it
was in the Seat view and as the Player left it. `apply_change`:

1. merges the Player's edit onto the host's record as that Player sees it
   now (three-way, merge.py: where both changed the same place, the
   Player's later save wins and the place is reported);
2. puts back what is hidden from the Player, from the host's full record:
   the record's Secrets (only the storyguide writes them), its links and
   Diary lines about records the Player doesn't know of, a research
   target kept hidden, a magus's proxy (its own message sets it) and
   a Tremere's hold on their sigil (only the host records it);
3. checks the whole saga before and after with players.guard_changes, the
   one rule for what a Player may change, and refuses anything else;
4. refuses a character change after which a magus already in the saga
   casts more voting sigils than before (rules/sigils.py).

Season plans and lab projects have no id: they are named by their
character and season, or their character and spell.

Pattern: Command (one change, one record) through the Protection Proxy
players.guard_changes, on the hosted saga's three-way merge.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any, cast

from . import chronicle, handout_access, players, storage, viewing, world
from . import entered_dice as entering
from .merge import merge
from .models import (
    IN_HEARTBEAST,
    INNER_HEARTBEAST,
    CovenantDiaryEntry,
    Handout,
    Link,
    Player,
    Saga,
    known_fields,
)
from .rules import bjornaer as bj
from .rules import sigils
from .seat_view import knows_character, looking_as, seat_view

#: The saga lists a Player may change a record of (players.guard_changes
#: says which records of them): their own records' lists and the shared
#: ones, from players.py, so a list a player may change is never left out
#: of what a seat sends.
CHANGEABLE = players.OWN_RECORDS | {"books", "spells", "enchanted_devices"}

Record = dict[str, Any]


class ChangeRefused(Exception):
    """The Player may not make this change (or it names nothing).
    `field`: for a change of the wrong shape, which field and why
    ("characters[mag1].background: expected a record"), for the host's log."""

    def __init__(self, why: str, *, field: str = "") -> None:
        super().__init__(why)
        self.field = field


@dataclass(frozen=True)
class Applied:
    """A change made: the saga as it now is, and where the Player's edit
    overlapped one made meanwhile (their later save kept)."""

    saga: Saga
    overlaps: list[str]


def record_key(kind: str, record: Record) -> str:
    """How a change names a record: its id, or for a season plan or lab
    project, its character and season (or spell)."""
    if kind == "season_plans":
        return (
            f"{record.get('character_id')}|{record.get('year')}|{record.get('season')}"
        )
    if kind == "lab_projects":
        return f"{record.get('character_id')}|{record.get('spell_id')}"
    return str(record.get("id", ""))


def _find(records: list[Record], kind: str, key: str) -> int | None:
    return next((i for i, r in enumerate(records) if record_key(kind, r) == key), None)


def apply_change(
    saga: Saga,
    player: Player,
    kind: str,
    key: str,
    before: Record | None,
    after: Record | None,
) -> Applied:
    """`saga` with the Player's change to one record made: `before` the
    record as their Seat view had it (None: they added it), `after` as they
    left it (None: they deleted it). Raises ChangeRefused when they may not,
    or the change names no record."""
    if kind not in CHANGEABLE or (before is None and after is None):
        raise ChangeRefused(f"Nothing to change in {kind!r}.")
    for given in (before, after):
        if given is not None and record_key(kind, given) != key:
            raise ChangeRefused("The change names another record.")
    reader = viewing.viewer_for(Player(id=player.id, name=player.name, role="player"))
    full = asdict(saga)
    seen = asdict(seat_view(saga, reader))
    host_full = _at(full[kind], kind, key)
    host_seen = _at(seen[kind], kind, key)
    if host_full is not None and host_seen is None:
        raise ChangeRefused("The record is not one the Player may read.")
    overlaps: list[str] = []
    if after is None:
        result = None
    else:
        visible, overlaps = (
            merge(before, after, host_seen) if host_seen else (after, [])
        )
        if host_full is None:
            result = _new_record(kind, visible)
        elif kind == "handouts":
            assert host_seen is not None  # refused above otherwise
            result = _handout_with_hidden(visible, host_full, host_seen)
        else:
            result = _with_hidden(kind, visible, host_full, saga, reader)
    if kind == "handouts":
        _check_handout(saga, player, host_full, result)
        if result is not None and host_full is not None:
            result = _shared_since(result, host_full)
    changed = dict(full)
    changed[kind] = _replaced(full[kind], kind, key, result)
    kept, refused = players.guard_changes(player, full, changed)
    if refused:
        raise ChangeRefused(f"Not the Player's to change: {', '.join(refused)}.")
    try:
        # The Player's record, from another computer: its shape is checked
        # before and after building (shapes.py), strictly, as this app's
        # own version wrote it.
        changed_saga = storage.saga_from_data(kept, strict=True)
    except (KeyError, ValueError) as unreadable:
        raise ChangeRefused(
            "The change isn't a record this app can read.", field=str(unreadable)[:200]
        ) from unreadable
    if kind == "characters" and _casts_more(saga, changed_saga):
        raise ChangeRefused("Not the Player's to change: who casts a voting sigil.")
    if kind == "characters" and _inner_unrolled(saga, changed_saga, key):
        raise ChangeRefused(
            "Not the Player's to change: the inner heartbeast is taken by the "
            "host's roll."
        )
    return Applied(changed_saga, [f"{kind}.{o}" for o in overlaps])


def _latest_take_inner_roll(saga: Saga, key: str) -> chronicle.FormRollBody | None:
    session = chronicle.under_way(saga)
    if session is None:
        return None
    book = chronicle.Chronicle(chronicle.path_of(saga, session), [])
    book.refresh()
    rolls = [
        e
        for e in book.entries
        if e.kind == chronicle.FORM_ROLL and e.body.get("character_id") == key
    ]
    if not rolls:
        return None
    latest = rolls[-1]
    body = cast(chronicle.FormRollBody, latest.body)
    if (
        body.get("cancelled")
        or latest.number in chronicle.voided(book)
        or not body["form"].startswith(f"{bj.TAKE_INNER}:")
    ):
        return None
    return body


def _inner_unrolled(saga: Saga, changed: Saga, key: str) -> bool:
    before, after = saga.character(key), changed.character(key)
    if after is None or after.shape != INNER_HEARTBEAST:
        return False
    if before is None or before.shape == INNER_HEARTBEAST:
        return before is None
    if before.shape != IN_HEARTBEAST:
        return True
    latest = _latest_take_inner_roll(saga, key)
    if latest is None:
        return True
    try:
        rolled = bj.inner_roll(before, entering.EnteringDice(latest["faces"]), saga)
    except entering.NeedDie:
        return True
    return not rolled.succeeded


def _casts_more(saga: Saga, changed: Saga) -> bool:
    """Whether a magus already in the saga casts more voting sigils after
    the change. Who casts a sigil follows from a magus's House, parens and
    sigils held as well as their hold on their own (DE p. 16): only the
    host moves one, by a certamen won, a death, or a proxy's own message."""
    before, after = sigils.sigils_cast(saga), sigils.sigils_cast(changed)
    return any(after[c.id] > before[c.id] for c in saga.characters)


def _at(records: list[Record], kind: str, key: str) -> Record | None:
    index = _find(records, kind, key)
    return records[index] if index is not None else None


def _replaced(
    records: list[Record], kind: str, key: str, result: Record | None
) -> list[Record]:
    index = _find(records, kind, key)
    kept = list(records)
    if index is None:
        if result is not None:
            kept.append(result)
    elif result is None:
        del kept[index]
    else:
        kept[index] = result
    return kept


def _with_hidden(
    kind: str, visible: Record, host_full: Record, saga: Saga, reader: viewing.Viewer
) -> Record:
    """`visible` (the record as the Player may see it, with their change)
    with what is hidden from them put back from the host's full record."""
    record = dict(visible)
    if "secrets" in host_full:
        # Only the storyguide writes Secrets: the host's stand.
        record["secrets"] = host_full["secrets"]
    with looking_as(reader, saga):
        if "links" in host_full:
            hidden = [
                link
                for link in host_full["links"]
                if not _link_readable(saga, link, reader)
            ]
            record["links"] = [*record.get("links", []), *hidden]
        if kind == "covenants":
            hidden_lines = [
                line
                for line in host_full.get("diary", [])
                if not _diary_line_readable(saga, line, reader)
            ]
            record["diary"] = [*record.get("diary", []), *hidden_lines]
            # Participants first: a hidden giver comes back only while they
            # still took part.
            record["aegis_participant_ids"] = _participants_with_hidden(
                record,
                host_full.get("aegis_participant_ids", []),
                lambda found: knows_character(saga, reader, found),
            )
            record["aegis_invited"] = _invited_with_hidden(
                record,
                host_full.get("aegis_invited", []),
                lambda found: knows_character(saga, reader, found),
            )
    if kind == "characters":
        targets = {
            b.get("name"): b.get("target")
            for b in host_full.get("breakthroughs", [])
            if b.get("hidden_target") and not b.get("reached")
        }
        record["breakthroughs"] = [
            {**b, "target": targets[b.get("name")]}
            if b.get("name") in targets
            and b.get("hidden_target")
            and not b.get("reached")
            else b
            for b in record.get("breakthroughs", [])
        ]
        record["hermetic"] = _hermetic_with_host(record, host_full)
    return record


#: A magus's proxy fields a seat changes only by its own message
#: (remote/proxy_directing.py, checked there), or not at all: a standing
#: leaning is the storyguide's.
_PROXY_FIELDS = ("sigil_holder", "proxy_directions", "standing_leanings")

#: A Tremere's hold on their own sigil, which a seat never changes on a
#: magus already made: it comes back only from a certamen won or a parens dead
#: (DE p. 16), and a challenge once spent stays spent (HoH: TL p. 123).
_SIGIL_FIELDS = ("holds_own_sigil", "sigil_challenged")


def _hermetic_with_host(record: Record, host_full: Record) -> object:
    """The record's Hermetic background with the host's proxy and sigil
    fields (those `host_full` has)."""
    hermetic, host = record.get("hermetic"), host_full.get("hermetic")
    # Anything else is refused by the shape check after the merge.
    if not isinstance(hermetic, dict) or not isinstance(host, dict):
        return hermetic
    kept = cast(dict[str, Any], host)
    return {
        **cast(dict[str, Any], hermetic),
        **{k: kept[k] for k in (*_PROXY_FIELDS, *_SIGIL_FIELDS) if k in kept},
    }


#: A new magus's proxy fields, whatever a seat sends: a holder is named and
#: directions given only by their own message, after the magus is made. Its
#: hold on its own sigil is left as the Creation Worksheet set it: a new
#: magus is a new vote whatever it holds.
_NO_PROXY: Record = {
    "hermetic": {"sigil_holder": "", "proxy_directions": {}, "standing_leanings": {}}
}


def _new_record(kind: str, record: Record) -> Record:
    """A record a seat adds, as the host keeps it: a magus's with no proxy
    or standing leaning."""
    if kind != "characters" or "hermetic" not in record:
        return record
    return {**record, "hermetic": _hermetic_with_host(record, _NO_PROXY)}


#: A Handout's fields seat_view blanks where they name a record the reader
#: doesn't know of, each with the name kept beside it.
_HANDOUT_NAMED = (
    ("found_by_id", "found_by"),
    ("place_id", "place_name"),
    ("story_id",),
    ("about",),
)


def _handout_with_hidden(
    visible: Record, host_full: Record, host_seen: Record
) -> Record:
    """A Handout as the Player left it, with what their seat never held put
    back: its source and Shows, the grants of others, the links to records
    they don't know of,
    and a finder, place, Story or character blanked from them that they
    left as it was."""
    record = dict(visible)
    # What it was shown of, and its Shows, are the host's alone (shows.py):
    # the host's stand, as a record's Secrets do.
    record["source"] = host_full.get("source", "")
    record["shows"] = host_full.get("shows", [])
    grants = visible.get("grants")
    if isinstance(grants, dict):
        others = {
            k: v
            for k, v in (host_full.get("grants") or {}).items()
            if k not in (host_seen.get("grants") or {})
        }
        record["grants"] = {**others, **grants}
    links = visible.get("links")
    if isinstance(links, list):
        seen = host_seen.get("links") or []
        hidden = [k for k in host_full.get("links") or [] if k not in seen]
        record["links"] = [*links, *(k for k in hidden if k not in links)]
    for fields in _HANDOUT_NAMED:
        blanked = any(host_seen.get(f) != host_full.get(f) for f in fields)
        if blanked and all(visible.get(f) == host_seen.get(f) for f in fields):
            record |= {f: host_full.get(f) for f in fields}
    return record


def _shared_since(result: Record, host_full: Record) -> Record:
    """A Handout as Shared from a seat: each Player whose grant the Share
    changed is no longer one its Shows gave Reads (as handout_sharing.share
    does at the host)."""
    claimed = handout_access.shared_since(
        result.get("grants") or {}, host_full.get("grants") or {}
    )
    shows = [
        {**s, "granted": [p for p in s.get("granted", []) if p not in claimed]}
        for s in result.get("shows") or []
    ]
    return {**result, "shows": shows}


def _check_handout(
    saga: Saga, player: Player, host_full: Record | None, result: Record | None
) -> None:
    """Refuse a Handout change `player` may not make (handout_access, asked
    of whoever they sit as, so a Storyguide-role Player too), one that
    isn't a Handout the app keeps, or a new one past their most."""
    viewer = viewing.viewer_for(player)
    # The host's own record is the saga's; the Player's, from another
    # computer, has its shape checked before it is built.
    before = Handout.from_dict(host_full) if host_full is not None else None
    why = handout_access.why_not_sent(saga, viewer, before, result)
    if why == handout_access.UNREADABLE:
        raise ChangeRefused(why, field="handouts")
    if why is None and before is None and result is not None:
        why = handout_access.why_not_more(saga, player.id)
    if why is not None:
        raise ChangeRefused(why)


def _participants_with_hidden(
    covenant: Record, host: list[str], knows: Callable[[str], bool]
) -> list[str]:
    """A covenant's Aegis participants as the Player left them, with those
    they don't know of put back. An Aegis they ended gets none back."""
    visible: list[str] = covenant.get("aegis_participant_ids") or []
    if not covenant.get("aegis_of_the_hearth"):
        return visible
    return [*visible, *(p for p in host if not knows(p) and p not in visible)]


def _invited_with_hidden(
    covenant: Record, host: list[Record], knows: Callable[[str], bool]
) -> list[Record]:
    """A covenant's Aegis invitations as the Player left them, with those
    of someone they don't know of put back, and each giver seat_view
    blanked from them who still takes part, as Edit Aegis keeps them
    (hermetic_works.apply_aegis). An Aegis they ended gets none back."""
    visible: list[Record] = covenant.get("aegis_invited", [])
    if not covenant.get("aegis_of_the_hearth"):
        return visible
    took_part = set(covenant.get("aegis_participant_ids") or [])
    givers = {
        i.get("character_id"): i.get("giver_id")
        for i in host
        if i.get("giver_id") in took_part and not knows(i["giver_id"])
    }
    kept = [
        {**i, "giver_id": givers[i.get("character_id")]}
        if not i.get("giver_id") and i.get("character_id") in givers
        else i
        for i in visible
    ]
    return [*kept, *(i for i in host if not knows(i.get("character_id", "")))]


def _link_readable(saga: Saga, link: Record, reader: viewing.Viewer) -> bool:
    """As seat_view asks it: a link to a record gone, or one the reader
    may read."""
    target = world.link_target(saga, Link(**known_fields(Link, link)))
    return target is None or viewing.may_read(reader, target)


def _diary_line_readable(saga: Saga, line: Record, reader: viewing.Viewer) -> bool:
    entry = CovenantDiaryEntry(**known_fields(CovenantDiaryEntry, line))
    return viewing.diary_readable(saga, entry, reader)
