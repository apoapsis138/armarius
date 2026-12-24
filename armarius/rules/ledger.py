"""Reading a character's creation ledger: what each line paid for, and how a
check names it."""

from __future__ import annotations

from collections.abc import Iterable, Iterator

from ..catalog import Ability, Spell
from ..records import ARTS, Art, CreationSpend
from .context import RuleContext


def as_art(target: str) -> Art | None:
    """The Art that a line's target names, if it is one. No catalog entry has
    an Art's name for its id."""
    return next((art for art in ARTS if art == target), None)


def spends_from(context: RuleContext, stage_id: str) -> Iterator[CreationSpend]:
    return (
        spend for spend in context.character.creation_ledger if spend.budget == stage_id
    )


def is_for_a_spell(context: RuleContext, spend: CreationSpend) -> bool:
    """Whether a line paid for a spell, one the catalog has lost included."""
    return isinstance(context.catalog.get(spend.target), Spell) or any(
        known.id == spend.target for known in context.character.spells
    )


def is_lost(context: RuleContext, target: str) -> bool:
    """Whether a line's target is neither an Art nor in the catalog."""
    return as_art(target) is None and target not in context.catalog


def label_of(context: RuleContext, target: str, detail: str = "") -> str:
    """What a line's target is called. An id the catalog lacks could be
    anything, so it isn't given."""
    if art := as_art(target):
        return art.capitalize()
    entry = context.catalog.get(target)
    if isinstance(entry, Ability | Spell):
        return entry.label(detail)
    return "Something the catalog doesn't have"


def listed(names: Iterable[str]) -> str:
    return ", ".join(sorted(set(names)))


def count(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"
