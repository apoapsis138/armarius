"""Entered dice sent from a Remote seat, over real connections (protocol 5,
remote/events.py): where the saga lets people enter their own dice, a
seat sends the faces its person typed, and the host takes them only for a
roll it would ask that seat for, only while that roll waits, and only
faces the die has. The host marks the roll "(entered by ...)" with the
seat's Player's name from its own saga.

Pattern: Remote Proxy (at_table.Table): the seat's Table sends what the
host's would play."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from test_remote_events import HOST, PASSCODE, Table

from ars_magica_manager import chronicle, entered_dice, storage, table_rolls
from ars_magica_manager.commands import Finished, Question, drive
from ars_magica_manager.forms import roll_request
from ars_magica_manager.models import Character
from ars_magica_manager.remote import protocol
from ars_magica_manager.remote.client import RollRefused
from ars_magica_manager.remote.host import PATH
from ars_magica_manager.remote.seat_session import SeatSession
from ars_magica_manager.rules import dice

PUBLIC = table_rolls.Opening("Cast a Power", "aelfric", chronicle.PUBLIC)
BLIND = table_rolls.Opening("Cast a Power", "aelfric", chronicle.BLIND)
SIMPLE = chronicle.RollRequest(stress=False, character_id="aelfric")


@pytest_asyncio.fixture
async def table() -> AsyncIterator[Table]:
    found = Table()
    found.saga.who_rolls = entered_dice.ALLOWED
    storage.save_saga(found.saga)
    found.port = await found.host.start()
    yield found
    await found.host.stop()


def _entries(table: Table) -> list[chronicle.Entry]:
    book = chronicle.Chronicle(table.book.path, [])
    book.refresh()
    return book.entries


def _answers(table: Table, number: int) -> list[chronicle.Entry]:
    return [
        e
        for e in _entries(table)
        if e.kind == chronicle.ROLL and e.body.get("request") == number
    ]


def _request(table: Table, visibility: str = chronicle.PUBLIC) -> int:
    """A Roll request for Aelfric (Anna's) and Brigit (Bea's)."""
    return chronicle.request_rolls(
        table.book,
        table.saga,
        table.saga.sessions[0],
        chronicle.RollCall(
            characters=("aelfric", "brigit"),
            characteristic="Perception",
            visibility=visibility,
        ),
        by=HOST,
    ).number


def _roll_body(faces: str) -> dict[str, object]:
    return {
        "die": "simple",
        "modifier": 0,
        "botch_dice": 0,
        "character_id": "aelfric",
        "visibility": chronicle.PUBLIC,
        "faces": faces,
    }


# -- refusals --


@pytest.mark.parametrize(
    ("faces", "why"),
    [
        ("10", "A d10's face is 0 to 9."),
        ("-1", "A d10's face is 0 to 9."),
        ("seven", "Faces are whole numbers, separated by commas."),
        ("", "Faces are whole numbers, separated by commas."),
    ],
)
async def test_a_face_a_d10_hasnt_is_refused_and_nothing_rolled(
    table: Table, faces: str, why: str
) -> None:
    before = len(_entries(table))
    anna = await table.seat("Anna")
    try:
        reply = await anna.request("roll", _roll_body(faces))
    finally:
        await anna.close()

    assert (reply.type, reply.body.get("why")) == ("roll_refused", why)
    assert len(_entries(table)) == before


async def test_faces_that_arent_the_whole_roll_are_refused(table: Table) -> None:
    stress = chronicle.RollRequest(character_id="aelfric", botch_dice=1)
    anna = await table.seat("Anna")
    try:
        with pytest.raises(RollRefused) as short:
            await anna.roll(stress, (1,))  # a 1 needs the next die too
        with pytest.raises(RollRefused) as long:
            await anna.roll(SIMPLE, (4, 4))
    finally:
        await anna.close()

    assert short.value.why == table_rolls.FACES_CHANGED
    assert long.value.why == table_rolls.FACES_CHANGED


async def test_no_faces_are_taken_while_the_app_rolls_the_sagas_dice(
    table: Table,
) -> None:
    table.saga.who_rolls = entered_dice.APP_ROLLS
    storage.save_saga(table.saga)
    number = _request(table)
    anna = await table.seat("Anna")
    try:
        with pytest.raises(RollRefused) as rolled:
            await anna.roll(SIMPLE, (4,))
        with pytest.raises(RollRefused) as answered:
            await anna.answer(number, "aelfric", False, (4,))
        with pytest.raises(RollRefused) as diced:
            await anna.roll_dice(chronicle.DiceRequest(1, 6, 0), (3,))
        with pytest.raises(RollRefused) as drawn:
            await anna.form_die(PUBLIC, 0, 10, face=4)
    finally:
        await anna.close()

    assert {
        rolled.value.why,
        answered.value.why,
        diced.value.why,
        drawn.value.why,
    } == {table_rolls.APP_ROLLS_THE_DICE}


async def test_an_answers_faces_are_refused_for_a_roll_the_host_didnt_ask(
    table: Table,
) -> None:
    number = _request(table)
    table.saga.characters.append(Character(id="carl", name="Carl", type="grog"))
    storage.save_saga(table.saga)
    anna = await table.seat("Anna")
    try:
        with pytest.raises(RollRefused) as no_request:
            await anna.answer(number + 50, "aelfric", False, (4,))
        with pytest.raises(RollRefused) as not_asked:
            await anna.answer(number, "carl", False, (4,))
    finally:
        await anna.close()

    assert no_request.value.why == "There is no such Roll request."
    assert not_asked.value.why == "That character isn't asked to roll."


async def test_an_answers_faces_are_refused_once_it_stopped_waiting(
    table: Table,
) -> None:
    number = _request(table)
    anna = await table.seat("Anna")
    try:
        await anna.answer(number, "aelfric", False, (4,))
        with pytest.raises(RollRefused) as again:
            await anna.answer(number, "aelfric", False, (9,))
    finally:
        await anna.close()

    assert again.value.why == "That character has answered already."


async def test_an_answers_faces_are_refused_from_another_seat(table: Table) -> None:
    number = _request(table)
    anna = await table.seat("Anna")
    try:
        with pytest.raises(RollRefused) as refused:
            await anna.answer(number, "brigit", False, (4,))
    finally:
        await anna.close()

    assert refused.value.why == "Another Player rolls for that character."
    assert not chronicle.answers(
        chronicle.read(table.saga, table.saga.sessions[0]), number
    )


async def test_a_blind_roll_takes_no_faces_from_a_players_seat(table: Table) -> None:
    number = _request(table, chronicle.BLIND)
    anna = await table.seat("Anna")
    try:
        with pytest.raises(RollRefused) as answered:
            await anna.answer(number, "aelfric", False, (4,))
        with pytest.raises(RollRefused) as drawn:
            await anna.form_die(BLIND, 0, 10, face=4)
    finally:
        await anna.close()

    assert answered.value.why == table_rolls.BLIND_IS_THE_STORYGUIDE_S
    assert drawn.value.why == table_rolls.BLIND_IS_THE_STORYGUIDE_S


async def test_other_dice_take_only_faces_the_die_has(table: Table) -> None:
    anna = await table.seat("Anna")
    try:
        with pytest.raises(RollRefused) as refused:
            await anna.roll_dice(chronicle.DiceRequest(2, 6, 0), (3, 7))
    finally:
        await anna.close()

    assert refused.value.why.startswith("A d6's face is 1 to 6")


async def test_a_form_die_takes_only_a_face_in_its_range(table: Table) -> None:
    anna = await table.seat("Anna")
    try:
        reply = await anna.request(
            "form_die",
            {
                "form": PUBLIC.form,
                "character_id": PUBLIC.character_id,
                "visibility": PUBLIC.visibility,
                "start": 0,
                "stop": 10,
                "step": 1,
                "face": 10,
            },
        )
    finally:
        await anna.close()

    assert (reply.type, reply.body.get("why")) == (
        "roll_refused",
        "That face isn't on the die: nothing was drawn.",
    )


@pytest.mark.parametrize(
    ("start", "stop", "face"),
    [
        (0, 1000, 999),
        (0, 10, -1),
        (3, 7, 5),
    ],
)
async def test_an_entered_form_die_is_a_d10s_face(
    table: Table, start: int, stop: int, face: int
) -> None:
    """A d10 is thrown 0 to 9, and any other draw a rule makes while a
    person enters the dice is its first face (entered_dice.EnteringDice),
    whatever range the seat says it drew."""
    anna = await table.seat("Anna")
    try:
        reply = await anna.request(
            "form_die",
            {
                "form": PUBLIC.form,
                "character_id": PUBLIC.character_id,
                "visibility": PUBLIC.visibility,
                "start": start,
                "stop": stop,
                "step": 1,
                "face": face,
            },
        )
    finally:
        await anna.close()

    assert (reply.type, reply.body.get("why")) == (
        "roll_refused",
        "That face isn't on the die: nothing was drawn.",
    )


async def test_a_refused_first_face_leaves_no_roll_open(table: Table) -> None:
    anna = await table.seat("Anna")
    try:
        with pytest.raises(RollRefused):
            await anna.form_die(PUBLIC, 0, 10, face=12)
        drawn = await anna.form_die(PUBLIC, 0, 10)  # a fresh roll, the host's
    finally:
        await anna.close()

    assert drawn in range(10)


@pytest.mark.parametrize("faces", [" 7", "+7", "٧", "7,"])
async def test_faces_are_only_plain_digits(table: Table, faces: str) -> None:
    anna = await table.seat("Anna")
    try:
        reply = await anna.request("roll", _roll_body(faces))
    finally:
        await anna.close()

    assert reply.body.get("why") == "Faces are whole numbers, separated by commas."


async def test_the_storyguides_own_seat_enters_a_blind_roll(table: Table) -> None:
    number = _request(table, chronicle.BLIND)
    table.saga.sessions[0].storyguide_id = table.id_of("Bea")  # handed over
    storage.save_saga(table.saga)
    bea = await table.seat("Bea")
    try:
        answered = await bea.answer(number, "brigit", False, (4,))
    finally:
        await bea.close()

    entry = next(e for e in _entries(table) if e.number == answered)
    assert entry.body["faces"] == [4]
    assert entry.body["entered_by"] == "Bea"


async def test_a_form_roll_takes_faces_with_every_die_or_none(table: Table) -> None:
    anna = await table.seat("Anna")
    try:
        await anna.form_die(PUBLIC, 0, 10)  # the host's dice
        with pytest.raises(RollRefused) as late:
            await anna.form_die(PUBLIC, 0, 10, face=4)
    finally:
        await anna.close()
    bea_roll = table_rolls.Opening("Cast a Power", "brigit", chronicle.PUBLIC)
    bea = await table.seat("Bea")
    try:
        await bea.form_die(bea_roll, 0, 10, face=4)  # entered
        with pytest.raises(RollRefused) as missing:
            await bea.form_die(bea_roll, 0, 10)
    finally:
        await bea.close()

    assert late.value.why == "The host draws this roll's dice: send no face."
    assert missing.value.why == "Each of this roll's dice is entered: send its face."


# -- taken --


async def test_a_seats_entered_face_is_marked_entered_by_its_player(
    table: Table,
) -> None:
    number = _request(table)
    anna = await table.seat("Anna")
    try:
        rolled = await anna.roll(SIMPLE, (7,))
        answered = await anna.answer(number, "aelfric", False, (1, 4))
        diced = await anna.roll_dice(chronicle.DiceRequest(2, 6, 1), (3, 5))
    finally:
        await anna.close()

    by_number = {e.number: e for e in _entries(table)}
    assert by_number[rolled].body["faces"] == [7]
    assert by_number[rolled].body["entered_by"] == "Anna"
    assert by_number[answered].body["faces"] == [1, 4]
    assert by_number[answered].body["entered_by"] == "Anna"
    assert by_number[answered].body["request"] == number
    assert by_number[diced].body["faces"] == [3, 5]
    assert by_number[diced].body["entered_by"] == "Anna"


async def test_a_seats_entered_form_roll_is_its_faces_marked_by_its_player(
    table: Table,
) -> None:
    anna = await table.seat("Anna")
    try:
        faces = [
            await anna.form_die(PUBLIC, 0, 10, face=6),
            await anna.form_die(PUBLIC, 0, 10, face=2),
        ]
        number = await anna.form_done(["Cast a Power: it works."])
    finally:
        await anna.close()

    entry = next(e for e in _entries(table) if e.number == number)
    assert faces == [6, 2]
    assert entry.body["faces"] == [6, 2]
    assert entry.body["entered_by"] == "Anna"


# -- the seat's side: its Table sends what its person typed --


async def _seat_session(table: Table) -> SeatSession:
    async with await table.seat("Anna"):
        pass  # approved, and its credential kept
    seat = SeatSession(
        f"ws://127.0.0.1:{table.port}{PATH}", table.pin, table.vaults["Anna"]
    )
    await asyncio.to_thread(seat.connect)
    await asyncio.to_thread(seat.sign_in, PASSCODE)
    return seat


async def test_a_seats_form_entered_there_sends_its_faces(table: Table) -> None:
    seat = await _seat_session(table)
    try:
        roll = seat.open_form_roll(PUBLIC, entered_dice.EnteringDice((1, 4, 0)))

        def work() -> tuple[int, int, str | None]:
            stress = dice.stress_die(roll.dice, 1)  # 1 doubles, then 4
            return stress.value, dice.simple_die(roll.dice), roll.finish(["It works."])

        value, simple, refused = await asyncio.to_thread(work)
    finally:
        await asyncio.to_thread(seat.close)

    [entry] = [e for e in _entries(table) if e.kind == chronicle.FORM_ROLL]
    assert (value, simple, refused) == (8, 10, None)  # a 0 reads as 10
    assert entry.body["faces"] == [1, 4, 0]
    assert entry.body["entered_by"] == "Anna"


async def test_a_seats_answer_sends_the_faces_typed_there(table: Table) -> None:
    number = _request(table)
    seat = await _seat_session(table)
    try:
        held = chronicle.SeatChronicle()
        refused = await asyncio.to_thread(
            seat.table(held).answer, number, "aelfric", False, (6,)
        )
    finally:
        await asyncio.to_thread(seat.close)

    [answer] = _answers(table, number)
    assert refused is None
    assert answer.body["faces"] == [6]
    assert answer.body["entered_by"] == "Anna"


def _asks_nothing(question: Question) -> object:
    raise AssertionError(f"nothing to ask, asked {question}")


async def test_a_blind_roll_never_asks_a_players_seat_for_its_dice(
    table: Table,
) -> None:
    table.saga.who_rolls = entered_dice.EVERY_DIE
    storage.save_saga(table.saga)
    number = _request(table, chronicle.BLIND)
    book = chronicle.read(table.saga, table.saga.sessions[0])
    seat = await _seat_session(table)
    try:
        sent = seat.table(book)
        command = roll_request.answer_roll(
            book,
            table.saga,
            table.saga.sessions[0],
            number,
            "aelfric",
            table.id_of("Anna"),
            specialty=False,
            submit=lambda faces: sent.answer(number, "aelfric", False, faces),
        )
        found = await asyncio.to_thread(drive, command, _asks_nothing)
    finally:
        await asyncio.to_thread(seat.close)

    [answer] = _answers(table, number)
    assert found == Finished([])  # no die asked: the host drew it
    assert "entered_by" not in answer.body


async def test_a_seat_speaking_protocol_4_is_told_to_update(table: Table) -> None:
    async with await table.client() as client:
        reply = await client.request("hello", {"protocol": 4})

    assert reply.type == protocol.UPDATE
