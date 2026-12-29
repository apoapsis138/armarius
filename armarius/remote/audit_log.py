"""The host's audit log read back, for the storyguide: a JSON line for each
thing a seat or the storyguide did, which `RemoteHost` writes.
"""

from __future__ import annotations

import datetime
import json
import time
from collections import deque
from pathlib import Path
from typing import cast

from ..host_desk import LogLine

#: The most entries read back, the newest kept.
MOST_READ = 1000


class AuditLog:
    def __init__(self, path: Path) -> None:
        self.path = path
        #: What was last read, and the file's size and time of change then.
        self._read: tuple[tuple[int, int], tuple[LogLine, ...]] = ((0, 0), ())

    def lines(self) -> tuple[LogLine, ...]:
        """The newest `MOST_READ` entries, newest first. One that can't be read
        is left out."""
        try:
            now = self.path.stat()
        except FileNotFoundError:
            return ()
        stamp = now.st_size, now.st_mtime_ns
        if stamp != self._read[0]:
            with self.path.open(encoding="utf-8", errors="replace") as file:
                newest = deque(file, MOST_READ)
            found = (_line(each) for each in reversed(newest))
            self._read = stamp, tuple(each for each in found if each)
        return self._read[1]


def _line(raw: str) -> LogLine | None:
    try:
        entry: object = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(entry, dict):
        return None
    entry = cast("dict[str, object]", entry)
    changed = entry.get("record_ids")
    if not isinstance(changed, list):
        return None
    try:
        when = datetime.datetime.fromisoformat(str(entry["ts"])).timestamp()
        time.localtime(when)  # refuses a time that no clock here can show
        return LogLine(
            when=when,
            event=str(entry["event"]),
            outcome=str(entry["outcome"]),
            player_id=str(entry["seat_id"]),
            computer_id=str(entry["computer_id"]),
            record_ids=tuple(map(str, cast("list[object]", changed))),
        )
    except KeyError, ValueError, OverflowError, OSError:
        return None
