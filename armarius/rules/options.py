"""The rules a saga can switch on or off, from one list (ADR 0053).

A rule here is as its option says until the saga says otherwise. Switched off,
it has no effect anywhere: each rules function that works it out asks `is_on`
first.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Literal, get_args

from ..catalog import DE_BOOK, Citation
from ..records import (
    AuraChange,
    DefaultPlans,
    MedallionSet,
    RuleChoice,
    SagaInfo,
    WhoRolls,
)

RuleKey = Literal[
    "stress_dice",
    "lump_sum_years",
    "magical_focus",
    "strict_creation",
    "realm_interaction",
]

RuleGroup = Literal[
    "Dice and Combat",
    "Magi and Characters",
    "Realms and Auras",
]
RULE_GROUPS: tuple[RuleGroup, ...] = get_args(RuleGroup)

REALM_INTERACTION_CITATION = Citation(book=DE_BOOK, page=411, verified=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleOption:
    name: str
    group: RuleGroup
    #: One-line summary shown on a setting card.
    summary: str
    #: Where the rule is printed; None for a choice of the app's own.
    citation: Citation | None
    on_by_default: bool = True
    #: What a storyguide should know before switching it, if anything.
    description: str = ""


OPTIONS: Mapping[RuleKey, RuleOption] = {
    "stress_dice": RuleOption(
        name="Stress dice",
        group="Dice and Combat",
        summary="Stress dice can explode and botch.",
        citation=Citation(book=DE_BOOK, page=524, verified=True),
        description=(
            "Switched off, every stress die is thrown as a simple die, so no "
            "roll can botch. Tell the players first: a number of Virtues and "
            "Flaws rely on the stress die."
        ),
    ),
    "lump_sum_years": RuleOption(
        name="Lump-sum years after apprenticeship",
        group="Magi and Characters",
        summary="A magus spends those years' points together.",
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
        name="Magical Focus",
        group="Magi and Characters",
        summary="A Magical Focus counts in casting and laboratory totals.",
        citation=Citation(book=DE_BOOK, page=94, verified=True),
        description=(
            "On: a Minor or Major Magical Focus adds the lowest applicable Art "
            "a second time to casting and laboratory totals.\n\n"
            "Off: a Magical Focus adds nothing to totals."
        ),
    ),
    "strict_creation": RuleOption(
        name="Enforce creation rules strictly",
        group="Magi and Characters",
        summary="A record that breaks a creation rule stays In Creation.",
        citation=None,
        on_by_default=False,
        description=(
            "On: a character who breaks a creation rule can't move to In Play "
            "until it is put right.\n\n"
            "Off: the problem is marked, and the character can still move to In Play."
        ),
    ),
    "realm_interaction": RuleOption(
        name="Realm Interaction",
        group="Realms and Auras",
        summary="Auras help or hinder each realm's powers.",
        citation=REALM_INTERACTION_CITATION,
        description=(
            "On: a supernatural aura helps or hinders powers according to the "
            "Realm Interaction Table, and a foreign aura adds botch dice.\n\n"
            "Off: auras add nothing to totals and add no botch dice."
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


def apply_settings_choices(
    saga: SagaInfo,
    medallions: MedallionSet,
    rule_choices: tuple[RuleChoice, ...],
    *,
    who_rolls: WhoRolls | None = None,
    aura_changes: tuple[AuraChange, ...] | None = None,
    default_plans: DefaultPlans | None = None,
) -> SagaInfo:
    """`saga` with `medallions` and every known rule choice in `rule_choices`
    applied, and `who_rolls`, `aura_changes` and `default_plans` unless None;
    unknown rule keys are ignored."""
    updated = replace(
        saga,
        medallions=medallions,
        who_rolls=saga.who_rolls if who_rolls is None else who_rolls,
        aura_changes=saga.aura_changes if aura_changes is None else aura_changes,
        default_plans=saga.default_plans if default_plans is None else default_plans,
    )
    for choice in rule_choices:
        for key in OPTIONS:
            if key == choice.key:
                updated = switched(updated, key, on=choice.on)
                break
    return updated
