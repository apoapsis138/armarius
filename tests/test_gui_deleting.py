"""Delete on the desktop, offscreen: a character from Manage, and a saga from
its card on the Saga list."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import writer_on
from gui_kit import (
    FLAMMA,
    RECORDS,
    answers,
    app_fixture,  # noqa: F401
    button_of,
    click_rail,
    press,
    press_on,
    saga,
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtWidgets import QApplication, QDialog, QLabel

from armarius.commands import Applied, Desk, Put, RecordsRead
from armarius.gui.form_window import FormWindow
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import Character, VisLot
from armarius.saga_list import delete_saga, listed_sagas
from armarius.store import SagaReader

#: An "&" in a button's label would otherwise underline the letter after it.
NAMED = replace(
    FLAMMA,
    name="Flamma & Co",
    raw_vis=(
        VisLot(id="v1", art="ignem", pawns=8),
        VisLot(id="v2", art="vim", pawns=4, taint="taint_infernal"),
    ),
)
SEVERINUS = Character(
    id="severinus", name="Severinus", type="magus", sigil_holder_id=FLAMMA.id
)


def on_manage(window: MainWindow, path: Path, character_id: str) -> None:
    window.open_saga(path)
    window.open_character(character_id)
    click_rail(window.findChildren(Codex)[-1], "Manage")


def there(path: Path, character_id: str) -> bool:
    with SagaReader.open(path) as reader:
        return reader.look_up(character_id) is not None


def error_of(box: QDialog) -> str:
    assert isinstance(box, FormWindow)
    return box.error.text()


@pytest.mark.shows("tab/character/Manage | Delete this record")
def test_manage_deletes_a_character_after_saying_what_goes(
    window: MainWindow, sagas: Path
):
    path = saga(sagas, records=(*RECORDS, NAMED))
    on_manage(window, path, NAMED.id)
    assert "Remove Flamma & Co from the saga, after saying what goes with them." in (
        words(window.page())
    )

    def cancel(box: QDialog) -> None:
        said = " ".join(label.text() for label in box.findChildren(QLabel))
        for line in (
            "Their sheet goes with them: description, Abilities, Virtues and Flaws, "
            "Arts, spells, Secrets, notes, Goals and portrait.",
            "12 pawns of raw vis go too.",
            "The Diary keeps a line saying they were deleted.",
            "This cannot be undone.",
        ):
            assert line.replace("'", "&#x27;") in said or line in said
        press(box, "Cancel")

    titles = answers(window, cancel, lambda box: press(box, "Delete"))
    press_on(window.page(), "Delete Flamma && Co")
    assert there(path, NAMED.id)
    press_on(window.page(), "Delete Flamma && Co")
    assert titles == ["Delete Flamma & Co?"] * 2
    assert not there(path, NAMED.id)
    # Their sheet is gone, so the saga's page is shown in its place.
    assert len(window.crumb_names()) == 2
    assert "Flamma & Co" not in words(window.page())


def test_one_who_holds_a_sigil_is_kept_and_the_box_says_whose(
    window: MainWindow, sagas: Path
):
    path = saga(sagas, records=(*RECORDS, FLAMMA, SEVERINUS))
    on_manage(window, path, FLAMMA.id)
    says = "Flamma holds Severinus's sigil. Give the sigil back, then delete Flamma."

    def agree(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert says.replace("'", "&#x27;") in box.says.text()
        # Given back meanwhile, by another storyguide: this box never said
        # what goes with the character, so it still deletes nobody.
        with SagaReader.open(path) as reader:
            stored = reader.get(Character, SEVERINUS.id)
            holder = reader.get(Character, FLAMMA.id)
        given_back = Put(
            actor=Desk(),
            read=RecordsRead({SEVERINUS.id: stored.version, FLAMMA.id: holder.version}),
            record=replace(stored.record, sigil_holder_id=None),
            words="Sigil given back.",
        )
        assert window.saga is not None
        assert isinstance(window.saga.writer.submit(given_back).result(10), Applied)
        press(box, "Delete")
        press(box, "Cancel")

    answers(window, agree)
    press_on(window.page(), "Delete Flamma")
    assert there(path, FLAMMA.id)


@pytest.mark.shows("page/shelf | Delete (on a saga card)")
def test_a_sagas_card_deletes_it_into_the_recycle_bin(
    window: MainWindow, sagas: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    path = saga(sagas)
    bin_ = tmp_path / "bin"
    bin_.mkdir()

    def trash(each: Path) -> bool:
        shutil.move(each, bin_ / each.name)
        return True

    monkeypatch.setattr("armarius.gui.delete_saga.to_recycle_bin", trash)
    window.redraw()

    def refused(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "Its file and pictures go to the Recycle Bin." in box.says.text()
        with writer_on(path):
            press(box, "Delete")
        assert "open in another window or program" in error_of(box)
        press(box, "Cancel")

    titles = answers(window, refused, lambda box: press(box, "Delete"))
    press_on(window.page(), "Delete")
    assert path.exists() and button_of(window.page(), "Delete")
    press_on(window.page(), "Delete")

    assert titles == ["Delete the saga Durenmar?"] * 2
    assert not path.exists() and (bin_ / path.name).exists()
    assert any(each.startswith("No sagas here yet.") for each in words(window.page()))


def test_the_list_says_a_delete_that_was_cut_short_was_put_back(
    window: MainWindow, sagas: Path
):
    class KilledError(BaseException):
        pass

    def trash(each: Path) -> bool:
        if each.suffix == ".armarius":
            raise KilledError
        each.unlink()
        return True

    # One that can't be put in one file, with its last changes beside it.
    names = "Durenmar", "Magvillus"
    logs = [sagas / f"{name}.armarius-wal" for name in names]
    for name, log in zip(names, logs, strict=True):
        (sagas / f"{name}.armarius").write_text("Not a saga." * 200)
        log.write_text("What was last saved.")
    for found in listed_sagas(sagas):
        with pytest.raises(KilledError):
            delete_saga(found, trash)
    assert not any(log.exists() for log in logs)

    said: list[str] = []

    def answered(box: QDialog) -> None:
        # One at a time.
        QApplication.processEvents()
        said.extend(words(box))

    titles = answers(window, answered, answered)
    window.redraw()
    window.redraw(keep_place=True)
    QApplication.processEvents()

    assert titles == ["Saga Not Deleted"] * 2
    assert [each for each in said if each.startswith("Deleting ")] == [
        f"Deleting {name} didn't finish, so it's still in your list. "
        "Delete it again if you still want it gone."
        for name in names
    ]
    assert {log.read_text() for log in logs} == {"What was last saved."}
