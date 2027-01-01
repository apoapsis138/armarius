"""The window a roll is made from, for the rolls a character's health calls
for: what it is for, the choice of dice where there is one, then the roll, or
the window that asks for each face.

Pattern: Template Method, reduced to one function. Each roll gives what to say,
the Command to build and how to tell of it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from ..commands import Applied, Command
from ..commands.rolling import RollCommand
from ..seats import Viewer
from .entered_dice import DICE_ENTER, EnteredDiceForm, Telling, ask_dice_choice
from .entry_choices import Asking
from .forms import ActForm, Answer, Asked, FormRequest, Told, nothing_next
from .subject import Subject


@dataclass(frozen=True, slots=True, kw_only=True)
class RollAsked:
    """One roll as its form asks for it."""

    title: str
    says: str
    outcome: Telling
    #: The roll, given the form's questions so far, where it asks its own.
    makes: Callable[[Asking], RollCommand]
    confirm: str = "Roll"
    #: What to ask once it is made.
    then: Callable[[Applied], ActForm | None] = nothing_next


def entering(roll: RollAsked, command: RollCommand) -> EnteredDiceForm:
    """The window that asks for each face of `roll`, made by `command`."""
    return EnteredDiceForm(
        title=roll.title,
        command=command,
        outcome=roll.outcome,
        says=roll.says,
        then=roll.then,
    )


def roll_request(
    found: Subject, viewer: Viewer, roll: RollAsked
) -> FormRequest[Command | ActForm]:
    def asks(given: Mapping[str, Answer]) -> Asked:
        asking = Asking(found.context, given)
        roll.makes(asking)
        if ask_dice_choice(asking, viewer) == DICE_ENTER and not asking.questions:
            return asking.asked()  # the window for their dice says it
        asking.says.append(roll.says)
        return asking.asked()

    def build(answers: Mapping[str, Answer]) -> Command | ActForm:
        asking = Asking(found.context, answers)
        command = roll.makes(asking)
        enters = ask_dice_choice(asking, viewer) == DICE_ENTER
        return entering(roll, command) if enters else command

    def done(_: Mapping[str, Answer], applied: Applied) -> Told:
        return roll.outcome.tell(applied)

    return FormRequest[Command | ActForm](
        title=roll.title,
        asks=asks,
        build=build,
        confirm=roll.confirm,
        done=done,
        then=roll.then,
    )
