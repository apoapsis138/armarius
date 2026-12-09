"""Writing the app's files safely."""

from __future__ import annotations

import logging
import os
import re
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

#: How long held_lock waits for another program's turn to end, and after
#: how long a lock is taken to be left over from a program that died
#: holding it.
LOCK_WAIT = 10.0
LOCK_STALE = 30.0

#: How long held_lock goes on being refused before it gives up. Windows
#: refuses to make or remove a file while the last one of its name is still
#: being removed (another program's lock just let go), for a moment only; a
#: refusal that lasts, or any refusal elsewhere, is a folder this user can't
#: write in.
LOCK_REFUSED_WAIT = 1.0
#: Whether a refusal may be a lock being let go (see LOCK_REFUSED_WAIT).
_WINDOWS = sys.platform == "win32"
#: How long held_lock sleeps between tries.
_LOCK_POLL = 0.02
_log = logging.getLogger(__name__)


@contextmanager
def _lock_changes(lock: Path, deadline: float) -> Iterator[None]:
    """Serialize changes to lock files. Keep one guard file per folder so
    all writers lock the same file. Closing the handle releases the OS lock."""
    with lock.with_name(".lock-guard").open("ab") as guard:
        while True:
            try:
                if sys.platform == "win32":
                    guard.seek(0)
                    msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(guard.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError, PermissionError:
                _wait_for_lock(deadline)
        yield


def _live(lock: Path) -> bool:
    try:
        return time.time() - lock.stat().st_mtime < LOCK_STALE
    except FileNotFoundError:
        return False


def _made_or_taken_over(lock: Path, token: bytes, deadline: float) -> bool:
    """Make `lock` if absent, or take over an expired lock."""
    if _live(lock):
        return False
    with _lock_changes(lock, deadline):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if _live(lock):
                return False
            lock.unlink(missing_ok=True)
            # A copy using an older lock protocol may already have made one.
            try:
                fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                return False
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(token)
        except OSError:
            lock.unlink(missing_ok=True)
            raise
    return True


def _wait_for_lock(deadline: float) -> None:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError(
            "the saga is busy in another copy of the app. Try again in a moment."
        )
    time.sleep(min(_LOCK_POLL, remaining))


def _release_lock(lock: Path, token: bytes) -> None:
    with _lock_changes(lock, time.monotonic() + LOCK_WAIT):
        try:
            with lock.open("rb") as handle:
                owner = handle.read(len(token) + 1)
        except FileNotFoundError:
            return
        if owner == token:
            lock.unlink(missing_ok=True)


@contextmanager
def held_lock(lock: Path) -> Iterator[None]:
    """Hold `lock` while changing a file. Give up on a live lock after
    LOCK_WAIT, and allow takeover of a lock that reaches LOCK_STALE."""
    lock.parent.mkdir(parents=True, exist_ok=True)
    token = uuid4().hex.encode("ascii")
    deadline = time.monotonic() + LOCK_WAIT
    refused_since: float | None = None
    while True:
        try:
            if _made_or_taken_over(lock, token, deadline):
                break
            refused_since = None
        except PermissionError:
            now = time.monotonic()
            refused_since = now if refused_since is None else refused_since
            if not _WINDOWS or now - refused_since > LOCK_REFUSED_WAIT:
                raise
        _wait_for_lock(deadline)
    try:
        yield
    finally:
        try:
            _release_lock(lock, token)
        except OSError:
            # The work may already be saved. The lock expires on its own.
            _log.warning("Could not release lock %s", lock, exc_info=True)


#: How often to retry the final rename when Windows refuses it because
#: another program (a sync client, a virus scanner) briefly has the old file
#: open, and how long to wait between tries.
_REPLACE_TRIES = 5
_REPLACE_WAIT = 0.05


def write_atomic(path: Path, text: str) -> None:
    """Write `text` to `path` (UTF-8) so that a crash or a full disk mid-write
    leaves either the old file or the new one, never a truncated mix: the text
    goes to a temp file in the same folder, which then replaces `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        for attempt in range(_REPLACE_TRIES):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if attempt == _REPLACE_TRIES - 1:
                    raise
                time.sleep(_REPLACE_WAIT)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def typed_name(typed: str | None) -> str:
    """A form's File field as typed, without the quotes round it."""
    return (typed or "").strip().strip('"')


def typed_file(
    typed: str, folder: Path, suffix: str = "", keep: tuple[str, ...] = ()
) -> Path:
    """The file a form's File field names, as an export writes it: quotes
    round it dropped and `~` expanded; a name with no folder of its own
    (`notes`, `old/notes`) put in `folder`, where the form's default is;
    and `suffix` added unless the name already ends in it or in one of
    `keep`. A name from a drive or the drive's top (`D:notes`, `\\notes`)
    is kept as typed, and a drive or root (`C:`, `/`), which names no
    file to add `suffix` to, as it is. Nothing typed is `folder` itself."""
    name = typed_name(typed)
    if not name:
        return folder
    path = Path(name)
    try:
        path = path.expanduser()
    except RuntimeError:  # "~al", half of "~alice": no such home folder
        pass
    if not path.anchor:
        path = folder / path
    endings = tuple(ending.lower() for ending in (suffix, *keep))
    if suffix and path.name and not path.name.lower().endswith(endings):
        path = path.with_name(path.name + suffix)
    return path


def names_a_folder(typed: str, folder: Path, written: Path) -> bool:
    """Whether a form's File field names a folder, not a file to write:
    one typed with a separator, `.` or `..` on the end (made or not), a
    drive or root (`C:`, `/`, `\\\\server\\share`), one that is a folder as
    typed, or `written` (the file it would write, its suffix added) being
    a folder. With nothing typed only `written` counts: the form names the
    file itself."""
    name = typed_name(typed)
    if name.endswith(("/", "\\")) or re.split(r"[/\\]", name)[-1] in (".", ".."):
        return True
    if name:
        path = typed_file(name, folder)
        if not path.name or path.is_dir():
            return True
    return written.is_dir()
