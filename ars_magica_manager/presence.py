"""Who has which record open, across the copies of a hosted app.

The storyguide's window, and the host for each Remote seat, keeps a small
file in the sagas folder (".presence/<session>.json") saying who is using
it, which saga and which record they have open, and when it last said so.
One that stops saying so (closed, or its seat gone) drops out after FRESH
seconds.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from . import players, storage
from .files import write_atomic
from .models import Player

#: How long a copy counts as still there after it last noted itself.
FRESH = 10.0


def _folder() -> Path:
    return storage.sagas_dir() / ".presence"


def label(player: Player | None) -> str:
    """How presence (and Host for Players' lists) name someone: a
    storyguide marked, so the troupe knows whose view is the whole saga;
    "" for the host's own window."""
    if player is None:
        return ""
    if player.role == players.STORYGUIDE:
        return f"{player.name} (storyguide)"
    return player.name


def note(
    session: str, saga_id: str, who: str, record: str | None, player: str = ""
) -> None:
    """Say that `who`, in this copy (`session`), has `record` of the saga
    open (None: no record, e.g. the saga's own node). A Remote seat gives
    its Player's id as `player` too ("" for the host's own window)."""
    entry = {
        "saga": saga_id,
        "who": who,
        "record": record,
        "player": player,
        "seen": time.time(),
    }
    try:
        write_atomic(_folder() / f"{session}.json", json.dumps(entry))
    except OSError:
        pass  # presence is a courtesy: never stop the app over it


def leave(session: str) -> None:
    """This copy is closing its saga."""
    (_folder() / f"{session}.json").unlink(missing_ok=True)


def _fresh(saga_id: str) -> Iterator[tuple[str, dict[str, Any]]]:
    """Each copy's note on the saga that is still fresh, by its session."""
    now = time.time()
    for path in _folder().glob("*.json"):
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
        except OSError, ValueError:
            continue
        if not isinstance(entry, dict):
            continue
        seen = entry.get("seen", 0)
        if not isinstance(seen, int | float) or now - seen > FRESH:
            continue
        if entry.get("saga") == saga_id:
            yield path.stem, entry


def others_on(session: str, saga_id: str, record: str | None) -> list[str]:
    """Who else, in another copy, has `record` of the saga open now."""
    if record is None:
        return []
    return sorted(
        {
            str(entry.get("who") or "The storyguide")
            for stem, entry in _fresh(saga_id)
            if stem != session and entry.get("record") == record
        }
    )


def players_here(saga_id: str) -> set[str]:
    """The Players, by id, whose Remote seat on the saga is connected now
    (it has said so within FRESH seconds)."""
    return {
        str(entry["player"]) for _stem, entry in _fresh(saga_id) if entry.get("player")
    }
