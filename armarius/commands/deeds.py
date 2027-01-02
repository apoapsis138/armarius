"""Noting a deed for a character's Reputations, as a Command (DE pp. 386-387)."""

from __future__ import annotations

from dataclasses import dataclass

from ..records import UNNAMED, Character, Reputation, one_line
from ..rules import (
    DeedFor,
    RuleContext,
    StartsReputation,
    note_deed,
    reputation_score,
)
from .character_command import CharacterCommand, told_in_a_line


@dataclass(frozen=True, slots=True, kw_only=True)
class NoteDeed(CharacterCommand):
    """Note something a character did in front of witnesses who will talk."""

    line_kind = "deed"

    #: What they did, for the Diary.
    deed: str
    #: Which Reputation it counts toward.
    to: DeedFor | StartsReputation

    def changed(self, context: RuleContext) -> Character:
        told_in_a_line(self.deed, "A deed", missing="Say what they did.")
        if isinstance(self.to, StartsReputation):
            told_in_a_line(
                self.to.content,
                "A Reputation",
                missing="Say what they are known for.",
            )
        return note_deed(context, self.to).character

    def said(self, before: RuleContext, after: RuleContext) -> str:
        noted = note_deed(before, self.to)
        who, deed = after.character.name or UNNAMED, one_line(self.deed)
        if noted.was is None:
            return f"{who} started the {_called(noted.now)}: {deed}"
        score = reputation_score(noted.now)
        rose = f" and rose to {score}" if score > reputation_score(noted.was) else ""
        if noted.lowered is not None:
            left = reputation_score(noted.lowered)
            fell = "is gone" if noted.gone else f"fell to {left}"
            also = f", and {one_line(noted.now.content)}{rose.removeprefix(' and')}"
            return (
                f"{who}'s {_called(noted.lowered)} {fell}{also if rose else ''}: {deed}"
            )
        gained = f"gained {noted.now.xp - noted.was.xp} experience"
        return f"{who}'s {_called(noted.now)} {gained}{rose}: {deed}"


def _called(held: Reputation) -> str:
    return f"{'bad ' if held.bad else ''}Reputation {one_line(held.content)}"
