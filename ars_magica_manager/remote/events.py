"""The Chronicle sent to Remote seats, and rolls asked from them (protocol 2;
ADRs 0018 and 0019).

A seat opens a second connection used only for events, signs in on it as
on its first, and sends `events_since` once with the number of the last
entry it holds (0 after a restart: a seat keeps entries in memory only).
From then on the host sends a `chronicle` frame down that connection for
each entry of the Session under way that the seat's Player may see, read
from the Chronicle file as it grows (the window writes it too): already
held entries first, then each new one within about a second. The request
connection, and its one-request-one-answer loop, is unchanged.

There is one `chronicle` frame for every kind of entry: its envelope,
with the body as JSON text. A seat that meets a kind it doesn't know
shows that this version can't show it. Who may see an entry is decided
here, at the host: an entry the Player may not see is never sent. Each
frame also says whether the entry is for the seat's Player (`for_you`,
ADR 0031), worked out at the host by chronicle.stamped.

A seat rolls with `roll`: what to roll, never a total (from the sheet,
the Characteristic, the Ability and whether a Specialty applies). The host
rolls it once (chronicle.free_roll), for a character its Player plays
tonight, working the sheet's terms out from the saga. `confidence` spends
Confidence on a roll already made (chronicle.spend_confidence), and
`answer` answers a Roll request for a character the seat's Player rolls
for (chronicle.answer). `dice` (protocol 4) rolls other tabletops' dice,
`/roll 3d6+2` on the Chronicle line: how many, how many sides and the
modifier, the host drawing the faces (chronicle.dice_roll). All count
toward the seat's ROLLS_PER_MINUTE.

Where the saga lets dice be entered (protocol 5), `roll`, `dice` and
`answer` may carry `faces`, the faces the seat's person typed (`_faces`:
digits and commas). The host takes them only for a roll it would ask that
seat for (table_rolls.why_not_enter: not while the app rolls the saga's
dice, nor a Blind roll's but from the storyguide's seat; an answer's only
while its request waits on that character), each on its die and together
the whole roll (table_rolls.faces_fit), and writes the roll marked as
entered by the seat's Player, named from its own saga.

A seat sends a Message with `say` (protocol 4): its words, those it
Whispers to (none: the Table) and the records it links ("kind:id:name",
refused if the host's saga has renamed one since the seat's copy). The host writes it as its Player
(chronicle.message), and like any entry it is sent only to the seats
that may see it. Messages count toward MESSAGES_PER_MINUTE.

A seat's Table roll made from a form (table_rolls.py) works the form's
rule at the seat, but draws each die from the host with `form_die`, one
at a time: the first opens the roll on that connection (the form, the
character, who sees it), the host draws and keeps every face, and
`form_done` closes it with the form's result lines, the host writing the
entry with the faces it kept; a spell cast at the seat adds its
target and effects, which the host checks and keeps waiting for its
storyguide to confirm. `form_cancel`, or the connection
closing first, writes the dice drawn as cancelled. An invocation (RoP: The
Divine p. 87) sends its total with `form_secret`, once a roll: the host
draws the storyguide's die against it as a Blind roll and answers only
whether it is heard, never the die or the target. Dice count toward the
seat's DICE_PER_MINUTE. A first `form_die` with a `face` (protocol 5)
opens the roll as entered, checked as `roll`'s faces are: every die then
comes with the face its person typed, a d10's 0 to 9 (`_why_not_face`),
and the host keeps those instead of drawing; the secret die stays the
host's own.

A seat reads a played Session's Chronicle with `played_session` (protocol
4), on its request connection: the host answers with the frames that
Session's Player may see, the same as `chronicle` frames, in parts
(records.in_parts), or `chronicle_refused` with why (under way, or no
Chronicle). Reads count toward PAST_PER_MINUTE.

Pattern: Observer. The host's loop for an events connection watches the
Chronicle file and tells the seat of each entry new to it.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

from .. import (
    cast_posts,
    chronicle,
    incoming,
    models,
    references,
    shapes,
    storage,
    table_rolls,
)
from ..models import Saga
from ..recorded_dice import DrawnDice, RecordingDice
from ..rules import bjornaer
from .protocol import (
    CHEAP,
    Body,
    Field,
    Limit,
    MessageSpec,
    Refused,
    Reply,
    Session,
    Unlimited,
)
from .records import in_parts

#: The reply that turns a connection into an events connection.
EVENTS = "events"
#: One Chronicle entry, sent unasked down an events connection.
CHRONICLE = "chronicle"
#: Rolls one seat may ask for in a minute (every message is also held to
#: its connection's pace, Limits.messages_per_window).
ROLLS_PER_MINUTE = 30
#: Messages and Whispers one seat may send in a minute.
MESSAGES_PER_MINUTE = 30
#: Dice one seat may draw for form rolls in a minute: a form with stress
#: doublings and botch dice draws several. Kept below a connection's own
#: limit on messages, so the seat is told why rather than cut off.
DICE_PER_MINUTE = 50
#: The farthest from 0 an invocation total a seat sends may be, against
#: the storyguide's secret die (`form_secret`).
MOST_ROLLED = 999
#: The longest result a seat sends back for a form roll (its lines,
#: joined by newlines).
MAX_LINES = 2_000
#: The longest a form roll's spell effects may be (cast_posts.from_seat), as
#: JSON text.
MAX_KEPT = 4_000
#: How often an events connection looks for new entries, in seconds.
EVERY = 1.0
#: The longest body (as JSON text) a frame carries; an entry's body is a
#: few hundred characters, far inside the secure channel's message.
MAX_BODY = chronicle.ENTRY_LIMIT


#: An entry too large to send whole: the seat shows it as one it can't
#: show, rather than a body cut short.
TOO_LARGE = "too-large"

#: Played Sessions one seat may read in a minute: each reads a whole file.
PAST_PER_MINUTE = 30
#: The most a played Session's entries may be, sent to a seat.
PAST_CAP = 20 * 1024 * 1024
#: Why a seat is refused a played Session's Chronicle it may otherwise read.
TOO_LONG = "That Session's Chronicle is too long to send."

#: Where an events connection stands: the Session it is being sent, and
#: the last entry of it sent ("" and 0: nothing yet).
Cursor = tuple[str, int]


def frame(session_id: str, entry: chronicle.Entry) -> Reply:
    """`entry` as a flat frame, as chronicle.stamped hands it to a seat.
    Only who may see it in general (Table, Storyguide or Chosen) goes,
    never the Players chosen (a Whisper's body names those it is to by
    name alone, as its card shows them), and whether it is for this
    seat's Player (`for_you`, ADR 0031)."""
    body = json.dumps(entry.body, ensure_ascii=False)
    kind = entry.kind
    if len(body) > MAX_BODY:
        kind, body = TOO_LARGE, "{}"
    return Reply(
        CHRONICLE,
        {
            "session": session_id,
            "number": entry.number,
            "time": entry.time,
            "kind": kind,
            "author": entry.author,
            "audience": entry.audience.to,
            "body": body,
            "for_you": entry.for_you is True,
        },
    )


def entry_of(body: Body) -> tuple[str, chronicle.Entry]:
    """A frame's Session and entry, as a seat reads it; ValueError for one
    of the wrong shape (the host may be hostile), and a damaged entry
    (chronicle.checked) for a body that isn't its kind's."""
    number, inner = body.get("number"), body.get("body")
    texts = [body.get(k) for k in ("session", "time", "kind", "author", "audience")]
    if not isinstance(number, int) or not isinstance(inner, str):
        raise ValueError("A Chronicle entry of the wrong shape.")
    if not all(isinstance(t, str) for t in texts):
        raise ValueError("A Chronicle entry of the wrong shape.")
    session_id, time_, kind, author, audience = (str(t) for t in texts)
    data: Any = json.loads(inner)
    if not isinstance(data, dict):
        raise ValueError("A Chronicle entry's body isn't a record.")
    # A body that isn't its kind's is held as damaged and read by no one.
    return session_id, chronicle.checked(
        chronicle.Entry(
            number,
            time_,
            kind,
            author,
            chronicle.Audience(audience),
            data,
            for_you=body.get("for_you") is True,
        )
    )


def poller(saga_id: str) -> Callable[[str, Cursor], tuple[list[Reply], Cursor]]:
    """For the host's events loop: a Player's frames after `cursor`, and
    where to go on from. The saga is read afresh each time, so a Session
    begun or ended in the window is seen. Polling leaves the host's save
    baseline alone. A file that can't be read just now sends nothing this time."""

    def poll(player_id: str, cursor: Cursor) -> tuple[list[Reply], Cursor]:
        session_id, since = cursor
        try:
            saga = storage.saga_from_data(
                incoming.read_json(storage.saga_path(saga_id))
            )
            if not session_id:
                found_session = chronicle.under_way(saga)
                session_id = found_session.id if found_session is not None else ""
            found = chronicle.feed(saga, player_id, session_id, since)
        except OSError, ValueError:
            return [], cursor
        if found is None:
            return [], cursor
        if found.session_id != cursor[0]:
            since = 0
        frames = [frame(found.session_id, e) for e in found.entries]
        last = found.entries[-1].number if found.entries else since
        return frames, (found.session_id, last)

    return poll


def _links(saga: Saga, text: str) -> tuple[references.Ref, ...] | str:
    """The records a seat's Message links ("kind:id:name" a line, the name
    as the seat wrote it), or why one can't be linked: no record of the
    saga, or one renamed on the host since the seat's copy."""
    found: list[references.Ref] = []
    for line in text.split("\n"):
        if not line:
            continue
        kind, _, rest = line.partition(":")
        record_id, _, written = rest.partition(":")
        record = references.find(saga, kind, record_id)
        if record is None:
            return "Link only records you may open."
        if written and written != record.name:
            return f"{written} is now {record.name} on the host: link it again."
        found.append(references.Ref(kind, record_id, record.name))
    return tuple(found)


class _SeatFaces(DrawnDice):
    """The faces a seat's person entered for its form roll, one a die: each
    draw gives the face the seat sent with it (`face`)."""

    def __init__(self) -> None:
        super().__init__()
        self.face = 0

    def randrange(self, start: int, stop: int | None = None, step: int = 1) -> int:
        del start, stop, step  # checked against the die before it is set
        return self.face


def _seat_faces(roll: table_rolls.HostRoll) -> _SeatFaces | None:
    """The entered faces `roll` draws from, if its seat enters them."""
    drawn = roll.dice
    source = drawn.source if isinstance(drawn, RecordingDice) else None
    return source if isinstance(source, _SeatFaces) else None


def _open_form_roll(saga_id: str, session: Session, body: Body) -> table_rolls.HostRoll:
    """A seat's form roll, opened at its first die: the Session under
    way, the form, the character, who sees it and whether the character
    suffered it (harm, made whether or not they can act), checked as the
    host's own window would (ValueError says why not). Suffered or not,
    the character must be one the seat's Player may roll for. A first die
    with a face opens it entered (protocol 5): every die then comes with
    the face the seat's person typed, if the saga lets them enter it
    (`table_rolls.why_not_enter`)."""
    try:
        saga = storage.load_saga(saga_id)
    except OSError, ValueError:
        raise ValueError("The saga can't be read just now.") from None
    under_way = chronicle.under_way(saga)
    if under_way is None:
        raise ValueError("No Session is under way.")
    problem = chronicle.typed_problem(chronicle.FORM_ROLL, {"form": str(body["form"])})
    if problem:
        raise ValueError(problem)
    opening = table_rolls.Opening(
        str(body["form"]),
        str(body.get("character_id", "")),
        str(body["visibility"]),
        body.get("suffered") is True,
    )
    book = chronicle.Chronicle(chronicle.path_of(saga, under_way), [])
    by = session.player_id
    if "face" not in body:
        return table_rolls.HostRoll(saga, under_way, opening, by=by, book=book)
    problem = table_rolls.why_not_enter(saga, under_way, opening.visibility, by)
    if problem:
        raise ValueError(problem)
    return table_rolls.HostRoll(
        saga,
        under_way,
        opening,
        by=by,
        source=_SeatFaces(),
        book=book,
        entered_by=chronicle.name_at(saga, under_way, by),
    )


#: One verb a seat asks the host to do at the table: given the Session's
#: Chronicle, the saga, the Session under way, the seat's Player and what
#: the seat sent, the entry it wrote (ValueError: refused).
Act = Callable[[chronicle.Chronicle, Saga, models.Session, str, Body], chronicle.Entry]


def table_verb(
    saga_id: str,
    *,
    refused: str,
    done: str,
    unsaved: str,
    act: Act,
) -> Callable[[Session, Body], Reply]:
    """A seat's verb at the table, its steps said once: the saga read
    afresh, a Session under way, its Chronicle caught up, then `act`; its
    entry's number, or why not (`refused`). Its limit is its spec's."""

    def handle(session: Session, body: Body) -> Reply:
        try:
            saga = storage.load_saga(saga_id)
        except OSError, ValueError:
            return Reply(refused, {"why": "The saga can't be read just now."})
        under_way = chronicle.under_way(saga)
        if under_way is None:
            return Reply(refused, {"why": "No Session is under way."})
        # A Chronicle of this thread's own, never the window's open one.
        book = chronicle.Chronicle(chronicle.path_of(saga, under_way), [])
        try:
            book.refresh()
            entry = act(book, saga, under_way, session.player_id, body)
        except ValueError as problem:
            return Reply(refused, {"why": str(problem)[:200]})
        except OSError:
            return Reply(refused, {"why": unsaved})
        return Reply(done, {"number": entry.number})

    return handle


def _request_of(body: Body) -> chronicle.RollRequest:
    """The roll a seat's `roll` asks for (its fields already checked)."""
    ease = body.get("ease_factor")
    characteristic = str(body.get("characteristic", ""))
    sheet = (
        chronicle.SheetRoll(
            characteristic,
            str(body.get("ability", "")),
            body.get("specialty") is True,
            aura=int(body.get("aura", 0)),
            aura_realm=str(body.get("aura_realm", "")),
            in_regio=body.get("aura_regio") is True,
        )
        if characteristic
        else None
    )
    return chronicle.RollRequest(
        stress=body["die"] == "stress",
        modifier=int(body["modifier"]),
        botch_dice=int(body["botch_dice"]) if body["die"] == "stress" else 0,
        ease_factor=ease if isinstance(ease, int) else None,
        for_what=str(body.get("for", "")),
        character_id=str(body.get("character_id", "")),
        visibility=str(body["visibility"]),
        sheet=sheet,
    )


#: Why a seat's faces can't be read.
FACES_SHAPE = "Faces are whole numbers, separated by commas."
#: The most faces a seat sends with one roll (digits, commas between).
FACES_LIMIT = 120


def _faces(body: Body) -> tuple[int, ...] | None:
    """The faces a seat's person entered for a roll (protocol 5), None
    when it sent none; ValueError when they aren't plain digits (0-9 only,
    no sign, space or other script's digits), a minus sign allowed so a
    negative face is refused as off the die."""
    if "faces" not in body:
        return None
    parts = str(body["faces"]).split(",")
    if not all(
        part.removeprefix("-").isascii() and part.removeprefix("-").isdigit()
        for part in parts
    ):
        raise ValueError(FACES_SHAPE)
    return tuple(int(part) for part in parts)


def _roll(
    book: chronicle.Chronicle,
    saga: Saga,
    under_way: models.Session,
    by: str,
    body: Body,
) -> chronicle.Entry:
    request = _request_of(body)
    faces = _faces(body)
    if faces is None:
        return chronicle.free_roll(book, saga, under_way, request, by=by)
    return table_rolls.entered_free_roll(
        book,
        saga,
        under_way,
        request,
        faces,
        by=by,
        entered_by=chronicle.name_at(saga, under_way, by),
    )


def _dice(
    book: chronicle.Chronicle,
    saga: Saga,
    under_way: models.Session,
    by: str,
    body: Body,
) -> chronicle.Entry:
    request = chronicle.DiceRequest(
        int(body["count"]),
        int(body["sides"]),
        int(body["modifier"]),
        for_what=str(body.get("for", "")),
        character_id=str(body.get("character_id", "")),
        visibility=str(body["visibility"]),
    )
    faces = _faces(body)
    if faces is None:
        return chronicle.dice_roll(book, saga, under_way, request, by=by)
    return table_rolls.entered_dice_roll(
        book,
        saga,
        under_way,
        request,
        faces,
        by=by,
        entered_by=chronicle.name_at(saga, under_way, by),
    )


def _confidence(
    book: chronicle.Chronicle,
    saga: Saga,
    under_way: models.Session,
    by: str,
    body: Body,
) -> chronicle.Entry:
    return chronicle.spend_confidence(
        book, saga, under_way, int(body["roll"]), int(body["points"]), by=by
    )


def _mythic_feat(
    book: chronicle.Chronicle,
    saga: Saga,
    under_way: models.Session,
    by: str,
    body: Body,
) -> chronicle.Entry:
    return chronicle.mythic_feat(
        book,
        saga,
        under_way,
        str(body["character_id"]),
        str(body["feat"]),
        by=by,
    )


def _answer(
    book: chronicle.Chronicle,
    saga: Saga,
    under_way: models.Session,
    by: str,
    body: Body,
) -> chronicle.Entry:
    number, character_id = int(body["request"]), str(body["character_id"])
    specialty = body.get("specialty") is True
    faces = _faces(body)
    if faces is None:
        return chronicle.answer(
            book, saga, under_way, number, character_id, by=by, specialty=specialty
        )
    return table_rolls.entered_answer(
        book,
        saga,
        under_way,
        number,
        character_id,
        faces,
        by=by,
        specialty=specialty,
        entered_by=chronicle.name_at(saga, under_way, by),
    )


def _say(
    book: chronicle.Chronicle,
    saga: Saga,
    under_way: models.Session,
    by: str,
    body: Body,
) -> chronicle.Entry:
    to = tuple(t for t in str(body.get("to", "")).split("\n") if t)
    links = _links(saga, str(body.get("links", "")))
    if isinstance(links, str):
        raise ValueError(links)
    return chronicle.message(
        book,
        saga,
        under_way,
        str(body["words"]),
        to=to,
        links=links,
        # Checked against whom `by`, the signed-in Player, may speak as.
        speaker=str(body.get("speaker", "")),
        by=by,
    )


def _cancel(session: Session) -> None:
    """Write the dice a seat drew for a form roll it never finished."""
    roll = session.form_roll
    session.form_roll = None
    if isinstance(roll, table_rolls.HostRoll):
        roll.cancel()


#: Why a die of a roll the host draws comes with a face, or one of an
#: entered roll without one, or with one the die hasn't.
NO_FACE_WANTED = "The host draws this roll's dice: send no face."
FACE_WANTED = "Each of this roll's dice is entered: send its face."
FACE_OFF_THE_DIE = "That face isn't on the die: nothing was drawn."
#: Why a draw's range is empty or no range at all.
NO_SUCH_DIE = "No such die."
#: The draw a d10 is, as a seat sends it: 0 to 9.
D10 = (0, 10, 1)


def _entered_faces(start: int, stop: int, step: int) -> range:
    """The faces a person may enter for a draw from `range(start, stop,
    step)`: a d10's 0 to 9, and for any other draw a rule makes only its
    first, as entered_dice.EnteringDice gives."""
    return range(10) if (start, stop, step) == D10 else range(start, start + 1)


def _why_not_face(
    roll: table_rolls.HostRoll, body: Body, start: int, stop: int, step: int
) -> str | None:
    """Why the face `body` sends (or doesn't) can't be the next die of
    `roll`, drawn from `range(start, stop, step)`, or None."""
    face = body.get("face")
    if _seat_faces(roll) is None:
        return None if face is None else NO_FACE_WANTED
    if not isinstance(face, int):
        return FACE_WANTED
    try:
        on_the_die = face in range(start, stop, step)
    except ValueError:
        return NO_SUCH_DIE
    if not on_the_die or face not in _entered_faces(start, stop, step):
        return FACE_OFF_THE_DIE
    return None


def _form_roll_specs(saga_id: str, clock: Callable[[], float]) -> list[MessageSpec]:
    """`form_die`, `form_done`, `form_cancel` and `form_secret`: a seat's
    Table roll made from a form, its dice drawn by the host one at a time."""
    # form_die and form_secret draw dice alike: one allowance for both.
    dice = Limit.per_minute(
        DICE_PER_MINUTE, "roll_refused", "Too many dice: wait a minute.", clock
    )
    drawn = Unlimited(
        "Finishes or cancels the roll whose dice this connection drew, once, "
        "and clears them: the dice are drawn under their own limit."
    )

    def form_die(session: Session, body: Body) -> Reply:
        roll = session.form_roll
        opening = not isinstance(roll, table_rolls.HostRoll)
        if not isinstance(roll, table_rolls.HostRoll):  # opening, narrowed
            try:
                roll = _open_form_roll(saga_id, session, body)
            except ValueError as problem:
                return Reply("roll_refused", {"why": str(problem)[:200]})
        start, stop, step = int(body["start"]), int(body["stop"]), int(body["step"])
        # A first die refused leaves no roll open: the next opens afresh.
        problem = _why_not_face(roll, body, start, stop, step)
        if problem:
            return Reply("roll_refused", {"why": problem})
        if (entered := _seat_faces(roll)) is not None:
            entered.face = int(body["face"])
        try:
            face = roll.dice.randrange(start, stop, step)
        except ValueError:
            return Reply("roll_refused", {"why": NO_SUCH_DIE})
        if opening:
            session.form_roll = roll
            session.on_close.append(lambda: _cancel(session))
        return Reply("die", {"face": face})

    def form_done(session: Session, body: Body) -> Reply:
        roll = session.form_roll
        if not isinstance(roll, table_rolls.HostRoll) or not roll.faces:
            return Reply("roll_refused", {"why": "No dice were drawn for that roll."})
        session.form_roll = None
        lines = [line for line in str(body.get("lines", "")).split("\n") if line]
        problem = next(
            (said for line in lines if (said := shapes.why_not_words(line))), None
        )
        kept: chronicle.FormRollKept | None = None
        if not problem and body.get("kept"):
            # A spell's effects or a Ritual's Aegis, which the host can't
            # wholly check: they wait for its storyguide to confirm,
            # whatever the house rule says.
            found = cast_posts.from_seat(
                roll.saga,
                roll.opening.form,
                str(body["kept"]),
                character_id=roll.opening.character_id,
                by=roll.by,
            )
            if isinstance(found, str):
                problem = found
            else:
                kept = found
        if problem:
            # Its dice stay in the Chronicle, as drawn, then cancelled.
            roll.cancel()
            return Reply("roll_refused", {"why": problem[:200]})
        refused = roll.finish(lines, kept)
        if refused:
            return Reply("roll_refused", {"why": refused[:200]})
        return Reply("rolled", {"number": roll.number})

    def form_cancel(session: Session, _body: Body) -> Reply:
        _cancel(session)
        return Reply("noted")

    def form_secret(session: Session, body: Body) -> Reply:
        # The storyguide's secret die against the seat's invocation total,
        # only to a roll named as an invocation: the die and the target
        # stay in the host's Blind roll, written after the seat's roll. The
        # total itself is the seat's: the host holds none of its form's
        # values to check it against.
        roll = session.form_roll
        if not isinstance(roll, table_rolls.HostRoll) or not roll.faces:
            return Reply("roll_refused", {"why": "No dice were drawn for that roll."})
        try:
            heard = roll.secret_invocation(int(body["rolled"]))
        except table_rolls.DiceUnavailable as problem:
            return Reply("roll_refused", {"why": str(problem)[:200]})
        return Reply("secret", {"heard": heard})

    return [
        MessageSpec(
            "form_die",
            {
                "form": Field(str, max_length=120),
                "character_id": Field(str, max_length=64, required=False),
                "visibility": Field(str, max_length=16),
                "suffered": Field(bool, required=False),
                "start": Field(int, low=-(2**31), high=2**31 - 1),
                "stop": Field(int, low=-(2**31), high=2**31 - 1),
                "step": Field(int, low=-(2**31), high=2**31 - 1),
                # The face the seat's person entered (protocol 5).
                "face": Field(int, low=-(2**31), high=2**31 - 1, required=False),
            },
            form_die,
            dice,
        ),
        MessageSpec(
            "form_done",
            {
                "lines": Field(str, max_length=MAX_LINES, required=False),
                "kept": Field(str, max_length=MAX_KEPT, required=False),
            },
            form_done,
            drawn,
        ),
        MessageSpec("form_cancel", {}, form_cancel, drawn),
        MessageSpec(
            "form_secret",
            {"rolled": Field(int, low=-MOST_ROLLED, high=MOST_ROLLED)},
            form_secret,
            dice,
        ),
    ]


def _message_specs(saga_id: str, clock: Callable[[], float]) -> list[MessageSpec]:
    """`say`: a Message or Whisper from a seat, written by the host as its
    Player."""
    say = table_verb(
        saga_id,
        refused="message_refused",
        done="said",
        unsaved="The Message couldn't be saved.",
        act=_say,
    )

    return [
        MessageSpec(
            "say",
            {
                "words": Field(str, max_length=chronicle.MESSAGE_LIMIT),
                "to": Field(str, max_length=2_000, required=False),
                "links": Field(str, max_length=4_000, required=False),
                "speaker": Field(str, max_length=64, required=False),
            },
            say,
            Limit.per_minute(
                MESSAGES_PER_MINUTE,
                "message_refused",
                "Too many Messages: wait a minute.",
                clock,
            ),
        ),
    ]


def played(saga: Saga, player_id: str, session_id: str) -> list[Reply] | str:
    """Played Session `session_id`'s entries as `player_id`'s seat is sent
    them (frames, as the events connection sends; `feed` filters and
    stamps them), or why not."""
    session = chronicle.played_session(saga, session_id)
    if isinstance(session, str):
        return session
    found = chronicle.feed(saga, player_id, session.id, 0)
    if found is None or found.session_id != session.id:
        return chronicle.NO_CHRONICLE_NOTE
    return [frame(session.id, e) for e in found.entries]


def _past_specs(saga_id: str, clock: Callable[[], float]) -> list[MessageSpec]:
    """`played_session`: a played Session's Chronicle, for a seat to read
    (protocol 4), as its Player may see it."""

    def played_session(session: Session, body: Body) -> Reply:
        try:
            saga = storage.load_saga(saga_id)
            found = played(saga, session.player_id, str(body["session"]))
        except OSError, ValueError:
            return Reply(
                "chronicle_refused", {"why": "The saga can't be read just now."}
            )
        if isinstance(found, str):
            return Reply("chronicle_refused", {"why": found})
        blob = json.dumps([f.body for f in found], ensure_ascii=False).encode()
        if len(blob) > PAST_CAP:
            return Reply("chronicle_refused", {"why": TOO_LONG})
        return in_parts("played_session", blob, {"session": str(body["session"])})

    return [
        MessageSpec(
            "played_session",
            {"session": Field(str, max_length=64)},
            played_session,
            Limit.per_minute(
                PAST_PER_MINUTE,
                "chronicle_refused",
                "Too many Chronicles asked for: wait a minute.",
                clock,
            ),
        )
    ]


def event_specs(
    saga_id: str, clock: Callable[[], float] = time.monotonic
) -> list[MessageSpec]:
    """`events_since`, `played_session` and `roll`, for a signed-in seat."""
    # Every roll a seat makes at the table shares one allowance.
    rolls = Limit.per_minute(
        ROLLS_PER_MINUTE, "roll_refused", "Too many rolls: wait a minute.", clock
    )

    def events_since(_session: Session, body: Body) -> Reply:
        # A Session the saga no longer has is followed from the one under
        # way (chronicle.feed); one no Session's id could be is refused.
        session_id = str(body.get("session", ""))
        if session_id and not shapes.is_plain_id(session_id):
            raise Refused
        return Reply(EVENTS, {"session": session_id, "since": body["since"]})

    def rolling(act: Act, unsaved: str) -> Callable[[Session, Body], Reply]:
        return table_verb(
            saga_id, refused="roll_refused", done="rolled", unsaved=unsaved, act=act
        )

    roll = rolling(_roll, "The roll couldn't be saved.")
    dice = rolling(_dice, "The roll couldn't be saved.")
    confidence = rolling(_confidence, "The Chronicle couldn't be saved.")
    mythic_feat = rolling(_mythic_feat, "The Chronicle couldn't be saved.")
    answer = rolling(_answer, "The roll couldn't be saved.")

    return [
        *_form_roll_specs(saga_id, clock),
        *_message_specs(saga_id, clock),
        *_past_specs(saga_id, clock),
        MessageSpec(
            "events_since",
            {
                "session": Field(str, max_length=64, required=False),
                "since": Field(int, low=0, high=10**6),
            },
            events_since,
            # It turns this connection into an events one, which sends nothing more.
            CHEAP,
        ),
        MessageSpec(
            "roll",
            {
                "die": Field(str, max_length=8),
                "modifier": Field(int, low=-99, high=99),
                "botch_dice": Field(int, low=0, high=10),
                "ease_factor": Field(int, low=0, high=99, required=False),
                "for": Field(str, max_length=chronicle.FOR_LIMIT, required=False),
                "character_id": Field(str, max_length=64, required=False),
                "visibility": Field(str, max_length=16),
                "characteristic": Field(str, max_length=16, required=False),
                "ability": Field(str, max_length=120, required=False),
                "specialty": Field(bool, required=False),
                # The aura a supernatural Ability is rolled in (scene_aura).
                "aura": Field(int, low=-99, high=99, required=False),
                "aura_realm": Field(str, max_length=16, required=False),
                "aura_regio": Field(bool, required=False),
                # The faces the seat's person entered (protocol 5).
                "faces": Field(str, max_length=FACES_LIMIT, required=False),
            },
            roll,
            rolls,
        ),
        MessageSpec(
            # Other tabletops' dice: what to roll, drawn by the host (ADR
            # 0018) unless the seat's person entered the faces;
            # chronicle.why_not_dice checks again.
            "dice",
            {
                "count": Field(int, low=1, high=chronicle.MOST_DICE),
                "sides": Field(
                    int, low=chronicle.FEWEST_SIDES, high=chronicle.MOST_SIDES
                ),
                "modifier": Field(
                    int, low=-chronicle.MOST_MODIFIER, high=chronicle.MOST_MODIFIER
                ),
                "for": Field(str, max_length=chronicle.FOR_LIMIT, required=False),
                "character_id": Field(str, max_length=64, required=False),
                "visibility": Field(str, max_length=16),
                "faces": Field(str, max_length=FACES_LIMIT, required=False),
            },
            dice,
            rolls,
        ),
        MessageSpec(
            "confidence",
            {
                "roll": Field(int, low=1, high=10**6),
                "points": Field(int, low=1, high=99),
            },
            confidence,
            rolls,
        ),
        MessageSpec(
            "mythic_feat",
            {
                "character_id": Field(str, max_length=64),
                "feat": Field(str, max_length=bjornaer.MYTHIC_FEAT_MAX_LENGTH),
            },
            mythic_feat,
            rolls,
        ),
        MessageSpec(
            "answer",
            {
                "request": Field(int, low=1, high=10**6),
                "character_id": Field(str, max_length=64),
                "specialty": Field(bool, required=False),
                "faces": Field(str, max_length=FACES_LIMIT, required=False),
            },
            answer,
            rolls,
        ),
    ]
