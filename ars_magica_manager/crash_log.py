"""Where a crash of the app itself leaves its trace.

A Python error shows as a message, but a crash inside Qt ends the process
with nothing said, and the Windows report names no line of the app. With
this on, the Python stack of every thread at the crash is appended to
`crash.log` in the data folder, which stays empty until one happens.
"""

from __future__ import annotations

import faulthandler
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import TextIO

from . import paths

#: Kept open while logging (a crash can't open a file); closed only to be
#: moved with the saves (paused()).
_log: TextIO | None = None


def log_path() -> Path:
    return paths.data_dir() / paths.CRASH_LOG


def start() -> None:
    """Send the stack of any fatal crash from now on to the log. A log
    that can't be opened leaves the app running without one."""
    global _log
    try:
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        _log = path.open("a", encoding="utf-8")
    except OSError:
        return
    faulthandler.enable(file=_log, all_threads=True)


def stop() -> bool:
    """Stop logging crashes and close the log. Returns whether it was
    logging."""
    global _log
    if _log is None:
        return False
    faulthandler.disable()
    _log.close()
    _log = None
    return True


@contextmanager
def paused() -> Generator[None]:
    """Close the log for the time inside, so it can be moved (Windows won't
    move a file held open), then log again, in the data folder in use by
    then, if it was logging before."""
    was_logging = stop()
    try:
        yield
    finally:
        if was_logging:
            start()
