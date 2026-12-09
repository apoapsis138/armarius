"""Show (the glossary's): while a Session is Under way, its storyguide
shows a record with a page, a picture already in the saga, or one of the
storyguide's written Handouts (handouts.py) to the Table or chosen
Players. Each is told by a "show" entry in the Chronicle, whose card opens
the Handout.

A Show gives Reads (handout_access, ADR 0038) on a storyguide's Handout to
each Player it reaches who hadn't them: the written Handout shown, or one
it makes of a record or picture, kept by its `source` ("kind:id", or
"picture:folder:name"), so a record shown again to the same Players adds
to the same Handout. The Handout keeps each Show still out (`shows`): whom
it reached, whom it gave Reads, and the Secrets it gave with a record, as
they read then. A reader reads it live: a record through their own Player
view (forms/show.py), a picture or written Handout as it is now. Nothing
is copied; an older Show's frozen copy is no longer read, and its entry
reads by its title alone (one not marked "live").

Withdraw takes back the Reads its Show gave, from each Player no other
Show of that Handout still reaches; a Share since (Edits) stands. Hide
from the Players on a record may take back the Reads on the Handout made
of it (take_back_made_of).

Pattern: Protection Proxy (handout_access's grants stand in front of the
Handout), replacing ADR 0020's Memento-like frozen copy."""

from __future__ import annotations

import contextlib
import copy
import hashlib
import secrets
from collections.abc import Callable, Collection, Generator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import (
    chronicle,
    handouts,
    picture_files,
    record_links,
    references,
    story_lines,
    table_rules,
    viewing,
)
from .models import (
    PAGE,
    Character,
    Covenant,
    Familiar,
    GivenSecret,
    Handout,
    HandoutPicture,
    HandoutShow,
    Laboratory,
    Player,
    Saga,
    Secret,
    Session,
)

#: The most a shown picture may be: a map's most (picture_files.KINDS).
PICTURE_CAP = picture_files.KINDS[picture_files.MAPS].cap
#: The records that may be shown: those with a printed sheet to draw
#: (print_records.LAYOUTS).
SHOWABLE: tuple[type, ...] = (Character, Covenant, Laboratory, Familiar)
#: What a Show gives a Player: handout_access.READS (that module imports
#: handouts, which comes back here through at_table).
READS = "reads"
#: How a picture Handout's source begins.
PICTURE_SOURCE = "picture"

#: Why a Show of nothing showable, or of nothing there, is refused.
CHOOSE = "Choose a record or picture to show."
#: Why a Show's story is refused: none open by that id.
NOT_OPEN = "That story isn't open."
NOT_A_SECRET = (
    "Tick only the record's Secrets not yet revealed; if they have just "
    "changed, tick them again."
)
NOT_YOURS = "Only the record's own storyguide sends its Secrets."
#: Why a Show's Handout isn't opened: gone, or no longer the reader's.
GONE_NOTE = "That Handout is no longer there."
#: What only the Session's storyguide does (table_rules.why_not_lead).
ACT = "shows something"


def secret_mark(secret: Secret) -> str:
    """A short mark of a Secret's words, sent with its place when it is
    ticked, so a list changed since is refused rather than another Secret
    sent in its place."""
    words = f"{secret.title}\n{secret.text}".encode()
    return hashlib.sha256(words).hexdigest()[:12]


@dataclass(frozen=True)
class Shown:
    """A Show's Handout as its reader opens it: its title, and a record's
    text (Markdown), a picture's bytes and file name, or a written
    Handout's text (its markup, for handout_markup.blocks), Stationery and
    pictures (None for one that couldn't be fetched)."""

    title: str
    text: str = ""
    picture: bytes | None = None
    picture_name: str = ""
    #: A written Handout's Stationery ("": it isn't one).
    stationery: str = ""
    pictures: tuple[bytes | None, ...] = ()
    #: Whether a picture it lacks is still on its way from a Remote seat's
    #: host: the copy is opened again once it comes.
    coming: bool = False

    @property
    def written(self) -> bool:
        """Whether this is a written Handout."""
        return bool(self.stationery)


# -- what may be shown --


def records(saga: Saga) -> list[references.Ref]:
    """The records that may be shown, by name."""
    found = [
        references.Ref(kind, record.id, record.name)
        for cls, kind in references.KINDS.items()
        if cls in SHOWABLE
        for record in getattr(saga, kind)
        if record.name
    ]
    return sorted(found, key=lambda r: r.name)


def _picture_path(folder: str, name: str) -> Path | None:
    found = picture_files.kind(folder)
    if found is None or not picture_files.safe_name(name):
        return None
    path = found.directory() / name
    return path if path.is_file() else None


def pictures(
    saga: Saga, *, on_disk: bool = True
) -> list[tuple[chronicle.ShowPicture, str]]:
    """The saga pictures that may be shown, once per map or portrait holder,
    or once per file for other pictures. Seats leave the disk check to the host."""
    by_file: dict[tuple[str, str], list[tuple[chronicle.ShowPicture, str]]] = {}
    for picture, name in handouts.picture_holders(saga):
        file = (picture.folder, picture.name)
        by_file.setdefault(file, []).append(((*file, picture.holder_id), name))
    return [
        option
        for file in record_links.pictures(saga)
        if not on_disk or _picture_path(*file) is not None
        for option in by_file.get(file, [(file, file[1])])
    ]


def has_picture(saga: Saga, picture: chronicle.ShowPicture) -> bool:
    """Whether this saga names the picture, with the chosen holder if supplied."""
    if len(picture) == 2:
        return picture in record_links.pictures(saga)
    chosen = HandoutPicture(*picture)
    return any(held == chosen for held, _ in handouts.picture_holders(saga))


def _handout(saga: Saga, handout_id: str) -> Handout | None:
    """The saga's Handout `handout_id`, if it has it. The same lookup as
    handouts.find, kept here because importing handouts from this module
    is a cycle (handouts -> scenes -> ... -> at_table -> shows)."""
    return next((h for h in saga.handouts if h.id == handout_id), None)


def missing_pictures(saga: Saga, handout_id: str) -> list[int]:
    """The places (1 for the first) of Handout `handout_id`'s pictures its
    readers would see as blank boxes: not on this computer, or too large
    to show."""
    handout = _handout(saga, handout_id)
    if handout is None:
        return []
    return [
        number
        for number, picture in enumerate(handout.pictures, 1)
        if (found := _picture_path(picture.folder, picture.name)) is None
        or found.stat().st_size > PICTURE_CAP
    ]


def unrevealed(record: Any) -> list[int]:
    """The places of `record`'s Secrets not yet revealed, which may go
    with its Show (none for a record that keeps no Secrets)."""
    found = getattr(record, "secrets", None)
    if not isinstance(found, list):
        return []
    return [row for row, secret in enumerate(found) if not secret.revealed]


def sends_secrets(saga: Saga, record: Any, who: str) -> bool:
    """Whether `who` may send `record`'s Secrets with a Show: they read it
    whole, as its storyguide (viewing.holds), never another storyguide's."""
    return viewing.holds(chronicle.viewer_of(saga, who), record, saga)


def _why_not_secrets(
    saga: Saga, record: Any, ticked: tuple[tuple[int, str], ...], who: str
) -> str | None:
    """Why the Secrets `ticked` may not go with `record`'s Show, or None:
    each must be one of its Secrets not yet revealed, its words as when it
    was ticked, and the record `who`'s to send."""
    if record is None:
        return NOT_A_SECRET
    if not sends_secrets(saga, record, who):
        return NOT_YOURS
    open_rows = set(unrevealed(record))
    for row, mark in ticked:
        if row not in open_rows or secret_mark(record.secrets[row]) != mark:
            return NOT_A_SECRET
    return None


@contextlib.contextmanager
def known_while(record: Any) -> Generator[None]:
    """While the block runs, `record` reads as known to the players, so a
    record Handout is drawn for its readers though the troupe doesn't know
    it; then as before."""
    if not viewing.can_be_unknown(record) or record.known:
        yield
        return
    record.known = True
    try:
        yield
    finally:
        record.known = False


def why_not_show(
    saga: Saga, session: Session, call: chronicle.ShowCall, who: str
) -> str | None:
    """Why `who` may not make Show `call` at `session`, or None: as
    `why_not_ask`, and a picture's file must be on this computer (the
    host's)."""
    problem = why_not_ask(saga, session, call, who)
    if (
        problem is None
        and call.record is None
        and not call.handout
        and (call.picture is None or _picture_path(*call.picture[:2]) is None)
    ):
        return CHOOSE
    return problem


def why_not_ask(
    saga: Saga, session: Session, call: chronicle.ShowCall, who: str
) -> str | None:
    """Why `who` may not ask for Show `call` at `session`, or None (a
    Remote seat's form asks this of its copy of the saga): only the
    Session's storyguide while it is Under way (table_rules), of a record
    that may be shown, a picture already in the saga or one of the
    storyguide's written Handouts, to Players at the Session (none: the
    Table)."""
    problem = table_rules.why_not_lead(saga, session, who, ACT)
    if problem:
        return problem
    if not call.title.strip():
        return "Give the Show a title."
    words = chronicle.typed_problem(chronicle.SHOW, {"title": call.title})
    if words:
        return words
    record = references.target(saga, call.record) if call.record else None
    if call.handout:
        if call.record is not None or call.picture is not None:
            return CHOOSE
        handout = _handout(saga, call.handout)
        if handout is None or handout.owner or handout.source:
            return CHOOSE
    elif call.record is not None:
        if not isinstance(record, SHOWABLE):
            return CHOOSE
    elif call.picture is None or not has_picture(saga, call.picture):
        return CHOOSE
    if call.secrets:
        problem = _why_not_secrets(saga, record, call.secrets, who)
        if problem:
            return problem
    if any(t not in reached_at(saga, session) for t in call.to):
        return "Show only to Players at the Session."
    if call.story_id and story_lines.open_story(saga, call.story_id) is None:
        return NOT_OPEN
    return None


def reached_at(saga: Saga, session: Session) -> list[str]:
    """The Players a Show to the Table reaches: those at the Session, its
    storyguide aside."""
    storyguide = table_rules.storyguide_of(session, saga)
    return [p for p in chronicle.at_session(saga, session) if p != storyguide]


# -- showing --


def source_of(call: chronicle.ShowCall) -> str:
    """What a Show of a record or picture makes its Handout of, as the
    Handout's `source` keeps it ("" for a written Handout's Show)."""
    if call.handout:
        return ""
    if call.record is not None:
        return references.key(call.record)
    # A ShowCall names a Handout, a record or a picture (why_not_ask).
    assert call.picture is not None
    return f"{PICTURE_SOURCE}:{call.picture[0]}:{call.picture[1]}"


def picture_of(handout: Handout) -> tuple[str, str] | None:
    """The picture a picture Handout is of, as (folder, file name)."""
    kind, _, rest = handout.source.partition(":")
    folder, _, name = rest.partition(":")
    return (folder, name) if kind == PICTURE_SOURCE and folder and name else None


def record_of(saga: Saga, handout: Handout) -> Any:
    """The record a record Handout is of, if the saga still has it."""
    kind, _, record_id = handout.source.partition(":")
    if not handout.source or kind == PICTURE_SOURCE:
        return None
    return references.target(saga, references.Ref(kind, record_id, ""))


def _made_from(saga: Saga, source: str, holder_id: str | None = None) -> Handout | None:
    """The storyguide's Handout a Show made of `source`, if one was."""
    return next(
        (
            h
            for h in saga.handouts
            if not h.owner
            and h.source == source
            and (
                holder_id is None
                or (h.pictures[0].holder_id if h.pictures else "") == holder_id
            )
        ),
        None,
    )


def _handout_for(saga: Saga, call: chronicle.ShowCall) -> Handout:
    """The storyguide's Handout `call` gives Reads on: the written one it
    shows, the one an earlier Show made of the same record or picture, or
    a new one, titled as the Show."""
    if call.handout:
        found = _handout(saga, call.handout)
        assert found is not None  # why_not_ask
        return found
    source = source_of(call)
    picture = (
        HandoutPicture(*call.picture)
        if call.picture is not None and call.record is None
        else None
    )
    found = _made_from(saga, source, picture.holder_id if picture else None)
    if found is None and picture is not None and picture.holder_id:
        holders = [
            p
            for p, _ in handouts.picture_holders(saga)
            if (p.folder, p.name) == (picture.folder, picture.name)
        ]
        if holders == [picture]:
            found = _made_from(saga, source, "")
            if found is not None:
                found.pictures = [picture]
    if found is not None:
        return found
    made = Handout(
        id=f"handout-{secrets.token_hex(4)}", title=call.title.strip(), source=source
    )
    if picture is not None:
        made.text = "[picture 1]"
        made.pictures = [picture]
    else:
        made.stationery = PAGE
    saga.handouts.append(made)
    return made


def show(
    book: chronicle.Chronicle,
    saga: Saga,
    session: Session,
    call: chronicle.ShowCall,
    *,
    by: str,
    save: Callable[[Saga], object],
) -> chronicle.Entry:
    """Make Show `call`: Reads given on its Handout to each Player it
    reaches who hadn't them, the Show kept on the Handout, the saga saved
    by `save`, then its entry, seen by the Players shown (and the
    storyguide) or the Table."""
    problem = why_not_show(saga, session, call, by)
    if problem:
        raise ValueError(problem)
    with _undone_unless_told(saga, save):
        return _shown(book, saga, session, call, by=by, save=save)


@contextlib.contextmanager
def _undone_unless_told(saga: Saga, save: Callable[[Saga], object]) -> Generator[None]:
    """The saga's Handouts as they were, saved again, if the block raises
    (its entry not written): no Reads are left that no Show or withdrawal
    tells of."""
    before = copy.deepcopy(saga.handouts)
    try:
        yield
    except BaseException:
        saga.handouts[:] = before
        save(saga)
        raise


def _shown(
    book: chronicle.Chronicle,
    saga: Saga,
    session: Session,
    call: chronicle.ShowCall,
    *,
    by: str,
    save: Callable[[Saga], object],
) -> chronicle.Entry:
    handout = _handout_for(saga, call)
    to = list(dict.fromkeys(call.to))
    reached = to or reached_at(saga, session)
    granted = [p for p in reached if p not in handout.grants]
    for player in granted:
        handout.grants[player] = READS
    record: Any = references.target(saga, call.record) if call.record else None
    show_id = secrets.token_hex(8)
    handout.shows.append(
        HandoutShow(
            show_id,
            chronicle.clock(),
            to=reached,
            granted=granted,
            secrets=[
                GivenSecret(record.secrets[row].title, record.secrets[row].text)
                for row, _ in call.secrets
            ],
        )
    )
    save(saga)
    story = story_lines.open_story(saga, call.story_id)
    ref = [call.record.kind, call.record.id, record.name] if call.record else []
    body: dict[str, Any] = {
        "show": show_id,
        "title": call.title.strip(),
        # The record shown, for "Open the live record".
        "ref": ref,
        # The Handout it gave Reads on (whom it gave them is kept on the
        # Handout's Show), opened live.
        "handout": handout.id,
        "live": True,
        "to": to,
        "to_names": [chronicle.name_at(saga, session, t) for t in to],
        "story": story.name if story is not None else "",
        "story_id": story.id if story is not None else "",
    }
    audience = chronicle.chosen(*to) if to else chronicle.table()
    return book.add(chronicle.SHOW, by, audience, body)


def is_live(entry: chronicle.Entry) -> bool:
    """Whether Show `entry` gave Reads on a Handout, so it opens; an older
    Show's frozen copy is no longer read."""
    return entry.body.get("live") is True and isinstance(entry.body.get("handout"), str)


# -- withdrawing --


def withdrawn(book: chronicle.HasEntries) -> set[int]:
    """The Shows of `book` withdrawn, by their entries' numbers; a
    withdrawal that names no number (a damaged line) is passed over."""
    found = set()
    for entry in book.entries:
        number = entry.body.get("withdraws")
        if entry.kind == chronicle.WITHDRAWN and type(number) is int:
            found.add(number)
    return found


def take_back(handout: Handout, show_id: str) -> None:
    """Take Show `show_id` off `handout`, and the Reads it gave: from each
    Player no other Show of it still reaches (whose Show then counts as
    the giver); a Player since given Edits keeps them."""
    gone = next((s for s in handout.shows if s.show == show_id), None)
    if gone is None:
        return
    handout.shows.remove(gone)
    for player in gone.granted:
        still = next((s for s in handout.shows if player in s.to), None)
        if still is not None:
            still.granted.append(player)
        elif handout.grants.get(player) == READS:
            del handout.grants[player]


# -- hiding the record shown --


def made_of(saga: Saga, record: Any) -> Handout | None:
    """The storyguide's Handout Shows made of `record`, if one was."""
    found = references.ref(record)
    return _made_from(saga, references.key(found)) if found is not None else None


def holders(saga: Saga, record: Any) -> list[Player]:
    """The Players who read the Handout made of `record`, in the saga's
    order."""
    handout = made_of(saga, record)
    held = handout.grants if handout is not None else {}
    return [p for p in saga.players if held.get(p.id) == READS]


def take_back_made_of(saga: Saga, record: Any, players: Collection[str]) -> None:
    """Take the Reads of `players` on the Handout made of `record` back,
    whichever Show or Share gave them. Its Shows stay on it, with the
    Secrets they gave, giving those Players nothing now; Edits stand."""
    handout = made_of(saga, record)
    if handout is None:
        return
    for show in handout.shows:
        show.granted = [p for p in show.granted if p not in players]
    for player in players:
        if handout.grants.get(player) == READS:
            del handout.grants[player]


def withdraw(
    book: chronicle.Chronicle,
    saga: Saga,
    session: Session,
    number: int,
    *,
    by: str,
    save: Callable[[Saga], object],
) -> chronicle.Entry:
    """Withdraw Show `number`: the Reads it gave taken back (take_back),
    the saga saved by `save`, then an entry, seen by whoever saw the Show,
    that marks it withdrawn. Only the Session's storyguide, while it is
    Under way (table_rules)."""
    problem = table_rules.why_not_lead(saga, session, by, "withdraws a Show")
    if problem:
        raise ValueError(problem)
    shown = chronicle.entry_at(book, number)
    if shown is None or shown.kind != chronicle.SHOW:
        raise ValueError("There is no such Show.")
    already = "That Show is already withdrawn."
    if number in withdrawn(book):
        raise ValueError(already)
    handout = _handout(saga, str(shown.body.get("handout", "")))
    with _undone_unless_told(saga, save):
        if handout is not None and is_live(shown):
            take_back(handout, str(shown.body.get("show", "")))
            save(saga)
        body = {"withdraws": number, "title": str(shown.body.get("title", ""))}
        # Asked again once caught up under the file's lock: another copy (the
        # host's window, its listener for a seat) may have withdrawn it since.
        return book.add(
            chronicle.WITHDRAWN,
            by,
            shown.audience,
            body,
            guard=lambda: already if number in withdrawn(book) else None,
        )
