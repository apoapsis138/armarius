"""The Table's two adapters keep one contract: the same verb by the same
Player gives the same answer at the host's own computer and from a Remote
seat over a real connection."""

from __future__ import annotations

import asyncio
import dataclasses
import random
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from fake_table import FakeTable
from test_remote_events import PASSCODE, Table, play_a_second_session

from ars_magica_manager import (
    at_table,
    chronicle,
    chronicle_commands,
    fight_turns,
    fights,
    host_table,
    players,
    references,
    show_copy,
    storage,
    table_rules,
    viewing,
)
from ars_magica_manager.commands import Act
from ars_magica_manager.models import (
    CHARACTER_FIGHTER,
    Casting,
    Character,
    Combatant,
    Fight,
    FightSide,
    Scene,
    SceneUse,
    Session,
)
from ars_magica_manager.remote.host import PATH
from ars_magica_manager.remote.seat_session import SeatSession, SeatTable
from ars_magica_manager.rules import fight as rules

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


def _fight_at(hosted: Table) -> Fight:
    """Aelfric (Anna's) against a wolf, begun at the host and stopped at
    Aelfric's turn, the first; the saga saved for the seats."""
    session = hosted.saga.sessions[0]
    session.coming = [hosted.id_of("Anna"), hosted.id_of("Bea")]
    ours = Combatant("Aelfric", CHARACTER_FIGHTER, "aelfric", init=10, id="c-aelfric")
    wolf = Combatant("Grey Wolf", init=-40, id="c-wolf")
    fight = Fight(
        "At the ford",
        sides=[
            FightSide("Us", combatants=[ours]),
            FightSide("Them", combatants=[wolf]),
        ],
    )
    hosted.saga.fights = [fight]
    step = fights.next_round(hosted.saga, fight, random.Random(3))
    assert isinstance(step, Act)
    step.apply()
    storage.save_saga(hosted.saga)
    return fight


@pytest.mark.parametrize("where", ["host", "seat"])
async def test_a_turn_is_taken_the_same_at_the_host_or_a_seat(
    hosted: Table, where: str
) -> None:
    """Anna takes Aelfric's turn; the host plays it and posts the blow,
    then the wolf's turn."""
    fight = _fight_at(hosted)
    table, seat = await _table(hosted, where)
    call = fight_turns.ActCall(
        fight.id, "c-aelfric", rules.Blow(rules.ATTACK, "c-wolf")
    )
    try:
        done = await asyncio.to_thread(table.act, call)
    finally:
        if seat is not None:
            await asyncio.to_thread(seat.close)

    assert done is None
    book = chronicle.read(hosted.saga, hosted.saga.sessions[0])
    book.refresh()
    blow, turn = book.entries[-2:]
    assert (blow.kind, blow.author) == (chronicle.BLOW, hosted.id_of("Anna"))
    assert (turn.kind, turn.body["unit_id"]) == (chronicle.TURN, "c-wolf")


@pytest.mark.parametrize("where", ["host", "seat"])
async def test_a_turn_is_refused_anyone_else_at_the_host_or_a_seat(
    hosted: Table, where: str
) -> None:
    fight = _fight_at(hosted)
    table, seat = await _table(hosted, where)
    passed = fight_turns.ActCall(fight.id, "c-wolf", rules.Blow(rules.ATTACK))
    try:
        refused = await asyncio.to_thread(table.act, passed)
    finally:
        if seat is not None:
            await asyncio.to_thread(seat.close)
    assert refused == "That turn has passed."

    bea = host_table.HostTable(
        hosted.saga, hosted.saga.sessions[0], hosted.id_of("Bea")
    )
    call = fight_turns.ActCall(fight.id, "c-aelfric", rules.Blow(rules.ATTACK))
    assert bea.act(call) == table_rules.NOT_YOUR_TURN


@pytest.mark.parametrize("where", ["host", "seat"])
async def test_a_number_out_of_bounds_says_why_at_the_host_or_a_seat(
    hosted: Table, where: str
) -> None:
    """Not "the host can't be reached": a seat hears what is wrong."""
    fight = _fight_at(hosted)
    table, seat = await _table(hosted, where)
    blow = rules.Blow(rules.CAST, "c-wolf", spell=rules.SPONTANEOUS, damage=500)
    try:
        refused = await asyncio.to_thread(
            table.act, fight_turns.ActCall(fight.id, "c-aelfric", blow)
        )
    finally:
        if seat is not None:
            await asyncio.to_thread(seat.close)
    assert refused is not None and "Damage" in refused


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


@pytest.mark.parametrize("where", ["host", "seat"])
async def test_a_roll_typed_in_the_chronicle_line_is_the_buttons_free_roll(
    hosted: Table, where: str
) -> None:
    table, seat = await _table(hosted, where)
    at = chronicle_commands.At(
        hosted.saga, hosted.saga.sessions[0], hosted.id_of("Anna"), table, "aelfric"
    )
    try:
        done = await asyncio.to_thread(
            chronicle_commands.run_line,
            at,
            "/roll stress +3 ef 9 for climbing the wall",
        )
    finally:
        if seat is not None:
            await asyncio.to_thread(seat.close)

    assert done == chronicle_commands.Done()
    book = chronicle.read(hosted.saga, hosted.saga.sessions[0])
    book.refresh()
    entry = book.entries[-1]
    assert entry.kind == chronicle.ROLL
    assert entry.author == hosted.id_of("Anna")
    assert (entry.body["character_id"], entry.body["for"]) == (
        "aelfric",
        "climbing the wall",
    )
    assert (entry.body["stress"], entry.body["ease_factor"]) == (True, 9)
    assert entry.body["terms"] == [["Modifier", 3]]


@pytest.mark.parametrize(
    ("line", "asked"),
    [
        ("/roll", chronicle.RollRequest(character_id="aelfric")),
        (
            "/roll Simple -2 PRIVATE for luck, or none",
            chronicle.RollRequest(
                stress=False,
                modifier=-2,
                botch_dice=0,
                for_what="luck, or none",
                character_id="aelfric",
                visibility=table_rules.PRIVATE,
            ),
        ),
        (
            "/roll botch 3 ef 12 +0",
            chronicle.RollRequest(botch_dice=3, ease_factor=12, character_id="aelfric"),
        ),
        ("/roll botch 0", chronicle.RollRequest(botch_dice=0, character_id="aelfric")),
    ],
)
def test_roll_makes_a_free_roll_for_the_speaking_as_character(
    line: str, asked: chronicle.RollRequest
) -> None:
    at, table, _hosted = _line("Anna", speaker="aelfric")

    assert chronicle_commands.run_line(at, line) == chronicle_commands.Done()

    assert table.rolled == [asked]
    assert table.said == []


def test_the_storyguide_speaking_as_themselves_rolls_for_no_one_blind() -> None:
    at, table, _hosted = _line("host")

    chronicle_commands.run_line(at, "/roll +5")

    assert table.rolled == [
        chronicle.RollRequest(modifier=5, visibility=table_rules.BLIND)
    ]


def test_the_storyguide_speaking_as_a_creature_rolls_for_no_one() -> None:
    at, table, _hosted = _line("host", speaker="the-wolf")

    chronicle_commands.run_line(at, "/roll public")

    assert table.rolled == [chronicle.RollRequest()]


@pytest.mark.parametrize(
    ("speaker", "line", "why"),
    [
        ("", "/roll", "Choose a character in Speaking as to roll for."),
        ("aelfric", "/roll blind", "Only the Session's storyguide rolls Blind."),
        ("aelfric", "/roll botch 11", "Botch dice: from 0 to 10."),
        ("aelfric", "/roll botch", f"Write {chronicle_commands.ROLL_USAGE}."),
        ("aelfric", "/roll ef nine", f"Write {chronicle_commands.ROLL_USAGE}."),
        ("aelfric", "/roll 3", f"Write {chronicle_commands.ROLL_USAGE}."),
        ("aelfric", "/roll +3 +2", f"Write {chronicle_commands.ROLL_USAGE}."),
        ("aelfric", "/roll stress simple", f"Write {chronicle_commands.ROLL_USAGE}."),
        ("aelfric", "/roll for", f"Write {chronicle_commands.ROLL_USAGE}."),
        ("aelfric", "/roll ef ²", f"Write {chronicle_commands.ROLL_USAGE}."),
        ("aelfric", "/roll +²", f"Write {chronicle_commands.ROLL_USAGE}."),
        ("aelfric", "/roll +" + "9" * 5000, f"Write {chronicle_commands.ROLL_USAGE}."),
        ("aelfric", "/roll +100", "Modifier: from -99 to +99."),
        ("aelfric", "/roll -100", "Modifier: from -99 to +99."),
        ("aelfric", "/roll ef 100", "Ease Factor: from 0 to 99."),
        ("aelfric", "/roll simple botch 2", "A simple die has no botch dice."),
        ("aelfric", "/roll botch 0 simple", "A simple die has no botch dice."),
    ],
)
def test_a_roll_that_cant_be_made_is_refused_and_rolls_nothing(
    speaker: str, line: str, why: str
) -> None:
    at, table, _hosted = _line("Anna", speaker=speaker)

    assert chronicle_commands.run_line(at, line) == chronicle_commands.Done(why)
    assert table.rolled == []


@pytest.mark.parametrize(
    ("line", "asked"),
    [
        ("/roll d%", chronicle.DiceRequest(1, 100)),
        ("/roll 1d100", chronicle.DiceRequest(1, 100)),
        ("/roll D100", chronicle.DiceRequest(1, 100)),
        ("/roll 3d6+2", chronicle.DiceRequest(3, 6, 2)),
        ("/roll 2d10-1", chronicle.DiceRequest(2, 10, -1)),
        ("/roll 20d100+99", chronicle.DiceRequest(20, 100, 99)),
        (
            "/roll d6 private for which road",
            chronicle.DiceRequest(
                1, 6, for_what="which road", visibility=table_rules.PRIVATE
            ),
        ),
        ("/roll public 1d2", chronicle.DiceRequest(1, 2)),
    ],
)
def test_other_dice_are_rolled_by_anyone_out_of_character(
    line: str, asked: chronicle.DiceRequest
) -> None:
    at, table, _hosted = _line("Anna")

    assert chronicle_commands.run_line(at, line) == chronicle_commands.Done()

    assert table.diced == [asked]
    assert (table.rolled, table.said) == ([], [])


def test_other_dice_are_rolled_as_the_speaking_as_character() -> None:
    at, table, _hosted = _line("Anna", speaker="aelfric")

    chronicle_commands.run_line(at, "/roll 3d6")

    assert table.diced == [chronicle.DiceRequest(3, 6, character_id="aelfric")]


def test_the_storyguides_other_dice_are_blind_unless_they_say() -> None:
    at, table, _hosted = _line("host", speaker="the-wolf")

    chronicle_commands.run_line(at, "/roll d6")

    assert table.diced == [chronicle.DiceRequest(1, 6, visibility=table_rules.BLIND)]


def test_the_storyguide_rolls_public_as_a_character_they_play_tonight() -> None:
    """A Solo evening: the storyguide plays Aelfric, so a roll as Aelfric
    starts Public, as a player's does."""
    at, table, _hosted = _line("host", speaker="aelfric")
    at.session.castings = [Casting(player_id=viewing.HOST, character_id="aelfric")]

    chronicle_commands.run_line(at, "/roll +2")
    chronicle_commands.run_line(at, "/roll d6")

    assert table.rolled == [chronicle.RollRequest(modifier=2, character_id="aelfric")]
    assert table.diced == [chronicle.DiceRequest(1, 6, character_id="aelfric")]


_WRITE_DICE = chronicle_commands.WRITE_DICE


@pytest.mark.parametrize(
    ("line", "why"),
    [
        ("/roll 0d6", "Dice: from 1 to 20."),
        ("/roll 21d6", "Dice: from 1 to 20."),
        ("/roll d1", "Sides: from 2 to 100."),
        ("/roll d101", "Sides: from 2 to 100."),
        ("/roll d6+100", "Modifier: from -99 to +99."),
        ("/roll blind d6", "Only the Session's storyguide rolls Blind."),
        ("/roll d", _WRITE_DICE),
        ("/roll 3d", _WRITE_DICE),
        ("/roll d6+", _WRITE_DICE),
        ("/roll d6x", _WRITE_DICE),
        ("/roll d6 d8", _WRITE_DICE),
        ("/roll d6 +2", _WRITE_DICE),
        ("/roll stress d6", _WRITE_DICE),
        ("/roll d6 ef 9", _WRITE_DICE),
        ("/roll ²d6", _WRITE_DICE),
        ("/roll d" + "9" * 5000, _WRITE_DICE),
        ("/roll 99999d6", _WRITE_DICE),
        ("/roll d6 for", _WRITE_DICE),
        # Refused here with a reason, before a seat's host would refuse it.
        ("/roll d6 for " + "x" * 121, chronicle.FOR_TOO_LONG),
    ],
)
def test_other_dice_that_cant_be_rolled_are_refused_and_roll_nothing(
    line: str, why: str
) -> None:
    at, table, _hosted = _line("Anna")

    assert chronicle_commands.run_line(at, line) == chronicle_commands.Done(why)
    assert (table.diced, table.rolled) == ([], [])


def test_the_line_says_who_will_see_other_dice() -> None:
    at, _table, _hosted = _line("Anna")

    assert chronicle_commands.audience(at, "/roll 3d6 private") == (
        "To: you and the storyguide (a Private roll)"
    )
    assert chronicle_commands.audience(at, "/roll 3d") == (
        f"To: {_WRITE_DICE.removesuffix('.')}"
    )


def test_other_dice_keep_no_link() -> None:
    at, table, _hosted = _line("Anna")

    assert chronicle_commands.run_line(
        at, "/roll d6 for St Gall", (ST_GALL,)
    ) == chronicle_commands.Done(
        "A roll can't link a record: say it to the Table instead."
    )
    assert table.diced == []


@pytest.mark.parametrize("where", ["host", "seat"])
async def test_other_dice_typed_in_the_line_are_rolled_at_the_host(
    hosted: Table, where: str
) -> None:
    table, seat = await _table(hosted, where)
    at = chronicle_commands.At(
        hosted.saga, hosted.saga.sessions[0], hosted.id_of("Anna"), table
    )
    try:
        done = await asyncio.to_thread(
            chronicle_commands.run_line, at, "/roll 3d6+2 private for the road"
        )
    finally:
        if seat is not None:
            await asyncio.to_thread(seat.close)

    assert done == chronicle_commands.Done()
    book = chronicle.read(hosted.saga, hosted.saga.sessions[0])
    book.refresh()
    entry = book.entries[-1]
    assert entry.kind == chronicle.DICE_ROLL
    assert entry.author == hosted.id_of("Anna")
    assert (entry.body["count"], entry.body["sides"], entry.body["modifier"]) == (
        3,
        6,
        2,
    )
    assert len(entry.body["faces"]) == 3
    assert all(1 <= face <= 6 for face in entry.body["faces"])
    assert entry.body["total"] == sum(entry.body["faces"]) + 2
    assert (entry.body["for"], entry.body["author_name"]) == ("the road", "Anna")
    assert entry.audience.to == chronicle.CHOSEN


def test_a_roll_the_table_refuses_is_said_under_the_line() -> None:
    at, table, _hosted = _line("Anna", speaker="aelfric")
    table.refuse = "Aelfric is dead."

    assert chronicle_commands.run_line(at, "/roll") == chronicle_commands.Done(
        "Aelfric is dead."
    )


@pytest.mark.parametrize(
    ("line", "opens"),
    [
        ("/request", chronicle_commands.REQUEST),
        ("/show", chronicle_commands.SHOW),
        ("/SCENE", chronicle_commands.SCENE),
    ],
)
def test_the_storyguides_form_commands_open_their_forms_and_send_nothing(
    line: str, opens: str
) -> None:
    at, table, _hosted = _line("host")

    assert chronicle_commands.run_line(at, line) == chronicle_commands.Done(opens=opens)
    assert (table.said, table.rolled) == ([], [])


@pytest.mark.parametrize(
    ("line", "why"),
    [
        ("/request", "Only the Session's storyguide makes a Roll request."),
        ("/show", "Only the Session's storyguide shows something."),
        ("/scene", "Only the Session's storyguide sets a Scene."),
    ],
)
def test_anyone_but_the_storyguide_is_told_why_not_a_form_command(
    line: str, why: str
) -> None:
    at, _table, _hosted = _line("Anna")

    assert chronicle_commands.run_line(at, line) == chronicle_commands.Done(why)


def test_a_roll_keeps_no_link_so_one_named_in_it_is_refused() -> None:
    at, table, _hosted = _line("Anna", speaker="aelfric")

    assert chronicle_commands.run_line(
        at, "/roll +3 for climbing St Gall", (ST_GALL,)
    ) == chronicle_commands.Done(
        "A roll can't link a record: say it to the Table instead."
    )
    assert chronicle_commands.run_line(at, "/roll +3 for climbing", (ST_GALL,)) == (
        chronicle_commands.Done()
    )
    assert table.rolled == [
        chronicle.RollRequest(modifier=3, for_what="climbing", character_id="aelfric")
    ]


@pytest.mark.parametrize("line", ["/request now", "/show the map", "/scene Tavern"])
def test_a_form_command_takes_no_words_after_it(line: str) -> None:
    at, _table, _hosted = _line("host")
    name = line.split()[0]

    assert chronicle_commands.run_line(at, line) == chronicle_commands.Done(
        f"Write {name} alone; the form asks the rest."
    )


def test_roll_requests_are_made_only_at_the_hosts_computer() -> None:
    at, _table, _hosted = _line("host")
    seated = dataclasses.replace(at, at_host=False)

    assert chronicle_commands.run_line(seated, "/request") == chronicle_commands.Done(
        "Roll requests are made on the host's computer."
    )
    assert chronicle_commands.REQUEST not in [
        c.name for c in chronicle_commands.listing(seated, "/")
    ]
    assert chronicle_commands.run_line(seated, "/show") == chronicle_commands.Done(
        opens=chronicle_commands.SHOW
    )


def test_form_commands_wait_for_the_session_to_be_under_way() -> None:
    at, _table, _hosted = _line("host")
    at.session.under_way = False

    assert chronicle_commands.run_line(at, "/show") == chronicle_commands.Done(
        "The Session isn't under way."
    )


def test_the_line_says_who_will_see_a_roll_before_it_is_rolled() -> None:
    at, _table, _hosted = _line("Anna", speaker="aelfric")

    assert chronicle_commands.audience(at, "/roll +3") == (
        "To: everyone at the Session (a Public roll)"
    )
    assert chronicle_commands.audience(at, "/roll private") == (
        "To: you and the storyguide (a Private roll)"
    )
    assert chronicle_commands.audience(at, "/roll blind") == (
        "To: Only the Session's storyguide rolls Blind"
    )
    host, _table, _hosted = _line("host")
    assert chronicle_commands.audience(host, "/roll") == (
        "To: the number is yours alone (a Blind roll)"
    )
    assert chronicle_commands.audience(host, "/show") == (
        "To: no one yet; it opens Show"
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
    assert [c.usage for c in listed] == [
        "/w Name: words",
        "/as Name",
        chronicle_commands.ROLL_USAGE,
    ]
    assert all(c.description for c in listed)
    host, _table, _hosted = _line("host")
    assert [c.name for c in chronicle_commands.listing(host, "/")] == [
        "w",
        "as",
        "roll",
        "request",
        "show",
        "scene",
    ]
    assert chronicle_commands.completed(host, "/sh") == "/show "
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
