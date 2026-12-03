"""The Table's two adapters keep one contract: the same verb by the same
Player gives the same answer at the host's own computer and from a Remote
seat over a real connection."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from fake_table import FakeTable
from test_remote_events import PASSCODE, Table, play_a_second_session

from ars_magica_manager import (
    at_table,
    chronicle,
    chronicle_commands,
    host_table,
    players,
    references,
    show_copy,
    storage,
    table_rules,
    viewing,
)
from ars_magica_manager.models import Character, Scene, SceneUse, Session
from ars_magica_manager.remote.host import PATH
from ars_magica_manager.remote.seat_session import SeatSession, SeatTable

OTHERS = table_rules.NOT_YOURS_TO_ROLL


@pytest_asyncio.fixture
async def hosted() -> AsyncIterator[Table]:
    found = Table()
    found.port = await found.host.start()
    try:
        yield found
    finally:
        await found.host.stop()


async def _seat_table(hosted: Table) -> tuple[SeatTable, SeatSession]:
    async with await hosted.seat("Anna"):
        pass  # approved, and its credential kept
    seat = SeatSession(
        f"ws://127.0.0.1:{hosted.port}{PATH}", hosted.pin, hosted.vaults["Anna"]
    )
    await asyncio.to_thread(seat.connect)
    await asyncio.to_thread(seat.sign_in, PASSCODE)
    return seat.table(chronicle.SeatChronicle()), seat


async def _table(
    hosted: Table, where: str
) -> tuple[at_table.Table, SeatSession | None]:
    if where == "seat":
        return await _seat_table(hosted)
    session = hosted.saga.sessions[0]
    return host_table.HostTable(hosted.saga, session, hosted.id_of("Anna")), None


@pytest.mark.parametrize("where", ["host", "seat"])
async def test_each_verb_answers_the_same_at_the_host_and_from_a_seat(
    hosted: Table, where: str
) -> None:
    table, seat = await _table(hosted, where)
    try:
        answers = [
            await asyncio.to_thread(
                table.roll, chronicle.RollRequest(character_id="aelfric")
            ),
            await asyncio.to_thread(
                table.roll, chronicle.RollRequest(character_id="brigit")
            ),
            await asyncio.to_thread(table.say, "Hail, all.", (), ()),
            await asyncio.to_thread(table.spend, 99, 1),
            await asyncio.to_thread(table.answer, 99, "aelfric", False),
        ]
    finally:
        if seat is not None:
            await asyncio.to_thread(seat.close)

    assert answers == [
        None,
        OTHERS,
        None,
        "There is no such roll.",
        "There is no such Roll request.",
    ]
    book = chronicle.read(hosted.saga, hosted.saga.sessions[0])
    book.refresh()
    written = book.entries
    anna = hosted.id_of("Anna")
    assert [(e.kind, e.author) for e in written[-2:]] == [
        (chronicle.ROLL, anna),
        (chronicle.MESSAGE, anna),
    ]


@pytest.mark.parametrize("where", ["host", "seat"])
async def test_a_message_is_spoken_as_a_character_at_the_host_or_from_a_seat(
    hosted: Table, where: str
) -> None:
    """Anna speaks as Aelfric, whom she plays; not as Brigit, whom she
    doesn't, and that refusal writes nothing."""
    table, seat = await _table(hosted, where)
    try:
        answers = [
            await asyncio.to_thread(
                table.say, "For the covenant!", (), (), speaker="aelfric"
            ),
            await asyncio.to_thread(table.say, "Psst.", (), (), speaker="brigit"),
        ]
    finally:
        if seat is not None:
            await asyncio.to_thread(seat.close)

    assert answers == [None, table_rules.NOT_YOURS_TO_SPEAK]
    book = chronicle.read(hosted.saga, hosted.saga.sessions[0])
    book.refresh()
    last = book.entries[-1]
    assert last.kind == chronicle.MESSAGE
    assert chronicle.speaker_of(last.body) == "Aelfric"
    assert last.body["words"] == "For the covenant!"


@pytest.mark.parametrize("where", ["host", "seat"])
async def test_only_the_sessions_storyguide_shows_at_the_host_or_from_a_seat(
    hosted: Table, where: str
) -> None:
    """Anna isn't the Session's storyguide: she is refused the same way at
    either adapter, and the storyguide's Show is in the Chronicle."""
    table, seat = await _table(hosted, where)
    call = chronicle.ShowCall("Aelfric", references.Ref("characters", "aelfric", ""))
    try:
        refused = await asyncio.to_thread(table.show, call)
    finally:
        if seat is not None:
            await asyncio.to_thread(seat.close)
    assert refused == "Only the Session's storyguide shows something."

    session = hosted.saga.sessions[0]
    host = host_table.HostTable(
        hosted.saga, session, viewing.HOST, show_copy.player_copy
    )
    assert host.show(call) is None
    book = chronicle.read(hosted.saga, session)
    book.refresh()
    assert book.entries[-1].kind == chronicle.SHOW


@pytest.mark.parametrize("where", ["host", "seat"])
async def test_only_the_sessions_storyguide_sets_a_scene_at_the_host_or_a_seat(
    hosted: Table, where: str
) -> None:
    """Anna isn't the Session's storyguide: setting and ending a Scene are
    refused her the same way at either adapter; the storyguide's are in
    the Chronicle."""
    session = hosted.saga.sessions[0]
    hosted.saga.scenes = [Scene("ford", title="The ford", place_name="A ford")]
    session.scenes = [SceneUse("u", scene_id="ford")]
    storage.save_saga(hosted.saga)
    table, seat = await _table(hosted, where)
    try:
        refused = [
            await asyncio.to_thread(table.set_scene, chronicle.SceneCall("u")),
            await asyncio.to_thread(table.end_scene),
        ]
    finally:
        if seat is not None:
            await asyncio.to_thread(seat.close)
    assert refused == [
        "Only the Session's storyguide sets a Scene.",
        "Only the Session's storyguide ends a Scene.",
    ]

    host = host_table.HostTable(hosted.saga, session, viewing.HOST)
    assert host.set_scene(chronicle.SceneCall("u")) is None
    assert host.end_scene() is None
    book = chronicle.read(hosted.saga, session)
    book.refresh()
    assert [e.kind for e in book.entries[-2:]] == [
        chronicle.SCENE_SET,
        chronicle.SCENE_ENDED,
    ]


@pytest.mark.parametrize("where", ["host", "seat"])
async def test_only_the_sessions_storyguide_withdraws_a_show_at_the_host_or_a_seat(
    hosted: Table, where: str
) -> None:
    """Anna isn't the Session's storyguide: Withdraw is refused her the
    same way at either adapter; the storyguide's is in the Chronicle."""
    session = hosted.saga.sessions[0]
    host = host_table.HostTable(
        hosted.saga, session, viewing.HOST, show_copy.player_copy
    )
    call = chronicle.ShowCall("Aelfric", references.Ref("characters", "aelfric", ""))
    assert host.show(call) is None
    book = chronicle.read(hosted.saga, session)
    book.refresh()
    number = book.entries[-1].number
    table, seat = await _table(hosted, where)
    try:
        refused = await asyncio.to_thread(table.withdraw, number)
    finally:
        if seat is not None:
            await asyncio.to_thread(seat.close)
    assert refused == "Only the Session's storyguide withdraws a Show."

    assert host.withdraw(number) is None
    book.refresh()
    assert book.entries[-1].kind == chronicle.WITHDRAWN


@pytest.mark.parametrize("where", ["host", "seat"])
async def test_a_played_session_reads_the_same_at_the_host_and_from_a_seat(
    hosted: Table, where: str
) -> None:
    """Use case 11: Anna reads s2, which she wasn't at, through
    chronicle.Reader alike at either adapter: the Table's roll, never the
    Blind roll nor Bea's Whisper. One never begun has no Chronicle."""
    second = play_a_second_session(hosted)
    never = Session("s3")
    hosted.saga.sessions.append(never)
    storage.save_saga(hosted.saga)
    table, seat = await _table(hosted, where)
    try:
        book = await asyncio.to_thread(table.played, second)
        refused = await asyncio.to_thread(table.played, never)
    finally:
        if seat is not None:
            await asyncio.to_thread(seat.close)

    assert not isinstance(book, str)
    reader = chronicle.Reader(book, hosted.id_of("Anna"), second, hosted.saga)
    read = reader.entries()
    assert [e.kind for e in read] == ["begin", "roll", "end"]
    assert "MARKER-BLIND" not in repr([e.body for e in read])
    assert refused == chronicle.NO_CHRONICLE_NOTE


def test_a_host_table_given_no_copier_makes_no_show() -> None:
    hosted = Table()
    session = hosted.saga.sessions[0]
    call = chronicle.ShowCall("Aelfric", references.Ref("characters", "aelfric", ""))
    table = host_table.HostTable(hosted.saga, session, viewing.HOST)
    assert table.show(call) == host_table.NO_COPIER


@pytest.mark.parametrize("where", ["host", "seat"])
async def test_a_whisper_typed_in_the_chronicle_line_is_the_buttons_whisper(
    hosted: Table, where: str
) -> None:
    table, seat = await _table(hosted, where)
    at = chronicle_commands.At(
        hosted.saga, hosted.saga.sessions[0], hosted.id_of("Anna"), table
    )
    try:
        done = await asyncio.to_thread(
            chronicle_commands.run_line, at, "/w bea: Meet me at the gate."
        )
    finally:
        if seat is not None:
            await asyncio.to_thread(seat.close)

    assert done == chronicle_commands.Done()
    book = chronicle.read(hosted.saga, hosted.saga.sessions[0])
    book.refresh()
    entry = book.entries[-1]
    assert entry.kind == chronicle.MESSAGE
    assert entry.body["words"] == "Meet me at the gate."
    # The writer reads their own Whisper too.
    assert set(entry.audience.players) == {hosted.id_of("Anna"), hosted.id_of("Bea")}


def _line(
    who: str = "Anna", speaker: str = table_rules.OUT_OF_CHARACTER
) -> tuple[chronicle_commands.At, FakeTable, Table]:
    hosted = Table()
    table = FakeTable()
    session = hosted.saga.sessions[0]
    person = viewing.HOST if who == "host" else hosted.id_of(who)
    return (
        chronicle_commands.At(hosted.saga, session, person, table, speaker),
        table,
        hosted,
    )


def test_plain_words_in_the_line_are_a_message_to_the_table_as_spoken() -> None:
    at, table, _hosted = _line(speaker="aelfric")

    assert chronicle_commands.run_line(at, "Hail, all.") == chronicle_commands.Done()

    assert table.said == [("Hail, all.", ())]
    assert table.speakers == ["aelfric"]


def test_a_blank_line_sends_nothing() -> None:
    at, table, _hosted = _line()

    assert chronicle_commands.run_line(at, "  \n ") == chronicle_commands.Done()
    assert table.said == []


@pytest.mark.parametrize(
    ("line", "why"),
    [
        ("/w Bea meet me at the gate", "Write /w Name: words."),
        ("/w : meet me", "Write /w Name: words."),
        ("/x hello", "No Chronicle command /x: type / for the list."),
        ("/", "No Chronicle command /: type / for the list."),
        ("/w Bob, Bea: meet me", "Bob isn't at the Session."),
        ("/w Anna: meet me", "Whisper to someone besides yourself."),
    ],
)
def test_a_line_starting_with_a_slash_is_never_sent_as_a_message(
    line: str, why: str
) -> None:
    at, table, _hosted = _line()

    assert chronicle_commands.run_line(at, line) == chronicle_commands.Done(why)
    assert table.said == []


def test_a_whisper_to_someone_away_is_refused_naming_them() -> None:
    at, table, hosted = _line()
    at.session.away = [hosted.id_of("Bea")]

    assert chronicle_commands.run_line(at, "/w Bea: psst") == chronicle_commands.Done(
        "Bea isn't at the Session."
    )
    assert table.said == []


def test_a_whisper_names_several_without_case_and_the_storyguide() -> None:
    at, table, hosted = _line("Anna", speaker="aelfric")

    chronicle_commands.run_line(at, "/w BEA, the storyguide: The abbot lies.")
    chronicle_commands.run_line(at, "/w storyguide: Is that so?")

    assert table.said == [
        ("The abbot lies.", (hosted.id_of("Bea"), viewing.HOST)),
        ("Is that so?", (viewing.HOST,)),
    ]
    assert table.speakers == ["aelfric", "aelfric"]


def _add_player(hosted: Table, name: str, role: str = players.PLAYER) -> str:
    return players.add(hosted.saga, {"name": name, "role": role}).id


def test_a_whisper_to_a_name_two_people_share_is_refused_naming_neither_wrongly() -> (
    None
):
    at, table, hosted = _line()
    _add_player(hosted, "Bea")

    assert chronicle_commands.run_line(at, "/w Bea: psst") == chronicle_commands.Done(
        "Bea could be more than one person at the Session."
    )
    assert table.said == []


def test_a_whole_name_wins_over_one_without_its_the() -> None:
    at, table, hosted = _line()
    bard = _add_player(hosted, "Bard")
    the_bard = _add_player(hosted, "The Bard")

    chronicle_commands.run_line(at, "/w Bard: one")
    chronicle_commands.run_line(at, "/w the bard: two")

    assert [to for _words, to in table.said] == [(bard,), (the_bard,)]


def test_a_players_storyguide_is_whispered_to_as_the_storyguide() -> None:
    at, table, hosted = _line()
    ana = _add_player(hosted, "Ana", players.STORYGUIDE)
    at.session.storyguide_id = ana

    chronicle_commands.run_line(at, "/w the storyguide: Is the abbot lying?")
    chronicle_commands.run_line(at, "/w storyguide: Truly?")
    chronicle_commands.run_line(at, "/w Ana: Truly truly?")

    assert [to for _words, to in table.said] == [(ana,), (ana,), (ana,)]


@pytest.mark.parametrize(
    "line", ["/w Bea,: psst", "/w Bea, , Anna: psst", "/w ,Bea: psst"]
)
def test_an_empty_name_in_a_whisper_says_how_to_write_one(line: str) -> None:
    at, table, _hosted = _line()

    assert chronicle_commands.run_line(at, line) == chronicle_commands.Done(
        "Write /w Name: words."
    )
    assert table.said == []


@pytest.mark.parametrize(
    ("line", "said"),
    [("/  w Bea: psst", ("psst", "Bea")), ("/ as aelf", None)],
)
def test_spaces_after_the_slash_still_find_the_command(
    line: str, said: tuple[str, str] | None
) -> None:
    at, table, hosted = _line()

    done = chronicle_commands.run_line(at, line)

    assert done.refused is None
    if said is None:
        assert done.speaker == "aelfric"
    else:
        assert table.said == [(said[0], (hosted.id_of(said[1]),))]


ST_GALL = references.Ref("covenants", "stgall", "St Gall")


@pytest.mark.parametrize(
    ("words", "linked"),
    [
        ("We ride for St Gall.", (ST_GALL,)),
        ("We ride for St Gallen.", ()),
        ("We ride.", ()),
    ],
)
def test_a_link_goes_only_while_its_name_is_a_whole_word_in_the_line(
    words: str, linked: tuple[references.Ref, ...]
) -> None:
    at, table, _hosted = _line()

    chronicle_commands.run_line(at, words, (ST_GALL, ST_GALL))

    assert table.linked == [linked]


def test_a_refusal_from_the_table_is_said_under_the_line() -> None:
    at, table, _hosted = _line()
    table.refuse = "The Session isn't under way."

    assert chronicle_commands.run_line(at, "Hail.") == chronicle_commands.Done(
        "The Session isn't under way."
    )


def test_as_changes_speaking_as_and_sends_nothing() -> None:
    at, table, _hosted = _line("Anna")

    assert chronicle_commands.run_line(at, "/as aelf") == chronicle_commands.Done(
        speaker="aelfric"
    )
    assert chronicle_commands.run_line(at, "/as me") == chronicle_commands.Done(
        speaker=table_rules.OUT_OF_CHARACTER
    )
    assert table.said == []


@pytest.mark.parametrize(
    ("line", "why"),
    [
        ("/as Brigit", "You can't speak as Brigit."),
        ("/as Nobody", "You can't speak as Nobody."),
        ("/as", "Write /as Name, or /as me."),
    ],
)
def test_as_chooses_only_among_those_speaking_as_offers(line: str, why: str) -> None:
    at, table, _hosted = _line("Anna")

    assert chronicle_commands.run_line(at, line) == chronicle_commands.Done(why)
    assert table.said == []


def test_as_matching_two_is_refused_naming_both() -> None:
    at, _table, hosted = _line("host")
    hosted.saga.characters.append(Character(id="alda", name="Alda", type="grog"))

    assert chronicle_commands.run_line(at, "/as a") == chronicle_commands.Done(
        "/as a could be Aelfric or Alda."
    )
    assert chronicle_commands.run_line(at, "/as alda") == chronicle_commands.Done(
        speaker="alda"
    )


def test_the_line_says_who_will_read_it_before_it_is_sent() -> None:
    at, _table, _hosted = _line("Anna")

    assert chronicle_commands.audience(at, "Hail.") == (
        "To: The Table: everyone at the Session"
    )
    assert chronicle_commands.audience(at, "/w Bea: psst") == (
        "To: A Whisper to Bea, which the storyguide also sees"
    )
    assert chronicle_commands.audience(at, "/w Bea psst") == "To: Write /w Name: words"
    assert chronicle_commands.audience(at, "/w Bob: psst") == (
        "To: Bob isn't at the Session"
    )
    assert chronicle_commands.audience(at, "/as Aelfric") == (
        "To: no one; it changes who you speak as"
    )


def test_command_names_match_without_case() -> None:
    at, table, hosted = _line()

    chronicle_commands.run_line(at, "/W Bea: psst")

    assert table.said == [("psst", (hosted.id_of("Bea"),))]


def test_tab_writes_out_the_one_command_that_fits() -> None:
    at, _table, _hosted = _line()

    assert chronicle_commands.completed(at, "/a") == "/as "
    assert chronicle_commands.completed(at, "/W") == "/w "
    assert chronicle_commands.completed(at, "/") is None
    assert chronicle_commands.completed(at, "/as Ae") is None


def test_a_command_someone_may_not_use_is_neither_listed_nor_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    at, table, _hosted = _line()
    ran: list[str] = []
    monkeypatch.setitem(
        chronicle_commands.COMMANDS,
        "sg",
        chronicle_commands.ChronicleCommand(
            "sg",
            "/sg",
            "The storyguide's.",
            lambda _at, rest, _links: ran.append(rest) or chronicle_commands.Done(),
            lambda _at, _rest: "To: the Table",
            lambda _at: "Only the storyguide uses /sg.",
        ),
    )

    assert chronicle_commands.listing(at, "/s") == []
    assert chronicle_commands.audience(at, "/sg go") == ""
    assert chronicle_commands.run_line(at, "/sg go") == chronicle_commands.Done(
        "Only the storyguide uses /sg."
    )
    assert ran == []
    assert table.said == []


def test_typing_a_slash_lists_the_commands_with_a_line_on_each() -> None:
    at, _table, _hosted = _line("Anna")

    listed = chronicle_commands.listing(at, "/")
    assert [c.usage for c in listed] == ["/w Name: words", "/as Name"]
    assert all(c.description for c in listed)
    assert [c.usage for c in chronicle_commands.listing(at, "/a")] == ["/as Name"]
    assert chronicle_commands.listing(at, "/as Ae") == []
    assert chronicle_commands.listing(at, "Hail") == []


def test_the_host_table_is_the_default_until_a_seat_is_attached() -> None:
    hosted = Table()
    session = hosted.saga.sessions[0]
    assert isinstance(host_table.here(hosted.saga, session, "x"), host_table.HostTable)
    seated = object.__new__(SeatTable)
    at_table.use_seat(seated)
    try:
        assert host_table.here(hosted.saga, session, "x") is seated
    finally:
        at_table.use_seat(None)
