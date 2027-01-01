"""What a question asked in blocks was answered with, and the block that adding
one more starts from (`forms.Question.blocks`)."""

from __future__ import annotations

from itertools import count

from .forms import Answer, Block, Ticked


def blocks_of(given: Answer | None, most: int) -> list[Ticked] | None:
    """The blocks answered, each once by a number of its own, `most` at most;
    None while nothing is answered. What is answered may be anything."""
    if not isinstance(given, tuple):
        return None
    found = {
        each.value: each
        for each in given
        if each.value.isascii() and each.value.isdecimal() and len(each.value) < 7
    }
    return [*found.values()][:most]


def new_block(blocks: tuple[Block, ...], *, after: int = 0) -> Ticked:
    """One more block, all of it at what it starts from. The numbers up to
    `after` stand for what there is already, and a new one never has them."""
    taken = {each.value for each in blocks}
    return Ticked(
        value=next(str(at) for at in count(after + 1) if str(at) not in taken)
    )
