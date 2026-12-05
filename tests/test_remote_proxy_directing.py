"""Naming who holds a magus's sigil and directing it, and disowning a free
proxy's vote, from a Remote seat (remote/proxy_directing.py): the host
makes the call on its own saga under the one rule
(tribunal_proxies.why_not) and saves it in the seat's Player's name. A call
naming what the seat may not name is refused uniformly, with a strike, and
logged; what may have changed since gets a plain reason."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import pytest_asyncio
from test_at_table import _table
from test_remote_events import Table
from test_tribunal_proxies import proxied_saga

from ars_magica_manager import storage, tribunal_proxies
from ars_magica_manager.models import Case, Character, Covenant, Saga, Tribunal
from ars_magica_manager.remote import audit, protocol
from ars_magica_manager.remote.client import ProxyRefused
from ars_magica_manager.remote.protocol import Refused, Reply
from ars_magica_manager.remote.proxy_directing import PROXY_PER_MINUTE, proxy_specs
from ars_magica_manager.tribunal_proxies import FOR, DisownCall, ProxyCall


def _hosted() -> Saga:
    saga = proxied_saga()
    storage.save_saga(saga)
    return saga


def _log(tmp_path: Path) -> audit.AuditLog:
    return audit.AuditLog(tmp_path / "audit.jsonl")


def _handler(saga: Saga, name: str, log: audit.AuditLog | None = None) -> Any:
    specs = {s.name: s for s in proxy_specs(saga.id, clock=lambda: 0.0, log=log)}
    return specs[name].handler


def _pia() -> Any:
    return SimpleNamespace(player_id="pia", device_id="d")


def _direct(**given: str) -> dict[str, str]:
    return {"magus": "m", "holder": "h", "directions": "k1:for"} | given


def test_a_seat_names_a_holder_and_directs_its_own_magus(tmp_path: Path):
    saga, log = _hosted(), _log(tmp_path)
    reply = _handler(saga, "proxy_directions", log)(_pia(), _direct())
    assert reply == Reply("proxy_done")
    kept = storage.load_saga(saga.id).character("m")
    assert kept is not None
    assert (kept.hermetic.sigil_holder, kept.hermetic.proxy_directions) == (
        "h",
        {"k1": FOR},
    )
    # Ids only (the magus, the holder and each case directed): never the
    # directions themselves, which are the owner's.
    assert [(e.event, e.player_id, e.record) for e in log.entries()] == [
        (audit.RECORD_CHANGED, "pia", "proxy_directions:m:h:k1")
    ]


def test_a_seat_disowns_its_free_proxys_vote(tmp_path: Path):
    saga, log = _hosted(), _log(tmp_path)
    reply = _handler(saga, "disown_vote", log)(_pia(), {"magus": "m", "entry": "e1"})
    assert reply == Reply("proxy_done")
    assert storage.load_saga(saga.id).tribunals[0].diary[0].disowned == ["m"]
    assert [e.record for e in log.entries()] == ["disown_vote:m:e1"]


@pytest.mark.parametrize(
    ("name", "body"),
    [
        ("proxy_directions", _direct(magus="n")),  # a magus Pia doesn't play
        ("proxy_directions", _direct(holder="nobody")),
        ("proxy_directions", _direct(directions="k3:for")),  # off the docket
        ("disown_vote", {"magus": "m", "entry": "e2"}),
        ("disown_vote", {"magus": "n", "entry": "e1"}),
    ],
)
def test_a_name_the_seat_may_not_use_is_refused_with_a_strike_and_logged(
    tmp_path: Path, name: str, body: dict[str, str]
):
    saga, log = _hosted(), _log(tmp_path)
    with pytest.raises(Refused):
        _handler(saga, name, log)(_pia(), body)
    kept = storage.load_saga(saga.id)
    assert kept.character("m").hermetic.sigil_holder == ""  # type: ignore[union-attr]
    assert kept.tribunals[0].diary[0].disowned == []
    (entry,) = log.entries()
    assert (entry.event, entry.player_id, entry.device_id) == (
        audit.CHANGE_REFUSED,
        "pia",
        "d",
    )


@pytest.mark.parametrize("directions", ["k1", "k1:for,", ":for"])
def test_directions_not_of_the_shape_are_refused(directions: str):
    saga = _hosted()
    with pytest.raises(Refused):
        _handler(saga, "proxy_directions")(_pia(), _direct(directions=directions))


def test_what_the_seat_can_see_is_wrong_gets_a_plain_reason(tmp_path: Path):
    saga, log = _hosted(), _log(tmp_path)
    reply = _handler(saga, "proxy_directions", log)(
        _pia(), _direct(directions="k1:gild")
    )
    assert reply == Reply(
        "proxy_refused", {"why": "Only a magus of the Rhine votes with a gild."}
    )
    assert [(e.event, e.record) for e in log.entries()] == [
        (audit.CHANGE_REFUSED, "proxy_directions:m:h:k1")
    ]


def test_a_seat_asks_only_so_often():
    saga = _hosted()
    registry = protocol.Registry(4096)
    for spec in proxy_specs(saga.id, clock=lambda: 0.0):
        registry.register(spec)
    raw = json.dumps({"type": "proxy_directions", "body": _direct()}).encode()
    for _ in range(PROXY_PER_MINUTE):
        registry.handle(protocol.Session(player_id="pia"), raw)
    disown = json.dumps(
        {"type": "disown_vote", "body": {"magus": "m", "entry": "e1"}}
    ).encode()
    reply, _ok = registry.handle(protocol.Session(player_id="pia"), disown)
    assert reply.type == "proxy_refused"
    assert "wait a minute" in str(reply.body["why"])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("holder", "h" * 65),
        ("directions", "k1:for," * (tribunal_proxies.DIRECTIONS_MAX // 7 + 1)),
    ],
)
def test_a_field_too_long_is_refused_before_the_handler(field: str, value: str):
    saga = _hosted()
    registry = protocol.Registry(16384)
    for spec in proxy_specs(saga.id):
        registry.register(spec)
    raw = json.dumps(
        {"type": "proxy_directions", "body": _direct(**{field: value})}
    ).encode()
    reply, ok = registry.handle(protocol.Session(player_id="pia"), raw)
    assert (reply.type, ok) == (protocol.REFUSED_TYPE, False)


# -- through the listener -------------------------------------------------------


@pytest_asyncio.fixture
async def table() -> AsyncIterator[Table]:
    """Anna plays Aelfric, a magus of Fengheld in the Tribunal with the
    bridge case open; Hugo is a magus who may hold his sigil."""
    found = Table()
    saga = found.saga
    aelfric = saga.character("aelfric")
    assert aelfric is not None
    aelfric.background.player_ids = [found.id_of("Anna")]
    aelfric.covenant_id = "c"
    saga.characters.append(Character(id="hugo", name="Hugo", type="magus"))
    saga.covenants = [
        Covenant(id="c", saga_id=saga.id, name="Fengheld", tribunal_id="t")
    ]
    saga.tribunals = [
        Tribunal(id="t", name="Stonehenge", cases=[Case("The bridge", id="k")])
    ]
    storage.save_saga(saga)
    found.port = await found.host.start()
    yield found
    await found.host.stop()


async def test_a_seat_directs_through_the_listener(table: Table) -> None:
    anna = await table.seat("Anna")
    try:
        await anna.proxy(ProxyCall("aelfric", "hugo", (("k", FOR),)))
        with pytest.raises(ProxyRefused) as own:
            await anna.proxy(ProxyCall("aelfric", "aelfric"))
        with pytest.raises(ProxyRefused) as other:
            await anna.proxy(DisownCall("aelfric", "nowhere"))
    finally:
        await anna.close()
    kept = storage.load_saga(table.saga.id).character("aelfric")
    assert kept is not None and kept.hermetic.proxy_directions == {"k": FOR}
    assert "their own sigil" in own.value.why
    assert other.value.why == tribunal_proxies.UNKNOWN


@pytest.mark.parametrize("where", ["host", "seat"])
async def test_the_table_directs_and_refuses_alike_at_the_host_and_a_seat(
    table: Table, where: str
) -> None:
    at, seat = await _table(table, where)
    try:
        answers = [
            await asyncio.to_thread(at.proxy, ProxyCall("aelfric", "hugo")),
            await asyncio.to_thread(at.proxy, ProxyCall("aelfric", "aelfric")),
            await asyncio.to_thread(at.proxy, ProxyCall("hugo", "aelfric")),
        ]
    finally:
        if seat is not None:
            await asyncio.to_thread(seat.close)
    assert answers[0] is None
    assert "their own sigil" in (answers[1] or "")
    assert answers[2] == tribunal_proxies.UNKNOWN
    kept = storage.load_saga(table.saga.id).character("aelfric")
    assert kept is not None and kept.hermetic.sigil_holder == "hugo"
