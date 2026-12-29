"""Taking a saga out of the save folder: its file, its Pictures and its season
snapshot, by whatever moves one of them to the system's Recycle Bin.

Nothing here deletes a file for good. The saga is held as its one writer
holds it meanwhile, so one that is open or hosted, in this process or any
other, is refused. So is one only being read, as the delete begins: a reader
that comes later finds what is still there. Its `.lock` file stays, as `writer.claim` says why.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Final

from . import pictures
from .errors import ReadOnlySaga, StoreError, UnreadableSaga
from .snapshot import snapshot_path
from .writer import claim, release, settle

_IN_USE: Final = (
    "The saga is open in another window or program. Close it there, then delete it."
)
_GONE: Final = "The saga's file is no longer in the save folder."
#: Moves a file or folder to the Recycle Bin whole; False, leaving it as it
#: is, if it can't.
Trash = Callable[[Path], bool]


def file_id(path: Path) -> int:
    """Which file is at `path`: a number it keeps however it is changed, and
    another file put there hasn't. 0 for none."""
    try:
        return path.stat().st_ino
    except OSError:
        return 0


def trash_saga(path: Path, file: int, trash: Trash) -> None:
    """Move the saga at `path` to the Recycle Bin, if it is still the one whose
    `file_id` is `file`. StoreError, in words for whoever asked, if any of it is
    still in the save folder.

    The saga's file goes after the files beside it, so that until all of those
    are gone it is still in the Saga list, to be deleted again."""
    if not path.is_file():
        raise StoreError(_GONE)
    if not os.access(path, os.W_OK):
        raise ReadOnlySaga(f"{path.name} is read-only, so it can't be deleted.")
    try:
        held = claim(path)
    except UnreadableSaga:
        raise
    except StoreError:
        raise StoreError(_IN_USE) from None
    try:
        if file_id(path) != file:
            raise StoreError(_GONE)
        if not settle(path):
            raise StoreError(_IN_USE)
        moved = False
        for each in _files_of(path):
            if not trash(each):
                raise StoreError(_stayed(each.name, partly=moved))
            moved = True
    finally:
        release(held)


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
    beside = [path.with_name(path.name + end) for end in ("-wal", "-shm")]
    for each in (pictures.folder_of(path), snapshot_path(path), *beside, path):
        if os.path.lexists(each):
            yield each
