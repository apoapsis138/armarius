"""Which folder the user's data is in."""

import json
from pathlib import Path

import platformdirs
import pytest

from armarius import paths


def test_the_folder_chosen_in_the_app_is_looked_up_each_time_it_is_asked_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.delenv(paths.ENV_VAR)
    config, usual = tmp_path / "config", tmp_path / "usual"
    config.mkdir()
    monkeypatch.setattr(platformdirs, "user_config_dir", lambda *_, **__: str(config))
    monkeypatch.setattr(platformdirs, "user_data_dir", lambda *_, **__: str(usual))
    location = config / "location.json"

    assert paths.data_dir() == usual
    location.write_text(json.dumps({"data_dir": str(tmp_path / "chosen")}))
    assert paths.data_dir() == tmp_path / "chosen"
    location.write_text("{damaged")
    assert paths.data_dir() == usual
    location.write_text(json.dumps({"data_dir": str(tmp_path / "chosen")}))
    monkeypatch.setenv(paths.ENV_VAR, str(tmp_path / "said"))
    assert paths.data_dir() == tmp_path / "said"
