"""A character's portrait: chosen from anywhere, copied into the save
folder, drawn in a frame beside the name; the House symbol while there is
none."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QFileDialog
from sagas import _sample_saga_with_covenant

from ars_magica_manager import picture_files, portraits, storage
from ars_magica_manager.commands import OTHER, ChooseFile, Confirm, Refuse
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.forms import ConfirmDialog
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.markup import plain
from ars_magica_manager.models import Character


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _picture(folder, name="leandro.png", colour="#8b0000"):
    image = QImage(30, 40, QImage.Format.Format_ARGB32)
    image.fill(QColor(colour))
    path = folder / name
    assert image.save(str(path))
    return path


def test_a_chosen_picture_is_kept_in_the_save_folder_by_its_hash(
    app: QApplication, tmp_path: Path
) -> None:
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    assert portraits.path(magus) is None
    original = _picture(tmp_path)
    assert portraits.set_portrait(saga, magus, original) is None
    copy = portraits.path(magus)
    assert copy is not None and copy.parent == storage.portraits_dir()
    assert copy.name == hashlib.sha256(original.read_bytes()).hexdigest()[:20] + ".png"
    original.unlink()
    assert portraits.path(magus) == copy
    # The same picture for another character is the same file, so another
    # picture replacing the first's leaves it for the second.
    other = Character("twin", "Twin", "companion")
    saga.characters.append(other)
    portraits.set_portrait(saga, other, copy)
    portraits.set_portrait(saga, magus, _picture(tmp_path, "new.jpg"))
    assert portraits.path(other) == copy and copy.is_file()
    assert portraits.path(magus) not in (None, copy)
    portraits.remove_portrait(saga, magus)
    assert magus.portrait == "" and portraits.path(magus) is None
    assert copy.is_file()


def test_a_copy_named_for_the_character_goes_when_replaced(
    app: QApplication, tmp_path: Path
) -> None:
    # Portraits were once kept under the saga's and character's ids: one
    # character's alone, so it goes once another is chosen.
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    old = storage.portraits_dir() / f"{saga.id}--{magus.id}.png"
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_bytes(_picture(tmp_path).read_bytes())
    magus.portrait = old.name
    portraits.set_portrait(saga, magus, _picture(tmp_path, "new.jpg"))
    assert not old.exists() and portraits.path(magus) is not None


def test_only_pictures_are_taken_and_the_portrait_stays(tmp_path: Path) -> None:
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    step = portraits.portrait(saga, magus)
    assert isinstance(step, ChooseFile)
    # Offered only the pictures a portrait may be.
    assert sorted((step.suffix, *step.more)) == [".jpeg", ".jpg", ".png", ".webp"]
    magus.portrait = "kept.png"
    notes = tmp_path / "notes.txt"
    notes.write_text("hello")
    refused = portraits.set_portrait(saga, magus, notes)
    assert isinstance(refused, Refuse)
    assert plain(refused.why) == picture_files.NOT_A_PICTURE
    assert magus.portrait == "kept.png"


def test_a_portrait_the_keeper_wont_take_leaves_it_as_it_was(tmp_path: Path) -> None:
    # In a Joined game the keeper is the host (saga_store.RemoteStore).
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    asked: list[tuple[str, str]] = []

    def refusing(folder: str, record: str, _data: bytes) -> str:
        asked.append((folder, record))
        raise picture_files.PictureNotKept("The host is too busy.")

    refused = portraits.set_portrait(saga, magus, _picture(tmp_path), refusing)
    assert isinstance(refused, Refuse) and plain(refused.why) == (
        "The host is too busy."
    )
    assert asked == [
        (picture_files.PORTRAITS, picture_files.character_record(magus.id))
    ]
    assert magus.portrait == ""
    assert not list(storage.portraits_dir().glob("*"))


def test_a_picture_over_a_portraits_cap_isnt_read_or_kept(tmp_path: Path) -> None:
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    big = tmp_path / "big.png"
    with big.open("wb") as handle:
        handle.truncate(5 * picture_files.MB + 1)
    asked: list[str] = []

    def keeping(folder: str, record: str, data: bytes) -> str:
        asked.append(record)
        return picture_files.keep_local(folder, record, data)

    refused = portraits.set_portrait(saga, magus, big, keeping)
    assert isinstance(refused, Refuse) and "5 MB" in plain(refused.why)
    assert asked == [] and magus.portrait == ""


def test_the_portrait_question_keeps_a_bracketed_name(app, tmp_path):
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    magus.name = "Ann [the Red]"
    portraits.set_portrait(saga, magus, _picture(tmp_path))
    question = portraits.portrait(saga, magus)
    assert isinstance(question, Confirm)
    assert plain(question.title) == "Portrait of Ann [the Red]"


def test_an_older_save_or_a_missing_file_has_no_portrait():
    loaded = Character.from_dict({"id": "x", "name": "Old", "type": "grog"})
    assert loaded.portrait == ""
    loaded.portrait = "gone.png"
    assert portraits.path(loaded) is None


def test_the_sheet_frames_the_portrait_and_choosing_one_shows_it(app, tmp_path):
    saga = _sample_saga_with_covenant()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show_character("char1")
    sheet = window.page()
    assert isinstance(sheet, CharacterSheet)
    assert not sheet.portrait.has_picture()
    asked = answering(window, _picture(tmp_path))
    sheet.portrait.clicked()
    assert isinstance(asked[0], QFileDialog)
    page = window.page()
    assert isinstance(page, CharacterSheet) and page.portrait.has_picture()
    saved = storage.load_saga(saga.id).characters[0]
    assert saved.portrait and (storage.portraits_dir() / saved.portrait).is_file()
    # With one set, a question offers another picture, or none.
    asked = answering(window, OTHER)
    page.portrait.clicked()
    assert isinstance(asked[0], ConfirmDialog)
    assert asked[0].answers()[1:] == ["Remove"]
    page = window.page()
    assert isinstance(page, CharacterSheet) and not page.portrait.has_picture()
    assert storage.load_saga(saga.id).characters[0].portrait == ""
