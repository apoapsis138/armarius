"""Reading a character's creation ledger: what each line paid for, and how a
check names it."""

from __future__ import annotations

from collections.abc import Iterable, Iterator

from ..catalog import Ability, CreationStage, Spell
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
    """Whether a line paid for a spell. One the catalog has lost is known by
    their still having it, or by a step that buys nothing else."""
    entry = context.catalog.get(spend.target)
    if as_art(spend.target) or isinstance(entry, Ability):
        return False
    stage = context.catalog.get(spend.budget)
    return (
        isinstance(entry, Spell)
        or any(known.id == spend.target for known in context.character.spells)
        or (isinstance(stage, CreationStage) and stage.buys == ("spells",))
    )


def is_lost(context: RuleContext, target: str) -> bool:
    """Whether a line's target is neither an Art nor an entry in the catalog
    that a step can buy."""
    entry = context.catalog.get(target)
    return as_art(target) is None and not isinstance(entry, Ability | Spell)


def label_of(context: RuleContext, target: str, detail: str = "") -> str:
    """What a line's target is called. An id the catalog lacks could be
    anything, so it isn't given."""
    if art := as_art(target):
        return art.capitalize()
    entry = context.catalog.get(target)
    if isinstance(entry, Ability | Spell):
        return entry.label(detail)
    return "Something the catalog doesn't have"


def lost_step(context: RuleContext, spends: Iterable[CreationSpend], unit: str) -> str:
    """What to say of the points that came from steps the catalog has lost;
    empty for none."""
    lost = sum(
        spend.amount
        for spend in spends
        if not isinstance(context.catalog.get(spend.budget), CreationStage)
    )
    if not lost:
        return ""
    return f"The catalog has no entry for the step that gave {count(lost, unit)}."


def listed(names: Iterable[str]) -> str:
    return ", ".join(sorted(set(names)))


def count(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"
