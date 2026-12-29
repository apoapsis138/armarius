"""Entered dice at the host desktop: the Roll for me / I'll roll it choice and
the Entered dice form that grows boxes in one window as faces are typed (DE
p. 7).

`EnteredDiceForm` is an `ActForm` factory whose `asks` replays the frozen
`EnteredRollProbe` through the `EnteredDice` Strategy outside the single
writer, never touching the saga while the window is open.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Final, Literal

from ..catalog import Catalog
from ..commands import (
    Applied,
    Command,
    EnteredRollProbe,
    Refused,
    entered_roll_probe,
)
from ..commands.rolling import RollCommand
from ..rules import MOST_ENTERED_FACES, DieNeed, EnteredFaces, Roll
from ..seats import DESKTOP, Viewer
from ..store import SagaReads
from .entry_choices import Asking
from .forms import Answer, Asked, FormRequest, Question, Told
from .rolls import dice_line

DiceChoice = Literal["roll", "enter"]
DICE_ROLL: Final[DiceChoice] = "roll"
DICE_ENTER: Final[DiceChoice] = "enter"
DICE_CHOICES: Final[Mapping[str, str]] = {
    DICE_ROLL: "Roll for me",
    DICE_ENTER: "I'll roll it",
}


def ask_dice_choice(asking: Asking, viewer: Viewer) -> DiceChoice:
    """Offer Roll for me / I'll roll it on the host desktop while entered dice
    are allowed, return `enter` silently under Every die entered, and return
    `roll` otherwise (joined seats roll with the host's dice)."""
    if viewer != DESKTOP:
        return DICE_ROLL
    setting = asking.context.saga.who_rolls
    if setting == "app":
        return DICE_ROLL
    if setting == "every":
        return DICE_ENTER
    picked = asking.pick("dice", "Dice", DICE_CHOICES, DICE_ROLL)
    return DICE_ENTER if picked == DICE_ENTER else DICE_ROLL


@dataclass(frozen=True, slots=True, kw_only=True)
class RollOutcome:
    """Plain words for reporting how a roll fell once applied."""

    title: str
    added: str
    held: str
    failed: str
    botched: str

    def tell(self, applied: Applied) -> Told:
        roll = applied.rolls[0]
        met = roll.outcome is not None and roll.outcome.met
        means = self.botched if roll.botched else self.held if met else self.failed
        return Told(
            title=self.title,
            words=f"{dice_line(roll, self.added)}.\n\n{means}",
        )


def _parse_face(raw: str) -> int | None:
    cleaned = raw.strip()
    if len(cleaned) == 1 and cleaned.isascii() and cleaned.isdigit():
        return int(cleaned)
    return None


def _botch_boxes(
    mode: str, need: DieNeed, given: Mapping[str, Answer]
) -> tuple[list[Question], list[int] | None, str]:
    boxes: list[Question] = []
    values: list[int] = []
    complete = True
    problem = ""
    for index in range(1, need.botch_dice + 1):
        label = DieNeed(
            kind="botch", botch_dice=need.botch_dice, botch_index=index
        ).label
        key = f"{mode}_botch_{index}"
        boxes.append(Question(key=key, label=label, kind="short_text", now=""))
        if key not in given:
            complete = False
            continue
        raw = str(given[key])
        if not raw.strip():
            problem = problem or f"{label}: type the face your d10 shows, 0 to 9."
            complete = False
        elif (parsed := _parse_face(raw)) is None:
            problem = problem or f"{label}: a d10's face is 0 to 9."
            complete = False
        else:
            values.append(parsed)
    return boxes, (values if complete else None), problem


def _evaluate(
    probe: EnteredRollProbe, title: str, given: Mapping[str, Answer]
) -> tuple[tuple[Question, ...], tuple[int, ...] | None, str]:
    """Replay `probe` against faces typed in `given`, adding boxes in one
    window as the die explodes or calls for botch dice."""
    questions: list[Question] = []
    faces: list[int] = []
    mode = probe.thrown_mode
    note = f"{title}: the face your d10 shows, 0 to 9."
    for _ in range(MOST_ENTERED_FACES + 1):
        step = probe.step(faces)
        if isinstance(step, Roll):
            return tuple(questions), tuple(faces), ""
        if isinstance(step, Refused):
            return tuple(questions), None, step.words
        if step.kind == "botch":
            boxes, values, problem = _botch_boxes(mode, step, given)
            questions.extend(boxes)
            if values is None:
                return tuple(questions), None, problem
            faces.extend(values)
            continue
        index = len(faces)
        key = f"{mode}_face_{index}"
        questions.append(
            Question(
                key=key,
                label=step.label,
                kind="short_text",
                now="",
                note=note if index == 0 else "",
            )
        )
        if key not in given:
            return tuple(questions), None, ""
        raw = str(given[key])
        if not raw.strip():
            return (
                tuple(questions),
                None,
                f"{step.label}: type the face your d10 shows, 0 to 9.",
            )
        parsed = _parse_face(raw)
        if parsed is None:
            return tuple(questions), None, f"{step.label}: a d10's face is 0 to 9."
        faces.append(parsed)
    return tuple(questions), None, "Too many dice were entered for one roll."


@dataclass(frozen=True, slots=True, kw_only=True)
class EnteredDiceForm:
    """Ask for each d10 face of `command` in one growing window, then submit
    `command` with `EnteredFaces`."""

    title: str
    command: RollCommand
    outcome: RollOutcome

    def check(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> Refused | None:
        with saga.snapshot():
            probe = entered_roll_probe(self.command, viewer, saga, catalog)
        return probe if isinstance(probe, Refused) else None

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            probe = entered_roll_probe(self.command, viewer, saga, catalog)
        if isinstance(probe, Refused):
            return None

        def asks(given: Mapping[str, Answer]) -> Asked:
            questions, _, problem = _evaluate(probe, self.title, given)
            return Asked(questions=questions, problem=problem)

        def build(answers: Mapping[str, Answer]) -> Command:
            _, faces, problem = _evaluate(probe, self.title, answers)
            if problem or not faces:
                raise ValueError(problem or "Type each die face first.")
            return replace(
                self.command,
                entered=EnteredFaces(faces=faces, mode=probe.thrown_mode),
            )

        return FormRequest(
            title=self.title,
            confirm="Enter",
            asks=asks,
            build=build,
            done=lambda _answers, applied: self.outcome.tell(applied),
        )
