"""Making a saga file whole or not at all.

It is built in a hidden folder of its own beside its target, and takes its
real name only once it is complete, never in place of a file already there.
One that fails removes what it made; if the app is killed, or the system
won't delete it, the hidden folder may stay, never half a saga.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from ..records import SagaInfo
from . import pictures
from .repository import SagaStore


def create_saga(path: Path, info: SagaInfo) -> None:
    """Make a new, empty saga at `path` and leave it closed. FileExistsError
    if one is already there; otherwise as `SagaStore.create`."""
    make_at(path, lambda built: SagaStore.create(built, info).close())


def make_at(path: Path, build: Callable[[Path], None]) -> None:
    """Have `build` make a saga, and any Pictures folder of it, at the path
    it is given, then move them to `path`. FileExistsError if a saga is
    there, or what one left behind: its Pictures, or a `-wal` that SQLite
    would read into the new file. An empty `-wal` holds nothing: reading a
    saga leaves one beside it.

    Pattern: Template Method, with `build` as its one open step."""
    folder = pictures.folder_of(path)
    log = path.with_name(path.name + "-wal")
    if os.path.lexists(path) or os.path.lexists(folder) or _holds_any(log):
        raise FileExistsError(f"{path.name} already exists.")
    workshop = Path(tempfile.mkdtemp(prefix=".making-", dir=path.parent))
    built = workshop / path.name
    moved_folder = False
    try:
        build(built)
        if pictures.folder_of(built).exists():
            pictures.folder_of(built).rename(folder)
            moved_folder = True
        _publish(built, path)
    except BaseException:
        if moved_folder:
            shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(workshop, ignore_errors=True)


def _holds_any(log: Path) -> bool:
    """Whether there is anything in `log`, asked once: whoever is reading the
    saga may take an empty one away at any time."""
    try:
        return log.lstat().st_size > 0
    except FileNotFoundError:
        return False


def _publish(source: Path, target: Path) -> None:
    """Give the finished file `source` the name `target`, never in place of
    a file already there, however lately made (FileExistsError). A hard link
    does it in one step, so `target` never names half a file; on a drive
    without them, so does a move on Windows, which there replaces nothing."""
    try:
        os.link(source, target)
    except FileExistsError:
        raise
    except OSError:
        if sys.platform == "win32":
            source.rename(target)
        else:
            _copy_new(source, target)


def _copy_new(source: Path, target: Path) -> None:
    """For a drive without hard links, where a move would replace: copy `source` to a file created new
    at `target`, removing it if the copy fails. Only a crash mid-copy can
    leave part of it there."""
    with source.open("rb") as reading, target.open("xb") as writing:
        try:
            shutil.copyfileobj(reading, writing)
            writing.flush()
            os.fsync(writing.fileno())
        except BaseException:
            writing.close()
            target.unlink(missing_ok=True)
            raise
