"""The Show form (the Virtual Tabletop preview): what to show (a record
with a printed sheet, or a picture already in the saga), its title (the
record's or picture's name unless changed), the open story it belongs to,
and to whom (no one chosen: the Table). Only the Session's storyguide
shows, while the Session is Under way.

Where it goes: the Table this copy acts at (host_table.here): the host's
own Chronicle, or the host through a Remote seat's connection. Either way
the host gives Reads on the Handout shown, or one it makes of the record
or picture (shows.py); `opened` draws it, live, for whoever opens the
Show.

Pattern: the core Form (a FieldsDialog builder), its apply a Command for
the Table to carry out (Remote Proxy), as the Message composer's does."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

from .. import (
    at_table,
    chronicle,
    handout_access,
    handout_layout,
    handouts,
    host_table,
    picture_files,
    print_handouts,
    references,
    revealing,
    scene_aura,
    show_copy,
    shows,
    story_lines,
    table_rules,
    viewing,
    virtual_tabletop,
)
from ..at_table import Table
from ..commands import (
    Choice,
    Choose,
    Command,
    Confirm,
    Form,
    Picked,
    PickerKind,
    Refuse,
    notes,
)
from ..form_spec import DialogField, ListEditor
from ..markup import escape
from ..models import Handout, HandoutPicture, Saga, Session
from . import reveal
from . import secrets as secret_titles

HELP_ID = "chronicle-shows"
TITLE = "Show"

#: Each kind of record that may be shown, as the form names it.
_KIND_NAMES = {
    kind: cls.__name__
    for cls, kind in references.KINDS.items()
    if cls in shows.SHOWABLE
}
_RECORD, _PICTURE, _HANDOUT = "record", "picture", "handout"
#: What a written Handout with no title is called, and its Show's title.
UNTITLED = "(untitled)"


def _record_key(ref: references.Ref) -> str:
    return f"{_RECORD}:{ref.kind}:{ref.id}"


def _picture_key(picture: chronicle.ShowPicture) -> str:
    return f"{_PICTURE}:{handouts.picture_ref(HandoutPicture(*picture))}"


def _handout_key(handout: Handout) -> str:
    return f"{_HANDOUT}:{handout.id}"


#: What a Show may start on: a record, a picture, or a written Handout.
Showable = references.Ref | chronicle.ShowPicture | Handout


#: The key of the "Also reveal" tick.
ALSO_REVEAL = "also_reveal"
#: The key of the Secrets to show: a list of (place, mark), each a Secret
#: not yet revealed (shows.secret_mark).
SECRETS = "secrets"
SECRETS_TITLE = "Secrets to show"
#: A tick's key in the Secrets chooser, before the Secret's place.
_TICK = "tick_"

Tick = tuple[int, str]


def _sendable(saga: Saga, what: str, who: str) -> tuple[Any, list[int]]:
    """The record `what` names and the places of its Secrets not yet
    revealed that `who` may send (none for another storyguide's record)."""
    record, _picture, _name = _chosen(saga, what)
    found = references.find(saga, record.kind, record.id) if record else None
    if found is None or not shows.sends_secrets(saga, found, who):
        return found, []
    return found, shows.unrevealed(found)


def secrets_chooser(
    saga: Saga, who: str, current: Any, values: dict[str, Any]
) -> Form | Refuse:
    """The chosen record's Secrets not yet revealed, ticked on a list:
    those ticked go with the Show. Each is kept by its place and a mark
    of its words, so a list changed since is refused, not misread."""
    record, rows = _sendable(saga, str(values.get("what") or ""), who)
    if not rows:
        return Refuse(SECRETS_TITLE, "No Secret of it is yours to show.")
    ticked = {row for row, _mark in current or []}

    def fields() -> list[DialogField]:
        return [
            DialogField(
                f"{_TICK}{row}",
                secret_titles.title_of(record.secrets[row]),
                "check",
                row in ticked,
            )
            for row in rows
        ]

    def picked(chosen: dict[str, Any]) -> Picked:
        return Picked(
            [
                (row, shows.secret_mark(record.secrets[row]))
                for row in rows
                if chosen.get(f"{_TICK}{row}") is True
            ]
        )

    return Form(SECRETS_TITLE, fields, picked, save_label="Done", help_id=HELP_ID)


def _secret_fields(saga: Saga, who: str) -> list[DialogField]:
    """The Secrets to show, offered while a record with Secrets `who` may
    send is chosen, then Also reveal, while any record is."""

    def ticked(chosen: Any) -> str:
        count = len(chosen or [])
        if not count:
            return "None: it shows only those revealed"
        return f"{count} ticked" if count > 1 else "1 ticked"

    return [
        DialogField(
            SECRETS,
            SECRETS_TITLE,
            "picker",
            [],
            show_if=lambda values: bool(
                _sendable(saga, str(values.get("what") or ""), who)[1]
            ),
            display=ticked,
            choose=lambda current, values: secrets_chooser(saga, who, current, values),
            choose_with_values=True,
            hint="Its Secrets not yet revealed: those you tick are shown with it, "
            "as they read now, to those it is shown to.",
        ),
        DialogField(
            ALSO_REVEAL,
            "Also reveal",
            "check",
            False,
            show_if=lambda values: str(values.get("what") or "").startswith(_RECORD),
            hint="The players learn of the record, and the ticked Secrets are revealed "
            "this season, each in the Diary, as Reveal does. Unticked: no change.",
        ),
    ]


def _ticks(value: Any) -> tuple[Tick, ...]:
    """The Secrets to show, from the picker's value."""
    return tuple((int(row), str(mark)) for row, mark in value or [])


def _also_reveal(saga: Saga, ref: references.Ref, rows: tuple[int, ...]) -> None:
    """Reveal's own steps: the record known, with its Diary line, and its
    Secrets at `rows` revealed this season, each with its line."""
    record = references.find(saga, ref.kind, ref.id)
    if record is None:
        return
    if viewing.can_be_unknown(record):
        reveal.set_known(saga, record, True)
    for row in rows:
        revealing.set_revealed(saga, record, record.secrets[row], True)


def _key_of(preset: Showable | None, options: list[tuple[str, str]]) -> str:
    if preset is None:
        return ""
    if isinstance(preset, references.Ref):
        return _record_key(preset)
    if isinstance(preset, Handout):
        return _handout_key(preset)
    key = _picture_key(preset)
    if len(preset) == 2:
        return next((value for _, value in options if value.startswith(f"{key}:")), key)
    return key


def what_options(saga: Saga) -> list[tuple[str, str]]:
    """What may be shown: each record by name and kind, then each of the
    storyguide's written Handouts, then each picture already in the saga:
    on the host's computer, those whose file it has; at a Remote seat,
    which holds no files, each the saga names."""
    records = [
        (f"{r.name} ({_KIND_NAMES[r.kind]})", _record_key(r))
        for r in shows.records(saga)
    ]
    written = [
        (f"Handout: {h.title or UNTITLED}", _handout_key(h))
        for h in saga.handouts
        if not (h.owner or h.source)
    ]
    pictures = [
        (f"Picture: {name}", _picture_key(picture))
        for picture, name in shows.pictures(saga, on_disk=at_table.seat() is None)
    ]
    return records + written + pictures


def story_options(saga: Saga) -> list[tuple[str, str]]:
    """The open stories a Show may belong to."""
    return [("(none)", "")] + [(s.name, s.id) for s in story_lines.open_stories(saga)]


def _chosen(
    saga: Saga, key: str
) -> tuple[references.Ref | None, chronicle.ShowPicture | None, str]:
    """The record or picture `key` names, and its name ("" for none)."""
    kind, _, rest = key.partition(":")
    if kind == _RECORD:
        list_kind, _, record_id = rest.partition(":")
        record = references.find(saga, list_kind, record_id)
        if record is not None:
            return references.Ref(list_kind, record_id, record.name), None, record.name
    if kind == _PICTURE and (held := handouts.picture_from(rest)) is not None:
        file = (held.folder, held.name)
        picture = (*file, held.holder_id) if held.holder_id else file
        return None, picture, handouts.picture_name(saga, held)
    written = _handout_of(saga, key)
    if written is not None:
        return None, None, written.title or UNTITLED
    return None, None, ""


def _missing_pictures(saga: Saga, handout_id: str) -> str:
    """The warning a Show of written Handout `handout_id` gives when some
    of its pictures will be blank boxes for its readers (not on this
    computer, or too large), naming them; "" when none will. A Remote
    seat holds no picture files, so only the host's computer checks."""
    found = handouts.find(saga, handout_id) if handout_id else None
    if found is None or at_table.seat() is not None:
        return ""
    named = [
        f"{number} ({escape(handouts.picture_name(saga, found.pictures[number - 1]))})"
        for number in shows.missing_pictures(saga, handout_id)
    ]
    if not named:
        return ""
    if len(named) == 1:
        which = f"Picture {named[0]} isn't on this computer or is"
    else:
        which = f"Pictures {', '.join(named)} aren't on this computer or are"
    return (
        f"Shown, but {which} too large to show: its readers see a blank box in "
        "its place."
    )


def _handout_of(saga: Saga, key: str) -> Handout | None:
    """The written Handout `key` names, if it does."""
    kind, _, handout_id = key.partition(":")
    return handouts.find(saga, handout_id) if kind == _HANDOUT else None


def show_form(
    saga: Saga,
    session: Session,
    who: str,
    table: Table,
    preset: Showable | None = None,
    to: tuple[str, ...] = (),
) -> Form:
    """A Show by `who` at `session`, handed to `table`; `preset` is what it
    starts on (the record whose page it was opened on, or an entry of
    another list, such as a picture), `to` the Players it starts with (any
    not at the Session left off; none: the Table)."""
    storyguide = table_rules.storyguide_of(session, saga)
    people = [p for p in chronicle.at_session(saga, session) if p != storyguide]
    first_to = [p for p in dict.fromkeys(to) if p in people]

    def person(each: Any) -> str:
        return chronicle.name_at(saga, session, str(each))

    def choose_person(_current: Any = None) -> Choose:
        return Choose(
            "Show to",
            lambda: [Choice(escape(person(p)), p) for p in people],
            Picked,
            empty="No Player is at the Session.",
            kind=PickerKind.RECORD,
            picker="show_to",
        )

    def named(values: dict[str, Any]) -> dict[str, Any]:
        """Something else chosen: its name, and no Secret ticked."""
        return {"title": _chosen(saga, str(values.get("what") or ""))[2], SECRETS: []}

    def fields() -> list[DialogField]:
        options = what_options(saga)
        first = _key_of(preset, options)
        return [
            DialogField(
                "what",
                "Show",
                "select",
                first,
                options=[("(choose)", ""), *options],
                fills=named,
                hint="Those it is shown to read it as it is whenever they open "
                "it: a record as they may read it, a written Handout or a "
                "picture as it is now.",
            ),
            DialogField(
                "title",
                "Title",
                "text",
                _chosen(saga, first)[2],
                hint="What the Show is called on its card.",
            ),
            DialogField(
                "story",
                "Story",
                "select",
                "",
                options=story_options(saga),
                hint="The open story it belongs to, if any.",
            ),
            DialogField(
                "to",
                "To",
                "picker",
                list(first_to),
                display=lambda chosen: (
                    ", ".join(person(p) for p in chosen or [])
                    or "The Table: everyone at the Session"
                ),
                items=ListEditor(person, choose_person, "Show to"),
                hint="No one chosen: the Table. The storyguide sees every Show.",
            ),
            *_secret_fields(saga, who),
        ]

    def call(values: dict[str, Any]) -> chronicle.ShowCall:
        what = str(values.get("what") or "")
        record, picture, _name = _chosen(saga, what)
        written = _handout_of(saga, what)
        return chronicle.ShowCall(
            str(values.get("title") or "").strip(),
            record=record,
            picture=picture,
            to=tuple(str(t) for t in values.get("to") or []),
            story_id=str(values.get("story") or ""),
            secrets=_ticks(values.get(SECRETS)) if record is not None else (),
            reveal=record is not None and values.get(ALSO_REVEAL) is True,
            handout=written.id if written is not None else "",
        )

    def validate(values: dict[str, Any]) -> str | None:
        return shows.why_not_ask(saga, session, call(values), who)

    def apply(values: dict[str, Any]) -> list[str]:
        asked = call(values)
        missing = _missing_pictures(saga, asked.handout)
        refused = table.show(asked)
        if refused:
            return notes(refused)
        if asked.reveal and asked.record is not None:
            _also_reveal(saga, asked.record, tuple(row for row, _ in asked.secrets))
        return notes(missing) if missing else []

    return Form(
        TITLE, fields, apply, validate=validate, save_label="Show", help_id=HELP_ID
    )


def copy_form(shown: shows.Shown) -> Form:
    """A Show's Handout to read: a record's sheet as its reader may read it
    now; for a picture, its name (the desktop draws the picture itself); for a
    written Handout, its Reading (laid out only through the tag parser),
    which the desktop draws in place of the fields, its text under its
    Stationery's name (handouts.copy_markup) kept as the field's words.
    A copy whose pictures are still coming isn't printed until they come."""
    reading = None
    if shown.picture_name:
        words = f"A picture: {escape(shown.title)}. Open it on the desktop to see it."
    elif shown.written:
        words = handouts.copy_markup(shown.stationery, shown.text, len(shown.pictures))
        # A reader's copy: a picture that can't be drawn says only that.
        reading = handout_layout.reading(
            shown.title, shown.stationery, shown.text, shown.pictures
        )
        if shown.coming:
            missing = tuple(handout_layout.WAITING for _ in shown.pictures)
            reading = replace(reading, missing=missing)
    else:
        words = escape(shown.text)
    return Form(
        f"Shown: {escape(shown.title)}",
        lambda: [DialogField("_shown", "", "info", words)],
        lambda _values: None,
        save_label="Close",
        help_id=HELP_ID,
        reading=reading,
        printed=None if shown.coming else lambda: print_handouts.document(shown),
    )


def live_record(saga: Saga, entry: chronicle.Entry, who: str) -> references.Ref | None:
    """The record Show `entry` copied, when `who` may read it now (its
    "Open the live record"); None for a picture, a record gone, or one
    they may not read."""
    ref = entry.body.get("ref")
    if not isinstance(ref, list) or len(ref) != 3:
        return None
    found = references.Ref(*(str(part) for part in ref))
    record = references.target(saga, found)
    if record is None:
        return None
    viewer = chronicle.viewer_of(saga, who)
    return references.ref(record) if viewing.readable(viewer, record, saga) else None


def shown_entries(
    saga: Saga, session: Session, who: str, book: chronicle.HasEntries
) -> list[chronicle.Entry]:
    """The Shows of `book` that `who` reads and may open (may_open),
    newest first: those withdrawn only for the Session's storyguide."""
    reader = chronicle.Reader(book, who, session, saga)
    gone = (
        set()
        if who == table_rules.storyguide_of(session, saga)
        else shows.withdrawn(book)
    )
    return [
        e
        for e in reversed(reader.entries())
        if e.kind == chronicle.SHOW and e.number not in gone and may_open(saga, e, who)
    ]


#: What a list of Shows says when none of this Session's is out.
STILL_OUT_NONE = "No Show of this Session is still out."


def _titled(entry: chronicle.Entry, gone: set[int]) -> str:
    """A Show as a list names it: its title, and whether it was withdrawn."""
    title = str(entry.body.get("title", ""))
    return f"{title} (withdrawn)" if entry.number in gone else title


#: What an older Show (one that made a frozen copy) says when opened.
OLD_SHOW = (
    "This Show is from before Shows opened live Handouts: only its title is kept."
)
#: Why a picture Handout doesn't open: its picture couldn't be fetched.
NO_PICTURE = "This Handout's picture can't be read."
#: What a record Handout says once its record is gone from the saga.
RECORD_GONE = "What this Handout showed is no longer in the saga."

#: Where a Handout's pictures come from: (folder, file name) to its bytes.
ReadPicture = Callable[[str, str], bytes | None]
#: Whether a picture not yet read is on its way: (folder, file name).
PictureComing = Callable[[str, str], bool]


def _secrets_shown(saga: Saga, handout: Handout, viewer: viewing.Viewer) -> str:
    """The Secrets each Show of `handout` gave `viewer`, as they read when
    shown, under the day each was shown; for a storyguide, every Show's,
    under whom it was shown to."""
    player = viewer.player.id if viewer.player is not None else ""
    names = {p.id: p.name for p in saga.players}
    parts = []
    for given in handout.shows:
        if viewer.is_storyguide:
            whom = ", ".join(names.get(p, "") for p in given.to) or "no one"
        elif player in given.to:
            whom = "you"
        else:
            continue
        if not given.secrets:
            continue
        parts.append(f"## Shown to {whom} on {chronicle.shown_day(given.time)}")
        parts += [f"### {s.title}\n\n{s.text}" for s in given.secrets]
    return "\n\n".join(parts)


def _never(_folder: str, _name: str) -> bool:
    """No picture is on its way: this computer's own folders."""
    return False


def read_now(
    read_picture: ReadPicture, coming: PictureComing, folder: str, name: str
) -> tuple[bytes | None, bool]:
    """A picture's bytes as they are now, and whether it is still on its
    way: one that came between the two asks is read again, not taken for
    one the host hasn't."""
    found = read_picture(folder, name)
    if found is not None or coming is _never:
        return found, False
    if coming(folder, name):
        return None, True
    found = read_picture(folder, name)
    return found, found is None and coming(folder, name)


def handout_shown(
    saga: Saga,
    handout: Handout,
    who: str,
    read_picture: ReadPicture,
    coming: PictureComing = _never,
) -> shows.Shown:
    """Handout `handout` as `who` reads it now: a picture Handout's
    picture; a record Handout's record as `who` may read it (the table's
    Player view for a storyguide), though the troupe doesn't know it, with
    the Secrets shown to them beneath; a written Handout as it stands.
    `coming` says which pictures not yet read are on their way."""
    picture = shows.picture_of(handout)
    if picture is not None:
        found, on_its_way = read_now(read_picture, coming, *picture)
        return shows.Shown(
            handout.title, picture=found, picture_name=picture[1], coming=on_its_way
        )
    if handout.source:
        viewer = chronicle.viewer_of(saga, who)
        record = shows.record_of(saga, handout)
        if record is None:
            return shows.Shown(handout.title, RECORD_GONE)
        # A storyguide reads it as the players may (the table's Player
        # view), never whole: it is what was shown.
        drawn = viewing.TABLE_VIEWER if viewer.is_storyguide else viewer
        try:
            with shows.known_while(record):
                text = show_copy.player_copy(saga, record, viewer=drawn)
        except KeyError, IndexError:
            return shows.Shown(handout.title, RECORD_GONE)
        given = _secrets_shown(saga, handout, viewer)
        return shows.Shown(handout.title, f"{text}\n\n{given}" if given else text)
    read = [read_now(read_picture, coming, p.folder, p.name) for p in handout.pictures]
    return shows.Shown(
        handout.title,
        handout.text,
        stationery=handout.stationery,
        pictures=tuple(found for found, _on_its_way in read),
        coming=any(on_its_way for _found, on_its_way in read),
    )


def opened(
    saga: Saga,
    entry: chronicle.Entry,
    who: str,
    read_picture: ReadPicture,
    coming: PictureComing = _never,
) -> shows.Shown | str:
    """Show `entry`'s Handout as `who` reads it now, or why it doesn't open:
    an older Show's frozen copy is no longer read, and a Handout gone, or
    one `who` no longer reads (a withdrawn Show's), isn't there."""
    if not shows.is_live(entry):
        return OLD_SHOW
    handout = _readable_handout(saga, entry, who)
    if handout is None:
        return shows.GONE_NOTE
    return readable_shown(saga, handout, who, read_picture, coming)


def _readable_handout(saga: Saga, entry: chronicle.Entry, who: str) -> Handout | None:
    """Live Show `entry`'s Handout, when `who` reads it now."""
    handout = handouts.find(saga, str(entry.body["handout"]))
    viewer = chronicle.viewer_of(saga, who)
    if handout is None or not handout_access.may_read(viewer, handout):
        return None
    return handout


def may_open(saga: Saga, entry: chronicle.Entry, who: str) -> bool:
    """Whether `who` opens Show `entry`: a live Show whose Handout they
    read now (not one who joined the table after it, nor after its
    withdrawal)."""
    return shows.is_live(entry) and _readable_handout(saga, entry, who) is not None


def readable_shown(
    saga: Saga,
    handout: Handout,
    who: str,
    read_picture: ReadPicture,
    coming: PictureComing = _never,
) -> shows.Shown | str:
    """`handout_shown`, or why it can't be read: a picture Handout whose
    picture couldn't be fetched (one still on its way opens, and is drawn
    once it comes)."""
    shown = handout_shown(saga, handout, who, read_picture, coming)
    if (
        shows.picture_of(handout) is not None
        and shown.picture is None
        and not shown.coming
    ):
        return NO_PICTURE
    return shown


def picture_reader() -> ReadPicture:
    """Where this copy reads a Handout's pictures: as a Remote seat holds
    the host's (None while one is on its way: never waited for), else from
    this computer's folders."""
    seat = at_table.seat()
    if seat is None:
        return picture_files.local_picture
    return seat.picture


def picture_coming() -> PictureComing:
    """Which of a Handout's pictures are on their way from the host, at a
    Remote seat; none elsewhere."""
    seat = at_table.seat()
    return _never if seat is None else seat.picture_coming


def open_one(saga: Saga, entry: chronicle.Entry, who: str) -> Command:
    """Open Show `entry`'s Handout, as `who` reads it now."""
    found = opened(saga, entry, who, picture_reader(), picture_coming())
    if isinstance(found, str):
        return Refuse(TITLE, escape(found))
    return copy_form(found)


def shows_held(
    saga: Saga, session: Session, who: str
) -> tuple[Table, list[chronicle.Entry]]:
    """The Table this copy acts at, and the Shows of `session` that `who`
    reads in the Chronicle it holds: none when it holds another Session's
    (a Remote seat holds only the one its host is feeding it)."""
    table = host_table.here(saga, session, who)
    book = table.held()
    if book is None or (
        isinstance(book, chronicle.SeatChronicle) and book.session_id != session.id
    ):
        return table, []
    return table, shown_entries(saga, session, who, book)


def open_show(saga: Saga, session: Session) -> Command:
    """Open a Show of `session`: choose one of those whoever uses this copy
    reads, then read its Handout."""
    who = chronicle.here()
    table, found = shows_held(saga, session, who)
    book = table.held()
    gone = shows.withdrawn(book) if book is not None else set()
    return Choose(
        "Open a Show",
        lambda: [Choice(escape(_titled(e, gone)), e.number) for e in found],
        lambda number: open_one(
            saga, next(e for e in found if e.number == number), who
        ),
        empty=STILL_OUT_NONE,
        kind=PickerKind.RECORD,
        picker="open_show",
    )


WITHDRAW_TITLE = "Withdraw a Show"


def withdraw_one(table: Table, entry: chronicle.Entry) -> Confirm:
    """Withdraw Show `entry`, after asking, at the Table this copy acts at."""
    title = escape(str(entry.body.get("title", "")))

    def apply() -> list[str]:
        refused = table.withdraw(entry.number)
        return notes(refused) if refused else []

    return Confirm(
        f"Withdraw {title}? Its card says it was withdrawn, and those it gave "
        "Reads lose them, unless another Show still reaches them.",
        apply,
        yes_label="Withdraw",
        title=WITHDRAW_TITLE,
    )


def still_out(
    saga: Saga, session: Session, who: str, book: chronicle.HasEntries | None
) -> list[chronicle.Entry]:
    """The Shows of `book` that `who` reads, not withdrawn, newest first."""
    if book is None:
        return []
    gone = shows.withdrawn(book)
    return [e for e in shown_entries(saga, session, who, book) if e.number not in gone]


def withdraw_from(saga: Saga, session: Session, who: str, table: Table) -> Choose:
    """Withdraw a Show of `session` still out: choose it, then confirm."""
    found = still_out(saga, session, who, table.held())
    return Choose(
        WITHDRAW_TITLE,
        lambda: [Choice(escape(str(e.body.get("title", ""))), e.number) for e in found],
        lambda number: withdraw_one(
            table, next(e for e in found if e.number == number)
        ),
        empty=STILL_OUT_NONE,
        kind=PickerKind.RECORD,
        picker="withdraw_show",
    )


def why_not_withdraw_here(saga: Saga, session: Session) -> str | None:
    """Why whoever uses this copy can't Withdraw a Show at `session` now."""
    return table_rules.why_not_lead(saga, session, chronicle.here(), "withdraws a Show")


def withdraw_here(saga: Saga, session: Session) -> Command:
    """Withdraw a Show, by whoever uses this copy, at the Table it acts at."""
    problem = why_not_withdraw_here(saga, session)
    if problem:
        return Refuse(WITHDRAW_TITLE, problem)
    who = chronicle.here()
    return withdraw_from(saga, session, who, host_table.here(saga, session, who))


def default_to(saga: Saga, session: Session) -> tuple[str, ...]:
    """Whom a Show starts on while a Scene plays: the players of the
    characters present there, tonight (none: the Table). It never limits
    whom it may go to."""
    present = scene_aura.present_ids(session, scene_aura.held(saga, session))
    if not present:
        return ()
    storyguide = table_rules.storyguide_of(session, saga)
    players = (table_rules.player_of(session, cid) for cid in sorted(present))
    return tuple(dict.fromkeys(p for p in players if p and p != storyguide))


def why_not_here(saga: Saga, session: Session) -> str | None:
    """Why whoever uses this copy can't Show at `session` now, or None."""
    return table_rules.why_not_lead(saga, session, chronicle.here(), shows.ACT)


def show_here(
    saga: Saga,
    session: Session,
    preset: Showable | None = None,
    to: tuple[str, ...] = (),
) -> Form | Refuse:
    """A Show by whoever uses this copy, at the Table it acts at, starting
    on `preset` and the Players `to` when a caller gives them (a Scene's
    list of things to show); else, while a Scene plays, the players of
    those present (default_to)."""
    problem = why_not_here(saga, session)
    if problem:
        return Refuse(TITLE, problem)
    who = chronicle.here()
    table = host_table.here(saga, session, who)
    return show_form(saga, session, who, table, preset, to or default_to(saga, session))


def show_record(saga: Saga, record: Any) -> Form | Refuse:
    """Show, opened on `record`'s page: at the Session Under way."""
    session = chronicle.under_way(saga)
    if session is None:
        return Refuse(TITLE, "No Session is under way.")
    return show_here(saga, session, references.ref(record))


def why_not_handout(saga: Saga, row: int | None) -> str | None:
    """Why whoever uses this copy can't Show the written Handout at `row`
    of the Handouts list (as narrowed now), or None."""
    listed = handouts.shown(saga)
    if row is None or not 0 <= row < len(listed):
        return "Choose a Handout first."
    if listed[row].owner or listed[row].source:
        return "Only the storyguide's own written Handouts are shown this way."
    session = chronicle.under_way(saga)
    if session is None:
        return "No Session is under way."
    return why_not_here(saga, session)


def offers_handout(saga: Saga, row: int | None) -> bool:
    """Whether Show is offered on the Handouts list's row `row`: the
    Virtual Tabletop (Preview) on, and nothing in the way
    (why_not_handout). The one rule More and the list's button ask."""
    return virtual_tabletop.on() and why_not_handout(saga, row) is None


def show_handout(saga: Saga, row: int | None) -> Form | Refuse:
    """Show, from the Handouts list (Saga content): the written Handout at
    `row`, at the Session Under way."""
    problem = why_not_handout(saga, row)
    session = chronicle.under_way(saga)
    if problem or row is None or session is None:
        return Refuse(TITLE, escape(problem or "No Session is under way."))
    return show_here(saga, session, handouts.shown(saga)[row])
