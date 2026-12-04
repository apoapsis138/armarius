"""What the app tidies in the data folder as it starts, once the folder is
settled (gui/app.py's settle_saves()).

An older version's SSH hosting kept its private key in the data folder;
nothing reads it now, so it is deleted quietly. The move of an older
version's saves out of the repo's data/ folder runs once: it records in the
app settings that it has run and skips itself after that, so what it says
("Moved", "Left", "Couldn't move") is said on the first start only.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import paths, settings

#: SSH hosting's private key, left in older users' data folders.
SSH_HOST_KEY = "ssh_host_key"
#: The app setting saying the legacy move has run.
LEGACY_MOVE_DONE = "legacy_move_done"


def remove_ssh_host_key() -> None:
    """Delete the old SSH host key from the data folder, if it is there.
    A key that can't be deleted is tried again on the next start."""
    try:
        (paths.data_dir() / SSH_HOST_KEY).unlink(missing_ok=True)
    except OSError:
        pass


def _settings_read_cleanly() -> bool:
    """Whether the settings file is missing or reads as a JSON object: only
    then may a setting be added to it. load_settings() reads a damaged or
    unreadable file as {}, and saving over it would lose every other
    setting."""
    try:
        text = settings.settings_path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return True
    except OSError:
        return False
    try:
        return isinstance(json.loads(text), dict)
    except ValueError:
        return False


def move_legacy_data_once(legacy: Path) -> list[str]:
    """Move an older version's saves out of `legacy`
    (paths.move_legacy_data()), unless that has run before; then flag it in
    the settings. The flag is written after the move, which may bring the
    settings file across, and never over settings that can't be read: then
    the move runs, and says so, again next start. Returns what the move
    says, [] once it has run."""
    if settings.load_settings().get(LEGACY_MOVE_DONE) is True:
        return []
    notes = paths.move_legacy_data(legacy)
    if _settings_read_cleanly():
        try:
            settings.update_settings(**{LEGACY_MOVE_DONE: True})
        except OSError:
            pass  # not flagged: the move runs again next start
    return notes
