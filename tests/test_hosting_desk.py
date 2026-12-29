"""The storyguide's desk over the running host: what it refuses, what it keeps
when the keychain, the log or the port lets it down, and the forms over it."""

from __future__ import annotations

import json
import socket
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import aiohttp
import pytest
from seat_kit import (
    PASSCODE,
    Computer,
    connect,
    identity_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    saga_path_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    writer_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
)

from armarius.commands import SingleWriter
from armarius.host_desk import DeskRefusal, HostPlan, Tunnel
from armarius.port import FormRequest, Told
from armarius.port.hosting import hosting_view, reject_form
from armarius.port.players import edit_player_form
from armarius.remote.desk import SeatsDesk, log_file
from armarius.remote.identity import MemoryStore, NoKeychainError
from armarius.remote.limits import Limits
from armarius.store import SagaReader, SavedPasscodeRequest

SAGA = "saga-1"
ADDRESS = "https://saga.example.org"


class Keychain(MemoryStore):
    """A keychain that can be locked."""

    locked = False

    def get(self, name: str) -> str | None:
        self._check()
        return super().get(name)

    def set(self, name: str, value: str) -> None:
        self._check()
        super().set(name, value)

    def _check(self) -> None:
        if self.locked:
            raise NoKeychainError("Locked.")


@pytest.fixture(name="keys")
def keys_fixture() -> Keychain:
    return Keychain()


@pytest.fixture(name="desk")
def desk_fixture(
    writer: SingleWriter, saga_path: Path, keys: Keychain
) -> Iterator[SeatsDesk]:
    desk = SeatsDesk(writer, saga_path, SAGA, keys=keys)
    yield desk
    desk.close()


def _again(writer: SingleWriter, saga_path: Path, keys: Keychain) -> SeatsDesk:
    """The desk as the app would make it when next opened."""
    return SeatsDesk(writer, saga_path, SAGA, keys=keys)


def test_a_change_stands_when_the_log_cant_be_written(desk: SeatsDesk) -> None:
    log_file(SAGA).mkdir(parents=True)
    player_id = desk.add_player("Ana", "player", PASSCODE)
    desk.rename_player(player_id, "Anne")
    assert [each.name for each in desk.seats().players] == ["Anne"]


def test_a_key_that_cant_be_kept_ends_no_seat(
    desk: SeatsDesk, writer: SingleWriter, saga_path: Path, keys: Keychain
) -> None:
    _, pin = desk.key()
    desk.add_player("Ana", "player", PASSCODE)
    keys.locked = True
    with pytest.raises(DeskRefusal, match="Locked"):
        desk.rotate_key()
    keys.locked = False
    assert desk.key()[1] == pin
    assert _again(writer, saga_path, keys).key()[1] == pin

    desk.rotate_key()
    assert desk.key()[1] != pin
    assert _again(writer, saga_path, keys).key() == desk.key()


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


async def _seat(desk: SeatsDesk, name: str) -> str:
    """A Player with one approved computer; their id."""
    desk.start(HostPlan(ADDRESS, _free_port()))
    player_id = desk.add_player(name, "player", PASSCODE)
    await _approve_computer(desk, player_id)
    return player_id


async def _approve_computer(desk: SeatsDesk, player_id: str) -> None:
    computer = Computer(desk.key()[1])
    assert desk.host is not None
    channel, _ = await connect(desk.host, computer.pin)
    await computer.redeem(channel, desk.issue_invite(player_id).line)
    desk.approve(desk.seats().waiting[0].id)


async def test_with_no_key_players_are_kept_and_computers_still_count(
    desk: SeatsDesk, writer: SingleWriter, saga_path: Path, keys: Keychain
) -> None:
    """A computer comes back with the key, so making its player a storyguide
    warns what it will see."""
    ana = await _seat(desk, "Ana")
    desk.close()
    whole = keys.get(f"host-key:{SAGA}")
    assert whole is not None
    for damaged in (False, True):
        keys.locked = False
        if damaged:
            keys.set(f"host-key:{SAGA}", "not a key")
        keys.locked = not damaged
        later = _again(writer, saga_path, keys)
        assert [each.name for each in later.seats().live(ana)] == ["Study"]
        later.add_player(f"Ben {damaged}", "player", PASSCODE)
        with SagaReader.open(saga_path) as reader:
            view = hosting_view(reader, later)
            form = edit_player_form(reader, later, ana)
        assert "keychain" in view.problem or "Locked" in view.problem
        assert form is not None
        given = {"name": "Ana", "role": "storyguide", "passcode": ""}
        asked = form.build(given)()
        assert isinstance(asked, FormRequest) and "Study" in asked.asks({}).says
        with pytest.raises(DeskRefusal):
            later.start(HostPlan(ADDRESS, _free_port()))
        later.close()


def test_a_port_another_program_has_is_refused_and_the_next_one_hosts(
    desk: SeatsDesk,
) -> None:
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        taken = other.getsockname()[1]
        with pytest.raises(DeskRefusal, match=f"Port {taken} is in use"):
            desk.start(HostPlan(ADDRESS, taken))
        assert not desk.hosting
    desk.start(HostPlan(ADDRESS, _free_port()))
    assert desk.hosting


def test_the_log_leaves_out_what_it_cant_read(
    desk: SeatsDesk, writer: SingleWriter, saga_path: Path, keys: Keychain
) -> None:
    desk.add_player("Ana", "player", PASSCODE)
    entry: dict[str, Any] = {
        "event": "sign_in",
        "seat_id": "",
        "outcome": "ok",
        "computer_id": "",
        "record_ids": [],
    }
    times = ("yesterday", "0001-01-01T00:00:00", "9999-12-31T23:59:59+00:00")
    with log_file(SAGA).open("a", encoding="utf-8") as file:
        file.writelines(json.dumps(entry | {"ts": ts}) + "\n" for ts in times)
        file.write("{not json\n[]\n")
    with SagaReader.open(saga_path) as reader:
        assert [row.cells[1] for row in hosting_view(reader, desk).log] == [
            "Player added"
        ]


def test_a_saga_named_as_a_path_keeps_its_log_in_the_hosting_folder() -> None:
    folder = log_file(SAGA).parent
    assert log_file("../../elsewhere").resolve().parent == folder.resolve()


async def test_turning_down_an_ask_leaves_one_made_since(
    desk: SeatsDesk, writer: SingleWriter
) -> None:
    ana = await _seat(desk, "Ana")
    await _approve_computer(desk, ana)
    pin = desk.key()[1]
    first, second = (each.id for each in desk.seats().live(ana))

    def ask(computer_id: str) -> None:
        writer.seats.save_passcode_request(
            SavedPasscodeRequest(ana, computer_id, pin, 1.0)
        )

    ask(first)
    form = reject_form(desk, f"passcode:{first}")
    assert isinstance(form, FormRequest)
    ask(second)
    with pytest.raises(DeskRefusal, match="no longer asking"):
        form.build({})()
    assert [each.id for each in desk.seats().waiting] == [second]
    form = reject_form(desk, f"passcode:{second}")
    assert isinstance(form, FormRequest)
    assert isinstance(form.build({})(), Told)
    assert not desk.seats().waiting


def test_an_edit_that_stops_part_way_says_what_was_kept(
    desk: SeatsDesk, saga_path: Path
) -> None:
    ana = desk.add_player("Ana", "player", PASSCODE)
    with SagaReader.open(saga_path) as reader:
        form = edit_player_form(reader, desk, ana)
        assert form is not None
        given = {"name": "Anne", "role": "storyguide", "passcode": "too short"}
        # As the page would refuse it, but the desk meets it part way.
        long = form.asks({**given, "name": "A" * 121})
        assert "at most 120" in long.problem
        with pytest.raises(DeskRefusal, match="Only part was saved. Passcode"):
            form.build(given)()
        assert [each.role for each in desk.seats().players] == ["storyguide"]
        desk.remove_player(ana)
        gone = r"^That player is no longer in the saga\.$"
        with pytest.raises(DeskRefusal, match=gone):
            form.build(given)()


@pytest.mark.parametrize(
    ("tunnel", "header", "others"),
    [
        ("cloudflare", "CF-Connecting-IP", "X-Forwarded-For"),
        ("other", "X-Forwarded-For", "CF-Connecting-IP"),
    ],
)
async def test_connections_are_counted_by_the_address_the_tunnel_gives(
    desk: SeatsDesk, tunnel: Tunnel, header: str, others: str
) -> None:
    """A header the tunnel doesn't set is the sender's own word."""
    port = _free_port()
    desk.start(HostPlan(ADDRESS, port, tunnel))
    async with aiohttp.ClientSession() as client:

        async def dial(address: str, claimed: str) -> aiohttp.ClientWebSocketResponse:
            return await client.ws_connect(
                f"http://127.0.0.1:{port}/ws",
                headers={header: address, others: claimed},
            )

        most = Limits().max_per_address
        held = [await dial("203.0.113.7", f"198.51.100.{n}") for n in range(most)]
        over = await dial("203.0.113.7", "198.51.100.99")
        assert (await over.receive(timeout=5)).type is aiohttp.WSMsgType.CLOSE
        another = await dial("203.0.113.8", "198.51.100.0")
        with pytest.raises(TimeoutError):
            await another.receive(timeout=0.2)
        assert not any(each.closed for each in held)
