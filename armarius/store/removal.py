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
import tempfile
from collections.abc import Callable, Iterator
from contextlib import closing, suppress
from pathlib import Path
from typing import Final

from . import pictures
from .errors import NewerSaga, NotASaga, ReadOnlySaga, StoreError, UnreadableSaga
from .reader import connect_reader, readable, saga_version
from .schema import MIGRATIONS
from .snapshot import snapshot_path
from .workshop import holds_any
from .writer import claim, release, settle

_IN_USE: Final = (
    "The saga is open in another window or program. Close it there, then delete it."
)
_GONE: Final = "The saga's file is no longer in the save folder."
#: Moves a file or folder to the Recycle Bin whole; False, leaving it as it
#: is, if it can't.
Trash = Callable[[Path], bool]


#: Which file is at a path, and which saga is in it.
FileId = tuple[object, ...]


def file_id(path: Path) -> FileId:
    """Which saga is at `path`: the file's number, which some disks give again
    to a later file, and the saga's own id, neither of which a change to the
    saga alters. A file `settle` leaves as it is may have its size and time for
    an id. An older saga may have none. Empty for no file."""
    try:
        file = path.stat()
    except OSError:
        return ()
    number = (file.st_dev, file.st_ino)
    try:
        with closing(connect_reader(path)) as saga, readable(path):
            [(saga_id,)] = saga.execute("SELECT saga_id FROM saga").fetchall()
        return *number, saga_id
    except StoreError, ValueError:
        pass
    try:
        saga_version(path, len(MIGRATIONS))
    except NotASaga, NewerSaga:
        return *number, file.st_size, file.st_mtime_ns
    except StoreError:
        pass
    return number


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
        if not settle(path):
            raise StoreError(_IN_USE)
        if file_id(path) != file:
            raise StoreError(_GONE)
        _move(path, trash)
    finally:
        release(held)


def _move(path: Path, trash: Trash) -> None:
    """Move each file of the saga by `trash`. Changes `settle` couldn't put in
    the saga's file are copied first, and put back if that file stays."""
    log, _ = _beside(path)
    stage: Path | None = None
    try:
        if holds_any(log):
            stage = Path(tempfile.mkdtemp(prefix=".deleting-", dir=path.parent))
            shutil.copy2(log, stage / log.name)
    except OSError as error:
        _discard(stage)
        raise UnreadableSaga(
            f"{path.name} can't be deleted: {error.strerror}."
        ) from error
    moved = False
    try:
        for each in _files_of(path):
            if not trash(each):
                if stage and not os.path.lexists(log):
                    # If it can't be, it is still in the Recycle Bin.
                    with suppress(OSError):
                        (stage / log.name).replace(log)
                raise StoreError(_stayed(each.name, partly=moved))
            moved = True
    finally:
        _discard(stage)


def _discard(stage: Path | None) -> None:
    if stage:
        shutil.rmtree(stage, ignore_errors=True)


def _read_only(path: Path) -> bool:
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        return False
    # Linux's root may write to any file, whatever its mode.
    return not mode & 0o222 or not os.access(path, os.W_OK)


def _beside(path: Path) -> tuple[Path, Path]:
    """SQLite's `-wal` and `-shm` for the saga at `path`."""
    return path.with_name(path.name + "-wal"), path.with_name(path.name + "-shm")


def _stayed(name: str, *, partly: bool) -> str:
    if partly:
        return (
            f"Part of the saga is in the Recycle Bin, but {name} couldn't be moved "
            "there. Delete the saga again, or restore the rest from the Recycle Bin."
        )
    return f"{name} couldn't be moved to the Recycle Bin, so nothing was deleted."


def _files_of(path: Path) -> Iterator[Path]:
    """What there is of the saga, asked as each is reached. Only one `settle`
    left as it was has a `-wal` or `-shm`."""
    around = pictures.folder_of(path), snapshot_path(path), *_beside(path)
    for each in (*around, path):
        if os.path.lexists(each):
            yield each
