"""Per-record changes over a real connection: a Remote seat changes its
own character, the host merges and saves it with nothing hidden lost, and
a change that isn't the Player's is refused, logged and counted."""

from __future__ import annotations

import json
import os
import secrets
import zlib
from collections.abc import AsyncIterator
from dataclasses import asdict
from pathlib import Path
from typing import Literal

import pytest
import pytest_asyncio
from test_bjornaer import _shifted
from test_remote_records import Hosted
from test_seat_view import hidden_saga

from ars_magica_manager import chronicle, handout_sharing, players, storage, viewing
from ars_magica_manager.files import write_atomic
from ars_magica_manager.models import (
    IN_HEARTBEAST,
    INNER_HEARTBEAST,
    Casting,
    Character,
    Handout,
    Player,
    Saga,
    Secret,
    Session,
)
from ars_magica_manager.models.character import HeartbeastShape
from ars_magica_manager.remote import audit, events
from ars_magica_manager.remote.audit import AuditLog, audit_path
from ars_magica_manager.remote.changes import (
    CHANGE_PART,
    MAX_CHANGE,
    SeatChanges,
    change_messages,
    pack_change,
    unpack_change,
)
from ars_magica_manager.remote.client import ChangeNotSaved
from ars_magica_manager.remote.protocol import Refused
from ars_magica_manager.remote.protocol import Session as SeatSession
from ars_magica_manager.rules import bjornaer as bj
from ars_magica_manager.seat_view import seat_view


@pytest_asyncio.fixture
async def hosted() -> AsyncIterator[Hosted]:
    saga = hidden_saga()
    anna = players.find(saga, "Anna")
    assert anna is not None
    saga.characters[0].background.player_ids = [anna.id]
    saga.characters[0].secrets.append(Secret("Hers", "LEAK-CHARSECRET"))
    saga.characters.append(Character(id="other", name="Bertrand", type="magus"))
    hosted = Hosted(saga)
    hosted.port = await hosted.host.start()
    yield hosted
    await hosted.host.stop()


async def test_a_seat_changes_its_character_and_hidden_data_survives(
    hosted: Hosted,
) -> None:
    client = await hosted.signed_in()
    try:
        _, view = await client.read_saga()
        assert view is not None
        before = asdict(view.characters[0])
        after = {**before, "name": "Leandro the Bold"}
        assert await client.send_change("characters", before["id"], before, after) == []
        _, again = await client.read_saga()
        assert again is not None and again.characters[0].name == "Leandro the Bold"
    finally:
        await client.close()
    saved = storage.load_saga(hosted.saga.id)
    magus = saved.characters[0]
    assert magus.name == "Leandro the Bold"
    assert "LEAK-CHARSECRET" in str(magus.secrets) and "LEAK-LINK" in str(magus.links)
    assert saved.saved_by == "Anna"
    log = AuditLog(audit_path(hosted.saga.name))
    changed = [e for e in log.entries() if e.event == audit.RECORD_CHANGED]
    assert [e.record for e in changed] == [f"characters:{magus.id}"]


def test_events_poll_during_a_seat_save_keeps_the_desktop_edit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    player = Player(id="anna", name="Anna")
    magus = Character(id="leandro", name="Leandro", type="magus")
    magus.background.player_ids = [player.id]
    saga = Saga(id="hosted", name="Hosted Saga", players=[player], characters=[magus])
    path = storage.save_saga(saga).path
    desktop_data = json.loads(path.read_text(encoding="utf-8"))
    desktop_data["description"] = "The desktop's new description"

    before = asdict(seat_view(saga, viewing.viewer_for(player)).characters[0])
    packed = pack_change(before, {**before, "name": "Leandro the Bold"})
    poll = events.poller(saga.id)
    lock_path = path.with_name(f".{saga.id}.lock")
    open_file = os.open

    def open_after_desktop_save(
        file: Path, flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        if file == lock_path:
            # The host has loaded the seat's change. Another process has saved
            # to disk, and the worker reads that save before the host merges.
            write_atomic(path, json.dumps(desktop_data))
            for _ in range(2):
                poll(player.id, ("", 0))
        return open_file(file, flags, mode, dir_fd=dir_fd)

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", open_after_desktop_save)
        SeatChanges(saga.id).take(
            SeatSession(player_id=player.id), "characters", magus.id, packed
        )

    saved = storage.load_saga(saga.id)
    assert saved.characters[0].name == "Leandro the Bold"
    assert saved.description == "The desktop's new description"


async def test_a_teaching_ask_reaches_the_host_from_a_seat(hosted: Hosted) -> None:
    from ars_magica_manager.saga_store import RemoteStore

    client = await hosted.signed_in()
    try:
        _, view = await client.read_saga()
        assert view is not None
        ask = {
            "id": "ask1",
            "student_id": view.characters[0].id,
            "teacher_id": "other",
            "subject": "ability:Latin",
            "season": "Spring",
            "year": 1221,
            "status": "asked",
            "note": "",
        }

        class Seat:
            """The store's seat, over this test's own connection."""

            def __init__(self) -> None:
                self.sent: list[str] = []

            def send_change(
                self, kind: str, key: str, before: object, after: object
            ) -> list[str]:
                self.sent.append(kind)
                return []

        # The store sends the ask: teach_requests is one of the lists a seat
        # sends (it wasn't before 3.98.0's asks reached the seat).
        seat = Seat()
        store = RemoteStore(seat)  # type: ignore[arg-type]
        store._took("r", view)
        now = asdict(view)
        now["teach_requests"] = [ask]
        store.send(now)
        assert seat.sent == ["teach_requests"]
        await client.send_change("teach_requests", "ask1", None, ask)
    finally:
        await client.close()
    assert [r.id for r in storage.load_saga(hosted.saga.id).teach_requests] == ["ask1"]


async def test_another_players_character_is_refused_logged_and_counted(
    hosted: Hosted,
) -> None:
    client = await hosted.signed_in()
    try:
        _, view = await client.read_saga()
        assert view is not None
        theirs = asdict(next(c for c in view.characters if c.id == "other"))
        with pytest.raises(ChangeNotSaved):
            await client.send_change(
                "characters", "other", theirs, {**theirs, "name": "X"}
            )
    finally:
        await client.close()
    assert storage.load_saga(hosted.saga.id).characters[-1].name == "Bertrand"
    log = AuditLog(audit_path(hosted.saga.name))
    assert [e.record for e in log.entries() if e.event == audit.CHANGE_REFUSED] == [
        "characters:other"
    ]


async def test_a_change_larger_than_one_message_arrives_in_parts(
    hosted: Hosted,
) -> None:
    client = await hosted.signed_in()
    try:
        _, view = await client.read_saga()
        assert view is not None
        before = asdict(view.characters[0])
        # Words that don't compress, so the change needs several parts.
        notes = secrets.token_hex(CHANGE_PART)
        after = {**before, "background": {**before["background"], "setting": notes}}
        assert len(change_messages("characters", before["id"], before, after)) > 1
        await client.send_change("characters", before["id"], before, after)
    finally:
        await client.close()
    assert storage.load_saga(hosted.saga.id).characters[0].background.setting == notes


async def test_a_record_of_the_wrong_shape_is_refused_not_crashed_on(
    hosted: Hosted,
) -> None:
    client = await hosted.signed_in()
    try:
        _, view = await client.read_saga()
        assert view is not None
        before = asdict(view.characters[0])
        broken = {**before, "background": "not a background"}
        with pytest.raises(ChangeNotSaved):
            await client.send_change("characters", before["id"], before, broken)
        assert (await client.request("ping")).type == "pong"  # still talking
    finally:
        await client.close()


@pytest.mark.parametrize(
    ("part", "field", "wrong", "named"),
    [
        ("background", "confidence_points", "lots", "confidence_points"),
        ("aging", "warping_realms", {"Faerie": "three"}, "warping_realms[Faerie]"),
        ("aging", "decrepitude", "frail", "decrepitude"),
        ("wounds", "bruises", {"Fatigue": "two"}, "bruises[Fatigue]"),
    ],
)
def test_a_seat_change_with_a_wrong_kind_of_value_is_refused_and_logged(
    part: str, field: str, wrong: object, named: str
) -> None:
    """A wrong kind of value deep in a character is refused by the shape
    check, never a crash in the record's own load, and the refusal logged."""
    player = Player(id="anna", name="Anna")
    magus = Character(id="leandro", name="Leandro", type="magus")
    magus.background.player_ids = [player.id]
    saga = Saga(id="hosted", name="Hosted Saga", players=[player], characters=[magus])
    storage.save_saga(saga)
    log = AuditLog(audit_path(saga.name))
    before = asdict(seat_view(saga, viewing.viewer_for(player)).characters[0])
    after = {**before, part: {**before[part], field: wrong}}

    with pytest.raises(Refused):
        SeatChanges(saga.id, log).take(
            SeatSession(player_id=player.id),
            "characters",
            magus.id,
            pack_change(before, after),
        )

    assert asdict(storage.load_saga(saga.id).characters[0]) == asdict(magus)
    # The field, never what it held.
    assert [e.record for e in log.entries() if e.event == audit.CHANGE_REFUSED] == [
        f"characters:leandro characters[leandro].{part}.{named}: expected int, not str"
    ]


async def test_a_seat_shares_its_own_handout_and_the_chronicle_tells_its_reader() -> (
    None
):
    """ADR 0038: a Handout a seat writes Shared with Bo during a Session is
    saved as theirs, and the Chronicle tells Bo; a change to it that isn't
    theirs to make is refused."""
    saga = hidden_saga()
    bo = players.add(saga, {"name": "Bo", "passcode": "another long passcode"})
    session = Session("evening")
    saga.sessions = [session]
    chronicle.forget_open()
    chronicle.path_of(saga, session).unlink(missing_ok=True)
    chronicle.begin(saga, session, by=viewing.HOST)
    hosted = Hosted(saga)
    hosted.port = await hosted.host.start()
    client = await hosted.signed_in()
    try:
        mine = asdict(
            Handout(
                "diary", title="Diary", owner=hosted.anna.id, grants={bo.id: "reads"}
            )
        )
        await client.send_change("handouts", "diary", None, mine)
        with pytest.raises(ChangeNotSaved):
            forged = asdict(Handout("forged", title="Forged", owner=bo.id))
            await client.send_change("handouts", "forged", None, forged)
    finally:
        await client.close()
        await hosted.host.stop()
    saved = storage.load_saga(saga.id)
    assert [(h.id, h.owner) for h in saved.handouts] == [("diary", hosted.anna.id)]
    told = chronicle.read(saved, saved.sessions[0]).entries[-1]
    assert chronicle.line(told, {}) == "Anna shares: Diary (with Bo)"
    assert chronicle.calls_attention(told, bo.id, saved.sessions[0], saved)


async def test_a_seats_handout_save_stands_when_the_chronicle_cant_be_told(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The Chronicle line comes after the save: a Chronicle that can't be
    written (a full disk, a Session just ended) doesn't turn a saved
    change into one the seat is told failed."""
    saga = hidden_saga()
    bo = players.add(saga, {"name": "Bo", "passcode": "another long passcode"})

    def unwritable(*_: object, **__: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(handout_sharing, "told_of_changes", unwritable)
    hosted = Hosted(saga)
    hosted.port = await hosted.host.start()
    client = await hosted.signed_in()
    try:
        mine = asdict(
            Handout(
                "diary", title="Diary", owner=hosted.anna.id, grants={bo.id: "reads"}
            )
        )
        await client.send_change("handouts", "diary", None, mine)
    finally:
        await client.close()
        await hosted.host.stop()
    saved = storage.load_saga(saga.id)
    assert [h.id for h in saved.handouts] == ["diary"]


def test_a_change_too_large_unpacked_is_refused() -> None:
    bomb = pack_change(None, {"id": "x", "text": "a" * (MAX_CHANGE + 1)})
    with pytest.raises(Refused):
        unpack_change(bomb)


@pytest.mark.parametrize(
    "shape",
    [b"[1, 2]", b'{"before": 1, "after": null}', b'{"after": {}}', b"not json"],
)
def test_a_change_of_the_wrong_shape_is_refused(shape: bytes) -> None:
    with pytest.raises(Refused):
        unpack_change(zlib.compress(shape))


@pytest.mark.parametrize(("magus_id", "taken"), [("leandro", True), ("other", False)])
def test_a_seat_switches_its_own_magus_into_heartbeast_shape(
    magus_id: str, taken: bool
) -> None:
    player = Player(id="anna", name="Anna")
    mine = Character(id="leandro", name="Leandro", type="magus")
    mine.background.player_ids = [player.id]
    other = Character(id="other", name="Bertrand", type="magus")
    saga = Saga(
        id="hosted", name="Hosted Saga", players=[player], characters=[mine, other]
    )
    storage.save_saga(saga)
    magus = next(c for c in saga.characters if c.id == magus_id)
    before = asdict(magus)
    change = pack_change(before, {**before, "shape": IN_HEARTBEAST})
    changes = SeatChanges(saga.id, AuditLog(audit_path(saga.name)))
    seated = SeatSession(player_id=player.id)

    if taken:
        changes.take(seated, "characters", magus_id, change)
    else:
        with pytest.raises(Refused):
            changes.take(seated, "characters", magus_id, change)

    saved = next(c for c in storage.load_saga(saga.id).characters if c.id == magus_id)
    assert saved.shape == (IN_HEARTBEAST if taken else "")


@pytest.mark.parametrize(
    ("before", "faces", "taken", "ended"),
    [
        # 8 + 2 against 9 (HoH:MC p. 32)
        pytest.param(IN_HEARTBEAST, [2], True, "", id="rolled"),
        pytest.param(IN_HEARTBEAST, [0, 5], False, "", id="failed"),
        pytest.param(IN_HEARTBEAST, None, False, "", id="never-rolled"),
        pytest.param("", [2], False, "", id="not-from-the-outer"),
        pytest.param(IN_HEARTBEAST, [2], False, "cancelled", id="cancelled"),
        pytest.param(IN_HEARTBEAST, [2], False, "struck", id="struck"),
    ],
)
def test_a_seat_takes_the_inner_heartbeast_only_on_the_host_s_roll(
    before: HeartbeastShape | Literal[""],
    faces: list[int] | None,
    taken: bool,
    ended: str,
) -> None:
    player = Player(id="anna", name="Anna")
    magus = _shifted(bj.EPITOME)
    magus.background.player_ids = [player.id]
    magus.shape = before
    session = Session("s1", castings=[Casting(player_id="anna", character_id=magus.id)])
    saga = Saga(
        id="hosted",
        name="Hosted Saga",
        players=[player],
        characters=[magus],
        sessions=[session],
    )
    storage.save_saga(saga)
    chronicle.forget_open()
    chronicle.path_of(saga, session).unlink(missing_ok=True)
    book = chronicle.begin(saga, session, by=viewing.HOST)
    storage.save_saga(saga)
    if faces is not None:
        roll = chronicle.form_roll(
            book,
            saga,
            session,
            form=f"{bj.TAKE_INNER}: {magus.name}",
            character_id=magus.id,
            visibility=chronicle.PUBLIC,
            faces=faces,
            lines=[],
            by="anna",
            cancelled=ended == "cancelled",
        )
        if ended == "struck":
            sg = chronicle.storyguide_of(session, saga)
            chronicle.strike(book, session, roll.number, "Misread.", by=sg, saga=saga)
    old = asdict(magus)
    change = pack_change(old, {**old, "shape": INNER_HEARTBEAST})
    changes = SeatChanges(saga.id, AuditLog(audit_path(saga.name)))
    seated = SeatSession(player_id=player.id)

    if taken:
        changes.take(seated, "characters", magus.id, change)
    else:
        with pytest.raises(Refused):
            changes.take(seated, "characters", magus.id, change)

    [saved] = storage.load_saga(saga.id).characters
    assert saved.shape == (INNER_HEARTBEAST if taken else before)
