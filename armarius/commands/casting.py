"""Casting a spell, as a Command: the host throws the die (ADR 0018)."""

from __future__ import annotations

from dataclasses import dataclass

from ..catalog import Spell
from ..records import Character
from ..rules import (
    OPTIONS,
    DieMode,
    Place,
    RuleContext,
    casting_score,
    is_on,
    roll,
)
from .command import Change, Command, RecordsRead, Refusal, RollEvent


@dataclass(frozen=True, slots=True, kw_only=True)
class CastSpell(Command):
    """Roll the Casting Total of a Formulaic spell the character knows (DE
    p. 213). It carries the caster's choices and no figure worked out before,
    so every rule is judged as the saga has it now, and it writes nothing."""

    read: RecordsRead
    character_id: str
    spell_id: str
    place: Place
    mode: DieMode
    #: Whether the caster says the spell is within their Magical Focus.
    within_focus: bool
    #: Botch dice to add to the base the rules give, or to take away.
    botch_adjustment: int = 0
    cant_botch: bool = False

    def apply(self, change: Change) -> str:
        if self.character_id not in self.read.versions:
            raise Refusal(
                f"{self.character_id!r} wasn't read before the spell was cast."
            )
        saga = change.saga.info()
        if self.within_focus and not is_on(saga, "magical_focus"):
            name = OPTIONS["magical_focus"].name
            raise Refusal(f"{name} is switched off in this saga.")
        character = change.saga.get(Character, self.character_id).record
        spell = change.catalog.get(self.spell_id)
        known = any(each.id == self.spell_id for each in character.spells)
        if not known or not isinstance(spell, Spell):
            raise Refusal(f"{character.name} knows no such spell.")
        context = RuleContext(
            saga=saga, character=character, place=self.place, catalog=change.catalog
        )
        score = casting_score(context, spell, within_focus=self.within_focus)
        try:
            made = roll(
                change.dice,
                score,
                mode=self.mode,
                botch_adjustment=self.botch_adjustment,
                cant_botch=self.cant_botch,
            )
        except ValueError as error:
            raise Refusal(str(error)) from error
        change.rolls.append(RollEvent(change.viewer, character, made))
        return f"{character.name} cast {spell.name}."
