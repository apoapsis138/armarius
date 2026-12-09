"""The desktop's Show card (gui/chronicle_pane.py): it never opens by
itself; Open opens its Handout as it stands (a picture in its own window),
for one who reads it now, and "Open the live record" only to one who may
read that record now."""

from __future__ import annotations

import gc
import os
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import shiboken6
from gui_steps import answering, assert_framed, click, section_buttons
from PySide6.QtCore import QEvent, QRect
from PySide6.QtGui import QImage, QScreen
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLabel,
    QPushButton,
    QToolButton,
)
from test_shows import _begun, _hilda_ref, _show

from ars_magica_manager import (
    chronicle,
    commands,
    host_table,
    references,
    shows,
    storage,
    viewing,
    virtual_tabletop,
)
from ars_magica_manager.forms import show as show_forms
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.chronicle_pane import (
    ChroniclePane,
    ShownCopy,
    ShownPicture,
)
from ars_magica_manager.gui.forms import ChooseDialog, MenuDrop
from ars_magica_manager.gui.themes import SCRIPTORUM, SCRIPTORUM_DARK
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Player

HOST = viewing.HOST


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _click(pane: ChroniclePane, name: str) -> None:
    found = pane.card_list()[-1].findChild(QToolButton, name)
    assert isinstance(found, QToolButton)
    found.click()


def _the_open(pane: ChroniclePane) -> QDialog:
    """The one Show window open."""
    [window] = pane.open_shows.values()
    return window


def _marks(pane: ChroniclePane) -> list[str]:
    card = pane.card_list()[-1]
    return [b.objectName() for b in card.findChildren(QToolButton)]


@pytest.mark.usefixtures("app")
def test_a_show_card_opens_its_copy_and_never_by_itself() -> None:
    saga, session, book = _begun()
    ran: list[commands.Command] = []
    pane = ChroniclePane(SCRIPTORUM, ran.append)
    opened: list[references.Ref] = []
    pane.open_record = opened.append
    pane.attach(saga, session, book, "ana")

    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref(), to=("ana",)))

    assert pane.lines()[-1] == "The storyguide shows: Hilda (to Ana)"
    assert ran == []  # told, never popped open
    assert _marks(pane) == ["open-show", "open-live"]
    _click(pane, "open-show")
    copy = _the_open(pane)
    assert isinstance(copy, ShownCopy)
    assert copy.windowTitle() == "Hilda"
    assert_framed(copy)
    assert "SHOWN-SECRET" in copy.text.toPlainText()
    copy.close()
    _click(pane, "open-live")
    assert opened == [_hilda_ref()]


@pytest.mark.usefixtures("app")
def test_a_copy_opens_under_its_heading_without_its_name_line_twice() -> None:
    saga, session, book = _begun()
    pane = ChroniclePane(SCRIPTORUM, lambda _c: None)
    pane.attach(saga, session, book, "ana")
    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref(), to=("ana",)))

    _click(pane, "open-show")

    copy = _the_open(pane)
    assert isinstance(copy, ShownCopy)
    assert copy.column.itemAt(0).widget().text() == "Hilda"
    first = copy.text.document().firstBlock()
    assert not (first.text() == "Hilda" and first.blockFormat().headingLevel() == 1)
    copy.close()


@pytest.mark.usefixtures("app")
def test_a_viewer_opened_after_a_theme_change_wears_the_new_paper() -> None:
    saga, session, book = _begun()
    pane = ChroniclePane(SCRIPTORUM, lambda _c: None)
    pane.attach(saga, session, book, "ana")
    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref(), to=("ana",)))

    pane.set_palette(SCRIPTORUM_DARK)
    _click(pane, "open-show")

    copy = _the_open(pane)
    assert isinstance(copy, ShownCopy)
    assert copy.p is SCRIPTORUM_DARK and copy.page.p is SCRIPTORUM_DARK
    copy.close()


@pytest.mark.usefixtures("app")
def test_a_withdrawn_show_reads_withdrawn_and_its_open_copy_closes() -> None:
    saga, session, book = _begun()
    pane = ChroniclePane(SCRIPTORUM, lambda _c: None)
    pane.attach(saga, session, book, "ana")
    shown = _show(
        book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref(), to=("ana",))
    )
    _click(pane, "open-show")
    copy = _the_open(pane)
    assert isinstance(copy, ShownCopy) and copy.isVisible()

    shows.withdraw(book, saga, session, shown.number, by=HOST, save=lambda _s: None)

    assert not copy.isVisible()
    show = next(
        c for c in pane.card_list() if c.line.startswith("The storyguide shows")
    )
    marks = [b.objectName() for b in show.findChildren(QToolButton)]
    assert "open-show" not in marks and "open-live" not in marks
    note = show.findChild(QLabel, "show-withdrawn")
    assert isinstance(note, QLabel) and note.text() == "Withdrawn"
    assert pane.lines()[-1] == "The storyguide withdraws: Hilda"


@pytest.mark.usefixtures("app")
def test_the_storyguide_still_opens_a_withdrawn_show_from_its_card() -> None:
    saga, session, book = _begun()
    pane = ChroniclePane(SCRIPTORUM, lambda _c: None)
    pane.attach(saga, session, book, HOST)
    shown = _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))
    shows.withdraw(book, saga, session, shown.number, by=HOST, save=lambda _s: None)

    show = next(
        c for c in pane.card_list() if c.line.startswith("The storyguide shows")
    )
    marks = [b.objectName() for b in show.findChildren(QToolButton)]
    assert "open-show" in marks and "withdraw-show" not in marks
    assert show.findChild(QLabel, "show-withdrawn") is not None


@pytest.mark.usefixtures("app")
def test_a_redraw_works_out_the_withdrawn_shows_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, session, book = _begun()
    pane = ChroniclePane(SCRIPTORUM, lambda _c: None)
    pane.attach(saga, session, book, "ana")
    for title in ("One", "Two", "Three"):
        _show(book, saga, session, chronicle.ShowCall(title, _hilda_ref()))
    asked: list[int] = []
    real = shows.withdrawn

    def counted(found: chronicle.HasEntries) -> set[int]:
        asked.append(1)
        return real(found)

    monkeypatch.setattr(shows, "withdrawn", counted)
    pane._redraw_cards()  # pyright: ignore[reportPrivateUsage]

    assert len(asked) == 1


@pytest.mark.usefixtures("app")
def test_a_copy_shows_markup_in_it_as_words_never_as_html() -> None:
    shown = shows.Shown("Hilda", '<span style="font-size:72pt">big</span> words')
    window = ShownCopy(shown, SCRIPTORUM)
    words = window.text.toPlainText()
    window.close()
    assert '<span style="font-size:72pt">big</span>' in words


@pytest.mark.usefixtures("app")
def test_the_storyguide_withdraws_from_the_card() -> None:
    saga, session, book = _begun()
    ran: list[commands.Command] = []
    pane = ChroniclePane(SCRIPTORUM, ran.append)
    pane.attach(saga, session, book, HOST)
    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))

    assert "withdraw-show" in _marks(pane)
    _click(pane, "withdraw-show")
    [asked] = ran
    assert isinstance(asked, commands.Confirm) and asked.yes_label == "Withdraw"
    [made] = [h for h in saga.handouts if h.source == "characters:hilda"]
    assert made.grants
    asked.apply()
    assert made.grants == {}
    show = next(
        c for c in pane.card_list() if c.line.startswith("The storyguide shows")
    )
    # The storyguide still reads it.
    assert show.findChild(QToolButton, "open-show") is not None

    reader = ChroniclePane(SCRIPTORUM, lambda _c: None)
    reader.attach(saga, session, book, "ana")
    assert "withdraw-show" not in _marks(reader)


@pytest.mark.usefixtures("app")
def test_no_live_record_for_one_the_player_may_not_read_now() -> None:
    saga, session, book = _begun()
    saga.characters[2].known = False
    pane = ChroniclePane(SCRIPTORUM, lambda _c: None)
    pane.attach(saga, session, book, "ana")

    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))

    assert _marks(pane) == ["open-show"]


@pytest.mark.usefixtures("app")
def test_no_open_for_one_who_joined_the_table_after_the_show() -> None:
    saga, session, book = _begun()
    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))
    saga.players.append(Player("dov", "Dov"))
    pane = ChroniclePane(SCRIPTORUM, lambda _c: None)

    pane.attach(saga, session, book, "dov")

    show = next(
        c for c in pane.card_list() if c.line.startswith("The storyguide shows")
    )
    marks = [b.objectName() for b in show.findChildren(QToolButton)]
    assert "open-show" not in marks
    _, held = show_forms.shows_held(saga, session, "dov")
    assert held == []


@pytest.mark.usefixtures("app")
def test_a_show_told_before_its_saga_arrives_opens_once_it_does() -> None:
    saga, session, book = _begun()
    behind = deepcopy(saga)  # a seat's saga, not yet read again
    pane = ChroniclePane(SCRIPTORUM, lambda _c: None)
    pane.attach(behind, session, book, "ana")

    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref(), to=("ana",)))
    assert "open-show" not in _marks(pane)

    pane.attach(deepcopy(saga), session, book, "ana")

    assert "open-show" in _marks(pane)


@pytest.mark.usefixtures("app")
def test_a_character_a_player_plays_has_a_handouts_card_on_its_diary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    virtual_tabletop.set_on(True)
    saga, session, book = _begun()
    aelfric = saga.characters[0]
    aelfric.background.player_ids = ["ana"]
    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))
    storage.save_saga(saga)
    monkeypatch.setattr(chronicle, "here", lambda: "ana")
    window = MainWindow(saga_ids=[saga.id])
    window.load(saga)
    window.show_character(aelfric.id)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    page.open_chapter("Diary")
    ana = viewing.viewer_for(next(p for p in saga.players if p.id == "ana"))
    monkeypatch.setattr(viewing, "current", lambda: ana)  # as at Ana's seat

    opener = section_buttons(page, "Handouts")["Open Handouts"]
    # The last entry is the Handout shown (the first writes one).
    asked = answering(window, lambda d: d.list.setCurrentRow(d.list.count() - 1), "Pin")
    click(opener)

    chooser, arranging = asked
    assert isinstance(chooser, ChooseDialog)
    # What to do with the chosen Handout drops as a menu.
    assert isinstance(arranging, MenuDrop) and arranging.anchor is opener
    assert arranging.entries() == ["Open", "Rename", "Pin", "Move to folder"]
    window.show_character(saga.characters[1].id)  # Brigit, Ben's
    other = window.page()
    assert isinstance(other, CharacterSheet)
    other.open_chapter("Diary")
    with pytest.raises(AssertionError, match="Handouts"):
        section_buttons(other, "Handouts")


@pytest.mark.usefixtures("app")
def test_a_player_writes_a_handout_of_their_own_from_open_handouts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Open Handouts, choose Write a Handout..., fill in the form and save:
    the saga keeps a Handout that is Ana's."""
    virtual_tabletop.set_on(True)
    saga, _session, _book = _begun()
    aelfric = saga.characters[0]
    aelfric.background.player_ids = ["ana"]
    storage.save_saga(saga)
    monkeypatch.setattr(chronicle, "here", lambda: "ana")
    window = MainWindow(saga_ids=[saga.id])
    window.load(saga)
    window.show_character(aelfric.id)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    page.open_chapter("Diary")
    ana = viewing.viewer_for(next(p for p in saga.players if p.id == "ana"))
    monkeypatch.setattr(viewing, "current", lambda: ana)  # as at Ana's seat

    opener = section_buttons(page, "Handouts")["Open Handouts"]
    asked = answering(
        window,
        lambda d: d.list.setCurrentRow(0),
        {"title": "My diary", "text": "We reached the mill."},
    )
    click(opener)

    chooser, form = asked
    assert isinstance(chooser, ChooseDialog)
    assert chooser.list.item(0).text().startswith("Write a Handout")
    assert form.windowTitle() == "Write a Handout"
    [written] = storage.load_saga(saga.id).handouts
    assert (written.title, written.owner) == ("My diary", "ana")


@pytest.mark.usefixtures("app")
def test_handouts_asked_from_manage_drop_their_menu_from_its_button(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Not from the pointer, though the Diary's Open Handouts asks the same.
    virtual_tabletop.set_on(True)
    saga, session, book = _begun()
    aelfric = saga.characters[0]
    aelfric.background.player_ids = ["ana"]
    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))
    storage.save_saga(saga)
    monkeypatch.setattr(chronicle, "here", lambda: "ana")
    window = MainWindow(saga_ids=[saga.id])
    window.load(saga)
    window.show_character(aelfric.id)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    page.open_chapter("Manage")
    asker = next(
        b
        for b in page.findChildren(QPushButton)
        if b.text().strip() == "Handouts" and b.isVisibleTo(page)
    )
    asked = answering(window, lambda d: d.list.setCurrentRow(d.list.count() - 1), "Pin")
    click(asker)

    _chooser, arranging = asked
    assert isinstance(arranging, MenuDrop) and arranging.anchor is asker


@pytest.mark.usefixtures("app")
def test_a_shown_picture_opens_in_its_own_window() -> None:
    saga, session, book = _begun()
    pane = ChroniclePane(SCRIPTORUM, lambda _c: None)
    pane.attach(saga, session, book, "ben")

    _show(
        book,
        saga,
        session,
        chronicle.ShowCall("The Rhine", picture=("maps", "rhine.png"), to=("ben",)),
    )
    _click(pane, "open-show")

    shown = _the_open(pane)
    assert isinstance(shown, ShownPicture)
    assert shown.windowTitle() == "The Rhine"
    assert_framed(shown)
    shown.close_button.click()
    assert not shown.isVisible()


@pytest.mark.usefixtures("app")
def test_a_withdrawn_shows_open_picture_closes() -> None:
    saga, session, book = _begun()
    pane = ChroniclePane(SCRIPTORUM, lambda _c: None)
    pane.attach(saga, session, book, "ben")
    shown = _show(
        book,
        saga,
        session,
        chronicle.ShowCall("The Rhine", picture=("maps", "rhine.png"), to=("ben",)),
    )
    _click(pane, "open-show")
    picture = _the_open(pane)
    assert isinstance(picture, ShownPicture) and picture.isVisible()

    shows.withdraw(book, saga, session, shown.number, by=HOST, save=lambda _s: None)

    assert not picture.isVisible()


class _SlowSeat(host_table.HostTable):
    """A Remote seat's table whose host is still sending its pictures."""

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.held: dict[tuple[str, str], bytes] = {}

    def picture(self, folder: str, name: str) -> bytes | None:
        return self.held.get((folder, name))

    def picture_coming(self, folder: str, name: str) -> bool:
        return (folder, name) not in self.held


def _waiting_on_the_rhine() -> tuple[ChroniclePane, _SlowSeat, list[commands.Command]]:
    """Ben's pane at a seat, with the Rhine shown to him and still coming."""
    saga, session, book = _begun()
    ran: list[commands.Command] = []
    pane = ChroniclePane(SCRIPTORUM, ran.append)
    table = _SlowSeat(saga, session, "ben")
    pane.attach(saga, session, book, "ben", table)
    _show(
        book,
        saga,
        session,
        chronicle.ShowCall("The Rhine", picture=("maps", "rhine.png"), to=("ben",)),
    )
    _click(pane, "open-show")
    return pane, table, ran


@pytest.mark.usefixtures("app")
def test_a_shown_picture_still_coming_is_drawn_once_it_comes() -> None:
    """Opened before its picture came, it says so; drawn again while it is
    still coming (another picture came), it keeps waiting; once it comes,
    it is drawn."""
    pane, table, _ran = _waiting_on_the_rhine()
    first = _the_open(pane)
    assert isinstance(first, ShownPicture)
    assert first.picture.text() == "The picture is on its way from the host…"

    pane.pictures_arrived()  # another picture came
    table.held[("maps", "rhine.png")] = b"not a picture"
    pane.pictures_arrived()

    shown = _the_open(pane)
    assert isinstance(shown, ShownPicture)
    assert shown.picture.text() == "The file isn't a supported picture."


@pytest.mark.usefixtures("app")
def test_a_show_gone_while_its_picture_came_closes_quietly() -> None:
    """Its Handout gone before the picture came: the window closes, with
    no refusal popping up of itself."""
    pane, _table, ran = _waiting_on_the_rhine()
    waiting = _the_open(pane)
    assert pane.saga is not None
    pane.saga.handouts.clear()

    pane.pictures_arrived()

    assert not waiting.isVisible()
    assert not pane.open_shows
    assert ran == []


def _open_from(pane: ChroniclePane, title: str) -> None:
    """Click Open on the card that shows `title`."""
    card = next(
        c for c in pane.card_list() if c.line == f"The storyguide shows: {title}"
    )
    found = card.findChild(QToolButton, "open-show")
    assert isinstance(found, QToolButton)
    found.click()


@pytest.mark.usefixtures("app")
def test_withdrawing_the_first_of_two_open_shows_closes_only_its_window() -> None:
    saga, session, book = _begun()
    pane = ChroniclePane(SCRIPTORUM, lambda _c: None)
    pane.attach(saga, session, book, "ana")
    first = _show(book, saga, session, chronicle.ShowCall("One", _hilda_ref()))
    second = _show(book, saga, session, chronicle.ShowCall("Two", _hilda_ref()))
    _open_from(pane, "One")
    _open_from(pane, "Two")
    one, two = pane.open_shows[first.number], pane.open_shows[second.number]
    assert one.isVisible() and two.isVisible()

    shows.withdraw(book, saga, session, first.number, by=HOST, save=lambda _s: None)

    assert not one.isVisible()
    assert two.isVisible()
    assert list(pane.open_shows) == [second.number]
    two.close()


@pytest.mark.usefixtures("app")
def test_a_closed_shown_window_is_deleted_and_nothing_keeps_it() -> None:
    saga, session, book = _begun()
    pane = ChroniclePane(SCRIPTORUM, lambda _c: None)
    pane.attach(saga, session, book, "ana")
    shown = _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))
    _open_from(pane, "Hilda")
    window = pane.open_shows[shown.number]
    assert isinstance(window, ShownCopy)

    window.close_button.click()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    assert pane.open_shows == {}
    assert not shiboken6.isValid(window)


@pytest.mark.usefixtures("app")
def test_leaving_the_book_closes_its_open_show_windows() -> None:
    # Another book's Show of the same number is not this one.
    saga, session, book = _begun()
    pane = ChroniclePane(SCRIPTORUM, lambda _c: None)
    pane.attach(saga, session, book, "ana")
    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))
    _open_from(pane, "Hilda")
    window = _the_open(pane)

    pane.detach()

    assert not window.isVisible()
    assert pane.open_shows == {}


def _work_area(monkeypatch: pytest.MonkeyPatch, width: int, height: int) -> None:
    """Every screen's free area (less the taskbar) is `width` x `height`."""
    monkeypatch.setattr(
        QScreen, "availableGeometry", lambda _screen: QRect(0, 0, width, height)
    )


def _picture_window(folder: Path, width: int, height: int) -> ShownPicture:
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(0)
    file = folder / f"{width}x{height}.png"
    assert image.save(str(file))
    return ShownPicture(shows.Shown("A picture", picture=file.read_bytes()), SCRIPTORUM)


def _delete(window: ShownPicture) -> None:
    """Close the window and have Qt delete it, as the app's own opener does
    (delete_once_closed). A window opened with no parent and left to the
    collector is freed with the buttons it holds, deleting them twice
    (Window.exec), which hangs the process."""
    window.close()
    window.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.mark.usefixtures("app")
def test_a_small_picture_is_drawn_at_its_own_size_a_large_one_fits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _work_area(monkeypatch, 1920, 1040)

    def drawn(width: int, height: int) -> tuple[int, int]:
        window = _picture_window(tmp_path, width, height)
        found = window.picture.pixmap()
        size = found.width(), found.height()
        _delete(window)
        return size

    assert drawn(150, 200) == (150, 200)
    assert drawn(1800, 700) == (900, 350)


@pytest.mark.usefixtures("app")
def test_picture_windows_opened_one_after_another_are_deleted_safely(
    tmp_path: Path,
) -> None:
    for width, height in [(150, 200), (1800, 700)] * 10:
        _delete(_picture_window(tmp_path, width, height))
        gc.collect()


@pytest.mark.usefixtures("app")
def test_a_large_picture_on_a_short_screen_fits_with_its_close_in_reach(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _work_area(monkeypatch, 1366, 728)
    window = _picture_window(tmp_path, 2000, 1500)
    window.show()
    try:
        least = window.minimumSizeHint()
        assert least.height() <= 728 and least.width() <= 1366
        assert window.frameGeometry().bottom() < 728
        assert window.picture.pixmap().height() < 700
        assert window.close_button.isVisible()
    finally:
        _delete(window)


@pytest.mark.usefixtures("app")
def test_a_picture_on_a_tiny_screen_is_still_drawn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _work_area(monkeypatch, 120, 90)
    window = _picture_window(tmp_path, 2000, 1500)
    drawn = window.picture.pixmap()
    _delete(window)
    assert not drawn.isNull() and drawn.height() > 0
