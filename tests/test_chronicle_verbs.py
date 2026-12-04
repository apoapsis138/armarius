"""Begin Session, End Session and the Chronicle on the Sessions list:
offered only with the Virtual Tabletop (Preview) on, and only to the
Session's storyguide (forms/sessions.py, through the More registry of
ADR 0006, so the terminal and the desktop do the same)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fake_table import FakeTable

from ars_magica_manager import at_table, chronicle, commands, viewing, virtual_tabletop
from ars_magica_manager import sessions as ss
from ars_magica_manager.actions import NodeKind
from ars_magica_manager.forms import menu as menu_forms
from ars_magica_manager.forms import more
from ars_magica_manager.forms import page as page_forms
from ars_magica_manager.models import Player, Saga, Session
from ars_magica_manager.sections import (
    SESSION_EVENING_SECTION,
    SESSION_INFO_SECTION,
    SESSIONS_SECTION,
)

VERBS = ("begin_session", "close_session", "read_chronicle")


def _saga() -> Saga:
    saga = Saga(id="fengheld", name="Fengheld")
    saga.players = [Player("ana", "Ana")]
    saga.sessions = [Session("s1", real_date="2026-11-20"), Session("s2")]
    return saga


def _page(saga: Saga, row: int | None = 0) -> page_forms.Page:
    return page_forms.Page(
        saga,
        NodeKind.SAGA,
        section=SESSIONS_SECTION,
        rows=page_forms.row_in(SESSIONS_SECTION, row),
    )


def _offered(saga: Saga, row: int | None = 0) -> set[str]:
    page = _page(saga, row)
    return {
        item.action
        for item in more.MORE_MENU
        if item.action in VERBS
        and more.MORE_SECTIONS.get(item.action) == SESSIONS_SECTION
        and more.available(item.action, page)
    }


def _run(saga: Saga, action: str, row: int = 0) -> object:
    return menu_forms._COMMANDS[action](_page(saga, row))


def _words(step: object) -> str:
    """What a read-only Form shows."""
    assert isinstance(step, commands.Form)
    return str(step.fields()[0].value)


@pytest.fixture
def preview() -> None:
    virtual_tabletop.set_on(True)


def test_nothing_of_the_chronicle_is_offered_with_the_preview_off() -> None:
    saga = _saga()

    assert _offered(saga) == set()


@pytest.mark.usefixtures("preview")
def test_a_planned_session_offers_begin() -> None:
    saga = _saga()

    assert _offered(saga) == {"begin_session"}
    assert _offered(saga, None) == set()


@pytest.mark.usefixtures("preview")
def test_begin_session_puts_it_under_way_and_offers_end_and_the_chronicle() -> None:
    saga = _saga()

    step = _run(saga, "begin_session")
    assert isinstance(step, commands.Confirm)
    step.apply()

    session = ss.in_order(saga)[0]
    assert session.under_way
    assert _offered(saga) == {"close_session", "read_chronicle"}
    assert _offered(saga, 1) == set()  # one Session under way at a time


@pytest.mark.usefixtures("preview")
def test_another_players_session_is_not_theirs_to_begin() -> None:
    saga = _saga()
    ss.in_order(saga)[0].storyguide_id = "ana"

    assert _offered(saga) == set()


@pytest.mark.usefixtures("preview")
def test_end_session_marks_it_played_and_its_chronicle_stays_readable() -> None:
    saga = _saga()
    _begin = _run(saga, "begin_session")
    assert isinstance(_begin, commands.Confirm)
    _begin.apply()

    step = _run(saga, "close_session")
    assert isinstance(step, commands.Confirm)
    step.apply()

    session = next(s for s in saga.sessions if s.id == "s1")
    assert session.played and not session.under_way
    row = ss.in_order(saga).index(session)
    assert _offered(saga, row) == {"read_chronicle"}
    words = _words(_run(saga, "read_chronicle", row))
    assert "Session begun." in words and "Session ended." in words


@pytest.mark.usefixtures("preview")
def test_a_session_never_begun_has_no_chronicle_to_read() -> None:
    saga = _saga()

    assert "read_chronicle" not in _offered(saga)


@pytest.mark.usefixtures("preview")
def test_the_chronicle_shows_only_what_its_reader_may_see() -> None:
    """The host's own view goes through the audience filter: an entry seen
    by Ana alone is not shown to the host when Ana's storyguide is another."""
    saga = _saga()
    session = ss.in_order(saga)[0]
    book = chronicle.begin(saga, session, by=chronicle.storyguide_of(session))
    book.add(
        chronicle.OUTCOME,
        "ana",
        chronicle.chosen("ana"),
        {"request": 1, "text": "MARKER"},
    )
    session.storyguide_id = "ana"

    assert "MARKER" not in _words(_run(saga, "read_chronicle"))


def _played_elsewhere(saga: Saga) -> tuple[Session, chronicle.SeatChronicle]:
    """s1 played on the host, its account kept, and what a seat is sent of
    its Chronicle; this copy keeps no file of it, as a seat keeps none."""
    session = ss.in_order(saga)[0]
    book = chronicle.begin(saga, session, by=chronicle.storyguide_of(session))
    chronicle.message(book, saga, session, "MARKER", by=viewing.HOST)
    chronicle.end(saga, session, by=viewing.HOST)
    session.account_kept = True
    sent = chronicle.SeatChronicle()
    for entry in book.entries:
        sent.take(session.id, entry)
    chronicle.path_of(saga, session).unlink()
    chronicle.forget_open()
    return session, sent


@pytest.fixture
def at_seat() -> Iterator[None]:
    """This copy is Ana's Remote seat."""
    yield
    at_table.use_seat(None)
    viewing.use(viewing.STORYGUIDE_VIEWER)


def _seat(saga: Saga, table: FakeTable) -> None:
    viewing.use(viewing.viewer_for(saga.players[0]), saga)
    at_table.use_seat(table)


@pytest.mark.usefixtures("preview", "at_seat")
def test_at_a_seat_a_played_sessions_chronicle_is_asked_of_the_host() -> None:
    """Use case 11: a seat holds no Chronicle files; the Sessions list
    offers a played Session's Chronicle and reads it through the Table."""
    saga = _saga()
    session, sent = _played_elsewhere(saga)
    table = FakeTable(played=sent)
    _seat(saga, table)
    row = ss.in_order(saga).index(session)

    assert "read_chronicle" in _offered(saga, row)
    assert "MARKER" in _words(_run(saga, "read_chronicle", row))
    assert table.read_played == [session.id]


@pytest.mark.usefixtures("preview", "at_seat")
def test_at_a_seat_the_hosts_refusal_is_said() -> None:
    saga = _saga()
    session = _played_elsewhere(saga)[0]
    _seat(saga, FakeTable(refuse="The host can't be reached just now."))
    row = ss.in_order(saga).index(session)

    step = _run(saga, "read_chronicle", row)

    assert isinstance(step, commands.Refuse)
    assert "The host can't be reached just now." in step.why


@pytest.mark.usefixtures("preview", "at_seat")
def test_at_a_seat_the_session_under_way_reads_only_its_own_entries() -> None:
    """The seat's pane may still hold another Session's lines, before the
    window redraws for one newly begun."""
    saga = _saga()
    session, sent = _played_elsewhere(saga)
    session.account_kept, session.played = False, False
    later = ss.in_order(saga)[1]
    later.under_way = True
    _seat(saga, FakeTable(held=sent))
    row = ss.in_order(saga).index(later)

    assert "MARKER" not in _words(_run(saga, "read_chronicle", row))


@pytest.mark.usefixtures("preview", "at_seat")
def test_at_a_seat_a_session_ticked_played_but_never_begun_offers_no_chronicle() -> (
    None
):
    saga = _saga()
    ss.in_order(saga)[0].played = True
    _seat(saga, FakeTable())

    assert "read_chronicle" not in _offered(saga)


def test_the_verbs_change_the_sessions_list_and_reading_saves_nothing() -> None:
    assert more.REFRESH["begin_session"].sections == (SESSIONS_SECTION,)
    # On the Session's own page, it reads Played and its evening fills in.
    assert more.REFRESH["close_session"].sections == (
        SESSIONS_SECTION,
        SESSION_INFO_SECTION,
        SESSION_EVENING_SECTION,
    )
    assert more.REFRESH["read_chronicle"].saves is False
