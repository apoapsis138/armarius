"""Laying a viewer's edit over the saga's own record, so what they couldn't
see or may not change keeps the saga's value."""

from __future__ import annotations

from dataclasses import MISSING, fields, replace
from typing import Any

from ..records import Record
from ..store import SagaReads
from .fields import FIELDS, can_read, reaches
from .viewer import Viewer

#: No record's id, so a link to it is refused as any link to nothing is.
_NOTHING = ""


def _link(
    viewer: Viewer, saga: SagaReads, held: str | None, asked: str | None
) -> str | None:
    """The link to keep. `viewer` was shown a link to a record they can't
    read as None, so None keeps it; one they ask for by its id becomes a
    link to nothing, so the store's answer is the same for both."""

    def hidden(record_id: str) -> bool:
        target = saga.look_up(record_id)
        return target is not None and not can_read(viewer, target.record)

    if asked is None:
        return held if held is not None and hidden(held) else None
    return _NOTHING if hidden(asked) else asked


def put_back[R: Record](viewer: Viewer, saga: SagaReads, new: R) -> R:
    """`new` with every field `viewer` may not change as the saga has it, or
    at its default in a record the saga hasn't yet."""
    stored = saga.look_up(new.id)
    held = stored.record if stored and type(stored.record) is type(new) else None
    standing = viewer.standing(held or new)
    kept: dict[str, Any] = {}
    for each in fields(new):
        name = each.name
        field = FIELDS[type(new)].fields.get(name)
        if field and reaches(standing, field.read) and reaches(standing, field.change):
            if field.link:
                was = getattr(held, name, None)
                kept[name] = _link(viewer, saga, was, getattr(new, name))
        elif held is not None:
            kept[name] = getattr(held, name)
        elif each.default is not MISSING:
            kept[name] = each.default
        else:
            raise TypeError(f"{name!r} needs a default, or a rule letting them set it")
    return replace(new, **kept)
