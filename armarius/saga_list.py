"""The save folder: what the Saga list shows of each saga in it, read without
opening it for writing, making a new one there, and deleting one."""

from __future__ import annotations

import ntpath
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from .commands import Refused
from .port import byline
from .records import Character, Covenant, SagaInfo
from .seats import DESKTOP, readable
from .store import (
    FileId,
    SagaReader,
    StoreError,
    Trash,
    UnreadableSaga,
    create_saga,
    file_id,
    put_back_unfinished,
    trash_saga,
)

SAGA_SUFFIX = ".armarius"
#: What Windows allows in no file name, kept out of every saga's so that it
#: can be taken to another computer.
_NOT_IN_A_FILE_NAME: Final = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
#: The longest file name a saga is given, in bytes, before its suffix. The
#: files beside it are named for it too, and Windows allows a path 260
#: characters.
_FILE_NAME_BYTES: Final = 80


@dataclass(frozen=True, slots=True)
class ListedSaga:
    """A saga file as its card shows it. One that can't be read (a newer
    Armarius saved it, or an older one, or it is damaged) is listed by its
    file's name, with no line under it or counts, and opening it says why or
    brings it up to date."""

    path: Path
    name: str
    #: Which file is at `path`, by `file_id`.
    file: FileId
    #: Its storyguide, if one is named, and its season.
    byline: str = ""
    #: How many covenants and characters the host may read; None if the saga
    #: can't be read. Any hidden from them are not counted (ADR 0015).
    counts: tuple[int, int] | None = None
    #: Whether a delete of it was cut short, and it is whole again only now.
    put_back: bool = False


def listed_sagas(folder: Path) -> list[ListedSaga]:
    """The sagas in `folder`, by file name; none if there is no folder. One that
    a delete, cut short, left without its last changes gets them back first."""
    found = sorted(folder.glob(f"*{SAGA_SUFFIX}"))
    return [_listed(path) for path in found if path.is_file()]


def _listed(path: Path) -> ListedSaga:
    put_back = put_back_unfinished(path)
    file = file_id(path)
    try:
        with SagaReader.open(path) as saga, saga.snapshot():
            info = saga.info()
            covenants = readable(saga, Covenant, DESKTOP)
            characters = readable(saga, Character, DESKTOP)
    except StoreError:
        return ListedSaga(path, path.stem, file, put_back=put_back)
    counts = len(covenants), len(characters)
    return ListedSaga(path, info.name, file, byline(info), counts, put_back)


def make_saga(folder: Path, info: SagaInfo) -> Path | Refused:
    """The file of a new, empty saga in `folder`, which is made if it isn't
    there, or why there is none. A file already there is never written over,
    and one that fails is not left behind."""
    name = _file_name(info.name)
    path = folder / f"{name}{SAGA_SUFFIX}"
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        return _not_made(folder, error)
    try:
        create_saga(path, info)
    except FileExistsError:
        there = (
            f"A saga file named {name} is already"
            if os.path.lexists(path)
            else f"Files an older saga named {name} left are still"
        )
        return Refused(
            "invalid", f"{there} in the save folder. Give this saga another name."
        )
    except (StoreError, OSError) as error:
        return _not_made(folder, error)
    return path


def delete_saga(saga: ListedSaga, trash: Trash) -> Refused | None:
    """Move the saga `saga` listed, with its pictures, to the Recycle Bin by
    `trash`; why not, if it is still there or any part of it is."""
    try:
        trash_saga(saga.path, saga.file, trash)
    except StoreError as error:
        return Refused("invalid", str(error))
    return None


def unfinished_delete(saga: ListedSaga) -> str:
    """What the host is told of a `saga` that was put back."""
    return (
        f"Deleting {saga.name} didn't finish, so it's still in your list. "
        "Delete it again if you still want it gone."
    )


def _file_name(name: str) -> str:
    """The saga `name` as its file's, before the suffix: as it is but for
    what a file name can't hold, and cut short if it is too long."""
    kept = _NOT_IN_A_FILE_NAME.sub("-", name).encode(errors="ignore")
    cut = kept[:_FILE_NAME_BYTES].decode(errors="ignore").strip(" .")
    if not cut or ntpath.isreserved(cut + SAGA_SUFFIX):
        return f"Saga {cut}".strip()
    return cut


def _not_made(folder: Path, error: StoreError | OSError) -> Refused:
    """The refusal for `error`, in the system's own words where it has any."""
    cause = (isinstance(error, UnreadableSaga) and error.__cause__) or error
    system = cause.strerror if isinstance(cause, OSError) else None
    why = (system or str(cause)).rstrip(".")
    return Refused("invalid", f"The saga can't be saved in {folder}: {why}.")
