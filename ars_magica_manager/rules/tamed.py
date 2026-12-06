"""Tamed creatures in play (DE pp. 385-386): commanding one, and its
Loyalty tests.

Commanding a tamed creature is Presence + Animal Handling (Ride for a
mount, Magic Lore for a tamed elemental and the like) + stress die against
the task's Ease Factor; a task it fears asks a Loyalty test against 6 as
well when it has no Confidence Score, a suicidal one against 9 always. A
Loyalty test is its Loyal Personality Trait + stress die.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from .. import roll_record
from ..models import Character, Saga
from . import dice
from .scores import ability_line, effective_ability

SOURCE = "Ars Magica Definitive Edition, Chapter 10: Training Creatures, pp. 385-386"

#: The Abilities a command may use (DE p. 386).
COMMAND_ABILITIES = ("Animal Handling", "Ride", "Magic Lore")


@dataclass(frozen=True)
class Task:
    """A kind of command: its Ease Factor (None: done without a roll), and
    the Loyalty test it may also ask."""

    label: str
    ease: int | None
    loyalty: int | None = None
    #: Whether the Loyalty test is asked only of a creature with no
    #: Confidence Score.
    loyalty_without_confidence: bool = False


#: The Command Beast table (DE p. 386).
TASKS: dict[str, Task] = {
    "habit": Task("Something it has done many times, with an Ability it has", None),
    "unusual": Task("Not often done, or a stressful moment", 6),
    "complex": Task("A long, complex task, or one it has never done", 9),
    "feared": Task(
        "A task it fears (a battle, fire)",
        12,
        loyalty=6,
        loyalty_without_confidence=True,
    ),
    "suicidal": Task("Clearly suicidal, or very dangerous", 15, loyalty=9),
}


def loyalty(animal: Character) -> int:
    """A tamed animal's Loyal Personality Trait (0 without one)."""
    return max(
        (t.score for t in animal.personality_traits if t.name.startswith("Loyal")),
        default=0,
    )


def command_total(commander: Character, ability: str) -> int:
    """Presence + the Ability used, before the die."""
    return commander.characteristics.presence + effective_ability(commander, ability)


@dataclass(frozen=True)
class Commanded:
    """What came of a command: the lines saying so, and each roll made for
    the standard roll card (the command's, then any Loyalty test's)."""

    lines: list[str]
    rolls: list[roll_record.Roll]


def command(
    saga: Saga,
    commander: Character,
    animal: Character,
    task_key: str,
    ability: str,
    rng: random.Random,
) -> list[str]:
    """Roll a command and any Loyalty test it asks: the lines saying what
    happened."""
    return commanded(saga, commander, animal, task_key, ability, rng).lines


def commanded(
    saga: Saga,
    commander: Character,
    animal: Character,
    task_key: str,
    ability: str,
    rng: random.Random,
) -> Commanded:
    """Roll a command and any Loyalty test it asks: the lines saying what
    happened, and the rolls."""
    task = TASKS[task_key]
    if task.ease is None:
        return Commanded(
            [f"{animal.name} does it without a roll: a task it knows well."], []
        )
    base = command_total(commander, ability)
    terms = (
        ("Presence", commander.characteristics.presence),
        (
            ability_line(commander, ability, "").label,
            effective_ability(commander, ability),
        ),
    )
    dice.rolling(rng, f"{commander.name}'s command")
    die = dice.stress_die(rng, 1, saga=saga)
    if die.botched:
        said = (
            f"Presence + {ability} {base:+d} + a botch: {animal.name} may flee, "
            "do something else, or turn on its master."
        )
        roll = roll_record.check_roll(
            commander.name,
            "Command the Beast",
            terms,
            die,
            0,
            against=task.ease,
            then=f"{animal.name} may flee, do something else, or turn on its master",
            said=(said,),
        )
        return Commanded([said], [roll])
    total = base + die.value
    obeys = total >= task.ease
    said = (
        f"Presence + {ability} {base:+d} + die {die.value} = {total} against "
        f"{task.ease}: " + ("it obeys." if obeys else "it doesn't.")
    )
    lines = [said]
    rolls = [
        roll_record.check_roll(
            commander.name,
            "Command the Beast",
            terms,
            die,
            total,
            against=task.ease,
            then="it obeys" if obeys else "it doesn't",
            said=(said,),
        )
    ]
    asks = task.loyalty is not None and (
        not task.loyalty_without_confidence or not animal.background.confidence_score
    )
    if obeys and asks and task.loyalty is not None:
        dice.rolling(rng, f"{animal.name}'s Loyalty test")
        test = dice.stress_die(rng, 1, saga=saga)
        loyal = loyalty(animal) + test.value
        held = not test.botched and loyal >= task.loyalty
        said = (
            f"Loyalty test: Loyal {loyalty(animal):+d} + die {test.value} = "
            f"{loyal} against {task.loyalty}: "
            + ("it follows through." if held else "it balks.")
        )
        lines.append(said)
        rolls.append(
            roll_record.check_roll(
                animal.name,
                "Loyalty test",
                (("Loyal", loyalty(animal)),),
                test,
                0 if test.botched else loyal,
                against=task.loyalty,
                then="it follows through" if held else "it balks",
                said=(said,),
            )
        )
    return Commanded(lines, rolls)
