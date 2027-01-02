"""Whether the facts one entry states can stand together."""

from __future__ import annotations

import itertools
from collections.abc import Collection

from .asking import never_both
from .conditions import Fact, FeltAs, HasTheGift


def check_facts(facts: Collection[Fact]) -> None:
    """ValueError if one copy of an entry could say the same thing twice,
    whenever it is so, or if it gives The Gift and doesn't say what that adds."""
    for one, other in itertools.combinations(facts, 2):
        if one.says_as(other) and not never_both(one.if_chosen, other.if_chosen):
            raise ValueError("the same fact is given twice")
    felt = [
        fact for fact in facts if isinstance(fact, FeltAs) and fact.manner == "the_gift"
    ]
    for gift in facts:
        if isinstance(gift, HasTheGift) and not any(
            fact.when in (None, gift.when) and fact.if_chosen in (None, gift.if_chosen)
            for fact in felt
        ):
            raise ValueError("say how The Gift is felt, whenever they have it")
