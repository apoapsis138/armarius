"""Pictures nothing shows, and tidying them away (admin pictures tidy).

A picture a seat sent up whose change was refused or never came, a portrait
replaced or a map whose picture changed, stays in its kind's folder with
nothing naming it. `unused` finds them: every file in a Picture kind's
folder (picture_files.KINDS) whose name appears nowhere in a saga, a saga
backup, an export or a Chronicle in the data folder. `remove` takes them
away, checking again first, so a picture something has come to name since
it was listed is kept.

A picture is kept when its name is any text in those files, whatever the
field: a picture Handout names its picture inside its source
("picture:maps:NAME"), a Chronicle's Scene and Show entries name theirs,
and a newer app may name one where this one doesn't look. Pictures are
named by a hash of their bytes, so a name appearing by chance costs
nothing but a picture kept.

A picture written in the last GRACE seconds is never counted: one just
sent up waits for the change that names it, and one just chosen waits for
its form's save (choosing one already here marks it new again:
picture_files.store_local).
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from . import incoming, paths, picture_files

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

    def path(self) -> Path:
        return picture_files.KINDS[self.folder].directory() / self.name


class CantTell(Exception):
    """A saga or saga backup couldn't be read: it might name any picture,
    so none may be removed. The message says which file, and why."""


def size_words(size: int) -> str:
    """A file's size as a person reads it: 3.0 MB, or 12 KB under a MB."""
    kilobytes = math.ceil(size / 1024)
    if kilobytes < 1024:
        return f"{kilobytes} KB"
    return f"{size / picture_files.MB:.1f} MB"


def _texts(value: object) -> Iterator[str]:
    """Every piece of text in a JSON value, keys aside."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for inner in value.values():
            yield from _texts(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from _texts(inner)


def _names(value: object) -> set[str]:
    """The file names a JSON value could name: each text, and its last
    part after a ':' or '/' (a picture Handout's source)."""
    found: set[str] = set()
    for text in _texts(value):
        found |= {text, text.rpartition(":")[2], text.rpartition("/")[2]}
    return found


def _where(path: Path) -> str:
    return path.relative_to(paths.data_dir()).as_posix()


def _saga_names() -> set[str]:
    """The names in every saga file and saga backup; CantTell for one that
    can't be read."""
    sagas = paths.data_dir() / paths.SAGAS
    found: set[str] = set()
    for folder in (sagas, sagas / "backups"):
        for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
            try:
                found |= _names(incoming.read_json(path))
            except (OSError, ValueError) as problem:
                raise CantTell(
                    f"{_where(path)} can't be read ({problem}), so it might "
                    "name any picture."
                ) from problem
    return found


def _export_names() -> set[str]:
    """The names in every export. The exports folder is the person's own
    too: a file there that isn't JSON names nothing."""
    folder = paths.data_dir() / paths.EXPORTS
    found: set[str] = set()
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            found |= _names(incoming.read_json(path))
        except OSError, ValueError:
            continue
    return found


def _chronicle_names() -> set[str]:
    """The names in every Chronicle's entries, a line each. A line cut
    short by a write under way names nothing; the whole line is read next
    time."""
    folder = paths.data_dir() / paths.CHRONICLES
    found: set[str] = set()
    for path in sorted(folder.glob("*/*.jsonl")) if folder.is_dir() else []:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, ValueError) as problem:
            raise CantTell(
                f"{_where(path)} can't be read ({problem}), so it might name "
                "any picture."
            ) from problem
        for line in lines:
            try:
                found |= _names(json.loads(line))
            except ValueError:
                continue
    return found


def named() -> set[str]:
    """Every picture name a saga, saga backup, export or Chronicle holds;
    CantTell when one of them can't say."""
    return _saga_names() | _export_names() | _chronicle_names()


def unused() -> list[Unused]:
    """The pictures nothing names and none has written in GRACE, by
    folder and name."""
    keep = named()
    now = time.time()
    found: list[Unused] = []
    for folder, kind in sorted(picture_files.KINDS.items()):
        directory = kind.directory()
        for path in sorted(directory.iterdir()) if directory.is_dir() else []:
            if path.name in keep or not picture_files.safe_name(path.name):
                continue
            try:
                if not path.is_file() or now - path.stat().st_mtime < GRACE:
                    continue
                size = path.stat().st_size
            except OSError:
                continue  # gone since it was listed
            found.append(Unused(folder, path.name, size))
    return found


@dataclass(frozen=True)
class Removed:
    """What `remove` did: the pictures removed, and those that couldn't be
    (held open by another program, or not this user's)."""

    removed: list[Unused]
    failed: list[Unused]


def remove(listed: Iterable[Unused]) -> Removed:
    """Remove those of `listed` that nothing names still."""
    still = set(unused())
    removed: list[Unused] = []
    failed: list[Unused] = []
    for each in listed:
        if each not in still:
            continue
        try:
            each.path().unlink(missing_ok=True)
        except OSError:
            failed.append(each)
        else:
            removed.append(each)
    return Removed(removed, failed)
