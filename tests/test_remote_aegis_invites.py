"""Inviting into a covenant's Aegis, and revoking, from a Remote seat
(remote/aegis_inviting.py): the host makes the call on its own saga under
the one rule (aegis_invites.why_not) and saves it in the seat's Player's
name. A call naming what the seat may not name is refused uniformly, with
a strike, and logged; what may have changed since gets a plain reason."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import pytest_asyncio
from test_aegis_invitations import _guest, _played, _raised
from test_at_table import _table
from test_cast_aegis import _saga
from test_remote_events import Table

from ars_magica_manager import aegis_invites, storage
from ars_magica_manager.models import AegisInvitation, ArtScore, Covenant, Saga
from ars_magica_manager.remote import audit, protocol
from ars_magica_manager.remote.aegis_inviting import AEGIS_PER_MINUTE, aegis_specs
from ars_magica_manager.remote.client import AegisRefused
from ars_magica_manager.remote.protocol import Refused, Reply


def _hosted(*, invited: bool = False) -> Saga:
    """Pia plays Custos (m), a participating magus beside Altera (n);
    Viator (v) is a guest. Saved, as the host holds it."""
    saga, _magus = _saga()
    _guest(saga)
    keep = _raised(saga, ["m", "n"])
    _played(saga)
    if invited:
        keep.aegis_invited = [AegisInvitation("v", "n")]
    storage.save_saga(saga)
    return saga


def _log(tmp_path: Path) -> audit.AuditLog:
    return audit.AuditLog(tmp_path / "audit.jsonl")


def _handler(saga: Saga, name: str, log: audit.AuditLog | None = None) -> Any:
    specs = {s.name: s for s in aegis_specs(saga.id, clock=lambda: 0.0, log=log)}
    return specs[name].handler


def _pia() -> Any:
    return SimpleNamespace(player_id="pia", device_id="d")


def _body(**given: str) -> dict[str, str]:
    return {"covenant": "c", "invited": "v", "magus": "m"} | given


def test_a_seat_invites_as_its_own_magus_saved_with_the_diary(tmp_path: Path):
    saga, log = _hosted(), _log(tmp_path)
    reply = _handler(saga, "aegis_invite", log)(_pia(), _body())
    assert reply == Reply("aegis_done")
    kept = storage.load_saga(saga.id).covenants[0]
    assert kept.aegis_invited == [AegisInvitation("v", "m")]
    assert "Viator" in kept.diary[-1].details
    assert [(e.event, e.player_id, e.record) for e in log.entries()] == [
        (audit.RECORD_CHANGED, "pia", "aegis_invite:c:v:m")
    ]


def test_a_seat_revokes_an_invitation_another_magus_gave():
    saga = _hosted(invited=True)
    reply = _handler(saga, "aegis_revoke")(_pia(), _body())
    assert reply == Reply("aegis_done")
    assert storage.load_saga(saga.id).covenants[0].aegis_invited == []


@pytest.mark.parametrize(
    "body",
    [
        _body(magus="n"),  # a magus Pia doesn't play
        _body(covenant="nowhere"),
        _body(invited="nobody"),
    ],
)
def test_a_name_the_seat_may_not_use_is_refused_with_a_strike_and_logged(
    tmp_path: Path, body: dict[str, str]
):
    saga, log = _hosted(), _log(tmp_path)
    with pytest.raises(Refused):
        _handler(saga, "aegis_invite", log)(_pia(), body)
    assert storage.load_saga(saga.id).covenants[0].aegis_invited == []
    (entry,) = log.entries()
    assert (entry.event, entry.player_id, entry.device_id) == (
        audit.CHANGE_REFUSED,
        "pia",
        "d",
    )


def test_a_hidden_guest_is_refused_as_one_that_isnt_there():
    saga = _hosted()
    guest = saga.character("v")
    assert guest is not None
    guest.known = False
    storage.save_saga(saga)
    with pytest.raises(Refused):
        _handler(saga, "aegis_invite")(_pia(), _body())


def test_what_may_have_changed_since_gets_a_plain_reason_and_is_logged(
    tmp_path: Path,
):
    saga, log = _hosted(), _log(tmp_path)
    saga.covenants[0].aegis_of_the_hearth = 0
    storage.save_saga(saga)
    reply = _handler(saga, "aegis_invite", log)(_pia(), _body())
    assert reply.type == "aegis_refused"
    assert "no Aegis of the Hearth up" in reply.body["why"]
    assert [(e.event, e.record) for e in log.entries()] == [
        (audit.CHANGE_REFUSED, "aegis_invite:c:v:m")
    ]


def test_revoking_an_invitation_gone_since_gets_a_plain_reason():
    saga = _hosted()
    reply = _handler(saga, "aegis_revoke")(_pia(), _body())
    assert reply == Reply(
        "aegis_refused", {"why": "Viator is not invited into the Aegis."}
    )


def test_a_seat_asks_only_so_often():
    saga = _hosted(invited=True)
    registry = protocol.Registry(4096)
    for spec in aegis_specs(saga.id, clock=lambda: 0.0):
        registry.register(spec)
    raw = json.dumps({"type": "aegis_revoke", "body": _body()}).encode()
    for _ in range(AEGIS_PER_MINUTE):
        registry.handle(protocol.Session(player_id="pia"), raw)
    reply, _ok = registry.handle(protocol.Session(player_id="pia"), raw)
    assert reply.type == "aegis_refused"
    assert "wait a minute" in str(reply.body["why"])


def test_an_id_too_long_is_refused_before_the_handler():
    saga = _hosted()
    registry = protocol.Registry(4096)
    for spec in aegis_specs(saga.id):
        registry.register(spec)
    raw = json.dumps({"type": "aegis_invite", "body": _body(invited="v" * 65)}).encode()
    reply, ok = registry.handle(protocol.Session(player_id="pia"), raw)
    assert (reply.type, ok) == (protocol.REFUSED_TYPE, False)


# -- through the listener -------------------------------------------------------


@pytest_asyncio.fixture
async def table() -> AsyncIterator[Table]:
    """Anna plays Aelfric, a participating magus of the covenant's Aegis;
    Bea plays Brigit, the guest."""
    found = Table()
    saga = found.saga
    aelfric = saga.character("aelfric")
    assert aelfric is not None
    aelfric.arts = {"vim": ArtScore(xp=5)}
    aelfric.background.player_ids = [found.id_of("Anna")]
    _saga_covenant(saga)
    storage.save_saga(saga)
    found.port = await found.host.start()
    yield found
    await found.host.stop()


def _saga_covenant(saga: Saga) -> None:
    saga.covenants = [
        Covenant(
            id="c",
            saga_id=saga.id,
            name="Fengheld",
            aegis_of_the_hearth=20,
            aegis_participant_ids=["aelfric"],
        )
    ]


async def test_a_seat_invites_through_the_listener(table: Table) -> None:
    anna = await table.seat("Anna")
    try:
        await anna.aegis(
            aegis_invites.AegisCall(aegis_invites.INVITE, "c", "brigit", "aelfric")
        )
        with pytest.raises(AegisRefused) as native:
            await anna.aegis(
                aegis_invites.AegisCall(aegis_invites.INVITE, "c", "brigit", "aelfric")
            )
    finally:
        await anna.close()
    kept = storage.load_saga(table.saga.id).covenants[0]
    assert kept.aegis_invited == [AegisInvitation("brigit", "aelfric")]
    assert native.value.why == "Brigit is native to the Aegis already."


async def test_a_seat_not_playing_the_magus_gets_the_uniform_refusal(
    table: Table,
) -> None:
    bea = await table.seat("Bea")
    try:
        with pytest.raises(AegisRefused) as refused:
            await bea.aegis(
                aegis_invites.AegisCall(aegis_invites.INVITE, "c", "brigit", "aelfric")
            )
    finally:
        await bea.close()
    assert refused.value.why == aegis_invites.UNKNOWN
    assert storage.load_saga(table.saga.id).covenants[0].aegis_invited == []


@pytest.mark.parametrize("where", ["host", "seat"])
async def test_the_table_invites_and_refuses_alike_at_the_host_and_a_seat(
    table: Table, where: str
) -> None:
    """Anna, without covenant rights, at the host's window or her seat:
    her own magus invites Brigit, and asking again gets the plain reason."""
    at, seat = await _table(table, where)
    call = aegis_invites.AegisCall(aegis_invites.INVITE, "c", "brigit", "aelfric")
    try:
        answers = [
            await asyncio.to_thread(at.aegis, call),
            await asyncio.to_thread(at.aegis, call),
            await asyncio.to_thread(at.aegis, replace(call, magus_id="brigit")),
        ]
    finally:
        if seat is not None:
            await asyncio.to_thread(seat.close)
    assert answers == [
        None,
        "Brigit is native to the Aegis already.",
        aegis_invites.UNKNOWN,
    ]
    kept = storage.load_saga(table.saga.id).covenants[0]
    assert kept.aegis_invited == [AegisInvitation("brigit", "aelfric")]
