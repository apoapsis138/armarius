"""Which copy a character holds meets which requirement, each meeting one only.

Pattern: none. It is a bipartite matching by augmenting paths, in functions.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from itertools import chain, combinations, islice
from typing import Final

from ..catalog import (
    Catalog,
    Choice,
    EntryRef,
    Grants,
    Held,
    OpenSlot,
    PickOne,
    RequiredFlaw,
    VirtueOrFlaw,
)
from ..records import TakenEntry

type _Copy = tuple[VirtueOrFlaw, TakenEntry]
#: One copy that is wanted: of which requirement, and which of its Minor ones,
#: or 0 for the one that meets it alone.
type _Want = tuple[int, int]

#: How many ways to meet Major slots by Minor ones are tried: every one for up to
#: ten such slots, and a limit on what a Content pack with more can cost.
_MOST_TRIES: Final = 1024


@dataclass(frozen=True, slots=True, kw_only=True)
class Met:
    """The copies that meet what is required."""

    #: What is required outright, or as a Flaw, and nothing meets.
    missing: tuple[EntryRef, ...]
    #: By each choice's key, what answers it.
    answers: Mapping[str, list[TakenEntry]]


def fits_slot(
    choice: OpenSlot | RequiredFlaw, entry: VirtueOrFlaw, held: Held | None = None
) -> bool:
    """Whether `entry` is of the sort that may answer `choice`: as it is `held`,
    or in one of the ways it may be taken."""
    if isinstance(choice, RequiredFlaw):
        return (entry.kind, entry.size) == ("flaw", choice.size)
    return entry.fits_slot(choice, held)


def share_out(
    catalog: Catalog,
    required: Grants,
    marked: Mapping[str, list[TakenEntry]],
    free: Sequence[_Copy],
) -> Met:
    """What meets each thing `required`, so that as many as can be are met.
    `marked` has the copies kept for a choice, by its key, and `free` the rest.
    A Flaw is met by itself before a substitute, and a Major slot by a Major one
    unless its Minor ones leave that for another."""
    answers = {choice.key: [*marked.get(choice.key, ())] for choice in required.choices}
    needs: list[EntryRef | Choice] = [*required.entries]
    needs += [each for each in required.choices if _wants_more(each, answers, catalog)]
    slots = {
        index: need
        for index, need in enumerate(needs)
        if isinstance(need, OpenSlot) and need.or_minors
    }

    lacks = {i: slot.or_minors - len(answers[slot.key]) for i, slot in slots.items()}

    def match(split: Collection[int]) -> dict[_Want, int]:
        """The copy each want has, with those slots met by Minor ones."""
        groups = [[(index, 0)] for index in range(len(needs)) if index not in split]
        for index in sorted(split):
            groups.append([(index, part) for part in range(1, lacks[index] + 1)])
        found: dict[_Want, int] = {}
        for direct in (True, False):
            fits = {
                want: [
                    at
                    for at, copy in enumerate(free)
                    if _meets(catalog, needs[want[0]], copy, want[1] > 0, direct=direct)
                ]
                for group in groups
                for want in group
            }
            for group in groups:
                trial = dict(found)
                if all(want in trial or _find_one(want, fits, trial) for want in group):
                    found = trial
        return found

    begun = {index for index, slot in slots.items() if answers[slot.key]}
    may_split = [
        index
        for index in slots.keys() - begun
        if sum(_meets(catalog, slots[index], c, True, direct=True) for c in free)
        >= lacks[index]
    ]
    tries = chain.from_iterable(
        combinations(sorted(may_split), many) for many in range(len(may_split) + 1)
    )
    found: dict[_Want, int] = {}
    for more in islice(tries, _MOST_TRIES):
        now = match(begun | {*more})
        if len({i for i, _ in now}) > len({i for i, _ in found}):
            found = now
        if len({i for i, _ in found}) == len(needs):
            break

    used = set(found.values())
    unused = [copy for at, copy in enumerate(free) if at not in used]
    for (index, _), at in sorted(found.items()):
        if not isinstance(need := needs[index], EntryRef):
            answers[need.key].append(free[at][1])
    met = {index for index, _ in found}
    # The Minor ones of a slot that has too few are still shown as chosen.
    for slot in (slots[index] for index in sorted(slots.keys() - met)):
        for copy in [c for c in unused if _meets(catalog, slot, c, True, direct=True)]:
            answers[slot.key].append(copy[1])
            unused.remove(copy)
    missing = [need for i, need in enumerate(required.entries) if i not in met]
    missing += [flaw.entry for flaw in required.flaws if not answers[flaw.key]]
    return Met(missing=tuple(missing), answers=answers)


def _wants_more(
    choice: Choice, answers: Mapping[str, list[TakenEntry]], catalog: Catalog
) -> bool:
    """Whether what is kept for `choice` leaves it to be met: none is, or fewer
    Minor ones that fit it than take a Major one's place."""
    kept = [(catalog.get(taken.id), taken) for taken in answers[choice.key]]
    return not kept or (
        isinstance(choice, OpenSlot)
        and len(kept) < choice.or_minors
        and all(
            isinstance(entry, VirtueOrFlaw)
            and _meets(catalog, choice, (entry, taken), True, direct=True)
            for entry, taken in kept
        )
    )


def _meets(
    catalog: Catalog, need: EntryRef | Choice, copy: _Copy, part: bool, *, direct: bool
) -> bool:
    """Whether `copy` alone meets `need`, or as one of its Minor ones if `part`.
    While `direct`, a substitute doesn't."""
    entry, taken = copy
    match need:
        case EntryRef():
            return catalog.are_alike(taken, need)
        case PickOne():
            return any(catalog.are_alike(taken, option) for option in need.options)
        case RequiredFlaw():
            return catalog.are_alike(taken, need.entry) or (
                need.substitute and not direct and fits_slot(need, entry, taken)
            )
        case OpenSlot():
            size = "minor" if part else need.size
            return entry.size == size and fits_slot(need, entry, taken)


def _find_one(
    want: _Want, fits: Mapping[_Want, list[int]], found: dict[_Want, int]
) -> bool:
    """Whether a copy for `want` can be added to `found`, which it then is,
    others moving to another that fits them where that is what frees one."""
    has = {at: each for each, at in found.items()}
    reached: dict[int, _Want] = {}
    line = deque([want])
    while line:
        asking = line.popleft()
        for at in fits[asking]:
            if at in reached:
                continue
            reached[at] = asking
            if at in has:
                line.append(has[at])
                continue
            following: int | None = at
            while following is not None:
                taker = reached[following]
                before = found.get(taker)
                found[taker] = following
                following = before
            return True
    return False
