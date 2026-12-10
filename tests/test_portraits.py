"""A character's portrait: chosen from anywhere, copied into the save
folder, drawn in a frame beside the name; the House symbol while there is
none."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering
from PySide6.QtGui import QColor, QImage, QTextDocument
from PySide6.QtWidgets import QApplication, QFileDialog
from sagas import _sample_saga_with_covenant

from ars_magica_manager import artwork, picture_files, portraits, seat, storage
from ars_magica_manager.commands import OTHER, ChooseFile, Confirm, Refuse
from ars_magica_manager.gui import pictures, sheet_header
from ars_magica_manager.gui.character_sheet import CharacterSheet, Portrait
from ars_magica_manager.gui.forms import ConfirmDialog
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.markup import plain
from ars_magica_manager.models import Character, Saga
from ars_magica_manager.style import fonts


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


def test_a_picture_the_desktop_cant_draw_isnt_kept_or_sent(tmp_path: Path) -> None:
    # The keeper is the host in a Joined game: a picture that can't be
    # drawn is refused before it is asked, and the working portrait stays.
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    magus.portrait = "kept.png"
    asked: list[str] = []

    def keeping(_folder: str, record: str, _data: bytes) -> str:
        asked.append(record)
        return "new.png"

    refused = portraits.set_portrait(
        saga, magus, _picture(tmp_path), keeping, lambda _data: "The picture [huge]."
    )
    assert isinstance(refused, Refuse)
    assert refused.title == portraits.CHOOSE
    assert (
        plain(refused.why) == f"{magus.name} keeps their portrait. The picture [huge]."
    )
    assert asked == [] and magus.portrait == "kept.png"
    # One with no portrait yet has none to keep.
    magus.portrait = ""
    refused = portraits.set_portrait(
        saga, magus, _picture(tmp_path), keeping, lambda _data: "Damaged."
    )
    assert isinstance(refused, Refuse) and plain(refused.why) == "Damaged."


def _damaged(folder: Path, name: str = "damaged.png") -> Path:
    """A PNG whose header reads but whose picture is cut off."""
    whole = _picture(folder, "whole.png").read_bytes()
    path = folder / name
    path.write_bytes(whole[:60])
    return path


def test_the_sheet_refuses_a_picture_it_cant_draw_before_keeping_it(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga = _sample_saga_with_covenant()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    told: list[tuple[str, str]] = []
    window.show_character("char1")
    sheet = window.page()
    assert isinstance(sheet, CharacterSheet)
    answering(window, _damaged(tmp_path))
    monkeypatch.setattr(window, "tell", lambda title, why: told.append((title, why)))
    sheet.portrait.clicked()
    assert [title for title, _why in told] == [portraits.CHOOSE]
    assert plain(told[0][1]).startswith("The picture is damaged or unreadable.")
    assert storage.load_saga(saga.id).characters[0].portrait == ""
    assert not list(storage.portraits_dir().glob("*"))


def test_a_portrait_that_cant_be_drawn_says_why_to_whoever_may_change_it() -> None:
    assert portraits.cant_draw("Its picture file is missing.", may_change=True) == (
        "The portrait can't be drawn: its picture file is missing. "
        "Click the portrait to choose another."
    )
    # A seat that can't change it is told nothing it could act on.
    assert portraits.cant_draw("Its picture file is missing.", may_change=False) == (
        "The portrait can't be drawn."
    )


def _idle_lines(sheet: CharacterSheet) -> list[str]:
    document = QTextDocument()
    document.setHtml(sheet.inspector.body.text())
    return [line for line in document.toPlainText().splitlines() if line.strip()]


def _portrait(saga: Saga, data: bytes | None, **more: Any) -> Portrait:
    return Portrait(
        saga,
        saga.characters[0],
        SCRIPTORUM,
        lambda _c: None,
        lambda _f, _n: data,
        **more,
    )


def test_a_missing_portrait_file_is_marked_and_said_in_the_inspector(app) -> None:
    saga = _sample_saga_with_covenant()
    saga.characters[0].portrait = "gone.png"
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show_character("char1")
    sheet = window.page()
    assert isinstance(sheet, CharacterSheet)
    assert not sheet.portrait.has_picture() and sheet.portrait.marked()
    said = portraits.cant_draw(portraits.MISSING_FILE, may_change=True)
    assert sheet.portrait.problem == said
    assert "✘ " + said in _idle_lines(sheet)
    # The compact header's portrait is too small for the mark.
    sheet.portrait.set_compact(True)
    assert not sheet.portrait.marked()


def test_a_damaged_portrait_says_so(app, tmp_path) -> None:
    saga = _sample_saga_with_covenant()
    saga.characters[0].portrait = "damaged.png"
    data = _damaged(tmp_path).read_bytes()
    shown = _portrait(saga, data)
    why = pictures.why_not_drawn(data)
    assert why and why.startswith("The picture is damaged or unreadable.")
    assert shown.marked() and shown.problem == portraits.cant_draw(why, may_change=True)


def test_no_portrait_or_one_on_its_way_has_no_mark(app) -> None:
    saga = _sample_saga_with_covenant()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show_character("char1")
    sheet = window.page()
    assert isinstance(sheet, CharacterSheet)
    assert not sheet.portrait.marked() and sheet.portrait.problem == ""
    assert not any("portrait" in line for line in _idle_lines(sheet))
    # A seat shows the symbol until the host's copy comes: a picture not
    # here yet is missing only once the host says it hasn't it.
    saga.characters[0].portrait = "coming.png"
    shown = _portrait(saga, None, lacks=lambda _folder, _name: False)
    assert not shown.marked() and shown.problem == ""
    shown = _portrait(saga, None, lacks=lambda _folder, name: name == "coming.png")
    assert shown.marked()


def test_a_portrait_that_cant_be_drawn_is_changed_not_chosen(app, tmp_path) -> None:
    saga = _sample_saga_with_covenant()
    saga.characters[0].portrait = "damaged.png"
    shown = _portrait(saga, _damaged(tmp_path).read_bytes())
    # Clicking it asks to choose another or remove it, as for any portrait.
    assert shown.toolTip() == "Change the portrait"


def test_the_inspector_says_how_small_a_copy_to_choose(
    app, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga = _sample_saga_with_covenant()
    saga.characters[0].portrait = "huge.png"
    monkeypatch.setattr(
        pictures,
        "load_picture",
        lambda _data: pictures.PictureProblem("Too large.", "Use a smaller copy."),
    )
    shown = _portrait(saga, b"huge")
    assert shown.problem == portraits.cant_draw(
        "Too large. Use a smaller copy.", may_change=True
    )


def test_the_mark_falls_back_to_the_books_face_off_windows() -> None:
    families = sheet_header.mark_font(12).families()
    assert families[0] == fonts.SYMBOL and fonts.SERIF in families


def test_the_smaller_pictures_show_the_symbol_for_one_that_cant_be_drawn(
    app, tmp_path
) -> None:
    saga = _sample_saga_with_covenant()
    character = saga.characters[0]
    character.portrait = "damaged.png"
    data = _damaged(tmp_path).read_bytes()
    shown = pictures.person_picture(character, "#000000", 40, lambda _f, _n: data)
    symbol = pictures.pixmap(artwork.person_mark(character), "#000000", 40, 2.0)
    assert shown.toImage() == symbol.toImage()


def test_a_seat_that_cant_change_the_portrait_isnt_told_what_to_do(
    app, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga = _sample_saga_with_covenant()
    saga.characters[0].portrait = "gone.png"
    monkeypatch.setattr(seat, "may_change", lambda _saga, _record=None: False)
    shown = _portrait(saga, None)
    assert shown.marked() and shown.problem == "The portrait can't be drawn."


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
