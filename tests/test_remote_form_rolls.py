"""A Table roll made from a form at a Remote seat, over real connections
(remote/events.py, table_rolls.py; ADR 0018 as amended): the seat works
the form's rule, but each die it asks for is drawn by the host, one at a
time, and recorded there; the seat sends back only the form's result
line. A seat that drops or cancels after drawing leaves its dice.

Pattern: Remote Proxy. The seat's die source looks like any other; each
face comes from the host."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Iterator

import pytest
import pytest_asyncio
from test_remote_events import PASSCODE, Faces, Table

from ars_magica_manager import (
    chronicle,
    storage,
    table_rolls,
    table_rules,
    warping_response,
)
from ars_magica_manager.models import Covenant, KnownSpell, Spell
from ars_magica_manager.remote import protocol
from ars_magica_manager.remote.client import RollRefused
from ars_magica_manager.remote.events import DICE_PER_MINUTE
from ars_magica_manager.remote.host import PATH
from ars_magica_manager.remote.seat_session import SeatSession
from ars_magica_manager.rules import body, dice, options

PUBLIC = table_rolls.Opening("Cast a Power", "aelfric", chronicle.PUBLIC)
SPELL = table_rolls.Opening("Cast a Spell", "aelfric", chronicle.PUBLIC)
RITUAL = table_rolls.Opening("Cast a Ritual", "aelfric", chronicle.PUBLIC)


@pytest.fixture(autouse=True)
def host_faces() -> Iterator[None]:
    """The host's dice show 1, 4, 0, 7, ... in turn."""
    table_rolls.host_source = lambda: Faces(1, 4, 0, 7, 3, 3, 3, 3, 3, 3)
    yield
    table_rolls.host_source = table_rolls.system_source


@pytest_asyncio.fixture
async def table() -> AsyncIterator[Table]:
    found = Table()
    found.port = await found.host.start()
    yield found
    await found.host.stop()


def _form_rolls(table: Table) -> list[chronicle.Entry]:
    book = chronicle.Chronicle(table.book.path, [])
    book.refresh()
    return [e for e in book.entries if e.kind == chronicle.FORM_ROLL]


async def _settled(table: Table, count: int) -> list[chronicle.Entry]:
    """The form rolls on file, once `count` are (the host writes a
    dropped seat's after the connection closes)."""
    for _ in range(100):
        found = _form_rolls(table)
        if len(found) >= count:
            return found
        await asyncio.sleep(0.02)
    return _form_rolls(table)


async def test_each_die_is_drawn_by_the_host_and_written_with_the_result(
    table: Table,
) -> None:
    seat = await table.seat("Anna")
    try:
        faces = [await seat.form_die(PUBLIC, 0, 10) for _ in range(2)]
        number = await seat.form_done(["Cast a Power: 8 against 6, it works."])
    finally:
        await seat.close()

    [entry] = _form_rolls(table)
    assert faces == [1, 4]
    assert entry.number == number
    assert entry.author == table.id_of("Anna")
    assert entry.audience == chronicle.table()
    assert entry.body["form"] == "Cast a Power"
    assert entry.body["faces"] == [1, 4]
    assert entry.body["lines"] == ["Cast a Power: 8 against 6, it works."]
    assert not entry.body["cancelled"]


async def test_a_seats_spell_effects_wait_for_the_storyguide_worded_by_the_host(
    table: Table,
) -> None:
    table.saga.rule_options = {options.CONFIRM_SPELL_EFFECTS: False}
    storage.save_saga(table.saga)
    sent: chronicle.FormRollKept = {
        "target": "aelfric",
        "pending": [{"wound": "", "fatigue": 1, "text": "is unharmed"}],
    }
    seat = await table.seat("Anna")
    try:
        await seat.form_die(SPELL, 0, 10)
        await seat.form_done(["Cast a Spell: it works."], sent)
    finally:
        await seat.close()

    [entry] = _form_rolls(table)
    assert entry.body["target"] == "aelfric"
    assert entry.body["pending"] == [
        {"wound": "", "fatigue": 1, "text": "loses 1 Fatigue level"}
    ]
    assert "applied" not in entry.body


async def test_a_seats_spell_effects_out_of_shape_cancel_the_roll(
    table: Table,
) -> None:
    sent: chronicle.FormRollKept = {
        "target": "aelfric",
        "pending": [{"wound": "mortal", "fatigue": 0, "text": ""}],
    }
    seat = await table.seat("Anna")
    try:
        await seat.form_die(SPELL, 0, 10)
        with pytest.raises(RollRefused) as refused:
            await seat.form_done(["Cast a Spell: it works."], sent)
    finally:
        await seat.close()

    assert refused.value.why == "A spell's effect names no wound."
    [entry] = _form_rolls(table)
    assert entry.body["cancelled"]


async def test_only_a_spell_s_roll_keeps_effects_from_a_seat(table: Table) -> None:
    sent: chronicle.FormRollKept = {
        "target": "aelfric",
        "pending": [{"wound": "dead", "fatigue": 0, "text": "is killed"}],
    }
    seat = await table.seat("Anna")
    try:
        await seat.form_die(PUBLIC, 0, 10)
        with pytest.raises(RollRefused) as refused:
            await seat.form_done(["Cast a Power: it works."], sent)
    finally:
        await seat.close()

    assert refused.value.why == "Only a spell's roll keeps effects."
    [entry] = _form_rolls(table)
    assert entry.body["cancelled"]


async def test_a_seat_opens_no_twilight_for_a_character_another_plays(
    table: Table,
) -> None:
    """A botch's second roll, Wizard's Twilight, is a form roll like any:
    the host refuses it for a character the seat's Player doesn't play."""
    twilight = table_rolls.Opening(warping_response.ROLL, "brigit", chronicle.PUBLIC)
    seat = await table.seat("Anna")
    try:
        with pytest.raises(RollRefused) as refused:
            await seat.form_die(twilight, 0, 10)
    finally:
        await seat.close()

    assert refused.value.why == table_rules.NOT_YOURS_TO_ROLL
    assert _form_rolls(table) == []


async def test_a_seats_aegis_waits_on_its_roll_worded_by_the_host(
    table: Table,
) -> None:
    table.saga.covenants = [Covenant(id="keep", saga_id=table.saga.id, name="Keep")]
    table.saga.spells = [
        Spell("aegis20", "Aegis of the Hearth (20)", "Rego", "Vim", 20, ritual=True)
    ]
    aelfric = table.saga.character("aelfric")
    assert aelfric is not None
    aelfric.spells_known = [KnownSpell("aegis20")]
    storage.save_saga(table.saga)
    # The seat says nothing of the level or the date: the host fills them.
    sent: chronicle.FormRollKept = {
        "target": "aelfric",
        "aegis": {
            "covenant": "keep",
            "level": 99,
            "penetration": 12,
            "year": 1,
            "season": "Summer",
            "participants": ["brigit"],
            "spell_id": "aegis20",
        },
    }
    seat = await table.seat("Anna")
    try:
        await seat.form_die(RITUAL, 0, 10)
        await seat.form_done(["Cast a Ritual: it is cast."], sent)
    finally:
        await seat.close()

    [entry] = _form_rolls(table)
    assert entry.body["aegis"]["level"] == 20
    assert entry.body["aegis"]["penetration"] == 12
    assert entry.body["aegis"]["participants"] == ["aelfric", "brigit"]
    assert storage.load_saga(table.saga.id).covenants[0].aegis_of_the_hearth == 0


async def test_a_die_of_any_size_is_drawn_within_its_range(table: Table) -> None:
    table_rolls.host_source = table_rolls.system_source
    seat = await table.seat("Anna")
    try:
        faces = [await seat.form_die(PUBLIC, 1, 7) for _ in range(20)]
        await seat.form_done([])
    finally:
        await seat.close()

    assert all(1 <= face <= 6 for face in faces)
    assert _form_rolls(table)[0].body["faces"] == faces


async def test_a_seat_that_cancels_after_drawing_leaves_its_dice(
    table: Table,
) -> None:
    seat = await table.seat("Anna")
    try:
        await seat.form_die(PUBLIC, 0, 10)
        await seat.form_cancel()
    finally:
        await seat.close()

    [entry] = _form_rolls(table)
    assert entry.body["faces"] == [1]
    assert entry.body["cancelled"]


async def test_a_seat_that_drops_after_drawing_leaves_its_dice(table: Table) -> None:
    seat = await table.seat("Anna")
    await seat.form_die(PUBLIC, 0, 10)
    await seat.form_die(PUBLIC, 0, 10)
    await seat.close()

    [entry] = await _settled(table, 1)
    assert entry.body["faces"] == [1, 4]
    assert entry.body["cancelled"]


async def test_a_seat_cannot_finish_a_roll_it_never_drew_for(table: Table) -> None:
    seat = await table.seat("Anna")
    try:
        with pytest.raises(RollRefused) as refused:
            await seat.form_done(["Nothing was rolled."])
    finally:
        await seat.close()

    assert refused.value.why == "No dice were drawn for that roll."
    assert _form_rolls(table) == []


async def test_a_player_cannot_draw_a_blind_form_roll(table: Table) -> None:
    blind = table_rolls.Opening("Cast a Power", "aelfric", chronicle.BLIND)
    seat = await table.seat("Anna")
    try:
        with pytest.raises(RollRefused) as refused:
            await seat.form_die(blind, 0, 10)
    finally:
        await seat.close()

    assert refused.value.why == "Only the Session's storyguide rolls Blind."


def _incapacitated(table: Table, character_id: str) -> None:
    character = table.saga.character(character_id)
    assert character is not None
    body.add_wounds(character.wounds, heavy=0, incapacitating=2)
    storage.save_saga(table.saga)


HARM = table_rolls.Opening(
    "Take Harm: Aelfric", "aelfric", chronicle.PUBLIC, suffered=True
)


async def test_a_seat_draws_no_action_s_dice_for_its_incapacitated_character(
    table: Table,
) -> None:
    _incapacitated(table, "aelfric")
    seat = await table.seat("Anna")
    try:
        with pytest.raises(RollRefused) as refused:
            await seat.form_die(PUBLIC, 0, 10)
    finally:
        await seat.close()

    assert refused.value.why == "Aelfric is Incapacitated: no actions."


async def test_a_seat_takes_harm_on_its_own_incapacitated_character(
    table: Table,
) -> None:
    """Harm falls on anyone, in any state (DE pp. 405, 407): a roll the
    character suffers is made whether or not they can act."""
    _incapacitated(table, "aelfric")
    seat = await table.seat("Anna")
    try:
        face = await seat.form_die(HARM, 0, 10)
        await seat.form_done(["Aelfric takes a Light Wound."])
    finally:
        await seat.close()

    [entry] = _form_rolls(table)
    assert face == 1
    assert entry.body["character_id"] == "aelfric"
    assert entry.body["lines"] == ["Aelfric takes a Light Wound."]


@pytest.mark.parametrize("incapacitated", [False, True])
async def test_a_seat_takes_no_harm_on_a_character_another_plays(
    table: Table, incapacitated: bool
) -> None:
    if incapacitated:
        _incapacitated(table, "brigit")
    harm = table_rolls.Opening(
        "Take Harm: Brigit", "brigit", chronicle.PUBLIC, suffered=True
    )
    seat = await table.seat("Anna")
    try:
        with pytest.raises(RollRefused) as refused:
            await seat.form_die(harm, 0, 10)
    finally:
        await seat.close()

    assert refused.value.why == table_rules.NOT_YOURS_TO_ROLL
    assert _form_rolls(table) == []


async def test_a_suffered_flag_that_is_not_true_or_false_is_refused(
    table: Table,
) -> None:
    """Shape-checked before the rule reads it (ADR 0012): "yes" is not
    true, and draws no die."""
    _incapacitated(table, "aelfric")
    seat = await table.seat("Anna")
    try:
        reply = await seat.request(
            "form_die",
            {
                "form": "Take Harm: Aelfric",
                "character_id": "aelfric",
                "visibility": chronicle.PUBLIC,
                "suffered": "yes",
                "start": 0,
                "stop": 10,
                "step": 1,
            },
        )
    finally:
        await seat.close()

    assert reply.type not in ("die", "roll_refused")
    assert _form_rolls(table) == []


async def test_no_die_is_drawn_without_a_session_under_way(table: Table) -> None:
    chronicle.end(
        table.saga,
        table.saga.sessions[0],
        by=chronicle.storyguide_of(table.saga.sessions[0]),
    )
    storage.save_saga(table.saga)
    seat = await table.seat("Anna")
    try:
        with pytest.raises(RollRefused) as refused:
            await seat.form_die(PUBLIC, 0, 10)
    finally:
        await seat.close()

    assert refused.value.why == "No Session is under way."


async def test_dice_are_limited_per_seat(table: Table) -> None:
    table_rolls.host_source = table_rolls.system_source
    seat = await table.seat("Anna")
    try:
        for _ in range(DICE_PER_MINUTE):
            await seat.form_die(PUBLIC, 0, 10)
        with pytest.raises(RollRefused) as refused:
            await seat.form_die(PUBLIC, 0, 10)
        await seat.form_done([])
    finally:
        await seat.close()

    assert refused.value.why == "Too many dice: wait a minute."


# -- the storyguide's secret die against an invocation (RoP: The Divine p. 87) --

INVOKE = table_rolls.Opening("Invoke a Saint: Aelfric", "aelfric", chronicle.PUBLIC)


async def test_a_seats_invocation_hears_only_whether_it_is_heard(
    table: Table,
) -> None:
    seat = await table.seat("Anna")
    try:
        await seat.form_die(INVOKE, 0, 10)
        reply = await seat.request("form_secret", {"rolled": 12})
        await seat.form_done(["Simple die 1, +11 = 12 against the secret die."])
    finally:
        await seat.close()

    assert (reply.type, reply.body) == ("secret", {"heard": False})
    [theirs, secret] = _form_rolls(table)  # written after the roll it answers
    assert theirs.body["faces"] == [1]
    assert secret.body["faces"] == [1]  # each roll opens the host's dice anew
    assert secret.body["lines"] == ["12 against 15 + Simple die 1 = 16: not heard."]
    assert secret.author == chronicle.storyguide_of(table.saga.sessions[0])
    assert secret.audience != chronicle.table()


async def test_a_dropped_invocation_keeps_its_secret_die_cancelled(
    table: Table,
) -> None:
    """No Blind roll says a saint answered an invocation that never was."""
    seat = await table.seat("Anna")
    try:
        await seat.form_die(INVOKE, 0, 10)
        await seat.form_secret(30)
    finally:
        await seat.close()

    entries = await _settled(table, 2)
    assert [e.body["cancelled"] for e in entries] == [True, True]
    assert entries[1].body["lines"] == []


async def test_a_seat_asks_no_secret_die_before_its_roll_is_open(table: Table) -> None:
    seat = await table.seat("Anna")
    try:
        with pytest.raises(RollRefused) as refused:
            await seat.form_secret(12)
    finally:
        await seat.close()

    assert refused.value.why == "No dice were drawn for that roll."
    assert _form_rolls(table) == []


async def test_a_seat_asks_no_secret_die_against_a_roll_not_an_invocation(
    table: Table,
) -> None:
    """Only a saint's invocation or baraka has one (RoP: The Divine pp. 87,
    103): no Blind roll of the storyguide's against a Power cast."""
    seat = await table.seat("Anna")
    try:
        await seat.form_die(PUBLIC, 0, 10)
        with pytest.raises(RollRefused) as refused:
            await seat.form_secret(30)
        await seat.form_done([])
    finally:
        await seat.close()

    assert refused.value.why == "That roll has no secret die: it invokes no saint."
    assert len(_form_rolls(table)) == 1


async def test_a_seat_asks_one_secret_die_to_a_roll(table: Table) -> None:
    seat = await table.seat("Anna")
    try:
        await seat.form_die(INVOKE, 0, 10)
        await seat.form_secret(12)
        with pytest.raises(RollRefused) as refused:
            await seat.form_secret(30)
        await seat.form_done([])
    finally:
        await seat.close()

    assert refused.value.why == "This roll has had its storyguide's die."
    assert len(_form_rolls(table)) == 2


@pytest.mark.parametrize("rolled", [10**6, "12", None])
async def test_a_secret_total_out_of_shape_is_refused(
    table: Table, rolled: object
) -> None:
    """Shape-checked before the rule reads it (ADR 0012): no die drawn."""
    seat = await table.seat("Anna")
    try:
        await seat.form_die(INVOKE, 0, 10)
        reply = await seat.request("form_secret", {"rolled": rolled})
        await seat.form_done([])
    finally:
        await seat.close()

    assert reply.type not in ("secret", "roll_refused")
    assert [e.body["faces"] for e in _form_rolls(table)] == [[1]]


async def test_secret_dice_count_toward_the_seats_dice(table: Table) -> None:
    table_rolls.host_source = table_rolls.system_source
    seat = await table.seat("Anna")
    try:
        for _ in range(DICE_PER_MINUTE):
            await seat.form_die(INVOKE, 0, 10)
        with pytest.raises(RollRefused) as refused:
            await seat.form_secret(12)
        await seat.form_done([])
    finally:
        await seat.close()

    assert refused.value.why == "Too many dice: wait a minute."


# -- the seat's side: its form takes the host's dice --


async def _seat_session(table: Table) -> SeatSession:
    async with await table.seat("Anna"):
        pass  # approved, and its credential kept
    seat = SeatSession(
        f"ws://127.0.0.1:{table.port}{PATH}", table.pin, table.vaults["Anna"]
    )
    await asyncio.to_thread(seat.connect)
    await asyncio.to_thread(seat.sign_in, PASSCODE)
    return seat


async def test_a_seats_form_takes_the_hosts_dice_as_its_own(table: Table) -> None:
    seat = await _seat_session(table)
    try:
        roll = seat.open_form_roll(PUBLIC)

        def work() -> tuple[int, int, str | None]:
            stress = dice.stress_die(roll.dice, 1)  # 1 doubles, then 4
            return stress.value, dice.simple_die(roll.dice), roll.finish(["It works."])

        value, simple, refused = await asyncio.to_thread(work)
    finally:
        await asyncio.to_thread(seat.close)

    [entry] = _form_rolls(table)
    assert (value, simple, refused) == (8, 10, None)  # a 0 reads as 10
    assert entry.body["faces"] == [1, 4, 0]
    assert entry.body["lines"] == ["It works."]


async def test_a_seats_invocation_takes_the_hosts_secret_die(table: Table) -> None:
    seat = await _seat_session(table)
    try:
        roll = seat.open_form_roll(INVOKE)

        def work() -> tuple[int, bool, str | None]:
            die = dice.simple_die(roll.dice)
            return die, roll.secret_invocation(30), roll.finish(["Heard."])

        die, heard, refused = await asyncio.to_thread(work)
    finally:
        await asyncio.to_thread(seat.close)

    assert (die, heard, refused) == (1, True, None)  # 30 against 15 + 1
    assert [e.body["faces"] for e in _form_rolls(table)] == [[1], [1]]


async def test_a_seat_that_cant_reach_the_host_rolls_nothing(table: Table) -> None:
    seat = await _seat_session(table)
    seat.url = f"ws://127.0.0.1:1{PATH}"  # nothing listens there
    try:
        roll = seat.open_form_roll(PUBLIC)
        with pytest.raises(table_rolls.DiceUnavailable, match="can't be reached"):
            await asyncio.to_thread(roll.dice.randrange, 10)
    finally:
        await asyncio.to_thread(seat.close)


async def test_a_seat_speaking_protocol_2_is_told_to_update(table: Table) -> None:
    async with await table.client() as client:
        reply = await client.request("hello", {"protocol": 2})

    assert reply.type == protocol.UPDATE


async def test_a_seat_cannot_send_the_points_its_twilight_rolls_against(
    table: Table,
) -> None:
    """The Wizard's Twilight roll's opening has no field for Warping Points
    (docs/threat-model-remote-seats.md): a seat that sends some anyway is
    refused by the message's shape, and draws no die."""
    seat = await table.seat("Anna")
    try:
        reply = await seat.request(
            "form_die",
            {
                "form": warping_response.ROLL,
                "character_id": "aelfric",
                "visibility": chronicle.PUBLIC,
                "suffered": True,
                "points": 2,
                "start": 0,
                "stop": 10,
                "step": 1,
            },
        )
    finally:
        await seat.close()

    assert reply.type not in ("die", "roll_refused")
    assert _form_rolls(table) == []
