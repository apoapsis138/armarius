"""Changing what a character's sheet says, from the sheet itself."""

from __future__ import annotations

import html
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import NoReturn

import pytest
from conftest import assert_refused_unchanged, saga_snapshot
from creation_kit import TAUGHT
from gui_kit import (
    FLAMMA,
    WAIT,
    answers,
    app_fixture,  # noqa: F401
    button_of,
    buttons_of,
    click_row,
    listed_in,
    pick,
    press,
    press_on,
    rows,
    saga,
    sagas_fixture,  # noqa: F401
    typed,
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QWidget,
)

from armarius.commands import (
    AdvanceSeason,
    Applied,
    Desk,
    Put,
    RecordsRead,
    Seat,
    SetPortrait,
    WholeSaga,
)
from armarius.gui.character_sheet import CharacterSheet
from armarius.gui.characteristic_cards import CharacterHeader
from armarius.gui.form_window import FormWindow
from armarius.gui.portrait_frame import Frame
from armarius.gui.score_field import ScoreCard
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import (
    AbilityXp,
    Character,
    Covenant,
    CreationSpend,
    Record,
    Secret,
)
from armarius.seats import Viewer, seat_view
from armarius.store import SagaReader, UnreadableSaga
from armarius.store.pictures import folder_of

PIA = Character(
    id="ch-pia", name="Pia", owner="ana", known=True, religion="Of the old gods"
)
TOM = Character(id="ch-tom", name="Tom")
NOVA = Character(id="ch-nova", name="Nova", play_state="In Creation")
(AWARENESS,) = FLAMMA.abilities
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
        kept = saga_snapshot(path)
        press(box, "Save")
        said = box.error.text()
        assert box.isVisible() and "nothing was saved" in said
        assert "now saved for Hair." in said and PIA.id not in said
        assert saga_snapshot(path) == kept
        press(box, "Save")

    title = "Edit Biographical Detail"
    assert _press(window, "Edit", DETAIL, changed_meanwhile) == [title]
    pia = _saved(path, PIA)
    assert (pia.hair, pia.eyes, pia.height) == ("red", "green", 1.7)
    assert _saved(path, TOM).hair == "black"

    _answer_what_is_offered_no_more(window, path)

    def every_kind(box: FormWindow) -> None:
        typed(box, "Age", "MCC")
        press(box, "Save")
        assert "whole number" in box.says.text()
        typed(box, "Age", "25")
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
    """A field passed over or put back to its start takes what was saved
    meanwhile without claiming a conflict or a lost answer."""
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
        assert "can't be kept" not in said and "would replace" not in said
        # Hair is typed over the grey that box took up, not the first red.
        typed(box, "Hair", "white")
        _elsewhere(window, path, replace(was, religion="Jewish"))
        press(box, "Save")
        assert "now saved for Hair." in box.error.text()
        # Saved as they typed it, then put back: that is another's change too.
        _elsewhere(window, path, replace(was, religion="Jewish", hair="white"))
        press(box, "Save")
        assert "would replace" not in box.error.text()
        _elsewhere(window, path, replace(was, religion="Jewish", hair="grey"))
        press(box, "Save")
        assert "now saved for Hair." in box.error.text()
        press(box, "Save")

    _press(window, "Edit", DETAIL, lost_meanwhile)
    pia = _saved(path, PIA)
    assert (pia.religion, pia.hair, pia.weight) == ("Jewish", "white", 70)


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
        assert "Age" not in rows(box)
        typed(box, "Player", "Ana")
        press(box, "Save")

    _press(window, "Edit", DETAIL, not_the_year)
    assert _saved(path, PIA).player_name == "Ana"

    def noted(box: FormWindow) -> None:
        _write_at_length(box, "Notes", "They fear the dark.")
        press(box, "Save")

    unbroken = "They\N{NO-BREAK SPACE}fear the dark."
    _elsewhere(window, path, replace(_saved(path, PIA), private_notes=unbroken))
    window.open_character(PIA.id)
    assert _press(window, "Edit", NOTES, noted) == ["Private notes of Pia"]
    pia = _saved(path, PIA)
    assert pia.private_notes == "They fear the dark."

    def taken_from_them(box: FormWindow) -> None:
        _elsewhere(window, path, replace(pia, owner="", known=False))
        _write_at_length(box, "Notes", "Lost.")
        press(box, "Save")
        assert "may not" in box.error.text() and not box.confirm.isEnabled()
        assert [*rows(box)] == ["Notes"]

    _press(window, "Edit", NOTES, taken_from_them)
    assert _saved(path, PIA).private_notes == "They fear the dark."
    _notes_put_back(window, path, pia)


def _notes_put_back(window: MainWindow, path: Path, pia: Character) -> None:
    def only_looked_at(box: FormWindow) -> None:
        for change in changes:
            if change is None:  # a letter is typed, and deleted again
                QTest.keyClicks(rows(box)["Notes"], "x")
                QTest.keyClick(rows(box)["Notes"], Qt.Key.Key_Backspace)
                continue
            _elsewhere(window, path, change)
            press(box, "Save")
        assert not box.confirm.isEnabled() and not rows(box)

    def last_line_deleted(box: FormWindow) -> None:
        field = rows(box)["Notes"]
        QTest.keyClick(field, Qt.Key.Key_End, Qt.KeyboardModifier.ControlModifier)
        QTest.keyClick(field, Qt.Key.Key_Backspace)
        press(box, "Save")

    # The box itself writes these words another way.
    bats = replace(pia, private_notes="The dark.\r\nBats.\n")
    _elsewhere(window, path, bats)
    window.open_character(PIA.id)
    _press(window, "Edit", NOTES, last_line_deleted)
    assert _saved(path, PIA).private_notes == "The dark.\nBats."

    gone = replace(pia, owner="", known=False)
    hidden = replace(pia, private_notes="They hide it.")
    longer = replace(pia, private_notes="The dark.\r\nBats.\n\n")
    for changes in ((None, gone), (None, hidden, gone), (longer, None, gone)):
        _elsewhere(window, path, bats)
        window.open_character(PIA.id)
        _press(window, "Edit", NOTES, only_looked_at)


def _header(window: MainWindow) -> CharacterHeader:
    QApplication.processEvents()  # the page is drawn again once it is saved
    header = window.page().findChild(CharacterHeader)
    assert header is not None
    return header


def _card(window: MainWindow, name: str) -> ScoreCard:
    cards = _header(window).cards
    assert cards is not None
    return cards.cards[name]


def _type_over(window: MainWindow, name: str, *keys: Qt.Key | str) -> None:
    """Double-click a Characteristic's card, then press the `keys` in the field
    that opens."""
    left = Qt.MouseButton.LeftButton
    card = _card(window, name)
    QTest.mouseClick(card, left)
    QTest.mouseDClick(card, left)
    _keys(window, name, *keys)


def _keys(window: MainWindow, name: str, *keys: Qt.Key | str) -> None:
    field = _card(window, name).editing
    assert field is not None
    for key in keys:
        if isinstance(key, str):
            QTest.keyClicks(field, key)
        else:
            QTest.keyClick(field, key)


def _open(window: MainWindow) -> list[str]:
    """The Characteristics whose fields are open."""
    cards = _header(window).cards
    assert cards is not None
    return [key for key, card in cards.cards.items() if card.editing is not None]


def _chosen(window: MainWindow) -> str:
    cards = _header(window).cards
    assert cards is not None
    lit = [key for key, card in cards.cards.items() if getattr(card, "chosen", False)]
    return " ".join(lit)


def _says(window: MainWindow) -> str:
    codex = window.page().findChild(Codex)
    assert codex is not None
    return " ".join(words(codex.inspector))


def _press_header(window: MainWindow, label: str, *drives: Drive) -> list[str]:
    titles = answers(window, *(partial(_drive, drive) for drive in drives))
    press_on(_header(window), label)
    assert len(titles) == len(drives)
    return titles


@pytest.mark.shows("page/character | Character info: Edit")
@pytest.mark.shows("page/character | Characteristics: Edit")
@pytest.mark.shows("tab/worksheet/Concept | Edit type")
@pytest.mark.shows("tab/worksheet/Concept | Edit Year Born (now Edit Age)")
def test_who_someone_is_is_changed_from_their_sheet_and_worksheet(
    window: MainWindow, sagas: Path
):
    home = Covenant(id="cov-home", name="Durenmar")
    path = saga(sagas, records=(home, NOVA, TOM, FLAMMA))
    window.open_saga(path)
    window.open_character(NOVA.id)

    def renamed(box: FormWindow) -> None:
        typed(box, "Name", " ")
        press(box, "Save")
        assert "give them one" in box.says.text()
        typed(box, "Name", "Nova of Bonn")
        pick(box, "Type", "grog")
        pick(box, "Covenant", home.id)
        press(box, "Save")

    assert _press_header(window, "Edit", renamed) == ["Edit Character Info"]
    nova = _saved(path, NOVA)
    assert (nova.name, nova.type) == ("Nova of Bonn", "grog")
    assert nova.covenant_id == home.id
    assert "ova of Bonn Grog  ·  Durenmar" in " ".join(words(_header(window)))

    def bought(box: FormWindow) -> None:
        typed(box, "Stamina (Sta)", "2")
        press(box, "Save")

    assert _press_header(window, "Characteristics", bought) == ["Edit Characteristics"]
    assert _saved(path, NOVA).stamina == 2

    def companion(box: FormWindow) -> None:
        pick(box, "Type", "companion")
        press(box, "Save")

    def born(box: FormWindow) -> None:
        assert [*rows(box)] == ["Age"]
        typed(box, "Age", "25")
        press(box, "Save")

    window.open_worksheet(NOVA.id)
    assert _press(window, "Edit type", "", companion) == ["Edit Character Info"]
    assert _press(window, "Edit Age", "", born) == ["Edit Age"]
    nova = _saved(path, NOVA)
    assert (nova.type, nova.year_of_birth) == ("companion", 1195)

    def homeless(box: FormWindow) -> None:
        kinds = rows(box)["Type"]
        assert isinstance(kinds, QComboBox) and kinds.count() == 2
        pick(box, "Type", "Mythic Companion")
        press(box, "Save")

    # In Play, only the two kinds of companion change places.
    window.open_character(TOM.id)
    assert "Characteristics" not in buttons_of(_header(window))
    _press_header(window, "Edit", homeless)
    assert _saved(path, TOM).type == "Mythic Companion"

    def settled(box: FormWindow) -> None:
        assert [*rows(box)] == ["Name", "Covenant"]
        press(box, "Cancel")

    window.open_character(FLAMMA.id)
    _press_header(window, "Edit", settled)


@pytest.mark.shows("page/character | Characteristic card: edit the score in place")
@pytest.mark.shows("page/character | Creation points line under Characteristics")
def test_a_characteristic_is_typed_over_on_its_card(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    path = saga(sagas, records=(NOVA, PIA, TOM))
    window.open_saga(path)
    window.open_character(NOVA.id)
    keys = Qt.Key

    QTest.mouseClick(_card(window, "stamina"), Qt.MouseButton.LeftButton)
    assert _open(window) == [] and "Points:" not in _says(window)
    _type_over(window, "stamina", "2")
    assert "3 of 7 spent" in _says(window)
    # Tab saves it and opens the next card, whatever was saved elsewhere.
    _keys(window, "stamina", keys.Key_Tab)
    assert _saved(path, NOVA).stamina == 2
    assert _open(window) == ["presence"]
    _keys(window, "presence", "1")
    _elsewhere(window, path, replace(_saved(path, NOVA), hair="red"))
    assert _open(window) == ["presence"]
    _keys(window, "presence", keys.Key_Return)
    nova = _saved(path, NOVA)
    assert (nova.presence, nova.hair) == (1, "red") and _open(window) == []

    _type_over(window, "presence", "3", keys.Key_Escape)
    assert _open(window) == [] and "Points:" not in _says(window)
    _type_over(window, "presence", "3")
    _elsewhere(window, path, replace(nova, presence=2))
    assert _open(window) == [] and _saved(path, NOVA).presence == 2
    _type_over(window, "dexterity", "-1")
    QTest.mouseClick(_card(window, "perception"), Qt.MouseButton.LeftButton)
    # The click is made on the page as drawn again, once it is there.
    for _ in range(3):
        QApplication.processEvents()
    assert _chosen(window) == "perception"
    assert _saved(path, NOVA).dexterity == -1 and _open(window) == []

    # Typed on a page not drawn again yet, it doesn't replace a newer score.
    page = window.page()
    assert isinstance(page, CharacterSheet) and page.sheet.scores is not None
    act = page.sheet.scores.act("dexterity", 1)
    _elsewhere(window, path, replace(_saved(path, NOVA), dexterity=2))
    said: list[str] = []
    answers(window, lambda box: said.extend(words(box)))
    assert window.changes.ask_act(act) is None
    assert "nothing was saved" in " ".join(said)
    assert _saved(path, NOVA).dexterity == 2

    _typed_over_in_play(window, path, monkeypatch)


def _typed_over_in_play(
    window: MainWindow, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In Play the storyguide is asked first, and a player can't."""
    window.open_character(PIA.id)

    def answered(button: str) -> Callable[[QDialog], None]:
        def answer(box: QDialog) -> None:
            assert isinstance(box, FormWindow)
            assert "Stamina from 0 to +1" in box.says.text()
            press(box, button)

        return answer

    titles = answers(window, answered("Cancel"), answered("Change"))
    _type_over(window, "stamina", "1", Qt.Key.Key_Tab)
    assert _saved(path, PIA).stamina == 0 and _open(window) == ["presence"]
    _keys(window, "presence", Qt.Key.Key_Escape)
    _type_over(window, "stamina", "1", Qt.Key.Key_Return)
    assert titles == ["Change Stamina"] * 2
    assert _saved(path, PIA).stamina == 1

    assert window.saga is not None
    window.saga.writer.admit("ana", "player")
    monkeypatch.setattr("armarius.gui.window.DESKTOP", Viewer("ana", "player"))
    window.open_character(PIA.id)
    QTest.mouseDClick(_card(window, "stamina"), Qt.MouseButton.LeftButton)
    assert _open(window) == []


def _picture(path: Path, colour: Qt.GlobalColor) -> Path:
    drawn = QImage(80, 100, QImage.Format.Format_RGB32)
    drawn.fill(colour)
    assert drawn.save(str(path))
    return path


def _unusable(whole: Path) -> tuple[Path, Path]:
    """The picture `whole` cut short, and it again past the size kept."""
    torn, large = whole.with_name("torn.png"), whole.with_name("large.png")
    torn.write_bytes(whole.read_bytes()[:40])
    large.write_bytes(whole.read_bytes() + b"\0" * 5 * 1024 * 1024)
    return torn, large


def _frame(window: MainWindow) -> Frame:
    found = window.page().findChild(Frame)
    assert found is not None
    return found


@pytest.mark.shows("page/character | Header: portrait: choose, change and remove")
def test_a_portrait_is_chosen_changed_and_removed_at_the_desk_alone(
    window: MainWindow, sagas: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    path = saga(sagas, records=(PIA, replace(TOM, storyguide_id="bo")))
    window.open_saga(path)
    window.open_character(PIA.id)
    blue = _picture(tmp_path / "blue.png", Qt.GlobalColor.blue)
    red = _picture(tmp_path / "red.jpg", Qt.GlobalColor.red)
    torn, large = _unusable(blue)
    folders: list[str] = []

    def click(*picks: Path | None, take: str = "", meanwhile: Character = PIA) -> str:
        """Click the frame and pick a file; what any notice after it says."""
        said: list[str] = []

        def choose(_parent: object, title: str, *_: object) -> tuple[str, str]:
            folders.append(title)
            if meanwhile is not PIA:
                _elsewhere(window, path, meanwhile)
            return str(picks[0] or ""), ""

        monkeypatch.setattr(QFileDialog, "getOpenFileName", choose)
        asked = [lambda box: press(box, take)] if take else []
        titles = answers(window, *asked, lambda box: said.extend(words(box)))
        _click_frame(window)
        assert ("Portrait of Pia" in titles) is bool(take)
        QApplication.processEvents()
        return " ".join(said)

    assert _frame(window).toolTip() == "Choose a portrait"
    assert click(None) == "" and _saved(path, PIA).portrait is None
    assert len(folders) == 1
    assert "no longer there.png can't be read." in click(
        tmp_path / "no longer there.png"
    )
    assert "larger than 5 MB" in click(large)
    assert "damaged" in click(torn) and _saved(path, PIA).portrait is None
    assert click(blue) == "" and set(folders) == {"A portrait of Pia"}
    first = _saved(path, PIA).portrait
    assert first and _frame(window).has_picture()

    kept = _damaged(path, first, torn)
    assert click(blue, take="Choose Another") == "" and _same_bytes(kept, blue)

    assert _frame(window).toolTip() == "Change the portrait"
    assert "Pia keeps their portrait." in click(torn, take="Choose Another")
    assert click(red, take="Cancel") == "" and _saved(path, PIA).portrait == first
    thinner = replace(_saved(path, PIA), weight=50.0)
    said = click(red, take="Choose Another", meanwhile=thinner)
    assert "nothing was saved" in said and _saved(path, PIA) == thinner
    assert click(red, take="Choose Another") == ""
    assert _saved(path, PIA).portrait not in (None, first)

    folders.clear()
    assert click(take="Remove") == "" and not folders
    assert _saved(path, PIA).portrait is None and not _frame(window).has_picture()

    def full(*_: object) -> str:
        raise OSError("No space left on device")

    with monkeypatch.context() as patched:
        patched.setattr("armarius.store.pictures.write", full)
        assert "is the disk full?" in click(blue)
    _a_seat_changes_no_portrait(window, path, monkeypatch)
    folders.clear()
    assert _frame(window).toolTip() == "" and click(blue) == "" and not folders


def _click_frame(window: MainWindow) -> None:
    """Click the portrait with each button; only the left one chooses."""
    for button in (Qt.MouseButton.RightButton, Qt.MouseButton.LeftButton):
        QTest.mouseClick(_frame(window), button)
        QApplication.processEvents()


def _damaged(path: Path, name: str, torn: Path) -> Path:
    """The saga's own copy of a portrait, cut short on the disk."""
    kept = folder_of(path) / "portraits" / name
    kept.write_bytes(torn.read_bytes())
    return kept


def _same_bytes(one: Path, other: Path) -> bool:
    return one.read_bytes() == other.read_bytes()


def _a_seat_changes_no_portrait(
    window: MainWindow, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No seat may, nor the desk for one another storyguide runs or it hasn't
    read. Pia is on show at their player's seat from here on."""
    assert window.saga is not None
    writer = window.saga.writer
    writer.admit("ana", "player")
    writer.admit("bo", "storyguide")
    with SagaReader.open(path) as reader:
        read = RecordsRead(
            {id: reader.get(Character, id).version for id in (PIA.id, TOM.id)}
        )
    unread = RecordsRead({})
    for actor, id in ((Seat("ana"), PIA.id), (Seat("bo"), TOM.id), (Desk(), TOM.id)):
        sent = SetPortrait(actor=actor, read=read, character_id=id, picture=None)
        assert_refused_unchanged(writer, path, sent, reason="not permitted")
    sent = SetPortrait(actor=Desk(), read=unread, character_id=PIA.id, picture=None)
    assert_refused_unchanged(writer, path, sent, reason="invalid")
    monkeypatch.setattr("armarius.gui.window.DESKTOP", Viewer("ana", "player"))
    window.redraw()


def test_a_change_to_a_read_only_saga_is_refused_in_words(
    window: MainWindow, sagas: Path
):
    path = saga(sagas, records=(PIA, TOM))
    path.chmod(0o444)
    try:
        window.open_saga(path)
        window.open_character(PIA.id)
        kept = saga_snapshot(path)

        def refused(box: FormWindow) -> None:
            typed(box, "Hair", "red")
            press(box, "Save")
            assert box.error.text() == "Not saved: the saga's file is read-only."
            assert box.isVisible() and box.given["hair"] == "red"
            press(box, "Cancel")

        _press(window, "Edit", DETAIL, refused)
        assert saga_snapshot(path) == kept
    finally:
        path.chmod(0o666)


def _secrets(window: MainWindow) -> dict[str, list[QPushButton]]:
    """Turn to the Secrets chapter: its buttons."""
    codex = window.page().findChild(Codex)
    assert codex is not None and codex.open_chapter("Secrets")
    return buttons_of(_shown(window), "secrets")


def _said(window: MainWindow) -> str:
    return " ".join(words(_shown(window)))


@pytest.mark.shows("tab/character/Secrets | Secrets: Add, Edit and Remove")
@pytest.mark.shows("page/character | split_secret (More action)")
@pytest.mark.shows("page/character | reveal_secret (More action)")
@pytest.mark.shows("page/character | conceal_secret (More action)")
def test_a_storyguide_writes_reveals_and_deletes_secrets_no_player_is_told_of(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    path = saga(sagas, records=(PIA, TOM))
    window.open_saga(path)
    window.open_character(PIA.id)
    assert list(_secrets(window)) == ["Add"]
    assert "No secrets yet: add what only you should know" in _said(window)

    def written(box: FormWindow) -> None:
        typed(box, "Title", "Lineage")
        press(box, "Add")
        assert box.isVisible() and "Secret" in box.says.text()
        _write_at_length(box, "Secret", "Born of the sea.")
        press(box, "Add")

    assert _press(window, "Add", "secrets", written) == ["Add a Secret"]
    (lineage,) = _saved(path, PIA).secrets
    assert (lineage.title, lineage.text) == ("Lineage", "Born of the sea.")
    assert lineage.revealed_year is None and "Not revealed" in _said(window)

    # One of a single paragraph has nothing to split.
    assert list(_secrets(window)) == ["Add", "Edit", "Delete", "Reveal"]
    assert not button_of(_shown(window), "Edit", "secrets").isEnabled()
    click_row(_shown(window), "Lineage")

    def gone_meanwhile(box: FormWindow) -> None:
        _elsewhere(window, path, replace(PIA, secrets=()))
        _write_at_length(box, "Secret", "Lost.")
        press(box, "Save")
        assert "nothing left here to change" in box.error.text()
        # What they wrote can still be copied. What was only shown goes.
        assert [*rows(box)] == ["Secret"]

    titles = _press(window, "Edit", "secrets", gone_meanwhile)
    assert titles == ["Edit Secret of Pia"] and not _saved(path, PIA).secrets

    _reveal_and_hide(window, path, TOM, lineage)
    _reveal_and_hide(window, path, replace(TOM, owner="ana"), lineage)
    _reveal_and_hide(window, path, PIA, lineage)
    _reveal_unread(window, path, monkeypatch)
    _split_and_delete(window, path, lineage)
    with SagaReader.open(path) as reader:
        diary = " ".join(entry.words for entry in reader.diary())
        assert reader.get(Character, PIA.id).record.secrets
        assert "Secret" not in repr(seat_view(reader, Viewer("ana", "player")).diary)
    assert "A Secret of Pia's was deleted." in diary
    assert not any(each in diary for each in ("Lineage", "Debt", "sea", "wolves"))

    monkeypatch.setattr("armarius.gui.window.DESKTOP", Viewer("ana", "player"))
    window.open_character(PIA.id)
    codex = window.page().findChild(Codex)
    assert codex is not None and codex.open_chapter("Known")
    assert not buttons_of(_shown(window))


def _next_season(window: MainWindow, path: Path) -> None:
    assert window.saga is not None
    with SagaReader.open(path) as reader:
        read = WholeSaga(reader.change_counter)
    moved = window.saga.writer.submit(AdvanceSeason(actor=Desk(), read=read))
    assert isinstance(moved.result(WAIT), Applied)


def _reveal_and_hide(
    window: MainWindow, path: Path, who: Character, lineage: Secret
) -> None:
    _elsewhere(window, path, replace(who, secrets=(lineage,)))
    window.open_character(who.id)
    _secrets(window)

    def reveal(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        said = html.unescape(box.says.text())
        assert f"Reveal Lineage to the players? It shows in {who.name}'s" in said
        unknown = not who.known and not who.owner
        assert (f"They don't know of {who.name} yet" in said) is unknown
        _next_season(window, path)
        press(box, "Reveal")

    def hide(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "Hide Lineage from the players again?" in box.says.text()
        press(box, "Hide")

    for label, drive, title in (
        ("Reveal", reveal, "Reveal the Secret"),
        ("Hide Again", hide, "Hide the Secret Again"),
    ):
        click_row(_shown(window), "Lineage")
        shown = answers(window, drive, lambda _: None)
        press_on(_shown(window), label, "secrets")
        assert shown == [title, title]
        with SagaReader.open(path) as reader:
            now = reader.info()
        when = (now.year, now.season) if label == "Reveal" else (None, None)
        left = replace(lineage, revealed_year=when[0], revealed_season=when[1])
        assert _saved(path, who).secrets == (left,)


def _reveal_unread(
    window: MainWindow, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A saga that can't be read as they agree to it is refused in words."""
    kept = saga_snapshot(path)

    def unreadable() -> NoReturn:
        raise UnreadableSaga("Durenmar.armarius can't be read.")

    def reveal(box: QDialog) -> None:
        assert isinstance(box, FormWindow) and window.saga is not None
        monkeypatch.setattr(window.saga.reader, "info", unreadable)
        press(box, "Reveal")
        assert box.error.text() == "The saga could not be accessed."
        assert box.isVisible() and not box.confirm.isEnabled()

    click_row(_shown(window), "Lineage")
    answers(window, reveal, lambda _: None)
    press_on(_shown(window), "Reveal", "secrets")
    assert window.saga is None and saga_snapshot(path) == kept
    window.open_saga(path)
    window.open_character(PIA.id)


def _split_and_delete(window: MainWindow, path: Path, lineage: Secret) -> None:
    """Each paragraph of a Secret split stays as revealed as the whole was."""
    told = replace(
        lineage,
        text="Born of the sea.\n \nRaised by wolves.",
        revealed_year=1220,
        revealed_season="Spring",
    )
    kept = Secret(id="s-2", title="Debt", text="Owes the miller.")
    _elsewhere(window, path, replace(PIA, secrets=(told, kept)))
    window.open_character(PIA.id)
    _secrets(window)
    click_row(_shown(window), "Debt")
    assert "Debt" in button_of(_shown(window), "Split", "secrets").toolTip()
    assert "Owes" not in _says(window)
    click_row(_shown(window), "Lineage")

    def split(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "Raised by wolves." in box.says.text()
        press(box, "Split")

    boxes = answers(window, split, lambda _: None)
    press_on(_shown(window), "Split", "secrets")
    assert boxes == ["Split by Paragraph", "Split by Paragraph"]
    first, second, third = _saved(path, PIA).secrets
    assert (first, third) == (replace(told, text="Born of the sea."), kept)
    assert second == replace(told, id=second.id, title="", text="Raised by wolves.")
    assert second.id not in {first.id, third.id}

    click_row(_shown(window), "Debt")

    def delete(box: FormWindow) -> None:
        assert "Delete Debt?" in box.says.text()
        press(box, "Delete")

    assert _press(window, "Delete", "secrets", delete) == ["Are you sure?"]
    assert _saved(path, PIA).secrets == (first, second)


def _chapter(window: MainWindow, name: str) -> QWidget:
    codex = window.page().findChild(Codex)
    assert codex is not None and codex.open_chapter(name)
    return _shown(window)


def _choose(box: QDialog, name: str) -> None:
    listed = box.findChild(QListWidget, "chooseList")
    assert listed is not None
    listed.setCurrentItem(listed_in(box)[name])
    assert isinstance(box, FormWindow)
    press(box, "Choose")


def _buy(box: FormWindow, xp: str, specialty: str, agree: str) -> None:
    typed(box, "XP", xp)
    typed(box, "Specialty", specialty)
    press(box, agree)


def _added_meanwhile(window: MainWindow, path: Path, box: FormWindow) -> None:
    """Another adds the same Ability, its region not written alike, and takes it
    off once this box is given up."""
    before = _saved(path, FLAMMA)
    alike = AbilityXp(id="ab_area_lore", detail="rhine", xp=30)
    _elsewhere(window, path, replace(before, abilities=(*before.abilities, alike)))
    kept = saga_snapshot(path)
    typed(box, "XP", "15")
    press(box, "Confirm")
    assert "Press Confirm" not in box.error.text()
    press(box, "Confirm")
    assert "They have Area Lore: rhine already." in box.says.text()
    assert box.isVisible() and saga_snapshot(path) == kept
    press(box, "Cancel")
    _elsewhere(window, path, before)


@pytest.mark.shows("tab/character/Abilities | Abilities: Add, Edit and Remove")
@pytest.mark.shows("tab/character/Abilities | Add Ability picker")
def test_an_ability_is_added_changed_and_deleted_and_none_given_free_is_lost(
    window: MainWindow, sagas: Path
):
    given = AbilityXp(id="ab_swim", xp=5, granted_xp=5, grants=(TAUGHT,))
    path = saga(sagas, records=(replace(FLAMMA, abilities=(AWARENESS, given)),))
    window.open_saga(path)
    window.open_character(FLAMMA.id)
    _chapter(window, "Abilities")
    lore = "Area Lore: (Region)"

    def picked(box: FormWindow) -> None:
        assert lore in listed_in(box) and "Awareness" not in listed_in(box)
        _choose(box, lore)

    def which(box: FormWindow) -> None:
        press(box, "Confirm")
        assert box.isVisible() and "Say which region." in box.says.text()
        typed(box, "Region", " Rhine ")
        press(box, "Confirm")

    def bought(box: FormWindow) -> None:
        typed(box, "XP", "-1")
        assert "be negative." in box.says.text()
        typed(box, "XP", "15")
        assert "Area Lore: Rhine: Score 2 · Score 3 at 30 xp" in box.says.text()
        _buy(box, "15", " history ", "Confirm")

    def again(box: FormWindow) -> None:
        typed(box, "Region", "rhine")
        press(box, "Confirm")
        assert "They have Area Lore: Rhine already." in box.says.text()

    def cancelled(box: FormWindow) -> None:
        press(box, "Cancel")

    asked = ["Add an Ability", lore]
    titles = _press(window, "Add", "abilities", picked, which, cancelled)
    assert titles == [*asked, "Area Lore: Rhine"]
    assert _saved(path, FLAMMA).abilities == (AWARENESS, given)
    for last in (partial(_added_meanwhile, window, path), bought):
        assert _press(window, "Add", "abilities", picked, which, last) == titles
    rhine = AbilityXp(id="ab_area_lore", detail="Rhine", xp=15, specialty="history")
    assert _saved(path, FLAMMA).abilities == (AWARENESS, given, rhine)
    assert _press(window, "Add", "abilities", picked, again) == asked

    click_row(_shown(window), "Swim")
    assert not button_of(_shown(window), "Delete", "abilities").isEnabled()

    def given_free(box: FormWindow) -> None:
        _buy(box, "4", "", "Save")
        assert "5 xp of it was given free" in box.says.text() and box.isVisible()
        _buy(box, "6", "", "Save")

    assert _press(window, "Edit", "abilities", given_free) == ["Swim"]
    given = replace(given, xp=6)
    assert _saved(path, FLAMMA).abilities == (AWARENESS, given, rhine)

    click_row(_shown(window), "Area Lore: Rhine")

    def delete(box: FormWindow) -> None:
        assert "Delete Area Lore: Rhine?" in box.says.text()
        press(box, "Delete")

    assert _press(window, "Delete", "abilities", delete) == ["Are you sure?"]
    assert _saved(path, FLAMMA).abilities == (AWARENESS, given)


@pytest.mark.shows("tab/character/Hermetic Magic | Known Spells: Remove")
def test_a_player_changes_only_a_specialty_until_creation_is_over(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    bought = CreationSpend(budget="stage_childhood", target=AWARENESS.id, amount=30)
    making = replace(
        FLAMMA, owner="ana", play_state="In Creation", creation_ledger=(bought,)
    )
    playing = replace(FLAMMA, id="ch-played", owner="ana")
    path = saga(sagas, records=(making, playing))
    window.open_saga(path)
    window.open_character(making.id)
    _chapter(window, "Abilities")
    click_row(_shown(window), "Awareness")

    def from_the_worksheet(box: FormWindow) -> None:
        assert "Awareness 30 xp (30 spent). Take worksheet xp" in box.says.text()

    _press(window, "Edit", "abilities", from_the_worksheet)

    assert window.saga is not None
    window.saga.writer.admit("ana", "player")
    for drawn in ("window", "changes"):
        monkeypatch.setattr(f"armarius.gui.{drawn}.DESKTOP", Viewer("ana", "player"))
    window.redraw()
    _chapter(window, "Abilities")
    assert list(buttons_of(_shown(window), "abilities")) == ["Edit"]

    def specialty(box: FormWindow) -> None:
        assert list(rows(box)) == ["Specialty"]
        assert "worksheet" not in box.says.text()
        typed(box, "Specialty", "listening")
        press(box, "Save")

    click_row(_shown(window), "Awareness")
    _press(window, "Edit", "abilities", specialty)
    heard = replace(AWARENESS, specialty="listening")
    assert _saved(path, making).abilities == (heard,)
    assert "Delete" not in buttons_of(_chapter(window, "Hermetic Magic"), "spells")

    window.open_character(playing.id)
    click_row(_chapter(window, "Hermetic Magic"), "Pilum of Fire")

    def delete(box: FormWindow) -> None:
        assert "Delete Pilum of Fire?" in box.says.text()
        press(box, "Delete")

    assert _press(window, "Delete", "spells", delete) == ["Are you sure?"]
    assert _saved(path, playing).spells == FLAMMA.spells[1:]
