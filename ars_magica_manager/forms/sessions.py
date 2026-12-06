"""The Sessions list's forms, independent of how they are drawn: Add,
Edit and Delete a Session (sessions.py).

A Session is entered in two steps. The first asks when it is (a real day,
a game season and year), whether it has been played, who storyguides it
and, unless the saga is Solo, whether each Player is coming or Away. The
second asks who played whom: one "Played by" choice per character, so a
character has one person at most that evening while a Player may play
several. It comes prefilled from who usually plays whom: a character is
given to its Player when exactly one of its Players is coming, and left
for the storyguide to choose when two or more are (a shared character,
or one everyone in the troupe plays). In a Solo saga the second step is
Who You Play Tonight instead: a tick for each character the storyguide
plays, saved as castings with the Session's storyguide as player.

Pattern: the core Form, chained (the first step's apply returns the
second), with Add, Edit and Delete as one commands.SectionOps."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .. import (
    after_session,
    at_table,
    cast_sheet,
    chronicle,
    evening,
    host_table,
    hosting,
    recap,
    scene_aura,
    scene_play,
    story_aftermath,
    table_rules,
    viewing,
    virtual_tabletop,
    what_changed,
)
from .. import players as pl
from .. import sessions as ss
from ..commands import (
    Act,
    Answer,
    Confirm,
    Form,
    Go,
    Refuse,
    SectionOps,
    Then,
    confirm_delete,
    notes,
)
from ..form_spec import DialogField
from ..markup import escape
from ..models import AccountLine, Casting, Character, Player, Saga, Session
from ..references import Ref
from ..seasons import defaults

#: The keys of a Player's attendance choice and a character's "Played by"
#: choice, before the Player's or character's id.
ATTEND = "attend_"
PLAYED_BY = "played_by_"
#: The key of a Solo Session's tick for a character the storyguide plays.
PLAYS = "plays_"
#: The title of a Solo Session's second step.
SOLO_CAST = "Who You Play Tonight"

COMING, AWAY = "coming", "away"
ATTENDANCE = [("Coming", COMING), ("Away", AWAY)]

SESSIONS_HELP = "tab-content-sessions"


def title(existing: Session | None) -> str:
    if existing is None:
        return "Add a Session"
    return f"Edit the Session of {escape(ss.when(existing))}"


def storyguide_options(saga: Saga) -> list[tuple[str, str]]:
    """Any Player may storyguide an evening; blank is the saga's own."""
    own = saga.storyguide or "the saga's storyguide"
    return [(f"(the saga's own: {escape(own)})", "")] + [
        (escape(p.name), p.id) for p in saga.players
    ]


def first_fields(saga: Saga, existing: Session | None) -> list[DialogField]:
    """When the Session is, whether it was played, who storyguides it and,
    unless Solo, who is coming."""
    fields = [
        DialogField(
            "real_date",
            "Date",
            "text",
            existing.real_date if existing else "",
            placeholder="2026-11-14",
            hint="The real day you meet, year-month-day; blank if not set yet.",
        ),
        _played_field(saga, existing),
        DialogField(
            "season",
            "Game season",
            "select",
            existing.season if existing else "",
            options=ss.season_choices(),
        ),
        DialogField(
            "year",
            "Game year",
            "optint",
            existing.year if existing else None,
            hint="The game date it is set in, if any; it may span seasons.",
        ),
        DialogField(
            "storyguide_id",
            "Storyguide",
            "select",
            existing.storyguide_id if existing else "",
            options=storyguide_options(saga),
        ),
    ]
    if not ss.is_solo(saga) and not (existing is not None and existing.solo):
        fields.extend(_attendance_fields(saga, existing))
    fields.append(
        DialogField("notes", "Notes", "area", existing.notes if existing else "")
    )
    return fields


def why_played_is_set(saga: Saga, session: Session | None) -> str | None:
    """Why Played can't be changed by hand on `session`, or None when it
    can: once a Session has been begun, End Session owns it. A Session
    with a Chronicle that reads unplayed (End Session's save lost, or an
    older save restored) can still be ticked, since nothing else can mark
    it Played."""
    if session is None:
        return None
    if session.under_way:
        return "This Session is under way: End Session marks it Played."
    if session.played and chronicle.has_chronicle(saga, session):
        return "This Session has a Chronicle: End Session marked it Played."
    return None


def _played_field(saga: Saga, existing: Session | None) -> DialogField:
    played = existing.played if existing else False
    why = why_played_is_set(saga, existing)
    if why:
        return DialogField(
            "played", "Played", "info", "Yes" if played else "No", hint=why
        )
    return DialogField(
        "played",
        "Played",
        "check",
        played,
        hint="Tick once the evening has been played.",
    )


def _asks_first(saga: Saga, existing: Session | None, values: dict[str, Any]) -> bool:
    """Whether ticking Played asks first: with the Virtual Tabletop preview
    on, a Session never begun, newly marked Played by hand, has no
    Chronicle."""
    if existing is None:
        return virtual_tabletop.on() and bool(values.get("played"))
    return (
        virtual_tabletop.on()
        and bool(values.get("played"))
        and not existing.played
        and not chronicle.has_chronicle(saga, existing)
    )


def _attendance_fields(saga: Saga, existing: Session | None) -> list[DialogField]:
    def now(player: Player) -> str:
        if existing is not None and player.id in existing.away:
            return AWAY
        return COMING

    return [
        DialogField(
            f"{ATTEND}{p.id}",
            escape(p.name),
            "select",
            now(p),
            options=ATTENDANCE,
        )
        for p in ss.table_players(saga)
    ]


def first_problem(values: dict[str, Any]) -> str | None:
    return ss.date_problem(values.get("real_date") or "")


def _coming(saga: Saga, values: dict[str, Any], solo: bool) -> list[str]:
    if solo:
        return []
    return [
        p.id
        for p in ss.table_players(saga)
        if values.get(f"{ATTEND}{p.id}", COMING) == COMING
    ]


# -- who played whom --


def cast_candidates(saga: Saga, coming: list[str]) -> list[Character]:
    """The characters the second step offers: those a coming Player plays
    first, then the rest of the troupe's characters and those with a
    Steward, in the saga's order."""
    troupe = {c.id for c in pl.troupe_characters(saga)}
    offered = [
        c
        for c in saga.characters
        if c.id in troupe or c.background.steward_id or c.background.everyone_plays
    ]
    present = [p for p in saga.players if p.id in coming]

    def theirs(character: Character) -> bool:
        return any(pl.plays(character.background, p) for p in present)

    return [c for c in offered if theirs(c)] + [c for c in offered if not theirs(c)]


def prefilled(saga: Saga, character: Character, coming: list[str]) -> str:
    """Who plays `character` this evening before anyone chooses: its one
    coming Player, or "" when none or several of its Players are coming."""
    players = [
        p for p in saga.players if p.id in coming and pl.plays(character.background, p)
    ]
    return players[0].id if len(players) == 1 else ""


def cast_fields(
    saga: Saga, existing: Session | None, coming: list[str]
) -> list[DialogField]:
    """One "Played by" choice per character: one of the Players coming, or
    no one."""
    people = [p for p in saga.players if p.id in coming]
    options = [("(not played)", "")] + [(escape(p.name), p.id) for p in people]
    cast = {c.character_id: c.player_id for c in existing.castings} if existing else {}
    return [
        DialogField(
            f"{PLAYED_BY}{c.id}",
            escape(c.name),
            "select",
            cast[c.id]
            if c.id in cast and cast[c.id] in {p.id for p in people}
            else prefilled(saga, c, coming),
            options=options,
        )
        for c in cast_candidates(saga, coming)
    ]


def _castings(saga: Saga, values: dict[str, Any]) -> list[Casting]:
    found = []
    for character in saga.characters:
        who = values.get(f"{PLAYED_BY}{character.id}") or ""
        if who:
            found.append(Casting(player_id=who, character_id=character.id))
    return found


# -- who the storyguide plays tonight (Solo) --


def solo_cast_fields(saga: Saga, existing: Session | None) -> list[DialogField]:
    """A tick for each of the saga's characters: playing solo, the
    storyguide may play any of them tonight."""
    cast = {c.character_id for c in existing.castings} if existing else set()
    return [
        DialogField(f"{PLAYS}{c.id}", escape(c.name), "check", c.id in cast)
        for c in saga.characters
    ]


def _solo_castings(
    saga: Saga, session: Session, ticks: dict[str, Any]
) -> list[Casting]:
    """The characters ticked, each played by the Session's storyguide."""
    storyguide = table_rules.storyguide_of(session, saga)
    return [
        Casting(player_id=storyguide, character_id=c.id)
        for c in saga.characters
        if ticks.get(f"{PLAYS}{c.id}")
    ]


def _asks_cast(saga: Saga, solo: bool) -> bool:
    """Whether the first step's Save goes on to a second (Next): always
    with Players (unless no one comes, decided on Next), and in Solo when
    the saga has a character for the storyguide to play."""
    return not solo or bool(saga.characters)


def session_form(saga: Saga, existing: Session | None) -> Form:
    """Add (None) or Edit a Session: the first step, whose Next goes on to
    who played whom when a Player is coming, or in Solo to who the
    storyguide plays tonight (with no one coming, or no one to play, it
    saves straight away). With the Virtual Tabletop preview on, ticking
    Played on a Session never begun asks first."""

    solo = existing.solo if existing is not None else ss.is_solo(saga)

    def save_or_cast(values: dict[str, Any]) -> Form | list[str]:
        coming = _coming(saga, values, solo)
        if solo and _asks_cast(saga, solo):
            return Form(
                SOLO_CAST,
                lambda: solo_cast_fields(saga, existing),
                lambda ticks: _store(
                    saga,
                    existing,
                    values,
                    coming,
                    solo,
                    lambda session: _solo_castings(saga, session, ticks),
                ),
                help_id=SESSIONS_HELP,
            )
        if solo or not (coming and cast_candidates(saga, coming)):
            return _store(saga, existing, values, coming, solo, lambda _session: [])
        return Form(
            "Who Played Whom",
            lambda: cast_fields(saga, existing, coming),
            lambda cast: _store(
                saga,
                existing,
                values,
                coming,
                solo,
                lambda _session: _castings(saga, cast),
            ),
            help_id=SESSIONS_HELP,
        )

    def apply(values: dict[str, Any]) -> Confirm | Form | list[str]:
        if not _asks_first(saga, existing, values):
            return save_or_cast(values)
        which = (
            f"the Session of {escape(ss.when(existing))}"
            if existing is not None
            else "this Session"
        )
        return Confirm(
            f"Mark {which} played without a Chronicle? It was "
            "never begun, so nothing rolled at the table is kept with it.",
            lambda: save_or_cast(values),
            yes_label="Mark Played",
            title="Played",
        )

    return Form(
        title(existing),
        lambda: first_fields(saga, existing),
        apply,
        validate=first_problem,
        save_label="Next" if _asks_cast(saga, solo) else "Save",
        help_id=SESSIONS_HELP,
    )


def _store(
    saga: Saga,
    existing: Session | None,
    values: dict[str, Any],
    coming: list[str],
    solo: bool,
    castings: Callable[[Session], list[Casting]],
) -> list[str]:
    """Save the Session from the first step's `values`; `castings` reads
    the second step's answers (none, Who Played Whom or Who You Play
    Tonight) once the Session knows its storyguide."""
    session = existing or Session(id=ss.new_id(), solo=solo)
    was_played = existing is not None and existing.played
    session.real_date = (values.get("real_date") or "").strip()
    if why_played_is_set(saga, existing) is None:
        session.played = bool(values.get("played"))
    session.season = values.get("season") or ""
    session.year = values.get("year")
    session.storyguide_id = values.get("storyguide_id") or ""
    session.notes = values.get("notes") or ""
    if not solo:
        session.coming = coming
        session.away = [p.id for p in ss.table_players(saga) if p.id not in coming]
    session.castings = castings(session)
    ss.keep_names(saga, session)
    if existing is None:
        saga.sessions.append(session)
    _keep_copies(saga, session)
    if session.played and not was_played:
        return _unclosed(saga, session)
    return []


def _unclosed(saga: Saga, session: Session) -> list[str]:
    """A reminder of the Session's chapters whose aftermath is not yet
    asked (Close the Chapter, on Needs You)."""
    names = [
        entry.name or "(unnamed)"
        for _covenant, entry in story_aftermath.open_chapters(saga)
        if entry.session_id == session.id
    ]
    if not names:
        return []
    return notes(
        escape(
            "Chapters played this evening are not closed yet: "
            + ", ".join(names)
            + ". Close each from Needs You, to give the cast their Adventure."
        )
    )


#: How many played Sessions keep a copy of the player characters.
KEPT_COPIES = 2


def _keep_copies(saga: Saga, session: Session) -> None:
    """A Session newly marked Played keeps the player characters as they
    stand (what_changed.keep); unticked, it drops its copy. Only the latest
    KEPT_COPIES played Sessions keep theirs."""
    if not session.played:
        session.kept = {}
        session.played_season, session.played_year = "", None
    elif not session.kept:
        session.played_season = saga.current_season
        session.played_year = saga.current_year
        played = [c for c in saga.characters if defaults.is_player_character(c)]
        session.kept = what_changed.keep_all(saga, played)
    keeping = {s.id for s in ss.played(saga)[:KEPT_COPIES]}
    for other in saga.sessions:
        if other.id not in keeping:
            other.kept = {}


def since_last_session(saga: Saga, character: Character) -> Form:
    """What changed in `character` since the last played Session that kept
    a copy of them, shown to read (Close only)."""
    found = next((s for s in ss.played(saga) if character.id in s.kept), None)
    if found is None:
        words = (
            "No played Session has a copy of them yet: one is kept when a "
            "Session is marked Played."
        )
    else:
        words = (
            f"Since the Session of {ss.when(found)}: "
            f"{what_changed.text(saga, found.kept[character.id], character)}"
        )
    return Form(
        f"What Changed: {escape(character.name)}",
        lambda: [DialogField("_changed", "", "info", escape(words))],
        lambda _values: None,
        save_label="Close",
        help_id=SESSIONS_HELP,
    )


def delete_session(saga: Saga, session: Session) -> Confirm:
    return confirm_delete(
        saga,
        session,
        ss.delete,
        f"Delete the Session of {escape(ss.when(session))}?",
    )


#: How a link names a Session's page (references.Ref's kind).
SESSION_REF = "sessions"


def open_page(session: Session) -> Act:
    """Open `session`'s own page (a commands.Go the desktop follows)."""
    return Act(lambda: Go(Ref(SESSION_REF, session.id, ss.title(session))))


def session_ops(saga: Saga) -> SectionOps:
    """Add, Edit and Delete for the Sessions, in the order the list shows
    them (planned soonest first, then played newest first)."""
    return SectionOps(
        add=lambda: session_form(saga, None),
        edit=lambda index: session_form(saga, ss.in_order(saga)[index]),
        remove=lambda index: delete_session(saga, ss.in_order(saga)[index]),
        rows=lambda: [ss.when(s) for s in ss.in_order(saga)],
    )


# -- Begin and End Session (the Virtual Tabletop preview) --

CHRONICLE_HELP = "chronicle"


def begin_session(saga: Saga, session: Session) -> Confirm | Refuse:
    """Begin `session`: Under way, with its Chronicle open."""
    problem = chronicle.why_not_begin(saga, session, chronicle.here())
    if problem:
        return Refuse("Begin Session", escape(problem))

    def apply() -> None:
        chronicle.begin(saga, session, by=chronicle.here())

    table, host_now = _who_is_at_table(saga, session)
    return Confirm(
        f"Begin the Session of {escape(ss.when(session))}? Its Chronicle opens, "
        f"and everyone at it sees what is rolled.{table}",
        apply,
        yes_label="Begin",
        title="Begin Session",
        others=host_now,
    )


#: Begin Session's word while the saga isn't hosted and a Player coming has
#: a Remote seat: their seat can't connect until it is.
NOT_HOSTED_NOTE = (
    "The saga isn't hosted, so no Remote seat can connect. Host now hosts it "
    "for Remote seats, as Host for Players does. Begin anyway, and they join "
    "once it is hosted."
)
#: The same, while this copy hosts another saga, which one copy can't
#: do beside this one.
OTHER_HOSTED_NOTE = (
    "The saga isn't hosted (another saga is hosted), so no Remote seat can "
    "connect. Stop Hosting that one first to host this one."
)


def _who_is_at_table(saga: Saga, session: Session) -> tuple[str, tuple[Answer, ...]]:
    """Begin Session's list of each Player coming and how they are at the
    table (table_rules.at_the_table), with Host now while the saga isn't
    hosted and one of them has a Remote seat: a warning, never a refusal.
    Nothing for a solo saga, or with no one coming."""
    if session.solo or ss.is_solo(saga) or not table_rules.here_tonight(saga, session):
        return "", ()
    # start-up: the Remote seats desk loads the keychain and crypto libraries.
    from .remote_seats import SeatsDesk

    desk = SeatsDesk(saga)
    rows = table_rules.at_the_table(saga, session, desk.seated(), desk.connected())
    lines = "\n".join(f"{escape(name)}: {how}" for name, how in rows)
    text = f"\n\nAt the table:\n{lines}"
    has_seat = any(how != table_rules.AtTable.NO_SEAT for _name, how in rows)
    if desk.hosting_remotely() or not has_seat:
        return text, ()
    if hosting.HOST.running:
        return f"{text}\n\n{OTHER_HOSTED_NOTE}", ()
    return f"{text}\n\n{NOT_HOSTED_NOTE}", (Answer("Host now", desk.host_form),)


def end_session(saga: Saga, session: Session) -> Confirm | Refuse:
    """End `session`: Played, its Chronicle closed and kept to read. As
    with ticking Played, the player characters are kept as they stand."""
    problem = chronicle.why_not_end(session, chronicle.here(), saga)
    if problem:
        return Refuse("End Session", escape(problem))

    def apply() -> Then | list[str]:
        was_played = session.played
        # The Scene playing ends with it (scene_play.py).
        scene_play.end_session(saga, session, by=chronicle.here())
        if was_played:
            return []
        _keep_copies(saga, session)
        # Kept first, then each Chapter played and each of the cast offered.
        following = after_session.first_offer(saga, session)
        return Then(following) if following is not None else []

    return Confirm(
        f"End the Session of {escape(ss.when(session))}? It is marked Played, "
        "and its Chronicle is closed: still read from its row, never added to.",
        apply,
        yes_label="End",
        title="End Session",
    )


def has_chronicle_here(saga: Saga, session: Session) -> bool:
    """Whether `session` has a Chronicle this copy can read: at a Remote
    seat, which keeps no Chronicle files, one under way or played and its
    account kept (only a Session begun and ended keeps one); elsewhere,
    one on file."""
    if at_table.seat() is not None:
        return session.under_way or session.account_kept
    return chronicle.has_chronicle(saga, session)


def read_chronicle(saga: Saga, session: Session) -> Form | Refuse:
    """`session`'s Chronicle, as whoever is looking may see it, to read: at
    a seat, asked of the host (at_table.Table.played), or why it can't be."""
    title = f"Chronicle: {escape(ss.when(session))}"
    who = chronicle.here()
    table = host_table.here(saga, session, who)
    if not session.under_way:
        book = table.played(session)
    else:
        book = table.held()
        if isinstance(book, chronicle.SeatChronicle) and book.session_id != session.id:
            book = chronicle.SeatChronicle()  # still the last Session's, at a seat
    if book is None:
        return Refuse(title, "The Chronicle can't be read just now.")
    if isinstance(book, str):
        return Refuse(title, escape(book))
    words = chronicle.text(chronicle.Reader(book, who, session, saga).entries(), book)
    return Form(
        title,
        lambda: [DialogField("_chronicle", "", "info", words)],
        lambda _values: None,
        save_label="Close",
        help_id=CHRONICLE_HELP,
    )


# -- Starring the evening's lines into Previously On's "Last time" --

#: The account is the host's, and its picking the storyguide's.
STAR_LINE = "star_line"
STAR_NOT_HERE = (
    "Only the storyguide, at the host's computer, stars the evening's lines."
)
STAR_GONE = "That line has changed since the page was drawn: try again."


def may_star() -> bool:
    """Whether whoever uses this copy may star the evening's lines."""
    return viewing.offers(STAR_LINE)


def star_line(session: Session, line: AccountLine) -> Act | Refuse:
    """Star `line` of `session`'s account into "Last time", or unstar it
    out if it is in (evening.star), as it stands when this runs."""
    if not may_star():
        return Refuse(recap.LAST_TIME, escape(STAR_NOT_HERE))
    # The line itself, not one with the same words from a page drawn
    # before the saga was read again: starring that would keep nothing.
    if not any(x is line for x in session.account):
        return Refuse(recap.LAST_TIME, escape(STAR_GONE))
    return Act(
        lambda: evening.star(line, not evening.in_last_time(line)),
        title=recap.LAST_TIME,
    )


def cast_glance(saga: Saga, session: Session) -> Form:
    """The cast at a glance for a Session (cast_sheet.py), to read."""
    cast = cast_sheet.session_cast(saga, session.id)
    return Form(
        f"The Cast: {escape(ss.when(session))}",
        lambda: [
            DialogField(
                "_cast", "", "info", cast_sheet.text(saga, cast, scene_aura.aura_now)
            )
        ],
        lambda _values: None,
        save_label="Close",
        help_id="cast-glance",
    )


def previously_on(saga: Saga) -> Form:
    """Previously On (recap.py), to read aloud: as the Player view for
    anyone but a storyguide."""
    players = not viewing.current().is_storyguide
    return Form(
        recap.TITLE,
        lambda: [DialogField("_recap", "", "info", recap.text(saga, players))],
        lambda _values: None,
        save_label="Close",
        help_id="previously-on",
    )
