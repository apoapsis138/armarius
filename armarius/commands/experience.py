"""Spending what a character is made with, and taking it back, as Commands
(DE pp. 44, 48-50). Creation advises (ADR 0052): what goes over a budget
is saved and marked."""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..catalog import Ability, CreationStage, Spell
from ..records import Character, CreationSpend
from ..rules import (
    RuleContext,
    check_experience,
    is_open_to,
    refund_xp,
    spend_xp,
    take_starting_spell,
)
from .command import Change, Refusal
from .creation import CreationCommand, as_player_sees


@dataclass(frozen=True, slots=True, kw_only=True)
class SpendCreationXp(CreationCommand):
    """Put experience from a creation budget into an Ability, with a line in
    the character's ledger that says so."""

    #: The budget's catalog id.
    budget: str
    #: The Ability's catalog id, and what fills the blank in its name.
    target: str
    detail: str = ""
    amount: int
    note: str = ""

    def apply(self, change: Change) -> str:
        context = self.subject(change.saga, change.catalog)
        stage = _stage(context, self.budget)
        ability = change.catalog.get(self.target)
        if not isinstance(ability, Ability):
            raise Refusal("The catalog has no such Ability.")
        if self.detail and not ability.has_blank:
            raise Refusal(f"{ability.name} is a single Ability, with no kinds.")
        if ability.has_blank and not self.detail:
            raise Refusal(f"Which one has to be said: {ability.label()}.")
        if "abilities" not in stage.buys or stage.refuses(self.detail):
            raise Refusal(f"{stage.label()} can't be spent on that.")
        try:
            spend = CreationSpend(
                budget=self.budget,
                target=self.target,
                detail=self.detail,
                amount=self.amount,
                note=self.note,
            )
        except ValueError as error:
            raise Refusal(str(error)) from error
        character = spend_xp(context.character, spend)
        _keep(change, context, character)
        spend = character.creation_ledger[-1]
        return (
            f"{_points(spend.amount)} {_were(spend.amount)} spent on "
            f"{ability.label(spend.detail)} from {stage.label()} for {character.name}."
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class TakeStartingSpell(CreationCommand):
    """Have a character know a spell, its level paid from a creation budget.
    One over the highest level they may start with is saved and marked."""

    #: The budget's catalog id, and the spell's.
    budget: str
    spell: str

    def apply(self, change: Change) -> str:
        context = self.subject(change.saga, change.catalog)
        stage = _stage(context, self.budget)
        spell = change.catalog.get(self.spell)
        if not isinstance(spell, Spell):
            raise Refusal("The catalog has no such spell.")
        if "spells" not in stage.buys:
            raise Refusal(f"{stage.label()} can't be spent on that.")
        try:
            character = take_starting_spell(context.character, stage, spell)
        except ValueError as error:
            raise Refusal(str(error)) from error
        _keep(change, context, character)
        return (
            f"{spell.label()}, level {spell.level}, was taken from "
            f"{stage.label()} for {character.name}."
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RefundCreationXp(CreationCommand):
    """Take back one line of a character's ledger and what it bought."""

    #: Its place in the ledger as it was read, counted from 0. A line moves
    #: only when the character changes, and a Command that read them before
    #: that is refused as stale.
    line: int

    def apply(self, change: Change) -> str:
        context = self.subject(change.saga, change.catalog)
        try:
            character = refund_xp(context.character, self.line)
        except ValueError as error:
            raise Refusal(str(error)) from error
        spend = context.character.creation_ledger[self.line]
        _keep(change, context, character)
        entry = change.catalog.get(spend.target)
        stage = change.catalog.get(spend.budget)
        known = isinstance(entry, Ability | Spell)
        bought = f" spent on {entry.label(spend.detail)}" if known else ""
        found = isinstance(stage, CreationStage)
        budget, unit = (stage.label(), stage.unit) if found else ("their step", "point")
        return (
            f"{_points(spend.amount, unit)}{bought} went back to {budget} "
            f"for {character.name}."
        )


def _stage(context: RuleContext, budget: str) -> CreationStage:
    """The creation stage with that id. Refusal if there is none, or it isn't
    open to the character."""
    stage = context.catalog.get(budget)
    if not isinstance(stage, CreationStage):
        raise Refusal("The catalog has no such creation budget.")
    if not is_open_to(context, stage):
        name = context.character.name
        raise Refusal(f"Nothing {name} is or holds opens {stage.label()} to them.")
    return stage


def _keep(change: Change, context: RuleContext, character: Character) -> None:
    change.write.put(character)
    shown = as_player_sees(replace(context, character=character), change.saga)
    change.checks.extend(check_experience(shown))


def _points(amount: int, unit: str = "experience point") -> str:
    return f"{amount} {unit}{'' if amount == 1 else 's'}"


def _were(amount: int) -> str:
    return "was" if amount == 1 else "were"
