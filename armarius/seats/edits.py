"""Laying a viewer's edit over the saga's own record, so what they couldn't
see or may not change keeps the saga's value, and nothing they can't read is
told apart from nothing at all."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import MISSING, fields, replace

from ..records import Record
from ..store import InvalidRecord, SagaReads, Stored, id_taken
from .fields import FIELDS, can_read, reaches
from .seat_view import as_seen, shows_picture, subject_of
from .viewer import Viewer

#: The id of no record and the name of no Picture, so a link to it is refused
#: as any link to nothing is.
_NOTHING = ""


def seen(viewer: Viewer, saga: SagaReads, record_id: str) -> Stored[Record] | None:
    """The record with that id, if there is one `viewer` can read."""
    with saga.snapshot():
        stored = saga.look_up(record_id)
        if stored is None or not can_read(viewer, subject_of(saga, stored.record)):
            return None
    return stored


def link_to_keep(
    viewer: Viewer,
    saga: SagaReads,
    read: Collection[str],
    held: str | None,
    asked: str | None,
) -> str | None:
    """The link to keep. `viewer` was shown a link to a record they can't
    read as None, so None keeps it; one they ask for by its id becomes a
    link to nothing, so the store's answer is the same for both.
    InvalidRecord for None if the record can be read now and wasn't in
    `read`: they may have been shown None before it could be."""
    if asked is not None:
        return asked if seen(viewer, saga, asked) else _NOTHING
    if held is None or seen(viewer, saga, held) is None:
        return held
    if held not in read:
        raise InvalidRecord("What this links to has changed since it was read.")
    return None


def _picture(
    viewer: Viewer, saga: SagaReads, held: str | None, asked: str | None
) -> str | None:
    """The Picture to keep; one `viewer` isn't shown anywhere becomes the
    name of none."""
    if asked in (None, held) or shows_picture(saga, viewer, asked):
        return asked
    return _NOTHING


def _closed(name: str) -> InvalidRecord:
    return InvalidRecord(f"{name!r} can't be changed by editing the record.")


def put_back[R: Record](
    viewer: Viewer, saga: SagaReads, new: R, read: Collection[str]
) -> R:
    """`new` with every field `viewer` may not change as the saga has it, or
    at its default in a record the saga hasn't yet, but for what one may
    start with (`Field.starts`). `read` is the ids of the records the edit was
    based on. InvalidRecord if a record `viewer` can't read has the id of
    `new`, if a field closed to them, or the fixed part of one, is altered from
    what they were shown of it, or
    if a new record's field with `starts` has any other value, its default
    included."""
    stored = seen(viewer, saga, new.id)
    if stored is None and saga.look_up(new.id):
        raise id_taken(type(new), new.id)
    held = stored.record if stored and type(stored.record) is type(new) else None
    standing = viewer.standing(held or new)
    table = FIELDS[type(new)].fields
    shown = held and as_seen(
        held, standing, lambda linked: seen(viewer, saga, linked) is not None
    )
    if held is None and standing != "storyguide":
        # First, as which other fields are closed may turn on these.
        for name, field in table.items():
            if field.starts and getattr(new, name) not in field.starts:
                raise _closed(name)
    kept: dict[str, object] = {}
    for each in fields(new):
        name = each.name
        field = table.get(name)
        closed = (
            field is not None
            and standing != "storyguide"
            and field.is_closed(held or new)
            and not (held is None and getattr(new, name) in field.starts)
        )
        if (
            field
            and not closed
            and reaches(standing, field.read)
            and reaches(standing, field.change)
        ):
            was, asked = getattr(held, name, None), getattr(new, name)
            if field.link:
                kept[name] = link_to_keep(viewer, saga, read, was, asked)
            elif field.picture:
                kept[name] = _picture(viewer, saga, was, asked)
            elif field.fixed and standing != "storyguide":
                before = each.default if held is None else was
                record = held or new
                if field.fixed_part(record, asked) != field.fixed_part(record, before):
                    raise _closed(name)
            continue
        if held is not None:
            kept[name] = getattr(held, name)
        elif each.default is not MISSING:
            kept[name] = each.default
        else:
            raise TypeError(f"{name!r} needs a default, or a rule letting them set it")
        told = kept[name] if shown is None else getattr(shown.record, name)
        if closed and getattr(new, name) != told:
            raise _closed(name)
    return replace(new, **kept)
