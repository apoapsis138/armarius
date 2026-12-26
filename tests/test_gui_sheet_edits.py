"""Changing what a character's sheet says, from the sheet itself."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path

import pytest
from gui_kit import (
    WAIT,
    answers,
    app_fixture,  # noqa: F401
    pick,
    press,
    press_on,
    rows,
    saga,
    sagas_fixture,  # noqa: F401
    typed,
    window_fixture,  # noqa: F401
)
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QPlainTextEdit, QWidget

from armarius.commands import Applied, Desk, Put, RecordsRead
from armarius.gui.form_window import FormWindow
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import Character, Record
from armarius.seats import Viewer
from armarius.store import SagaReader

PIA = Character(
    id="ch-pia", name="Pia", owner="ana", known=True, religion="Of the old gods"
)
TOM = Character(id="ch-tom", name="Tom")
DETAIL, NOTES = "biographical_detail", "notes"
type Drive = Callable[[FormWindow], None]


def _shown(window: MainWindow) -> QWidget:
    codex = window.page().findChild(Codex)
    assert codex is not None
    shown = codex.pages.currentWidget()
    assert shown is not None
    return shown


def _drive(drive: Drive, box: QDialog) -> None:
    assert isinstance(box, FormWindow)
    drive(box)


def _press(window: MainWindow, label: str, section: str, *drives: Drive) -> list[str]:
    """Press a section's button; what each box it opens is titled."""
    titles = answers(window, *(partial(_drive, drive) for drive in drives))
    press_on(_shown(window), label, section)
    assert len(titles) == len(drives)
    return titles


def _saved[R: Record](path: Path, record: R) -> R:
    with SagaReader.open(path) as reader:
        return reader.get(type(record), record.id).record


def _elsewhere(window: MainWindow, path: Path, record: Record) -> None:
    """Another storyguide's change, made while a box is open here."""
    assert window.saga is not None
    with SagaReader.open(path) as reader:
        version = reader.get(type(record), record.id).version
    put = Put(
        actor=Desk(),
        read=RecordsRead({record.id: version}),
        record=record,
        words="Changed elsewhere.",
    )
    assert isinstance(window.saga.writer.submit(put).result(WAIT), Applied)


def _write_at_length(box: FormWindow, label: str, words: str) -> None:
    field = rows(box)[label]
    assert isinstance(field, QPlainTextEdit)
    field.selectAll()
    QTest.keyClicks(field, words)


@pytest.mark.shows("tab/character/Description | Biographical Detail: Edit")
@pytest.mark.shows("tab/character/Description | Notes: Edit")
def test_what_is_written_of_someone_is_edited_and_never_overwrites_another_change(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    path = saga(sagas, records=(PIA, TOM))
    window.open_saga(path)
    window.open_character(PIA.id)

    def changed_meanwhile(box: FormWindow) -> None:
        typed(box, "Hair", "red")
        typed(box, "Eyes", "green")
        _elsewhere(window, path, replace(TOM, hair="black"))
        _elsewhere(window, path, replace(PIA, hair="brown", height=1.7))
        press(box, "Save")
        said = box.error.text()
        assert box.isVisible() and "nothing was saved" in said
        assert "now saved for Hair." in said and PIA.id not in said
        assert _saved(path, PIA).hair == "brown"
        press(box, "Save")

    title = "Edit Biographical Detail"
    assert _press(window, "Edit", DETAIL, changed_meanwhile) == [title]
    pia = _saved(path, PIA)
    assert (pia.hair, pia.eyes, pia.height) == ("red", "green", 1.7)
    assert _saved(path, TOM).hair == "black"

    _answer_what_is_offered_no_more(window, path)

    def every_kind(box: FormWindow) -> None:
        typed(box, "Year Born", "MCC")
        press(box, "Save")
        assert "whole number" in box.says.text()
        typed(box, "Year Born", "1195")
        typed(box, "Weight", "-3")
        press(box, "Save")
        assert "negative" in box.says.text()
        typed(box, "Weight", "61.5")
        pick(box, "Religion", "Pagan")
        pick(box, "Handedness", "left")
        _write_at_length(box, "Biography", "Born in Bonn.  ")
        press(box, "Save")

    _press(window, "Edit", DETAIL, every_kind)
    pia = _saved(path, PIA)
    assert (pia.year_of_birth, pia.weight, pia.height) == (1195, 61.5, 1.7)
    assert (pia.religion, pia.handedness) == ("Pagan", "left")
    assert pia.biography == "Born in Bonn."

    def thought_better_of(box: FormWindow) -> None:
        typed(box, "Hair", "white")
        press(box, "Cancel")

    _press(window, "Edit", DETAIL, thought_better_of)
    assert _saved(path, PIA) == pia

    _as_their_player(window, path, monkeypatch)


def _answer_what_is_offered_no_more(window: MainWindow, path: Path) -> None:
    """A field only passed over takes what was saved meanwhile, and an answer
    that can't be given any more is said to be lost."""
    was = _saved(path, PIA)

    def lost_meanwhile(box: FormWindow) -> None:
        pick(box, "Religion", "Pagan")
        pick(box, "Religion", PIA.religion)
        typed(box, "Weight", "-3")
        press(box, "Save")
        typed(box, "Weight", "70")
        _elsewhere(window, path, replace(was, religion="Jewish", hair="grey"))
        press(box, "Save")
        said = box.error.text()
        assert "answer for Religion can't be kept. The rest" in said
        assert "would replace" not in said
        press(box, "Save")

    _press(window, "Edit", DETAIL, lost_meanwhile)
    pia = _saved(path, PIA)
    assert (pia.religion, pia.hair, pia.weight) == ("Jewish", "grey", 70)


def _as_their_player(
    window: MainWindow, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In Play, their player writes all of it but when they were born."""
    assert window.saga is not None
    window.saga.writer.admit("ana", "player")
    for drawn in ("window", "changes"):
        monkeypatch.setattr(f"armarius.gui.{drawn}.DESKTOP", Viewer("ana", "player"))
    window.open_character(PIA.id)

    def not_the_year(box: FormWindow) -> None:
        assert "Year Born" not in rows(box)
        typed(box, "Player", "Ana")
        press(box, "Save")

    _press(window, "Edit", DETAIL, not_the_year)
    assert _saved(path, PIA).player_name == "Ana"

    def noted(box: FormWindow) -> None:
        _write_at_length(box, "Notes", "They fear the dark.")
        press(box, "Save")

    assert _press(window, "Edit", NOTES, noted) == ["Private notes of Pia"]
    pia = _saved(path, PIA)
    assert pia.private_notes == "They fear the dark."

    def taken_from_them(box: FormWindow) -> None:
        _elsewhere(window, path, replace(pia, owner="", known=False))
        _write_at_length(box, "Notes", "Lost.")
        press(box, "Save")
        assert "may not" in box.error.text() and not box.confirm.isEnabled()

    _press(window, "Edit", NOTES, taken_from_them)
    assert _saved(path, PIA).private_notes == "They fear the dark."
