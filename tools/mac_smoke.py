"""Check a finished Mac Build: macOS opens it as an app with a window, and
its host program listens for players on a throwaway saga.

    uv run python tools/mac_smoke.py dist/Armarius.app

Runs on a Mac only. The real saves and settings are never touched, and the
throwaway saga's host key is taken out of the keychain again. Ends with an
error, and what the program said, if any part fails.
"""

from __future__ import annotations

import json
import os
import plistlib
import re
import secrets
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import probe_kit  # before any ars_magica_manager import

from ars_magica_manager import launch, paths
from ars_magica_manager.models import Covenant, Saga
from ars_magica_manager.remote.identity import KEYCHAIN_SERVICE
from ars_magica_manager.remote.plan import identity_name

#: How long each program has to start, in seconds. A Mac checks a new
#: app's files the first time it runs.
PATIENCE = 90.0
#: The desktop's program, as armarius.spec names it.
DESKTOP = "Armarius"

#: Lists the windows on screen as [process id, width] pairs: Apple's own
#: list, which needs no permission to read.
_WINDOWS = """
ObjC.import('CoreGraphics');
const found = $.CGWindowListCopyWindowInfo($.kCGWindowListOptionOnScreenOnly, 0);
JSON.stringify(ObjC.deepUnwrap(ObjC.castRefToObject(found))
  .map(w => [w.kCGWindowOwnerPID, w.kCGWindowBounds.Width]));
"""

#: The first bytes of a Mac program or library: 64-bit, or universal.
_MACH_O = (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")

#: The folders of Qt for Python, whose own libraries (*.abi3.*, not Qt's) are
#: published for macOS 14 but marked as needing 26: only opening the app
#: tells whether they load.
_QT_FOR_PYTHON = {"PySide6", "shiboken6"}


def numbers(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def plist_faults(plist: dict[str, Any]) -> list[str]:
    """What in the app's Info.plist would open the wrong program, or keep
    the desktop out of the Dock."""
    faults = []
    if plist.get("CFBundleExecutable") != DESKTOP:
        faults.append(f"it opens {plist.get('CFBundleExecutable')}, not the desktop")
    if plist.get("LSBackgroundOnly") or plist.get("LSUIElement"):
        faults.append("it runs in the background, out of the Dock")
    return faults


def too_new(app: Path, oldest: str) -> list[str]:
    """The programs and libraries that need a newer macOS than `oldest`,
    which the app says it runs on."""
    found = []
    for path in sorted(app.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        if path.parent.name in _QT_FOR_PYTHON and ".abi3." in path.name:
            continue
        with path.open("rb") as file:
            if file.read(4) not in _MACH_O:
                continue
        said = subprocess.run(
            ["vtool", "-show-build", str(path)],
            capture_output=True,
            text=True,
            check=True,
        )
        needs = re.findall(r"^\s*minos (\S+)", said.stdout, re.MULTILINE)
        if any(numbers(need) > numbers(oldest) for need in needs):
            found.append(f"{path.relative_to(app)} needs macOS {', '.join(needs)}")
    return found


def running(program: Path) -> set[int]:
    """The ids of the processes that run `program`."""
    said = subprocess.run(
        ["ps", "-axo", "pid=,comm="], capture_output=True, text=True, check=True
    )
    rows = (line.split(maxsplit=1) for line in said.stdout.splitlines())
    return {int(row[0]) for row in rows if row[1:] == [str(program)]}


def window_missing(ids: set[int]) -> str:
    """Why none of the processes has a window of a real size yet, or "" if
    one has."""
    listed = subprocess.run(
        ["osascript", "-l", "JavaScript", "-e", _WINDOWS],
        capture_output=True,
        text=True,
        check=False,
    )
    if listed.returncode:
        return f"the windows couldn't be listed: {listed.stderr.strip()}"
    windows = json.loads(listed.stdout)
    if any(pid in ids and width > 400 for pid, width in windows):
        return ""
    return f"no window; its processes: {sorted(ids)}, windows on screen: {windows}"


def not_listening(port: int) -> str:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return ""
    except OSError as exc:
        return f"nothing listens on port {port}: {exc}"


def check(name: str, command: list[str], missing: Callable[[], str], log: Path) -> None:
    """Run `command` until `missing` has nothing left to say. If it ends
    first, or PATIENCE runs out, exit with the reason and with `log`, where
    its output goes."""
    env = {**os.environ, paths.ENV_VAR: str(paths.data_dir())}
    # probe_kit draws with no screen; the app must draw on the real one.
    env.pop("QT_QPA_PLATFORM", None)
    why = ""
    with log.open("ab") as out:
        process = subprocess.Popen(command, env=env, stdout=out, stderr=out)
        try:
            deadline = time.monotonic() + PATIENCE
            while process.poll() is None and time.monotonic() < deadline:
                why = missing()
                if not why:
                    print(f"ok    {name}")
                    return
                time.sleep(1)
            code = process.poll()
        finally:
            process.kill()
            process.wait()
    ended = f"not ready in {PATIENCE:g} s" if code is None else f"exit code {code}"
    said = log.read_text(encoding="utf-8", errors="replace")
    sys.exit(f"FAIL  {name} ({ended})\n{why}\n{said}")


def opens(app: Path) -> None:
    """Open the app as a double-click does, through macOS, which reads its
    Info.plist; the program run by its path would skip that."""
    program = app / "Contents" / "MacOS" / DESKTOP
    log = paths.data_dir() / "desktop.log"
    command = ["open", "-n", "-W", "--env", f"{paths.ENV_VAR}={paths.data_dir()}"]
    command += ["--stdout", str(log), "--stderr", str(log), str(app)]
    before = running(program)

    def missing() -> str:
        return window_missing(running(program) - before)

    try:
        check("the app opens a window", command, missing, log)
    finally:
        # `open` only waits for the app: ending it leaves the app running.
        for pid in running(program) - before:
            subprocess.run(["kill", "-9", str(pid)], check=False)


def hosts(app: Path, saga_id: str) -> None:
    """The host listens, its key kept in the keychain as a player's is."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    command = [str(app / "Contents" / "MacOS" / launch.HOST_PROGRAM), launch.SEATS]
    command += ["--saga", saga_id, "--port", str(port)]
    log = paths.data_dir() / "host.log"
    try:
        check("the host listens", command, lambda: not_listening(port), log)
    finally:
        key = ["-s", KEYCHAIN_SERVICE, "-a", identity_name(saga_id)]
        subprocess.run(
            ["security", "delete-generic-password", *key],
            capture_output=True,
            check=False,
        )


def main(app: Path) -> None:
    with (app / "Contents" / "Info.plist").open("rb") as file:
        plist = plistlib.load(file)
    # An id of its own, so the key can't be a real saga's.
    saga_id = f"mac-smoke-{secrets.token_hex(8)}"
    covenant = Covenant(id="cov", saga_id=saga_id, name="Keep")
    saga = Saga(id=saga_id, name="Mac", covenants=[covenant])
    with probe_kit.temp_saga(saga=saga):
        opens(app)
        hosts(app, saga_id)
    faults = plist_faults(plist) + too_new(app, plist["LSMinimumSystemVersion"])
    if faults:
        sys.exit("FAIL  the app's files\n" + "\n".join(faults))
    print("ok    the app's files")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
