"""The evening's account: what a played Session's Chronicle tells, kept on
the Session (ADR 0020). End Session folds the Chronicle into a line for
each Scene set, Roll request, roll, Confidence spend, outcome note and
Show, in order, each under the Scene it fell in and keeping who may read
it. A Struck roll and its Strike, a Show withdrawn, and every Message and
Whisper leave no line; the Chronicle's file keeps them all.

Pattern: a plain function folds the entries; each entry kind says its own
line (Kind.account, a Strategy held in the kind registry), so a new kind
needs no new branch here.
"""

from __future__ import annotations

from dataclasses import replace

from . import chronicle
from .models import AccountLine, Saga, Session
from .models.common import is_one_of
from .models.saga import AUDIENCE_KINDS


def account_of(book: chronicle.HasEntries) -> list[AccountLine]:
    """The account `book` tells: each entry's line by its kind, under the
    Scene playing when it was written ("" outside one), and how many
    Scenes had been set by then."""
    struck = chronicle.voided(book)
    scene, play = "", 0
    found: list[AccountLine] = []
    for entry in book.entries:
        spec = chronicle.kind_of(entry)
        if spec is None:
            continue
        if entry.kind == chronicle.SCENE_SET:
            scene, play = str(entry.body["title"]), play + 1
        if spec.strikable and entry.number in struck:
            continue
        text = spec.account(entry, book)
        if text is not None:
            to = entry.audience.to
            found.append(
                AccountLine(
                    entry.kind,
                    text,
                    to if is_one_of(to, AUDIENCE_KINDS) else chronicle.STORYGUIDE,
                    list(entry.audience.players),
                    scene,
                    play=play,
                )
            )
        if entry.kind == chronicle.SCENE_ENDED:
            scene = ""
    return found


def keep(session: Session, book: chronicle.HasEntries) -> None:
    """Write `book`'s account onto `session` (End Session, or a Session
    played before accounts were kept)."""
    session.account = account_of(book)
    session.account_kept = True


def fold_older(saga: Saga) -> None:
    """Each Session played before accounts were kept gets one, folded once
    from its Chronicle's file as the host opens the saga (the next save
    keeps it). One whose Chronicle can't be read is tried again next time."""
    for session in saga.sessions:
        if session.account_kept or not session.played or session.under_way:
            continue
        if not chronicle.has_chronicle(saga, session):
            continue
        try:
            book = chronicle.read(saga, session)
        except OSError, ValueError:
            continue
        keep(session, book)


def reads(line: AccountLine, who: str, session: Session, saga: Saga | None) -> bool:
    """Whether `who` (a Player's id, or chronicle.person's) may read `line`:
    its entry's Audience, as chronicle.sees decides for the entry itself."""
    if line.audience == chronicle.TABLE:
        return True
    if who == chronicle.storyguide_of(session, saga):
        return True
    return line.audience == chronicle.CHOSEN and who in line.players


def for_reader(saga: Saga, session: Session, who: str) -> list[AccountLine]:
    """`session`'s account as `who` may read it (Protection Proxy): a
    Blind line for the Session's storyguide alone, a Private one for its
    Players and the storyguide."""
    return [line for line in session.account if reads(line, who, session, saga)]


# -- Last time (Previously On) --

#: The kinds Previously On's "Last time" takes unasked: Scenes set,
#: outcome notes and Shows.
LAST_TIME_KINDS: frozenset[str] = frozenset(
    {chronicle.SCENE_SET, chronicle.OUTCOME, chronicle.SHOW}
)
#: A line's pick (AccountLine.pick): its storyguide starred it into "Last
#: time", or unstarred it out; "" leaves it as it goes unasked.
ADDED, DROPPED = "added", "dropped"


def last_time_unasked(line: AccountLine) -> bool:
    """Whether "Last time" takes `line` with no star: one of
    LAST_TIME_KINDS at the Table (the Player view)."""
    return line.kind in LAST_TIME_KINDS and line.audience == chronicle.TABLE


def in_last_time(line: AccountLine) -> bool:
    """Whether `line` is in "Last time": added, or taken unasked and not
    dropped."""
    if line.pick:
        return line.pick == ADDED
    return last_time_unasked(line)


def star(line: AccountLine, on: bool) -> None:
    """Star `line` into "Last time" (`on`) or unstar it out, keeping a pick
    only where it differs from what goes unasked."""
    line.pick = "" if on == last_time_unasked(line) else (ADDED if on else DROPPED)


def last_time(saga: Saga, session: Session, who: str) -> list[AccountLine]:
    """`session`'s lines in "Last time", as `who` may read them."""
    return [x for x in for_reader(saga, session, who) if in_last_time(x)]


def as_sent(saga: Saga, session: Session, who: str) -> list[AccountLine]:
    """`session`'s account as it leaves the host for `who` (their seat,
    their export): the lines they may read, naming no other Player's id."""
    return [
        replace(line, players=[p for p in line.players if p == who])
        for line in for_reader(saga, session, who)
    ]
