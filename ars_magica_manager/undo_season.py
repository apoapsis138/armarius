"""Undo Last Season: the saga put back as it was before the last advance.

Every Advance Season, and every downtime run, backs the saga up first
(storage.backup_saga) and keeps a copy just after it ends
(storage.remember_after): a pair. Undo is offered when the newest pair's
after-copy has the saga's date, so the saga hasn't been moved since by
Set Date; it puts back the backup, whole (the date, Wealth, Diaries and
every result), one advance at a time, as far as the pairs go (up to
storage.BACKUPS_KEPT). A downtime run is one pair, so it undoes as one.

What anyone changed since the advance is lost too: the question lists the
records changed since (the after-copy against the saga now), by name. The
saga as it stood is kept first (storage.undone_path), so a mistaken undo
loses nothing.

Pattern: Memento. A backup is the saga's state before the advance, kept
outside it and restored whole; the after-copy is a second memento, read
only to say what changed since.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any, Protocol

from . import storage, viewing
from .commands import Command, Confirm, Refuse
from .markup import escape
from .models import Saga
from .saga_delta import saga_delta

TITLE = "Undo Last Season"
#: How many changed records the question names before "and N more".
NAMED = 12


@dataclass(frozen=True)
class Undo:
    """An advance that can be undone: which pair (`age`), the season it
    goes back to, the season it is now, and the records changed since."""

    age: int
    back_to: str
    now: str
    lost: tuple[str, ...]


@dataclass(frozen=True)
class Undone:
    """What an undo ended with, for the desktop: the season the saga is
    back to (its dial turns back), and the line saying so. `remote`: done
    by the host, so the window reads the saga again to see it."""

    back_to: str
    message: str
    remote: bool = False
    finish: Callable[[], None] | None = None


class HostUndo(Protocol):
    """A storyguide's Remote seat, whose host keeps the backups
    (remote/season_undo.py, through seat_session.SeatSession)."""

    def undo_offer(self) -> Undo | None: ...

    def undo_season(self, now: str) -> str: ...


#: Set while a storyguide's window has a Joined game open: Undo then asks
#: its host (as picture_files.use_host does for pictures).
_host: HostUndo | None = None


def use_host(host: HostUndo | None) -> None:
    global _host
    _host = host


def _read(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    return data if isinstance(data, dict) else None


def _date(data: dict[str, Any]) -> str:
    return f"{data.get('current_season')} {data.get('current_year')}"


def offer(saga: Saga) -> Undo | None:
    """The newest advance that can be undone, or None: its backup and
    after-copy are both kept, and the after-copy is at the saga's date (an
    advance cancelled part-way left a backup with no after-copy, which is
    passed over)."""
    now = asdict(saga)
    for age in range(storage.BACKUPS_KEPT):
        after = _read(storage.after_path(saga.id, age))
        if after is None:
            continue
        before = _read(storage.backup_path(saga.id, age))
        if before is None or _date(after) != _date(now):
            return None
        try:
            # As opening it would leave it, so what opening mends isn't a change.
            after = storage.as_opened(after)
        except ValueError:
            return None
        return Undo(age, _date(before), _date(now), _changed_since(after, now))
    return None


def _changed_since(after: dict[str, Any], now: dict[str, Any]) -> tuple[str, ...]:
    """The records changed since the after-copy, by name; the saga's own
    settings as one."""
    was, is_ = saga_delta(after, now)
    names: list[str] = []
    for place in [*was, *(p for p in is_ if p not in was)]:
        key, _, rest = place.partition("[")
        if not rest:
            if (
                key not in storage.BOOKKEEPING
                and "the saga's own settings" not in names
            ):
                names.append("the saga's own settings")
            continue
        record = is_.get(place) or was.get(place) or {}
        name = str(record.get("name") or record.get("id") or key)
        if name not in names:
            names.append(name)
    return tuple(names)


def another_ran(saga: Saga, found: Undo, me: str) -> bool:
    """Whether a storyguide other than `me` runs a record of `saga`, or ran
    one in the backup or after-copy of `found`: the undo puts back the one
    and names records from the other (ADR 0015). Unreadable counts as
    theirs."""
    if viewing.another_runs_any(me, saga):
        return True
    for path in (
        storage.backup_path(saga.id, found.age),
        storage.after_path(saga.id, found.age),
    ):
        data = _read(path)
        try:
            kept = storage.opened_from_data(data)[0] if data else None
        except ValueError:
            kept = None
        if kept is None or viewing.another_runs_any(me, kept):
            return True
    return False


def undo(saga: Saga, found: Undo, *, defer_backup_rotation: bool = False) -> Undone:
    """Put `saga` back to the backup of `found`, in place (the caller saves
    it): the saga as it stood is kept first, and the pairs back to that one
    are used up, the older ones moving up. ValueError if the backup can't
    be read."""
    data = _read(storage.backup_path(saga.id, found.age))
    if data is None:
        raise ValueError("The backup can't be read.")
    restored, resets = storage.opened_from_data(data)
    storage.undone_path(saga.id).parent.mkdir(parents=True, exist_ok=True)
    storage.undone_path(saga.id).write_text(
        json.dumps(asdict(saga), indent=2), encoding="utf-8"
    )
    for field in fields(Saga):
        if field.name not in storage.BOOKKEEPING:
            setattr(saga, field.name, getattr(restored, field.name))

    def finish() -> None:
        _use_up(saga.id, found.age)

    if not defer_backup_rotation:
        finish()
    return Undone(
        found.back_to,
        "\n".join(
            [
                f"Undone: the saga is back to {found.back_to}, as it was before "
                f"{found.now} was reached.",
                *(str(reset) for reset in resets),
            ]
        ),
        finish=finish if defer_backup_rotation else None,
    )


def _use_up(saga_id: str, age: int) -> None:
    """Drop the pairs up to `age`; the older ones move up to take their
    place."""
    for path_of in (storage.backup_path, storage.after_path):
        for gone in range(age + 1):
            path_of(saga_id, gone).unlink(missing_ok=True)
        for older in range(age + 1, storage.BACKUPS_KEPT):
            path = path_of(saga_id, older)
            if path.exists():
                path.replace(path_of(saga_id, older - age - 1))


def question(found: Undo) -> str:
    """What Undo asks first (markup)."""
    lost = ""
    if found.lost:
        shown = ", ".join(escape(n) for n in found.lost[:NAMED])
        more = len(found.lost) - NAMED
        lost = (
            f"\n\nChanges made since {escape(found.now)} are lost too: {shown}"
            + (f", and {more} more" if more > 0 else "")
            + "."
        )
    return (
        f"Put the whole saga back to {escape(found.back_to)}, as it was before "
        f"it reached {escape(found.now)}? The date, Wealth, Diaries and every "
        f"result of the season go back.{lost}\n\n[dim]The saga as it is now is "
        "kept in sagas/backups in your data folder first.[/]"
    )


def undo_command(saga: Saga) -> Command:
    """Undo Last Season: asked first, then done (the saga changed in place;
    the desktop saves it and turns the season's dial back). In a Joined
    game it is asked of the host, which keeps the backups."""
    host = _host
    if host is not None:
        return _from_host(host)
    found = offer(saga)
    if found is None:
        return Refuse(TITLE, NOTHING)
    return Confirm(
        question(found),
        lambda: undo(saga, found, defer_backup_rotation=True),
        yes_label="Undo",
        title=TITLE,
    )


UNREACHABLE = "The host can't be reached: try again once it answers."
LEFT_TO_HOST = (
    "Undo Last Season is left to the host's computer while another "
    "storyguide runs some of the saga's stories."
)


class LeftToHost(Exception):
    """The host leaves the undo to its own computer (another_ran): a seat
    can't always tell, missing another's unknown records."""


NOTHING = (
    "There's no advance to undo: none is kept since the saga's date was last "
    "set, or the backups were cleared."
)


def _from_host(host: HostUndo) -> Command:
    try:
        found = host.undo_offer()
    except ConnectionError, TimeoutError:
        return Refuse(TITLE, UNREACHABLE)
    except LeftToHost:
        return Refuse(TITLE, LEFT_TO_HOST)
    if found is None:
        return Refuse(TITLE, NOTHING)

    def apply() -> Undone | Refuse:
        try:
            said = host.undo_season(found.now)
        except ConnectionError, TimeoutError:
            return Refuse(TITLE, UNREACHABLE)
        except LeftToHost:
            return Refuse(TITLE, LEFT_TO_HOST)
        if not said:
            return Refuse(TITLE, "The saga moved on meanwhile: nothing was undone.")
        return Undone(found.back_to, said, remote=True)

    return Confirm(
        question(found).replace(
            "kept in sagas/backups in your data folder", "kept on the host's computer"
        ),
        apply,
        yes_label="Undo",
        title=TITLE,
    )
