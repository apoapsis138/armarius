"""Entered dice: a source of chance that gives out the
faces a person read off their own d10s, in order, instead of rolling.

When a rule throws a die the person hasn't entered yet, the source stops
the roll with `NeedDie`, saying which die is needed and why ("Bero's
Defence: a 1: roll again and double"). The form asks for that one face and
plays the roll again from the start with the faces so far; the rules work
out doublings and botches from the faces as they always do (rules.dice;
DE pp. 7-8).

A rule's dice are d10s; other dice (`/roll 3d6`) are asked for face by
face (`other_dice_prompt`). A draw that is no die anyone throws (a tie
broken by chance) is settled at once, the same way every time.

Pattern: Strategy. A rule takes any source of chance; this one asks a
person where the usual one rolls. `RecordingDice` (a Decorator) wraps it
as it wraps any other, so the dice line sees entered dice like rolled ones.
"""

from __future__ import annotations

import copy
import random
from collections.abc import Callable, Sequence
from enum import StrEnum
from typing import Any

from . import at_table, dice_text, viewing
from .commands import Form
from .form_spec import DialogField, shown
from .markup import escape
from .models import Saga
from .recorded_dice import DrawnDice
from .rules import dice as dice_rules


class NeedDie(Exception):
    """A roll stopped for a die not yet entered: `label` is the roll
    ("Bero's Defence", "" when unnamed), `part` the throw's part in its die
    (rules.dice: "stress die", "a 1: roll again and double"), `botch_dice`
    how many botch dice a first 0 on a stress die calls for, and `why`
    says which die ("Bero's Defence: stress die")."""

    def __init__(self, label: str, part: str, botch_dice: int = 0) -> None:
        self.label = label
        self.part = part
        self.botch_dice = botch_dice
        self.why = f"{label}: {part}" if label else part
        super().__init__(self.why)


class EnteringDice(DrawnDice):
    """The faces entered so far (0-9 each), given out in order."""

    def __init__(self, faces: Sequence[int] = ()) -> None:
        super().__init__()
        self._faces = list(faces)
        self._given = 0
        self._label = ""
        self._why = "a die"
        self._botch_dice = 0

    def rolling(self, label: str) -> None:
        """The roll the next dice are for (rules.dice.rolling)."""
        self._label = label

    def throwing(self, throw: dice_rules.Throw) -> None:
        """The next throw's part in its die (rules.dice)."""
        self._why = throw.why

    def taking_botch_dice(self, count: int) -> None:
        """The botch dice the next stress die takes (rules.dice)."""
        self._botch_dice = count

    def randrange(self, start: int, stop: int | None = None, step: int = 1) -> int:
        if (start, stop, step) != (10, None, 1):
            return start if stop is not None else 0
        if self._given >= len(self._faces):
            raise NeedDie(self._label, self._why, self._botch_dice)
        face = self._faces[self._given]
        self._given += 1
        return face

    def unused(self) -> int:
        """How many of the faces entered were never asked for."""
        return len(self._faces) - self._given


# -- a command whose dice may be entered --


class WhoRolls(StrEnum):
    """Who rolls the saga's dice (Saga.who_rolls, saved as the value): the
    app; the app or the person, chosen for each roll; or the person, every
    die."""

    APP = "app"
    ALLOWED = "allowed"
    EVERY_DIE = "every"


APP_ROLLS = WhoRolls.APP
ALLOWED = WhoRolls.ALLOWED
EVERY_DIE = WhoRolls.EVERY_DIE
SETTINGS: list[tuple[str, str]] = [
    ("The app rolls", APP_ROLLS),
    ("Entered dice allowed", ALLOWED),
    ("Every die entered", EVERY_DIE),
]
#: Why it can't be changed from a Remote seat (ADR 0014).
HOST_ONLY = "Only the host changes who rolls the dice."

#: The Dice choice: the app rolls, or the person enters the dice.
ROLL = "roll"
ENTER = "enter"
DICE_OPTIONS = [("Roll for me", ROLL), ("I'll roll it", ENTER)]


def setting(saga: Saga) -> WhoRolls:
    """Who rolls the saga's dice (SETTINGS); the app for a value this
    version doesn't know."""
    try:
        return WhoRolls(saga.who_rolls)
    except ValueError:
        return APP_ROLLS


def offered(saga: Saga, *, seat_sends: bool = True) -> bool:
    """Whether dice may be entered here: the saga allows it, at a Remote
    seat too (it sends the faces to the host, protocol 5) unless
    `seat_sends` is False (a roll whose faces a seat never sends: a
    fight's, a season's advance)."""
    return setting(saga) != APP_ROLLS and (seat_sends or at_table.seat() is None)


def every(saga: Saga, *, seat_sends: bool = True) -> bool:
    """Whether every die is entered here: no Dice choice, always I'll
    roll it."""
    return offered(saga, seat_sends=seat_sends) and setting(saga) == EVERY_DIE


def dice_fields(
    saga: Saga, hint: str = "", *, seat_sends: bool = True
) -> list[DialogField]:
    """The Dice choice, while the saga allows entered dice and leaves the
    choice to each roll (none else)."""
    if not offered(saga, seat_sends=seat_sends) or every(saga, seat_sends=seat_sends):
        return []
    return [
        DialogField(
            "dice",
            "Dice",
            "select",
            ROLL,
            options=DICE_OPTIONS,
            hint=hint
            or "I'll roll it asks for each die in turn, saying whose roll it "
            "is and why.",
        )
    ]


def chosen(saga: Saga, values: dict[str, Any], *, seat_sends: bool = True) -> bool:
    """Whether the person rolls this one: every die is entered, or the
    form's Dice says I'll roll it."""
    return every(saga, seat_sends=seat_sends) or (
        offered(saga, seat_sends=seat_sends) and values.get("dice") == ENTER
    )


def enterer() -> str:
    """Who enters dice on this copy: the player signed in, else the
    storyguide."""
    viewer = viewing.current()
    return viewer.player.name if viewer.player is not None else "the storyguide"


def mark() -> str:
    """The mark a line with an entered die ends with: who entered it."""
    return dice_text.entered_mark(enterer())


#: The mark of a die the app rolled under Every die entered (Advance
#: Season's Let the app roll the rest this time).
APP_MARK = "(rolled by the app)"


def marked(said: str, entered: bool, *, by_app: bool = False) -> str:
    """A dice line, marked with who entered its dice when they were, and
    that the app rolled some when, under Every die entered, it did."""
    if not said:
        return said
    marks = [*([mark()] if entered else []), *([APP_MARK] if by_app else [])]
    return " ".join([said, *marks])


class Gone(ValueError):
    """What a roll was for was deleted while its dice were entered."""


#: What a roll whose record is gone says.
GONE = "What this roll was for is gone: nothing was rolled."


def found[R](record: R | None) -> R:
    """`record`, looked up afresh on the saga a roll is played on; Gone
    if it was deleted while the dice were entered."""
    if record is None:
        raise Gone(GONE)
    return record


def place(records: Sequence[object], record: object) -> int:
    """Where `record` itself is in `records` (not an equal one): looked up
    afresh for each try, since the list may change while dice are entered.
    Gone if it isn't there any more."""
    for i, found in enumerate(records):
        if found is record:
            return i
    raise Gone(GONE)


def entered(
    saga: Saga,
    where: str,
    trial: Callable[[Saga, random.Random], object],
    play: Callable[[random.Random], Any],
    faces: tuple[int, ...] = (),
) -> Any:
    """Play with the dice a person enters (ADR 0032): `trial` is played on
    a copy of the saga with the faces so far, and each die it lacks is
    asked for in turn; once it needs none, `play` plays it for real with
    them. The saga changes only then, so stopping part way leaves it as it
    was. `where` (the fight, the siege) heads each prompt's hint."""
    try:
        trial(copy.deepcopy(saga), EnteringDice(faces))
    except NeedDie as need:
        return die_prompt(
            where,
            need.why,
            lambda face: entered(saga, where, trial, play, (*faces, face)),
        )
    return play(EnteringDice(faces))


def _box(
    key: str, label: str, hint: str = "", required: bool = True, **shown: Any
) -> DialogField:
    """A box for one d10's face as read: a whole number, 0 to 9."""
    return DialogField(
        key,
        escape(label[:1].upper() + label[1:]),
        "optint",
        None,
        required=required,
        hint=hint,
        **shown,
    )


def faces_problem(
    form_fields: Sequence[DialogField], values: dict[str, Any]
) -> str | None:
    """Why the faces typed can't be a d10's (None when they can); a box
    the form hides doesn't count."""
    for spec in form_fields:
        if not shown(spec, values):
            continue
        face = values.get(spec.key)
        if isinstance(face, int) and not 0 <= face <= 9:
            return f"A d10's face is 0 to 9: {spec.label} is {face}."
    return None


def die_prompt(where: str, why: str, then: Callable[[int], Any]) -> Form:
    """Ask for one d10's face, as read (0 to 9), for `why` ("Bero's
    Defence: stress die"); `then` gets the face. A fight asks die by die."""
    boxes = [
        _box(
            "face",
            "Face",
            f"{escape(where)}: the face your d10 shows, 0 to 9 (a 0 is a 0: "
            "it may call for botch dice).",
        )
    ]
    return Form(
        escape(why),
        lambda: boxes,
        lambda values: then(int(values["face"])),
        validate=lambda values: faces_problem(boxes, values),
        save_label="Enter",
        help_id="entered-dice",
    )


#: The most 1s in a row one prompt has boxes for; a longer run is asked
#: on in the next.
AGAIN_BOXES = 3


def die_boxes(
    where: str,
    part: str,
    botch_dice: int,
    key: Callable[[str], str],
    shown: Callable[[dict[str, Any]], bool] | None = None,
    required: bool = True,
) -> list[DialogField]:
    """The growing boxes for one whole die whose first throw is `part`
    (rules.dice), face by face as read (0 to 9): a box for that throw,
    and, shown as the faces are typed, a box for each throw the rules then
    call for (DE p. 7): after a stress die's 1, the next throw; after its
    first 0, `botch_dice` botch dice (none: the 0 is just 0). `key` names
    each box's field from its own name ("face", "again_1", "botch_1"), so
    one form can hold several dice; `shown`, if given, must hold too.
    Not `required`, a box may be left empty (the form's own check says
    when it may)."""
    grows = part in (dice_rules.STRESS, dice_rules.AGAIN)
    botches = botch_dice if part == dice_rules.STRESS else 0

    def also(values: dict[str, Any]) -> bool:
        return shown is None or shown(values)

    def ones(values: dict[str, Any], upto: int) -> bool:
        """Whether every face before again box `upto` is a 1."""
        keys = ["face", *(f"again_{i}" for i in range(1, upto))]
        return also(values) and all(values.get(key(k)) == 1 for k in keys)

    boxes = [
        _box(
            key("face"),
            part,
            f"{escape(where)}: the face your d10 shows, 0 to 9, as you read it.",
            required,
            **({"show_if": also} if shown is not None else {}),
        )
    ]
    if grows:
        boxes += [
            _box(
                key(f"again_{i}"),
                dice_rules.AGAIN,
                required=required,
                show_if=lambda values, i=i: ones(values, i),
            )
            for i in range(1, AGAIN_BOXES + 1)
        ]
    boxes += [
        _box(
            key(f"botch_{i}"),
            dice_rules.botch_why(i, botches),
            required=required,
            show_if=lambda values: also(values) and values.get(key("face")) == 0,
        )
        for i in range(1, botches + 1)
    ]
    return boxes


def die_faces(
    values: dict[str, Any],
    part: str,
    botch_dice: int,
    key: Callable[[str], str],
) -> tuple[int, ...]:
    """The faces typed into `die_boxes`' boxes, in the order thrown, up to
    the first box left empty (the dice after it are the app's)."""
    botches = botch_dice if part == dice_rules.STRESS else 0
    if values.get(key("face")) is None:
        return ()
    found = [int(values[key("face")])]
    for i in range(1, AGAIN_BOXES + 1):
        if found[-1] != 1 or values.get(key(f"again_{i}")) is None:
            break
        found.append(int(values[key(f"again_{i}")]))
    if found[0] == 0:
        for i in range(1, botches + 1):
            if values.get(key(f"botch_{i}")) is None:
                break
            found.append(int(values[key(f"botch_{i}")]))
    return tuple(found)


def other_dice_prompt(
    title: str, count: int, sides: int, then: Callable[[tuple[int, ...]], Any]
) -> Form:
    """Ask for `count` other dice of `sides` sides (`/roll 3d6`), a box
    for each face as read, 1 to `sides`; `then` gets the faces in order."""
    boxes = [
        DialogField(
            f"face_{i}",
            f"Die {i}" if count > 1 else "Face",
            "optint",
            None,
            required=True,
            hint=f"The face your d{sides} shows, 1 to {sides}." if i == 1 else "",
        )
        for i in range(1, count + 1)
    ]

    def problem(values: dict[str, Any]) -> str | None:
        for spec in boxes:
            face = values.get(spec.key)
            if isinstance(face, int) and not 1 <= face <= sides:
                return f"A d{sides}'s face is 1 to {sides}: {spec.label} is {face}."
        return None

    return Form(
        escape(title),
        lambda: boxes,
        lambda values: then(tuple(int(values[b.key]) for b in boxes)),
        validate=problem,
        save_label="Enter",
        help_id="entered-dice",
    )


def roll_prompt(
    where: str, need: NeedDie, then: Callable[[tuple[int, ...]], Any]
) -> Form:
    """Ask for the whole die `need` stopped the roll for, with its growing
    boxes (die_boxes): as many botch dice as `need` says. `then` gets the
    faces in the order thrown."""
    boxes = die_boxes(where, need.part, need.botch_dice, str)

    def faces(values: dict[str, Any]) -> tuple[int, ...]:
        return die_faces(values, need.part, need.botch_dice, str)

    return Form(
        escape(need.label or where),
        lambda: boxes,
        lambda values: then(faces(values)),
        validate=lambda values: faces_problem(boxes, values),
        save_label="Enter",
        help_id="entered-dice",
    )
