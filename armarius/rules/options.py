"""The rules a saga can switch off, from one list (ADR 0046).

A rule here is on until the saga says otherwise. Switched off, it has no
effect anywhere: each rules function that works it out asks `is_on` first.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Literal

from ..catalog import DE_BOOK, Citation
from ..records import RuleChoice, SagaInfo

RuleKey = Literal["magical_focus", "realm_interaction", "stress_dice"]


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleOption:
    name: str
    citation: Citation
    #: What a storyguide should know before switching it off, if anything.
    description: str = ""


OPTIONS: Mapping[RuleKey, RuleOption] = {
    "magical_focus": RuleOption(
        name="Magical Focus", citation=Citation(book=DE_BOOK, page=94, verified=True)
    ),
    "realm_interaction": RuleOption(
        name="Realm Interaction",
        citation=Citation(book=DE_BOOK, page=411, verified=True),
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
    return next((choice.on for choice in saga.rule_choices if choice.key == key), True)


def switched(saga: SagaInfo, key: RuleKey, *, on: bool) -> SagaInfo:
    """The saga with the rule `on` or not: the same one if it already is."""
    if is_on(saga, key) == on:
        return saga
    others = (choice for choice in saga.rule_choices if choice.key != key)
    return replace(saga, rule_choices=(*others, RuleChoice(key=key, on=on)))
