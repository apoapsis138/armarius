"""Check a finished Mac Build: its desktop opens a window, and its host
program listens for players on a throwaway saga.

    uv run python tools/mac_smoke.py dist/Armarius.app

Runs on a Mac only. The real saves and settings are never touched. Ends
with an error, and what the program said, if either part fails.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import probe_kit  # before any ars_magica_manager import
from boot_smoke import boot_saga

from ars_magica_manager import launch, paths

#: How long each program has to start, in seconds. A Mac checks a new
#: app's files the first time it runs.
PATIENCE = 90.0
PORT = 18790

#: Lists the windows on screen as [process id, width] pairs: Apple's own
#: list, which needs no permission to read.
_WINDOWS = """
ObjC.import('CoreGraphics');
const found = $.CGWindowListCopyWindowInfo($.kCGWindowListOptionOnScreenOnly, 0);
JSON.stringify(ObjC.deepUnwrap(ObjC.castRefToObject(found))
  .map(w => [w.kCGWindowOwnerPID, w.kCGWindowBounds.Width]));
"""


def has_window(process: subprocess.Popen[bytes]) -> bool:
    """Whether `process` shows a window of a real size."""
    said = subprocess.run(
        ["osascript", "-l", "JavaScript", "-e", _WINDOWS],
        capture_output=True,
        text=True,
        check=True,
    )
    return any(
        pid == process.pid and width > 400 for pid, width in json.loads(said.stdout)
    )


def listens(_process: subprocess.Popen[bytes]) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=1):
            return True
    except OSError:
        return False


def check(
    name: str, command: list[str], ready: Callable[[subprocess.Popen[bytes]], bool]
) -> None:
    """Start `command`, wait until it is `ready`, and end it."""
    env = {**os.environ, paths.ENV_VAR: str(paths.data_dir())}
    # probe_kit draws offscreen; the Build must open a real window.
    env.pop("QT_QPA_PLATFORM", None)
    log = paths.data_dir() / f"{name}.log"
    with log.open("wb") as out:
        process = subprocess.Popen(command, env=env, stdout=out, stderr=out)
        try:
            deadline = time.monotonic() + PATIENCE
            while process.poll() is None and time.monotonic() < deadline:
                if ready(process):
                    print(f"ok    {name}")
                    return
                time.sleep(1)
        finally:
            process.kill()
            process.wait()
    said = log.read_text(encoding="utf-8", errors="replace")
    sys.exit(f"FAIL  {name} (exit code {process.returncode})\n{said}")


def main(app: Path) -> None:
    programs = app / "Contents" / "MacOS"
    with probe_kit.temp_saga(saga=boot_saga()) as saga_id:
        check("the desktop opens a window", [str(programs / "Armarius")], has_window)
        host = [str(programs / launch.HOST_PROGRAM), launch.SEATS]
        check(
            "the host listens", [*host, "--saga", saga_id, "--port", str(PORT)], listens
        )


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
