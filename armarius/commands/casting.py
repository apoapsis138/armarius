"""Casting a spell, as a Command."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from ..catalog import Spell
from ..rules import (
    OPTIONS,
    Breakdown,
    RuleContext,
    casting_score,
    casting_total,
    hindrance,
    is_on,
)
from ..rules.casting import CASTING_CITATION
from .command import Refusal
from .rolling import RollCommand


@dataclass(frozen=True, slots=True, kw_only=True)
class CastSpell(RollCommand):
    """Roll the Casting Total of a Formulaic spell the character knows (DE
    p. 213), if they may work Hermetic magic (DE pp. 146, 203)."""

    action: ClassVar[str] = "the spell was cast"

    spell_id: str
    #: Whether the caster says the spell is within their Magical Focus. None
    #: leaves it to what is kept with the spell.
    within_focus: bool | None = None

    def terms(self, context: RuleContext) -> tuple[Breakdown, None]:
        if self.within_focus and not is_on(context.saga, "magical_focus"):
            name = OPTIONS["magical_focus"].name
            raise Refusal(f"{name} is switched off in this saga.")
        character = context.character
        spell = context.catalog.get(self.spell_id)
        held = (each for each in character.spells if each.id == self.spell_id)
        known = next(held, None)
        if known is None or not isinstance(spell, Spell):
            raise Refusal(f"{character.name} knows no such spell.")
        if stops := hindrance(context, "hermetic_magic"):
            raise Refusal(f"{stops.words} ({context.catalog.cite(stops.citation)}).")
        if spell.ritual:
            raise Refusal(
                f"{spell.label(known.detail)} is a Ritual, not a Formulaic spell "
                f"({CASTING_CITATION.printed})."
            )
        asked = self.within_focus
        ticked = known.within_focus if asked is None else asked
        score = casting_score(context, spell, within_focus=ticked)
        return casting_total(context, score), None
