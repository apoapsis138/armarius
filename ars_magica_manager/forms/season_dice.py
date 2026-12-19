"""Advance Season's dice, entered (ADR 0032): while the saga allows entered
dice, Advance Season asks "Enter any dice this season?". On yes it plays
the season on a copy of the saga to find every roll it will make (each
plan's, the aging rolls, Twilight), and shows them in one table: a row per
roll naming whose it is and why, each "Roll for me" or "I'll roll it" with
its growing boxes (entered_dice.die_boxes), and "Set all" over them. The
rolls those dice bring (a Crisis after an aging roll, a lab botch's
Twilight) come as a further table, until none are left; the season is
then played once, for real, with every face.

The same table takes another run of rolls on the one wrapper (`tabled`,
handed the wrapper's trial and real play): pre-play aging's years, the
Grogs Aging Chart's decades. Its windows say what it is for (`Words`).

A die is known by its roll's label and its place among that roll's dice
("Tiberius's aging roll", the first), so the play finds the faces the
table gave it even when the rules between ask other things first. A die
the copy never threw (one a later question brings) is rolled.

Pattern: Strategy per row (each row's die comes from the person or from
the app), with a Decorator over the season's source (`SeasonDice`) that
serves the faces and finds the rolls still needed.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from typing import Any

from .. import entered_dice, seasons, world_turns
from ..commands import Answer, Confirm, Form
from ..commands import Then as FollowOn
from ..form_spec import DialogField, shown
from ..markup import escape
from ..models import Saga, SeasonPlan
from ..recorded_dice import DrawnDice
from ..rules import dice as dice_rules
from ..seasons import projection
from ..table_rolls import Tabled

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
class Words:
    """What a table of dice is for, as its windows say it: its first
    window's title and a further one's (`more`), the rolls' whole
    ("the season": "Each roll the season will make"), where the dice
    still to come are ("this season"), its help topic, and why typed
    faces may not have gone to their dice (`changed`, astray_note)."""

    title: str
    more: str
    whole: str
    still: str
    help_id: str
    changed: str


SEASON = Words(
    title="The Season's Dice",
    more="More Dice This Season",
    whole="the season",
    still="this season",
    help_id=HELP_ID,
    changed="The season's choices changed which dice were thrown, so some "
    "faces you gave may have gone to another die",
)


@dataclass(frozen=True)
class Row:
    """A die the season will throw and no one has given yet: `part` is its
    first throw's part in it (rules.dice: "stress die", or "a 1: roll again
    and double" for one whose entered faces ran out), and `botch_dice`
    how many botch dice a first 0 on a stress die takes, or, when `alone`,
    how many botch dice a roll of botch dice alone throws (an unsafe
    laboratory's, DE p. 288), `part` its first."""

    key: Key
    part: str
    botch_dice: int = 0
    alone: bool = False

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

    def __init__(
        self, app: random.Random, *, every: bool = False, asked: bool = True
    ) -> None:
        self.app = app
        #: Draws that are no die anyone throws (a choice, a shuffle) come
        #: from this seed, the same in every play of the season.
        self.seed = app.randrange(1 << 30)
        self.faces: dict[Key, list[int]] = {}
        #: The dice whose faces a person typed, with how many they typed.
        self.typed: dict[Key, int] = {}
        self.rolled: set[Key] = set()
        #: Every die entered: each row is the person's, and a die the app
        #: rolls is one marked rolled by the app.
        self.every = every
        #: Whether "Enter any dice this season?" has already been asked.
        self.asked = asked
        #: Let the app roll the rest this time: no more tables.
        self.app_rest = False

    def give(self, row: Row, faces: Sequence[int] | None) -> None:
        """`row`'s die: the faces entered for it, or None for the app to
        roll it."""
        if faces is None:
            self.rolled.add(row.key)
            return
        self.faces.setdefault(row.key, []).extend(faces)
        self.typed[row.key] = self.typed.get(row.key, 0) + len(faces)


class SeasonDice(DrawnDice):
    """The season's source of chance once dice may be entered: each die
    thrown is served from `faces`. A die not known yet is rolled by the
    app in the real play (`trial` None); in a play on a copy it is noted
    as `needed` and given `trial`'s face for now. It counts the entered
    faces it gives out (`entered_count`), and under Every die entered the
    app's (`app_rolled`), for the lines' marks (seasons.chance.Counting).

    A die is known by its roll's label and its place among that roll's
    dice, so a real play that throws a different number of dice under a
    roll than the copy did hands its typed faces to the wrong dice: the
    play notes those rolls (`astray`) for Advance Season to tell."""

    def __init__(self, faces: Faces, trial: int | None = None) -> None:
        super().__init__()
        self._faces = faces
        self._trial = trial
        self._others = random.Random(faces.seed)
        self.label = ""
        self._throw: dice_rules.Throw | None = None
        self._botch_dice = 0
        self._counts: dict[str, int] = {}
        self._key: Key | None = None
        self._at = 0
        self._needed: dict[Key, Row] = {}
        self.entered_count = 0
        self.app_rolled = 0
        self._served: dict[Key, int] = {}
        self._strays: dict[str, None] = {}

    @property
    def needed(self) -> list[Row]:
        """The dice not known yet that a play on a copy threw, in order."""
        return list(self._needed.values())

    @property
    def threw(self) -> bool:
        """Whether the play threw any die at all."""
        return bool(self._counts)

    def trial_from_here(self, face: int) -> SeasonDice:
        dice = SeasonDice(self._faces, face)
        dice._others.setstate(self._others.getstate())
        dice.label = self.label
        dice._counts = self._counts.copy()
        return dice

    def continue_with(self, trial: Trial, then: Callable[[], Any]) -> Any:
        if not self._faces.asked:
            rows = [] if self._faces.app_rest else needed(self._faces, trial, self)
            if not rows:
                return then()

            def app_rolls() -> Any:
                self._faces.asked = True
                self._faces.app_rest = True
                return then()

            def enter() -> Any:
                self._faces.asked = True
                return table(
                    rows,
                    self._faces,
                    lambda: _next(self._faces, trial, lambda _: then(), after=self),
                    first=True,
                )

            return Confirm(
                QUESTION,
                enter,
                yes_label="Enter dice",
                title="The Season's Dice",
                others=(Answer("The app rolls them", app_rolls),),
            )
        return _next(self._faces, trial, lambda _: then(), after=self)

    def astray(self) -> list[str]:
        """The rolls whose typed faces the real play didn't throw as the
        copy did (fewer dice, or more), so some went to another die."""
        unused = (
            key[0]
            for key, count in self._faces.typed.items()
            if self._served.get(key, 0) < count
        )
        found = {**self._strays, **dict.fromkeys(unused)}
        return [label or UNNAMED for label in found]

    def rolling(self, label: str) -> None:
        self.label = label

    def throwing(self, throw: dice_rules.Throw) -> None:
        self._throw = throw

    def taking_botch_dice(self, count: int) -> None:
        self._botch_dice = count

    def randrange(self, start: int, stop: int | None = None, step: int = 1) -> int:
        throw, self._throw = self._throw, None
        if throw is None or (start, stop, step) != (10, None, 1):
            return self._others.randrange(start, stop, step)
        if self._key is None or not throw.continues:
            count = self._counts.get(self.label, 0)
            self._counts[self.label] = count + 1
            self._key, self._at = (self.label, count), 0
        key, at = self._key, self._at
        self._at += 1
        known = self._faces.faces.get(key, [])
        by_app = at >= len(known)
        if by_app:
            if self._trial is not None and key not in self._faces.rolled:
                self._need(key, throw)
                return self._trial
            if not known and self._typed_under(key[0]):
                # A die the copy never threw, under a roll whose dice were
                # typed: the real play threw that roll's dice otherwise.
                self._strays[key[0]] = None
            known = self._faces.faces.setdefault(key, [])
            known.append(self._faces.app.randrange(10))
        if key in self._faces.typed and not by_app:
            self._served[key] = self._served.get(key, 0) + 1
            self.entered_count += 1
        elif self._faces.every:
            self.app_rolled += 1
        return known[at]

    def _typed_under(self, label: str) -> bool:
        return any(key[0] == label for key in self._faces.typed)

    def _need(self, key: Key, throw: dice_rules.Throw) -> None:
        if key in self._needed:
            return
        if throw.botch_dice_alone:
            row = Row(key, throw.why, throw.botch_dice_alone, alone=True)
        else:
            stress = throw.why == dice_rules.STRESS
            row = Row(key, throw.why, self._botch_dice if stress else 0)
        self._needed[key] = row


def astray_note(rng: random.Random, words: Words = SEASON) -> str:
    """What the played season (or other run of rolls, `words`) says when
    typed faces went astray (see SeasonDice): which rolls to check against
    the faces given. Nothing for any other source, or when every face went
    to its own die."""
    if not isinstance(rng, SeasonDice) or not (rolls := rng.astray()):
        return ""
    return f" {words.changed}: check {', '.join(rolls)} in the Diary."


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
    world's turn, seasons.finish_season), played on a copy of the saga.
    When Warping is held for the player, the trial stops before the
    choice. The chosen path is tried from that point in the real season."""

    def play(dice: random.Random) -> None:
        # A fresh copy per try, by the projection's quicker pickle copy.
        copied, lost_copied = projection.copied((saga, lost))
        gone = {p.character_id for p in lost_copied}
        worked = [
            o for o in seasons.resolve(copied, dice) if o.character_id not in gone
        ]
        world_turns.season_proposals(copied, named(dice, WORLD))
        end = named(dice, END)
        playing = seasons.start_season(
            copied, worked, secured, end, lost=lost_copied, gathered=gathered
        )
        if not playing.held:
            playing.rest()

    return play


#: What the dice of the world's turn and of the season's end are for.
WORLD = "The season's events"
END = "The season's end"
SETTLING = "Experiment results"


def named(rng: random.Random, label: str) -> random.Random:
    """`rng`, the dice it gives out next named `label` if it listens."""
    dice_rules.rolling(rng, label)
    return rng


def needed(faces: Faces, trial: Trial, after: SeasonDice | None = None) -> list[Row]:
    """The dice the season will throw that no one has given yet and that
    don't hang on any other still to be given: those the copy throws both
    with a low and a high face for each unknown die. With none in the
    low play, the high one isn't played."""
    if after is None:
        low, high = SeasonDice(faces, _LOW), SeasonDice(faces, _HIGH)
    else:
        low, high = after.trial_from_here(_LOW), after.trial_from_here(_HIGH)
    trial(low)
    if not low.needed:
        return []
    trial(high)
    # The same die in both: its place, and its kind (a stress die, or a
    # botch die after a 0), may each hang on a die still unknown.
    both = set(high.needed)
    return [row for row in low.needed if row in both]


def ask(trial: Trial, then: Then, rng: Callable[[], random.Random]) -> Any:
    """Enter any dice this season? Enter dice: the table, then the season
    played with its faces; The app rolls them: the season as ever; Cancel:
    the date stays. A season that throws no dice isn't asked about them."""
    faces = Faces(rng())
    rows = needed(faces, trial)
    if not rows:
        faces.asked = False
        dice = SeasonDice(faces)
        return then(lambda: dice)
    return Confirm(
        QUESTION,
        lambda: table(rows, faces, lambda: _next(faces, trial, then)),
        yes_label="Enter dice",
        title="The Season's Dice",
        others=(Answer("The app rolls them", lambda: then(rng)),),
    )


def every_die(trial: Trial, then: Then, rng: Callable[[], random.Random]) -> Any:
    """Under Every die entered: no question, straight to the table, each
    row the person's."""
    return entering(trial, then, rng, every=True)


def entering(
    trial: Trial,
    then: Then,
    rng: Callable[[], random.Random],
    *,
    every: bool,
    words: Words = SEASON,
) -> Any:
    """Straight to the table, with no question: each row Roll for me or
    I'll roll it, or under Every die entered (`every`) each the person's;
    then the rolls those dice bring, until none are left, then `then`."""
    return _next(Faces(rng(), every=every), trial, then, first=True, words=words)


def tabled(words: Words) -> Callable[[Tabled], Any]:
    """I'll roll it for a run of rolls on the one wrapper: this table, a
    row a die, the rolls those dice bring following on; then the run
    played once, for real, with every face. Such a run (aging) makes no
    choices, but rolls made elsewhere while the dice were typed leave
    faces unused: a run that still threw dice then says which rolls to
    check (`astray_note`)."""

    def ask(roll: Tabled) -> Any:
        def played(dice: Callable[[], random.Random]) -> Any:
            rng = dice()
            result = roll.play(rng)
            thrown = isinstance(rng, SeasonDice) and rng.threw
            note = astray_note(rng, words) if thrown else ""
            if note and isinstance(result, list):
                return [*result, note.strip()]
            if note and isinstance(result, FollowOn):
                return result.telling(escape(note.strip()))
            return result

        return entering(roll.trial, played, roll.source, every=roll.every, words=words)

    return ask


def _next(
    faces: Faces,
    trial: Trial,
    then: Then,
    first: bool = False,
    words: Words = SEASON,
    *,
    after: SeasonDice | None = None,
) -> Any:
    rows = [] if faces.app_rest else needed(faces, trial, after)
    if not rows:
        dice = after if after is not None else SeasonDice(faces)
        return then(lambda: dice)
    return table(
        rows,
        faces,
        lambda: _next(faces, trial, then, words=words, after=after),
        first,
        words,
    )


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


def _dice(row: Row) -> list[tuple[str, int]]:
    """Each die a row asks for, as (part, botch dice): one, or every
    botch die of a roll of botch dice alone."""
    if not row.alone:
        return [(row.part, row.botch_dice)]
    count = row.botch_dice
    return [(row.part, 0)] + [
        (dice_rules.lone_botch_why(i, count), 0) for i in range(2, count + 1)
    ]


def _entering(values: dict[str, Any], index: int) -> bool:
    """Whether row `index` is I'll roll it (Entered dice allowed)."""
    chosen = values.get(SET_ALL, EACH)
    return chosen == entered_dice.ENTER or (
        chosen == EACH and values.get(f"dice_{index}") == entered_dice.ENTER
    )


def _choices(every: bool, words: Words) -> list[DialogField]:
    """Over the rows: Set all, or under Every die entered the one way out,
    Let the app roll the rest this time."""
    if every:
        return [
            DialogField(
                APP_REST,
                "Let the app roll the rest this time",
                "check",
                False,
                hint="The faces typed here are kept; a row left empty, and "
                f"any die still to come {words.still}, is rolled by the app "
                "and marked so.",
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


def _lead(first: bool, every: bool, words: Words) -> str:
    if not first:
        return "The dice you gave bring these rolls too."
    if every:
        return (
            f"Each roll {words.whole} will make, whose it is and why, with the "
            "faces you throw for it."
        )
    return (
        f"Each roll {words.whole} will make, whose it is and why. Roll for me "
        "leaves the die to the app; I'll roll it asks for the faces you throw."
    )


def table(
    rows: Sequence[Row],
    faces: Faces,
    then: Callable[[], Any],
    first: bool = True,
    words: Words = SEASON,
) -> Form:
    """One table of `rows`: each Roll for me or I'll roll it, with its
    growing boxes, and Set all over them; under Every die entered each
    row's boxes alone, and Let the app roll the rest this time. Saved,
    each row's die is given (`faces`) and `then` runs."""
    every = faces.every
    fields = [
        DialogField("_lead", "", "info", _lead(first, every, words)),
        *_choices(every, words),
    ]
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
                    options=entered_dice.DICE_OPTIONS,
                    show_if=lambda values: values.get(SET_ALL, EACH) == EACH,
                )
            )
        for die, (part, botch_dice) in enumerate(_dice(row)):
            # Under Every die entered the boxes stay when the rest goes to
            # the app: what is typed is kept, an empty box is the app's.
            found = entered_dice.die_boxes(
                row.label,
                part,
                botch_dice,
                _key(index, die),
                None if every else lambda values, index=index: _entering(values, index),
                required=not every,
            )
            boxes += found
            fields += found

    def apply(values: dict[str, Any]) -> Any:
        if every and values.get(APP_REST):
            faces.app_rest = True
        for index, row in enumerate(rows):
            typed = [
                entered_dice.die_faces(values, part, botch_dice, _key(index, die))
                for die, (part, botch_dice) in enumerate(_dice(row))
            ]
            given = every or _entering(values, index)
            if not given or not all(typed):
                faces.give(row, None)
                continue
            faces.give(row, [face for die in typed for face in die])
        return then()

    def problem(values: dict[str, Any]) -> str | None:
        found = entered_dice.faces_problem(boxes, values)
        if found or not every or values.get(APP_REST):
            return found
        for spec in boxes:
            if shown(spec, values) and values.get(spec.key) is None:
                return (
                    f"{spec.label}: type the face, or tick Let the app roll "
                    "the rest this time."
                )
        return None

    return Form(
        words.title if first else words.more,
        lambda: fields,
        apply,
        validate=problem,
        save_label="Continue",
        help_id=words.help_id,
    )
