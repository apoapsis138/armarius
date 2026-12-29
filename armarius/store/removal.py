"""Taking a saga out of the save folder: its file, its Pictures and its season
snapshot, by whatever moves one of them to the system's Recycle Bin.

Nothing here deletes a file for good. The saga is held as its one writer
holds it meanwhile, so one that is open or hosted, in this process or any
other, is refused. So is one only being read, as the delete begins: a reader
that comes later finds what is still there. Its `.lock` file stays, as `writer.claim` says why.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from collections.abc import Callable, Iterator
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Final, cast

from . import pictures
from .errors import NewerSaga, NotASaga, ReadOnlySaga, StoreError, UnreadableSaga
from .reader import connect_reader, readable, saga_version, sqlite_code
from .schema import MIGRATIONS
from .snapshot import snapshot_path
from .workshop import holds_any, publish
from .writer import claim, nobody_has, release, settle

_IN_USE: Final = (
    "The saga is open in another window or program. Close it there, then delete it."
)
_GONE: Final = "The saga's file is no longer in the save folder."
#: How the names end of the files SQLite keeps changes in, to make or undo.
_LOGS: Final = ("-wal", "-journal")
#: How the name begins of the folder a delete keeps copies in until it is done,
#: and the file there of each one's SHA-256 by its name, and the saga's own.
_STAGE: Final = ".deleting-"
_SUMS: Final = "sums.json"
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


def put_back_unfinished(path: Path) -> bool:
    """Put back the last changes of the saga at `path` if a delete, cut short,
    left it without them; whether one was. Nothing is put back while the saga is
    in use or being deleted, and `_put_back` says when else. Of several deletes
    cut short, only the last had the last changes."""
    if not path.is_file():
        return False
    found = path.parent.glob(f"{_STAGE}*/{_SUMS}")
    stages = [each.parent for each in found if not _linked(each, each.parent)]
    stages = [each for each in stages if path.name in _sums_in(each)]
    if not stages:
        return False
    try:
        held = claim(path)
    except StoreError:
        return False
    try:
        if not nobody_has(path):
            return False
        saga = _sum(path)
        stages = [each for each in stages if _sums_in(each).get(path.name) == saga]
        made = [(each / _SUMS).stat().st_mtime_ns for each in stages]
        last = [each for each, at in zip(stages, made, strict=True) if at == max(made)]
        # Of two made at the same moment, neither is known to be the last.
        return len(last) == 1 and _put_back(path, last[0])
    except OSError:
        return False
    finally:
        release(held)


def _move(path: Path, trash: Trash) -> None:
    """Move each file of the saga by `trash`. Changes `settle` couldn't put in
    the saga's file are copied first, and put back if that file stays: here, or
    by `put_back_unfinished` if this is cut short."""
    try:
        stage = _copied(path)
    except OSError as error:
        raise UnreadableSaga(
            f"{path.name} can't be deleted: {error.strerror}."
        ) from error
    moved = False
    for each in _files_of(path):
        if not trash(each):
            if stage:
                _put_back(path, stage)
            raise StoreError(_stayed(each.name, partly=moved))
        moved = True
    if stage:
        shutil.rmtree(stage, ignore_errors=True)


def _copied(path: Path) -> Path | None:
    """A new folder with a copy of each file SQLite keeps the saga's changes in,
    and the sums of those and of the saga's file; None if there are no changes."""
    logs = [each for each in _logs(path) if holds_any(each)]
    if not logs:
        return None
    stage = Path(tempfile.mkdtemp(prefix=_STAGE, dir=path.parent))
    try:
        for log in logs:
            shutil.copy2(log, stage / log.name)
        sums = {each.name: _sum(each) for each in (path, *logs)}
        (stage / _SUMS).write_text(json.dumps(sums), encoding="utf-8")
    except OSError:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return stage


def _put_back(path: Path, stage: Path) -> bool:
    """Put the copies in `stage` back beside the saga at `path`, which the
    caller holds; whether each is there now, and `stage` done with. They stay
    in it if the saga's file or a copy isn't as it was, if anything else is
    there now, or if one can't be put back. An empty file, which reading a saga
    leaves, is nothing. A link is never followed."""
    sums = _sums_in(stage)
    logs = [each for each in _logs(path) if each.name in sums]
    if _linked(*logs, *(stage / each.name for each in logs)):
        return False
    if any(each.is_dir() for each in logs):
        return False
    try:
        gone = [each for each in logs if not holds_any(each)]
        now = [path, *(stage / each.name if each in gone else each for each in logs)]
        if not logs or any(sums.get(each.name) != _sum(each) for each in now):
            return False
        for log in gone:
            _take_empty(log, stage / "aside")
            publish(stage / log.name, log)
    except OSError:
        return False
    shutil.rmtree(stage, ignore_errors=True)
    # If it won't go, what was put back before is not told of again.
    return bool(gone) or not os.path.lexists(stage)


def _take_empty(log: Path, aside: Path) -> None:
    """Take away an empty `log`, if there is one; FileExistsError, leaving it
    there, if it was written to a moment ago. One that was, and was still
    `aside` when Armarius was killed, is put there again."""
    if not holds_any(aside):
        with contextlib.suppress(FileNotFoundError):
            log.replace(aside)
    if holds_any(aside):
        publish(aside, log)
        aside.unlink(missing_ok=True)
        raise FileExistsError(f"{log.name} is in use.")


def _linked(*paths: Path) -> bool:
    return any(each.is_symlink() or each.is_junction() for each in paths)


def _sums_in(stage: Path) -> dict[str, object]:
    """What `_copied` wrote of the files in `stage`; nothing if it can't be read."""
    try:
        with (stage / _SUMS).open("rb") as file:
            # `_copied` writes less. A longer one could be too much to read.
            sums = json.loads(file.read(4096))
    except OSError, ValueError:
        return {}
    return cast("dict[str, object]", sums) if isinstance(sums, dict) else {}


def _sum(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _read_only(path: Path) -> bool:
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        return False
    # Linux's root may write to any file, whatever its mode.
    return not mode & 0o222 or not os.access(path, os.W_OK)


def _logs(path: Path) -> list[Path]:
    """The files SQLite keeps the saga's changes in, there or not."""
    return [path.with_name(path.name + end) for end in _LOGS]


def _beside(path: Path) -> list[Path]:
    """SQLite's own files for the saga at `path`, there or not."""
    return [*_logs(path), path.with_name(path.name + "-shm")]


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
