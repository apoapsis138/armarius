"""What the host does with each message a Remote seat sends through its
session (seat_session.py), against a real listener: the ones it takes,
the ones a seat may not send (a Player's seat asking what only a
storyguide's may), and malformed ones, which get the one refusal
(docs/threat-model-remote-seats.md)."""

from __future__ import annotations

import asyncio
import random
from collections.abc import AsyncIterator
from dataclasses import asdict

import pytest
import pytest_asyncio
from test_remote_records import Hosted
from test_seat_session import PASSCODE, _joined, _off, _storyguide
from test_seat_view import hidden_saga

from ars_magica_manager import (
    chronicle,
    entered_dice,
    handout_arrangement,
    players,
    presence,
    storage,
    table_rolls,
    viewing,
)
from ars_magica_manager.models import Casting, Character, Handout, Session
from ars_magica_manager.remote import audit
from ars_magica_manager.remote.audit import AuditLog, audit_path
from ars_magica_manager.remote.client import SignInError, UnreadableReply
from ars_magica_manager.remote.limits import Limits
from ars_magica_manager.remote.protocol import REFUSED_TYPE, Body, Reply
from ars_magica_manager.remote.seat_session import SeatEnded, SeatFormRoll, SeatSession
from ars_magica_manager.remote.words import host_words, two_lines
from ars_magica_manager.saga_delta import saga_delta
from ars_magica_manager.saga_store import NotSaved

NEW_PASSCODE = "another passcode, also long"


@pytest_asyncio.fixture
async def hosted() -> AsyncIterator[Hosted]:
    saga = hidden_saga()
    anna = players.find(saga, "Anna")
    assert anna is not None
    saga.characters[0].background.player_ids = [anna.id]
    saga.characters.append(Character(id="other", name="Bertrand", type="magus"))
    saga.handouts.append(Handout(id="letter", title="A letter", owner=anna.id))
    # A Session under way, as a form roll at the table needs.
    saga.sessions.append(
        Session(
            "tonight",
            castings=[Casting(player_id=anna.id, character_id=saga.characters[0].id)],
        )
    )
    chronicle.begin(saga, saga.sessions[-1], by=viewing.HOST)
    hosted = Hosted(saga)
    hosted.port = await hosted.host.start()
    yield hosted
    await hosted.host.stop()


# -- joining and the passcode --


async def test_the_host_words_are_the_pins_six_words(hosted: Hosted) -> None:
    session = await _joined(hosted)
    try:
        assert session.host_words() == two_lines(host_words(hosted.pin))
        assert len(session.host_words().split()) == 6
    finally:
        await _off(session.close)


async def test_a_changed_passcode_is_the_one_a_reconnect_uses(hosted: Hosted) -> None:
    session = await _joined(hosted)
    try:
        await _off(session.change_passcode, PASSCODE, NEW_PASSCODE)
        await _off(session.close_connection)
        assert await _off(session.reconnect) == "Anna"
        # The old passcode no longer signs in; the new one does.
        await _off(session.connect)
        with pytest.raises(SignInError):
            await _off(session.sign_in, PASSCODE)
        await _off(session.connect)
        assert await _off(session.sign_in, NEW_PASSCODE) == "Anna"
    finally:
        await _off(session.close)


async def test_a_new_passcode_too_short_is_refused_before_the_host_hears(
    hosted: Hosted,
) -> None:
    session = await _joined(hosted)
    try:
        with pytest.raises(ValueError):
            await _off(session.change_passcode, PASSCODE, "short")
        await _off(session.close_connection)
        assert await _off(session.reconnect) == "Anna"
    finally:
        await _off(session.close)


async def test_a_wrong_old_passcode_changes_nothing(hosted: Hosted) -> None:
    session = await _joined(hosted)
    try:
        with pytest.raises(SignInError):
            await _off(session.change_passcode, "not the passcode at all", NEW_PASSCODE)
        await _off(session.connect)
        assert await _off(session.sign_in, PASSCODE) == "Anna"
    finally:
        await _off(session.close)


async def test_a_forgotten_passcode_is_asked_for_from_the_seat(hosted: Hosted) -> None:
    session = await _joined(hosted)
    try:
        await _off(session.ask_reset)
        assert [d.player_id for d in hosted.devices.resets()] == [hosted.anna.id]
    finally:
        await _off(session.close)


async def test_a_revoked_seat_cant_ask_for_a_passcode(hosted: Hosted) -> None:
    session = await _joined(hosted)
    try:
        [device] = [d for d in hosted.devices.devices() if not d.ended]
        hosted.devices.revoke(device.id)
        with pytest.raises(SeatEnded):
            await _off(session.ask_reset)
        assert hosted.devices.resets() == []
    finally:
        await _off(session.close)


async def test_leaving_the_game_forgets_the_seat(hosted: Hosted) -> None:
    session = await _joined(hosted)
    try:
        assert session.has_credential()
        session.forget_seat()
        assert not session.has_credential()
    finally:
        await _off(session.close)


# -- what only a storyguide's seat may send --


async def test_a_storyguides_whole_saga_change_is_kept(hosted: Hosted) -> None:
    _storyguide(hosted)
    session = await _joined(hosted)
    try:
        saga = (await _off(session.read))[1]
        assert saga is not None
        before = asdict(saga)
        saga.characters[0].name = "Renamed from the seat"
        changed, now = saga_delta(before, asdict(saga))
        assert await _off(session.send_saga, changed, now) == []
        assert (
            storage.load_saga(hosted.saga.id).characters[0].name
            == "Renamed from the seat"
        )
    finally:
        await _off(session.close)


async def test_a_players_whole_saga_change_is_refused(hosted: Hosted) -> None:
    session = await _joined(hosted)
    try:
        saga = (await _off(session.read))[1]
        assert saga is not None
        before = asdict(saga)
        saga.characters[0].name = "Not a Player's to send"
        changed, now = saga_delta(before, asdict(saga))
        with pytest.raises(NotSaved):
            await _off(session.send_saga, changed, now)
        assert storage.load_saga(hosted.saga.id).characters[0].name != (
            "Not a Player's to send"
        )
    finally:
        await _off(session.close)


async def test_a_storyguide_asks_what_can_be_undone(hosted: Hosted) -> None:
    _storyguide(hosted)
    session = await _joined(hosted)
    try:
        # No season advanced on this saga: nothing to undo, nothing undone.
        assert await _off(session.undo_offer) is None
        assert await _off(session.undo_season, "Spring 1220") == ""
    finally:
        await _off(session.close)


async def test_a_players_seat_may_not_undo_a_season(hosted: Hosted) -> None:
    session = await _joined(hosted)
    try:
        with pytest.raises(UnreadableReply):
            await _off(session.undo_offer)
        await _off(session.reconnect)
        with pytest.raises(UnreadableReply):
            await _off(session.undo_season, "Spring 1220")
    finally:
        await _off(session.close)


async def test_a_storyguides_switch_is_noted_and_a_players_refused(
    hosted: Hosted,
) -> None:
    _storyguide(hosted)
    session = await _joined(hosted)
    try:
        await _off(lambda: session.switched(playing=True))
        await _off(lambda: session.switched(playing=False))
    finally:
        await _off(session.close)
    noted = [e.event for e in AuditLog(audit_path(hosted.saga.name)).entries()]
    assert noted[-2:] == [audit.SWITCHED_TO_PLAYING, audit.SWITCHED_TO_STORYGUIDE]
    hosted.anna.role = players.PLAYER
    storage.save_saga(hosted.saga)
    player = await _joined(hosted)
    try:
        with pytest.raises(UnreadableReply):
            await _off(lambda: player.switched(playing=True))
    finally:
        await _off(player.close)
    after = [e.event for e in AuditLog(audit_path(hosted.saga.name)).entries()]
    assert after.count(audit.SWITCHED_TO_PLAYING) == 1


# -- presence and Handouts --


async def test_a_seat_says_what_it_has_open(hosted: Hosted) -> None:
    session = await _joined(hosted)
    try:
        record = f"characters:{hosted.saga.characters[0].id}"
        assert await _off(session.here, record) == []
        # The storyguide's window, on the same record, sees Anna there.
        saga_id = hosted.saga.id
        assert presence.others_on("storyguide", saga_id, record) == ["Anna"]
        assert await _off(session.here, "") == []
        assert presence.others_on("storyguide", saga_id, record) == []
    finally:
        await _off(session.close)


async def test_a_seat_reads_and_arranges_only_its_own_handouts(
    hosted: Hosted,
) -> None:
    session = await _joined(hosted)
    table = session.table(chronicle.SeatChronicle())
    try:
        mine = await _off(table.arrangement, hosted.anna.id)
        assert isinstance(mine, handout_arrangement.Arrangement)
        assert mine.places == []
        assert (
            await _off(table.arrangement, "someone-else")
            == handout_arrangement.NOT_YOURS
        )
        call = handout_arrangement.Arrange("nothing:shown", pinned=True)
        assert (
            await _off(table.arrange, "someone-else", call)
            == handout_arrangement.NOT_YOURS
        )
        # A Handout not on this Player's list: refused, with the reason.
        assert await _off(table.arrange, hosted.anna.id, call) is not None
    finally:
        await _off(session.close)


async def test_a_seat_arranges_a_handout_on_its_list(hosted: Hosted) -> None:
    keys = sorted(handout_arrangement.listed_keys(hosted.saga, hosted.anna.id))
    assert keys, "the saga gives Anna a Handout"
    session = await _joined(hosted)
    table = session.table(chronicle.SeatChronicle())
    try:
        call = handout_arrangement.Arrange(keys[0], title="Mine", pinned=True)
        assert await _off(table.arrange, hosted.anna.id, call) is None
        kept = await _off(table.arrangement, hosted.anna.id)
        assert isinstance(kept, handout_arrangement.Arrangement)
        assert kept.place(keys[0]).title == "Mine"
        assert kept.place(keys[0]).pinned
    finally:
        await _off(session.close)


# -- the table at a seat --


async def test_the_seats_table_holds_its_chronicle_and_pictures(
    hosted: Hosted,
) -> None:
    session = await _joined(hosted)
    held = chronicle.SeatChronicle()
    table = session.table(held)
    try:
        assert table.held() is held
        assert not table.picture_coming("portraits", "nobody.png")
    finally:
        await _off(session.close)


def _opening(hosted: Hosted) -> table_rolls.Opening:
    return table_rolls.Opening(
        "Cast a Power", hosted.saga.characters[0].id, chronicle.PUBLIC
    )


async def test_a_form_roll_cancelled_before_a_die_sends_nothing(
    hosted: Hosted,
) -> None:
    session = await _joined(hosted)
    try:
        roll = session.table(chronicle.SeatChronicle()).open_form_roll(_opening(hosted))
        assert isinstance(roll, SeatFormRoll)
        roll.cancel()
    finally:
        await _off(session.close)
    assert _form_rolls(hosted) == []


async def test_a_form_roll_cancelled_after_its_dice_is_written_as_cancelled(
    hosted: Hosted,
) -> None:
    session = await _joined(hosted)
    try:
        roll = session.table(chronicle.SeatChronicle()).open_form_roll(_opening(hosted))
        face = await _off(roll.dice.randint, 1, 10)
        assert 1 <= face <= 10
        await _off(roll.cancel)
        # Closed with the cancel: nothing is left to finish.
        assert await _off(roll.finish, ["Cast a Power: it works."]) is None
    finally:
        await _off(session.close)
    [entry] = await _settled(hosted)
    assert entry.body["cancelled"]


def _form_rolls(hosted: Hosted) -> list[chronicle.Entry]:
    """The form rolls in tonight's Chronicle, as the host wrote them."""
    book = chronicle.Chronicle(
        chronicle.path_of(hosted.saga, hosted.saga.sessions[-1]), []
    )
    book.refresh()
    return [e for e in book.entries if e.kind == chronicle.FORM_ROLL]


async def _settled(hosted: Hosted) -> list[chronicle.Entry]:
    """The form rolls once one is on file (the host may write a cancelled
    roll as its connection closes)."""
    for _ in range(100):
        if found := _form_rolls(hosted):
            return found
        await asyncio.sleep(0.02)
    return _form_rolls(hosted)


async def test_entered_faces_are_the_ones_sent_for_the_host_to_write(
    hosted: Hosted,
) -> None:
    hosted.saga.who_rolls = entered_dice.ALLOWED
    storage.save_saga(hosted.saga)
    session = await _joined(hosted)
    roll = session.open_form_roll(_opening(hosted), entered=random.Random(3))
    try:
        roll.dice.rolling("Cast a Power")
        # A ten-sided die, its faces 0 to 9 (as the host knows dice).
        expected = random.Random(3).randrange(0, 10)
        assert await _off(roll.dice.randint, 0, 9) == expected
    finally:
        await _off(roll.cancel)
        await _off(session.close)


# -- malformed messages --


def _raw(session: SeatSession, name: str, body: Body) -> Reply:
    """`name` with `body` as sent, the session's checks bypassed."""
    return session._exchange(lambda c: c.request(name, body))


@pytest.mark.parametrize(
    ("name", "body"),
    [
        ("switched", {"playing": "yes"}),  # the wrong type
        ("switched", {"playing": True, "extra": 1}),  # a field not allowed
        ("here", {"record": "x" * 5_000}),  # too long
        ("open_the_vault", {}),  # no such message
    ],
)
async def test_a_malformed_or_unknown_message_gets_the_one_refusal(
    hosted: Hosted, name: str, body: Body
) -> None:
    _storyguide(hosted)
    session = await _joined(hosted)
    try:
        reply = await _off(_raw, session, name, body)
        assert (reply.type, reply.body) == (REFUSED_TYPE, {})
        # Still signed in: a good message after is answered.
        assert await _off(session.here, "") == []
    finally:
        await _off(session.close)


async def test_refused_messages_past_the_limit_end_the_connection(
    hosted: Hosted,
) -> None:
    session = await _joined(hosted)
    try:
        # build() gives the host the default Limits. The last refusal is
        # still answered; the connection ends after it.
        for _ in range(Limits().max_strikes):
            reply = await _off(_raw, session, "open_the_vault", {})
            assert reply.type == REFUSED_TYPE
        with pytest.raises(ConnectionError):
            await _off(session.here, "")
        # The seat connects again with the key it kept.
        assert await _off(session.reconnect) == "Anna"
    finally:
        await _off(session.close)
