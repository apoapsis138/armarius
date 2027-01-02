"""Saying that what a character holds decided a roll, as a Command (DE p. 123)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from ..records import UNNAMED, AbilityKey
from ..rules import is_dead, label_of, with_decided_xp
from .abilities import RollAbility
from .character_command import read_character
from .command import Change, Command, RecordsRead, Refusal, refuse_others_read

_CHANGE: Final = "What a roll taught"


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfirmDecidedRoll(Command):
    """Give or take the experience that a roll with an Ability teaches or costs
    when something they hold alone decided it. Whoever made the roll can then
    change nothing of it, so it is never counted twice."""

    line_kind = "roll"
    read: RecordsRead
    character_id: str
    roll_id: str

    def apply(self, change: Change) -> str:
        context = read_character(
            change.saga,
            change.catalog,
            self.read,
            self.character_id,
            before="what the roll taught was settled",
        )
        refuse_others_read(self.character_id, self.read, _CHANGE)
        who = context.character
        name = who.name or UNNAMED
        if is_dead(who):
            raise Refusal(f"{name} is dead.")
        held = change.roll_of(self.character_id, self.roll_id)
        made_by = held.command if held else None
        if (
            held is None
            or not isinstance(made_by, RollAbility)
            or made_by.ability_id is None
        ):
            raise Refusal("There is no such roll with an Ability to settle.")
        ability = AbilityKey(made_by.ability_id, made_by.detail)
        try:
            after, xp = with_decided_xp(context, held.roll, ability)
        except ValueError as error:
            raise Refusal(str(error)) from error
        change.settled_rolls.append(held.id)
        change.write.put(after)
        label = label_of(context, "abilities", ability.ability_id, ability.detail)
        did = "gained" if xp > 0 else "lost"
        return f"{name} {did} {abs(xp)} experience in {label} by how they used it."
