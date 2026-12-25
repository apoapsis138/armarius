"""The escape hatch: the few effects a `Modifier` can't say (ADR 0002).

Pattern: Strategy, as a plain dict of functions. A catalog entry names its
handler as data, so nothing here knows an entry's id, and a second entry with
the same rule needs no code. `tests/test_catalog_gate.py` holds the dict to a
list of approved names.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from ..catalog import HandlerName
from .breakdown import Breakdown, Line, entry_line
from .context import RuleContext
from .modifiers import held_entries
from .options import is_on

Handler = Callable[[Sequence[Breakdown]], int]


def _lowest_art_again(arts: Sequence[Breakdown]) -> int:
    """A Magical Focus adds the lowest applicable Art score twice (DE p. 94):
    this is the second time."""
    return min(art.total for art in arts)


HANDLERS: Mapping[HandlerName, Handler] = {"lowest_art_again": _lowest_art_again}


def magical_focus(context: RuleContext, arts: Sequence[Breakdown]) -> tuple[Line, ...]:
    """What a Magical Focus adds to a spell within it, while the saga has the
    rule on: once however many are held, since a character has one, major or
    minor (DE p. 94)."""
    if not is_on(context.saga, "magical_focus"):
        return ()
    held, _ = held_entries(context)
    for entry, taken in held:
        if entry.handler == "lowest_art_again":
            label = context.catalog.label(taken)
            return (entry_line(entry, label, HANDLERS[entry.handler](arts)),)
    return ()
