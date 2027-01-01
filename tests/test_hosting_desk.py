"""The storyguide's desk over the running host: what it refuses, what it keeps
when the keychain, the log or the port lets it down, and the forms over it."""

from __future__ import annotations

import json
import socket
import threading
import time
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

import aiohttp
import pytest
from seat_kit import (
    PASSCODE,
    Computer,
    connect,
    edit_ana,
    free_port,
    place_ana,
    saga_path_fixture,
    writer_fixture,
)

from armarius.commands import SingleWriter
from armarius.host_desk import DeskRefusal, HostPlan, Tunnel
from armarius.port import FormRequest, Told
from armarius.port.forms import Answer
from armarius.port.hosting import (
    hosting_view,
    invite_form,
    new_passcode_form,
    reject_form,
)
from armarius.port.players import Step, edit_player_form, player_entries
from armarius.records import Character, CharacterType, Role
from armarius.remote.desk import SeatsDesk, log_file
from armarius.remote.identity import MemoryStore, NoKeychainError
from armarius.remote.limits import Limits
from armarius.store import SagaReader, SavedPasscodeRequest

__all__ = ["saga_path_fixture", "writer_fixture"]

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
    desk = SeatsDesk(
        writer, saga_path, SAGA, keys=keys, fresh_copy=lambda data, _: data
    )
    yield desk
    desk.close()


def _again(writer: SingleWriter, saga_path: Path, keys: Keychain) -> SeatsDesk:
    """The desk as the app would make it when next opened."""
    return SeatsDesk(
        writer, saga_path, SAGA, keys=keys, fresh_copy=lambda data, _: data
    )


async def test_a_change_stands_and_the_rest_shows_when_the_log_cant_be_kept(
    desk: SeatsDesk, saga_path: Path
) -> None:
    ana = await _seat(desk, "Ana")
    log_file(SAGA).unlink()
    log_file(SAGA).mkdir()
    desk.rename_player(ana, "Anne")
    with SagaReader.open(saga_path) as reader:
        view = hosting_view(reader, desk)
    assert view.players == ((ana, "Anne"),)
    assert not view.problem and [each.live for each in view.seats] == [True]
    assert ["can't be read" in each.cells[1] for each in view.log] == [True]


def test_a_key_that_cant_be_kept_or_used_ends_no_seat(
    desk: SeatsDesk,
    writer: SingleWriter,
    saga_path: Path,
    keys: Keychain,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, pin = desk.key()
    desk.add_player("Ana", "player", PASSCODE)
    keys.locked = True
    with pytest.raises(DeskRefusal, match="Locked"):
        desk.rotate_key()
    keys.locked = False

    def unusable(_: object) -> None:
        raise OSError("No room.")

    with monkeypatch.context() as patch:
        patch.setattr("armarius.remote.host.server_context", unusable)
        with pytest.raises(DeskRefusal, match="No room"):
            desk.rotate_key()
    assert desk.host is not None and desk.host.registry.pin == pin
    assert desk.key()[1] == pin
    assert _again(writer, saga_path, keys).key()[1] == pin

    desk.rotate_key()
    assert desk.key()[1] != pin
    assert _again(writer, saga_path, keys).key() == desk.key()


async def _seat(desk: SeatsDesk, name: str) -> str:
    """A Player with one approved computer; their id."""
    desk.start(HostPlan(ADDRESS, free_port()))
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
            later.start(HostPlan(ADDRESS, free_port()))
        later.close()


def _hosts_running() -> int:
    return sum(each.name == "remote-host" for each in threading.enumerate())


def test_hosting_that_cant_start_is_refused_and_leaves_no_host_running(
    desk: SeatsDesk, monkeypatch: pytest.MonkeyPatch
) -> None:
    for plan, why in (
        (HostPlan("http://saga.example.org"), "https address"),
        (HostPlan("https://me:word@saga.example.org"), "name or password"),
        (HostPlan(f"{ADDRESS}/ws"), "nothing after the name"),
        (HostPlan(ADDRESS, 80), "from 1024 to 65535"),
    ):
        with pytest.raises(DeskRefusal, match=why):
            desk.start(plan)
    before = _hosts_running()

    def fails(*_: object, **__: object) -> None:
        raise TimeoutError

    for broken in (
        "armarius.remote.desk.keep_plan",
        "armarius.remote.host.RemoteHost.start_websocket",
    ):
        with monkeypatch.context() as patch:
            patch.setattr(broken, fails)
            with pytest.raises(DeskRefusal, match="took too long"):
                desk.start(HostPlan(ADDRESS, free_port()))
        assert not desk.hosting and _hosts_running() == before
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        taken = other.getsockname()[1]
        with pytest.raises(DeskRefusal, match=f"Port {taken} is in use"):
            desk.start(HostPlan(ADDRESS, taken))
        assert not desk.hosting and _hosts_running() == before
    desk.start(HostPlan(ADDRESS, free_port()))
    assert desk.hosting


def test_a_player_with_no_passcode_is_kept_for_the_table_only(
    desk: SeatsDesk, writer: SingleWriter, saga_path: Path
) -> None:
    writer.seats.create_player("Cei", "player")
    with SagaReader.open(saga_path) as reader:
        (cei,) = player_entries(reader, desk.seats())
    assert cei.cells[-1] == "✘ No passcode: table only"
    desk.start(HostPlan(ADDRESS, free_port()))
    told = invite_form(desk)
    assert isinstance(told, Told) and told.words == "Cei: has no passcode yet."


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
    shown = ["Player added"]
    try:
        time.localtime(datetime.fromisoformat(times[-1]).timestamp())
    except OverflowError, ValueError, OSError:
        pass  # Windows can't show so late a time, and Linux can
    else:
        shown.insert(0, "Signed in")
    with SagaReader.open(saga_path) as reader:
        assert [row.cells[1] for row in hosting_view(reader, desk).log] == shown


def test_a_saga_named_as_a_path_keeps_its_log_in_the_hosting_folder() -> None:
    folder = log_file(SAGA).parent
    assert log_file("../../elsewhere").resolve().parent == folder.resolve()


async def test_answering_an_ask_leaves_one_made_since(
    desk: SeatsDesk, writer: SingleWriter, saga_path: Path
) -> None:
    ana = await _seat(desk, "Ana")
    await _approve_computer(desk, ana)
    pin = desk.key()[1]
    first, second = (each.id for each in desk.seats().live(ana))

    def ask(computer_id: str, at: float = 1.0) -> None:
        writer.seats.save_passcode_request(
            SavedPasscodeRequest(ana, computer_id, pin, at)
        )

    def waiting_key() -> str:
        with SagaReader.open(saga_path) as reader:
            return hosting_view(reader, desk).requests[0].key

    ask(first)
    key = waiting_key()
    with SagaReader.open(saga_path) as reader:
        answer = new_passcode_form(reader, desk, key)
    assert isinstance(answer, FormRequest)
    form = reject_form(desk, key)
    assert isinstance(form, FormRequest)
    given = {"name": "Anne", "role": "player", "passcode": "another passcode"}
    for computer, at in ((first, 2.0), (second, 1.0)):
        ask(computer, at)
        for step in (form.build({}), answer.build(given)):
            with pytest.raises(DeskRefusal, match="no longer (waiting|asking)"):
                step()
        with SagaReader.open(saga_path) as reader:
            assert isinstance(new_passcode_form(reader, desk, key), Told)
        (waiting,) = desk.seats().waiting
        assert (waiting.id, waiting.asked) == (computer, at)
    assert desk.seats().players[0].name == "Ana"
    form = reject_form(desk, waiting_key())
    assert isinstance(form, FormRequest)
    assert isinstance(form.build({})(), Told)
    assert not desk.seats().waiting


@pytest.mark.parametrize(
    ("kind", "role"), [("grog", "player"), ("companion", "storyguide")]
)
def test_a_character_a_player_has_can_always_be_taken_from_them(
    desk: SeatsDesk,
    writer: SingleWriter,
    saga_path: Path,
    kind: CharacterType,
    role: Role,
) -> None:
    ana = desk.add_player("Ana", role, PASSCODE)
    ben = desk.add_player("Ben", role, PASSCODE)
    place_ana(writer, saga_path, type=kind, owner=ana)
    given = {"name": "Ana", "role": role, "passcode": ""}
    plays = "plays:ch-ana"

    def form(player_id: str) -> FormRequest[Step]:
        with SagaReader.open(saga_path) as reader:
            made = edit_player_form(reader, desk, player_id)
        assert made is not None
        return made

    def ticks(player_id: str) -> dict[str, Answer]:
        asked = form(player_id).asks({}).questions
        return {each.key: each.now for each in asked if each.key == plays}

    with SagaReader.open(saga_path) as reader:
        name = reader.get(Character, "ch-ana").record.name
        assert player_entries(reader, desk.seats())[0].cells[2] == name
    assert ticks(ana) == {plays: True} and not ticks(ben)
    form(ana).build({**given, plays: False})()
    assert not ticks(ana)
    desk.remove_player(ana)


def test_an_edit_that_stops_part_way_says_what_was_kept(
    desk: SeatsDesk, writer: SingleWriter, saga_path: Path
) -> None:
    edit_ana(writer, saga_path, owner="")
    ana = desk.add_player("Ana", "player", PASSCODE)
    with SagaReader.open(saga_path) as reader:
        form = edit_player_form(reader, desk, ana)
        assert form is not None
        given = {"name": "Anne", "role": "player", "passcode": ""}
        long = form.asks({**given, "name": "A" * 121})
        assert "at most 120" in long.problem
        edit_ana(writer, saga_path, name="Tytalus the Younger")
        with pytest.raises(DeskRefusal, match="^Only part was saved"):
            form.build({**given, "plays:ch-ana": True})()
        assert [each.name for each in desk.seats().players] == ["Anne"]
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
    port = free_port()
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
