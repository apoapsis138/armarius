"""A joined saga's pages in the desktop window, drawn and changed through its
host, and what a lost connection leaves (docs/threat-model-remote-seats.md,
"The player's side")."""

from __future__ import annotations

from dataclasses import replace
from html import unescape
from pathlib import Path

import pytest
from conftest import KeepAsIs, writer_on
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    buttons_of,
    open_chapter,
    press,
    press_on,
    sagas_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    wait_until,
    window_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    words,
)
from joined_kit import Line, joined
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QLabel, QPlainTextEdit, QSpinBox, QWidget
from seat_kit import (
    INFO,
    edit_ana,
    host_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    identity_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    saga_path_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    writer_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
)
from sources_kit import answer
from test_port_apprenticeship import MARCUS

from armarius.commands import Applied, SingleWriter
from armarius.gui import seat_source
from armarius.gui.form_window import FormWindow
from armarius.gui.note import NoteStrip
from armarius.gui.window import MainWindow
from armarius.records import Character
from armarius.remote import page_asks
from armarius.remote.host import RemoteHost
from armarius.remote.identity import HostIdentity
from armarius.store import SagaReader, SagaStore, Stored

LOST = "Connection lost; trying again…"
ON_SHEET = ["Sagas", "Durenmar", "Tytalus"]
WROTE = "Born by the Rhine."


@pytest.fixture(name="line")
def line_fixture(
    window: MainWindow, host: RemoteHost, writer: SingleWriter, identity: HostIdentity
) -> Line:
    """The line of a window on the sheet of Ana's own character."""
    assert isinstance(answer(writer, KeepAsIs(record=MARCUS)), Applied)
    line = joined(window, host, identity)
    window.open_character("ch-ana")
    assert window.crumb_names() == ON_SHEET
    return line


def _saved(path: Path, who: str = "ch-ana") -> Stored[Character]:
    with SagaReader.open(path) as saga:
        return saga.get(Character, who)


def _type_notes(box: QDialog) -> FormWindow:
    """Type in the box, until the host has said the answers will do."""
    assert isinstance(box, FormWindow), words(box)
    field = box.findChild(QPlainTextEdit)
    assert field is not None
    field.setPlainText(WROTE)
    assert not box.confirm.isEnabled()
    assert wait_until(box.confirm.isEnabled)
    return box


def _write_notes(box: QDialog) -> None:
    press(_type_notes(box), "Save")


def _says(within: QWidget, text: str) -> bool:
    return any(text in unescape(each) for each in words(within))


def _edit_notes(window: MainWindow) -> None:
    press_on(window.page(), "Edit", "notes")


def _note(window: MainWindow) -> str:
    note = window.findChild(NoteStrip)
    return note.text() if note is not None and note.isVisible() else ""


def _reconnect(window: MainWindow, line: Line) -> None:
    held = window.page()
    line.mend()
    assert wait_until(lambda: not _note(window) and window.page() is not held)


def test_a_player_reads_and_changes_their_character_through_the_host(
    window: MainWindow, line: Line, writer: SingleWriter, saga_path: Path
) -> None:
    assert _says(window.page(), "Ana's note.")
    # What only the saga's own computer can do is left out.
    open_chapter(window, "Manage")
    assert not {"Print…", "Delete…"} & buttons_of(window.page()).keys()
    open_chapter(window, "Description")

    asked = answers(window, _write_notes)
    _edit_notes(window)
    assert asked == ["Private notes of Tytalus"]
    assert _saved(saga_path).record.private_notes == WROTE
    assert wait_until(lambda: _says(window.page(), WROTE))

    # A change by someone else is drawn; one made under an open form refuses it.
    edit_ana(writer, saga_path, private_notes="The storyguide's.")
    assert wait_until(lambda: _says(window.page(), "The storyguide's."))

    def too_late(box: QDialog) -> None:
        edit_ana(writer, saga_path, private_notes="Another's.")
        _write_notes(box)
        said.extend(words(box))

    said: list[str] = []
    answers(window, too_late)
    _edit_notes(window)
    assert any("changed" in each for each in said), said
    assert _saved(saga_path).record.private_notes == "Another's."
    assert line.sent


def test_a_row_of_a_worksheets_table_is_saved_through_the_host(
    window: MainWindow, line: Line, saga_path: Path
) -> None:
    window.open_worksheet(MARCUS.id)
    open_chapter(window, "Apprenticeship")

    def creo() -> QSpinBox:
        boxes = window.page().findChildren(QSpinBox)
        return next(b for b in boxes if b.accessibleName().startswith("Creo:"))

    def typed(xp: str) -> None:
        read = words(window.page())
        creo().setFocus()
        creo().selectAll()
        QTest.keyClicks(creo(), xp)
        # The host says what it would come to before it is saved.
        assert wait_until(lambda: words(window.page()) != read)

    def saved() -> int:
        arts = _saved(saga_path, MARCUS.id).record.arts
        return next(art.xp for art in arts if art.art == "creo")

    typed("46")
    before = window.page()
    QTest.keyClick(creo(), Qt.Key.Key_Return)
    assert wait_until(lambda: window.page() is not before)
    assert saved() == creo().value() == 46
    # A row whose answer is lost was saved once, and says it may have been.
    asked = answers(window, lambda box: told.extend(words(box)))
    told: list[str] = []
    typed("47")
    line.lose_next_answer()
    QTest.keyClick(creo(), Qt.Key.Key_Return)
    assert wait_until(lambda: bool(told))
    assert asked == ["Connection Lost"] and "may or may not" in told[-1]
    _reconnect(window, line)
    assert saved() == 47


def test_while_the_line_is_down_the_page_stays_and_nothing_is_sent(
    window: MainWindow, line: Line, saga_path: Path
) -> None:
    before, version = words(window.page()), _saved(saga_path).version
    line.cut()
    assert wait_until(lambda: _note(window) == LOST)
    assert window.crumb_names() == ON_SHEET
    window.redraw()
    assert words(window.page()) == before
    # Another page can't be had, so the one held stays.
    window.open_worksheet(MARCUS.id)
    assert window.crumb_names() == ON_SHEET

    sent = line.sent
    told: list[str] = []
    asked = answers(window, lambda box: told.extend(words(box)))
    _edit_notes(window)
    assert asked == ["Connection Lost"]
    assert told[-1] == "The connection is lost, so nothing was sent."
    assert line.sent == sent

    _reconnect(window, line)
    assert _saved(saga_path).version == version
    answers(window, _write_notes)
    _edit_notes(window)
    assert _saved(saga_path).record.private_notes == WROTE


def test_what_may_have_applied_is_said_and_never_sent_again(
    window: MainWindow, line: Line, saga_path: Path
) -> None:
    def drop(box: QDialog) -> None:
        typed = _type_notes(box)
        line.lose_next_answer()
        press(typed, "Save")

    told: list[str] = []
    asked = answers(window, drop, lambda box: told.extend(words(box)))
    _edit_notes(window)
    assert wait_until(lambda: len(asked) == 2)
    assert asked == ["Private notes of Tytalus", "Connection Lost"]
    assert "It may or may not have applied; nothing will be sent again." in told[-1]
    applied = _saved(saga_path)
    assert applied.record.private_notes == WROTE
    _reconnect(window, line)
    assert wait_until(lambda: _says(window.page(), WROTE))
    assert _saved(saga_path) == applied


def test_confidence_is_spent_on_a_roll_whose_answer_was_lost(
    window: MainWindow, line: Line
) -> None:
    def roll(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        line.lose_next_answer()
        press(box, "Roll")

    def spend(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        came_back.extend(words(box))
        press(box, "Spend Confidence")

    came_back: list[str] = []
    spent: list[str] = []
    asked = answers(
        window,
        roll,
        lambda _: line.mend(),
        spend,
        lambda box: spent.extend(words(box)),
    )
    press_on(window.page(), "Roll", "personality_traits")
    assert wait_until(lambda: len(asked) == 4), asked
    assert asked[1:] == ["Connection Lost", "Your Roll Came Back", "Spend Confidence"]
    fell = "Personality Trait: Brave: stress die 5 + 3 = 8 vs 6: succeeds by 2"
    assert any(fell in each for each in came_back)
    assert any("Confidence" in each for each in spent)
    # It is offered once.
    line.cut()
    assert wait_until(lambda: _note(window) == LOST)
    _reconnect(window, line)
    assert len(asked) == 4


def test_a_page_a_seat_may_no_longer_have_gives_the_one_before_it(
    window: MainWindow,
    line: Line,
    host: RemoteHost,
    writer: SingleWriter,
    saga_path: Path,
) -> None:
    # Another's character is still read, without what only its player may read.
    edit_ana(writer, saga_path, owner="ben", known=False)
    assert wait_until(lambda: not _says(window.page(), "Ana's note."))
    assert window.crumb_names() == ON_SHEET
    edit_ana(writer, saga_path, owner="")
    assert wait_until(lambda: window.crumb_names() == ["Sagas", "Durenmar"])
    assert not any("Tytalus" in each for each in words(window.page()))

    # Hidden while the line was down, a page held goes as soon as it is back.
    window.open_character(MARCUS.id)
    line.cut()
    assert wait_until(lambda: _note(window) == LOST)
    with SagaReader.open(saga_path) as saga:
        marcus = saga.get(Character, MARCUS.id).record
    gone = KeepAsIs(record=replace(marcus, owner="", known=False))
    assert isinstance(answer(writer, gone), Applied)
    assert window.crumb_names() == ["Sagas", "Durenmar", "Marcus"]
    line.mend()
    assert wait_until(lambda: window.crumb_names() == ["Sagas", "Durenmar"])

    # A seat ended meanwhile is told of, and its page goes.
    line.cut()
    assert wait_until(lambda: _note(window) == LOST)
    asked = answers(window, lambda _: None)
    host.revoke_seat("ana")
    line.mend()
    assert wait_until(lambda: bool(asked))
    assert window.crumb_names() == ["Sagas"] and window.joined is None


def test_pictures_past_the_most_kept_are_let_go(
    window: MainWindow,
    tmp_path: Path,
    identity: HostIdentity,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "Pictures.armarius"
    names: list[str] = []
    with SagaStore.create(path, INFO) as saga, saga.write() as tx:
        for at in range(3):
            picture = b"\x89PNG\r\n\x1a\n" + bytes([at]) * 92
            names.append(tx.keep_picture("portraits", picture))
            tx.put(
                Character(
                    id=f"ch-{at}", name=f"ch-{at}", owner="ana", portrait=names[at]
                )
            )
    monkeypatch.setattr(seat_source, "MOST_PICTURES", 250)
    with writer_on(path) as writer:
        host = RemoteHost(writer=writer, saga_path=path, identity=identity)
        try:
            joined(window, host, identity)
            assert window.joined is not None
            source = window.joined.source
            kept = [name for name in names if source.picture(name) is not None]
            assert len(kept) == 2
            assert {"ch-0", "ch-1", "ch-2"} <= set(words(window.page()))
        finally:
            host.stop()


def test_what_a_host_says_is_only_words_and_nonsense_ends_the_connection(
    window: MainWindow,
    line: Line,
    writer: SingleWriter,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    drawn = '<img src="//evil.example.org/x">'

    def only_words(within: QWidget) -> None:
        labels = [each for each in within.findChildren(QLabel) if "evil" in each.text()]
        assert labels
        for each in labels:
            as_written = each.textFormat() == Qt.TextFormat.PlainText
            assert as_written or "<img" not in each.text(), each.text()

    edit_ana(writer, saga_path, name=drawn, concept=drawn, private_notes=drawn)
    assert wait_until(lambda: _says(window.page(), drawn))
    only_words(window.page())
    answers(window, only_words)
    _edit_notes(window)

    # An answer that is no page isn't drawn, and nothing more is asked.
    asked = answers(window, lambda _: None)
    monkeypatch.setattr(page_asks, "write_answer", lambda *_: ({"": "Page"}, {}))
    window.open_worksheet(MARCUS.id)
    assert wait_until(lambda: bool(asked))
    assert asked == ["Connection Ended"] and window.crumb_names() == ["Sagas"]
    assert window.joined is None and line.sent
