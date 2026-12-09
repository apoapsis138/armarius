"""A seat's change the host can't save, for any reason, is refused and in
the audit log; never a dropped connection with no line. A season advance
whose backup or save fails leaves the saga as it was; once the save has
stood, a failure keeping Undo's after-copy is logged and the advance stays."""

from __future__ import annotations

import copy
from dataclasses import asdict
from pathlib import Path

import pytest
from test_remote_records import Hosted
from test_seat_view import hidden_saga

from ars_magica_manager import files, players, storage, viewing
from ars_magica_manager.models import Character, Player, Saga
from ars_magica_manager.remote import audit
from ars_magica_manager.remote.audit import AuditLog
from ars_magica_manager.remote.changes import SAGA, SeatChanges, pack_change
from ars_magica_manager.remote.client import ChangeNotSaved
from ars_magica_manager.remote.protocol import Refused
from ars_magica_manager.remote.protocol import Session as SeatSession
from ars_magica_manager.saga_delta import saga_delta
from ars_magica_manager.seat_view import seat_view

#: What a save can raise: the saga busy in another copy (the lock's
#: TimeoutError), the disk refusing, and a saga too big to open again.
FAILURES = [
    TimeoutError("the saga is busy in another copy of the app"),
    OSError("disk full"),
    ValueError("too large to be opened again"),
]


def _failing(error: Exception):
    def fail(*_: object, **__: object) -> None:
        raise error

    return fail


def _hosted_magus(tmp_path: Path) -> tuple[Saga, Player, Character, AuditLog]:
    player = Player(id="anna", name="Anna")
    magus = Character(id="leandro", name="Leandro", type="magus")
    magus.background.player_ids = [player.id]
    saga = Saga(id="hosted", name="Hosted Saga", players=[player], characters=[magus])
    storage.save_saga(saga)
    return saga, player, magus, AuditLog(tmp_path / "audit.jsonl")


def _refusals(log: AuditLog) -> list[str]:
    return [e.record for e in log.entries() if e.event == audit.CHANGE_REFUSED]


@pytest.mark.parametrize("error", FAILURES, ids=["busy", "disk", "too-big"])
def test_a_record_change_the_host_cant_save_is_refused_and_logged(
    error: Exception, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga, player, magus, log = _hosted_magus(tmp_path)
    before = asdict(seat_view(saga, viewing.viewer_for(player)).characters[0])
    packed = pack_change(before, {**before, "name": "Leandro the Bold"})
    monkeypatch.setattr(storage, "save_saga", _failing(error))

    with pytest.raises(Refused):
        SeatChanges(saga.id, log).take(
            SeatSession(player_id=player.id), "characters", magus.id, packed
        )

    assert _refusals(log) == [f"characters:{magus.id}"]
    assert not [e for e in log.entries() if e.event == audit.RECORD_CHANGED]


def test_a_record_change_meeting_another_copys_lock_is_refused_and_logged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga, player, magus, log = _hosted_magus(tmp_path)
    before = asdict(seat_view(saga, viewing.viewer_for(player)).characters[0])
    packed = pack_change(before, {**before, "name": "Leandro the Bold"})
    path = storage.saga_path(saga.id)
    path.with_name(f".{saga.id}.lock").write_bytes(b"another copy")
    monkeypatch.setattr(files, "LOCK_WAIT", 0.05)

    with pytest.raises(Refused):
        SeatChanges(saga.id, log).take(
            SeatSession(player_id=player.id), "characters", magus.id, packed
        )

    assert _refusals(log) == [f"characters:{magus.id}"]
    assert storage.load_saga(saga.id).characters[0].name == "Leandro"


def test_a_saved_change_whose_audit_line_cant_be_written_is_still_saved(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The save has stood: a log that can't be written (a full disk) is a
    warning in the host's log, not a dropped connection."""
    saga, player, magus, log = _hosted_magus(tmp_path)
    before = asdict(seat_view(saga, viewing.viewer_for(player)).characters[0])
    packed = pack_change(before, {**before, "name": "Leandro the Bold"})
    monkeypatch.setattr(AuditLog, "record", _failing(OSError("disk full")))

    overlaps = SeatChanges(saga.id, log).take(
        SeatSession(player_id=player.id), "characters", magus.id, packed
    )

    assert overlaps == []
    assert storage.load_saga(saga.id).characters[0].name == "Leandro the Bold"
    assert "record_changed" in caplog.text


def _storyguides_saga() -> tuple[Saga, Player]:
    saga = hidden_saga()
    anna = players.find(saga, "Anna")
    assert anna is not None
    anna.role = players.STORYGUIDE
    storage.save_saga(saga)
    return storage.load_saga(saga.id), anna


def _advance(saga: Saga) -> bytes:
    base = asdict(saga)
    now = copy.deepcopy(base)
    now["current_season"] = "Summer"
    return pack_change(*saga_delta(base, now))


@pytest.mark.parametrize("error", FAILURES, ids=["busy", "disk", "too-big"])
@pytest.mark.parametrize("step", ["backup_saga", "save_saga"])
def test_a_season_advance_that_cant_back_up_or_save_is_refused_and_saves_nothing(
    step: str,
    error: Exception,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, anna = _storyguides_saga()
    log = AuditLog(tmp_path / "audit.jsonl")
    packed = _advance(saga)
    monkeypatch.setattr(storage, step, _failing(error))

    with pytest.raises(Refused):
        SeatChanges(saga.id, log).take_saga(SeatSession(player_id=anna.id), packed)

    assert storage.load_saga(saga.id).current_season == saga.current_season
    assert _refusals(log) == [SAGA]
    assert audit.SEASON_ADVANCED not in [e.event for e in log.entries()]


def test_an_after_copy_that_cant_be_kept_leaves_the_advance_saved_and_logged(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    saga, anna = _storyguides_saga()
    log = AuditLog(tmp_path / "audit.jsonl")
    packed = _advance(saga)
    monkeypatch.setattr(storage, "remember_after", _failing(OSError("disk full")))

    overlaps = SeatChanges(saga.id, log).take_saga(
        SeatSession(player_id=anna.id), packed
    )

    assert overlaps == []
    assert storage.load_saga(saga.id).current_season == "Summer"
    assert [e.event for e in log.entries()] == [audit.SEASON_ADVANCED]
    said = caplog.text
    assert "Undo Last Season" in said and "disk full" in said


async def test_a_seat_whose_change_cant_be_saved_is_told_so_and_stays_connected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga = hidden_saga()
    anna = players.find(saga, "Anna")
    assert anna is not None
    saga.characters[0].background.player_ids = [anna.id]
    hosted = Hosted(saga)
    hosted.port = await hosted.host.start()
    client = await hosted.signed_in()
    try:
        _, view = await client.read_saga()
        assert view is not None
        before = asdict(view.characters[0])
        monkeypatch.setattr(storage, "save_saga", _failing(OSError("disk full")))
        with pytest.raises(ChangeNotSaved):
            await client.send_change(
                "characters", before["id"], before, {**before, "name": "X"}
            )
        assert (await client.request("ping")).type == "pong"
    finally:
        await client.close()
        await hosted.host.stop()
