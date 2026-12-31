"""How much a saga's auras change on each kind of day, in words and as the form
that asks it: a number for each realm and kind of day (ADR 0051).

Pattern: Strategy kept as data. A plain dict names each kind of day, and the
form asks the same of every realm.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Final

from ..catalog import DE_BOOK, Catalog, Citation
from ..commands import Command, SetAuraChanges
from ..records import (
    DAY_KINDS,
    MOST_AURA_CHANGE,
    SUPERNATURAL_REALMS,
    AuraChange,
    DayKind,
    SagaInfo,
    SupernaturalRealm,
    aura_changes_in_order,
)
from ..seats import Viewer
from ..store import SagaReads
from .creation import number
from .forms import Answer, Asked, FormRequest, Question, actor_for

AURAS_BY_DAY_KEY: Final = "auras_by_day"
AURAS_BY_DAY: Final = "Auras by Day"
#: Where the book says that a realm's auras change by the day.
AURAS_BY_DAY_CITATION: Final = Citation(book=DE_BOOK, page=418, verified=True)
AURAS_BY_DAY_SAID: Final = (
    "How much each realm's auras change on each kind of day. An aura with its "
    "own rating for that day uses that instead. These changes never take an "
    "aura below 1 or above 10."
)

_DAYS: Final[Mapping[DayKind, str]] = {
    "sunday": "Sunday",
    "holy_day": "holy day",
    "evil_day": "evil day",
    "easter_saturday": "Easter Saturday",
    "night": "night",
}
_RANGE: Final = f"-{MOST_AURA_CHANGE} to +{MOST_AURA_CHANGE}"
#: What each number asked for is of, by the name it is answered under.
_CELLS: Final[Mapping[str, tuple[SupernaturalRealm, DayKind]]] = {
    f"{realm}_{day_kind}": (realm, day_kind)
    for realm in sorted(SUPERNATURAL_REALMS)
    for day_kind in DAY_KINDS
}


def aura_change_lines(changes: Iterable[AuraChange]) -> tuple[str, ...]:
    """A sentence for each realm with any: "Divine: Sunday +1, night -1."."""
    by_realm = itertools.groupby(
        aura_changes_in_order(changes), key=lambda each: each.realm
    )
    return tuple(
        f"{realm.capitalize()}: "
        # A sign never starts a line without the day it is of.
        + ", ".join(f"{_DAYS[each.day_kind]}\xa0{each.amount:+d}" for each in those)
        + "."
        for realm, those in by_realm
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class AuraChangesForm:
    """Ask how much each realm's auras change on each kind of day."""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        del catalog
        if viewer.role != "storyguide":
            return None
        return _request(saga.info(), viewer)


def _request(info: SagaInfo, viewer: Viewer) -> FormRequest:
    actor, instead_of = actor_for(viewer), info.aura_changes
    set_now = {(each.realm, each.day_kind): each.amount for each in instead_of}
    questions = tuple(
        Question(
            key=key,
            of=realm.capitalize(),
            label=_DAYS[day_kind][0].upper() + _DAYS[day_kind][1:],
            kind="number",
            now=set_now.get((realm, day_kind), 0),
        )
        for key, (realm, day_kind) in _CELLS.items()
    )

    def asks(given: Mapping[str, Answer]) -> Asked:
        problem = next(
            (
                f"{each.named}: from {_RANGE}."
                for each in questions
                if abs(number(given, each.key, 0)) > MOST_AURA_CHANGE
            ),
            "",
        )
        return Asked(
            questions=questions,
            intro=f"How much an aura changes on each kind of day, {_RANGE}.",
            problem=problem,
        )

    def build(answers: Mapping[str, Answer]) -> Command:
        return SetAuraChanges(
            actor=actor,
            instead_of=instead_of,
            changes=tuple(
                AuraChange(realm=realm, day_kind=day_kind, amount=amount)
                for key, (realm, day_kind) in _CELLS.items()
                if (amount := number(answers, key, 0))
            ),
        )

    return FormRequest(title=AURAS_BY_DAY, confirm="Save", asks=asks, build=build)
