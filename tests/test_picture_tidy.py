"""Tidying pictures nothing shows: `admin pictures tidy` lists the pictures
in the data folder that no saga, saga backup or export names, with their
sizes, and removes them only once asked. A picture any of them names is
never removed."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest
from admin_support import FakeConsole, ok, refused

from ars_magica_manager import handouts, paths, picture_files, picture_tidy, storage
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
    assert picture_tidy.remove(listed).removed == []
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


def test_a_name_anywhere_in_a_saga_keeps_its_picture(saga: Saga) -> None:
    """A picture Handout names its picture inside its source, and a newer
    app may name pictures in a field this one doesn't know: either keeps
    it."""
    picture(paths.MAPS, "shown.png")
    picture(paths.PORTRAITS, "newer.png")
    path = storage.saga_path(saga.id)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["handouts"] = [{"id": "h", "source": "picture:maps:shown.png"}]
    data["app_version"] = "999.0.0"
    data["a_newer_field"] = {"face": "newer.png"}
    path.write_text(json.dumps(data), encoding="utf-8")
    assert "nothing to tidy" in ok(["pictures", "tidy", "--yes"]).text
    assert there(paths.MAPS, "shown.png") and there(paths.PORTRAITS, "newer.png")


def test_a_chronicle_keeps_the_pictures_its_entries_show(saga: Saga) -> None:
    """An old Scene's banner and a Show still open from the Chronicle."""
    picture(paths.MAPS, "scene.png")
    folder = paths.data_dir() / paths.CHRONICLES / saga.id
    folder.mkdir(parents=True)
    (folder / "s1.jsonl").write_text(
        json.dumps({"kind": "scene", "body": {"picture": ["maps", "scene.png"]}})
        + "\n{half a line",
        encoding="utf-8",
    )
    assert "nothing to tidy" in ok(["pictures", "tidy", "--yes"]).text
    assert there(paths.MAPS, "scene.png")


def test_a_stray_file_in_exports_is_passed_over() -> None:
    """Exports is the person's own folder too: a file that isn't JSON, or
    is some other program's, names nothing and stops nothing."""
    exports = paths.data_dir() / paths.EXPORTS
    exports.mkdir(parents=True)
    (exports / "notes.json").write_text("not json", encoding="utf-8")
    (exports / "list.json").write_text("[1, 2]", encoding="utf-8")
    picture(paths.MAPS, "unused.png")
    assert "Removed 1 picture" in ok(["pictures", "tidy", "--yes"]).text


def test_one_that_cant_be_removed_is_said_and_the_rest_go(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    picture(paths.MAPS, "held.png")
    picture(paths.MAPS, "loose.png")
    unlink = Path.unlink

    def held_open(self: Path, missing_ok: bool = False) -> None:
        if self.name == "held.png":
            raise PermissionError("in use")
        unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", held_open)
    why = refused(["pictures", "tidy", "--yes"])
    assert "maps/held.png couldn't be removed" in why
    assert not there(paths.MAPS, "loose.png")


@pytest.mark.parametrize(
    ("size", "said"),
    [
        (0, "0 KB"),
        (100, "1 KB"),
        (12 * 1024, "12 KB"),
        (1024 * 1024 - 1, "1.0 MB"),
        (3 * 1024 * 1024, "3.0 MB"),
    ],
)
def test_sizes_read_as_a_person_says_them(size: int, said: str) -> None:
    assert picture_tidy.size_words(size) == said


def test_a_picture_chosen_again_counts_as_new() -> None:
    """The same bytes are kept once, so choosing an old, unnamed picture
    again writes nothing: it is still left a day for its form's save."""
    data = b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + b"\0\0\0\1\0\0\0\1" + b"x" * 9
    name = picture_files.store_local(paths.MAPS, data)
    then = time.time() - 2 * DAY
    os.utime(paths.data_dir() / paths.MAPS / name, (then, then))
    picture_files.store_local(paths.MAPS, data)
    assert "nothing to tidy" in ok(["pictures", "tidy", "--yes"]).text


def test_a_handout_picture_chosen_again_counts_as_new(tmp_path: Path) -> None:
    source = tmp_path / "seal.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\n" + b"seal")
    kept = handouts.store_picture(source)
    assert kept is not None
    then = time.time() - 2 * DAY
    os.utime(paths.data_dir() / paths.HANDOUTS / kept.name, (then, then))
    handouts.store_picture(source)
    assert "nothing to tidy" in ok(["pictures", "tidy", "--yes"]).text
