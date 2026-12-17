"""Table rolls: while a Session is Under way, a rolling form whose roll
the story calls for in the moment takes its dice from the host and is
written to the Chronicle (ADR 0018, as amended; the glossary's Table
roll). Outside a Session, and for the rolls a season, a year or a project
calls for, nothing changes.

A Table roll form makes two small changes and no other: it takes its
source of chance from `dice()` instead of building `random.Random()`, and
it hands its Form to `form` (through `rolled`, which offers entered dice).
While a Session is Under way `form` adds who sees the roll (Public,
Private, or Blind for the storyguide alone; the storyguide starts at
Blind, a player at Public), and on Save draws the form's dice for it:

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

import copy
import dataclasses
import random
import secrets
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from enum import Enum
from typing import Any, Protocol

from . import at_table, chronicle, dice_text, roll_record, table_rules, viewing
from . import entered_dice as entering
from .at_table import FormRoll, Opening
from .commands import Confirm, Form, Then, notes
from .form_spec import DialogField
from .markup import escape, plain
from .models import Character, Saga, Session
from .recorded_dice import DrawnDice, RecordingDice
from .rules import devotion as dv
from .rules import dice as dice_rules

# -- which rolls are Table rolls --

#: Modules whose rolls the story calls for in the moment, for a character
#: acting in a scene: they post while a Session is Under way.
TABLE: frozenset[str] = frozenset(
    {
        "baraka",
        "battle_muster",
        "battles",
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
        "forms.heartbeast",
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
        "warping_response",
        "health",
        "meeting.hearing",
        "melee_events",
        "mystic_paths",
        "place_events",
        "selling",
        "siege_actions",
        "sieges",
        "theban_customs",
        "tombs",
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
        "forms.mystery_cults",
        "forms.season_dice",
        "forms.ship_build",
        "forms.tmre_alchemy",
        "forms.worksheet",
        "hermetic_projects",
        "hibernia_meeting",
        "labor",
        "manors",
        "meeting.base",
        "menagerie",
        "seasons.chance",
        "seasons.experiment_results",
        "staged_projects",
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
#: The form roll being saved here, if any (its dice are `_drawing`).
_open_roll: ContextVar[FormRoll | None] = ContextVar("table_rolls_open", default=None)


@dataclasses.dataclass(frozen=True)
class _Play:
    """The roll being played with entered dice (`rolled`): the faces a
    person entered (`entered`: every draw comes from them, at the table or
    off it), whether this is the trial on a copy of the saga (`trying`:
    nothing is written outside the saga), and whether its real play will
    post (`posts`, what `posting` says in a trial)."""

    entered: random.Random | None = None
    trying: bool = False
    posts: bool = False


_PLAY: ContextVar[_Play | None] = ContextVar("table_rolls_play", default=None)
_NO_PLAY = _Play()


def _play() -> _Play:
    """The roll being played with entered dice, if any (else no faces)."""
    return _PLAY.get() or _NO_PLAY


def _entered() -> random.Random | None:
    return _play().entered


#: Every face a Table roll form hands out while it is being saved, from
#: whichever source, kept whole for its dice line.
_watching: RecordingDice | None = None

#: The rolls the Table roll form being saved names (`record`), for its
#: entry; None while none is (a trial on a copy, or off the table).
_rolls: ContextVar[list[roll_record.Roll] | None] = ContextVar("_rolls", default=None)


def record(roll: roll_record.Roll) -> None:
    """Keep `roll` in the Chronicle entry of the Table roll form being
    saved, for the standard roll card; nothing anywhere else."""
    kept = _rolls.get()
    if kept is not None:
        kept.append(roll)


#: What the Table roll form being saved changed and takes back if its
#: roll isn't kept (`unless_kept`); None while none is.
_taking_back: ContextVar[list[Callable[[], None]] | None] = ContextVar(
    "_taking_back", default=None
)


def unless_kept(take_back: Callable[[], None]) -> None:
    """While a Table roll form is saved at a Session: `take_back` undoes
    what it changed if the Chronicle can't keep its roll (a botch's
    Warping); then no step follows it (`form`). Nothing anywhere else."""
    found = _taking_back.get()
    if found is not None:
        found.append(take_back)


def unchronicled(refused: str) -> str:
    """The line saying a roll isn't kept, and why (`refused`)."""
    return f"The roll isn't in the Chronicle: {refused}"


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
        if (entered := _entered()) is not None:
            return entered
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

    def rolling(self, label: str) -> None:
        dice_rules.rolling(self._source(), label)

    def throwing(self, throw: dice_rules.Throw) -> None:
        if (listener := dice_rules.heard(self._source())) is not None:
            listener.throwing(throw)

    def taking_botch_dice(self, count: int) -> None:
        if (listener := dice_rules.heard(self._source())) is not None:
            listener.taking_botch_dice(count)

    def die_made(self, die: dice_rules.DieResult) -> None:
        """Pass a whole die on to the source it came from, if it listens,
        and to the watch."""
        if (listener := dice_rules.heard(self._source())) is not None:
            listener.die_made(die)
        if _watching is not None:
            _watching.die_made(die)


def dice() -> random.Random:
    """The source of chance a Table roll form takes."""
    return _TableDice()


def posting() -> bool:
    """Whether the form being saved now is a Table roll the Chronicle will
    keep (its dice the host's): not one opened before its Session began or
    saved after it ended. A trial on a copy says what its real play will."""
    play = _play()
    return _drawing is not None or (play.trying and play.posts)


def entered_now() -> bool:
    """Whether the roll being played takes the dice a person entered."""
    return _entered() is not None


def _mark() -> str:
    """The mark a line with an entered die ends with ("" for none)."""
    return entering.mark() if _entered() is not None else ""


def _ending(said: str, mark: str) -> str:
    """`said` ending with `mark` (none for "")."""
    return f"{said} {mark}" if said and mark else said


def marked(said: str) -> str:
    """`said` (a line with dice in it, as plain text) marked with who
    entered its dice, while the roll being played takes entered dice."""
    return _ending(said, _mark())


def marked_from(said: str, rng: random.Random) -> str:
    """`said` marked as `marked` does, but only when `rng` draws from the
    entered dice: a rule rolling with a source of its own inside the play
    rolled the app's dice."""
    entered = _entered()
    # A roll's own record of its dice (a Drawing's) draws from what it wraps.
    unwrapped = rng.source if isinstance(rng, RecordingDice) else rng
    drawn = unwrapped._source() if isinstance(unwrapped, _TableDice) else unwrapped
    return marked(said) if entered is not None and drawn is entered else said


@contextmanager
def _playing(
    source: random.Random, *, trying: bool = False, posts: bool = False
) -> Iterator[None]:
    """Play the roll inside with the faces `source` holds: the trial on a
    copy (`trying`, and whether its real play will post), or the real one."""
    token = _PLAY.set(_Play(source, trying, posts))
    try:
        yield
    finally:
        _PLAY.reset(token)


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
        entered_by: str = "",
    ) -> None:
        problem = chronicle.why_not_form_roll(
            saga,
            session,
            opening.character_id,
            opening.visibility,
            by,
            suffered=opening.suffered,
        )
        if problem:
            raise ValueError(problem)
        self.saga, self.session, self.opening, self.by = saga, session, opening, by
        self._book = book
        #: Who typed the faces `source` gives, when someone did.
        self.entered_by = entered_by
        self._dice = RecordingDice(source if source is not None else host_source())
        self.ended = False
        #: The storyguide's secret die drawn against this roll, and its line,
        #: written once this roll is (after it, and cancelled with it).
        self._secret: tuple[HostRoll, str] | None = None
        #: Why the secret die couldn't be written after this roll, if it
        #: couldn't.
        self.secret_refused: str | None = None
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
        rolls: Sequence[roll_record.Roll] = (),
    ) -> None:
        self.ended = True
        if not self._dice.faces:
            return
        book = self._book or chronicle.read(self.saga, self.session)
        # Each roll's die is marked with who entered the faces, if anyone did.
        kept_rolls = [r.entered(self.entered_by).as_body() for r in rolls]
        entry = chronicle.form_roll(
            book,
            self.saga,
            self.session,
            form=self.opening.form,
            character_id=self.opening.character_id,
            visibility=self.opening.visibility,
            faces=self._dice.faces,
            lines=lines,
            by=self.by,
            cancelled=cancelled,
            thrown=chronicle.Thrown(
                self._dice.dice, self.entered_by, kept_rolls, self.opening.suffered
            ),
            kept=kept,
        )
        self.number = entry.number

    def finish(
        self,
        lines: list[str],
        kept: chronicle.FormRollKept | None = None,
        rolls: Sequence[roll_record.Roll] = (),
    ) -> str | None:
        """Write the roll with its result `lines`, what else it `kept`, and
        its `rolls` for the standard card; why it couldn't be, or None.
        The storyguide's secret die is written after it: why that couldn't
        be is kept apart (`secret_refused`), the roll itself standing."""
        try:
            self._write(lines, cancelled=False, kept=kept, rolls=rolls)
        except ValueError as problem:
            self._cancel_secret()
            return str(problem)
        except OSError:
            self._cancel_secret()
            return "The Chronicle couldn't be saved."
        if self._secret is not None:
            secret, line = self._secret
            self.secret_refused = secret.finish([line])
        return None

    def cancel(self) -> None:
        if self.ended:
            return
        try:
            self._write([], cancelled=True)
        except OSError, ValueError:
            pass  # the form's own failure is what the user is told
        self._cancel_secret()

    def _cancel_secret(self) -> None:
        """The secret die, kept cancelled: its roll never stood."""
        if self._secret is not None:
            self._secret[0].cancel()

    def secret_invocation(self, rolled: int) -> bool:
        """Whether `rolled`, an invocation this roll made, is heard against
        the storyguide's secret die (`secret_die`)."""
        return dv.heard(rolled, self.secret_die(rolled))

    def secret_die(
        self,
        rolled: int,
        *,
        source: random.Random | None = None,
        entered_by: str = "",
    ) -> int:
        """The storyguide's secret die against `rolled`, an invocation this
        roll made: 15 + a simple die (RoP: The Divine p. 87), drawn from the
        host's dice (or the faces the storyguide entered, `source`) and
        written as a Blind roll of the storyguide's with the die and the
        target, once this roll is written. One to a roll, and only to one
        named as an invocation (`dv.invokes`); DiceUnavailable says why it
        can't be."""
        if not dv.invokes(self.opening.form):
            raise DiceUnavailable("That roll has no secret die: it invokes no saint.")
        if self._secret is not None:
            raise DiceUnavailable("This roll has had its storyguide's die.")
        character_id = self.opening.character_id
        found = self.saga.character(character_id) if character_id else None
        opening = Opening(
            secret_label(found.name if found is not None else "the invoker"),
            character_id,
            chronicle.BLIND,
            self.opening.suffered,
        )
        try:
            secret = HostRoll(
                self.saga,
                self.session,
                opening,
                by=chronicle.storyguide_of(self.session, self.saga),
                source=source,
                book=self._book,
                entered_by=entered_by,
            )
        except ValueError as problem:
            raise DiceUnavailable(str(problem)) from None
        dice_rules.rolling(secret.dice, opening.form)
        die = dice_rules.simple_die(secret.dice)
        verdict = "heard" if dv.heard(rolled, die) else "not heard"
        target = dice_text.invocation_target(die, dv.INVOKE_EASE)
        self._secret = secret, f"{rolled} against {target}: {verdict}."
        return die


def secret_label(who: str) -> str:
    """The storyguide's secret die against `who`'s invocation, as its roll
    is named."""
    return (
        f"The storyguide's secret die against {who} ({dv.INVOKE_EASE} + a simple die)"
    )


def _open(saga: Saga, session: Session, opening: Opening, who: str) -> FormRoll:
    """A form roll opened here: through the Remote seat's Table, else at
    the host, its dice the faces a person entered when they were
    (ValueError says why it can't be made)."""
    seat = at_table.seat()
    entered = _entered()
    if seat is not None:
        return seat.open_form_roll(opening, entered)
    return HostRoll(
        saga,
        session,
        opening,
        by=who,
        source=entered,
        entered_by=entering.enterer() if entered is not None else "",
    )


@dataclasses.dataclass(frozen=True)
class Secret:
    """The storyguide's secret die against an invocation: whether it is
    heard, and the die, only where the person here may see it (the
    storyguide, away from any Session; at one, its Blind roll keeps it)."""

    heard: bool
    die: int | None = None


def _storyguide_here(saga: Saga) -> bool:
    """Whether the storyguide is the one rolling here: the Session's, while
    one is under way, else any storyguide (a Storyguide-role Player too)."""
    session = chronicle.under_way(saga)
    if session is None:
        return viewing.current().is_storyguide
    return chronicle.here() == chronicle.storyguide_of(session, saga)


def secret_invocation(saga: Saga, rng: random.Random, rolled: int, who: str) -> Secret:
    """The storyguide's die against `rolled`, `who`'s invocation total: 15
    + a simple die, which the storyguide rolls in secret (RoP: The Divine
    p. 87). In a form roll at a Session the host draws it as a Blind roll
    of the storyguide's beside the invoker's (the faces the storyguide
    entered, when they are the one entering), and says only whether it is
    heard, and the die too when the storyguide is the one rolling. Anywhere
    else the storyguide draws it from `rng`, as any die, and sees it; a
    Player is never asked for it nor shown it. A trial on a copy takes the
    branch its real play will."""
    play = _play()
    storyguide = _storyguide_here(saga)
    roll = _open_roll.get()
    entering_it = storyguide and play.entered is not None
    if posting():
        if at_table.seat() is not None:  # the host draws it, whoever rolls
            heard = roll.secret_invocation(rolled) if roll is not None else False
            return Secret(heard)
        if not isinstance(roll, HostRoll):  # the trial: draw as it will
            die = _secret_drawn(rng if entering_it else _unseen(rng), who)
        elif entering_it:
            die = roll.secret_die(
                rolled, source=play.entered, entered_by=entering.enterer()
            )
        else:
            die = roll.secret_die(rolled)
        return Secret(dv.heard(rolled, die), die if storyguide else None)
    if storyguide:
        die = _secret_drawn(rng, who)
        return Secret(dv.heard(rolled, die), die)
    return Secret(dv.heard(rolled, dice_rules.simple_die(_unseen(rng))))


def _secret_drawn(rng: random.Random, who: str) -> int:
    """The storyguide's secret die against `who`, drawn from `rng`."""
    dice_rules.rolling(rng, secret_label(who))
    return dice_rules.simple_die(rng)


def _unseen(rng: random.Random) -> random.Random:
    """A source for a die no one here may see, unwatched so no dice line
    shows it: one seeded from `rng`'s own, so a seeded roll stays the same
    each time; a source of its own while a person enters the dice (none of
    theirs is spent on it)."""
    source = rng._source() if isinstance(rng, _TableDice) else rng
    if isinstance(source, entering.EnteringDice):
        return plain_source()
    return random.Random(source.getrandbits(64))


@dataclasses.dataclass(frozen=True)
class Invoked:
    """An invocation's die against the storyguide's secret one: whether it
    is heard, the line the Diary keeps (which a Player reads, so never the
    storyguide's die), and the line shown here (with it only where the
    person here may see it)."""

    heard: bool
    kept: str
    shown: str

    def diary(self, *more: str) -> str:
        """The Diary's words: the kept line, then `more`."""
        return " ".join([self.kept, *more])

    def notes(self, *more: str) -> list[str]:
        """The notes shown here: the shown line, then `more`."""
        return notes(*map(escape, [self.shown, *more]))


def invoked(
    saga: Saga,
    rng: random.Random,
    modifier: int,
    who: str,
    *,
    what: str = dv.INVOKE_A_SAINT,
    terms: Sequence[tuple[str, int]] = (),
) -> Invoked:
    """`who`'s invocation, their simple die + `modifier` (its `terms`),
    against the storyguide's secret die (RoP: The Divine pp. 87, 103),
    recorded for the roll card as `what`: heard or not, with no margin,
    since the Ease Factor is secret."""
    die = dv.invocation_die(rng, who)
    secret = secret_invocation(saga, rng, die + modifier, who)
    record(
        roll_record.check_roll(
            who,
            what,
            terms or [("Modifier", modifier)],
            dice_text.simple(die),
            die + modifier,
            against=None,
            then=roll_record.HEARD if secret.heard else roll_record.NOT_HEARD,
        )
    )

    def line(ease_die: int | None) -> str:
        return marked(f"{dice_text.invocation_line(die, modifier, ease_die)}.")

    return Invoked(secret.heard, line(None), line(secret.die))


def _chronicled(lines: list[str]) -> list[str]:
    """A roll's lines as the Chronicle keeps them: with entered dice, the
    form's own marks taken out, since the entry keeps who entered them
    apart and marks its dice with it (chronicle.form_roll_line)."""
    mark = _mark()
    if not mark:
        return lines
    kept = [line.replace(f" {mark}", "").replace(mark, "") for line in lines]
    return [line for line in kept if line]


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
    visibility: str = "",
    suffered: bool = False,
) -> Iterator[Drawing]:
    """Roll `name` (markup) with the Session's dice when one is Under way:
    seen as `visibility` (else as `table_rules.default_visibility` says),
    and written to the Chronicle with its faces and the lines given when
    the block ends; drawn, then cancelled, if the block fails. A roll its
    character `suffered` is made whether or not they can act. Outside a
    Session, `own` (a source of its own unless given). ValueError or
    DiceUnavailable when the dice can't be drawn. With entered dice
    (`rolled`), its dice are theirs; on the trial's copy nothing is
    written."""
    session = chronicle.under_way(saga)
    play = _play()
    if play.entered is not None and (session is None or play.trying):
        yield Drawing(play.entered)
        return
    if session is None:
        yield Drawing(own if own is not None else plain_source())
        return
    who = chronicle.here()
    opening = Opening(
        plain(name),
        character_id,
        visibility or table_rules.default_visibility(saga, session, who, character_id),
        suffered,
    )
    roll = _open(saga, session, opening, who)
    drawn = Drawing(roll.dice)
    rolls: list[roll_record.Roll] = []
    recording = _rolls.set(rolls)
    try:
        yield drawn
    except BaseException:
        roll.cancel()
        raise
    finally:
        _rolls.reset(recording)
    lines = [plain(line) for line in drawn.lines]
    if isinstance(roll, HostRoll):
        drawn.refused = roll.finish(_chronicled(lines), None, rolls)
    else:  # the host can't group a seat's dice, nor read its rolls
        drawn.refused = roll.finish(_chronicled(_saying(lines, drawn.said)))


def _saying(lines: list[str], said: str, mark: str = "") -> list[str]:
    """`lines` with the dice line `said` last, `mark` after it, unless a
    line already says it: then `mark` ends the last line saying its dice,
    unless a line is marked already (Impress and Cast a Ritual mark their
    own dice line, and a casting its result line): the dice line is then
    added unmarked."""
    if not said:
        return lines
    if mark and any(mark in line for line in lines):
        mark = ""
    if not dice_text.already_said(lines, said):
        return [*lines, _ending(said, mark)]
    if not mark:
        return lines
    parts = said.split("; ")
    naming = [i for i, line in enumerate(lines) if any(p in line for p in parts)]
    at = naming[-1] if naming else len(lines) - 1
    return [*lines[:at], _ending(lines[at], mark), *lines[at + 1 :]]


# -- the form decorator --

#: The field `form` adds: who sees the roll.
VISIBILITY = "table_visibility"


#: Who sees the Table roll being saved now ("" for none): for a roll that
#: follows it (a Then's step) to be seen alike.
_seen_as = ""


def seen_as() -> str:
    """Who sees the Table roll being saved now, as chosen ("" outside
    one): a roll that follows it, drawn later, is seen alike."""
    return _seen_as


def _visibility(
    saga: Saga, session: Session, values: dict[str, Any], character_id: str
) -> str:
    """Who sees the roll, as chosen; its default when the form never asked
    (it was opened before the Session began)."""
    return str(
        values.get(VISIBILITY)
        or table_rules.default_visibility(saga, session, chronicle.here(), character_id)
    )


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
    line by line; a step kept with another to follow (Then) by what it
    said; nothing for any other further step."""
    if isinstance(result, Confirm) and result.roll_result:
        return [plain(line) for line in result.question.splitlines() if line.strip()]
    if isinstance(result, Then):
        return [plain(line) for line in result.told]
    if isinstance(result, list) and all(isinstance(line, str) for line in result):
        lines: list[str] = result
        return [plain(line) for line in lines]
    return []


#: The whole dice a form drew, as its result's last line says them.
dice_said = dice_text.whole_dice_text


def with_dice(result: Any, said: str) -> Any:
    """A form's result with its dice line last: under its notes, under
    a Keep question's result, or told by a step kept with another to
    follow (Then); any other further step unchanged. With entered dice
    the line is marked with who entered them."""
    if not said:
        return result
    mark = escape(_mark())
    if isinstance(result, Confirm) and result.roll_result:
        line = _ending(said, mark)
        return dataclasses.replace(result, question=f"{result.question}\n\n{line}")
    if isinstance(result, Then):
        told = _saying(list(result.told), said, mark)
        if len(told) > len(result.told):
            return result.telling(*told[len(result.told) :])
        return result.retold(told)
    if isinstance(result, list) and all(isinstance(line, str) for line in result):
        lines: list[str] = result
        return _saying(lines, said, mark)
    return result


#: A Table roll form's answer: saving it with these values, or closing it.
Answering = Callable[[dict[str, Any]], Any]


def _watched(answer: Answering, values: dict[str, Any]) -> tuple[Any, str]:
    """A form answered with `values`, every face it draws watched: its
    result and its dice line. A form saved inside another hands the
    outer one's watch back when it ends."""
    global _watching
    outer = _watching
    watch = RecordingDice(random.Random(0))  # only noted, never drawn from
    _watching = watch
    try:
        result = answer(values)
    finally:
        _watching = outer
    return result, dice_said(watch.dice)


def _shown(answer: Answering, values: dict[str, Any]) -> Any:
    """A form answered outside a Session: its result, with its dice."""
    result, said = _watched(answer, values)
    return with_dice(result, said)


def _answered(inner: Form, play: Callable[[Answering, dict[str, Any]], Any]) -> Form:
    """`inner` saved through `play`, and closed through it too when its
    closing has a meaning (Wizard's Twilight, resisted), with no values."""
    closed = inner.closed
    return dataclasses.replace(
        inner,
        apply=lambda values: play(inner.apply, values),
        closed=None if closed is None else (lambda: play(lambda _: closed(), {})),
    )


def off_the_table(inner: Form) -> Form:
    """`inner`, a Table roll form rolled where nothing posts: unchanged but
    for its dice line under its result (`with_dice`)."""
    return _answered(inner, _shown)


def form(
    inner: Form,
    saga: Saga,
    *,
    character_id: str = "",
    suffered: bool = False,
) -> Form:
    """`inner`, a Table roll form, as the table rolls it: outside a
    Session, unchanged but for its dice line under its result (`with_dice`);
    while one is Under way, with that line, who sees the roll, and its
    roll written to the Chronicle when it is saved. A roll its character
    `suffered` (at_table.Opening) is made whether or not they can act."""
    session = chronicle.under_way(saga)
    if session is None:
        return off_the_table(inner)
    who = chronicle.here()
    storyguide = who == chronicle.storyguide_of(session, saga)
    name = plain(inner.title)

    def fields() -> list[DialogField]:
        return [
            *inner.fields(),
            DialogField(
                VISIBILITY,
                "Who sees the roll",
                "select",
                table_rules.default_visibility(saga, session, who, character_id),
                options=table_rules.visibility_options(storyguide),
                hint="The host rolls the dice and keeps them in the Chronicle.",
            ),
        ]

    def play(answer: Answering, values: dict[str, Any]) -> Any:
        global _drawing, _seen_as
        visibility = _visibility(saga, session, values, character_id)
        rest = {k: v for k, v in values.items() if k != VISIBILITY}
        if not session.under_way:  # ended while the form was open
            return _shown(answer, rest)
        try:
            opening = Opening(name, character_id, visibility, suffered)
            roll = _open(saga, session, opening, who)
        except ValueError as problem:
            return notes(str(problem))
        outer = _drawing, _seen_as  # a form saved inside another's
        _drawing, _seen_as = roll.dice, visibility
        opened = _open_roll.set(roll)
        rolls: list[roll_record.Roll] = []
        recording = _rolls.set(rolls)
        taken: list[Callable[[], None]] = []
        taking = _taking_back.set(taken)
        try:
            result, said = _watched(answer, rest)
        except DiceUnavailable as problem:
            roll.cancel()
            return notes(f"Nothing was rolled: {problem}")
        except BaseException:
            roll.cancel()
            raise
        finally:
            _drawing, _seen_as = outer
            _open_roll.reset(opened)
            _rolls.reset(recording)
            _taking_back.reset(taking)
        lines = result_lines(result)
        posted = result if isinstance(result, Posted) else None
        kept = posted.kept if posted is not None else None
        if isinstance(roll, HostRoll):
            refused = roll.finish(_chronicled(lines), kept, rolls)
        else:  # the host can't group a seat's dice, nor read its rolls
            refused = roll.finish(_chronicled(_saying(lines, said)), kept)
        if not refused:
            if posted is not None:
                posted.when_kept()
            return _told(with_dice(result, said), roll)
        return _refused(with_dice(result, said), refused, posted, taken)

    return dataclasses.replace(_answered(inner, play), fields=fields)


def _refused(
    result: Any,
    refused: str,
    posted: Posted | None,
    taken: Sequence[Callable[[], None]],
) -> Any:
    """A Table roll form's `result` (its dice line said) once the
    Chronicle `refused` its roll: what it changed taken back (`taken`,
    and a Posted's effects), a step that followed it not asked, and the
    reason said."""
    for take_back in reversed(taken):
        take_back()
    if posted is not None:
        posted.unless_kept()
        refused += " Its effects don't land."
    if isinstance(result, Then) and taken:
        # What followed the roll followed what is taken back: not asked.
        result = list(result.told)
    if isinstance(result, list):
        shown: list[str] = result
        return [*shown, unchronicled(refused)]
    if isinstance(result, Then):
        return result.telling(escape(unchronicled(refused)))
    return result


def _told(result: Any, roll: FormRoll) -> Any:
    """A kept roll's form result, saying under its notes why the
    storyguide's secret die after it isn't in the Chronicle (a refused
    roll's reason is said by _refused)."""
    if not isinstance(result, list):
        return result
    shown: list[str] = result
    if isinstance(roll, HostRoll) and roll.secret_refused:
        why = roll.secret_refused
        shown = [*shown, f"The storyguide's secret die isn't in the Chronicle: {why}"]
    return shown


# -- entered dice: one wrapper --

#: How a rolling form builds itself against a saga with a source of chance:
#: the real saga, or the trial's copy (its records looked up there afresh).
Build = Callable[[Saga, random.Random], Form]

#: Why a Blind roll can't take a player's entered dice.
BLIND_IS_THE_STORYGUIDE_S = (
    "A Blind roll's dice are the storyguide's to enter: nothing was rolled. "
    "Choose Roll for me, or ask the storyguide to make the roll."
)


#: The real play needed a die its trial didn't (they should draw alike).
REAL_PLAY_NEEDED_MORE = (
    "The roll stopped part way: it needed a die its trial didn't. What it "
    "did before then may have changed the record: check it before you roll "
    "again."
)
#: The roll takes fewer dice than were entered for it (the saga changed
#: while they were asked for), checked before it plays; the host's table
#: says it of a Free roll's faces too.
FACES_CHANGED = (
    "The roll changed while its dice were entered, and takes other dice "
    "now: nothing was rolled. Make the roll again."
)
#: The real play took fewer dice than its trial (they should draw alike).
FACES_LEFT_OVER = (
    "The roll took fewer dice than were entered for it: the last faces "
    "weren't used. Check the result."
)


#: Why faces are refused while the saga's dice are the app's to roll.
APP_ROLLS_THE_DICE = "This saga's dice are rolled by the app: nothing was rolled."
#: Why a face typed for a rule's die is refused.
NOT_A_D10 = "A d10's face is 0 to 9."


def why_not_enter(saga: Saga, session: Session, visibility: str, by: str) -> str | None:
    """Why `by` may not enter the dice of a roll seen as `visibility` at
    `session`, or None; the host asks it of faces wherever they were typed:
    the saga's dice are the app's, or a Blind roll's are the storyguide's."""
    if entering.setting(saga) == entering.APP_ROLLS:
        return APP_ROLLS_THE_DICE
    if visibility == chronicle.BLIND and by != chronicle.storyguide_of(session, saga):
        return BLIND_IS_THE_STORYGUIDE_S
    return None


def faces_fit(saga: Saga, request: chronicle.RollRequest, faces: Sequence[int]) -> bool:
    """Whether `faces` are exactly the dice `request` takes (DE p. 7): a
    stress 1's next die, a first 0's botch dice, no more."""
    trial = entering.EnteringDice(faces)
    try:
        chronicle.rolled_for(saga, request, trial)
    except entering.NeedDie:
        return False
    except ValueError:
        return True  # the roll itself is refused, saying why
    return trial.unused() == 0


def _why_not_faces(
    saga: Saga,
    session: Session,
    request: chronicle.RollRequest,
    faces: Sequence[int],
    by: str,
) -> str | None:
    """Why `faces` typed by `by` can't be `request`'s dice, or None."""
    if any(not 0 <= face <= 9 for face in faces):
        return NOT_A_D10
    return why_not_enter(saga, session, request.visibility, by) or (
        None if faces_fit(saga, request, faces) else FACES_CHANGED
    )


def entered_free_roll(
    book: chronicle.Chronicle,
    saga: Saga,
    session: Session,
    request: chronicle.RollRequest,
    faces: Sequence[int],
    *,
    by: str,
    entered_by: str,
) -> chronicle.Entry:
    """A Free roll whose faces `entered_by` typed, written by `by` at the
    host (ValueError says why not: `why_not_enter`, a face no d10 has, or
    faces that aren't the whole roll)."""
    problem = _why_not_faces(saga, session, request, faces, by)
    if problem:
        raise ValueError(problem)
    return chronicle.free_roll(
        book,
        saga,
        session,
        request,
        by=by,
        rng=entering.EnteringDice(faces),
        entered_by=entered_by,
    )


def entered_answer(
    book: chronicle.Chronicle,
    saga: Saga,
    session: Session,
    number: int,
    character_id: str,
    faces: Sequence[int],
    *,
    by: str,
    specialty: bool,
    entered_by: str,
) -> chronicle.Entry:
    """Roll request `number` answered for `character_id` with the faces
    `entered_by` typed: whether `by` may answer it is asked first
    (`chronicle.why_not_answer`), then the faces, as for a Free roll."""
    request = chronicle.answering(
        book, saga, session, number, character_id, by=by, specialty=specialty
    )
    problem = _why_not_faces(saga, session, request, faces, by)
    if problem:
        raise ValueError(problem)
    return chronicle.answer(
        book,
        saga,
        session,
        number,
        character_id,
        by=by,
        specialty=specialty,
        rng=entering.EnteringDice(faces),
        entered_by=entered_by,
    )


def entered_dice_roll(
    book: chronicle.Chronicle,
    saga: Saga,
    session: Session,
    request: chronicle.DiceRequest,
    faces: Sequence[int],
    *,
    by: str,
    entered_by: str,
) -> chronicle.Entry:
    """Other dice (`/roll 3d6`) with the faces `entered_by` typed, one a
    die (ValueError says why not: `why_not_enter`, or `chronicle.dice_roll`'s
    own check of each face)."""
    problem = why_not_enter(saga, session, request.visibility, by)
    if problem:
        raise ValueError(problem)
    return chronicle.dice_roll(
        book, saga, session, request, by=by, faces=faces, entered_by=entered_by
    )


class Posting(Enum):
    """How `rolled` plays the form it wraps: as a Table roll (`form`); as
    built, at the table but posting through `drawing` itself, or not at
    all; or away from any scene, never made at the table (`away`)."""

    TABLE = "table"
    AS_BUILT = "as built"
    AWAY = "away"


def _why_not_roll(
    saga: Saga,
    values: dict[str, Any],
    character_id: str,
    each: Sequence[str],
    posting: Posting,
    *,
    entering_dice: bool = False,
    suffered: bool = False,
) -> str | None:
    """Why the person here may not draw the dice of every character in
    `each` while a Session is Under way: a roll they may not make at the
    table for one of them; and, when they would enter the dice, a Blind
    roll's, which are the storyguide's alone. A roll never made at the
    table (AWAY) asks only whose dice they are. A roll `suffered` (harm)
    asks of its own character, `character_id`, only that they are alive,
    not whether they can act; anyone else in `each` must still be able
    to."""
    session = chronicle.under_way(saga)
    if session is None:
        return None
    who = chronicle.here()
    at_table = posting is not Posting.AWAY
    visibility = _visibility(saga, session, values, character_id)
    for one in each:
        problem = (
            chronicle.why_not_form_roll(
                saga,
                session,
                one,
                visibility,
                who,
                suffered=suffered and one == character_id,
            )
            if at_table
            else table_rules.why_not_roll_for(
                saga, session, who, one, chronicle.PUBLIC, for_no_one=True
            )
        )
        if problem:
            return problem
    if (
        entering_dice
        and at_table
        and visibility == chronicle.BLIND
        and who != chronicle.storyguide_of(session, saga)
    ):
        return BLIND_IS_THE_STORYGUIDE_S
    return None


def _copied(saga: Saga) -> Saga:
    """A deep copy of the saga for a trial to play on."""
    return copy.deepcopy(saga)


def why_not_draw(
    saga: Saga,
    character_ids: Sequence[str],
    values: dict[str, Any],
    *,
    suffered: bool = False,
) -> str | None:
    """Why the person here may not draw the dice of each of
    `character_ids` at a Session, each seen as its own roll would be, or
    None: for a form whose rolls follow one another (a tomb's Overcome
    It), to refuse before its first die rather than part way. Rolls
    `suffered` ask only that each is alive (`_why_not_roll`)."""
    for one in character_ids:
        if problem := _why_not_roll(
            saga, values, one, (one,), Posting.AS_BUILT, suffered=suffered
        ):
            return problem
    return None


def _trial(
    saga: Saga, build: Build, values: dict[str, Any], faces: tuple[int, ...]
) -> int:
    """Play the form `build` makes on a deep copy of the saga with the faces
    entered so far: NeedDie when it needs another, else how many of the
    faces it left unused."""
    tried = {k: v for k, v in values.items() if k != VISIBILITY}
    posts = chronicle.under_way(saga) is not None
    source = entering.EnteringDice(faces)
    with _playing(source, trying=True, posts=posts):
        build(_copied(saga), dice()).apply(tried)
    return source.unused()


@dataclasses.dataclass(frozen=True)
class Tabled:
    """A roll whose dice a person enters in a table of their own (Advance
    Season's, forms/season_dice) rather than die by die: whether every die
    is theirs (`every`, Every die entered), a play on a fresh copy of the
    saga drawing from the source given (`trial`), the real play on the
    saga drawing from the source the table serves (`play`), and where the
    dice the app rolls come from (`source`)."""

    every: bool
    trial: Callable[[random.Random], object]
    play: Callable[[random.Random], Any]
    source: Callable[[], random.Random]


def _tabled(
    saga: Saga,
    build: Build,
    made: Callable[[random.Random], Form],
    why_not: Callable[[dict[str, Any]], str | None],
    values: dict[str, Any],
    to: Callable[[Tabled], Any],
) -> Any:
    """I'll roll it for a roll that asks for its dice in a table (`to`):
    its trials play on a fresh copy with no record gone (the real play
    says so), and the real play asks again whether the person may roll."""
    if problem := why_not(values):
        return notes(problem)

    def tried(source: random.Random) -> None:
        with _playing(source, trying=True):
            try:
                build(_copied(saga), source).apply(values)
            except entering.Gone:
                pass  # nothing to ask for: the real play says it is gone

    @_unless_gone
    def played(source: random.Random) -> Any:
        if problem := why_not(values):
            return notes(problem)
        with _playing(source):
            return made(source).apply(values)

    return to(Tabled(entering.every(saga), tried, played, plain_source))


def _first_need(
    saga: Saga, build: Build, values: dict[str, Any]
) -> entering.NeedDie | None:
    """The first die playing the form `build` makes needs (a trial on a
    copy), or None when it draws none."""
    try:
        _trial(saga, build, values, ())
    except entering.NeedDie as need:
        return need
    return None


def _unless_gone[**P](
    play: Callable[P, Any],
) -> Callable[P, Any]:
    """`play`, ending saying so when the record its roll was for is gone
    (`entered_dice.Gone`)."""

    def guarded(*args: P.args, **kwargs: P.kwargs) -> Any:
        try:
            return play(*args, **kwargs)
        except entering.Gone as gone:
            return notes(str(gone))

    return guarded


def rolled(
    saga: Saga,
    build: Build,
    *,
    rng: random.Random | None = None,
    character_id: str = "",
    where: str = "",
    posting: Posting = Posting.TABLE,
    also: Callable[[dict[str, Any]], Sequence[str]] | None = None,
    dice_if: Callable[[dict[str, Any]], bool] | None = None,
    suffered: bool = False,
    tabled: Callable[[Tabled], Any] | None = None,
    closed_as: dict[str, Any] | None = None,
) -> Form:
    """The rolling form `build` makes, with the Dice choice while the saga
    allows entered dice (ADR 0032, as amended), shown only while `dice_if`
    says the values roll (an edit form that rolls only when it gains
    something), and values it says roll nothing are saved with no trial;
    under Every die entered, always I'll roll it, with no
    choice. Roll for me plays it as
    before: a Table roll (`form`), or as built (`posting`). I'll roll it
    plays it on a deep copy of the saga with the faces entered so far,
    asks for each whole die it still needs (`entered_dice.roll_prompt`,
    headed `where`), and once it needs none plays it for real on the saga
    with those faces: stopping part way leaves the saga, the Chronicle and
    every Diary as they were. A roll that needs no die at all is played as
    Roll for me, unmarked. `also` names, from the values, the other
    characters whose dice it draws (a Certamen rival): at a Session the
    person rolling, either way, must be one who may roll for them too. A
    roll never made at the table (AWAY: Recovery, rolled abed) asks only
    that, not whether its character can act or who sees it; a roll its
    character `suffered` (Take Harm) is made at the table whether or not
    they can act. A record gone (`entered_dice.Gone`) ends either way
    saying so. A long run of rolls (pre-play aging's years) asks for its
    dice in a table instead (`tabled`, given the trial and the real play):
    its trials play no record gone, and its real play asks again whether
    the person may roll. With `closed_as`, closing the form, or any die's
    prompt it opens, saves it with those values and the app's dice (a
    question whose silence has a meaning: Wizard's Twilight, resisted)."""

    def made(source: random.Random) -> Form:
        built = build(saga, source)
        if posting is Posting.TABLE:
            return form(built, saga, character_id=character_id, suffered=suffered)
        return built

    outer = made(rng if rng is not None else dice())

    def others(values: dict[str, Any]) -> Sequence[str]:
        return [c for c in also(values) if c] if also is not None else ()

    @_unless_gone
    def for_me(values: dict[str, Any], draws: bool | None = None) -> Any:
        # A Table roll asks of its own character at its first die (`form`);
        # any other asks here, only if it draws one.
        mine = ()
        if (
            character_id
            and posting is not Posting.TABLE
            and chronicle.under_way(saga) is not None
        ):
            if draws is None:
                draws = _first_need(saga, build, values) is not None
            mine = (character_id,) if draws else ()
        problem = _why_not_roll(
            saga,
            values,
            character_id,
            (*mine, *others(values)),
            posting,
            suffered=suffered,
        )
        return notes(problem) if problem else outer.apply(values)

    def rolls(values: dict[str, Any]) -> bool:
        # Values `dice_if` says roll nothing play no trial on a copy.
        return dice_if is None or dice_if(values)

    def saved(values: dict[str, Any]) -> Any:
        return for_me(values, draws=None if rolls(values) else False)

    closing = None if closed_as is None else (lambda: saved(closed_as))

    if not entering.offered(saga):
        return dataclasses.replace(outer, apply=saved, closed=closing)
    # None under Every die entered: every roll is the person's.
    choice = [
        field if dice_if is None else dataclasses.replace(field, show_if=dice_if)
        for field in entering.dice_fields(saga)
    ]
    title = plain(outer.title)

    def why_not(values: dict[str, Any]) -> str | None:
        return _why_not_roll(
            saga,
            values,
            character_id,
            (character_id, *others(values)),
            posting,
            entering_dice=True,
            suffered=suffered,
        )

    def asked(
        values: dict[str, Any], faces: tuple[int, ...], need: entering.NeedDie
    ) -> Form:
        prompt = entering.roll_prompt(
            where or title, need, lambda more: play(values, (*faces, *more))
        )
        return dataclasses.replace(prompt, closed=closing)

    @_unless_gone
    def play(values: dict[str, Any], faces: tuple[int, ...]) -> Any:
        try:
            unused = _trial(saga, build, values, faces)
        except entering.NeedDie as need:
            return asked(values, faces, need)
        if unused == len(faces):
            # It needs no die now (its record gone, its plan changed): it
            # is made as a roll needing none is, unmarked.
            return for_me(values, draws=False)
        if unused:
            return notes(FACES_CHANGED)
        if problem := why_not(values):
            return notes(problem)
        source = entering.EnteringDice(faces)
        with _playing(source):
            real = made(dice())
            try:
                result = real.apply(values)
            except entering.NeedDie:
                return notes(REAL_PLAY_NEEDED_MORE)
        if source.unused() and (result is None or isinstance(result, list)):
            shown: list[str] = result or []
            return [*shown, FACES_LEFT_OVER]
        if source.unused() and isinstance(result, Then):
            return result.telling(escape(FACES_LEFT_OVER))
        return result

    @_unless_gone
    def apply(values: dict[str, Any]) -> Any:
        rest = {k: v for k, v in values.items() if k != "dice"}
        if not rolls(rest):
            return for_me(rest, draws=False)
        if not entering.chosen(saga, values):
            return for_me(rest)
        if tabled is not None:
            return _tabled(saga, build, made, why_not, rest, tabled)
        need = _first_need(saga, build, rest)
        if need is None:
            return for_me(rest, draws=False)  # no die to enter
        if problem := why_not(rest):
            return notes(problem)
        return asked(rest, (), need)

    return dataclasses.replace(
        outer, fields=lambda: [*outer.fields(), *choice], apply=apply, closed=closing
    )


def away(
    saga: Saga,
    build: Build,
    *,
    rng: random.Random | None = None,
    character_id: str = "",
    where: str = "",
    also: Callable[[dict[str, Any]], Sequence[str]] | None = None,
    dice_if: Callable[[dict[str, Any]], bool] | None = None,
    tabled: Callable[[Tabled], Any] | None = None,
) -> Form:
    """A roll a person starts away from any scene (a season's business, a
    workshop, a laboratory, a sickbed), on the one wrapper (`rolled`):
    rolled for them or entered, its dice line under its result
    (`off_the_table`), never posted and never asking who sees it."""
    return rolled(
        saga,
        lambda on, source: off_the_table(build(on, source)),
        rng=rng,
        character_id=character_id,
        where=where,
        posting=Posting.AWAY,
        also=also,
        dice_if=dice_if,
        tabled=tabled,
    )


def away_for(
    saga: Saga,
    character: Character,
    rng: random.Random | None,
    form: Callable[[Saga, Character, random.Random], Form],
    *,
    dice_if: Callable[[dict[str, Any]], bool] | None = None,
    tabled: Callable[[Tabled], Any] | None = None,
) -> Form:
    """`form(on, character, source)`, a roll of `character`'s away from
    any scene (`away`), the character looked up afresh on the saga each
    play is made on."""
    character_id = character.id

    def build(on: Saga, source: random.Random) -> Form:
        return form(on, entering.found(on.character(character_id)), source)

    return away(
        saga,
        build,
        rng=rng,
        character_id=character_id,
        where=character.name,
        dice_if=dice_if,
        tabled=tabled,
    )


class Submit(Protocol):
    """How a Free roll's request reaches the host's Chronicle (a Table's
    `roll`, at_table.Table.roll): the request, and the faces entered for
    it if any; it says why it was refused, or None."""

    def __call__(
        self, request: chronicle.RollRequest, faces: tuple[int, ...] = (), /
    ) -> str | None: ...


def entered_roll(
    saga: Saga,
    request: chronicle.RollRequest,
    submit: Submit,
    faces: tuple[int, ...] = (),
) -> Any:
    """A Free roll (or a typed `/roll`) whose die a person enters (ADR
    0032): the roll is tried with the faces so far, the whole die it lacks
    asked for (a stress 1's next throw, a first 0's botch dice: DE p. 7),
    and once it lacks none `submit` gets the request with its faces. The
    notes say why it was refused, if it was."""
    source = entering.EnteringDice(faces)
    found = saga.character(request.character_id) if request.character_id else None
    name = found.name if found is not None else ""
    label = request.for_what or name or "Free roll"
    source.rolling(label[:1].upper() + label[1:])
    try:
        chronicle.rolled_for(saga, request, source)
    except entering.NeedDie as need:
        return entering.roll_prompt(
            name or "Free roll",
            need,
            lambda more: entered_roll(saga, request, submit, (*faces, *more)),
        )
    except ValueError as problem:
        return notes(str(problem))
    refused = submit(request, faces)
    return notes(refused) if refused else []
