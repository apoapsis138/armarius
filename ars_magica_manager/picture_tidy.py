"""Pictures nothing shows, and tidying them away (admin pictures tidy).

A picture a seat sent up whose change was refused or never came, a portrait
replaced or a map whose picture changed, stays in its kind's folder with
nothing naming it. `unused` finds them: every file in a Picture kind's
folder (picture_files.KINDS) that no saga, saga backup or export in the
data folder names. `remove` takes them away, checking again first, so a
picture something has come to name since it was listed is kept.

A picture written in the last GRACE seconds is never counted: one just
sent up waits for the change that names it, and one just chosen waits for
its form's save.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import incoming, paths, picture_files, record_links, storage

#: How long a new picture is left alone, in seconds: a day.
GRACE = 24 * 60 * 60


@dataclass(frozen=True)
class Unused:
    """A picture nothing names: its kind's folder, its name and its size."""

    folder: str
    name: str
    size: int

    @property
    def place(self) -> str:
        """Where it is in the data folder, as the list prints it."""
        return f"{self.folder}/{self.name}"


class CantTell(Exception):
    """A saga, saga backup or export couldn't be read, or a newer Armarius
    saved it: it might name any picture, so none may be removed. The
    message says which file, and why."""


def _named_in(path: Path) -> list[tuple[str, str]]:
    """The pictures a saga file, saga backup or export names; CantTell
    when that can't be known."""
    where = path.relative_to(paths.data_dir()).as_posix()
    try:
        data: Any = incoming.read_json(path)
    except (OSError, ValueError) as problem:
        raise CantTell(
            f"{where} can't be read ({problem}), so it might name any picture."
        ) from problem
    if not isinstance(data, dict):
        raise CantTell(f"{where} isn't a saga or an export.")
    if storage.is_newer_version(data.get("app_version")):
        raise CantTell(
            f"{where} was saved by a newer Armarius, which may name pictures "
            "where this one doesn't look: update this one first."
        )
    saga = data.get("saga")
    inner = record_links.pictures_in_data(saga) if isinstance(saga, dict) else []
    return record_links.pictures_in_data(data) + inner


def _files_naming() -> Iterable[Path]:
    """Every saga file, saga backup and export in the data folder."""
    sagas = paths.data_dir() / paths.SAGAS
    for folder in (sagas, sagas / "backups", paths.data_dir() / paths.EXPORTS):
        if folder.is_dir():
            yield from sorted(folder.glob("*.json"))


def named() -> set[tuple[str, str]]:
    """Every picture a saga, saga backup or export names, as (folder,
    name); CantTell when one of them can't say."""
    found: set[tuple[str, str]] = set()
    for path in _files_naming():
        found.update(_named_in(path))
    return found


def unused(now: Callable[[], float] = time.time) -> list[Unused]:
    """The pictures nothing names and none has written in GRACE, by
    folder and name."""
    keep = named()
    found: list[Unused] = []
    for folder, kind in sorted(picture_files.KINDS.items()):
        directory = kind.directory()
        if not directory.is_dir():
            continue
        for path in sorted(directory.iterdir()):
            if not picture_files.safe_name(path.name) or not path.is_file():
                continue
            if (folder, path.name) in keep:
                continue
            stat = path.stat()
            if now() - stat.st_mtime < GRACE:
                continue
            found.append(Unused(folder, path.name, stat.st_size))
    return found


def remove(listed: Iterable[Unused]) -> list[Unused]:
    """Remove those of `listed` that nothing names still: the ones
    removed."""
    still = {(u.folder, u.name) for u in unused()}
    removed: list[Unused] = []
    for each in listed:
        if (each.folder, each.name) not in still:
            continue
        path = picture_files.KINDS[each.folder].directory() / each.name
        path.unlink(missing_ok=True)
        removed.append(each)
    return removed
