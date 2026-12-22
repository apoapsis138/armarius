"""Who may ask for each Command (ADR 0015, ADR 0048).

Pattern: a declarative permission table, a plain dict. The writer asks it
inside the Command's transaction, so a rule judges the saga the change would
land on. It fails closed: a Command with no row is refused to everyone, the
host's desktop included.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from ..records import Character
from ..seats import FIELDS, Viewer, seen
from ..store import SagaReads
from .casting import CastSpell
from .command import SagaCommand
from .edits import Put
from .season import AdvanceSeason, UndoSeason
from .switches import SwitchRule

#: Whether the viewer may ask for the Command, on the saga as it stands.
Rule = Callable[[Viewer, Any, SagaReads], bool]


def _a_storyguide(viewer: Viewer, _: SagaCommand, __: SagaReads) -> bool:
    return viewer.role == "storyguide"


def _may_put(viewer: Viewer, asked: Put, saga: SagaReads) -> bool:
    """A storyguide puts what they run, and only a record's own storyguide
    hands it on: one nobody runs can be taken, not given. A player puts
    the character they play, which stays theirs. A record they can't read is
    judged as if it weren't there, and `put_back` keeps it from being written
    over."""
    new, stored = asked.record, seen(viewer, saga, asked.record.id)
    if type(new) not in FIELDS:
        return False
    held = new if stored is None else stored.record
    if viewer.runs(held):
        mine = stored is not None and held.storyguide_id == viewer.id
        return mine or viewer.runs(new)
    return viewer.plays(held) and viewer.plays(new)


def _may_cast(viewer: Viewer, asked: CastSpell, saga: SagaReads) -> bool:
    """Whoever runs or plays the character, reading them not being enough."""
    stored = seen(viewer, saga, asked.character_id)
    if stored is None or not isinstance(stored.record, Character):
        return False
    return viewer.runs(stored.record) or viewer.plays(stored.record)


PERMISSIONS: Mapping[type[SagaCommand], Rule] = {
    Put: _may_put,
    AdvanceSeason: _a_storyguide,
    UndoSeason: _a_storyguide,
    SwitchRule: _a_storyguide,
    CastSpell: _may_cast,
}
