"""Advance Season's dice, entered (ADR 0032): while the saga allows entered
dice, Advance Season asks "Enter any dice this season?". On yes it plays
the season on a copy of the saga to find every roll it will make (each
plan's, the aging rolls, Twilight), and shows them in one table: a row per
roll naming whose it is and why, each "Roll for me" or "I'll roll it" with
its growing boxes (entered_dice.die_boxes), and "Set all" over them. The
rolls those dice bring (a Crisis after an aging roll, a lab botch's
Twilight) come as a further table, until none are left; the season is
then played once, for real, with every face.

A die is known by its roll's label and its place among that roll's dice
("Tiberius's aging roll", the first), so the play finds the faces the
table gave it even when the rules between ask other things first. A die
the copy never threw (one a later question brings) is rolled.

Pattern: Strategy per row (each row's die comes from the person or from
the app), with a Decorator over the season's source (`SeasonDice`) that
serves the faces and finds the rolls still needed.
"""

from __future__ import annotations

import copy
import random
import re
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from typing import Any

from .. import entered_dice, seasons, world_turns
from ..commands import Answer, Confirm, Form
from ..form_spec import DialogField
from ..markup import escape
from ..models import Saga, SeasonPlan
from ..recorded_dice import DrawnDice
from ..rules import dice as dice_rules

#: A die: its roll's label and its place among that roll's dice.
Key = tuple[str, int]

QUESTION = "Enter any dice this season?"
#: What a die nothing named is for.
UNNAMED = "Another roll this season"
#: Set all's choices: each row as it says, or every row the one way.
SET_ALL = "set_all"
EACH = "each"
#: Under Every die entered, the season's remaining dice to the app.
APP_REST = "app_rest"
HELP_ID = "advance-season-dice"
#: The faces a copy is played with for a die not yet known: neither a 1
#: nor a 0, so the die ends there, and far apart, so a roll whose
#: following dice hang on it shows up as different in the two plays.
_LOW, _HIGH = 2, 9


@dataclass(frozen=True)
class Row:
    """A die the season will throw and no one has given yet: `part` is its
    first throw's part in it (rules.dice: "stress die", or "a 1: roll again
    and double" for one whose entered faces ran out), and `botch_dice`
    how many botch dice a first 0 on a stress die takes."""

    key: Key
    part: str
    botch_dice: int = 0

    @property
    def label(self) -> str:
        return self.key[0] or UNNAMED

    @property
    def why(self) -> str:
        """Whose roll and why ("Tiberius's aging roll: stress die"); a
        roll's later dice say which they are ("..., die 2: stress die")."""
        place = self.key[1]
        return f"{self.label}{f', die {place + 1}' if place else ''}: {self.part}"


class Faces:
    """The season's faces so far, by die: entered by a person, or rolled
    by the app (`app`) for the dice left to it."""

    def __init__(self, app: random.Random, *, every: bool = False) -> None:
        self.app = app
        #: Draws that are no die anyone throws (a choice, a shuffle) come
        #: from this seed, the same in every play of the season.
        self.seed = app.randrange(1 << 30)
        self.faces: dict[Key, list[int]] = {}
        self.entered: set[Key] = set()
        self.rolled: set[Key] = set()
        #: Every die entered: each row is the person's, and a die the app
        #: rolls is one marked rolled by the app.
        self.every = every
        #: Let the app roll the rest this time: no more tables.
        self.app_rest = False

    def give(self, row: Row, faces: Sequence[int] | None) -> None:
        """`row`'s die: the faces entered for it, or None for the app to
        roll it."""
        if faces is None:
            self.rolled.add(row.key)
            return
        self.faces.setdefault(row.key, []).extend(faces)
        self.entered.add(row.key)


def _continues(part: str) -> bool:
    """Whether a throw is part of the die before it (a 1's next throw, a
    first 0's botch dice) rather than a new die."""
    return (
        part == dice_rules.AGAIN
        or part.startswith("a 0:")
        or (part.startswith("botch die ") and not part.startswith("botch die 1 "))
    )


class SeasonDice(DrawnDice):
    """The season's source of chance once dice may be entered: each die
    thrown is served from `faces`. A die not known yet is rolled by the
    app in the real play (`trial` None); in a play on a copy it is noted
    as `needed` and given `trial`'s face for now. `entered` counts the
    entered faces given out, for the lines' marks (seasons.chance)."""

    def __init__(self, faces: Faces, trial: int | None = None) -> None:
        super().__init__()
        self._faces = faces
        self._trial = trial
        self._others = random.Random(faces.seed)
        self.label = ""
        self._part = ""
        self._botch_dice = 0
        self._counts: dict[str, int] = {}
        self._key: Key | None = None
        self._at = 0
        self.needed: list[Row] = []
        self.entered = 0
        #: Under Every die entered, the app's faces given out (seasons.chance).
        self.app_rolled = 0

    def rolling(self, label: str) -> None:
        self.label = label

    def throwing(self, why: str) -> None:
        self._part = why

    def taking_botch_dice(self, count: int) -> None:
        self._botch_dice = count

    def randrange(self, start: int, stop: int | None = None, step: int = 1) -> int:
        part, self._part = self._part, ""
        if not part or (start, stop, step) != (10, None, 1):
            return self._others.randrange(start, stop, step)
        if self._key is None or not _continues(part):
            count = self._counts.get(self.label, 0)
            self._counts[self.label] = count + 1
            self._key, self._at = (self.label, count), 0
        key, at = self._key, self._at
        self._at += 1
        known = self._faces.faces.get(key, [])
        if at < len(known):
            if key in self._faces.entered:
                self.entered += 1
            elif self._faces.every:
                self.app_rolled += 1
            return known[at]
        if self._trial is None or key in self._faces.rolled:
            face = self._faces.app.randrange(10)
            self._faces.faces.setdefault(key, []).append(face)
            if self._faces.every:
                self.app_rolled += 1
            return face
        if all(row.key != key for row in self.needed):
            botch_dice = self._botch_dice if part == dice_rules.STRESS else 0
            self.needed.append(Row(key, part, botch_dice))
        return self._trial


#: Plays the season on a copy with the source given.
Trial = Callable[[random.Random], object]
#: Goes on with the season, given the factory its dice come from.
Then = Callable[[Callable[[], random.Random]], Any]


def season_trial(
    saga: Saga,
    secured: dict[str, bool],
    gathered: Collection[str],
    lost: tuple[SeasonPlan, ...],
) -> Trial:
    """The season as Advance Season will play it (seasons.resolve, the
    world's turn, seasons.finish_season), played on a copy of the saga."""

    def play(dice: random.Random) -> None:
        copied, lost_copied = copy.deepcopy((saga, lost))
        gone = {p.character_id for p in lost_copied}
        worked = [
            o for o in seasons.resolve(copied, dice) if o.character_id not in gone
        ]
        with_label(world_turns.season_proposals, WORLD)(copied, dice)
        dice_rules.rolling(dice, END)
        seasons.finish_season(
            copied, worked, secured, dice, lost=lost_copied, gathered=gathered
        )

    return play


#: What the dice of the world's turn and of the season's end are for.
WORLD = "The season's events"
END = "The season's end"
SETTLING = "Experiment results"


def with_label(
    run: Callable[[Saga, random.Random], Any], label: str
) -> Callable[[Saga, random.Random], Any]:
    """`run`, its dice named `label`."""

    def named(saga: Saga, rng: random.Random) -> Any:
        dice_rules.rolling(rng, label)
        return run(saga, rng)

    return named


def labelled(
    rng: Callable[[], random.Random], label: str
) -> Callable[[], random.Random]:
    """A factory of sources whose dice are named `label`."""

    def make() -> random.Random:
        found = rng()
        dice_rules.rolling(found, label)
        return found

    return make


def needed(faces: Faces, trial: Trial) -> list[Row]:
    """The dice the season will throw that no one has given yet and that
    don't hang on any other still to be given: those the copy throws both
    with a low and a high face for each unknown die. With none in the
    low play, the high one isn't played."""
    low, high = SeasonDice(faces, _LOW), SeasonDice(faces, _HIGH)
    trial(low)
    if not low.needed:
        return []
    trial(high)
    # The same die in both: its place, and its kind (a stress die, or a
    # botch die after a 0), may each hang on a die still unknown.
    both = set(high.needed)
    return [row for row in low.needed if row in both]


def ask(trial: Trial, then: Then, rng: Callable[[], random.Random]) -> Confirm:
    """Enter any dice this season? Yes: the table, then the season played
    with its faces; The app rolls them: the season as ever; No: the date
    stays."""
    return Confirm(
        QUESTION,
        lambda: _next(Faces(rng()), trial, then, first=True),
        yes_label="Enter dice",
        title="The Season's Dice",
        others=(Answer("The app rolls them", lambda: then(rng)),),
    )


def every_die(trial: Trial, then: Then, rng: Callable[[], random.Random]) -> Any:
    """Under Every die entered: no question, straight to the table, each
    row the person's."""
    return _next(Faces(rng(), every=True), trial, then, first=True)


def _next(faces: Faces, trial: Trial, then: Then, first: bool = False) -> Any:
    rows = [] if faces.app_rest else needed(faces, trial)
    if not rows:
        dice = SeasonDice(faces)
        return then(lambda: dice)
    return table(rows, faces, lambda: _next(faces, trial, then), first)


def _key(index: int, die: int = 0) -> Callable[[str], str]:
    """Row `index`'s name for a box of its `die`th die ("face" ->
    "face_2", or "face_2_1" for its second)."""

    def name(box: str) -> str:
        head, _, tail = box.partition("_")
        return (
            f"{head}_{index}"
            + (f"_{tail}" if tail else "")
            + (f"_{die}" if die else "")
        )

    return name


#: A roll of botch dice alone (an unsafe laboratory's, DE p. 288): its
#: first die's part, and how many there are.
_LONE_BOTCH = re.compile(r"botch die 1 of (\d+)")


def _dice(row: Row) -> list[tuple[str, int]]:
    """Each die a row asks for, as (part, botch dice): one, or every
    botch die of a roll of botch dice alone."""
    lone = _LONE_BOTCH.fullmatch(row.part)
    if lone is None:
        return [(row.part, row.botch_dice)]
    count = int(lone[1])
    return [(row.part, 0)] + [
        (f"botch die {i} of {count}", 0) for i in range(2, count + 1)
    ]


def _entering(values: dict[str, Any], index: int, every: bool = False) -> bool:
    if every:
        return not values.get(APP_REST)
    chosen = values.get(SET_ALL, EACH)
    return chosen == entered_dice.ENTER or (
        chosen == EACH and values.get(f"dice_{index}") == entered_dice.ENTER
    )


def _choices(every: bool) -> list[DialogField]:
    """Over the rows: Set all, or under Every die entered the one way out,
    Let the app roll the rest this time."""
    if every:
        return [
            DialogField(
                APP_REST,
                "Let the app roll the rest this time",
                "check",
                False,
                hint="This season's dice still to come, these and any they "
                "bring, are rolled by the app and marked so.",
            )
        ]
    return [
        DialogField(
            SET_ALL,
            "Set all",
            "select",
            EACH,
            options=[
                ("Row by row", EACH),
                ("Roll for me, every row", entered_dice.ROLL),
                ("I'll roll every one", entered_dice.ENTER),
            ],
        )
    ]


def _lead(first: bool, every: bool) -> str:
    if not first:
        return "The dice you gave bring these rolls too."
    if every:
        return (
            "Each roll the season will make, whose it is and why, with the "
            "faces you throw for it."
        )
    return (
        "Each roll the season will make, whose it is and why. Roll for me "
        "leaves the die to the app; I'll roll it asks for the faces you throw."
    )


def table(
    rows: Sequence[Row], faces: Faces, then: Callable[[], Any], first: bool = True
) -> Form:
    """One table of `rows`: each Roll for me or I'll roll it, with its
    growing boxes, and Set all over them; under Every die entered each
    row's boxes alone, and Let the app roll the rest this time. Saved,
    each row's die is given (`faces`) and `then` runs."""
    every = faces.every
    fields = [DialogField("_lead", "", "info", _lead(first, every)), *_choices(every)]
    boxes: list[DialogField] = []
    for index, row in enumerate(rows):
        fields.append(DialogField(f"_row_{index}", "", "info", escape(row.why)))
        if not every:
            fields.append(
                DialogField(
                    f"dice_{index}",
                    "Dice",
                    "select",
                    entered_dice.ROLL,
                    options=[
                        ("Roll for me", entered_dice.ROLL),
                        ("I'll roll it", entered_dice.ENTER),
                    ],
                    show_if=lambda values: values.get(SET_ALL, EACH) == EACH,
                )
            )
        for die, (part, botch_dice) in enumerate(_dice(row)):
            found = entered_dice.die_boxes(
                row.label,
                part,
                botch_dice,
                _key(index, die),
                lambda values, index=index: _entering(values, index, every),
            )
            boxes += found
            fields += found

    def apply(values: dict[str, Any]) -> Any:
        if every and values.get(APP_REST):
            faces.app_rest = True
        for index, row in enumerate(rows):
            if not _entering(values, index, every):
                faces.give(row, None)
                continue
            faces.give(
                row,
                [
                    face
                    for die, (part, botch_dice) in enumerate(_dice(row))
                    for face in entered_dice.die_faces(
                        values, part, botch_dice, _key(index, die)
                    )
                ],
            )
        return then()

    return Form(
        "The Season's Dice" if first else "More Dice This Season",
        lambda: fields,
        apply,
        validate=lambda values: entered_dice.faces_problem(boxes, values),
        save_label="Continue",
        help_id=HELP_ID,
    )
