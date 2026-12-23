"""Buying what a character In Creation has, and finishing their creation, as
Commands (ADR 0052). Creation advises: what goes over its points is saved and
marked, and only a saga that enforces the rules holds a character back."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import ClassVar

from ..catalog import Catalog
from ..records import CHARACTERISTICS, Character, Characteristic
from ..rules import (
    CHARACTER_CHECKS,
    CHARACTERISTIC_COSTS,
    NO_AURA,
    Check,
    RuleContext,
    check_characteristics,
    is_on,
    is_unmet,
)
from ..seats import Viewer, as_seen, seen
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal

#: One effect of finishing: it makes its changes with the writer's authority,
#: whoever asked to finish, and gives its Diary words, or None if it did
#: nothing. Finishing can come round again, so it guards itself against
#: doubling. Its words are only about records it changes.
type FinishEffect[S] = Callable[[Change, S], str | None]


@dataclass(frozen=True, slots=True, kw_only=True)
class FinishSteps[S]:
    """What finishing the creation of an `S` does, in order: every check,
    then every effect."""

    checks: tuple[Callable[[S], Check], ...]
    effects: tuple[FinishEffect[S], ...] = ()

    def check(self, subject: S) -> tuple[Check, ...]:
        return tuple(check(subject) for check in self.checks)


def run_finish[S](
    change: Change, steps: FinishSteps[S], *, shown: S, subject: Callable[[], S]
) -> list[str]:
    """Run the checks over `shown`, what whoever is told of them may read,
    and the effects over what `subject` reads, read again for each so that it
    sees what the one before it wrote; the effects' Diary words. Refusal,
    with the checks on its answer, if the saga enforces the rules and a
    "must" is unmet."""
    checks = steps.check(shown)
    change.checks.extend(checks)
    if is_on(change.saga.info(), "strict_creation") and is_unmet(checks):
        raise Refusal(
            "This saga enforces the creation rules, and some steps aren't done."
        )
    return [
        words
        for effect in steps.effects
        if (words := effect(change, subject())) is not None
    ]


#: What finishing a character's creation does. A feature adds its check or
#: effect here, and the Command needs no change.
CHARACTER_STEPS: FinishSteps[RuleContext] = FinishSteps(checks=CHARACTER_CHECKS)


def as_player_sees(context: RuleContext, saga: SagaReads) -> RuleContext:
    """`context` with only what whoever plays the character may read of them,
    for a check: its words go to its player, and are the same whoever asks."""
    player = Viewer(context.character.owner, "player")
    character = as_seen(
        context.character,
        "player",
        lambda other: bool(other) and seen(player, saga, other) is not None,
    )
    return replace(context, character=character)


@dataclass(frozen=True, slots=True, kw_only=True)
class CreationCommand(Command):
    """A step of making one character, for as long as they are In Creation."""

    discloses: ClassVar[bool] = True
    read: RecordsRead
    character_id: str

    def subject(self, saga: SagaReads, catalog: Catalog) -> RuleContext:
        """The character being made, for the rules. Refusal if they weren't
        read or are In Play."""
        if self.character_id not in self.read.versions:
            raise Refusal(f"{self.character_id!r} wasn't read before this step.")
        character = saga.get(Character, self.character_id).record
        if character.play_state != "In Creation":
            raise Refusal(f"{character.name} is In Play, so their creation is over.")
        return RuleContext(
            saga=saga.info(), character=character, place=NO_AURA, catalog=catalog
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class BuyCharacteristic(CreationCommand):
    """Have a Characteristic at `score`, whatever it was. A lower score gives
    its points back, and one the points don't cover is saved and marked."""

    characteristic: Characteristic
    score: int

    def apply(self, change: Change) -> str:
        if self.characteristic not in CHARACTERISTICS:
            raise Refusal("That isn't a Characteristic.")
        if type(self.score) is not int or self.score not in CHARACTERISTIC_COSTS:
            raise Refusal("A Characteristic is bought at a score from -3 to +3.")
        context = self.subject(change.saga, change.catalog)
        character = replace(context.character, **{self.characteristic: self.score})
        if character != context.character:
            change.write.put(character)
        change.checks.append(
            check_characteristics(
                as_player_sees(replace(context, character=character), change.saga)
            )
        )
        return (
            f"{self.characteristic.capitalize()} {self.score:+d} was bought "
            f"for {character.name}."
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class FinishCreation(CreationCommand):
    """Move a character In Play. The answer carries how every step stood."""

    steps: FinishSteps[RuleContext] = CHARACTER_STEPS

    def checklist(self, saga: SagaReads, catalog: Catalog) -> tuple[Check, ...]:
        """How every step stands, for a caller that has already asked
        `checks.refusal`. Refusal if there is no creation to finish."""
        return self.steps.check(as_player_sees(self.subject(saga, catalog), saga))

    def apply(self, change: Change) -> str:
        done = run_finish(
            change,
            self.steps,
            shown=as_player_sees(
                self.subject(change.saga, change.catalog), change.saga
            ),
            subject=lambda: self.subject(change.saga, change.catalog),
        )
        character = self.subject(change.saga, change.catalog).character
        change.write.put(replace(character, play_state="In Play"))
        return " ".join([*done, f"The creation of {character.name} was finished."])
