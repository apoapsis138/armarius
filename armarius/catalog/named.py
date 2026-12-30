"""What the conditions of an entry name: entries, answers and Houses."""

from __future__ import annotations

from .asking import Holds, HoldsShare, IsOfHouse, WasAnswered
from .conditions import Asked, Measured, leaves
from .effects import Answer


def entries_named(condition: Asked | Measured) -> tuple[str, ...]:
    """The id of each Virtue and Flaw `condition` names."""
    holding = (
        leaf for leaf in leaves(condition) if isinstance(leaf, Holds | HoldsShare)
    )
    return tuple(leaf.entry for leaf in holding if leaf.entry)


def answers_named(condition: Asked | Measured) -> tuple[Answer, ...]:
    """Each answer to a blank of the entry asking that `condition` names."""
    asked = leaves(condition)
    return tuple(leaf.answer for leaf in asked if isinstance(leaf, WasAnswered))


def houses_named(condition: Asked | Measured) -> tuple[str, ...]:
    """The id of each House `condition` names."""
    asked = leaves(condition)
    return tuple(leaf.house for leaf in asked if isinstance(leaf, IsOfHouse))
