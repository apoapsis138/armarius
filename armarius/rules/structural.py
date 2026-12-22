"""The escape hatch: the few effects a `Modifier` can't say (ADR 0002).

Pattern: Strategy, as a plain dict of functions. A catalog entry names its
handler as data, so nothing here knows an entry's id, and a second entry with
the same rule needs no code. `tests/test_catalog_gate.py` caps the dict.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from ..catalog import HandlerName
from .breakdown import Line
from .context import RuleContext
from .modifiers import held_virtues_and_flaws

#: What the handler adds, given the lines of the Arts that apply.
Handler = Callable[[Sequence[Line]], int]


def _lowest_art_again(arts: Sequence[Line]) -> int:
    """A Magical Focus adds the lowest applicable Art score twice (DE p. 94):
    this is the second time."""
    return min(line.amount for line in arts)


HANDLERS: Mapping[HandlerName, Handler] = {"lowest_art_again": _lowest_art_again}


def structural_line(
    context: RuleContext, name: HandlerName, arts: Sequence[Line]
) -> tuple[Line, ...]:
    """The handler's line, once however many entries name it: a character has
    one Magical Focus, major or minor (DE p. 94)."""
    held, _ = held_virtues_and_flaws(context)
    for entry, label in held:
        if entry.handler == name:
            return (
                Line(
                    source_id=entry.id,
                    label=label,
                    amount=HANDLERS[name](arts),
                    citation=entry.citation,
                ),
            )
    return ()
