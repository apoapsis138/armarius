"""Reading a character's creation ledger: what each line paid for, and how a
check names it."""

from __future__ import annotations

from collections.abc import Iterable, Iterator

from ..catalog import Ability, CreationStage, Spell
from ..records import ARTS, Art, Character, CreationSpend, LabSeasons, Purchase
from .breakdown import Line
from .context import RuleContext


def as_art(target: str) -> Art | None:
    """The Art that a target names, if it is one. No catalog entry has an
    Art's name for its id."""
    return next((art for art in ARTS if art == target), None)


def spends_of(character: Character) -> Iterator[CreationSpend]:
    ledger = character.creation_ledger
    return (line for line in ledger if isinstance(line, CreationSpend))


def spends_from(context: RuleContext, stage_id: str) -> Iterator[CreationSpend]:
    return (each for each in spends_of(context.character) if each.budget == stage_id)


def lab_seasons(context: RuleContext, stage_id: str) -> Iterator[LabSeasons]:
    ledger = context.character.creation_ledger
    return (
        line
        for line in ledger
        if isinstance(line, LabSeasons) and line.budget == stage_id
    )


def spend_lines(
    context: RuleContext, stage: CreationStage, spends: Iterable[CreationSpend]
) -> Iterator[Line]:
    """What each spend takes from the stage's points."""
    for spend in spends:
        yield Line(
            source_id=stage.id if is_lost(context, spend) else spend.target,
            label=bought_label(context, spend),
            amount=-spend.amount,
            citation=stage.citation,
        )


def is_lost(context: RuleContext, spend: CreationSpend) -> bool:
    """Whether the catalog has no entry for what a line bought."""
    return spend.buys != "arts" and _entry(context, spend.buys, spend.target) is None


def label_of(
    context: RuleContext, buys: Purchase, target: str, detail: str = ""
) -> str:
    """What a thing of that kind is called. An id the catalog lacks could be
    anything, so it isn't given."""
    if buys == "arts":
        return target.capitalize()
    entry = _entry(context, buys, target)
    return entry.label(detail) if entry else "Something the catalog doesn't have"


def bought_label(context: RuleContext, spend: CreationSpend) -> str:
    return label_of(context, spend.buys, spend.target, spend.detail)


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


def _entry(context: RuleContext, buys: Purchase, target: str) -> Ability | Spell | None:
    entry = context.catalog.get(target)
    return entry if isinstance(entry, Spell if buys == "spells" else Ability) else None
