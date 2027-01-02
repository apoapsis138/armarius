"""Entered dice at the host desktop: the Roll for me / I'll roll it choice and
the Entered dice form that grows boxes in one window as faces are typed (DE
p. 7).

`EnteredDiceForm` is an `ActForm` factory whose `asks` replays the frozen
`EnteredRollProbe` through the `EnteredDice` Strategy outside the single
writer, never touching the saga while the window is open.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import count
from typing import Final, Literal, Protocol

from ..catalog import Catalog
from ..commands import (
    Applied,
    Command,
    EnteredRollProbe,
    Refused,
    entered_roll_probe,
)
from ..commands.rolling import RollCommand
from ..rules import MOST_ENTERED_FACES, DieMode, DieNeed, EnteredFaces, Roll
from ..seats import DESKTOP, Viewer
from ..store import SagaReads
from .creation import signed
from .entry_choices import Asking
from .forms import ActForm, Answer, Asked, FormRequest, Question, Told, nothing_next
from .rolls import dice_line

DiceChoice = Literal["roll", "enter"]
DICE_ROLL: Final[DiceChoice] = "roll"
DICE_ENTER: Final[DiceChoice] = "enter"
DICE_CHOICES: Final[Mapping[str, str]] = {
    DICE_ROLL: "Roll for me",
    DICE_ENTER: "I'll roll it",
}
FACE_SHOWN: Final = "the face your d10 shows, 0 to 9."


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


class Throwing(Protocol):
    """A throw that can be made again at each face typed, outside the writer."""

    @property
    def thrown_mode(self) -> DieMode: ...

    def step(self, faces: Sequence[int]) -> DieNeed | Roll | Refused:
        """How it falls by `faces`, or which die it needs next."""
        ...


class Telling(Protocol):
    """How a roll fell, in plain words, for whoever made it."""

    def tell(self, applied: Applied) -> Told: ...


def made_with(named: str) -> Callable[[Roll], str]:
    """All that was added to a throw's die, as one amount called `named`."""
    return lambda roll: f"{named} {signed(sum(line.amount for line in roll.lines))}"


def tell_of(
    applied: Applied,
    title: str,
    added: str | Callable[[Roll], str],
    means: Callable[[Roll], str],
) -> Told:
    """Each throw `applied` made on a line, with what was `added` to its die, and
    under it what it `means`."""
    return Told(
        title=title,
        words="\n\n".join(
            f"{dice_line(roll, added if isinstance(added, str) else added(roll))}.\n\n{means(roll)}"
            for roll in applied.rolls
        ),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class RollOutcome:
    """Plain words for reporting how a roll fell once applied."""

    title: str
    #: What was added to the die, or how to say it of each throw.
    added: str | Callable[[Roll], str]
    held: str
    failed: str
    botched: str

    def tell(self, applied: Applied) -> Told:
        return tell_of(applied, self.title, self.added, self.means)

    def means(self, roll: Roll) -> str:
        met = roll.outcome is not None and roll.outcome.met
        return self.botched if roll.botched else self.held if met else self.failed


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
    probe: EnteredRollProbe, given: Mapping[str, Answer]
) -> tuple[tuple[Question, ...], tuple[int, ...] | None, str]:
    """What `_throw` finds of each throw the roll makes, in one window."""
    questions: list[Question] = []
    faces: list[int] = []
    several, throw = probe.following is not None, probe
    for at in count(1):
        note = f"Roll {at}: {FACE_SHOWN}" if several else FACE_SHOWN.capitalize()
        prefix = throw.thrown_mode if at == 1 else f"{throw.thrown_mode}_{at}"
        asked, made, problem = _throw(throw, prefix, note, given)
        questions += asked
        if made is None:
            return tuple(questions), None, problem
        fell, its = made
        faces += its
        if throw.following is None:
            break
        throw = throw.following(fell)
    return tuple(questions), tuple(faces), ""


def faces_of_each(
    throws: Iterable[tuple[Throwing, str]], given: Mapping[str, Answer]
) -> tuple[tuple[Question, ...], tuple[tuple[int, ...], ...] | None, str]:
    """What `_throw` finds of several throws that hang on no other, in one window,
    each with the note beside its first box. The faces of each, or None until
    every die is typed."""
    questions: list[Question] = []
    faces: list[tuple[int, ...]] = []
    for at, (throw, note) in enumerate(throws, start=1):
        asked, made, problem = _throw(throw, f"{throw.thrown_mode}_{at}", note, given)
        questions += asked
        if made is None:
            return tuple(questions), None, problem
        faces.append(made[1])
    return tuple(questions), tuple(faces), ""


def _throw(
    probe: Throwing, mode: str, note: str, given: Mapping[str, Answer]
) -> tuple[tuple[Question, ...], tuple[Roll, tuple[int, ...]] | None, str]:
    """Replay `probe` against faces typed in `given` under keys that start with
    `mode`, adding boxes as the die explodes or calls for botch dice. `note` goes
    with the first."""
    questions: list[Question] = []
    faces: list[int] = []
    for _ in range(MOST_ENTERED_FACES + 1):
        step = probe.step(faces)
        if isinstance(step, Roll):
            return tuple(questions), (step, tuple(faces)), ""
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
    outcome: Telling
    #: What the roll is for and what each total would do.
    says: str = ""
    #: What to ask once it is made.
    then: Callable[[Applied], ActForm | None] = nothing_next

    def prepare(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Command] | Refused:
        with saga.snapshot():
            probe = entered_roll_probe(self.command, viewer, saga, catalog)
        if isinstance(probe, Refused):
            return probe

        def asks(given: Mapping[str, Answer]) -> Asked:
            questions, _, problem = _evaluate(probe, given)
            return Asked(questions=questions, about=self.says, problem=problem)

        def build(answers: Mapping[str, Answer]) -> Command:
            _, faces, problem = _evaluate(probe, answers)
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
            then=self.then,
        )

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Command] | None:
        made = self.prepare(saga, viewer, catalog)
        return None if isinstance(made, Refused) else made
