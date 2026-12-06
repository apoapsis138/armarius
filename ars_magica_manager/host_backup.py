"""A hosted saga's backup, taken while it is in use (admin backup).

One zip per backup, named for the saga and the moment (UTC), holding the
saga's file and its Remote seat files laid out as in the data folder
(`sagas/ID.json`, `remote/NAME-devices.json`, its Sessions' Chronicles
`chronicles/ID/SESSION.jsonl`, its Players' arrangements of their
Handouts `shows/ID/...`, and the pictures it names, those seats sent
included, in their kind's folder `maps/NAME.png`), so restoring is
unzipping into the data folder. Each file is read under the lock every
writer of it holds, so a backup taken while players save is whole: never
half of one save and half of the next. Pictures have no lock: one sent
by a seat is named for a hash of its bytes and never written over, but a
portrait changed, or a map brought in, just as it is copied may be caught
half written, and is whole again in the next backup. A picture that
can't be copied costs that picture alone, never the saga's backup.

The host key is never in it. Keys live apart, in the keychain or the key
folder (ADR 0022), and are kept, or lost and replaced, on their own: a
lost key costs a re-invite, a leaked backup that held one would cost the
saga's secrecy.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import tempfile
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import (
    chronicle,
    handout_arrangement,
    incoming,
    paths,
    picture_files,
    record_links,
    storage,
)
from .files import held_lock
from .remote.folder import lock_of, saga_remote_files
from .remote.key_files import FOLDER_VARIABLE

#: Where backups go when no folder is given (the container sets it).
BACKUPS_VARIABLE = "ARMARIUS_BACKUPS"
#: The compose file's setting for the backups folder on the host.
BACKUPS_DIR = "BACKUPS_DIR"
#: How many of a saga's backups are kept unless told otherwise.
KEEP = 30
_STAMP = "%Y%m%dT%H%M%SZ"


class UpgradeBackupError(Exception):
    """The backup an upgrade is due couldn't be taken: why, and what to do."""


@dataclass(frozen=True)
class Backup:
    """The backup made: its zip, each file's place in it, the older
    backups removed, and the pictures the saga names that weren't here to
    copy (`maps/NAME.png`)."""

    path: Path
    files: tuple[str, ...]
    removed: tuple[Path, ...]
    missing: tuple[str, ...] = ()


def backups_folder(given: str | None) -> Path:
    """The folder `given`, else ARMARIUS_BACKUPS's, else ValueError."""
    chosen = (given or os.environ.get(BACKUPS_VARIABLE, "")).strip()
    if not chosen:
        raise ValueError(
            f"Say where backups go: --to FOLDER, or set {BACKUPS_VARIABLE}."
        )
    return Path(chosen)


#: A version as the app records it (5.3.0), as an upgrade's backup is named.
_VERSION = r"\d+(?:\.\d+)*"


def _name_pattern(saga_id: str) -> re.Pattern[str]:
    """A backup's name: the saga, the moment, the version it was taken
    before (an upgrade's backup only), and a count for two in one second."""
    return re.compile(
        rf"{re.escape(saga_id)}-(?P<moment>\d{{8}}T\d{{6}}Z)"
        rf"(?:-before-(?P<before>{_VERSION}))?(?:-(?P<count>\d+))?\.zip"
    )


def _named(folder: Path, saga_id: str) -> list[tuple[Path, re.Match[str]]]:
    """The saga's backups in `folder` with their names read, oldest first
    (two in one second in the order they were taken)."""
    if not folder.is_dir():
        return []
    pattern = _name_pattern(saga_id)
    found = [(p, m) for p in folder.iterdir() if (m := pattern.fullmatch(p.name))]
    found.sort(key=lambda pm: (pm[1]["moment"], int(pm[1]["count"] or 0)))
    return found


def saga_backups(folder: Path, saga_id: str) -> list[Path]:
    """The saga's backups in `folder`, oldest first (two in one second in
    the order they were taken)."""
    return [path for path, _ in _named(folder, saga_id)]


def missing_note(missing: tuple[str, ...]) -> str | None:
    """What to say of the pictures a backup left out; None for none."""
    if not missing:
        return None
    count = len(missing)
    return (
        f"{count} {'picture' if count == 1 else 'pictures'} the saga names "
        "couldn't be copied (not in the data folder, or not readable), so "
        f"the backup leaves {'it' if count == 1 else 'them'} out: "
        f"{', '.join(missing)}."
    )


def _pictures(saga_text: bytes) -> dict[str, Path | None]:
    """The pictures the saga names, by their place in the zip (their kind's
    folder and name): each one's file here, or None when it isn't here.
    Pattern: Registry, as picture_files.KINDS and record_links say which
    pictures and folders there are, so a new kind is carried without a
    list here. A name that isn't a safe one in a kind's folder (the saga
    may have come from someone else) names nothing."""
    return {
        f"{folder}/{name}": picture_files.kept_path(folder, name)
        for folder, name in record_links.pictures_in_data(json.loads(saga_text))
        if picture_files.kind(folder) is not None and picture_files.safe_name(name)
    }


def _contents(saga_id: str, saga_name: str) -> dict[str, bytes]:
    """Each file's place in the zip and its bytes, each read under its lock."""
    found = {f"{paths.SAGAS}/{saga_id}.json": storage.saga_text_now(saga_id).encode()}
    for path in saga_remote_files(saga_name):
        with held_lock(lock_of(path)):
            found[f"remote/{path.name}"] = path.read_bytes()
    # A Chronicle is only ever appended to, a whole line at a time: a copy
    # taken mid-write ends in a half line, which reading it back drops.
    for path in chronicle.files_of(saga_id):
        found[f"{paths.CHRONICLES}/{saga_id}/{path.name}"] = path.read_bytes()
    # Each arrangement is written whole (write_atomic), so it is read whole.
    for path in handout_arrangement.files_of(saga_id):
        found[f"{paths.SHOWS}/{saga_id}/{path.name}"] = path.read_bytes()
    return found


def _check_apart_from_keys(folder: Path) -> None:
    """Refuse a backup folder that is, or is inside, the key folder: a
    backup must never sit with the keys."""
    keys = os.environ.get(FOLDER_VARIABLE, "").strip()
    if keys:
        key_folder = Path(keys).resolve()
        target = folder.resolve()
        if target == key_folder or key_folder in target.parents:
            raise ValueError(
                f"{folder} is the key folder, or inside it. Keep backups apart "
                "from the keys."
            )


def take(
    saga_id: str,
    saga_name: str,
    folder: Path,
    keep: int | None = KEEP,
    now: Callable[[], datetime.datetime] = lambda: datetime.datetime.now(datetime.UTC),
    before: str = "",
) -> Backup:
    """Back the saga up into `folder` and keep its newest `keep` backups
    (None: remove none, for the next one to count); `before` names the
    version an upgrade's backup was taken before. ValueError for a folder
    that can't hold one, OSError if a file can't be read or written."""
    if keep is not None and keep < 1:
        raise ValueError("Keep at least one backup.")
    _check_apart_from_keys(folder)
    folder.mkdir(parents=True, exist_ok=True)
    contents = _contents(saga_id, saga_name)
    pictures = _pictures(contents[f"{paths.SAGAS}/{saga_id}.json"])
    written = list(contents)
    missing = [name for name, path in pictures.items() if path is None]
    stem = f"{saga_id}-{now().strftime(_STAMP)}" + (
        f"-before-{before}" if before else ""
    )
    target = folder / f"{stem}.zip"
    count = 1
    while target.exists():
        target = folder / f"{stem}-{count}.zip"
        count += 1
    # The temp file is the owner's alone from the start (mkstemp makes it
    # 0600): a backup holds the whole saga, Secrets included.
    handle, temp = tempfile.mkstemp(dir=folder, prefix=f".{stem}.", suffix=".tmp")
    try:
        with (
            os.fdopen(handle, "wb") as raw,
            # A picture may be dated before 1980, which a zip can't say:
            # it is kept as of 1980.
            zipfile.ZipFile(
                raw, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False
            ) as archive,
        ):
            for name, data in contents.items():
                archive.writestr(name, data)
            for name, path in pictures.items():
                if path is None:
                    continue
                try:
                    # Pictures are already compressed: stored as they are.
                    archive.write(path, name, zipfile.ZIP_STORED)
                except OSError:
                    # Tidied away since, or not this user's to read.
                    missing.append(name)
                else:
                    written.append(name)
        os.replace(temp, target)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
    older = [] if keep is None else saga_backups(folder, saga_id)[:-keep]
    for path in older:
        path.unlink(missing_ok=True)
    return Backup(target, tuple(written), tuple(older), tuple(missing))


def before_upgrade(saga_id: str) -> Backup | None:
    """The backup a headless host takes before this version first serves a
    saga an older one last saved, named for that version; None when no
    backup is due. ValueError or OSError when one is due and can't be
    taken."""
    text = storage.saga_text_now(saga_id)
    data = incoming.loads(text)
    if not isinstance(data, dict):
        raise ValueError(f"{saga_id}.json isn't a saga.")
    recorded = data.get("app_version")
    if not isinstance(recorded, str) or not re.fullmatch(_VERSION, recorded):
        return None  # an old saga records none
    if not storage.is_older_version(recorded):
        return None
    folder = backups_folder(None)
    if _holds(_upgrade_backups(folder, saga_id, recorded), saga_id, text):
        return None  # a restart: nothing has saved the saga since
    name = data.get("name")
    try:
        # How many the host keeps is the rotation's to say (the backup
        # service's BACKUPS_KEPT, or admin backup's --keep): none removed.
        return take(
            saga_id,
            name if isinstance(name, str) else "",
            folder,
            keep=None,
            before=recorded,
        )
    except ValueError as error:  # a folder that may not hold backups
        raise UpgradeBackupError(_cant(recorded, str(error))) from error
    except OSError as error:
        raise UpgradeBackupError(
            _cant(recorded, str(error.strerror or error))
            + f" Make the backups folder ({BACKUPS_DIR} on the host, {folder} "
            "here) writable, with room for a backup, and start it again."
        ) from error


def _cant(version: str, reason: str) -> str:
    return (
        f"Can't back the saga up before upgrading from {version} ({reason}), "
        "so it isn't served."
    )


def _upgrade_backups(folder: Path, saga_id: str, version: str) -> list[Path]:
    """The saga's backups taken before upgrading from `version`, oldest first."""
    return [path for path, name in _named(folder, saga_id) if name["before"] == version]


def _holds(backups: list[Path], saga_id: str, text: str) -> bool:
    """Whether the newest of `backups` holds the saga's file as `text` (a
    damaged one holds nothing)."""
    if not backups:
        return False
    try:
        with zipfile.ZipFile(backups[-1]) as archive:
            held = archive.read(f"{paths.SAGAS}/{saga_id}.json")
    except OSError, KeyError, zipfile.BadZipFile:
        return False
    return held == text.encode()
