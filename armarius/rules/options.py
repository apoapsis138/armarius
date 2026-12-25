"""The rules a saga can switch on or off, from one list (ADR 0053).

A rule here is as its option says until the saga says otherwise. Switched off,
it has no effect anywhere: each rules function that works it out asks `is_on`
first.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Literal

from ..catalog import DE_BOOK, Citation
from ..records import RuleChoice, SagaInfo

RuleKey = Literal[
    "lump_sum_years",
    "magical_focus",
    "realm_interaction",
    "strict_creation",
    "stress_dice",
]

REALM_INTERACTION_CITATION = Citation(book=DE_BOOK, page=411, verified=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleOption:
    name: str
    #: Where the rule is printed; None for a choice of the app's own.
    citation: Citation | None
    on_by_default: bool = True
    #: What a storyguide should know before switching it, if anything.
    description: str = ""


OPTIONS: Mapping[RuleKey, RuleOption] = {
    "lump_sum_years": RuleOption(
        name="Lump-sum years after apprenticeship",
        citation=Citation(book=DE_BOOK, page=51, verified=True),
        on_by_default=False,
        description=(
            "Switched on, a magus spends the points from all their years after "
            "apprenticeship together, without saying which year each is from. "
            "Lab seasons still take from their own year. With it on, a spell from "
            "those years is held to the scores they end with, and if it is "
            "switched off again, whatever has no year is marked until it is given "
            "one."
        ),
    ),
    "magical_focus": RuleOption(
        name="Magical Focus", citation=Citation(book=DE_BOOK, page=94, verified=True)
    ),
    "realm_interaction": RuleOption(
        name="Realm Interaction",
        citation=REALM_INTERACTION_CITATION,
    ),
    "strict_creation": RuleOption(
        name="Enforce creation rules strictly", citation=None, on_by_default=False
    ),
    "stress_dice": RuleOption(
        name="Stress dice",
        citation=Citation(book=DE_BOOK, page=524, verified=True),
        description=(
            "Switched off, every stress die is thrown as a simple die, so no "
            "roll can botch. Tell the players first: a number of Virtues and "
            "Flaws rely on the stress die."
        ),
    ),
}


def is_on(saga: SagaInfo, key: RuleKey) -> bool:
    return next(
        (choice.on for choice in saga.rule_choices if choice.key == key),
        OPTIONS[key].on_by_default,
    )


def switched(saga: SagaInfo, key: RuleKey, *, on: bool) -> SagaInfo:
    """The saga with the rule `on` or not: the same one if it already is."""
    if is_on(saga, key) == on:
        return saga
    others = (choice for choice in saga.rule_choices if choice.key != key)
    return replace(saga, rule_choices=(*others, RuleChoice(key=key, on=on)))
