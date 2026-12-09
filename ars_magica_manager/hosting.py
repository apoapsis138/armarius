"""Hosting the saga for Remote seats.

One service, `HOST`, starts and stops the host: a separate process
running the listener for Remote seats (remote/serve.py), on this computer
only, for the storyguide's tunnel to reach. The desktop starts it from
Host for Players; nothing that starts it needs to know how the listener
is run, from a checkout or a Build (a Facade, over launch.py). It runs as
its own process so that it can be ended whole, with every player's
connection.
"""

from __future__ import annotations

import atexit
import errno
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
from typing import IO, TYPE_CHECKING

from . import ROOT, launch, paths

if TYPE_CHECKING:
    from .remote.plan import RemotePlan

#: How long a starting host has to begin listening.
START_TIMEOUT = 20.0
#: How long a stopping host has to end before it is killed.
STOP_TIMEOUT = 3.0
#: How long a stopped host's port has to come free before Stop Hosting
#: returns anyway (another program may have taken it).
PORT_TIMEOUT = 2.0
#: How much of the end of a stopped host's log is read for its last lines.
TAIL_BYTES = 8 * 1024


def _listen_problem(address: str, port: int) -> str | None:
    """Why the host couldn't listen on `address`:`port`, or None if it can."""
    try:
        infos = socket.getaddrinfo(address, port, socket.AF_INET, socket.SOCK_STREAM)
    except OSError:
        return f"{address} isn't an address this computer knows."
    for info in infos:
        probe = socket.socket(info[0], info[1])
        if sys.platform != "win32":
            # As the listener's own socket does, so a port a stopped host
            # used a moment ago counts as free.
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(info[4])
        except OSError as error:
            if error.errno in _IN_USE:
                return (
                    f"Port {port} is in use: another program (or a host left "
                    "running) has it. Choose another port."
                )
            return f"Can't listen on {address} ({error.strerror or error})."
        finally:
            probe.close()
    return None


#: The errors a port already taken gives (Windows has its own number).
_IN_USE = {errno.EADDRINUSE, 10048}


def _listening(address: str, port: int) -> bool:
    try:
        with socket.create_connection((address, port), timeout=0.2):
            return True
    except OSError:
        return False


class Host:
    """The host for players, if this copy of the app has started one."""

    def __init__(self) -> None:
        self._process: subprocess.Popen[bytes] | None = None
        self._errors: IO[bytes] | None = None
        self.plan: RemotePlan | None = None

    @property
    def running(self) -> bool:
        process = self._process
        if process is not None and process.poll() is not None:
            self._forget()
        return self._process is not None

    def start(self, plan: RemotePlan) -> str | None:
        """Start hosting as `plan` says, waiting until the host listens.
        Returns why it couldn't (plain text), or None once it does."""
        if self.running:
            return "The saga is already hosted. Stop Hosting first."
        problem = _listen_problem(plan.address, plan.port)
        if problem is not None:
            return problem
        errors = tempfile.TemporaryFile()  # noqa: SIM115 (kept while the host runs)
        try:
            process = subprocess.Popen(
                launch.command(launch.SEATS, *plan.arguments()),
                cwd=ROOT,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=errors,
                creationflags=_CREATION_FLAGS,
                start_new_session=sys.platform != "win32",
                # The host uses the data folder this copy uses.
                env={**os.environ, paths.ENV_VAR: str(paths.data_dir())},
            )
        except OSError as error:
            errors.close()
            return f"Couldn't start the host ({error.strerror or error})."
        self._process, self._errors, self.plan = process, errors, plan
        deadline = time.monotonic() + START_TIMEOUT
        while time.monotonic() < deadline:
            if process.poll() is not None:
                said = self._said()
                self._forget()
                return said or "The host stopped as it started."
            if _listening(plan.address, plan.port):
                plan.remember()
                return None
            time.sleep(0.1)
        self.stop()
        return "The host didn't start listening in time."

    def stop(self) -> None:
        """Stop hosting, ending every player's connection with the host."""
        process, plan = self._process, self.plan
        if process is None:
            return
        if process.poll() is None:
            _end(process)
        self._forget()
        if plan is not None:
            _wait_until_port_free(plan.address, plan.port)

    def _said(self) -> str:
        """What the host wrote before it stopped (its last lines)."""
        errors = self._errors
        if errors is None:
            return ""
        # Only the end: a host that logged for hours has a long file.
        size = errors.seek(0, os.SEEK_END)
        start = max(0, size - TAIL_BYTES)
        errors.seek(start)
        lines = errors.read(TAIL_BYTES).decode("utf-8", "replace").splitlines()
        if start:
            lines = lines[1:]  # cut where the reading began
        said = "\n".join(lines).strip()
        return "\n".join(said.splitlines()[-4:])

    def _forget(self) -> None:
        if self._errors is not None:
            self._errors.close()
        self._process = self._errors = None
        self.plan = None


#: A host on Windows is its own process group with no console window of
#: its own (elsewhere, its own session), so it can be ended whole.
_CREATION_FLAGS = (
    subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    if sys.platform == "win32"
    else 0
)


def _end(process: subprocess.Popen[bytes]) -> None:
    """End the host."""
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
            check=False,
        )
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    try:
        process.wait(STOP_TIMEOUT)
    except subprocess.TimeoutExpired:
        if sys.platform != "win32":
            os.killpg(process.pid, signal.SIGKILL)
        process.kill()
        process.wait()


def _wait_until_port_free(address: str, port: int) -> None:
    """Wait, a while at most, until Host for Players could have the host's
    port again: Windows can keep an ended host's port taken, still taking
    connections, for a moment after the process is gone."""
    deadline = time.monotonic() + PORT_TIMEOUT
    while _listen_problem(address, port) is not None and time.monotonic() < deadline:
        time.sleep(0.05)


#: This copy's host. A host outlives nothing: closing the app stops it.
HOST = Host()
atexit.register(HOST.stop)
