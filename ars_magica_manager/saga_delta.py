"""A storyguide's change from a Remote seat: what changed in the whole saga,
folded into the host's (ADR 0014).

A storyguide's seat holds the whole saga, so its changes are not limited to
the records a player may change: any record, the saga's settings, and the
season itself when they advance it. A save sends only what changed since
the seat's last snapshot, as two maps of the same places, "before" (as the
snapshot had it) and "after" (as the storyguide left it). A place is a
top-level field of the saga ("current_year", "notify_npc_unplanned"), or one
record of a list of records, by id ("characters[mag1]"); a record missing
from "before" was added, one missing from "after" deleted.

The host folds it in with the three-way merge it uses for every hosted save
(merge.py, ADR 0005): the places the delta names are set to "before" and to
"after" over the host's own saga, and merged, so another's change made
meanwhile is kept unless it touched the same place. Two things stay the
host's: the saga's Players (who may join, and as what), and an advance made
from a date that is no longer the saga's (another storyguide advanced first).

Pattern: Command (one change to the whole saga), on the hosted saga's
three-way merge.
"""

from __future__ import annotations

import copy
import re
from dataclasses import asdict, dataclass, fields
from typing import Any

from . import chronicle, entered_dice, handout_access, storage, viewing
from .merge import merge
from .models import Saga
from .models.world import LinkKind

#: The saga's own fields only the host changes (ADR 0014), each with what
#: a change to it from elsewhere is told.
_HOST_ONLY_REFUSED = {
    "players": "Only the host changes the saga's Players.",
    "who_rolls": entered_dice.HOST_ONLY,
}
HOST_ONLY = frozenset(_HOST_ONLY_REFUSED)
#: The fields that say which season it is.
DATE = ("current_season", "current_year")
SEASON_POSITION = (*DATE, "season_day")

Delta = tuple[dict[str, Any], dict[str, Any]]

_RECORD = re.compile(r"^(\w+)\[(.+)\]$")
_FIELDS = frozenset(f.name for f in fields(Saga))


class DeltaRefused(Exception):
    """The change can't be taken: it names something only the host changes,
    or a place the saga hasn't, or it was made from a season the saga has
    since left (`advanced`: "who|Summer 1221", who saved it last and the
    date it is now)."""

    def __init__(self, why: str, *, advanced: str = "") -> None:
        super().__init__(why)
        self.advanced = advanced


def _records(value: Any) -> bool:
    """Whether `value` is a list of records, each with an id."""
    return isinstance(value, list) and all(
        isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"]
        for item in value
    )


def saga_delta(base: dict[str, Any], now: dict[str, Any]) -> Delta:
    """What changed from `base` to `now` (both `asdict` of a saga), as
    (before, after); both empty when nothing did."""
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    for key, is_ in now.items():
        was = base.get(key)
        if was == is_:
            continue
        if isinstance(was, list) and isinstance(is_, list) and _records(was + is_):
            old = {r["id"]: r for r in was}
            new = {r["id"]: r for r in is_}
            for record_id in [*old, *(i for i in new if i not in old)]:
                if old.get(record_id) == new.get(record_id):
                    continue
                place = f"{key}[{record_id}]"
                if record_id in old:
                    before[place] = old[record_id]
                if record_id in new:
                    after[place] = new[record_id]
        else:
            before[key], after[key] = was, is_
    if any(key in after for key in SEASON_POSITION):
        for key in SEASON_POSITION:
            default = 0 if key == "season_day" else None
            before[key], after[key] = base.get(key, default), now.get(key, default)
    return before, after


def _set(data: dict[str, Any], place: str, value: Any, present: bool) -> None:
    """Put `value` at `place` in `data` (a record removed when not `present`)."""
    found = _RECORD.match(place)
    if found is None:
        data[place] = value
        return
    key, record_id = found.groups()
    records = [r for r in data.get(key) or [] if r.get("id") != record_id]
    if present:
        at = next(
            (i for i, r in enumerate(data.get(key) or []) if r.get("id") == record_id),
            len(records),
        )
        records.insert(at, value)
    data[key] = records


def _key_of(place: str) -> str:
    found = _RECORD.match(place)
    return found.group(1) if found else place


@dataclass(frozen=True)
class Folded:
    """A storyguide's change made: the saga as it now is, where it overlapped
    a change made meanwhile (theirs kept), and whether it advanced the
    season (the host backs up first)."""

    saga: Saga
    overlaps: list[str]
    advanced: bool


#: The record lists with their own storyguide (viewing.ASSIGNABLE), and
#: those whose records are a character's (theirs is the character's).
_ASSIGNABLE = frozenset(
    {"characters", "covenants", "neighbours", "creatures", "tribunals"}
)
_CHARACTERS_OWN: dict[LinkKind, str] = {
    "laboratories": "owner_id",
    "familiars": "character_id",
}


def _owner(saga: Saga, place: str) -> str:
    """Who runs the record at `place` in `saga`, as viewing.storyguide_of
    says ("" for a field of the saga, or a record not there)."""
    found = _RECORD.match(place)
    if found is None:
        return ""
    key, record_id = found.groups()
    record = next((r for r in getattr(saga, key, []) if r.id == record_id), None)
    return viewing.storyguide_of(record, saga) if record is not None else ""


def _refuse_others(
    saga: Saga,
    me: str,
    places: list[str],
    before: dict[str, Any],
    after: dict[str, Any],
) -> None:
    """Refuse a change to another storyguide's record, or one that takes
    a record for anyone but `me` or hands on one not theirs (ADR 0015)."""
    live = viewing.storyguide_ids(saga)
    # A seat holds only the season lines it may read (seat_view); a change
    # to that list from it would drop the rest, which have no ids to keep.
    if "season_records" in places and not viewing.reads_every_season(
        saga, chronicle.viewer_of(saga, me)
    ):
        raise DeltaRefused("The seasons recorded hold another storyguide's lines.")
    for place in places:
        if not _RECORD.match(place):
            _refuse_character_lines(saga, me, place, before, after)
            continue
        if _key_of(place) == "handouts":
            _refuse_handout(saga, me, place, after)
            continue
        owner = _owner(saga, place)
        if owner and owner != me:
            raise DeltaRefused(f"{place} is another storyguide's.")
        key = _key_of(place)
        record = after.get(place)
        if key in _CHARACTERS_OWN and isinstance(record, dict) and place not in before:
            # A new laboratory or familiar: its character must be the
            # storyguide's to change.
            character = saga.character(str(record.get(_CHARACTERS_OWN[key]) or ""))
            if character is not None and viewing.storyguide_of(character, saga) not in (
                "",
                me,
            ):
                raise DeltaRefused(f"{place} belongs to another storyguide's story.")
        if key not in _ASSIGNABLE or not isinstance(record, dict):
            continue
        given = str(record.get("storyguide_id") or "")
        given = given if given in live else ""
        if given not in ("", me) and owner != me:
            raise DeltaRefused(f"Only {place}'s own storyguide hands it on.")


def _refuse_handout(saga: Saga, me: str, place: str, after: dict[str, Any]) -> None:
    """A Handout written, changed or deleted as handout_access allows the
    storyguide `me`: a Player's only with Edits, and never Shared, deleted
    or written in a Player's name (ADR 0038). What it was is the host's
    own record, never the `before` the seat sent."""
    found = _RECORD.match(place)
    handout_id = found.group(2) if found else ""
    host = next((h for h in saga.handouts if h.id == handout_id), None)
    if host is None and place not in after:
        return  # deleted here already: nothing to change
    viewer = chronicle.viewer_of(saga, me)
    why = handout_access.why_not_sent(saga, viewer, host, after.get(place))
    if why is not None:
        raise DeltaRefused(f"{place}: {why}")


def _refuse_character_lines(
    saga: Saga, me: str, place: str, before: dict[str, Any], after: dict[str, Any]
) -> None:
    """A list of the saga's without ids (season plans, lab projects): each
    line added, changed or taken out that is a character's must be a
    character the storyguide `me` may change."""
    was, now = before.get(place), after.get(place)
    if not isinstance(was, list) or not isinstance(now, list):
        return
    changed = [r for r in was if r not in now] + [r for r in now if r not in was]
    for line in changed:
        if not isinstance(line, dict) or "character_id" not in line:
            continue
        character = saga.character(str(line.get("character_id") or ""))
        if character is not None and viewing.storyguide_of(character, saga) not in (
            "",
            me,
        ):
            raise DeltaRefused(f"{place} names another storyguide's character.")


def _with_hidden_ties(
    saga: Saga, viewer: viewing.Viewer, after: dict[str, Any]
) -> dict[str, Any]:
    """`after` with each Secret's ties to stories `viewer` may not read
    put back from the host's record: their seat never held them
    (seat_view), so a change to the Secret's ties would drop them."""
    kept = dict(after)
    for place, record in after.items():
        found = _RECORD.match(place)
        if found is None or not isinstance(record, dict):
            continue
        key, record_id = found.groups()
        host = next(
            (r for r in getattr(saga, key, []) if getattr(r, "id", None) == record_id),
            None,
        )
        hidden = {
            s.id: [
                story_id
                for story_id in s.part_of
                if (story := saga.neighbour(story_id)) is not None
                and not viewing.readable(viewer, story, saga)
            ]
            for s in getattr(host, "secrets", [])
        }
        secrets = record.get("secrets")
        if not any(hidden.values()) or not isinstance(secrets, list):
            continue
        kept[place] = {
            **record,
            "secrets": [_tied_again(s, hidden) for s in secrets],
        }
    return kept


def _tied_again(secret: Any, hidden: dict[str, list[str]]) -> Any:
    """A Secret (as sent) with the hidden ties of the host's Secret of its
    id added to its own."""
    # Anything else is refused by the shape check after the merge.
    if not isinstance(secret, dict) or not isinstance(secret.get("id"), str):
        return secret
    ties, missing = secret.get("part_of"), hidden.get(secret["id"])
    if not missing or not isinstance(ties, list):
        return secret
    return {**secret, "part_of": [*ties, *(t for t in missing if t not in ties)]}


def fold(
    saga: Saga, before: dict[str, Any], after: dict[str, Any], *, by: str = ""
) -> Folded:
    """`saga` (the host's) with a storyguide's change folded in. Raises
    DeltaRefused for a change only the host may make, one to a record
    another storyguide runs (`by`: the id of the storyguide who made it),
    or one naming no place of the saga; ValueError, naming the field, for
    one it can't read."""
    theirs = asdict(saga)
    places = [*before, *(p for p in after if p not in before)]
    for place in places:
        key = _key_of(place)
        if key not in _FIELDS:
            raise DeltaRefused(f"The saga has no {key!r}.")
        if key in HOST_ONLY:
            raise DeltaRefused(_HOST_ONLY_REFUSED[key])
        if _RECORD.match(place) and not _records(theirs.get(key) or []):
            raise DeltaRefused(f"{key!r} is not a list of records.")
    if by:
        _refuse_others(saga, by, places, before, after)
        # On both sides, so only a tie the seat changed reads as changed.
        viewer = chronicle.viewer_of(saga, by)
        before = _with_hidden_ties(saga, viewer, before)
        after = _with_hidden_ties(saga, viewer, after)
    passing = (
        "season_day" in after and before.get("season_day", 0) != after["season_day"]
    )
    advancing = any(key in after and before.get(key) != after[key] for key in DATE)
    if advancing and any(before[key] != theirs[key] for key in DATE if key in before):
        now = f"{theirs['current_season']} {theirs['current_year']}"
        # Whoever saved the saga last (the advance, as a rule), by name.
        who = str(theirs.get("saved_by") or "Someone")
        raise DeltaRefused(
            f"{who} has already advanced the saga to {now}.",
            advanced=f"{who}|{now}",
        )
    if passing and not advancing and by and viewing.another_runs_any(by, saga):
        raise DeltaRefused(
            "Only the host can pass days while other storyguides run records."
        )
    if (passing or advancing) and any(
        before.get(key, 0 if key == "season_day" else theirs[key]) != theirs[key]
        for key in SEASON_POSITION
    ):
        raise DeltaRefused(
            "The season's days have changed. Reload the saga and try again."
        )
    base, ours = copy.deepcopy(theirs), copy.deepcopy(theirs)
    for place in places:
        _set(base, place, before.get(place), place in before)
        _set(ours, place, after.get(place), place in after)
    merged, overlaps = merge(base, ours, theirs)
    # The storyguide's saga, from another computer: its shape checked
    # before and after building, strictly (shapes.py).
    changed = storage.saga_from_data(merged, strict=True)
    return Folded(changed, overlaps, advancing)
