"""Which copy a character holds meets which requirement, each meeting one only.

Pattern: none. It is a bipartite matching by augmenting paths, in functions.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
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

#: The most Major slots that every way of meeting some by Minor ones is tried for.
#: With more, as only a Content pack has, they are added one at a time.
_MOST_TRIED: Final = 6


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
        """The copy each want has, with those slots met by Minor ones. A slot
        some are kept for already is met in no other way."""
        begun = {index for index, slot in slots.items() if answers[slot.key]}
        alone = [i for i in range(len(needs)) if i not in begun and i not in split]
        alone.sort(key=lambda index: not isinstance(needs[index], RequiredFlaw))
        groups = [[(i, part) for part in range(1, lacks[i] + 1)] for i in split]
        groups += [[(index, 0)] for index in alone]
        found: dict[_Want, int] = {}

        def fit(want: _Want, direct: bool) -> list[int]:
            need, part = needs[want[0]], want[1] > 0
            fitting = (
                _meets(catalog, need, copy, part, direct=direct) for copy in free
            )
            return [at for at, fits_it in enumerate(fitting) if fits_it]

        wants = [want for group in groups for want in group]
        # No substitutes, then only for what isn't met yet, and then for any.
        for loose in range(3):
            fits = {
                want: fit(want, loose < (2 if want in found else 1)) for want in wants
            }
            for group in groups:
                trial = dict(found)
                if all(want in trial or _find_one(want, fits, trial) for want in group):
                    found = trial
        return found

    def worth(split: Collection[int]) -> tuple[int, int, int]:
        """How many are met so, then how many Flaws by themselves, and then the
        fewest slots met by Minor ones."""
        found = match(split)
        themselves = sum(
            isinstance(need := needs[index], RequiredFlaw)
            and catalog.are_alike(free[at][1], need.entry)
            for (index, _), at in found.items()
        )
        return len({index for index, _ in found}), themselves, -len(split)

    may_split = [
        index
        for index, slot in slots.items()
        if sum(_meets(catalog, slot, c, True, direct=True) for c in free)
        >= lacks[index]
    ]
    split: tuple[int, ...] = ()
    if len(may_split) <= _MOST_TRIED:
        sizes = range(len(may_split) + 1)
        split = max(
            (each for many in sizes for each in combinations(may_split, many)),
            key=worth,
        )
    else:
        for index in sorted(may_split, key=lambda index: lacks[index]):
            split = max(split, (*split, index), key=worth)
    found = match(split)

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
            pass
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
