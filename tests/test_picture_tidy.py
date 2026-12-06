"""Tidying pictures nothing shows: `admin pictures tidy` lists the pictures
in the data folder that no saga, saga backup or export names, with their
sizes, and removes them only once asked. A picture any of them names is
never removed."""

from __future__ import annotations

import json
import os
import time

import pytest
from admin_support import FakeConsole, ok, refused

from ars_magica_manager import paths, picture_tidy, storage
from ars_magica_manager.models import AtlasMap, Character, Saga

DAY = 24 * 60 * 60


def picture(folder: str, name: str, size: int = 2048, age: float = 2 * DAY) -> None:
    """A picture file in the data folder's `folder`, last written `age`
    seconds ago."""
    path = paths.data_dir() / folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * (size - 8))
    then = time.time() - age
    os.utime(path, (then, then))


def there(folder: str, name: str) -> bool:
    return (paths.data_dir() / folder / name).is_file()


@pytest.fixture(autouse=True)
def saga() -> Saga:
    """A saga naming one map and one portrait."""
    saga = Saga(id="dammerstein", name="Dammerstein")
    saga.maps = [AtlasMap(id="rhine", name="The Rhine", picture="rhine.png")]
    saga.characters = [
        Character(id="ana", name="Ana", type="magus", portrait="ana.png")
    ]
    storage.save_saga(saga)
    picture(paths.MAPS, "rhine.png")
    picture(paths.PORTRAITS, "ana.png")
    return saga


def test_tidy_lists_what_nothing_names_and_removes_it_when_told() -> None:
    picture(paths.MAPS, "never-sent.png", size=3 * 1024 * 1024)
    done = ok(["pictures", "tidy"], FakeConsole(answers=["yes"]))
    assert "maps/never-sent.png  3.0 MB" in done.text
    assert "rhine.png" not in done.text and "ana.png" not in done.text
    assert not there(paths.MAPS, "never-sent.png")
    assert there(paths.MAPS, "rhine.png") and there(paths.PORTRAITS, "ana.png")


def test_nothing_is_removed_unless_asked() -> None:
    picture(paths.PORTRAITS, "old-face.png")
    assert "Nothing was removed" in refused(["pictures", "tidy"])  # no answer: No
    assert "Nothing was removed" in refused(
        ["pictures", "tidy"], FakeConsole(answers=["no"])
    )
    assert there(paths.PORTRAITS, "old-face.png")


def test_yes_removes_without_asking_and_says_how_much() -> None:
    picture(paths.HANDOUTS, "seal.png", size=12 * 1024)
    done = ok(["pictures", "tidy", "--yes"])
    assert "  handouts/seal.png  12 KB" in done.text
    assert "Removed 1 picture, 12 KB." in done.text
    assert not there(paths.HANDOUTS, "seal.png")


def test_with_nothing_to_tidy_it_says_so() -> None:
    assert "nothing to tidy" in ok(["pictures", "tidy"]).text


def test_a_picture_written_in_the_last_day_is_left() -> None:
    """One just sent up waits for the change that names it."""
    picture(paths.MAPS, "just-sent.png", age=60)
    assert "nothing to tidy" in ok(["pictures", "tidy", "--yes"]).text
    assert there(paths.MAPS, "just-sent.png")


def test_a_saga_backup_or_an_export_keeps_what_it_names(saga: Saga) -> None:
    """Undo Last Season brings a backup back, and an export is brought in
    later: the pictures they name stay."""
    saga.maps[0].picture = "redrawn.png"
    storage.backup_saga(saga)  # the backup names redrawn.png ...
    saga.maps[0].picture = "rhine.png"
    storage.save_saga(saga)  # ... the saga rhine.png again
    picture(paths.MAPS, "redrawn.png")
    exports = paths.data_dir() / paths.EXPORTS
    exports.mkdir(parents=True)
    (exports / "ana.json").write_text(
        json.dumps({"saga": {"characters": [{"portrait": "young-ana.png"}]}}),
        encoding="utf-8",
    )
    picture(paths.PORTRAITS, "young-ana.png")
    assert "nothing to tidy" in ok(["pictures", "tidy", "--yes"]).text
    assert there(paths.MAPS, "redrawn.png")
    assert there(paths.PORTRAITS, "young-ana.png")


def test_one_named_after_it_was_listed_is_kept(saga: Saga) -> None:
    picture(paths.MAPS, "late.png")
    listed = picture_tidy.unused()
    saga.maps.append(AtlasMap(id="late", name="Late", picture="late.png"))
    storage.save_saga(saga)
    assert picture_tidy.remove(listed) == []
    assert there(paths.MAPS, "late.png")


def test_other_files_in_the_folders_are_never_touched() -> None:
    picture(paths.MAPS, "upload.png.123.456.part")
    picture(paths.MAPS, ".hidden.png")
    (paths.data_dir() / paths.MAPS / "sub.png").mkdir()
    assert "nothing to tidy" in ok(["pictures", "tidy", "--yes"]).text
    assert there(paths.MAPS, "upload.png.123.456.part")


def test_a_saga_that_cant_be_read_stops_it() -> None:
    """It might name any picture: none is removed."""
    picture(paths.MAPS, "unused.png")
    (storage.sagas_dir() / "broken.json").write_text("{not json", encoding="utf-8")
    why = refused(["pictures", "tidy", "--yes"])
    assert "broken.json" in why and "Nothing was removed" in why
    assert there(paths.MAPS, "unused.png")


def test_a_newer_apps_saga_stops_it(saga: Saga) -> None:
    """A newer app may name pictures where this one doesn't look."""
    picture(paths.MAPS, "unused.png")
    path = storage.saga_path(saga.id)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["app_version"] = "999.0.0"
    path.write_text(json.dumps(data), encoding="utf-8")
    why = refused(["pictures", "tidy", "--yes"])
    assert "dammerstein.json" in why and "newer" in why
    assert there(paths.MAPS, "unused.png")
