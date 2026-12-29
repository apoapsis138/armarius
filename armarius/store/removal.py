"""Taking a saga out of the save folder: its file, its Pictures and its season
snapshot, by whatever moves one of them to the system's Recycle Bin.

Nothing here deletes a file for good. The saga is held as its one writer
holds it meanwhile, so one that is open or hosted, in this process or any
other, is refused. So is one only being read, as the delete begins: a reader
that comes later finds what is still there. Its `.lock` file stays, as `writer.claim` says why.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import tempfile
from collections.abc import Callable, Iterator
from contextlib import closing, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from . import pictures
from .errors import NewerSaga, NotASaga, ReadOnlySaga, StoreError, UnreadableSaga
from .reader import connect_reader, readable, saga_version, sqlite_code
from .schema import MIGRATIONS
from .snapshot import snapshot_path
from .workshop import holds_any
from .writer import claim, release, settle

_IN_USE: Final = (
    "The saga is open in another window or program. Close it there, then delete it."
)
_GONE: Final = "The saga's file is no longer in the save folder."
#: How the names end of the files SQLite keeps changes in, to make or undo.
_LOGS: Final = ("-wal", "-journal")
#: Moves a file or folder to the Recycle Bin whole; False, leaving it as it
#: is, if it can't.
Trash = Callable[[Path], bool]


@dataclass(frozen=True, slots=True)
class FileId:
    """Which saga is at a path. The file's number, which no change to the file
    alters, may on some disks be given again to a later file, so `saga` says
    which saga is in it."""

    number: tuple[int, int] | None  #: None for no file
    #: The saga's own id, or the size and time of a file `settle` leaves as it
    #: is. Empty for a saga older than those ids; None if it couldn't be read.
    saga: str | tuple[int, int] | None

    def may_be(self, other: FileId) -> bool:
        """Whether nothing that could be read tells the two apart."""
        return self.number == other.number and (
            None in (self.saga, other.saga) or self.saga == other.saga
        )


def file_id(path: Path) -> FileId:
    """Which saga is at `path` now, as far as it can be read."""
    try:
        file = path.stat()
    except OSError:
        return FileId(None, None)
    try:
        saga = _saga_in(path)
    except StoreError:
        saga = None
    return FileId((file.st_dev, file.st_ino), saga)


def _saga_in(path: Path) -> str | tuple[int, int]:
    """`FileId.saga` for the file at `path`; StoreError if it can't be read."""
    try:
        with closing(connect_reader(path)) as saga, readable(path):
            row = saga.execute("SELECT saga_id FROM saga").fetchone()
            return str(row[0]) if row else ""
    except UnreadableSaga as error:
        # No such column, or damage. Anything else may pass.
        if sqlite_code(error) & 0xFF not in (
            sqlite3.SQLITE_ERROR,
            sqlite3.SQLITE_CORRUPT,
            sqlite3.SQLITE_NOTADB,
        ):
            raise
    try:
        saga_version(path, len(MIGRATIONS))
    except NotASaga, NewerSaga:
        try:
            file = path.stat()
        except OSError:
            raise StoreError(_GONE) from None
        return file.st_size, file.st_mtime_ns
    return ""


def trash_saga(path: Path, file: FileId, trash: Trash) -> None:
    """Move the saga at `path` to the Recycle Bin, if it is still the one whose
    `file_id` is `file`. StoreError, in words for whoever asked, if any of it is
    still in the save folder.

    The saga's file goes after the files beside it, so that until all of those
    are gone it is still in the Saga list, to be deleted again."""
    if not path.is_file():
        raise StoreError(_GONE)
    for each in (path, *_beside(path)):
        if _read_only(each):
            raise ReadOnlySaga(f"{each.name} is read-only, so it can't be deleted.")
    try:
        held = claim(path)
    except UnreadableSaga:
        raise
    except StoreError:
        raise StoreError(_IN_USE) from None
    try:
        # Asked first, so that another saga in its place is not changed, and
        # again once whatever kept it from being read is past.
        if not file_id(path).may_be(file):
            raise StoreError(_GONE)
        if not settle(path):
            raise StoreError(_IN_USE)
        _saga_in(path)
        if not file_id(path).may_be(file):
            raise StoreError(_GONE)
        _move(path, trash)
    finally:
        release(held)


def _move(path: Path, trash: Trash) -> None:
    """Move each file of the saga by `trash`. Changes `settle` couldn't put in
    the saga's file are copied first, and put back if that file stays."""
    logs = [each for each in _beside(path) if each.name.endswith(_LOGS)]
    stage: Path | None = None
    try:
        logs = [each for each in logs if holds_any(each)]
        if logs:
            stage = Path(tempfile.mkdtemp(prefix=".deleting-", dir=path.parent))
            for log in logs:
                shutil.copy2(log, stage / log.name)
    except OSError as error:
        if stage:
            shutil.rmtree(stage, ignore_errors=True)
        raise UnreadableSaga(
            f"{path.name} can't be deleted: {error.strerror}."
        ) from error
    moved = False
    for each in _files_of(path):
        if not trash(each):
            if stage:
                _put_back(stage, logs)
            raise StoreError(_stayed(each.name, partly=moved))
        moved = True
    if stage:
        shutil.rmtree(stage, ignore_errors=True)


def _put_back(stage: Path, logs: list[Path]) -> None:
    """Put back each of `logs` that has gone from its copy in `stage`, which
    stays if any can't be."""
    for log in logs:
        if not os.path.lexists(log):
            with suppress(OSError):
                (stage / log.name).replace(log)
    if all(os.path.lexists(log) for log in logs):
        shutil.rmtree(stage, ignore_errors=True)


def _read_only(path: Path) -> bool:
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        return False
    # Linux's root may write to any file, whatever its mode.
    return not mode & 0o222 or not os.access(path, os.W_OK)


def _beside(path: Path) -> list[Path]:
    """SQLite's own files for the saga at `path`, there or not."""
    return [path.with_name(path.name + end) for end in (*_LOGS, "-shm")]


def _stayed(name: str, *, partly: bool) -> str:
    if partly:
        return (
            f"Part of the saga is in the Recycle Bin, but {name} couldn't be moved "
            "there. Delete the saga again, or restore the rest from the Recycle Bin."
        )
    return f"{name} couldn't be moved to the Recycle Bin, so nothing was deleted."


def _files_of(path: Path) -> Iterator[Path]:
    """What there is of the saga, asked as each is reached. Only one `settle`
    left as it was has any of SQLite's."""
    around = pictures.folder_of(path), snapshot_path(path), *_beside(path)
    for each in (*around, path):
        if os.path.lexists(each):
            yield each
