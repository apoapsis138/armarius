"""Table rolls: while a Session is Under way, a rolling form whose roll
the story calls for in the moment takes its dice from the host and is
written to the Chronicle (ADR 0018, as amended; the glossary's Table
roll). Outside a Session, and for the rolls a season, a year or a project
calls for, nothing changes.

A Table roll form makes two small changes and no other: it takes its
source of chance from `dice()` instead of building `random.Random()`, and
it hands its Form to `form`, naming its typed-die fields. While a Session
is Under way `form` adds who sees the roll (Public, Private, or Blind for
the storyguide alone; the storyguide starts at Blind, a player at
Public), hides the typed-die fields (the host rolls), and on Save draws
the form's dice for it:

- On the host's own copy, from a `RecordingDice` over the host's
  `secrets.SystemRandom`, keeping every face, then writes the roll.
- At a Remote seat, through the opener the window sets (`use_seat`): each
  die is drawn from the host one at a time, the host keeps the faces, and
  the seat sends back only the form's result line. The form still works
  its rule at the seat; it can't choose its dice or quietly roll again.

A form that fails after drawing (its Save refused, the seat cut off)
leaves its dice in the Chronicle as "drawn, then cancelled".

Which modules roll at the table is kept here, by module (`TABLE`,
`NOT_TABLE`); a test checks every module that rolls is in exactly one. A
fight's blows post through `fight_posts` as it is played; its morale,
certamen, battles and sieges through `form`.

Pattern: Decorator, twice. `RecordingDice` wraps a source of chance and
adds recording, so every rule that takes an `rng` takes it unchanged;
`form` wraps a Form and adds the visibility pick and the Chronicle entry,
so no form's rule changes. At a seat the die source is a Remote Proxy for
the host's. The roll itself is a Command kept in the Chronicle, struck
like any other.
"""

from __future__ import annotations

import dataclasses
import random
import secrets
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from . import at_table, chronicle, dice_text, table_rules
from . import entered_dice as entering
from .at_table import FormRoll, Opening
from .commands import Confirm, Form, notes
from .form_spec import DialogField
from .markup import plain
from .models import Saga, Session
from .recorded_dice import DrawnDice, RecordingDice
from .rules import dice as dice_rules

# -- which rolls are Table rolls --

#: Modules whose rolls the story calls for in the moment, for a character
#: acting in a scene: they post while a Session is Under way.
TABLE: frozenset[str] = frozenset(
    {
        "baraka",
        "battle_muster",
        "devotion",
        "disputations",
        "fight_morale",
        "fight_turns",
        "fights",
        "forms.acclaim",
        "forms.agents",
        "forms.beast",
        "forms.cast_ritual",
        "forms.cast_spell",
        "forms.certamen_duel",
        "forms.church",
        "forms.covers",
        "forms.craft_magic",
        "forms.faerie_dealings",
        "forms.galdor",
        "forms.goetic",
        "forms.hedge_cast",
        "forms.holy_influence",
        "forms.hubris",
        "forms.hunting",
        "forms.lacuna",
        "forms.polemic",
        "forms.ships",
        "forms.sin",
        "forms.tmre_divination",
        "forms.tmre_dreams",
        "forms.tmre_spirits",
        "forms.trait_roll",
        "forms.tunnel",
        "forms.turbulence",
        "health",
        "meeting",
        "melee_events",
        "mystic_paths",
        "place_events",
        "selling",
        "siege_actions",
        "sieges",
        "theban_customs",
        "town_court",
    }
)

#: Modules whose rolls a season, a year or a project calls for, or that
#: build a record rather than act in a scene: they never post.
NOT_TABLE: frozenset[str] = frozenset(
    {
        "book_packs.generated",
        "forms.apothecary",
        "forms.careers",
        "forms.character",
        "forms.charter_strength",
        "forms.constant_effect",
        "forms.gauntlet",
        "forms.ship_build",
        "forms.tmre_alchemy",
        "forms.worksheet",
        "hermetic_projects",
        "hibernia_meeting",
        "manors",
        "menagerie",
        "rules.activities",
        "seasons.advance",
        "seasons.experiment_results",
        "seasons.lab_apply",
        "staged_projects",
        "tombs",
        "towns",
        "tribunal_packages.rhine_library",
    }
)

# -- the recording die source (recorded_dice) --


def system_source() -> random.Random:
    """The host's source of chance."""
    return secrets.SystemRandom()


#: Where the host's dice come from (tests give a d10 of chosen faces).
host_source: Callable[[], random.Random] = system_source
#: Where a form's dice come from outside a Session, as before.
plain_source: Callable[[], random.Random] = random.Random

# -- the source a Table roll form takes --

#: The dice of the form roll being saved here, if any.
_drawing: random.Random | None = None
#: Every face a Table roll form hands out while it is being saved, from
#: whichever source, kept whole for its dice line.
_watching: RecordingDice | None = None


class _TableDice(DrawnDice):
    """What a Table roll form takes instead of `random.Random()`: while a
    form roll is being saved under a Session, each draw comes from that
    roll's dice; otherwise from a source of its own, as before. Either
    way, while the form is being saved each face is also kept by the
    watch, so its result can show its dice."""

    def __init__(self) -> None:
        super().__init__()
        self._own: random.Random | None = None

    def _source(self) -> random.Random:
        if _drawing is not None:
            return _drawing
        if self._own is None:
            self._own = plain_source()
        return self._own

    def _watched(self, face: int) -> int:
        if _watching is not None:
            _watching.note(face)
        return face

    def randrange(self, start: int, stop: int | None = None, step: int = 1) -> int:
        return self._watched(self._source().randrange(start, stop, step))

    def randint(self, a: int, b: int) -> int:
        return self._watched(self._source().randint(a, b))

    def die_made(self, die: dice_rules.DieResult) -> None:
        """Pass a whole die on to the source it came from, if it listens,
        and to the watch."""
        listener = getattr(self._source(), "die_made", None)
        if callable(listener):
            listener(die)
        if _watching is not None:
            _watching.die_made(die)


def dice() -> random.Random:
    """The source of chance a Table roll form takes."""
    return _TableDice()


def posting() -> bool:
    """Whether the form being saved now is a Table roll the Chronicle will
    keep (its dice the host's): not one opened before its Session began or
    saved after it ended."""
    return _drawing is not None


# -- a form roll, at the host or from a seat --


__all__ = ["FormRoll", "Opening"]  # the Table's (at_table.py), named here too


class DiceUnavailable(Exception):
    """A seat's dice couldn't be drawn from the host; the reason, to show."""


class HostRoll:
    """A form roll at the host: its dice from the host's source, recorded,
    and written to the Session's Chronicle by `by` (the host's own window,
    or a seat's Player through the host's listener)."""

    def __init__(
        self,
        saga: Saga,
        session: Session,
        opening: Opening,
        *,
        by: str,
        source: random.Random | None = None,
        book: chronicle.Chronicle | None = None,
    ) -> None:
        problem = chronicle.why_not_form_roll(
            saga, session, opening.character_id, opening.visibility, by
        )
        if problem:
            raise ValueError(problem)
        self.saga, self.session, self.opening, self.by = saga, session, opening, by
        self._book = book
        self._dice = RecordingDice(source if source is not None else host_source())
        self.ended = False
        #: The number of the entry written (0: none yet).
        self.number = 0

    @property
    def dice(self) -> random.Random:
        return self._dice

    @property
    def faces(self) -> list[int]:
        return self._dice.faces

    def _write(
        self,
        lines: list[str],
        *,
        cancelled: bool,
        kept: chronicle.FormRollKept | None = None,
    ) -> None:
        self.ended = True
        if not self._dice.faces:
            return
        book = self._book or chronicle.read(self.saga, self.session)
        entry = chronicle.form_roll(
            book,
            self.saga,
            self.session,
            form=self.opening.form,
            character_id=self.opening.character_id,
            visibility=self.opening.visibility,
            faces=self._dice.faces,
            whole_dice=self._dice.dice,
            lines=lines,
            by=self.by,
            cancelled=cancelled,
            kept=kept,
        )
        self.number = entry.number

    def finish(
        self, lines: list[str], kept: chronicle.FormRollKept | None = None
    ) -> str | None:
        try:
            self._write(lines, cancelled=False, kept=kept)
        except ValueError as problem:
            return str(problem)
        except OSError:
            return "The Chronicle couldn't be saved."
        return None

    def cancel(self) -> None:
        if self.ended:
            return
        try:
            self._write([], cancelled=True)
        except OSError, ValueError:
            pass  # the form's own failure is what the user is told


def _open(saga: Saga, session: Session, opening: Opening, who: str) -> FormRoll:
    """A form roll opened here: through the Remote seat's Table, else at
    the host (ValueError says why it can't be made)."""
    seat = at_table.seat()
    if seat is not None:
        return seat.open_form_roll(opening)
    return HostRoll(saga, session, opening, by=who)


class Drawing:
    """A Table roll made outside a form (a roll on a table, a debate, a
    question answered Yes): its dice, and the lines that say what came of
    it, filled in before the roll ends."""

    def __init__(self, dice: random.Random) -> None:
        self._recorded = RecordingDice(dice)
        self.dice: random.Random = self._recorded
        self.lines: list[str] = []
        #: Why the roll couldn't be written to the Chronicle, if it couldn't.
        self.refused: str | None = None

    @property
    def said(self) -> str:
        """The whole dice drawn so far, as the dice line says them ("" for
        none): for the roll's own result to show."""
        return dice_said(self._recorded.dice)


@contextmanager
def drawing(
    saga: Saga,
    name: str,
    *,
    character_id: str = "",
    own: random.Random | None = None,
) -> Iterator[Drawing]:
    """Roll `name` (markup) with the Session's dice when one is Under way:
    seen as `table_rules.default_visibility` says, and written to the Chronicle with
    its faces and the lines given when the block ends; drawn, then
    cancelled, if the block fails. Outside a Session, `own` (a source of
    its own unless given). ValueError or DiceUnavailable when the dice
    can't be drawn."""
    session = chronicle.under_way(saga)
    if session is None:
        yield Drawing(own if own is not None else plain_source())
        return
    who = chronicle.here()
    opening = Opening(
        plain(name),
        character_id,
        table_rules.default_visibility(saga, session, who, character_id),
    )
    roll = _open(saga, session, opening, who)
    drawn = Drawing(roll.dice)
    try:
        yield drawn
    except BaseException:
        roll.cancel()
        raise
    lines = [plain(line) for line in drawn.lines]
    if not isinstance(roll, HostRoll):  # the host can't group a seat's dice
        lines = _saying(lines, drawn.said)
    drawn.refused = roll.finish(lines)


def _saying(lines: list[str], said: str) -> list[str]:
    """`lines` with the dice line `said` last, unless a line already says
    it (a roll that writes its own dice line, as Impress does)."""
    if not said or dice_text.already_said(lines, said):
        return lines
    return [*lines, said]


# -- the form decorator --

#: The field `form` adds: who sees the roll.
VISIBILITY = "table_visibility"


def _never(_values: dict[str, Any]) -> bool:
    return False


class Posted(list[str]):
    """A form's notes, and what its roll keeps besides them in the
    Chronicle (`kept`: a spell's effects, waiting or landed, for the
    storyguide to confirm or a Strike to take back), how to take back
    what landed if the roll can't be kept (`unless_kept`), and what to do
    once it is (`when_kept`, such as writing a Diary). Read as plain notes
    anywhere else."""

    def __init__(
        self,
        lines: Sequence[str],
        kept: chronicle.FormRollKept,
        unless_kept: Callable[[], None] = lambda: None,
        when_kept: Callable[[], None] = lambda: None,
    ) -> None:
        super().__init__(lines)
        self.kept = kept
        self.unless_kept = unless_kept
        self.when_kept = when_kept


def result_lines(result: Any) -> list[str]:
    """A form's result as the Chronicle keeps it: its notes, as plain
    text; a question marked as the roll's result (Health, Disputations)
    line by line; nothing for any other further step."""
    if isinstance(result, Confirm) and result.roll_result:
        return [plain(line) for line in result.question.splitlines() if line.strip()]
    if isinstance(result, list) and all(isinstance(line, str) for line in result):
        lines: list[str] = result
        return [plain(line) for line in lines]
    return []


#: The whole dice a form drew, as its result's last line says them.
dice_said = dice_text.whole_dice_text


def with_dice(result: Any, said: str) -> Any:
    """A form's result with its dice line last: under its notes, or under
    a Keep question's result; any other further step unchanged."""
    if not said:
        return result
    if isinstance(result, Confirm) and result.roll_result:
        return dataclasses.replace(result, question=f"{result.question}\n\n{said}")
    if isinstance(result, list) and all(isinstance(line, str) for line in result):
        lines: list[str] = result
        return _saying(lines, said)
    return result


def _watched(inner: Form, values: dict[str, Any]) -> tuple[Any, str]:
    """`inner` saved with `values`, every face it draws watched: its
    result and its dice line. A form saved inside another hands the
    outer one's watch back when it ends."""
    global _watching
    outer = _watching
    watch = RecordingDice(random.Random(0))  # only noted, never drawn from
    _watching = watch
    try:
        result = inner.apply(values)
    finally:
        _watching = outer
    return result, dice_said(watch.dice)


def _shown(inner: Form, values: dict[str, Any]) -> Any:
    """`inner` saved outside a Session: its result, with its dice."""
    result, said = _watched(inner, values)
    return with_dice(result, said)


def dice_choice(saga: Saga) -> list[DialogField]:
    """A form's Dice choice (entered dice), outside a Session only: while
    one is Under way a Table roll's dice are the host's."""
    return [] if chronicle.under_way(saga) else entering.dice_fields(saga)


def off_the_table(inner: Form) -> Form:
    """`inner`, a Table roll form rolled where nothing posts: unchanged but
    for its dice line under its result (`with_dice`)."""
    return dataclasses.replace(inner, apply=lambda values: _shown(inner, values))


def form(
    inner: Form,
    saga: Saga,
    *,
    character_id: str = "",
    typed: Sequence[str] = (),
) -> Form:
    """`inner`, a Table roll form, as the table rolls it: outside a
    Session, unchanged but for its dice line under its result (`with_dice`);
    while one is Under way, with that line, who sees the roll, its
    typed-die fields (the keys `typed`) hidden, and its roll written to
    the Chronicle when it is saved."""
    session = chronicle.under_way(saga)
    if session is None:
        return off_the_table(inner)
    who = chronicle.here()
    storyguide = who == chronicle.storyguide_of(session, saga)
    name = plain(inner.title)

    def fields() -> list[DialogField]:
        found = [
            dataclasses.replace(f, show_if=_never) if f.key in typed else f
            for f in inner.fields()
        ]
        return [
            *found,
            DialogField(
                VISIBILITY,
                "Who sees the roll",
                "select",
                table_rules.default_visibility(saga, session, who, character_id),
                options=table_rules.visibility_options(storyguide),
                hint="The host rolls the dice and keeps them in the Chronicle.",
            ),
        ]

    def apply(values: dict[str, Any]) -> Any:
        global _drawing
        visibility = str(values.get(VISIBILITY) or chronicle.PUBLIC)
        rest = {k: v for k, v in values.items() if k != VISIBILITY}
        if not session.under_way:  # ended while the form was open
            return _shown(inner, rest)
        try:
            roll = _open(saga, session, Opening(name, character_id, visibility), who)
        except ValueError as problem:
            return notes(str(problem))
        _drawing = roll.dice
        try:
            result, said = _watched(inner, rest)
        except DiceUnavailable as problem:
            roll.cancel()
            return notes(f"Nothing was rolled: {problem}")
        except BaseException:
            roll.cancel()
            raise
        finally:
            _drawing = None
        lines = result_lines(result)
        if not isinstance(roll, HostRoll):  # the host can't group a seat's dice
            lines = _saying(lines, said)
        posted = result if isinstance(result, Posted) else None
        refused = roll.finish(lines, posted.kept if posted is not None else None)
        if refused and posted is not None:
            posted.unless_kept()
            refused += " Its effects don't land."
        elif posted is not None:
            posted.when_kept()
        result = with_dice(result, said)
        if refused and isinstance(result, list):
            shown: list[str] = result
            return [*shown, f"The roll isn't in the Chronicle: {refused}"]
        return result

    return dataclasses.replace(inner, fields=fields, apply=apply)
