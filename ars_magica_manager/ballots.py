"""The "name one" ballot: each magus writes one name on a sherd, or leaves
it blank, and the sherds are counted, never who wrote which. It is how
the Greater Alps (Sanctuary of Ice pp. 11-12) and the Theban Tribunal
(The Sundered Eagle p. 34) ostracise a magus.

Each Tribunal's customs say what an exile needs and what a tie does: a
NameOneRule on its package (tribunal_packages.TribunalPackage.name_one),
the Strategy `count` follows. Only the counts are ever kept, so a sealed
sherd can't be traced to a seat."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

SOURCE = "Sanctuary of Ice pp. 11-12; The Sundered Eagle p. 34"

#: The pile of blank sherds, or the Theban "no one", among the names.
NO_ONE = ""

_WORDS = {2: "two", 3: "three", 4: "four", 5: "five"}


@dataclass(frozen=True)
class NameOneRule:
    """How a Tribunal counts its sherds. `share`: the magus most named is
    exiled only if at least one sherd in `share` names them, blanks
    counted among those cast (the Alps' quarter, 4); None asks no share.
    `no_one`: blank sherds are a pile of their own, "no one", that wins
    if it is the largest (Thebes). `revote`: a tie for the most is voted
    again between those tied (Thebes); else a tie exiles no one."""

    share: int | None = None
    no_one: bool = False
    revote: bool = False


@dataclass(frozen=True)
class Counted:
    """The count: the magus exiled (None: no one), those to vote again
    between on a tie (NO_ONE among them when "no one" tied), every
    sherd cast, blanks too, and why no one was exiled ("" when one is)."""

    exiled: str | None
    tied: tuple[str, ...]
    cast: int
    why: str = ""


def count(rule: NameOneRule, sherds: Mapping[str, int], blanks: int) -> Counted:
    """The sherds naming each magus (by id) and the blank ones, counted as
    `rule` says."""
    cast = sum(sherds.values()) + blanks
    piles = {name: n for name, n in sherds.items() if n > 0}
    if rule.no_one and blanks > 0:
        piles[NO_ONE] = blanks
    if not piles or not any(name != NO_ONE for name in piles):
        return Counted(None, (), cast, "No sherd names a magus.")
    most = max(piles.values())
    leaders = tuple(name for name, n in piles.items() if n == most)
    if len(leaders) > 1:
        if rule.revote:
            return Counted(None, leaders, cast, "A tie: it is voted again.")
        return Counted(None, (), cast, "A tie: no magus has the largest pile.")
    leader = next(iter(leaders))
    if leader == NO_ONE:
        return Counted(None, (), cast, '"No one" is on the most sherds.')
    if rule.share is not None and most * rule.share < cast:
        return Counted(
            None,
            (),
            cast,
            f"Only {most} of {cast} sherds name them: at least one in "
            f"{_WORDS.get(rule.share, str(rule.share))} must.",
        )
    return Counted(leader, (), cast)
