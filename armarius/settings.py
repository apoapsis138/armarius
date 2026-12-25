"""The app's own settings, tied to no saga, kept as one JSON file."""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import cast

from . import paths
from .records import check_plain_id

#: Windows refuses the final rename while a sync client or virus scanner has
#: the old file open, so it is tried this often, this many seconds apart.
_REPLACE_TRIES, _REPLACE_WAIT = 5, 0.05

#: The settings key holding hosted sagas this computer has joined.
JOINED_SAGAS_KEY = "joined_sagas"
_PIN = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True, slots=True)
class JoinedSaga:
    """A hosted saga remembered on this computer in `app_settings.json`.
    Holds only public fields; Device credentials stay in the OS keychain."""

    saga_id: str
    name: str
    address: str
    pin: str

    def __post_init__(self) -> None:
        check_plain_id(self.saga_id, "saga_id")
        if not self.name.strip():
            raise ValueError("Joined saga name must not be empty.")
        if not self.address.strip():
            raise ValueError("Joined saga address must not be empty.")
        if not _PIN.fullmatch(self.pin):
            raise ValueError("Joined saga pin must be 64 lowercase hex digits.")


def listed_joined_sagas() -> list[JoinedSaga]:
    """Every hosted saga remembered in `app_settings.json`, in saved order.
    Malformed entries are skipped rather than preventing startup."""
    kept = load_settings().get(JOINED_SAGAS_KEY)
    if not isinstance(kept, list):
        return []
    found: list[JoinedSaga] = []
    seen: set[tuple[str, str]] = set()
    for entry in cast("list[object]", kept):
        if not isinstance(entry, dict):
            continue
        item = cast("dict[str, object]", entry)
        saga_id, name = item.get("saga_id"), item.get("name")
        address, pin = item.get("address"), item.get("pin")
        if not (
            isinstance(saga_id, str)
            and isinstance(name, str)
            and isinstance(address, str)
            and isinstance(pin, str)
        ):
            continue
        try:
            joined = JoinedSaga(
                saga_id=saga_id,
                name=name.strip(),
                address=address.strip(),
                pin=pin.lower(),
            )
        except ValueError:
            continue
        key = (joined.pin, joined.saga_id)
        if key not in seen:
            seen.add(key)
            found.append(joined)
    return found


def remember_joined_saga(saga: JoinedSaga) -> None:
    """Remember `saga`, replacing any existing entry with the same host pin
    and saga id."""
    kept = listed_joined_sagas()
    key = (saga.pin, saga.saga_id)
    replaced = False
    updated: list[JoinedSaga] = []
    for existing in kept:
        if (existing.pin, existing.saga_id) == key:
            updated.append(saga)
            replaced = True
        else:
            updated.append(existing)
    if not replaced:
        updated.append(saga)
    update_settings(**{JOINED_SAGAS_KEY: [asdict(item) for item in updated]})


def forget_joined_saga(saga_id: str, pin: str) -> None:
    """Remove the remembered hosted saga for `(saga_id, pin)` if present."""
    target = (pin.lower(), saga_id)
    remaining = [
        item for item in listed_joined_sagas() if (item.pin, item.saga_id) != target
    ]
    update_settings(**{JOINED_SAGAS_KEY: [asdict(item) for item in remaining]})


def update_joined_address(saga_id: str, pin: str, address: str) -> JoinedSaga | None:
    """Update the saved host address for `(saga_id, pin)` while keeping its
    seat, returning the updated entry or None if not found."""
    target = (pin.lower(), saga_id)
    updated_item: JoinedSaga | None = None
    updated: list[JoinedSaga] = []
    for item in listed_joined_sagas():
        if (item.pin, item.saga_id) == target:
            updated_item = JoinedSaga(
                saga_id=item.saga_id,
                name=item.name,
                address=address.strip(),
                pin=item.pin,
            )
            updated.append(updated_item)
        else:
            updated.append(item)
    if updated_item is None:
        return None
    update_settings(**{JOINED_SAGAS_KEY: [asdict(item) for item in updated]})
    return updated_item


def load_settings() -> dict[str, object]:
    """The saved settings; none when the file is missing or damaged, which
    must never stop the app starting."""
    try:
        return _read()
    except OSError, ValueError:
        return {}


def _read() -> dict[str, object]:
    """The saved settings, {} with no file; ValueError if it is damaged."""
    try:
        data: object = json.loads(paths.settings_file().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError("The settings aren't a JSON object.")
    return cast("dict[str, object]", data)


def update_settings(**changes: object) -> None:
    """Save `changes`, keeping every other setting. A damaged file is set
    aside as app_settings.damaged.json (in place of an earlier one) and a new
    one started. OSError if the file can't be read or written."""
    path = paths.settings_file()
    try:
        saved = _read()
    except ValueError:
        path.replace(path.with_suffix(".damaged.json"))
        saved = {}
    _write_atomic(path, json.dumps(saved | changes, indent=2))


def _write_atomic(path: Path, text: str) -> None:
    """Write `text` so that a crash or a full disk leaves the old file or the
    new one, never part of one: a temporary file beside it takes its place."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        for tries_left in reversed(range(_REPLACE_TRIES)):
            try:
                os.replace(temporary, path)
                break
            except PermissionError:
                if not tries_left:
                    raise
                time.sleep(_REPLACE_WAIT)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
