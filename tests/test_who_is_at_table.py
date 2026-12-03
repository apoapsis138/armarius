"""Begin Session shows who is at the table: each Player marked Coming, with
their Remote seat connected, not connected, or no seat; and, while the
saga isn't hosted and a Coming Player has a seat, Host now. A warning,
never a refusal; a solo saga sees nothing new (forms/sessions.py,
table_rules.at_the_table, presence.players_here)."""

from __future__ import annotations

import json
import time

import pytest

from ars_magica_manager import commands, hosting, presence, storage, table_rules
from ars_magica_manager.forms import remote_seats
from ars_magica_manager.forms import sessions as session_forms
from ars_magica_manager.models import Player, Saga, Session
from ars_magica_manager.remote.devices import DAY, DeviceBook, devices_path
from ars_magica_manager.remote.invites import Request
from ars_magica_manager.remote.protocol import Session as SeatSession
from ars_magica_manager.remote.records import SeatSnapshots, records_specs

AtTable = table_rules.AtTable


def _saga() -> Saga:
    saga = Saga(id="fengheld", name="Fengheld")
    saga.players = [Player("ana", "Ana"), Player("ben", "Ben"), Player("cid", "Cid")]
    saga.sessions = [
        Session("s1", real_date="2026-11-20", coming=["ana", "ben", "cid"])
    ]
    storage.save_saga(saga)
    return saga


def _seat(saga: Saga, player_id: str, when: float | None = None) -> None:
    """Give `player_id` a device with a Remote seat, last used `when`."""
    DeviceBook(devices_path(saga.name), clock=lambda: when or time.time()).enrol(
        Request(f"dev-{player_id}", player_id, "Laptop", "a b c", time.time())
    )


@pytest.fixture
def hosted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(remote_seats.SeatsDesk, "hosting_remotely", lambda _self: True)


# -- presence: whose seat is connected now --


def test_presence_names_the_players_whose_seats_are_here() -> None:
    presence.note("seat-c1", "fengheld", "Ana", None, player="ana")
    presence.note("seat-c2", "other", "Ben", None, player="ben")
    presence.note("desktop-1", "fengheld", "", None)

    assert presence.players_here("fengheld") == {"ana"}


def test_a_seat_gone_quiet_is_no_longer_here() -> None:
    presence.note("seat-c1", "fengheld", "Ana", None, player="ana")
    stale = storage.sagas_dir() / ".presence" / "seat-c1.json"
    entry = json.loads(stale.read_text(encoding="utf-8"))
    entry["seen"] = time.time() - presence.FRESH - 1
    stale.write_text(json.dumps(entry), encoding="utf-8")

    assert presence.players_here("fengheld") == set()


def test_a_seat_saying_here_is_noted_by_its_player() -> None:
    saga = _saga()
    [_snapshot, _picture, here] = records_specs(
        SeatSnapshots(saga.id), lambda _folder, _name: None
    )

    here.handler(SeatSession(label="c1", player_id="ana"), {"record": ""})

    assert presence.players_here(saga.id) == {"ana"}


# -- the rule: how each Coming Player is at the table --


def test_each_coming_player_has_a_connected_seat_a_quiet_seat_or_none() -> None:
    saga = _saga()
    session = saga.sessions[0]

    assert table_rules.at_the_table(
        saga, session, seated={"ana", "ben"}, connected={"ana"}
    ) == [
        ("Ana", AtTable.SEAT_CONNECTED),
        ("Ben", AtTable.SEAT_NOT_CONNECTED),
        ("Cid", AtTable.NO_SEAT),
    ]


def test_a_player_away_is_not_listed() -> None:
    saga = _saga()
    session = saga.sessions[0]
    session.coming = ["cid"]

    assert table_rules.at_the_table(saga, session, set(), set()) == [
        ("Cid", AtTable.NO_SEAT)
    ]


# -- whose device has a seat --


def test_a_seat_left_idle_too_long_is_none_and_only_read() -> None:
    saga = _saga()
    _seat(saga, "ana")
    _seat(saga, "ben", when=time.time() - 200 * DAY)
    before = devices_path(saga.name).read_text(encoding="utf-8")

    assert remote_seats.SeatsDesk(saga).seated() == {"ana"}
    assert devices_path(saga.name).read_text(encoding="utf-8") == before


# -- Begin Session's question --


def _begin(saga: Saga) -> commands.Confirm:
    step = session_forms.begin_session(saga, saga.sessions[0])
    assert isinstance(step, commands.Confirm)
    return step


@pytest.mark.usefixtures("hosted")
def test_begin_session_lists_who_is_at_the_table() -> None:
    saga = _saga()
    _seat(saga, "ana")
    _seat(saga, "ben")
    presence.note("seat-c1", saga.id, "Ana", None, player="ana")

    step = _begin(saga)

    assert "Ana: seat connected" in step.question
    assert "Ben: seat not connected" in step.question
    assert "Cid: no seat" in step.question
    assert step.others == ()  # hosted already: nothing to offer


def test_unhosted_with_a_seated_player_offers_host_now() -> None:
    saga = _saga()
    _seat(saga, "ana")
    presence.note("seat-c1", saga.id, "Ana", None, player="ana")  # not hosted: ignored

    step = _begin(saga)

    assert "Ana: seat not connected" in step.question
    assert "isn't hosted" in step.question
    assert step.labels == ("Begin", "Host now")
    hosting = step.others[0].apply()
    assert isinstance(hosting, commands.Form)
    assert hosting.title == "Host for Remote Seats"
    assert not saga.sessions[0].under_way  # Host now begins nothing


def test_unhosted_with_no_seats_offers_nothing_more() -> None:
    saga = _saga()

    step = _begin(saga)

    assert "Ana: no seat" in step.question
    assert step.others == ()


def test_begin_still_begins_whoever_is_missing() -> None:
    saga = _saga()
    _seat(saga, "ana")

    _begin(saga).apply()

    assert saga.sessions[0].under_way


def test_a_solo_saga_sees_nothing_new() -> None:
    saga = Saga(id="solo", name="Solo")
    saga.sessions = [Session("s1", real_date="2026-11-20", solo=True)]
    storage.save_saga(saga)

    step = _begin(saga)

    assert "At the table" not in step.question
    assert step.others == ()


def test_a_saga_gone_solo_sees_nothing_new_on_an_older_session() -> None:
    saga = _saga()
    for player in saga.players:
        player.role = "storyguide"

    assert "At the table" not in _begin(saga).question


def test_hosting_another_saga_warns_but_offers_no_host_now(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(hosting.Host, "running", property(lambda _self: True))
    saga = _saga()
    _seat(saga, "ana")

    step = _begin(saga)

    assert "another saga is hosted" in step.question
    assert step.others == ()


def test_a_damaged_devices_file_lists_everyone_with_no_seat() -> None:
    saga = _saga()
    path = devices_path(saga.name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("not json", encoding="utf-8")

    step = _begin(saga)

    assert "Ana: no seat" in step.question
