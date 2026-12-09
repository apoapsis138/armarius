"""The core's hosting service (hosting.HOST), and the Host for Players and
Stop Hosting actions on Saga Management: Remote seats are the one way
players join."""

from __future__ import annotations

import socket
import sys
from collections.abc import Iterator
from types import SimpleNamespace

import pytest

from ars_magica_manager import hosting, launch, settings
from ars_magica_manager.actions import NodeKind
from ars_magica_manager.commands import Confirm, Form, Refuse
from ars_magica_manager.forms import menu as menu_forms
from ars_magica_manager.forms import page as page_forms
from ars_magica_manager.models import Saga
from ars_magica_manager.remote.plan import RemotePlan, last_plan


@pytest.fixture
def host(monkeypatch: pytest.MonkeyPatch) -> Iterator[hosting.Host]:
    """A fresh host for the test, stopped after it."""
    fresh = hosting.Host()
    monkeypatch.setattr(hosting, "HOST", fresh)
    yield fresh
    fresh.stop()


def _page() -> page_forms.Page:
    return page_forms.Page(Saga(id="test", name="Test"), NodeKind.SAGA)


def _values(port: int) -> dict[str, object]:
    return {
        "public_url": "https://saga.example.com",
        "port": port,
        "tunnel": "cloudflare",
    }


@pytest.mark.usefixtures("host")
def test_host_for_players_asks_where_the_tunnel_is() -> None:
    page = _page()
    assert menu_forms.placed(page, "Saga Management")[-1].action == "host_saga"
    form = menu_forms.command(page, "host_saga")
    assert isinstance(form, Form)
    assert form.title == "Host for Remote Seats"
    assert [f.key for f in form.fields() if not f.key.startswith("_")] == [
        "public_url",
        "tunnel",
        "port",
    ]


@pytest.mark.usefixtures("host")
def test_an_old_browser_host_saved_in_the_settings_is_no_host_chosen() -> None:
    """Saved by a version that also hosted for browsers: it is left alone,
    and Host for Players starts from the saga's own Remote seats plan."""
    settings.update_settings(
        hosting={"address": "100.64.1.2", "port": 8000, "ssh_port": 2222}
    )
    assert not hosting.HOST.running and hosting.HOST.plan is None
    form = menu_forms.command(_page(), "host_saga")
    assert isinstance(form, Form)
    shown = {f.key: f.value for f in form.fields()}
    assert shown["public_url"] == "" and shown["port"] == 8790


def test_a_port_in_use_is_refused_before_anything_starts(host: hosting.Host) -> None:
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        port = taken.getsockname()[1]
        form = menu_forms.command(_page(), "host_saga")
        assert isinstance(form, Form)
        said = form.apply(_values(port))
    assert isinstance(said, Refuse)
    assert f"Port {port} is in use" in said.why
    assert not host.running


#: A stand-in for the listener's process: it listens on the port it is
#: given, as the real one does, without the keychain the real one needs.
_STAND_IN = (
    "import socket, sys, time\n"
    "s = socket.socket()\n"
    "s.bind(('127.0.0.1', int(sys.argv[sys.argv.index('--port') + 1])))\n"
    "s.listen()\n"
    "time.sleep(60)\n"
)


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_the_host_runs_the_seats_listener_until_stop_hosting_ends_it(
    host: hosting.Host, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[str, ...]] = []

    def stand_in(word: str, *arguments: str) -> list[str]:
        asked.append((word, *arguments))
        return [sys.executable, "-c", _STAND_IN, *arguments]

    monkeypatch.setattr(hosting.launch, "command", stand_in)
    port = _free_port()
    plan = RemotePlan("test", "Test", "https://saga.example.com", port)
    assert host.start(plan) is None
    assert host.running and host.plan == plan
    assert asked == [(launch.SEATS, *plan.arguments())]
    assert last_plan("test", "Test") == plan  # remembered for next time
    page = _page()
    actions = [i.action for i in menu_forms.placed(page, "Saga Management")]
    assert "stop_hosting" in actions and "host_saga" not in actions
    assert "https://saga.example.com" in menu_forms.management_note("stop_hosting")
    stop = menu_forms.command(page, "stop_hosting")
    assert isinstance(stop, Confirm)
    stop.apply()
    assert not host.running and host.plan is None
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=2).close()


#: A listener that writes a long log and stops as it starts.
_TALKATIVE = (
    "import sys\n"
    "sys.stderr.write('filler line\\n' * 200_000)\n"
    "sys.stderr.write('x' * 20_000 + '\\nthree\\nfour\\nCouldn\\'t open the saga.\\n')\n"
    "sys.exit(1)\n"
)


def test_a_host_that_stops_says_its_last_lines_read_from_the_end_of_its_log(
    host: hosting.Host, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the end of what the host wrote is read: a host that logged for
    hours doesn't make the desktop read it all, and a line cut by where the
    reading starts isn't shown."""
    reads: list[int] = []
    make = hosting.tempfile.TemporaryFile

    class Counted:
        def __init__(self) -> None:
            self._file = make()

        def __getattr__(self, name: str) -> object:
            return getattr(self._file, name)

        def read(self, size: int = -1) -> bytes:
            got = self._file.read(size)
            reads.append(len(got))
            return got

    monkeypatch.setattr(hosting.tempfile, "TemporaryFile", Counted)
    monkeypatch.setattr(
        hosting.launch,
        "command",
        lambda _word, *arguments: [sys.executable, "-c", _TALKATIVE, *arguments],
    )
    plan = RemotePlan("test", "Test", "https://saga.example.com", _free_port())

    said = host.start(plan)

    assert said == "three\nfour\nCouldn't open the saga."
    assert sum(reads) <= hosting.TAIL_BYTES


def _hosted(host: hosting.Host, monkeypatch: pytest.MonkeyPatch) -> RemotePlan:
    """`host` running the stand-in on a free port."""
    monkeypatch.setattr(
        hosting.launch,
        "command",
        lambda _word, *arguments: [sys.executable, "-c", _STAND_IN, *arguments],
    )
    plan = RemotePlan("test", "Test", "https://saga.example.com", _free_port())
    assert host.start(plan) is None
    return plan


def test_stop_hosting_waits_until_the_port_lets_go(
    host: hosting.Host, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Windows can keep a killed host's port taken for a moment after the
    process has ended: Stop Hosting returns only once Host for Players
    could have the port again."""
    plan = _hosted(host, monkeypatch)
    answers = iter(["Port in use.", "Port in use.", None])
    asked: list[tuple[str, int]] = []

    def listen_problem(address: str, port: int) -> str | None:
        asked.append((address, port))
        return next(answers)

    monkeypatch.setattr(hosting, "_listen_problem", listen_problem)
    host.stop()
    assert asked == [(plan.address, plan.port)] * 3
    assert not host.running


def test_stop_hosting_gives_up_waiting_on_a_port_that_stays_taken(
    host: hosting.Host, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another program may take the port the moment the host lets it go."""
    _hosted(host, monkeypatch)
    asked: list[int] = []

    def listen_problem(_address: str, port: int) -> str:
        asked.append(port)
        return "Port in use."

    clock = [0.0]

    def sleep(seconds: float) -> None:
        clock[0] += seconds

    monkeypatch.setattr(
        hosting, "time", SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep)
    )
    monkeypatch.setattr(hosting, "PORT_TIMEOUT", 0.2)
    monkeypatch.setattr(hosting, "_listen_problem", listen_problem)
    host.stop()
    assert len(asked) == 5  # at 0, 0.05, 0.1, 0.15 and the deadline
    assert not host.running


@pytest.mark.usefixtures("host")
def test_stop_hosting_is_offered_only_while_hosted() -> None:
    actions = [i.action for i in menu_forms.placed(_page(), "Saga Management")]
    assert "host_saga" in actions and "stop_hosting" not in actions
    said = menu_forms.command(_page(), "stop_hosting")
    assert isinstance(said, Refuse)
    assert said.why == "The saga isn't hosted."
