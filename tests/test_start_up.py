"""What the desktop start tidies in the data folder once it is settled: an
old SSH host key removed, and the legacy save move run once."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from ars_magica_manager import paths, settings, start_up
from ars_magica_manager.gui import app


def _legacy(root: Path) -> Path:
    """An older version's saves in the repo's data/ folder."""
    old = root / "repo_data"
    (old / paths.SAGAS).mkdir(parents=True)
    (old / paths.SAGAS / "a.json").write_text("A", encoding="utf-8")
    return old


def test_the_start_removes_an_old_ssh_host_key(tmp_path: Path) -> None:
    key = paths.data_dir() / start_up.SSH_HOST_KEY
    key.parent.mkdir(parents=True, exist_ok=True)
    key.write_text("-----BEGIN OPENSSH PRIVATE KEY-----", encoding="utf-8")

    said = app.settle_saves(legacy=tmp_path / "no_repo_data")

    assert not key.exists()
    assert said == ""  # removed quietly


def test_a_save_left_behind_is_noted_on_the_first_start_only(tmp_path: Path) -> None:
    old = _legacy(tmp_path)
    (paths.data_dir() / paths.SAGAS).mkdir(parents=True)
    (paths.data_dir() / paths.SAGAS / "a.json").write_text("newer", encoding="utf-8")

    assert "Left sagas/a.json" in app.settle_saves(legacy=old)
    assert app.settle_saves(legacy=old) == ""
    assert (old / paths.SAGAS / "a.json").exists()  # still left, never overwritten


def test_the_move_is_skipped_once_flagged(tmp_path: Path) -> None:
    old = _legacy(tmp_path)
    settings.update_settings(**{start_up.LEGACY_MOVE_DONE: True})

    assert app.settle_saves(legacy=old) == ""
    assert (old / paths.SAGAS / "a.json").exists()
    assert not (paths.data_dir() / paths.SAGAS / "a.json").exists()


def test_a_settings_file_that_cant_be_read_is_never_written_over(
    tmp_path: Path,
) -> None:
    # load_settings() reads a damaged file as {}: flagging over it would
    # lose every other setting. The move then runs again next start.
    old = _legacy(tmp_path)
    settings_file = paths.data_dir() / paths.SETTINGS
    settings_file.parent.mkdir(parents=True, exist_ok=True)
    settings_file.write_text('{"theme": "scrip', encoding="utf-8")

    app.settle_saves(legacy=old)

    assert settings_file.read_text(encoding="utf-8") == '{"theme": "scrip'


def test_a_start_that_falls_back_neither_moves_nor_flags(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = _legacy(tmp_path)
    monkeypatch.setattr(paths, "settle_data_dir", lambda legacy: "Couldn't use it")

    assert app.settle_saves(legacy=old) == "Couldn't use it"
    assert (old / paths.SAGAS / "a.json").exists()
    assert start_up.LEGACY_MOVE_DONE not in settings.load_settings()


def test_the_first_move_flags_itself_in_the_moved_settings(tmp_path: Path) -> None:
    # The move brings the old settings file across; the flag goes in it.
    old = _legacy(tmp_path)
    (old / paths.SETTINGS).write_text('{"theme": "scriptorum"}', encoding="utf-8")

    app.settle_saves(legacy=old)

    assert settings.load_settings() == {
        "theme": "scriptorum",
        start_up.LEGACY_MOVE_DONE: True,
    }


def test_the_app_icon_is_drawn_with_the_title_font_loaded(tmp_path: Path) -> None:
    """A Mac's Dock shows the app's icon, not the window's. In a program of
    its own: other tests load the fonts into this one."""
    script = (
        "from PySide6.QtGui import QFontDatabase\n"
        "from PySide6.QtWidgets import QApplication\n"
        "from ars_magica_manager.gui import app\n"
        "from ars_magica_manager.style.fonts import TITLE\n"
        "def set_icon(self, icon):\n"
        "    print(TITLE in QFontDatabase.families())\n"
        "    raise SystemExit\n"
        "QApplication.setWindowIcon = set_icon\n"
        "app.main()\n"
    )
    said = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        env={
            **os.environ,
            "QT_QPA_PLATFORM": "offscreen",
            paths.ENV_VAR: str(tmp_path),
        },
    )
    assert said.stdout.split() == ["True"], said.stderr
