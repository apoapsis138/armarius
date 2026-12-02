"""Choosing where the saves are kept, from the saga picker."""

import json

from ars_magica_manager import paths, settings, storage
from ars_magica_manager.models import Saga


def _user_data(folder):
    """A saga, its backup, an export, the settings and a presence mark in
    `folder`."""
    paths.use_data_dir(folder)
    storage.save_saga(Saga(id="mythic", name="Mythic", current_year=1220))
    (folder / paths.SAGAS / "backups" / "mythic").mkdir(parents=True)
    (folder / paths.SAGAS / "backups" / "mythic" / "1.json").write_text("{}")
    (folder / paths.EXPORTS).mkdir()
    (folder / paths.EXPORTS / "magus.json").write_text("{}")
    settings.update_settings(theme="scriptorum")
    (folder / paths.SAGAS / ".presence").mkdir()
    (folder / paths.SAGAS / ".presence" / "x").write_text("")


def test_moving_the_saves_never_overwrites_and_leaves_hidden_files(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    _user_data(old)
    (new / paths.EXPORTS).mkdir(parents=True)
    (new / paths.EXPORTS / "magus.json").write_text("theirs")
    notes = paths.move_user_data(old, new)
    assert (new / paths.SAGAS / "mythic.json").is_file()
    assert (new / paths.SAGAS / "backups" / "mythic" / "1.json").is_file()
    assert (new / paths.SETTINGS).is_file()
    assert (new / paths.EXPORTS / "magus.json").read_text() == "theirs"
    assert (old / paths.EXPORTS / "magus.json").is_file()
    assert (old / paths.SAGAS / ".presence" / "x").is_file()
    assert any(note.startswith("Left exports/magus.json") for note in notes)


def test_a_chosen_folder_is_remembered(tmp_path):
    assert paths.source() == "default"
    paths.remember_data_dir(tmp_path / "chosen")
    assert json.loads(paths.LOCATION_FILE.read_text()) == {
        "data_dir": str(tmp_path / "chosen")
    }
    assert (paths.data_dir(), paths.source()) == (tmp_path / "chosen", "chosen")
