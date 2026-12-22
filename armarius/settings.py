"""The app's own settings, tied to no saga, kept as one JSON file."""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import cast

from . import paths

#: Windows refuses the final rename while a sync client or virus scanner has
#: the old file open, so it is tried this often, this many seconds apart.
_REPLACE_TRIES, _REPLACE_WAIT = 5, 0.05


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
