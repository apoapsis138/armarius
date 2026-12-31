"""The UI tweaker's handover, offscreen: the changes copied as a list, and
saved with pictures of the app before and after them."""

from __future__ import annotations

from pathlib import Path

import pytest
from gui_kit import app_fixture  # noqa: F401
from PySide6.QtCore import QPoint
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QApplication,
    QDialog,
    QLabel,
    QListWidget,
)
from test_gui_ui_tweaker import (
    click,
    label,
    redraw,
    tweaker_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
)
from test_gui_ui_tweaker_arrange import settle
from test_gui_ui_tweaker_boxes import add, boxes, relabel
from test_gui_ui_tweaker_changes import choose, select, write

from armarius.gui.window import MainWindow
from tools.ui_tweaker.box import Box
from tools.ui_tweaker.session import Tweaker


def page_scroll(window: MainWindow) -> QAbstractScrollArea:
    """What the page's own column scrolls in: the tallest on show."""
    areas = window.page().findChildren(QAbstractScrollArea)
    return max(
        (area for area in areas if area.isVisible()),
        key=lambda area: area.verticalScrollBar().maximum(),
    )


def copied(tweaker: Tweaker) -> str:
    click(tweaker.panel.copy_changes)
    return QApplication.clipboard().text()


def enlarge(tweaker: Tweaker, name: str, presses: int) -> None:
    for _ in range(presses):
        click(tweaker.panel.shared[name][2])


def test_pictures_show_before_and_after_and_leave_the_app_as_it_was(
    tweaker: Tweaker, window: MainWindow
) -> None:
    # On Linux the first scroll alone draws the gilt name a few pixels apart.
    bar = page_scroll(window).verticalScrollBar()
    for end in (bar.maximum(), 0):
        bar.setValue(end)
        settle()
    plain = window.grab().toImage()
    enlarge(tweaker, "Value", 6)
    select(tweaker, label(window, "Prima"))
    add(tweaker, "below", "card")
    relabel(tweaker, "Sept")
    bar = page_scroll(window).verticalScrollBar()
    bar.setValue(bar.maximum())
    # The outline follows a scroll only once the thing is looked for again.
    tweaker.look_again()
    settle()
    down, shown = bar.value(), window.grab().toImage()
    assert down > 0

    before, after = tweaker.pictures()

    settle()
    assert page_scroll(window).verticalScrollBar().value() == down
    assert window.grab().toImage() == shown
    assert isinstance(tweaker.selected, Box)
    assert tweaker.selected.words == "Sept"
    assert not tweaker.changes.original
    # Without the outline round the box, which the window itself still has.
    tweaker.select(None)
    page_scroll(window).verticalScrollBar().setValue(down)
    settle()
    assert after.toImage() == window.grab().toImage()

    click(tweaker.panel.original)
    page_scroll(window).verticalScrollBar().setValue(down)
    settle()
    original = window.grab().toImage()
    assert before.toImage() == original
    assert tweaker.pictures()[0].toImage() == original
    assert tweaker.changes.original
    settle()
    assert window.grab().toImage() == original
    assert not boxes(window)
    page_scroll(window).verticalScrollBar().setValue(0)
    settle()
    assert window.grab().toImage() == plain


def test_the_list_names_each_change_by_screen_section_and_thing(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    select(tweaker, label(window, "House"))
    write(tweaker, "House of Hermes")
    select(tweaker, label(window, "Prima"))
    click(panel.only)
    choose(panel.colour, "accent")
    click(panel.arrows["left"])
    add(tweaker, "right", "field")
    relabel(tweaker, "Sept")
    click(panel.dimensions["width"][2])
    enlarge(tweaker, "Value", 2)
    window.open_worksheet("mag1")
    settle()

    assert copied(tweaker).splitlines() == [
        "UI tweaker: 7 changes",
        "Tried in Scriptorum, light, 1280 × 720, as the Storyguide",
        "",
        "Whole app",
        "- Shared Value, 12.5 pt → 13.5 pt",
        "",
        "Sagas › Matrix › Leandro, Description",
        "- Label “House”, in “Hermetic Background”:"
        " text “House” → “House of Hermes”  (all alike)",
        "- Label “Prima”, in “Hermetic Background”:"
        " colour Label → Accent  (this one only)",
        "- Label “Prima”, in “Hermetic Background”: moved left",
        "- Label “Prima”, in “Hermetic Background”: field box added to the right",
        "- Box, in “Hermetic Background”: label “” → “Sept”",
        "- Box “Sept”, in “Hermetic Background”: width 200 → 224 px",
    ]


def test_the_list_has_every_other_kind_and_marks_what_is_not_applied(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    select(tweaker, label(window, "House"))
    click(panel.more)
    choose(panel.step, "L")
    select(tweaker, label(window, "Prima"))
    click(panel.beside)
    click(label(window, "Age"))
    select(tweaker, label(window, "Domus Magna"))
    click(panel.move_to)
    click(label(window, "At a Glance"))
    click(panel.hide_it)
    click(panel.hide_it)
    select(tweaker, label(window, "Hermetic Background"))
    click(panel.only)
    choose(panel.role, "Page title")
    label(window, "Hermetic Background").hide()
    form = QDialog(window)
    form.setWindowTitle("A Form")
    field = QLabel("Line one\nand two", form)
    form.show()
    select(tweaker, field)
    choose(panel.colour, "accent")
    settle()

    lines = copied(tweaker).splitlines()

    assert lines[3:] == [
        "Sagas › Matrix › Leandro, Description",
        "- Label “House”, in “Hermetic Background”: columns 3 → 4",
        "- Label “House”, in “Hermetic Background”:"
        " spacing 24 px · XL across, 8 px · S down → L · 18  (all alike)",
        "- Label “Prima”, in “Hermetic Background”: placed beside Label “Age”",
        "- Label “Domus Magna”, in “Hermetic Background”: moved to “At a Glance”",
        "- Label “Domus Magna”, in “Hermetic Background”: hidden",
        "- Label “Domus Magna”, in “Hermetic Background”: shown again",
        "- Label “Hermetic Background”: type size Heading · 14 → Page title · 24"
        "  (this one only)  [not applied]",
        "",
        "Dialog “A Form”",
        "- Label “Line one and two”: colour Foreground → Accent  (all alike)",
    ]
    form.close()


def test_boxes_are_numbered_in_the_list_once_there_are_two(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    select(tweaker, label(window, "House"))
    add(tweaker, "right", "field")
    # One taken back doesn't count.
    click(panel.undo)
    select(tweaker, label(window, "House"))
    first = add(tweaker, "right", "field")
    assert "field box added to the right" in copied(tweaker)
    select(tweaker, label(window, "Prima"))
    add(tweaker, "right", "field")
    relabel(tweaker, "Sept")
    click(panel.dimensions["width"][2])
    click(panel.beside)
    click(first)

    assert copied(tweaker).splitlines()[4:] == [
        "- Label “House”, in “Hermetic Background”: field box 1 added to the right",
        "- Label “Prima”, in “Hermetic Background”: field box 2 added to the right",
        "- Box 2, in “Hermetic Background”: label “” → “Sept”",
        "- Box 2 “Sept”, in “Hermetic Background”: width 200 → 224 px",
        "- Box 2 “Sept”, in “Hermetic Background”: placed beside Box 1",
    ]


def test_the_list_is_the_same_while_the_original_shows(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    select(tweaker, label(window, "House"))
    click(panel.only)
    choose(panel.role, "Heading")

    click(panel.original)
    label(window, "House").hide()
    assert "(this one only)  [not applied]" in copied(tweaker)
    assert tweaker.changes.original

    click(panel.original)
    redraw(window)
    enlarge(tweaker, "Heading", 2)
    words = copied(tweaker)
    assert "→ Heading · 15  (this one only)\n" in words
    click(panel.original)
    assert copied(tweaker) == words


def test_closing_asks_again_only_once_what_was_copied_has_changed(
    tweaker: Tweaker, window: MainWindow
) -> None:
    asked: list[QDialog] = []
    tweaker.ask = lambda dialog: asked.append(dialog) or 0
    panel = tweaker.panel
    select(tweaker, label(window, "House"))
    choose(panel.role, "Heading")

    copied(tweaker)
    assert panel.count.text() == "1 change · copied"
    choose(panel.colour, "accent")
    assert panel.count.text() == "2 changes"
    window.close()
    settle()
    assert len(asked) == 1
    assert window.isVisible()

    copied(tweaker)
    window.close()
    settle()
    assert len(asked) == 1
    assert not window.isVisible()


def test_with_no_changes_it_says_why_and_asks_for_no_folder(
    tweaker: Tweaker, window: MainWindow
) -> None:
    asked: list[None] = []
    tweaker.handover.choose_folder = lambda: asked.append(None)
    QApplication.clipboard().setText("mine")
    panel = tweaker.panel

    click(panel.save_pictures)
    assert panel.handed.text() == "There are no changes to save."
    assert copied(tweaker) == "mine"
    assert panel.handed.text() == "There are no changes to copy."
    assert asked == []

    select(tweaker, label(window, "House"))
    assert not panel.handed.isVisible()


def test_saving_writes_both_pictures_and_the_list_and_never_over_a_file(
    tweaker: Tweaker,
    window: MainWindow,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    panel, folder = tweaker.panel, tmp_path / "chosen"
    folder.mkdir()
    chosen: list[Path | None] = [None, folder, folder, folder / "gone"]
    tweaker.handover.choose_folder = lambda: chosen.pop(0)
    select(tweaker, label(window, "House"))
    choose(panel.role, "Page title")

    click(panel.save_pictures)
    assert list(folder.iterdir()) == []
    assert panel.count.text() == "1 change"

    click(panel.save_pictures)
    stem = "01-leandro-description-light"
    names = [f"{stem}-1-before.webp", f"{stem}-2-after.webp", f"{stem}-changes.txt"]
    assert sorted(each.name for each in folder.iterdir()) == names
    assert panel.handed.text() == f"Saved 2 pictures and the list as “{stem}”."
    assert panel.count.text() == "1 change · copied"
    before, after = tweaker.pictures()
    kept = [QImage(str(folder / name)) for name in names[:2]]
    form = kept[0].format()
    assert kept == [each.toImage().convertToFormat(form) for each in (before, after)]
    words = (folder / names[2]).read_text(encoding="utf-8")
    assert words == copied(tweaker)

    click(panel.save_pictures)
    assert len(list(folder.iterdir())) == 6
    assert (folder / "02-leandro-description-light-2-after.webp").exists()

    choose(panel.colour, "accent")
    click(panel.save_pictures)
    assert panel.handed.text() == "Nothing was saved: the folder can't be written to."
    assert panel.count.text() == "2 changes"

    # The second picture can't be saved once the first is.
    monkeypatch.setattr(tweaker, "pictures", lambda: (before, QPixmap()))
    kept_files = {each: each.read_bytes() for each in folder.iterdir()}
    chosen.append(folder)
    click(panel.save_pictures)
    assert {each: each.read_bytes() for each in folder.iterdir()} == kept_files
    assert panel.handed.text() == "Nothing was saved: the folder can't be written to."
    assert panel.count.text() == "2 changes"


def test_a_save_whose_name_another_takes_first_has_the_next_number(
    tweaker: Tweaker,
    window: MainWindow,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = tmp_path / "chosen"
    folder.mkdir()
    tweaker.handover.choose_folder = lambda: folder
    touch, others = Path.touch, list[Path]()

    def beaten(path: Path, *, exist_ok: bool) -> None:
        if not others:
            others.append(path)
            path.write_text("another's", encoding="utf-8")
        touch(path, exist_ok=exist_ok)

    monkeypatch.setattr(Path, "touch", beaten)
    select(tweaker, label(window, "House"))
    choose(tweaker.panel.role, "Heading")

    click(tweaker.panel.save_pictures)

    assert "“02-leandro-description-light”" in tweaker.panel.handed.text()
    assert others[0].read_text(encoding="utf-8") == "another's"
    assert len(list(folder.iterdir())) == 4


def test_an_open_dialog_is_in_both_pictures(
    tweaker: Tweaker, window: MainWindow
) -> None:
    form = QDialog(window)
    form.setStyleSheet("background: #ff00ff;")
    form.resize(200, 100)
    form.move(window.mapToGlobal(QPoint(300, 200)))
    form.show()
    select(tweaker, label(window, "House"))
    choose(tweaker.panel.role, "Heading")

    for shot in tweaker.pictures():
        assert shot.size() == window.size()
        assert shot.toImage().pixelColor(400, 250).name() == "#ff00ff"
        assert shot.toImage().pixelColor(600, 250).name() != "#ff00ff"
    form.close()


def test_two_dialogs_alike_each_stay_scrolled_where_they_were(
    tweaker: Tweaker, window: MainWindow
) -> None:
    forms = [QDialog(window), QDialog(window)]
    lists = [QListWidget(form) for form in forms]
    for form, held in zip(forms, lists, strict=True):
        held.addItems([str(n) for n in range(100)])
        form.show()
    lists[0].verticalScrollBar().setValue(40)
    select(tweaker, label(window, "House"))
    choose(tweaker.panel.role, "Heading")

    tweaker.pictures()

    assert [held.verticalScrollBar().value() for held in lists] == [40, 0]
    for form in forms:
        form.close()
