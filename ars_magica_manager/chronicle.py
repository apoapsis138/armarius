"""A Session's Chronicle: everything rolled while it is Under way, kept by
the host in a file of its own beside the saga (ADRs 0018 and 0020).

Begin Session opens it and End Session closes it; only the Session's
storyguide does either, and at most one Session of a saga is Under way.
Every entry has the same envelope (its number within the Session, time,
kind, author, Audience, and a body by kind) and nothing is ever changed or
removed: a Strike (stored as kind `void`) is a new entry naming the roll
it takes from the count, and a Confidence spend a new entry naming the
roll it raises.

Pattern: Command. A RollRequest is what to roll, as data (for a roll from
the sheet, the Characteristic, the Ability and whether a Specialty
applies, never a number); `free_roll` carries it out once, at the host,
with the host's own source of chance, working a sheet roll's terms out
from the saga as it stands, and the Chronicle is the list of the commands
carried out. Asking again makes a second roll, never a replacement.

Who may see an entry is decided here, once: `sees` is the one audience
filter every reader goes through (the host's own window now; seats and
the desktop pane later). The host's computer keeps the whole file,
whatever each entry's Audience, and the help says so.

The file is JSON Lines at `chronicles/<saga id>/<session id>.jsonl` in the
save folder, flushed per entry; a last line left half-written (the app
stopped mid-write) is dropped when it is read back.

Two processes write it: the Storyguide's window, and the Remote seat
listener (remote/serve.py), which runs apart from the window. The file is
the one Chronicle: each writer holds its lock, reads what the other wrote
since, and numbers the new entry from the file, never from its own copy;
each catches up with `refresh`, telling its subscribers of every entry new
to it.
"""

from __future__ import annotations

import datetime
import json
import os
import random
import secrets
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any, Final, Literal, NotRequired, Protocol, TypedDict

from . import (
    dice_text,
    paths,
    references,
    roll_record,
    sessions,
    shapes,
    table_rules,
    viewing,
)
from .files import held_lock
from .markup import escape
from .models import SUPERNATURAL_CATEGORIES, Ability, Character, Saga, Season, Session
from .models.common import is_one_of
from .models.definitions import ROLL_CHARACTERISTICS
from .rules import (
    bjornaer,
    conditions,
    confidence,
    creation_access,
    derived,
    dice,
    realms,
    roll_engine,
    scores,
)
from .rules import characteristics as characteristic_rules
from .rules import hedge_casting as hc
from .rules.breakdown import Line
from .rules.spell_effects import ConditionBody, WoundBody

# -- Audience --

TABLE: Final = "table"
STORYGUIDE: Final = "storyguide"
CHOSEN: Final = "chosen"


@dataclass(frozen=True)
class Audience:
    """Who may see an entry: the Table (everyone at the Session), the
    Session's storyguide alone, or chosen Players (the Session's storyguide
    always sees those too)."""

    to: str
    players: list[str] = field(default_factory=list)


def table() -> Audience:
    return Audience(TABLE)


def storyguide_only() -> Audience:
    return Audience(STORYGUIDE)


def chosen(*players: str) -> Audience:
    return Audience(CHOSEN, list(players))


#: Who runs a Session; the rule lives with the Table's other rules.
storyguide_of = table_rules.storyguide_of


def here() -> str:
    """Who is using this copy of the app, as a person at a Session."""
    return person(viewing.current())


def person(viewer: viewing.Viewer) -> str:
    """Who `viewer` is at a Session: a signed-in Player's id, HOST for the
    host's own window as storyguide, "" for anyone else (the table)."""
    if viewer.player is not None:
        return viewer.player.id
    return viewing.HOST if viewer.hosts and viewer.is_storyguide else ""


# -- entries --

#: Every kind of entry this version writes: KINDS's keys. An entry's own
#: `kind` (and an account line's) stays a str: a Chronicle written by a
#: newer version may hold a kind this one doesn't know, which it keeps and
#: shows as UNKNOWN rather than reset.
EntryKind = Literal[
    "begin",
    "end",
    "roll",
    "form_roll",
    "dice_roll",
    "rolled",
    "void",
    "confidence",
    "mythic_feat",
    "request",
    "request_ease",
    "outcome",
    "message",
    "show",
    "withdrawn",
    "handout shared",
    "scene set",
    "scene ended",
    "who rolls",
    "fight begun",
    "blow",
    "spell effects",
    "fight ended",
    "turn",
]


@dataclass(frozen=True)
class Entry:
    """One line of a Chronicle. `for_you`: at a Remote seat, whether its
    host said the entry is for the seat's Player (ADR 0031); None in the
    host's own Chronicle, which works it out (for_whom), and never on file."""

    number: int
    time: str
    kind: str
    author: str
    audience: Audience
    body: dict[str, Any] = field(default_factory=dict)
    # Not part of what the entry is: a seat's copy equals the host's.
    for_you: bool | None = field(default=None, compare=False)


def _on_file(entry: Entry) -> dict[str, Any]:
    """`entry` as the Chronicle file keeps it."""
    kept = asdict(entry)
    del kept["for_you"]
    return kept


#: An entry whose body isn't its kind's (`checked`), as it is held in memory:
#: the file keeps what was written. No kind is named this.
DAMAGED = "damaged"


def sees(entry: Entry, who: str, session: Session, saga: Saga | None = None) -> bool:
    """Whether `who` may see `entry`: the audience filter. A damaged entry
    is seen by no one."""
    if entry.kind == DAMAGED:
        return False
    if entry.audience.to == TABLE:
        return True
    if who == storyguide_of(session, saga):
        return True
    return entry.audience.to == CHOSEN and who in entry.audience.players


#: The clock entries are stamped with (UTC).
def _now() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")


clock: Callable[[], str] = _now

#: The time zone entries are shown in: None for this computer's own.
shown_zone: datetime.tzinfo | None = None


def in_local_time(stamp: str) -> str:
    """An entry's UTC `stamp` in the time it is shown in (shown_zone), in
    the same form; a stamp that isn't a time is given back as it came."""
    try:
        when = datetime.datetime.fromisoformat(stamp)
    except ValueError:
        return stamp
    if when.tzinfo is None:
        return stamp
    try:
        moved = when.astimezone(shown_zone)
    except OverflowError, OSError:  # past the calendar's ends, or the OS's
        return stamp
    return moved.isoformat(timespec="seconds")


def shown_clock(stamp: str) -> str:
    """The hour and minute (HH:MM) of an entry's `stamp`, as shown."""
    return in_local_time(stamp)[11:16]


def shown_day(stamp: str) -> str:
    """The day (YYYY-MM-DD) of an entry's `stamp`, as shown."""
    return in_local_time(stamp)[:10]


#: An entry to write: its kind, author, Audience and body.
Written = tuple[str, str, "Audience", dict[str, Any]]


class HasEntries(Protocol):
    """A Chronicle as a reader holds it: the host's file-backed Chronicle,
    or what a Remote seat was sent (SeatChronicle)."""

    @property
    def entries(self) -> list[Entry]: ...


class Chronicle:
    """A Session's Chronicle: its entries in order, and its file."""

    def __init__(self, path: Path, entries: list[Entry]) -> None:
        self.path = path
        self.entries = entries
        self._listeners: list[Callable[[Entry], None]] = []
        #: The file's size when last read (-1: not read here yet).
        self._read_size = -1

    def subscribe(self, listener: Callable[[Entry], None]) -> Callable[[], None]:
        """Tell `listener` of each entry added from now on (Observer: a
        seat's event connection, the desktop pane). Returns the call that
        stops it."""
        self._listeners.append(listener)

        def stop() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return stop

    @property
    def closed(self) -> bool:
        """Ended: nothing more is written to it."""
        return bool(self.entries) and self.entries[-1].kind == END

    def since(self, number: int) -> list[Entry]:
        """The entries after `number` (0: all of them)."""
        return [e for e in self.entries if e.number > number]

    def seen_by(
        self, who: str, session: Session, saga: Saga | None = None
    ) -> list[Entry]:
        """The entries `who` may see, in order."""
        return [e for e in self.entries if sees(e, who, session, saga)]

    def add(
        self,
        kind: str,
        author: str,
        audience: Audience,
        body: dict[str, Any],
        then: Callable[[Entry], Written | None] | None = None,
        guard: Callable[[], str | None] | None = None,
    ) -> Entry:
        """Write a new entry at the end, flushed to the file before it
        counts: under the file's lock, after what another process wrote
        since, numbered from the file. `then` gives an entry that belongs
        with it (a Blind roll's line for its player), written in the same
        hold of the lock, so the two are on file before anyone is told.
        `guard`, asked once caught up under the lock, says why the entry
        may no longer be written (another copy did it first), or None. A
        body that isn't its kind's is refused, so nothing damaged is written."""
        problem = typed_problem(kind, body)
        if problem:
            raise ValueError(problem)
        wrong = body_problem(kind, body)
        if wrong:
            raise ValueError(f"A {kind} entry of the wrong shape: {wrong}")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with held_lock(_lock_of(self.path)):
            caught_up = self._catch_up(mend=True)
            if self.closed:
                self._tell(caught_up)
                raise ValueError("This Session has ended: its Chronicle is closed.")
            stale = guard() if guard is not None else None
            if stale:
                self._tell(caught_up)
                raise ValueError(stale)
            entry = Entry(len(self.entries) + 1, clock(), kind, author, audience, body)
            follows = then(entry) if then is not None else None
            wrong = body_problem(follows[0], follows[3]) if follows else None
            if follows and wrong:
                self._tell(caught_up)
                raise ValueError(f"A {follows[0]} entry of the wrong shape: {wrong}")
            written = [self._append(entry)]
            if follows is not None:
                written.append(self._write(*follows))
        # Subscribers are told once the lock is let go and all of it is on
        # file, so a slow or failing one never holds up the other process,
        # nor stops what belongs with the entry from being written.
        self._tell([*caught_up, *written])
        return entry

    def _write(
        self, kind: str, author: str, audience: Audience, body: dict[str, Any]
    ) -> Entry:
        """Append one entry (the file's lock held)."""
        return self._append(
            Entry(len(self.entries) + 1, clock(), kind, author, audience, body)
        )

    def _append(self, entry: Entry) -> Entry:
        """Append `entry`, numbered next (the file's lock held)."""
        with self.path.open("a", encoding="utf-8", newline="\n") as out:
            out.write(json.dumps(_on_file(entry), ensure_ascii=False) + "\n")
            out.flush()
            os.fsync(out.fileno())
        self.entries.append(entry)
        return entry

    def refresh(self) -> list[Entry]:
        """Catch up with what another process wrote since (Observer: each
        subscriber is told of every entry new here). A file no bigger than
        last read has nothing new, and isn't read again."""
        try:
            size = self.path.stat().st_size
        except FileNotFoundError:
            return []
        if size == self._read_size:
            return []
        fresh = self._catch_up()
        self._tell(fresh)
        return fresh

    def _catch_up(self, *, mend: bool = False) -> list[Entry]:
        """Read what is new in the file; `mend` (only with the file's lock
        held) cuts a half-written last line first."""
        found = _load(self.path, mend=mend, known=len(self.entries))
        try:
            self._read_size = self.path.stat().st_size
        except FileNotFoundError:
            self._read_size = 0
        fresh = found[len(self.entries) :]
        self.entries.extend(fresh)
        return fresh

    def _tell(self, entries: list[Entry]) -> None:
        for entry in entries:
            for listener in list(self._listeners):
                listener(entry)


def _lock_of(path: Path) -> Path:
    """The lock every writer of the Chronicle file `path` holds."""
    return path.with_name(f".{path.name}.lock")


def _safe(value: str, what: str) -> str:
    if not shapes.is_plain_id(value):
        raise ValueError(f"A {what} id can't name a Chronicle file: {value!r}")
    return value


def path_of(saga: Saga, session: Session) -> Path:
    """Where `session`'s Chronicle is kept."""
    return (
        paths.data_dir()
        / paths.CHRONICLES
        / _safe(saga.id, "saga")
        / f"{_safe(session.id, 'Session')}.jsonl"
    )


def files_of(saga_id: str) -> list[Path]:
    """Every Chronicle file of the saga `saga_id`, for its backups: none
    for an id no Chronicle file could be named by."""
    if not shapes.is_plain_id(saga_id):
        return []
    folder = paths.data_dir() / paths.CHRONICLES / saga_id
    return sorted(folder.glob("*.jsonl")) if folder.is_dir() else []


def _load(path: Path, *, mend: bool = False, known: int = 0) -> list[Entry]:
    """The entries in `path`; a last line left half-written is dropped, a
    damaged line before it refused (ValueError), and an entry whose body
    isn't its kind's held as DAMAGED (`checked`), past the first `known`
    (those a Chronicle holds already, checked when it read them). With
    `mend`, before more is written, the dropped half line is cut from the
    file too, so the next entry starts a line of its own."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return []
    lines = raw.split(b"\n")
    entries: list[Entry] = []
    whole = 0
    for index, line in enumerate(lines):
        if index == len(lines) - 1:
            break  # after the last newline: empty, or a half-written entry
        try:
            data = json.loads(line)
        except ValueError:
            raise ValueError(
                f"{path.name}, line {index + 1}: not a Chronicle entry"
            ) from None
        entry = shapes.build(Entry, data)
        entries.append(entry if index < known else checked(entry))
        whole += len(line) + 1
    if mend and whole < len(raw):
        with path.open("r+b") as out:
            out.truncate(whole)
    return entries


#: The Chronicles open in this copy of the app, by their file.
_open: dict[Path, Chronicle] = {}


def forget_open() -> None:
    """Forget the Chronicles open here, as a restart of the app does: each
    is read back from its file when next asked for."""
    _open.clear()


def read(saga: Saga, session: Session) -> Chronicle:
    """`session`'s Chronicle: the one open here, else read back from its
    file (after a restart while it is Under way, or once it has ended)."""
    path = path_of(saga, session)
    found = _open.get(path)
    if found is None:
        found = Chronicle(path, _load(path))
        if session.under_way:
            _open[path] = found
    return found


def has_chronicle(saga: Saga, session: Session) -> bool:
    """Whether `session` was ever begun, so has a Chronicle to read."""
    if session.under_way:
        return True
    try:
        return path_of(saga, session).is_file()
    except ValueError:
        return False


#: Why a played Session's Chronicle isn't read (played_session).
UNDER_WAY_NOTE = "That Session is under way: its Chronicle is in the pane."
NO_CHRONICLE_NOTE = "That Session has no Chronicle to read."


def played_session(saga: Saga, session_id: str) -> Session | str:
    """Session `session_id`, played and ended with a Chronicle to read
    back, or why not: the one under way is read as it is played."""
    session = sessions.find(saga, session_id)
    if session is not None and session.under_way:
        return UNDER_WAY_NOTE
    if session is None or not has_chronicle(saga, session):
        return NO_CHRONICLE_NOTE
    return session


# -- Begin and End Session --

BEGIN: Final = "begin"
END: Final = "end"


def under_way(saga: Saga) -> Session | None:
    """The saga's Session that is Under way, if any."""
    return next((s for s in saga.sessions if s.under_way), None)


def why_not_begin(saga: Saga, session: Session, who: str) -> str | None:
    """Why `who` may not Begin `session`, or None when they may."""
    if who != storyguide_of(session, saga):
        return "Only the Session's storyguide begins it."
    if session.played:
        return "This Session has been played."
    if session.under_way:
        return "This Session is already under way."
    if under_way(saga) is not None:
        return "Another Session is under way: end it first."
    try:
        path = path_of(saga, session)
    except ValueError as problem:
        return str(problem)
    if path.is_file() and Chronicle(path, _load(path)).closed:
        return "This Session has ended: its Chronicle is closed."
    return None


def why_not_end(session: Session, who: str, saga: Saga | None = None) -> str | None:
    """Why `who` may not End `session`, or None when they may."""
    if not session.under_way:
        return "This Session isn't under way."
    if who != storyguide_of(session, saga):
        return "Only the Session's storyguide ends it."
    return None


def begin(saga: Saga, session: Session, *, by: str) -> Chronicle:
    """Begin `session`: it is Under way, and its Chronicle opens."""
    problem = why_not_begin(saga, session, by)
    if problem:
        raise ValueError(problem)
    path = path_of(saga, session)
    book = Chronicle(path, _load(path))
    book.add(BEGIN, by, table(), {})
    session.under_way = True
    _open[path] = book
    return book


def end(saga: Saga, session: Session, *, by: str) -> Chronicle:
    """End `session`: it is Played, and its Chronicle closes, kept beside
    the saga to read."""
    problem = why_not_end(session, by, saga)
    if problem:
        raise ValueError(problem)
    book = read(saga, session)
    book.add(END, by, table(), {})
    spend_at_end(saga, book)
    session.under_way = False
    session.played = True
    _open.pop(book.path, None)
    return book


# -- rolling --

PUBLIC = table_rules.PUBLIC
PRIVATE = table_rules.PRIVATE
BLIND = table_rules.BLIND

ROLL: Final = "roll"
ROLLED: Final = "rolled"
#: A Strike: the storyguide takes a roll from the count. Stored as "void",
#: the word it was first written under, so every Chronicle file reads back.
VOID: Final = "void"
CONFIDENCE: Final = "confidence"
MYTHIC_FEAT: Final = "mythic_feat"

#: Extra botch dice for an Ability used with no score in it (DE p. 157).
UNTRAINED_BOTCH_DICE = 3
#: What one Confidence Point adds to a roll's total (DE p. 29).
CONFIDENCE_BONUS = 3


@dataclass(frozen=True)
class SheetRoll:
    """What a roll from the sheet asks for: a Characteristic (as the book
    names it, "Dexterity"), an Ability or none, and whether a Specialty of
    that Ability applies. The scores come from the saga at the host."""

    characteristic: str
    ability: str = ""
    specialty: bool = False
    #: The aura it is rolled in, for a supernatural Ability (scene_aura):
    #: its score and realm ("" for none), and whether in a regio.
    aura: int = 0
    aura_realm: str = ""
    in_regio: bool = False


@dataclass(frozen=True)
class RollRequest:
    """A roll, as data: a stress or simple die, the modifier the roller
    typed (for a roll from the sheet, anything beyond the sheet), the
    botch dice, an optional Ease Factor, what it is for, the character it
    is for (none: the storyguide's own), who may see it (PUBLIC, PRIVATE or
    BLIND) and, for a roll from the sheet, what on the sheet it rolls."""

    stress: bool = True
    modifier: int = 0
    botch_dice: int = 1
    ease_factor: int | None = None
    for_what: str = ""
    character_id: str = ""
    visibility: str = PUBLIC
    sheet: SheetRoll | None = None


#: The most botch dice a roll takes (DE p. 8's table goes to ten).
MOST_BOTCH_DICE = 10
#: The largest modifier, either way, and Ease Factor a roll takes (as a
#: Remote seat may send them).
MOST_MODIFIER = 99
MOST_EASE_FACTOR = 99
#: The most a roll's For may say (as a Remote seat may send it), and why
#: longer is refused.
FOR_LIMIT = 120
FOR_TOO_LONG = f"For: at most {FOR_LIMIT} characters."


def _for_problem(kind: str, for_what: str) -> str | None:
    """Why a roll of `kind` may not say it is `for_what`, or None."""
    if len(for_what) > FOR_LIMIT:
        return FOR_TOO_LONG
    return typed_problem(kind, {"for": for_what})


def out_of_range(request: RollRequest) -> str | None:
    """Why `request`'s numbers can't be rolled, or None when they can."""
    if not 0 <= request.botch_dice <= MOST_BOTCH_DICE:
        return f"Botch dice: from 0 to {MOST_BOTCH_DICE}."
    if not -MOST_MODIFIER <= request.modifier <= MOST_MODIFIER:
        return f"Modifier: from -{MOST_MODIFIER} to +{MOST_MODIFIER}."
    if request.ease_factor is not None and not (
        0 <= request.ease_factor <= MOST_EASE_FACTOR
    ):
        return f"Ease Factor: from 0 to {MOST_EASE_FACTOR}."
    return None


#: One part of a roll's modifier, as the roll shows it: its label and
#: its amount.
Term = tuple[str, int]


def _character(saga: Saga, character_id: str) -> Character | None:
    return next((c for c in saga.characters if c.id == character_id), None)


why_not_act = table_rules.why_not_act


def sheet_terms(saga: Saga, request: RollRequest) -> tuple[list[Term], int]:
    """A roll's terms, and the botch dice it adds. For a roll from the
    sheet: the Characteristic (an animal's Intelligence named Cunning, DE
    p. 436), the Ability (+1 with its Specialty, and any
    fixed bonus such as Puissant), the wound and Fatigue penalties as the
    character's Virtues and Flaws adjust them (DE pp. 403-404), and
    anything typed beyond; an Ability with no score is rolled at 0 with
    three extra botch dice (DE p. 157). A Free roll's one term is its
    modifier. ValueError says why the sheet can't be rolled."""
    asked = _sheet_roll_inputs(saga, request)
    if asked is None:
        breakdown, extra = (
            roll_engine.run(FREE_ROLL, roll_engine.SagaOnly(saga), request),
            0,
        )
    else:
        breakdown = roll_engine.run(SHEET_ROLL, *asked)
        extra = roll_engine.count_dice(SHEET_BOTCH_DICE, *asked)
    return _terms(breakdown), extra


def _terms(breakdown: roll_engine.Breakdown) -> list[Term]:
    return [(label, int(amount)) for label, amount in roll_engine.to_terms(breakdown)]


def _sheet_roll_inputs(
    saga: Saga, request: RollRequest
) -> tuple[roll_engine.RollContext, _Sheet] | None:
    sheet = request.sheet
    if sheet is None:
        return None
    character = _character(saga, request.character_id)
    if character is None:
        raise ValueError("Roll from a character's sheet.")
    if sheet.characteristic not in ROLL_CHARACTERISTICS:
        raise ValueError("Choose a Characteristic.")
    problem = why_not_act(character)
    if problem:
        raise ValueError(problem)
    character = bjornaer.as_played(character)
    wanted = sheet.ability.casefold()
    held = next((a for a in character.abilities if a.name.casefold() == wanted), None)
    if held is not None:
        sheet = replace(sheet, ability=held.name)
    if sheet.ability:
        if held is None and scores.needs_experience(sheet.ability):
            raise ValueError(f"{sheet.ability} can't be used without experience in it.")
        if sheet.specialty and (held is None or not held.specialty):
            raise ValueError(f"{character.name} has no Specialty in {sheet.ability}.")
    elif sheet.specialty:
        raise ValueError("A Specialty belongs to an Ability.")
    context = roll_engine.RollContext(
        roller=character,
        saga=saga,
        aura=sheet.aura,
        aura_realm=sheet.aura_realm or realms.HERMETIC,
        in_regio=sheet.in_regio,
    )
    return context, _Sheet(character, sheet, held, request.modifier, request.botch_dice)


@dataclass(frozen=True)
class _Sheet:
    """What a roll from the sheet is made of: who rolls, what they chose,
    the Ability as they hold it (None when they don't), and the modifier
    and botch dice typed beyond."""

    character: Character
    sheet: SheetRoll
    held: Ability | None
    modifier: int
    botch_dice: int


SHEET_SOURCE = "Ars Magica Definitive Edition, Abilities, p. 157"
AURA_SOURCE = "Ars Magica Definitive Edition, Realm Interaction, pp. 410-411"


def _characteristic_line(_: roll_engine.RollContext, roll: _Sheet) -> list[Line]:
    """The Characteristic (an animal's Intelligence named Cunning, DE
    p. 436)."""
    key = roll.sheet.characteristic.lower()
    label = characteristic_rules.shown_name(key, roll.character.animal is not None)
    value = getattr(roll.character.characteristics, key)
    return [Line(label.title(), amount=value, source=SHEET_SOURCE)]


def _ability_lines(_: roll_engine.RollContext, roll: _Sheet) -> list[Line]:
    """The Ability's own score, each Condition on it on a line of its own
    (ADR 0002), its fixed bonus (Puissant) and +1 with its Specialty; one
    with no score is rolled at 0 (DE p. 157)."""
    name, character = roll.sheet.ability, roll.character
    if not name:
        return []
    held = scores.condition_parts(character, "ability_score_effective", name)
    bonus = scores.ability_bonus(character.virtues_flaws, name)[0]
    changed = sum(amount for _name, amount in held)
    own = scores.effective_ability(character, name) - bonus - changed
    label = name if roll.held is not None else f"{name} (no score)"
    lines = [Line(label, amount=own, source=SHEET_SOURCE)]
    lines += [Line(n, amount=a, source=conditions.KIND) for n, a in held]
    if bonus:
        lines.append(Line(f"{name} bonus", amount=bonus, source=SHEET_SOURCE))
    if roll.sheet.specialty and roll.held is not None:
        specialty = f"Specialty ({roll.held.specialty})"
        lines.append(Line(specialty, amount=1, source=SHEET_SOURCE))
    return lines


def _aura_line(context: roll_engine.RollContext, roll: _Sheet) -> list[Line]:
    """The aura on a supernatural Ability, read for the Ability's own
    realm (DE p. 411): none for a mundane Ability, or no aura."""
    sheet = roll.sheet
    if not sheet.aura_realm or not supernatural(sheet.ability):
        return []
    own = ability_realm(
        roll.character, sheet.ability, aura=context.aura, aura_realm=context.aura_realm
    )
    modifier = realms.aura_modifier(own, context.aura_realm, context.aura)
    label = f"Aura, {context.aura_realm} {context.aura}"
    return [Line(label, amount=modifier, source=AURA_SOURCE)]


def _body_lines(_: roll_engine.RollContext, roll: _Sheet) -> list[Line]:
    """The wound and Fatigue penalties as the character's Virtues and
    Flaws adjust them (DE pp. 403-404)."""
    return derived.body_lines(roll.character)


def _modifier_line(_: roll_engine.RollContext, roll: _Sheet) -> list[Line]:
    """Anything typed beyond the sheet."""
    return [Line("Modifier", amount=roll.modifier)] if roll.modifier else []


def _sheet_botch_dice(context: roll_engine.RollContext, roll: _Sheet) -> int:
    """The botch dice typed, and those the sheet adds."""
    return roll.botch_dice + roll_engine.count_dice(SHEET_BOTCH_DICE, context, roll)


SHEET_ROLL = roll_engine.RollKind[_Sheet](
    "Roll from the sheet",
    sources=(
        _characteristic_line,
        _ability_lines,
        _aura_line,
        _body_lines,
        _modifier_line,
    ),
    botch_dice=_sheet_botch_dice,
)


def _untrained_dice(_context: roll_engine.RollContext | None, roll: _Sheet) -> int:
    """Three more botch dice for an Ability with no score (DE p. 157)."""
    return UNTRAINED_BOTCH_DICE if roll.sheet.ability and roll.held is None else 0


def _foreign_aura_dice(_context: roll_engine.RollContext | None, roll: _Sheet) -> int:
    """One botch die a point of a foreign realm's aura, twice that in a
    regio (DE pp. 411, 422), on a supernatural Ability."""
    sheet = roll.sheet
    if not sheet.aura_realm or not supernatural(sheet.ability):
        return 0
    own = ability_realm(
        roll.character, sheet.ability, aura=sheet.aura, aura_realm=sheet.aura_realm
    )
    return realms.extra_botch_dice(
        own, sheet.aura_realm, sheet.aura, in_regio=sheet.in_regio
    )


SHEET_BOTCH_DICE = roll_engine.BotchKind[_Sheet](
    "Roll from the sheet", sources=(_untrained_dice, _foreign_aura_dice)
)


def _free_modifier(_: roll_engine.SagaOnly[Saga], request: RollRequest) -> list[Line]:
    return [Line("Modifier", amount=request.modifier)]


def _free_botch_dice(_: roll_engine.SagaOnly[Saga], request: RollRequest) -> int:
    """The botch dice typed."""
    return request.botch_dice


FREE_ROLL = roll_engine.RollKind[RollRequest, roll_engine.SagaOnly[Saga]](
    "Free roll", sources=(_free_modifier,), botch_dice=_free_botch_dice
)


def ability_realm(
    character: Character,
    name: str,
    *,
    aura: int = 0,
    aura_realm: str = realms.HERMETIC,
) -> str:
    """The realm a supernatural Ability belongs to (DE p. 411): its own
    entry's (a saga's own Ability may be Faerie), a hedge Art's as its
    casting reads it, else Magic, as most are."""
    entry = scores.ability_def(name)
    if entry is not None and entry.realm:
        return entry.realm
    hedge = hc.ability_realm(character, name, aura=aura, aura_realm=aura_realm)
    return hedge or realms.HERMETIC


def supernatural(ability: str) -> bool:
    """Whether `ability` is a Supernatural Ability or a hedge Art, which an
    aura touches (DE p. 411)."""
    return bool(ability) and (
        creation_access.ability_category(ability) in SUPERNATURAL_CATEGORIES
    )


def why_not_roll(
    saga: Saga, session: Session, request: RollRequest, who: str
) -> str | None:
    """Why `who` may not make `request` at `session`, or None when they may:
    a player rolls only for a character they play tonight, the Session's
    storyguide for any character or none; only the storyguide rolls Blind."""
    numbers = out_of_range(request)
    if numbers:
        return numbers
    words = _for_problem(ROLL, request.for_what)
    if words:
        return words
    problem = table_rules.why_not_roll_for(
        saga, session, who, request.character_id, request.visibility
    )
    if problem:
        return problem
    try:
        sheet_terms(saga, request)
    except ValueError as problem:
        return str(problem)
    return None


def _character_name(saga: Saga, character_id: str) -> str:
    return next((c.name for c in saga.characters if c.id == character_id), "")


def _body(
    saga: Saga, request: RollRequest, result: dice.Roll, terms: list[Term]
) -> dict[str, Any]:
    """Everything the roll was, how its modifier was made, and every die
    face it showed. A roll from the sheet keeps its Characteristic's own
    name apart from the term's label (an animal's Intelligence is shown as
    Cunning)."""
    die = result.die
    sheet = {"characteristic": request.sheet.characteristic} if request.sheet else {}
    return sheet | {
        "terms": [list(term) for term in terms],
        "stress": die.stress,
        "faces": list(die.faces),
        "botch_faces": list(die.botch_faces),
        "die": die.value,
        "modifier": result.modifiers,
        "total": result.total,
        "botches": die.botches,
        "ease_factor": result.ease_factor,
        "succeeded": result.succeeded,
        "margin": result.margin,
        "for": request.for_what,
        "character_id": request.character_id,
        "character_name": _character_name(saga, request.character_id),
    }


def free_roll(
    book: Chronicle,
    saga: Saga,
    session: Session,
    request: RollRequest,
    *,
    by: str,
    rng: random.Random | None = None,
    entered_by: str = "",
) -> Entry:
    """Carry out `request` once at the host and write it to the Chronicle.
    A Blind roll's number goes to the Session's storyguide alone, with a
    line for the character's player saying only that it was rolled. With
    `entered_by` (who typed the faces `rng` gives), the line says so."""
    problem = why_not_roll(saga, session, request, by)
    if problem:
        raise ValueError(problem)
    links = {"entered_by": entered_by} if entered_by else {}
    return _carry_out(
        book, saga, session, request, by=by, rng=rng, player=None, links=links
    )


def rolled_for(
    saga: Saga, request: RollRequest, rng: random.Random
) -> tuple[list[Term], dice.Roll]:
    """`request`'s terms, and its die rolled once from `rng` on them: the
    roll a Free roll writes (raises ValueError for terms the sheet can't
    give)."""
    asked = _sheet_roll_inputs(saga, request)
    if asked is None:
        rolled = roll_engine.roll(
            FREE_ROLL,
            roll_engine.SagaOnly(saga),
            request,
            rng,
            stress=request.stress,
        )
    else:
        rolled = roll_engine.roll(SHEET_ROLL, *asked, rng, stress=request.stress)
    terms = _terms(rolled.breakdown)
    result = dice.Roll(
        modifiers=sum(amount for _label, amount in terms),
        die=rolled.die,
        ease_factor=request.ease_factor,
    )
    return terms, result


def _carry_out(
    book: Chronicle,
    saga: Saga,
    session: Session,
    request: RollRequest,
    *,
    by: str,
    rng: random.Random | None,
    player: str | None,
    links: dict[str, Any],
) -> Entry:
    """Roll `request` once (already checked) and write it: a Private roll
    seen by its roller, a Blind one's line told to `player` (None: whoever
    plays the character tonight). `links` join the roll's body (the Roll
    request it answers)."""
    terms, result = rolled_for(saga, request, rng or secrets.SystemRandom())
    body = _body(saga, request, result, terms) | links
    roll = roll_record.ease_roll(
        body["character_name"] or "The storyguide",
        request.for_what,
        terms,
        result.die,
        result.total,
        against=result.ease_factor,
    )
    body["rolls"] = [roll.entered(str(links.get("entered_by") or "")).as_body()]
    return _write_roll(
        book,
        saga,
        session,
        ROLL,
        body,
        visibility=request.visibility,
        character_id=request.character_id,
        for_what=request.for_what,
        by=by,
        player=player,
    )


def _write_roll(
    book: Chronicle,
    saga: Saga,
    session: Session,
    kind: str,
    body: dict[str, Any],
    *,
    visibility: str,
    character_id: str,
    for_what: str,
    by: str,
    player: str | None,
) -> Entry:
    """Write a roll of `kind` seen as `visibility` says: a Private roll by
    its roller, a Blind one by the storyguide alone, with a line told to
    `player` (None: whoever plays the character tonight) that it was
    rolled."""
    if player is None:
        player = table_rules.player_of(session, character_id)
        roller = by if by != storyguide_of(session, saga) else ""
    else:
        roller = player
    audience = {
        PUBLIC: table(),
        PRIVATE: chosen(roller) if roller else chosen(),
        BLIND: storyguide_only(),
    }[visibility]
    # Worked out before anything is written, so nothing can fail between
    # the roll and its line.
    name = _character_name(saga, character_id)
    # The storyguide sees their own Blind roll (a Solo cast's) already.
    blind = (
        visibility == BLIND and bool(player) and player != storyguide_of(session, saga)
    )

    def rolled(roll: Entry) -> Written | None:
        if not blind:
            return None
        told = {"roll": roll.number, "for": for_what, "character_name": name}
        return (ROLLED, by, chosen(player), told)

    return book.add(kind, by, audience, body, then=rolled)


# -- Table rolls made from a form --

#: A Table roll made from one of the app's rolling forms (table_rolls.py).
FORM_ROLL: Final = "form_roll"


def why_not_form_roll(
    saga: Saga,
    session: Session,
    character_id: str,
    visibility: str,
    who: str,
    *,
    suffered: bool = False,
) -> str | None:
    """Why `who` may not make a Table roll from a form, or None: the same
    who-may rule as every roll (table_rules), and a character who can't act
    rolls nothing, unless the roll is one they `suffered` (harm, DE p. 407,
    which falls on the living in any state: only the dead are refused). A
    form for no one in particular (a roll on a table) is anyone's to
    roll."""
    problem = table_rules.why_not_roll_for(
        saga, session, who, character_id, visibility, for_no_one=True
    )
    if problem:
        return problem
    character = _character(saga, character_id) if character_id else None
    if character is None:
        return None
    if suffered:
        return table_rules.why_not_suffer(character)
    return table_rules.why_not_act(character)


@dataclass(frozen=True)
class Thrown:
    """What a form's roll knows of its dice beyond the faces: the same
    faces as whole dice (when known), who typed them in (when someone
    did), the rolls they made, as the standard roll card draws them
    (roll_record), and whether its character `suffered` it (harm, made
    whether or not they can act: `why_not_form_roll`)."""

    whole: list[dict[str, Any]] | None = None
    entered_by: str = ""
    rolls: Sequence[roll_record.RollBody] = ()
    suffered: bool = False


#: A form's roll whose faces are all that is known of its dice.
FACES_ONLY = Thrown()


def form_roll(
    book: Chronicle,
    saga: Saga,
    session: Session,
    *,
    form: str,
    character_id: str,
    visibility: str,
    faces: list[int],
    lines: list[str],
    by: str,
    cancelled: bool = False,
    thrown: Thrown = FACES_ONLY,
    kept: FormRollKept | None = None,
) -> Entry:
    """Write a Table roll made from a form: the form's name, the
    character, every face the host drew for it in order (and what is
    `thrown`: the whole dice, who typed them in, the rolls they made), and
    the form's own result lines, word for word, with what else it `kept`
    (a spell's effects). A form cancelled after drawing is written all the
    same, with no result, so nobody re-rolls by cancelling. Checked as
    `why_not_form_roll`, suffered or not as `thrown` says (the entry
    doesn't record it)."""
    problem = why_not_form_roll(
        saga, session, character_id, visibility, by, suffered=thrown.suffered
    )
    if problem:
        raise ValueError(problem)
    whole = thrown.whole
    body: dict[str, Any] = {
        "form": form,
        "character_id": character_id,
        "character_name": _character_name(saga, character_id),
        "faces": list(faces),
        **({"dice": [dict(d) for d in whole]} if whole is not None else {}),
        "lines": list(lines),
        "cancelled": cancelled,
        **({"entered_by": thrown.entered_by} if thrown.entered_by else {}),
        **({} if cancelled or kept is None else dict(kept)),
        **(
            {"rolls": [dict(r) for r in thrown.rolls]}
            if thrown.rolls and not cancelled
            else {}
        ),
    }
    # Rolls too many for a seat's frame (a long certamen duel's) are left
    # out: the entry keeps its text card rather than reach the seats as one
    # too large to show.
    if len(json.dumps(body, ensure_ascii=False)) > ENTRY_LIMIT:
        body.pop("rolls", None)
    return _write_roll(
        book,
        saga,
        session,
        FORM_ROLL,
        body,
        visibility=visibility,
        character_id=character_id,
        for_what=form,
        by=by,
        player=None,
    )


def form_roll_line(body: dict[str, Any]) -> str:
    """A form's Table roll as a line: the form, the character, the dice
    (marked with who entered them, when someone did) and the form's own
    result."""
    who = f", {body['character_name']}" if body.get("character_name") else ""
    kept = body.get("dice")
    if isinstance(kept, list):
        shown = dice_text.dice_text(kept)
    else:  # written before whole dice were kept
        shown = "dice " + " ".join(str(face) for face in body["faces"])
    if body.get("entered_by"):
        shown += " " + dice_text.entered_mark(str(body["entered_by"]))
    said = " ".join(str(line) for line in body.get("lines", []))
    if body.get("cancelled"):
        # A roll kept before who entered it had its own field: the mark.
        entered = f" {said}" if said else ""
        return f"{body['form']}{who}: {shown}; drawn, then cancelled{entered}."
    return f"{body['form']}{who}: {shown}; {said}".rstrip("; ")


# -- other tabletops' dice --

#: Other dice than Ars Magica's (`/roll 3d6+2`): never from a sheet.
DICE_ROLL: Final = "dice_roll"

#: The most dice one dice roll throws, and the fewest and most sides.
MOST_DICE = 20
FEWEST_SIDES = 2
MOST_SIDES = 100


@dataclass(frozen=True)
class DiceRequest:
    """Other dice, as data: how many, of how many sides, the modifier,
    what for, the character rolled as (none: out of character) and who
    may see it. Faces and total are the host's to draw."""

    count: int = 1
    sides: int = 100
    modifier: int = 0
    for_what: str = ""
    character_id: str = ""
    visibility: str = PUBLIC


def dice_out_of_range(request: DiceRequest) -> str | None:
    """Why `request`'s numbers can't be rolled, or None when they can."""
    if not 1 <= request.count <= MOST_DICE:
        return f"Dice: from 1 to {MOST_DICE}."
    if not FEWEST_SIDES <= request.sides <= MOST_SIDES:
        return f"Sides: from {FEWEST_SIDES} to {MOST_SIDES}."
    if not -MOST_MODIFIER <= request.modifier <= MOST_MODIFIER:
        return f"Modifier: from -{MOST_MODIFIER} to +{MOST_MODIFIER}."
    return None


def other_faces_problem(request: DiceRequest, faces: Sequence[int]) -> str | None:
    """Why `faces` can't be what `request`'s dice showed (None when they
    can): one face for each die, each 1 to its sides, as read."""
    if len(faces) != request.count:
        return (
            f"The roll takes {request.count} dice, but {len(faces)} faces "
            "were entered: nothing was rolled."
        )
    for face in faces:
        if not 1 <= face <= request.sides:
            return f"A d{request.sides}'s face is 1 to {request.sides}: one is {face}."
    return None


def why_not_dice(
    saga: Saga, session: Session, request: DiceRequest, who: str
) -> str | None:
    """Why `who` may not roll `request` at `session`, or None: the numbers
    in bounds, the words as anyone's, and the who-may rule every roll
    shares (anyone rolls out of character; a character as Free roll, and,
    as there, whatever state the character is in)."""
    problem = dice_out_of_range(request) or _for_problem(DICE_ROLL, request.for_what)
    if problem:
        return problem
    return table_rules.why_not_roll_for(
        saga,
        session,
        who,
        request.character_id,
        request.visibility,
        for_no_one=True,
    )


def dice_roll(
    book: Chronicle,
    saga: Saga,
    session: Session,
    request: DiceRequest,
    *,
    by: str,
    rng: random.Random | None = None,
    faces: Sequence[int] = (),
    entered_by: str = "",
) -> Entry:
    """Roll `request` once at the host, each die from its source, and
    write it, seen as any roll is. With `faces` (one for each die, as read)
    nothing is drawn, and `entered_by` (who typed them) marks the line."""
    problem = why_not_dice(saga, session, request, by) or (
        other_faces_problem(request, faces) if faces else None
    )
    if problem:
        raise ValueError(problem)
    if faces:
        drawn = list(faces)
    else:
        source = rng or secrets.SystemRandom()
        drawn = [dice.die(source, request.sides) for _ in range(request.count)]
    body = {
        "count": request.count,
        "sides": request.sides,
        "faces": drawn,
        "modifier": request.modifier,
        "total": sum(drawn) + request.modifier,
        "for": request.for_what,
        "character_id": request.character_id,
        "character_name": _character_name(saga, request.character_id),
        "author_name": name_at(saga, session, by),
        **({"entered_by": entered_by} if entered_by else {}),
    }
    return _write_roll(
        book,
        saga,
        session,
        DICE_ROLL,
        body,
        visibility=request.visibility,
        character_id=request.character_id,
        for_what=request.for_what,
        by=by,
        player=None,
    )


def dice_expression(count: int, sides: int, modifier: int) -> str:
    """Dice as the notation writes them: "3d6+2", "1d100"."""
    return f"{count}d{sides}" + (f"{modifier:+d}" if modifier else "")


def dice_roll_line(body: dict[str, Any]) -> str:
    """A dice roll as a line: who, what for, the dice, each face, and the
    total where there is more than one term."""
    who = str(body["character_name"] or body["author_name"])
    what = f" ({body['for']})" if body["for"] else ""
    terms = dice_terms(body["faces"], int(body["modifier"]))
    said = ", ".join(terms)
    if len(terms) > 1:
        said += f" = {body['total']}"
    expression = dice_expression(
        int(body["count"]), int(body["sides"]), int(body["modifier"])
    )
    if body.get("entered_by"):
        said += " " + dice_text.entered_mark(str(body["entered_by"]))
    return f"{who[:1].upper()}{who[1:]}{what}: {expression}: {said}"


def dice_terms(faces: list[int], modifier: int) -> list[str]:
    """A dice roll's terms as read: each face, then the modifier if any."""
    return [str(face) for face in faces] + ([f"{modifier:+d}"] if modifier else [])


def strike(
    book: Chronicle,
    session: Session,
    number: int,
    reason: str,
    *,
    by: str,
    saga: Saga | None = None,
) -> Entry:
    """Strike roll `number` from the count, with a reason; the roll stays.
    The Strike is seen by whoever saw the roll."""
    if by != storyguide_of(session, saga):
        raise ValueError("Only the Session's storyguide strikes a roll.")
    if not reason.strip():
        raise ValueError("Say why the roll doesn't count.")
    words = typed_problem(VOID, {"reason": reason})
    if words:
        raise ValueError(words)
    target = entry_at(book, number)
    if target is None or not may_strike(target):
        raise ValueError("There is no such roll.")
    if number in voided(book):
        raise ValueError("That roll is already struck.")
    return book.add(
        VOID, by, target.audience, {"strikes": number, "reason": reason.strip()}
    )


def voided(book: HasEntries) -> dict[int, str]:
    """The rolls struck, by number, with the reason."""
    return {e.body["strikes"]: e.body["reason"] for e in book.entries if e.kind == VOID}


def entry_at(book: HasEntries, number: int) -> Entry | None:
    """Entry `number` of `book`, if it has one."""
    return next((e for e in book.entries if e.number == number), None)


def unconfirmed(book: HasEntries) -> set[int]:
    """The blows, and the spells cast from a form, whose effects still
    wait for the storyguide (the house rule CONFIRM_SPELL_EFFECTS), by
    number: neither confirmed (or turned down) nor struck, and a blow's
    fight not begun again since."""
    settled = {e.body["roll"] for e in book.entries if e.kind == SPELL_EFFECTS}
    struck = voided(book)
    waiting: dict[str, set[int]] = {}
    for e in book.entries:
        if e.kind == FIGHT_BEGUN:
            # A restart: what waited from the fight's last run never lands.
            waiting.pop(e.body["fight_id"], None)
        elif (
            e.kind in (BLOW, FORM_ROLL)
            and (e.body.get("pending") or e.body.get("aegis"))
            and e.number not in settled
            and e.number not in struck
        ):
            # A form's roll is in no fight: "" keeps it apart from them.
            waiting.setdefault(e.body.get("fight_id", ""), set()).add(e.number)
    return {number for numbers in waiting.values() for number in numbers}


# -- Confidence --


def confidence_spent(book: HasEntries, character_id: str, on: int | None = None) -> int:
    """The Confidence Points spent for `character_id` in this Chronicle
    (on roll `on` alone, when given)."""
    kinds = (CONFIDENCE,) if on is not None else (CONFIDENCE, MYTHIC_FEAT)
    return sum(
        int(e.body["points"])
        for e in book.entries
        if e.kind in kinds
        and e.body.get("character_id") == character_id
        and (on is None or e.body.get("roll") == on)
    )


def confidence_left(book: HasEntries, character: Character) -> int:
    """The Confidence Points `character` has left this Session: the
    record's, less what this Chronicle has spent (the record falls at End
    Session)."""
    return max(
        0, character.background.confidence_points - confidence_spent(book, character.id)
    )


def why_not_spend(
    book: HasEntries,
    saga: Saga,
    session: Session,
    number: int,
    points: int,
    who: str,
) -> str | None:
    """Why `who` may not spend `points` Confidence on roll `number`, or
    None when they may (DE p. 29): after the roll, on one that didn't
    botch and isn't struck, up to the character's Confidence Score on any
    one roll, out of the points left; by one who may roll for the
    character and sees the roll's number."""
    target = entry_at(book, number)
    if target is None or target.kind != ROLL:
        return "There is no such roll."
    if number in voided(book):
        return "That roll is struck."
    if target.body.get("botches"):
        return "Confidence can't be spent on a botch."
    character = _character(saga, str(target.body.get("character_id") or ""))
    if character is None:
        return "Only a character's roll takes Confidence."
    if not sees(target, who, session, saga):
        return "Only someone who sees the roll's number spends Confidence on it."
    if who != storyguide_of(
        session, saga
    ) and character.id not in table_rules.rolls_for(saga, session, who):
        return (
            "Spend Confidence for a character you play tonight, or a shared "
            "grog you Steward that no one plays."
        )
    if points < 1:
        return "Spend at least one point."
    on_this = confidence_spent(book, character.id, number)
    if on_this + points > character.background.confidence_score:
        return (
            f"At most {character.background.confidence_score} on one roll "
            "(the Confidence Score)."
        )
    left = confidence_left(book, character)
    if points > left:
        return f"{character.name} has {left} Confidence left."
    return None


def spend_confidence(
    book: Chronicle,
    saga: Saga,
    session: Session,
    number: int,
    points: int,
    *,
    by: str,
) -> Entry:
    """Spend `points` Confidence on roll `number`: a new entry naming the
    roll, +3 a point (DE p. 29), seen by whoever saw the roll."""
    problem = why_not_spend(book, saga, session, number, points, by)
    if problem:
        raise ValueError(problem)
    target = next(e for e in book.entries if e.number == number)
    character_id = str(target.body["character_id"])
    raised = confidence_spent(book, character_id, number) + points
    total = int(target.body["total"]) + CONFIDENCE_BONUS * raised
    ease = target.body.get("ease_factor")
    body: dict[str, Any] = {
        "roll": number,
        "character_id": character_id,
        "character_name": target.body.get("character_name", ""),
        "points": points,
        "total": total,
        "ease_factor": ease,
        "succeeded": total >= ease if isinstance(ease, int) else None,
        "margin": total - ease if isinstance(ease, int) else None,
    }
    return book.add(CONFIDENCE, by, target.audience, body)


def why_not_mythic_feat_character(
    book: HasEntries | None, character: Character
) -> str | None:
    """Why `character` cannot perform a Mythic Feat right now, or None
    (HoH:MC p. 31): Epitome Virtue, chosen Characteristic, inner form,
    open Chronicle and Confidence left."""
    if not bjornaer.has(character, bjornaer.EPITOME):
        return f"{character.name} does not hold the Mystery of the Epitome."
    if not bjornaer.epitome_chosen(character):
        return f"Choose {character.name}'s Epitome Characteristic first."
    if not bjornaer.in_inner(character):
        return f"{character.name} must be in inner heartbeast form for a Mythic Feat."
    if book is None:
        return "Begin a Session to record a Mythic Feat in the Chronicle."
    left = confidence_left(book, character)
    if left < bjornaer.MYTHIC_FEAT_COST:
        return f"{character.name} has {left} Confidence left."
    return None


def why_not_mythic_feat(
    book: HasEntries,
    saga: Saga,
    session: Session,
    character_id: str,
    feat: str,
    who: str,
) -> str | None:
    """Why `who` may not perform a Mythic Feat for `character_id`, or None
    (HoH:MC p. 31): only for a character they may act for, holding the
    Mystery of the Epitome with a Characteristic chosen, in the inner
    heartbeast's shape, with at least 1 Confidence left, and plain feat text."""
    if who != storyguide_of(
        session, saga
    ) and character_id not in table_rules.rolls_for(saga, session, who):
        return (
            "Perform a Mythic Feat for a character you play tonight, or a "
            "shared grog you Steward that no one plays."
        )
    character = _character(saga, character_id)
    if character is None:
        return "That character isn't in the saga."
    if problem := why_not_mythic_feat_character(book, character):
        return problem
    cleaned = feat.strip()
    if not cleaned:
        return "Describe the Mythic Feat."
    if len(cleaned) > bjornaer.MYTHIC_FEAT_MAX_LENGTH:
        return f"A Mythic Feat is at most {bjornaer.MYTHIC_FEAT_MAX_LENGTH} characters."
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        return "A Mythic Feat must be plain text on one line."
    return None


def mythic_feat(
    book: Chronicle,
    saga: Saga,
    session: Session,
    character_id: str,
    feat: str,
    *,
    by: str,
) -> Entry:
    """Spend 1 Confidence on a Mythic Feat in an Epitome's inner heartbeast
    (HoH:MC p. 31), shown to the Table."""
    problem = why_not_mythic_feat(book, saga, session, character_id, feat, by)
    if problem:
        raise ValueError(problem)
    character = _character(saga, character_id)
    assert character is not None
    chosen = bjornaer.epitome_chosen(character)
    body: dict[str, Any] = {
        "character_id": character.id,
        "character_name": character.name,
        "characteristic": chosen,
        "feat": feat.strip(),
        "points": bjornaer.MYTHIC_FEAT_COST,
    }
    return book.add(MYTHIC_FEAT, by, Audience(TABLE), body)


# -- Roll requests --

REQUEST: Final = "request"
#: The Ease Factor a Roll request keeps from its players: the storyguide's
#: alone, written beside the request.
REQUEST_EASE: Final = "request_ease"
OUTCOME: Final = "outcome"


@dataclass(frozen=True)
class RollCall:
    """A Roll request (the glossary's): the storyguide's call for chosen
    characters to roll a Characteristic, with an Ability or none, what it
    is for, who sees each answer, and an Ease Factor the storyguide may
    keep to themselves. `rollers` names, for this request only, who rolls
    a character in place of whoever would (a shared grog handed over)."""

    characters: tuple[str, ...]
    characteristic: str
    ability: str = ""
    ease_factor: int | None = None
    hide_ease: bool = False
    visibility: str = BLIND
    for_what: str = ""
    stress: bool = True
    rollers: dict[str, str] = field(default_factory=dict)
    #: The aura each answer is rolled in, for a supernatural Ability: kept
    #: at the host, never sent a seat (the storyguide may keep it).
    aura: int = 0
    aura_realm: str = ""
    in_regio: bool = False


def answerer(saga: Saga, session: Session, character_id: str) -> str:
    """Who answers a Roll request for `character_id` tonight: whoever plays
    it, else (a character no Player is named on) its Steward, else the
    Session's storyguide."""
    player = table_rules.player_of(session, character_id)
    if player:
        return player
    character = _character(saga, character_id)
    keeper = sessions.steward(saga, character) if character is not None else None
    if keeper is not None:
        return keeper.id
    return storyguide_of(session, saga)


def _rollers(saga: Saga, session: Session, call: RollCall) -> dict[str, str]:
    """Each character of `call` and who answers it."""
    return {
        c: call.rollers.get(c) or answerer(saga, session, c) for c in call.characters
    }


def why_not_call(saga: Saga, session: Session, call: RollCall, who: str) -> str | None:
    """Why `who` may not make Roll request `call`, or None when they may."""
    if who != storyguide_of(session, saga):
        return "Only the Session's storyguide makes a Roll request."
    if not call.characters:
        return "Choose who rolls."
    if call.characteristic not in ROLL_CHARACTERISTICS:
        return "Choose a Characteristic."
    if call.visibility not in table_rules.VISIBILITIES:
        return "Choose who sees the rolls."
    words = typed_problem(REQUEST, {"for": call.for_what})
    if words:
        return words
    known = {c.id for c in saga.characters}
    if any(c not in known for c in call.characters):
        return "That character isn't in the saga."
    players = {p.id for p in saga.players} | {storyguide_of(session, saga)}
    if any(p not in players for p in call.rollers.values()):
        return "That Player isn't in the saga."
    return None


def request_rolls(
    book: Chronicle, saga: Saga, session: Session, call: RollCall, *, by: str
) -> Entry:
    """Make Roll request `call` (a Macro Command: each character's answer
    is a roll of its own, pointing back at it). The request is seen by
    whoever sees its rolls; a hidden Ease Factor is written beside it for
    the storyguide alone."""
    problem = why_not_call(saga, session, call, by)
    if problem:
        raise ValueError(problem)
    rollers = _rollers(saga, session, call)
    shown = sorted({p for p in rollers.values() if p != storyguide_of(session, saga)})
    audience = table() if call.visibility == PUBLIC else chosen(*shown)
    body: dict[str, Any] = {
        "characters": [
            {"id": c, "name": _character_name(saga, c), "roller": rollers[c]}
            for c in call.characters
        ],
        "characteristic": call.characteristic,
        "ability": call.ability,
        "ease_factor": None if call.hide_ease else call.ease_factor,
        "visibility": call.visibility,
        "for": call.for_what,
        "stress": call.stress,
    }
    if call.aura_realm:
        body["aura"] = {
            "score": call.aura,
            "realm": call.aura_realm,
            "regio": call.in_regio,
        }
    hidden = call.hide_ease and call.ease_factor is not None

    def ease(entry: Entry) -> Written | None:
        if not hidden:
            return None
        return (
            REQUEST_EASE,
            by,
            storyguide_only(),
            {"request": entry.number, "ease_factor": call.ease_factor},
        )

    return book.add(REQUEST, by, audience, body, then=ease)


def _request(book: HasEntries, number: int) -> Entry | None:
    found = entry_at(book, number)
    return found if found is not None and found.kind == REQUEST else None


def hidden_ease(book: HasEntries, number: int) -> int | None:
    """Roll request `number`'s Ease Factor kept from its players (for the
    storyguide's eyes), or None."""
    return next(
        (
            int(e.body["ease_factor"])
            for e in book.entries
            if e.kind == REQUEST_EASE and e.body.get("request") == number
        ),
        None,
    )


def answers(book: HasEntries, number: int) -> list[Entry]:
    """The rolls that answer Roll request `number`, in order."""
    return [
        e for e in book.entries if e.kind == ROLL and e.body.get("request") == number
    ]


def roller_of(request: Entry, character_id: str) -> str:
    """Who answers `request` for `character_id`, as the request says."""
    return next(
        (
            str(c["roller"])
            for c in request.body.get("characters", [])
            if c.get("id") == character_id
        ),
        "",
    )


def why_not_answer(
    book: HasEntries,
    saga: Saga,
    session: Session,
    number: int,
    character_id: str,
    who: str,
) -> str | None:
    """Why `who` may not answer Roll request `number` for `character_id`."""
    request = _request(book, number)
    if request is None:
        return "There is no such Roll request."
    if not any(c.get("id") == character_id for c in request.body["characters"]):
        return "That character isn't asked to roll."
    if any(e.body.get("character_id") == character_id for e in answers(book, number)):
        return "That character has answered already."
    if who not in (roller_of(request, character_id), storyguide_of(session, saga)):
        return "Another Player rolls for that character."
    character = _character(saga, character_id)
    if character is None:
        return "That character isn't in the saga."
    return why_not_act(character)


def answering(
    book: HasEntries,
    saga: Saga,
    session: Session,
    number: int,
    character_id: str,
    *,
    by: str,
    specialty: bool = False,
) -> RollRequest:
    """The roll `by` answering Roll request `number` for `character_id`
    makes (ValueError says why they may not: `why_not_answer`)."""
    return _answering(
        book, saga, session, number, character_id, by=by, specialty=specialty
    )[1]


def _answering(
    book: HasEntries,
    saga: Saga,
    session: Session,
    number: int,
    character_id: str,
    *,
    by: str,
    specialty: bool,
) -> tuple[Entry, RollRequest]:
    """Roll request `number`, and the roll `by` answering it for
    `character_id` makes (`answering`)."""
    problem = why_not_answer(book, saga, session, number, character_id, by)
    if problem:
        raise ValueError(problem)
    request = _request(book, number)
    assert request is not None
    body = request.body
    kept = body.get("aura")
    aura: dict[str, Any] = kept if isinstance(kept, dict) else {}
    return request, RollRequest(
        stress=bool(body.get("stress", True)),
        botch_dice=1 if body.get("stress", True) else 0,
        ease_factor=body.get("ease_factor"),
        for_what=str(body.get("for", "")),
        character_id=character_id,
        visibility=str(body["visibility"]),
        sheet=SheetRoll(
            str(body["characteristic"]),
            str(body["ability"]),
            specialty,
            aura=int(aura.get("score", 0)),
            aura_realm=str(aura.get("realm", "")),
            in_regio=aura.get("regio") is True,
        ),
    )


def answer(
    book: Chronicle,
    saga: Saga,
    session: Session,
    number: int,
    character_id: str,
    *,
    by: str,
    specialty: bool = False,
    rng: random.Random | None = None,
    entered_by: str = "",
) -> Entry:
    """Answer Roll request `number` for `character_id`: one roll from the
    sheet, at the host, seen as the request says (a Blind one's line told
    to whoever answers), pointing back at the request. A hidden Ease
    Factor isn't in the roll: the storyguide reads it beside the request.
    With `entered_by` (who typed the faces `rng` gives), the line says so."""
    request, rolled = _answering(
        book, saga, session, number, character_id, by=by, specialty=specialty
    )
    sheet_terms(saga, rolled)  # a Specialty the character lacks says so
    roller = roller_of(request, character_id)
    player = "" if roller == storyguide_of(session, saga) else roller
    links: dict[str, Any] = {"request": number}
    if entered_by:
        links["entered_by"] = entered_by
    return _carry_out(
        book,
        saga,
        session,
        rolled,
        by=by,
        rng=rng,
        player=player,
        links=links,
    )


def note_outcome(
    book: Chronicle,
    session: Session,
    number: int,
    text: str,
    *,
    by: str,
    saga: Saga | None = None,
) -> Entry:
    """The storyguide's note of what came of Roll request `number`, seen
    by whoever saw the request."""
    if by != storyguide_of(session, saga):
        raise ValueError("Only the Session's storyguide notes an outcome.")
    request = _request(book, number)
    if request is None:
        raise ValueError("There is no such Roll request.")
    if not text.strip():
        raise ValueError("Say what came of it.")
    words = typed_problem(OUTCOME, {"text": text})
    if words:
        raise ValueError(words)
    return book.add(
        OUTCOME, by, request.audience, {"request": number, "text": text.strip()}
    )


def asked_line(body: dict[str, Any]) -> str:
    """What a Roll request asks, of whom, and what for: "Perception for
    Aelfric (Tracks)"."""
    what = body["characteristic"]
    if body.get("ability"):
        what += f" + {body['ability']}"
    who = ", ".join(str(c["name"]) for c in body["characters"])
    line = f"{what} for {who}"
    if body.get("for"):
        line += f" ({body['for']})"
    return line


def request_line(body: dict[str, Any]) -> str:
    """A Roll request's line."""
    line = f"Roll request: {asked_line(body)}"
    if body.get("ease_factor") is not None:
        line += f", against {body['ease_factor']}"
    return line


def spend_at_end(saga: Saga, book: HasEntries) -> None:
    """Take what the evening spent off each character's Confidence Points."""
    for character in saga.characters:
        spent = confidence_spent(book, character.id)
        if spent:
            confidence.spend(character, spent)


# -- Messages --

MESSAGE: Final = "message"
#: The most characters a Message's words may hold.
MESSAGE_LIMIT = 2000
#: The most records one Message may link.
LINKS_LIMIT = 20
#: The longest body (as JSON text) a seat's event frame carries
#: (remote/events.MAX_BODY); a Message bigger than this is refused.
ENTRY_LIMIT = 8_000


def at_session(saga: Saga, session: Session) -> list[str]:
    """Who is at `session` to be sent a Message, each once: its
    storyguide, and every Player not Away (another storyguide of the
    troupe counts as a Player)."""
    away = set(session.away)
    return list(
        dict.fromkeys(
            [
                storyguide_of(session, saga),
                *(p.id for p in saga.players if p.id not in away),
            ]
        )
    )


def name_at(saga: Saga, session: Session, who: str) -> str:
    """`who` as a Message names them: the storyguide, or a Player's name."""
    if who == viewing.HOST:
        return "the storyguide"
    found = next((p.name for p in saga.players if p.id == who), "")
    return found or session.names.get(who, who)


def audience_words(saga: Saga, session: Session, to: list[str]) -> str:
    """Who will read a Message sent to `to` (none: the Table), in words."""
    if not to:
        return "The Table: everyone at the Session"
    storyguide = storyguide_of(session, saga)
    names = [name_at(saga, session, t) for t in to if t != storyguide]
    if not names:
        return "A Whisper to the storyguide"
    return f"A Whisper to {', '.join(names)}, which the storyguide also sees"


def viewer_of(saga: Saga, who: str) -> viewing.Viewer:
    """The viewer a person at a Session reads as: the host's window as
    storyguide, a Player as themselves, anyone else as the table."""
    if who == viewing.HOST:
        return viewing.STORYGUIDE_VIEWER
    player = next((p for p in saga.players if p.id == who), None)
    if player is None:
        return viewing.TABLE_VIEWER
    return viewing.viewer_for(player, hosts=False)


def _link_problem(
    saga: Saga, words: str, links: tuple[references.Ref, ...], who: str
) -> str | None:
    if len(links) > LINKS_LIMIT:
        return f"A Message links at most {LINKS_LIMIT} records."
    if len({(link.kind, link.id) for link in links}) < len(links):
        return "Link each record once."
    looking = viewer_of(saga, who)
    for link in links:
        record = references.target(saga, link)
        if record is None or not viewing.readable(looking, record, saga):
            return "Link only records you may open."
        if references.where_named(words, link.name) < 0:
            return "A linked record's name must be in the Message."
    return None


def why_not_message(
    saga: Saga,
    session: Session,
    words: str,
    to: tuple[str, ...],
    who: str,
    *,
    links: tuple[references.Ref, ...] = (),
    speaker: str = table_rules.OUT_OF_CHARACTER,
) -> str | None:
    """Why `who` may not send `words` to `to` (none: the Table), spoken as
    `speaker`, or None: anyone at the Session sends one, to people at it,
    as someone they may speak as (table_rules.speaking_as), in plain
    words, linking only records they may open, by the names written."""
    here_now = at_session(saga, session)
    if who not in here_now:
        return "Only someone at the Session sends a Message."
    problem = table_rules.why_not_speak_as(saga, session, who, speaker)
    if problem:
        return problem
    if not words.strip():
        return "Write the Message."
    if len(words) > MESSAGE_LIMIT:
        return f"A Message holds at most {MESSAGE_LIMIT} characters."
    problem = typed_problem(MESSAGE, {"words": words})
    if problem:
        return problem
    if any(t not in here_now for t in to):
        return "Whisper only to people at the Session."
    if to and set(to) == {who}:
        return "Whisper to someone besides yourself."
    problem = _link_problem(saga, words, links, who)
    if problem:
        return problem
    body = _message_body(saga, session, words, to, links, who, speaker)
    if len(json.dumps(body)) > ENTRY_LIMIT:
        return "This Message is too long to send to the seats."
    return None


def _message_body(
    saga: Saga,
    session: Session,
    words: str,
    to: tuple[str, ...],
    links: tuple[references.Ref, ...],
    by: str,
    speaker: str,
) -> dict[str, Any]:
    whispered = [t for t in dict.fromkeys(to) if t != by]
    body: dict[str, Any] = {
        "words": words,
        "author_name": name_at(saga, session, by),
        "to": whispered,
        "to_names": [name_at(saga, session, t) for t in whispered],
        "links": [[link.kind, link.id, link.name] for link in links],
    }
    if speaker:
        # The name as the saga has it, never as a seat sent it.
        named = table_rules.speaker_named(saga, session, by, speaker)
        body["speaker_id"], body["speaker_name"] = named.id, named.name
    return body


def message(
    book: Chronicle,
    saga: Saga,
    session: Session,
    words: str,
    *,
    to: tuple[str, ...] = (),
    links: tuple[references.Ref, ...] = (),
    speaker: str = table_rules.OUT_OF_CHARACTER,
    by: str,
) -> Entry:
    """Write a Message from `by`, spoken as `speaker` (a character or
    creature by id; none: out of character): to the Table, or, naming
    `to`, a Whisper those people and the Session's storyguide see, with
    the records it links. It is written once and stays as sent."""
    problem = why_not_message(
        saga, session, words, to, by, links=links, speaker=speaker
    )
    if problem:
        raise ValueError(problem)
    audience = chosen(*dict.fromkeys(t for t in (by, *to))) if to else table()
    body = _message_body(saga, session, words, to, links, by, speaker)
    return book.add(MESSAGE, by, audience, body)


def _links_of(body: dict[str, Any]) -> tuple[references.Ref, ...]:
    return tuple(
        references.Ref(str(kind), str(record_id), str(name))
        for kind, record_id, name in body.get("links", [])
    )


def message_label(body: dict[str, Any]) -> str:
    """Who a Message is from, and for a Whisper to whom ("Ana, whispering
    to Ben")."""
    author = str(body["author_name"])
    author = author[:1].upper() + author[1:]
    to_names = [str(n) for n in body.get("to_names", [])]
    if not to_names:
        return author
    return f"{author}, whispering to {', '.join(to_names)}"


def speaker_of(body: dict[str, Any]) -> str:
    """The name of the character a Message was spoken as ("": out of
    character, or one written before Speaking as)."""
    return str(body.get("speaker_name") or "")


def message_line(body: dict[str, Any]) -> str:
    """A Message's line: who from, the character first when spoken as one
    ("Aelfric (Ana, whispering to Ben): ..."), then its words."""
    label, speaker = message_label(body), speaker_of(body)
    said = f"{speaker} ({label})" if speaker else label
    return f"{said}: {body['words']}"


def message_fact(entry: Entry, saga: Saga, viewer: viewing.Viewer) -> references.Fact:
    """A Message as `viewer` reads it: who it is from and to, its words as
    written, and a link for each record named that they may open now (one
    they may not, or one gone, stays its name in plain words)."""
    body = entry.body
    words = str(body["words"])
    shown = sorted(
        (
            link
            for link in _links_of(body)
            if (record := references.target(saga, link)) is not None
            and viewing.readable(viewer, record, saga)
        ),
        key=lambda link: references.where_named(words, link.name),
    )
    return references.Fact(message_label(body), words, tuple(shown))


# -- Shows --

SHOW: Final = "show"

#: A picture's folder and file name, optionally followed by its holder id.
ShowPicture = tuple[str, str] | tuple[str, str, str]


@dataclass(frozen=True)
class ShowCall:
    """A Show, as data (the glossary's): its title, what is shown (a
    record, a picture already in the saga with its chosen holder, or
    a written Handout by its id), the Players shown (none: the Table), the
    open story it belongs to, by id, if any, the record's Secrets not yet
    revealed that go with it, each by its place among them and a mark of
    its words (shows.secret_mark), and whether the Show also reveals the
    record. The host gives Reads on the Handout it shows or makes
    (shows.py)."""

    title: str
    record: references.Ref | None = None
    picture: ShowPicture | None = None
    to: tuple[str, ...] = ()
    story_id: str = ""
    secrets: tuple[tuple[int, str], ...] = ()
    reveal: bool = False
    handout: str = ""


def show_line(body: dict[str, Any]) -> str:
    """A Show's line: its title, and to whom for chosen Players."""
    line = f"The storyguide shows: {body['title']}"
    names = [str(n) for n in body.get("to_names", [])]
    return f"{line} (to {', '.join(names)})" if names else line


#: A Show taken back (shows.withdraw): the Reads it gave are taken back.
WITHDRAWN: Final = "withdrawn"

#: A Handout Shared during a Session (handout_sharing.py, ADR 0038).
HANDOUT_SHARED: Final = "handout shared"


def handout_shared_line(body: dict[str, Any]) -> str:
    """A Share's line: who Shared which Handout, with whom."""
    who = str(body.get("by_name") or "") or "The storyguide"
    names = ", ".join(str(n) for n in body.get("to_names", []))
    return f"{who} shares: {body['title']} (with {names})"


#: Who rolls the dice changed while the Session is Under way
#: (forms.saga_settings): the setting's name, for the Table.
WHO_ROLLS: Final = "who rolls"


# -- Scenes --

SCENE_SET: Final = "scene set"
SCENE_ENDED: Final = "scene ended"


@dataclass(frozen=True)
class SceneCall:
    """Set a Scene, as data: which of the Session's uses of a Scene to
    play (by its id), and whether the table is told its aura. The host
    writes the banner from the saga (scene_play.py)."""

    use_id: str
    tell_aura: bool = False


def scene_set_line(body: dict[str, Any]) -> str:
    """A banner's line: the Scene's title and place, and its aura when the
    table was told it."""
    line = f"Scene: {body['title']}, at {body['place']}"
    return f"{line} (aura {body['aura']})" if "aura" in body else line


# -- fights --

#: A fight played in a Session (fight_posts.py): its start with the order
#: of blows, each blow, and how it ended, each as the players may read it.
FIGHT_BEGUN: Final = "fight begun"
BLOW: Final = "blow"
FIGHT_ENDED: Final = "fight ended"
#: A spell's effects the storyguide confirmed, landed after its blow.
SPELL_EFFECTS: Final = "spell effects"
#: A unit's turn, for whoever acts for it (fight_turns.py): drawn as an
#: action card, from which they act.
TURN: Final = "turn"


def turn_line(body: dict[str, Any]) -> str:
    """A turn: whose it is, in which round of which fight."""
    return f"{body['fight']}, round {body['round']}: {body['unit']} to act."


def fight_begun_line(body: dict[str, Any]) -> str:
    """A fight's start: its name, the order of blows and, when it was
    rolled apart from the first blow, the Initiative dice."""
    order = ", ".join(str(name) for name in body["order"])
    line = f"Fight: {body['fight']}. Initiative: {order}."
    kept = body.get("dice")
    said = dice_text.whole_dice_text(kept) if isinstance(kept, list) else ""
    return f"{line} Dice: {said}." if said else line


def blow_line(body: dict[str, Any]) -> str:
    """A blow: what came of it, the totals the players may know, and its
    dice, each a sentence; "(Blind)" when it is the storyguide's alone."""
    parts = [str(body["text"])]
    totals = [
        f"{label} {body[key]}"
        for label, key in (("Attack", "attack"), ("Defence", "defence"))
        if isinstance(body.get(key), int)
    ]
    if totals:
        parts.append(" against ".join(totals) + ".")
    kept = body.get("dice")
    said = dice_text.whole_dice_text(kept) if isinstance(kept, list) else ""
    if said:
        parts.append(f"Dice: {said}.")
    if body.get("blind"):
        parts.append("(Blind)")
    return " ".join(parts)


# -- words typed into the Chronicle --


def typed_problem(kind: str, body: dict[str, Any]) -> str | None:
    """Why an entry of `kind` may not keep `body`'s typed words (a text,
    or each of a list of texts), or None."""
    for key in TYPED.get(kind, ()):
        value = body.get(key)
        texts = value if isinstance(value, list) else [value]
        for text in texts:
            if isinstance(text, str) and (problem := shapes.why_not_words(text)):
                return problem
    return None


# -- as text --

UNKNOWN = "Something this version can't show; update Armarius."


def die_of(body: Mapping[str, Any]) -> dice.DieResult:
    """A roll entry's die, as `rules.dice` made it."""
    return dice.DieResult(
        value=int(body["die"]),
        faces=tuple(int(face) for face in body["faces"]),
        stress=bool(body["stress"]),
        botch_faces=tuple(int(face) for face in body["botch_faces"]),
    )


def terms_of(body: dict[str, Any]) -> list[Term]:
    """A roll's terms as its entry keeps them; a Free roll written before
    terms were kept has its modifier as its one term."""
    kept = body.get("terms")
    if not isinstance(kept, list):
        return [("Modifier", int(body["modifier"]))]
    return [(str(label), int(amount)) for label, amount in kept]


def characteristic_of(body: dict[str, Any]) -> str:
    """The Characteristic a roll from the sheet was made with, by the
    book's name (Intelligence for an animal's Cunning); a roll written
    before the name was kept has it as its first term's label. "" for a
    roll with no Characteristic (a Free roll)."""
    kept = body.get("characteristic")
    if isinstance(kept, str) and kept in ROLL_CHARACTERISTICS:
        return kept
    terms = terms_of(body)
    return terms[0][0] if terms and terms[0][0] in ROLL_CHARACTERISTICS else ""


#: A roll's terms as a line (dice_text's, kept here for its callers).
terms_text = dice_text.terms_text


def _roll_line(body: dict[str, Any]) -> str:
    who = body["character_name"] or "Storyguide"
    what = f" ({body['for']})" if body["for"] else ""
    said = dice_text.dice_line(
        die_of(body), terms_of(body), int(body["total"]), body["ease_factor"]
    )
    entered = f" (entered by {body['entered_by']})" if body.get("entered_by") else ""
    return f"{who}{what}: {said}{entered}"


def _line(entry: Entry, struck: dict[int, str]) -> str:
    spec = kind_of(entry)
    if spec is None:
        return UNKNOWN
    line = spec.line(entry.body)
    roll = entry.number if spec.strikable else spec.follows(entry.body)
    if roll in struck:
        line = f"STRUCK ({struck[roll]}): {line}"
    tag = visibility_tag(entry.audience) if spec.tagged else ""
    if tag:
        line += f" [{tag}]"
    return line


def _rolled_line(body: dict[str, Any]) -> str:
    who = body["character_name"] or "A character"
    what = f" ({body['for']})" if body["for"] else ""
    return f"{who}{what}: the storyguide rolled."


def mythic_feat_line(body: dict[str, Any]) -> str:
    who = body["character_name"] or "A character"
    char = str(body["characteristic"]).title()
    return f"{who} — Mythic Feat ({char}, 1 Confidence): {body['feat']}"


def confidence_line(body: dict[str, Any]) -> str:
    """A Confidence spend's line."""
    who = body["character_name"] or "A character"
    points = int(body["points"])
    line = (
        f"{who} spends {points} Confidence on roll {body['roll']}: "
        f"+{CONFIDENCE_BONUS * points}, now {body['total']}"
    )
    if body.get("ease_factor") is not None:
        verdict = "succeeds" if body["succeeded"] else "fails"
        line += f", {verdict}, margin {body['margin']}"
    return line


# -- each kind's body --
#
# What every reader of an entry relies on, as a type (shapes.why_not_fits
# checks a body against it where entries come in: `checked`). A key some
# reader takes as written (`body["for"]`) is required; one read with a
# fallback, or written only by later versions, may be left out, but is of
# its type when there.


class NoBody(TypedDict):
    """Begin and End Session: nothing but the envelope."""


#: A roll from the sheet or a Free roll (`_body`); `request` names the Roll
#: request it answers; `terms` were kept from a later version on, and a
#: sheet roll's `characteristic` (the book's name, whatever its term's
#: label) later still; `entered_by` names who typed its faces, when
#: someone did.
RollBody = TypedDict(
    "RollBody",
    {
        "stress": bool,
        "faces": list[int],
        "botch_faces": list[int],
        "die": int,
        "modifier": int,
        "total": int,
        "botches": NotRequired[int],
        "ease_factor": int | None,
        "succeeded": NotRequired[bool | None],
        "margin": NotRequired[int | None],
        "for": str,
        "character_id": str,
        "character_name": str,
        "terms": NotRequired[list[tuple[str, int]]],
        "characteristic": NotRequired[str],
        "request": NotRequired[int],
        "entered_by": NotRequired[str],
        #: The roll as the standard roll card draws it (roll_record),
        #: written by the host alone; none before it was kept.
        "rolls": NotRequired[list[roll_record.RollBody]],
    },
)


class FormRollBody(TypedDict):
    """A Table roll made from a form (`form_roll`); its whole dice were
    kept from a later version on."""

    form: str
    faces: list[int]
    character_id: NotRequired[str]
    character_name: NotRequired[str]
    dice: NotRequired[list[dict[str, Any]]]
    lines: NotRequired[list[str]]
    cancelled: NotRequired[bool]
    #: Who typed its faces in, when someone did (its dice line's mark).
    entered_by: NotRequired[str]
    #: A spell cast at the table (forms.cast_spell): the character its
    #: effects are for, and the effects, waiting for the storyguide or
    #: landed at once (FormRollKept).
    target: NotRequired[str]
    pending: NotRequired[list[PendingHarm]]
    applied: NotRequired[list[Landed]]
    #: A Ritual cast at the table (forms.cast_ritual, ritual_posts): its
    #: Aegis of the Hearth waiting for the storyguide; or, raised at once,
    #: the Aegis it replaced and the one it raised, for a Strike to put the
    #: first back while the second still stands.
    aegis: NotRequired[AegisBody]
    aegis_before: NotRequired[AegisBody]
    aegis_after: NotRequired[AegisBody]
    #: Each roll the form made, as the standard roll card draws it
    #: (roll_record), written by the host alone; none before it was kept.
    rolls: NotRequired[list[roll_record.RollBody]]


class FormRollKept(TypedDict):
    """What a form's roll keeps besides its lines (table_rolls.Posted): a
    spell's target (a Ritual's caster), and its effects waiting or landed."""

    target: str
    pending: NotRequired[list[PendingHarm]]
    applied: NotRequired[list[Landed]]
    aegis: NotRequired[AegisBody]
    aegis_before: NotRequired[AegisBody]
    aegis_after: NotRequired[AegisBody]


class InvitedBody(TypedDict):
    """Someone invited into an Aegis (models.AegisInvitation): their id and
    the id of who gave them its token ("" for none)."""

    character_id: str
    giver_id: str


class AegisBody(TypedDict):
    """An Aegis of the Hearth on a covenant (rules.ritual_effects.Aegis):
    one waiting to be raised, with the spell or tablet it was cast from,
    or one replaced, with those invited into it (none in an older
    Chronicle)."""

    covenant: str
    level: int
    penetration: int
    year: int | None
    season: Season | Literal[""]
    participants: list[str]
    invited: NotRequired[list[InvitedBody]]
    spell_id: NotRequired[str]
    tablet_id: NotRequired[str]


#: Other tabletops' dice (`dice_roll`): the dice, every face, the total;
#: `author_name` is the roller's, `character_name` whom they rolled as;
#: `entered_by` names who typed its faces, when someone did.
DiceRollBody = TypedDict(
    "DiceRollBody",
    {
        "count": int,
        "sides": int,
        "faces": list[int],
        "modifier": int,
        "total": int,
        "for": str,
        "character_id": str,
        "character_name": str,
        "author_name": str,
        "entered_by": NotRequired[str],
    },
)


#: A Blind roll's line for its player (`_write_roll`).
RolledBody = TypedDict(
    "RolledBody",
    {"roll": NotRequired[int], "for": str, "character_name": str},
)


class StrikeBody(TypedDict):
    strikes: int
    reason: str


class MythicFeatBody(TypedDict):
    """A Mythic Feat (`mythic_feat`)."""

    character_id: str
    character_name: str
    characteristic: str
    feat: str
    points: int


class ConfidenceBody(TypedDict):
    """A Confidence spend (`spend_confidence`)."""

    roll: int
    points: int
    total: int
    character_name: str
    character_id: NotRequired[str]
    ease_factor: NotRequired[int | None]
    succeeded: bool | None
    margin: int | None


class Asked(TypedDict):
    """One character a Roll request asks, and who answers for it."""

    id: str
    name: str
    roller: str


class AuraKept(TypedDict):
    """The aura a Roll request's answers are rolled in (the host's alone)."""

    score: int
    realm: str
    regio: bool


#: A Roll request (`request_rolls`).
RequestBody = TypedDict(
    "RequestBody",
    {
        "characters": list[Asked],
        "characteristic": str,
        "ability": str,
        "ease_factor": NotRequired[int | None],
        "visibility": str,
        "for": NotRequired[str],
        "stress": NotRequired[bool],
        "aura": NotRequired[AuraKept],
    },
)


class EaseKeptBody(TypedDict):
    request: int
    ease_factor: int


class OutcomeBody(TypedDict):
    request: int
    text: str


class MessageBody(TypedDict):
    """A Message or Whisper (`_message_body`); `to` stays at the host."""

    words: str
    author_name: str
    to: NotRequired[list[str]]
    to_names: NotRequired[list[str]]
    links: NotRequired[list[tuple[str, str, str]]]
    #: Spoken as a character or creature (none: out of character); its id
    #: stays at the host, its name as the saga had it travels.
    speaker_id: NotRequired[str]
    speaker_name: NotRequired[str]


class ShowBody(TypedDict):
    """A Show (shows.py); its later keys may be missing from older ones,
    and `to` stays at the host."""

    title: str
    show: NotRequired[str]
    ref: NotRequired[list[str]]
    picture: NotRequired[str]
    #: Kept only so an older Show's entry, which made a copy, still reads.
    pictures: NotRequired[list[str]]
    #: Kept only so an older Show's entry, which made a copy, still reads.
    source: NotRequired[list[str]]
    handout: NotRequired[str]
    #: A Show that gave Reads on its Handout, which opens live (ADR 0038).
    live: NotRequired[bool]
    to: NotRequired[list[str]]
    to_names: NotRequired[list[str]]
    story: NotRequired[str]
    story_id: NotRequired[str]


class WithdrawnBody(TypedDict):
    withdraws: int
    title: str


class HandoutSharedBody(TypedDict):
    """A Handout Shared (handout_sharing.py): the Handout by id and title,
    who Shared it by name ("": the storyguide), and with whom; `to`, their
    Player ids, stays at the host."""

    handout: str
    title: str
    by_name: str
    to: NotRequired[list[str]]
    to_names: list[str]


class SceneSetBody(TypedDict):
    """A Scene's banner (scene_play.banner)."""

    title: str
    place: str
    use: NotRequired[str]
    place_ref: NotRequired[list[str]]
    picture: NotRequired[str]
    aura: NotRequired[str]
    aura_score: NotRequired[int]
    aura_realm: NotRequired[str]
    regio: NotRequired[bool]


class SceneEndedBody(TypedDict):
    title: str
    use: NotRequired[str]


class WhoRollsBody(TypedDict):
    """Who rolls the dice, changed mid-Session: the setting's name."""

    setting: str


class FightBegunBody(TypedDict):
    """A fight's start (fight_posts.py): its name, and its units' names
    in the order of blows, as the players may read them."""

    fight_id: str
    fight: str
    order: list[str]


class BlowBody(TypedDict):
    """A blow (fight_posts.py): its line and the names in it as the
    players may read them; the Attack or Defence total only of a unit the
    troupe plays, and the whole dice rolled. A Blind one (the storyguide's
    alone) names everyone and gives both totals."""

    fight_id: str
    round: int
    text: str
    actor: str
    target: NotRequired[str]
    hit: NotRequired[bool]
    attack: NotRequired[int]
    defence: NotRequired[int]
    dice: NotRequired[list[dict[str, Any]]]
    blind: NotRequired[bool]
    #: A spell's effects landed or offered (fight_posts.py): a Strike of
    #: the blow takes back what landed, here or in its "spell effects".
    effects: NotRequired[bool]
    applied: NotRequired[list[Landed]]
    #: Those offered, for the storyguide to confirm from the Chronicle: on
    #: whom (the combatant's id) and what each would do.
    victim: NotRequired[str]
    pending: NotRequired[list[PendingHarm]]
    #: True when the pending harm is a weapon blow's wound on a Defense
    #: n/a rather than a spell's effects: offered unticked, under
    #: rules.fight.UNDEFENDED.
    undefended: NotRequired[bool]


class PendingHarm(TypedDict):
    """One of a spell's effects waiting to land (spell_effects.Harm): the
    wound ("" for none), the Fatigue levels and how it reads; when it has
    them, the wound it heals and the wound sources it reaches, its
    Recovery bonus and the Condition it leaves; a blow's bruise, and the
    fighter it falls on when not the one struck (a group's member)."""

    wound: str
    fatigue: int
    text: str
    heal: NotRequired[str]
    sources: NotRequired[list[str]]
    aid: NotRequired[int]
    condition: NotRequired[ConditionBody]
    bruise: NotRequired[str]
    holder: NotRequired[str]


class Landed(TypedDict):
    """What one of a spell's effects changed on a combatant (its id): the
    wound added ("" for none) and the Fatigue levels lost; when there
    were any, the wound healed (its level and state, and the crisis count
    before), the Recovery bonus set and the one before, the id of the
    Condition left, and the one of the same spell it replaced."""

    combatant: str
    wound: str
    fatigue: int
    bruise: NotRequired[str]
    healed: NotRequired[str]
    healed_state: NotRequired[WoundBody]
    crisis: NotRequired[int]
    aid: NotRequired[int]
    aid_before: NotRequired[int]
    condition: NotRequired[str]
    replaced: NotRequired[ConditionBody]


class SpellEffectsBody(TypedDict):
    """A spell's effects the storyguide confirmed (fight_posts.py, or
    cast_posts.py for a spell cast at the table, in no fight): their
    line, names as the players may read them, the roll they came of, and
    what landed on whom, for a Strike of the roll to take back."""

    fight_id: NotRequired[str]
    roll: int
    text: str
    applied: NotRequired[list[Landed]]
    #: The Aegis a confirmed Aegis of the Hearth replaced, and the one it
    #: raised (ritual_posts).
    aegis_before: NotRequired[AegisBody]
    aegis_after: NotRequired[AegisBody]


class FightEndedBody(TypedDict):
    """How a fight ended (fight_posts.py)."""

    fight_id: str
    fight: str
    text: str


class TurnBody(TypedDict):
    """A unit's turn (fight_posts.py), for whoever acts for it: what its
    action card offers. The actions open to it, the foes it can see and,
    for its vanguard, the spells it knows and its devices' effects, each
    [what it reads, its id]; names as the reader may read them."""

    fight_id: str
    fight: str
    round: int
    unit_id: str
    unit: str
    controller: str
    actions: list[str]
    foes: list[list[str]]
    spells: list[list[str]]
    effects: list[list[str]]
    target: NotRequired[str]
    battle: NotRequired[bool]
    #: The +X of each damaging spell, by id: what the card fills in.
    damage: NotRequired[dict[str, int]]
    #: The ids of its Personal spells, which the card aims at the unit
    #: itself (DE p. 303).
    personal: NotRequired[list[str]]
    #: A weapon blow may be pulled to bruise: Lords of Men's Bruises
    #: option is on and its weapon isn't blunted (p. 132).
    bruise: NotRequired[bool]
    #: Its caster has a Magical Focus, so a Spontaneous spell may be ticked
    #: as within it (DE p. 94). Entries from before it have no such key.
    focus: NotRequired[bool]


# -- the kinds of entry --

#: How an entry is drawn as a card (the desktop keeps its own look):
#: a note (its line alone), a roll, a form's roll, other dice, a Roll
#: request with its answers gathered, a Message, a Show (which opens its
#: Handout), a Scene's banner, a fight's turn (its action card), or nothing
#: (it amends another's card).
(
    NOTE,
    ROLL_CARD,
    FORM_ROLL_CARD,
    DICE_CARD,
    REQUEST_CARD,
    MESSAGE_CARD,
    SHOW_CARD,
    SCENE_CARD,
    TURN_CARD,
    MYTHIC_FEAT_CARD,
    NO_CARD,
) = (
    "note",
    "roll",
    "form_roll",
    "dice",
    "request",
    "message",
    "show",
    "scene",
    "turn",
    "mythic_feat",
    "none",
)


def _never(_entry: Entry) -> bool:
    return False


def _always(_entry: Entry) -> bool:
    return True


def _no_roll(_body: dict[str, Any]) -> int | None:
    return None


#: Who an entry is meant for, enough to call a collapsed pane's attention:
#: one kind's rule (Strategy), given the entry, its Session and the saga.
ForWhom = Callable[[Entry, Session, "Saga | None"], frozenset[str]]

NO_ONE: frozenset[str] = frozenset()


def _no_one(_entry: Entry, _session: Session, _saga: Saga | None) -> frozenset[str]:
    return NO_ONE


def _blind_number(entry: Entry, session: Session, saga: Saga | None) -> frozenset[str]:
    """A Blind roll's number: for the Session's storyguide."""
    if entry.audience.to != STORYGUIDE:
        return NO_ONE
    return frozenset({storyguide_of(session, saga)})


def _controller(entry: Entry, _session: Session, _saga: Saga | None) -> frozenset[str]:
    """A turn: for whoever acts for its unit."""
    return frozenset({str(entry.body["controller"])})


def _rolled_for(entry: Entry, _session: Session, _saga: Saga | None) -> frozenset[str]:
    """The line that the storyguide rolled: for the player it is for."""
    if entry.audience.to != CHOSEN:
        return NO_ONE
    return frozenset(entry.audience.players)


def _whispered_to(
    entry: Entry, _session: Session, _saga: Saga | None
) -> frozenset[str]:
    """A Whisper or a Show: for each person it is to (one to the Table: no
    one, as for any Table entry)."""
    return frozenset(str(t) for t in entry.body.get("to", []))


def _offered_to(entry: Entry, session: Session, saga: Saga | None) -> frozenset[str]:
    """A Roll request: for whoever rolls each character offered it, but
    the Session's storyguide, who made it."""
    rollers = {str(c.get("roller", "")) for c in entry.body.get("characters", [])}
    return frozenset(rollers - {"", storyguide_of(session, saga)})


#: A kind's line in the evening's account, given the entry and the
#: Chronicle it is in, or None (one kind's rule: Strategy).
AccountRule = Callable[[Entry, "HasEntries"], "str | None"]


def _no_account(_entry: Entry, _book: HasEntries) -> str | None:
    """No line in the account: the evening is told without it."""
    return None


def _as_read(entry: Entry, _book: HasEntries) -> str | None:
    """Its line as the Chronicle reads it (a roll's with Blind or Private,
    a Confidence spend's with the roll's new total)."""
    return _line(entry, {})


def _show_account(entry: Entry, book: HasEntries) -> str | None:
    """A Show's line, unless the storyguide withdrew it: it was taken back."""
    taken_back = any(
        e.kind == WITHDRAWN and e.body["withdraws"] == entry.number
        for e in book.entries
    )
    return None if taken_back else _line(entry, {})


def _outcome_account(entry: Entry, book: HasEntries) -> str | None:
    """An outcome's line, naming the Roll request it is of (the account
    keeps no entry numbers)."""
    request = _request(book, int(entry.body["request"]))
    if request is None:
        return f"Outcome: {entry.body['text']}"
    return f"Outcome of {asked_line(request.body)}: {entry.body['text']}"


@dataclass(frozen=True)
class Kind:
    """One kind of entry, described once. `typed`: the keys of its body
    holding words someone typed, which Chronicle.add puts through the
    character rule (shapes.why_not_words). `line`: its line from its
    body. `strikable`: a roll a Strike may take from the count (its line
    then says so, and who saw it). `card`: how it is drawn. `amends`:
    whether it changes cards already drawn (a pane draws them again).
    `sounds`: a roll landing, which a pane may sound. `storyguide_skips`:
    the Session's storyguide doesn't read it (they have the roll itself).
    `for_whom`: who it is meant for, whose collapsed pane it calls; the
    host's own pane and the "for you" it tells each seat both ask it.
    Every kind names its rule, `_no_one` included, so a new kind can't
    leave it out by mistake. `held_back`: the keys of its body the host
    keeps and never sends a seat (a Whisper's recipients' Player ids);
    every kind names it too, `()` for one that sends its whole body.
    `body`: the type its body has (a TypedDict), which every reader may
    rely on; an entry whose body doesn't fit is damaged (`checked`), and
    read by no one. `untyped`: for a kind with no `typed` keys, why its
    body holds no words anyone typed. `account`: its line in the evening's
    account End Session writes (evening.py), or None for none; every kind
    names it, `_no_account` included. `strikes`: for a strikable kind,
    which of its entries a Strike may take (a blow only when a spell's
    effects came of it). `follows`: for a kind that isn't, the roll whose
    Strike its line says it shares (a spell's effects, their blow's).
    `tagged`: its line says who saw it (Blind or Private), as a roll's
    does; a blow says Blind in its own words."""

    name: EntryKind
    line: Callable[[dict[str, Any]], str]
    for_whom: ForWhom
    held_back: tuple[str, ...]
    body: type
    account: AccountRule
    typed: tuple[str, ...] = ()
    untyped: str = ""
    strikable: bool = False
    strikes: Callable[[Entry], bool] = _always
    follows: Callable[[dict[str, Any]], int | None] = _no_roll
    tagged: bool = False
    card: str = NOTE
    amends: Callable[[Entry], bool] = _never
    sounds: bool = False
    storyguide_skips: bool = False


#: Every kind of entry the Chronicle writes, by name.
KINDS: dict[EntryKind, Kind] = {
    spec.name: spec
    for spec in (
        Kind(
            BEGIN,
            lambda _body: "Session begun.",
            for_whom=_no_one,
            held_back=(),
            body=NoBody,
            account=_no_account,
            untyped="An empty body.",
        ),
        Kind(
            END,
            lambda _body: "Session ended.",
            for_whom=_no_one,
            held_back=(),
            body=NoBody,
            account=_no_account,
            untyped="An empty body.",
        ),
        Kind(
            ROLL,
            _roll_line,
            typed=("for",),
            strikable=True,
            tagged=True,
            card=ROLL_CARD,
            # An answer to a Roll request is gathered on the request's card.
            amends=lambda entry: "request" in entry.body,
            sounds=True,
            for_whom=_blind_number,
            held_back=(),
            body=RollBody,
            account=_as_read,
        ),
        Kind(
            FORM_ROLL,
            form_roll_line,
            # A form's name may come from a seat; its result lines are
            # checked where a seat sends them (remote/events), since the
            # host's own forms write theirs.
            typed=("form",),
            strikable=True,
            tagged=True,
            card=FORM_ROLL_CARD,
            sounds=True,
            for_whom=_blind_number,
            # A spell's effects, and a Ritual's Aegis: the host's, to
            # confirm or take back.
            held_back=(
                "target",
                "pending",
                "applied",
                "aegis",
                "aegis_before",
                "aegis_after",
            ),
            body=FormRollBody,
            account=_as_read,
        ),
        Kind(
            DICE_ROLL,
            dice_roll_line,
            typed=("for",),
            strikable=True,
            tagged=True,
            card=DICE_CARD,
            sounds=True,
            for_whom=_blind_number,
            held_back=(),
            body=DiceRollBody,
            account=_as_read,
        ),
        # Its "for" copies its roll's, already checked; kept typed all the same.
        Kind(
            ROLLED,
            _rolled_line,
            typed=("for",),
            sounds=True,
            storyguide_skips=True,
            for_whom=_rolled_for,
            held_back=(),
            body=RolledBody,
            account=_no_account,
        ),
        Kind(
            VOID,
            lambda body: f"Roll {body['strikes']} is struck: {body['reason']}",
            typed=("reason",),
            card=NO_CARD,
            amends=_always,
            for_whom=_no_one,
            held_back=(),
            body=StrikeBody,
            account=_no_account,
        ),
        Kind(
            CONFIDENCE,
            confidence_line,
            amends=_always,
            for_whom=_no_one,
            held_back=(),
            body=ConfidenceBody,
            account=_as_read,
            untyped="Numbers, and the character's name from the saga.",
        ),
        Kind(
            MYTHIC_FEAT,
            mythic_feat_line,
            typed=("feat",),
            card=MYTHIC_FEAT_CARD,
            for_whom=_no_one,
            held_back=(),
            body=MythicFeatBody,
            account=_as_read,
        ),
        Kind(
            REQUEST,
            request_line,
            typed=("for",),
            card=REQUEST_CARD,
            for_whom=_offered_to,
            # Each character's roller (a Player id) travels: a seat reads
            # it to know whether it answers (Reader.may_answer). The aura
            # the answers are rolled in stays here (the storyguide's).
            held_back=("aura",),
            body=RequestBody,
            account=_as_read,
        ),
        Kind(
            REQUEST_EASE,
            lambda body: (
                f"Request {body['request']}'s Ease Factor, kept from its "
                f"players: {body['ease_factor']}"
            ),
            card=NO_CARD,
            amends=_always,
            for_whom=_no_one,
            held_back=(),
            body=EaseKeptBody,
            account=_no_account,
            untyped="Numbers alone.",
        ),
        Kind(
            OUTCOME,
            lambda body: f"Request {body['request']}: {body['text']}",
            typed=("text",),
            amends=_always,
            for_whom=_no_one,
            held_back=(),
            body=OutcomeBody,
            account=_outcome_account,
        ),
        Kind(
            MESSAGE,
            message_line,
            typed=("words",),
            card=MESSAGE_CARD,
            for_whom=_whispered_to,
            # A seat is told whether it is for them (for_you), and reads
            # the others' names; their ids stay here (ADR 0031), as does
            # the id of the character spoken as.
            held_back=("to", "speaker_id"),
            body=MessageBody,
            account=_no_account,
        ),
        Kind(
            SHOW,
            show_line,
            # The story's name comes from the saga, a seat's copy of it.
            typed=("title", "story"),
            card=SHOW_CARD,
            for_whom=_whispered_to,
            # As a Whisper's: the Players shown by name only (ADR 0031).
            held_back=("to",),
            body=ShowBody,
            account=_show_account,
        ),
        # A Show taken back: a note seen by whoever saw the Show, whose
        # card it changes to read withdrawn; for no one, as a Strike is.
        Kind(
            WITHDRAWN,
            lambda body: f"The storyguide withdraws: {body['title']}",
            # The Show's title, typed when it was shown, copied here.
            typed=("title",),
            amends=_always,
            for_whom=_no_one,
            held_back=(),
            body=WithdrawnBody,
            account=_no_account,
        ),
        # A Handout Shared: a note for those newly given it, naming them;
        # their Player ids stay here, as a Show's do (ADR 0031, 0038).
        Kind(
            HANDOUT_SHARED,
            handout_shared_line,
            # The sharer's name and the Players' come from the saga.
            typed=("title",),
            for_whom=_whispered_to,
            held_back=("to",),
            body=HandoutSharedBody,
            # Between some at the table, as a Whisper is: not the evening's.
            account=_no_account,
        ),
        # A Scene's banner and its end: words from the saga, and the place
        # as the players know it (scene_play.py); for the Table, so no one.
        Kind(
            SCENE_SET,
            scene_set_line,
            card=SCENE_CARD,
            for_whom=_no_one,
            held_back=(),
            body=SceneSetBody,
            account=_as_read,
            untyped="The Scene's title, place and aura, from the saga.",
        ),
        Kind(
            SCENE_ENDED,
            lambda body: f"Scene ended: {body['title']}",
            for_whom=_no_one,
            held_back=(),
            body=SceneEndedBody,
            account=_no_account,
            untyped="The Scene's title, from the saga.",
        ),
        # The host changed who rolls the dice: for the Table, so no one.
        Kind(
            WHO_ROLLS,
            lambda body: f"Who rolls the dice: {body['setting']}.",
            for_whom=_no_one,
            held_back=(),
            body=WhoRollsBody,
            account=_no_account,
            untyped="The setting's name, from the app.",
        ),
        # A fight in a Session: the table's (or, a Blind blow, the
        # storyguide's) lines, names as the players know them; the fight's
        # own log keeps the working. One line in the account, its end.
        Kind(
            FIGHT_BEGUN,
            fight_begun_line,
            for_whom=_no_one,
            held_back=(),
            body=FightBegunBody,
            account=_no_account,
            untyped="The fight's and its units' names, from the saga.",
        ),
        # A spell's blow may be struck, which takes back its effects; what
        # landed on whom stays here.
        Kind(
            BLOW,
            blow_line,
            strikable=True,
            strikes=lambda entry: bool(entry.body.get("effects")),
            for_whom=_no_one,
            held_back=("applied", "victim", "pending", "undefended"),
            body=BlowBody,
            account=_no_account,
            untyped="Names and the fight's own words, numbers and dice.",
        ),
        Kind(
            SPELL_EFFECTS,
            lambda body: str(body["text"]),
            follows=lambda body: int(body["roll"]),
            tagged=True,
            # Its blow's effects no longer wait: Confirm comes off it.
            amends=_always,
            for_whom=_no_one,
            held_back=("applied", "aegis_before", "aegis_after"),
            body=SpellEffectsBody,
            account=_no_account,
            untyped="Names and the fight's own words, and numbers.",
        ),
        Kind(
            FIGHT_ENDED,
            lambda body: f"{body['fight']}: {body['text']}",
            for_whom=_no_one,
            held_back=(),
            body=FightEndedBody,
            account=_as_read,
            untyped="The fight's name and outcome, from the saga.",
        ),
        # Whose turn it is, for whoever acts for the unit (the storyguide
        # sees every turn): its card offers the actions, foes, spells and
        # effects the turn may take.
        Kind(
            TURN,
            turn_line,
            for_whom=_controller,
            held_back=(),
            body=TurnBody,
            account=_no_account,
            untyped="Names, ids and the rules' own actions, from the saga.",
            card=TURN_CARD,
        ),
    )
}

#: The keys of each kind's body that hold typed words (KINDS' `typed`).
TYPED: dict[str, tuple[str, ...]] = {k: s.typed for k, s in KINDS.items() if s.typed}
#: The kinds whose bodies hold no typed words, each with why not (KINDS'
#: `untyped`): numbers, and names from the saga.
UNTYPED: dict[str, str] = {k: s.untyped for k, s in KINDS.items() if not s.typed}
#: The kinds of entry a Strike may take from the count: rolls, and a
#: spell's blow (may_strike says which entries).
STRIKABLE = frozenset(k for k, s in KINDS.items() if s.strikable)


def may_strike(entry: Entry) -> bool:
    """Whether a Strike may take `entry` from the count."""
    spec = kind_named(entry.kind)
    return spec is not None and spec.strikable and spec.strikes(entry)


def kind_named(kind: str) -> Kind | None:
    """The kind named `kind`, or None for one this version doesn't know."""
    return KINDS[kind] if is_one_of(kind, KINDS) else None


def kind_of(entry: Entry) -> Kind | None:
    """`entry`'s kind, or None for one this version doesn't know."""
    return kind_named(entry.kind)


def body_problem(kind: str, body: dict[str, Any]) -> str | None:
    """Why `body` isn't the body of an entry of `kind` (Kind.body), or
    None; a kind this version doesn't know is taken as it comes."""
    spec = kind_named(kind)
    return shapes.why_not_fits(body, spec.body) if spec is not None else None


def checked(entry: Entry) -> Entry:
    """`entry` as it came in (from the Chronicle's file, or a seat's host),
    or, when its body isn't its kind's, a DAMAGED entry in its place: it
    keeps its number, so what follows still reads, and is read by no one."""
    if body_problem(entry.kind, entry.body) is None:
        return entry
    return replace(entry, kind=DAMAGED, body={})


def text(entries: list[Entry], book: HasEntries) -> str:
    """`entries` (as one reader sees them), a line each, as markup."""
    if not entries:
        return "Nothing yet."
    struck = voided(book)
    return "\n".join(
        escape(f"{e.number}. {shown_clock(e.time)}  {_line(e, struck)}")
        for e in entries
        if e.kind != VOID
    )


# -- Remote seats --


@dataclass(frozen=True)
class Feed:
    """What a seat is sent: the Session under way, and the entries after
    the one it holds that its Player may see."""

    session_id: str
    entries: list[Entry]


def feed(saga: Saga, who: str, session_id: str, since: int) -> Feed | None:
    """The entries `who` may see after `since` in Session `session_id`'s
    Chronicle, read from the file as it stands. The numbers are that
    Session's: another Session under way now is fed from its start. A
    Session ended since is fed to its end (End Session included); None
    with nothing to feed."""
    session = under_way(saga)
    if session is None or session.id != session_id:
        ended = next((s for s in saga.sessions if s.id == session_id), None)
        if ended is not None and not ended.under_way and has_chronicle(saga, ended):
            session = ended
        elif session is None:
            return None
        else:
            since = 0
    path = path_of(saga, session)
    book = Chronicle(path, _load(path))
    return Feed(
        session.id,
        [
            stamped(e, who, session, saga)
            for e in book.since(since)
            if sees(e, who, session, saga)
        ],
    )


def stamped(entry: Entry, who: str, session: Session, saga: Saga | None) -> Entry:
    """`entry` as the host hands it to `who`'s seat, told whether it is for
    them, and without what its kind holds back (ADR 0031). The one place
    this is done, so live sending and catching up after a drop give the
    same pulses and send the same."""
    for_you = calls_attention(entry, who, session, saga)
    spec = kind_of(entry)
    body = entry.body
    if spec is not None and spec.held_back:
        body = {k: v for k, v in body.items() if k not in spec.held_back}
    return replace(entry, body=body, for_you=for_you)


class SeatChronicle:
    """The Chronicle as a Remote seat holds it: what its host sent, in
    memory only (a restart asks again from the start), told to subscribers
    as it comes (Observer)."""

    def __init__(self) -> None:
        self.session_id = ""
        self.entries: list[Entry] = []
        self._listeners: list[Callable[[Entry], None]] = []
        self._cleared: list[Callable[[], None]] = []

    def clear(self, session_id: str = "") -> None:
        """Hold nothing (a new Session's start): subscribers are told by
        `cleared`, so a pane draws itself again."""
        self.session_id, self.entries = session_id, []
        for listener in list(self._cleared):
            listener()

    def when_cleared(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._cleared.append(listener)

        def stop() -> None:
            if listener in self._cleared:
                self._cleared.remove(listener)

        return stop

    @property
    def last(self) -> int:
        """The number of the last entry held: what to ask for after."""
        return self.entries[-1].number if self.entries else 0

    def subscribe(self, listener: Callable[[Entry], None]) -> Callable[[], None]:
        self._listeners.append(listener)

        def stop() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return stop

    def take(self, session_id: str, entry: Entry) -> None:
        """An entry the host sent; one already held is passed over, and a
        new Session's entries start afresh."""
        if session_id != self.session_id:
            self.clear(session_id)
        if entry.number <= self.last:
            return
        self.entries.append(entry)
        for listener in list(self._listeners):
            listener(entry)


def for_reader(
    book: HasEntries, who: str, session: Session, saga: Saga | None = None
) -> list[Entry]:
    """The entries `who` reads, in order: those they may see, less the
    line telling a player a Blind roll was made, for the Session's
    storyguide, who has the roll itself."""
    return [e for e in book.entries if reads(e, who, session, saga)]


def reads(entry: Entry, who: str, session: Session, saga: Saga | None = None) -> bool:
    """Whether `who` reads `entry` (for_reader, one entry at a time)."""
    spec = kind_of(entry)
    if (
        spec is not None
        and spec.storyguide_skips
        and who == storyguide_of(session, saga)
    ):
        return False
    return sees(entry, who, session, saga)


def line(entry: Entry, struck: dict[int, str]) -> str:
    """`entry`'s line, as the Chronicle reads (plain text, not markup);
    `struck` is `voided(book)`, worked out once for all the lines drawn."""
    return _line(entry, struck)


def for_whom(
    entry: Entry, session: Session, saga: Saga | None = None
) -> frozenset[str]:
    """Who `entry`, in the host's own Chronicle, is meant for: its kind's
    rule (Kind.for_whom); no one for a kind this version doesn't know."""
    spec = kind_of(entry)
    return spec.for_whom(entry, session, saga) if spec is not None else NO_ONE


def calls_attention(
    entry: Entry, who: str, session: Session, saga: Saga | None = None
) -> bool:
    """Whether `entry`, in the host's own Chronicle, calls `who`'s collapsed
    pane (Reader.calls_attention, for any book)."""
    return who in for_whom(entry, session, saga)


def visibility_tag(audience: Audience) -> str:
    """How a roll seen by `audience` is marked: "Blind" (the storyguide
    alone), "Private" (chosen Players), "" (the Table)."""
    if audience.to == TABLE:
        return ""
    return "Blind" if audience.to == STORYGUIDE else "Private"


@dataclass(frozen=True)
class Reader:
    """The Chronicle as one person reads it, the same whether `book` is
    the host's own or what a Remote seat was sent (which comes already
    filtered, without the Players chosen or what each kind holds back, so
    a Whisper there has no recipients' ids, and told which entries are for
    it): which entries they read, which call their attention, whether they
    may answer a Roll request, and a request's answer as they see it. At
    a seat, attention is the host's word (`for_you`), never the kind's
    rule, which needs what was held back.

    Pattern: an Adapter over two sources, the host's Chronicle and a
    seat's feed."""

    book: HasEntries
    who: str
    session: Session
    saga: Saga | None = None

    @property
    def at_seat(self) -> bool:
        return isinstance(self.book, SeatChronicle)

    @property
    def runs_the_session(self) -> bool:
        return self.who == storyguide_of(self.session, self.saga)

    def reads(self, entry: Entry) -> bool:
        """Whether this person reads `entry`: at the host, through the
        audience filter; at a seat, what the host sent, less the line
        telling a player a Blind roll was made, for the storyguide, and
        anything damaged (as the host's own filter, `sees`)."""
        if not self.at_seat:
            return reads(entry, self.who, self.session, self.saga)
        if entry.kind == DAMAGED:
            return False
        spec = kind_of(entry)
        return not (
            spec is not None and spec.storyguide_skips and self.runs_the_session
        )

    def entries(self) -> list[Entry]:
        """The entries this person reads, in order."""
        return [e for e in self.book.entries if self.reads(e)]

    def calls_attention(self, entry: Entry) -> bool:
        """Whether `entry` calls this person's collapsed pane: at the host,
        its kind's rule; at a seat, what the host said ("for you")."""
        if self.at_seat:
            return entry.for_you is True
        return calls_attention(entry, self.who, self.session, self.saga)

    def may_answer(self, request: Entry, character_id: str) -> bool:
        """Whether this person answers `request` for `character_id` now:
        at the host, as the host checks it; at a seat, the roller the
        request names who hasn't answered yet (the host checks again)."""
        if any(
            e.body.get("character_id") == character_id
            for e in answers(self.book, request.number)
        ):
            return False
        if not self.at_seat and self.saga is not None:
            why = why_not_answer(
                self.book,
                self.saga,
                self.session,
                request.number,
                character_id,
                self.who,
            )
            return why is None
        return self.who == roller_of(request, character_id)

    def kept_ease(self, request: Entry) -> int | None:
        """`request`'s Ease Factor kept from its players, for the Session's
        storyguide's eyes; None for anyone else or none kept."""
        if not self.runs_the_session:
            return None
        return hidden_ease(self.book, request.number)

    def _answers_for(self, request: Entry, character_id: str) -> list[Entry]:
        return [
            e
            for e in answers(self.book, request.number)
            if e.body.get("character_id") == character_id
        ]

    def answer_seen(self, request: Entry, character_id: str) -> Entry | None:
        """`character_id`'s answer to `request`, if this person reads it."""
        made = self._answers_for(request, character_id)
        return next((e for e in made if self.reads(e)), None)

    def answer_roll(self, request: Entry, character_id: str) -> roll_record.Roll | None:
        """`character_id`'s answer to `request` as its standard card's roll,
        for this person: read against the Ease Factor kept from the players
        by the storyguide alone; None for no answer yet, one they may not
        see, or one kept before its record."""
        seen = self.answer_seen(request, character_id)
        rolls = roll_record.rolls_of(seen.body) if seen is not None else None
        if not rolls:
            return None
        kept = self.kept_ease(request)
        return rolls[0] if kept is None else roll_record.read_against(rolls[0], kept)

    def answer_result(self, request: Entry, character_id: str) -> str:
        """`character_id`'s answer to `request` as this person sees it: its
        total and whether it succeeded (against the Ease Factor kept from
        the players, for the storyguide), "botch", "rolled" for one they
        may not see, or "…" for none yet."""
        if not self._answers_for(request, character_id):
            return "…"
        seen = self.answer_seen(request, character_id)
        if seen is None:
            return "rolled"
        body = seen.body
        if body.get("botches"):
            return "botch"
        result = str(body.get("total"))
        kept = self.kept_ease(request)
        if kept is not None:
            return result + (" ✓" if int(body["total"]) >= kept else " ✗")
        if body.get("succeeded") is not None:
            return result + (" ✓" if body["succeeded"] else " ✗")
        return result
