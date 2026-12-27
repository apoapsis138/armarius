"""Where the app keeps the user's data: the sagas and the app settings.

Pattern: Chain of Responsibility. The folder is the ARMARIUS_DATA
environment variable, else the one chosen in the app (`location_file`),
else "Armarius" in the user's app data folder. 5.x keeps its data in the same
folder, chosen the same way.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import cast

import platformdirs

APP_NAME = "Armarius"
ENV_VAR = "ARMARIUS_DATA"


def location_file() -> Path:
    """The file whose {"data_dir": "D:/Games/Ars Magica"} chooses another
    folder. It can't live in the folder it points to."""
    config = platformdirs.user_config_dir(APP_NAME, appauthor=False)
    return Path(config) / "location.json"


def _chosen() -> Path | None:
    if said := os.environ.get(ENV_VAR, "").strip():
        return Path(said).expanduser()
    try:
        data: object = json.loads(location_file().read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    if not isinstance(data, dict):
        return None
    folder = cast("dict[str, object]", data).get("data_dir")
    if not isinstance(folder, str) or not folder.strip():
        return None
    return Path(folder.strip()).expanduser()


def data_dir() -> Path:
    """The folder holding the user's data, which may not exist yet."""
    return _chosen() or Path(platformdirs.user_data_dir(APP_NAME, appauthor=False))


def sagas_dir() -> Path:
    """The save folder: where the Saga list finds the sagas."""
    return data_dir() / "sagas"


def exports_dir() -> Path:
    """Where a printed or exported sheet is first offered to be saved."""
    return data_dir() / "exports"


def settings_file() -> Path:
    return data_dir() / "app_settings.json"
