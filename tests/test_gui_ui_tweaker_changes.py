"""The UI tweaker's changes, offscreen and made from its panel: each is put on
the app's screens, kept through a redraw and taken off again."""

from __future__ import annotations

import pytest
from gui_kit import app_fixture  # noqa: F401
from PySide6.QtGui import QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QGridLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from test_gui_ui_tweaker import (
    click,
    label,
    redraw,
    tweaker_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
)

from armarius.gui.forms.window import ConfirmDialog
from armarius.gui.style.titles import GiltName
from armarius.gui.window import MainWindow
from tools.ui_tweaker.describe import colour_of, spacing_of
from tools.ui_tweaker.session import Tweaker

LABEL, HEADING, PAGE_TITLE = 12, 14, 24


def select(tweaker: Tweaker, widget: QWidget) -> None:
    if not tweaker.inspecting:
        click(tweaker.panel.inspect)
    click(widget)


def choose(box: QComboBox, value: str) -> None:
    """Pick the choice that stands for `value`, as from the open list."""
    index = box.findData(value)
    assert index >= 0
    assert box.isEnabled()
    box.setCurrentIndex(index)
    box.activated.emit(index)


def write(tweaker: Tweaker, words: str) -> None:
    tweaker.panel.words.selectAll()
    QTest.keyClicks(tweaker.panel.words, words)


def sizes(window: MainWindow, *words: str) -> list[float]:
    return [label(window, each).font().pointSizeF() for each in words]


def test_a_change_to_all_alike_outlives_a_redraw_and_comes_off_clean(
    tweaker: Tweaker, window: MainWindow
) -> None:
    house = label(window, "House")
    before = house.font()
    select(tweaker, house)

    choose(tweaker.panel.role, "Heading")

    assert sizes(window, "House", "Prima") == [HEADING, HEADING]

    redraw(window)

    assert label(window, "House") is not house
    assert sizes(window, "House", "Prima") == [HEADING, HEADING]

    click(tweaker.panel.undo)

    assert label(window, "House").font() == before
    assert label(window, "House").styleSheet() == ""
    assert not tweaker.panel.undo.isEnabled()


def test_just_this_one_leaves_those_alike_as_they_were(
    tweaker: Tweaker, window: MainWindow
) -> None:
    select(tweaker, label(window, "House"))
    click(tweaker.panel.only)

    choose(tweaker.panel.role, "Heading")

    assert sizes(window, "House", "Prima") == [HEADING, LABEL]


def test_the_panel_says_how_many_are_alike(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    page = window.page()
    chips = [QPushButton(words, page) for words in ("All", "Magi", "Grogs")]
    for chip in chips:
        chip.setProperty("chosen", "of a test")
        chip.show()

    select(tweaker, chips[0])

    assert panel.all_alike.text() == "All 3 alike"
    assert (panel.all_alike.isChecked(), panel.only.isChecked()) == (True, False)

    click(panel.only)
    select(tweaker, chips[1])

    # A thing with no changes of its own starts with all alike.
    assert panel.all_alike.isChecked()


def test_each_control_changes_the_thing_and_undo_takes_back_the_last(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    p = window.palette_
    select(tweaker, label(window, "House"))
    spacing = spacing_of(label(window, "House"))
    colour = colour_of(label(window, "House"), p)

    choose(panel.colour, "accent")
    choose(panel.step, "L")
    write(tweaker, "Domus")

    held = label(window, "Domus")
    assert colour_of(held, p) == "Accent"
    assert spacing_of(held) == "18 px · L"
    # Typing is one change, however many letters it takes.
    assert panel.count.text() == "3 changes"
    assert panel.words.text() == "Domus"

    click(panel.undo)
    held = label(window, "House")
    assert panel.words.text() == "House"
    assert spacing_of(held) == "18 px · L"

    click(panel.undo)
    assert spacing_of(held) == spacing
    assert colour_of(held, p) == "Accent"

    click(panel.undo)
    assert colour_of(held, p) == colour


def test_reset_takes_every_change_off(tweaker: Tweaker, window: MainWindow) -> None:
    select(tweaker, label(window, "House"))
    choose(tweaker.panel.role, "Heading")
    select(tweaker, label(window, "Prima"))
    write(tweaker, "Rank")

    click(tweaker.panel.reset)

    assert sizes(window, "House", "Prima") == [LABEL, LABEL]
    assert tweaker.panel.count.text() == "0 changes"


def test_a_change_is_there_again_after_going_to_another_screen(
    tweaker: Tweaker, window: MainWindow
) -> None:
    select(tweaker, label(window, "House"))
    choose(tweaker.panel.role, "Heading")
    write(tweaker, "Domus")

    window.open_worksheet("mag1")
    QApplication.processEvents()
    assert tweaker.changes.lost == []
    window.open_character("mag1")
    QApplication.processEvents()

    assert sizes(window, "Domus", "Prima") == [HEADING, HEADING]


def test_what_a_thing_cannot_be_given_is_greyed(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    controls = (panel.role, panel.colour, panel.words)
    assert not any(control.isEnabled() for control in (*controls, panel.only))

    plain = QWidget(window.page())
    plain.resize(40, 40)
    plain.show()
    select(tweaker, plain)

    assert not any(control.isEnabled() for control in controls)
    assert panel.only.isEnabled()

    # A label that paints itself, whose words Qt's own drawing never shows.
    name = next(f for f in window.page().findChildren(GiltName) if f.isVisible())
    select(tweaker, name)

    assert not any(control.isEnabled() for control in controls)


def test_the_text_box_takes_the_ink_of_a_theme_chosen_later(
    tweaker: Tweaker, window: MainWindow
) -> None:
    select(tweaker, label(window, "House"))

    tweaker.panel.mode.textActivated.emit("Dark")

    ink = QPalette.ColorRole.Text
    assert tweaker.panel.words.palette().color(ink) == QApplication.palette().color(ink)


def test_a_value_the_app_sets_on_a_changed_thing_is_kept(
    tweaker: Tweaker, window: MainWindow
) -> None:
    held = label(window, "House")
    select(tweaker, held)
    write(tweaker, "Domus")
    # Another change between them makes the second rewrite one of its own.
    choose(tweaker.panel.colour, "accent")
    write(tweaker, "Sodales")
    # The app's own words, that are also those of the change underneath.
    held.setText("Domus")

    for _ in range(3):
        click(tweaker.panel.undo)

    assert held.text() == "Domus"


def test_a_colour_is_the_themes_own_after_a_change_of_theme(
    tweaker: Tweaker, window: MainWindow
) -> None:
    select(tweaker, label(window, "House"))
    choose(tweaker.panel.colour, "accent")

    tweaker.panel.theme.textActivated.emit("Tremere")

    p = window.palette_
    assert colour_of(label(window, "House"), p) == "Accent"
    assert colour_of(label(window, "Prima"), p) == "Accent"


def test_a_thing_no_longer_alike_loses_the_change(
    tweaker: Tweaker, window: MainWindow
) -> None:
    chips = [QPushButton(words, window.page()) for words in ("All", "Magi")]
    for chip, chosen in zip(chips, (True, False), strict=True):
        chip.setProperty("chosen", chosen)
        chip.show()
    first, second = chips
    select(tweaker, second)
    choose(tweaker.panel.role, "Heading")
    assert [chip.font().pointSizeF() for chip in chips] == [LABEL, HEADING]

    first.setProperty("chosen", False)
    second.setProperty("chosen", True)
    QApplication.processEvents()

    assert [chip.font().pointSizeF() for chip in chips] == [HEADING, LABEL]


def test_a_change_to_what_holds_a_thing_leaves_that_thing_alone(
    tweaker: Tweaker, window: MainWindow
) -> None:
    holder, inside = QLabel("Holder", window.page()), QLabel("Inside")
    QVBoxLayout(holder).addWidget(inside)
    holder.show()
    before = inside.font().pointSizeF()
    select(tweaker, inside)
    click(tweaker.panel.only)
    choose(tweaker.panel.role, "Page title")
    click(tweaker.panel.undo)

    click(tweaker.panel.up)
    click(tweaker.panel.only)
    choose(tweaker.panel.role, "Page title")

    assert holder.font().pointSizeF() == PAGE_TITLE
    assert inside.font().pointSizeF() == before


@pytest.mark.parametrize("only", [True, False])
def test_a_thing_taken_off_its_screen_leaves_its_change_not_applied(
    tweaker: Tweaker, window: MainWindow, only: bool
) -> None:
    held = QPushButton("Of a test", window.page())
    held.setProperty("chosen", "of a test")
    held.show()
    select(tweaker, held)
    if only:
        click(tweaker.panel.only)
    choose(tweaker.panel.colour, "accent")
    assert tweaker.changes.lost == []

    held.hide()
    QApplication.processEvents()

    panel = tweaker.panel
    assert panel.count.text() == "1 change · 1 not applied"
    assert panel.lost.text() == (
        "Not applied: Button “Of a test”, colour Label → Accent"
    )

    held.show()
    QApplication.processEvents()

    assert panel.count.text() == "1 change"
    assert panel.lost.isHidden()


def test_the_switch_aims_the_changes_already_made(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    select(tweaker, label(window, "House"))
    choose(panel.role, "Heading")

    click(panel.only)

    assert sizes(window, "House", "Prima") == [HEADING, LABEL]

    # Chosen again after another thing, it says how its changes are aimed.
    redraw(window)
    select(tweaker, label(window, "Prima"))
    assert panel.all_alike.isChecked()
    select(tweaker, label(window, "House"))
    assert panel.only.isChecked()

    click(panel.all_alike)

    assert sizes(window, "House", "Prima") == [HEADING, HEADING]
    assert panel.count.text() == "1 change"


def test_show_original_takes_the_changes_off_until_it_is_turned_off(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    assert not panel.original.isEnabled()
    select(tweaker, label(window, "House"))
    choose(panel.role, "Heading")
    write(tweaker, "Domus")

    click(panel.original)

    assert sizes(window, "House", "Prima") == [LABEL, LABEL]

    redraw(window)

    assert sizes(window, "House", "Prima") == [LABEL, LABEL]
    assert panel.original.text() == "✓ Showing original"
    assert panel.count.text() == "2 changes"
    assert (panel.role.currentData(), panel.words.text()) == ("Label", "House")
    greyed = (panel.role, panel.step, panel.colour, panel.words, panel.all_alike)
    assert not any(
        control.isEnabled()
        for control in (*greyed, panel.only, panel.undo, panel.reset)
    )

    click(panel.original)

    # Only what read "House" is rewritten; the rest alike keep their words.
    assert sizes(window, "Domus", "Prima") == [HEADING, HEADING]
    assert panel.original.text() == "Show original"
    assert panel.undo.isEnabled()


@pytest.mark.parametrize("which", ["panel", "window"])
def test_closing_with_changes_asks_first(
    tweaker: Tweaker, window: MainWindow, which: str
) -> None:
    closing: QWidget = getattr(tweaker, which)
    asked: list[list[str]] = []
    answers = [QDialog.DialogCode.Rejected, QDialog.DialogCode.Accepted]

    def answer(dialog: QDialog) -> int:
        assert isinstance(dialog, ConfirmDialog)
        buttons = [dialog.cancel.text(), dialog.save.text()]
        asked.append([dialog.windowTitle(), dialog.question, *buttons])
        return answers.pop(0)

    tweaker.ask = answer
    select(tweaker, label(window, "House"))
    choose(tweaker.panel.role, "Heading")
    choose(tweaker.panel.colour, "accent")
    house = label(window, "House")
    changed = house.styleSheet()

    closing.close()
    QApplication.processEvents()

    assert asked == [
        [
            "Close the UI Tweaker?",
            "Your 2 changes will be lost.",
            "Cancel",
            "Discard Changes",
        ]
    ]
    assert window.isVisible()
    assert tweaker.panel.isVisible()
    assert house.styleSheet() == changed
    assert tweaker.panel.count.text() == "2 changes"

    page = window.page()
    page.setParent(None)
    closing.close()
    QApplication.processEvents()

    assert house.styleSheet() == ""
    assert not window.isVisible()
    assert not tweaker.panel.isVisible()


def test_closing_without_changes_does_not_ask(
    tweaker: Tweaker, window: MainWindow
) -> None:
    asked: list[QDialog] = []
    tweaker.ask = lambda dialog: asked.append(dialog) or 0

    tweaker.panel.close()
    QApplication.processEvents()

    assert asked == []
    assert not window.isVisible()


@pytest.mark.parametrize("changed", [True, False])
def test_the_tweaker_stays_when_the_app_will_not_close(
    tweaker: Tweaker,
    window: MainWindow,
    monkeypatch: pytest.MonkeyPatch,
    changed: bool,
) -> None:
    asked: list[str] = []

    def discard(dialog: QDialog) -> int:
        # Closing again while a question waits changes nothing.
        asked.append("the tweaker")
        window.close()
        return QDialog.DialogCode.Accepted

    def refuse(what: str) -> bool:
        asked.append(what)
        tweaker.panel.close()
        return False

    tweaker.ask = discard
    monkeypatch.setattr(window, "_may_close", refuse)
    select(tweaker, label(window, "House"))
    if changed:
        choose(tweaker.panel.role, "Heading")

    window.close()
    for _ in range(3):
        QApplication.processEvents()

    assert asked == (["the tweaker", "the app"] if changed else ["the app"])
    assert (window.isVisible(), tweaker.panel.isVisible()) == (True, True)
    assert sizes(window, "House") == [HEADING if changed else LABEL]
    click(tweaker.panel.inspect)
    assert not tweaker.inspecting


def test_the_switch_still_aims_a_change_made_in_the_other_view(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    select(tweaker, label(window, "House"))
    choose(panel.role, "Heading")
    write(tweaker, "Dom")

    click(panel.player)
    write(tweaker, "Domus")

    assert panel.count.text() == "2 changes"

    click(panel.only)

    assert sizes(window, "Domus", "Prima") == [HEADING, LABEL]


def test_the_switch_still_aims_a_change_to_a_thing_since_restyled(
    tweaker: Tweaker, window: MainWindow
) -> None:
    chips = [QPushButton(words, window.page()) for words in ("All", "Magi")]
    for chip, chosen in zip(chips, (True, False), strict=True):
        chip.setProperty("chosen", chosen)
        chip.show()
    select(tweaker, chips[1])
    choose(tweaker.panel.role, "Heading")
    chips[0].setProperty("chosen", False)
    chips[1].setProperty("chosen", True)
    QApplication.processEvents()

    click(tweaker.panel.only)

    assert [chip.font().pointSizeF() for chip in chips] == [LABEL, HEADING]


@pytest.mark.parametrize(
    "reads", [("First", "Second"), ("First", "Second", "Second"), ("B", "First", "B")]
)
def test_a_change_to_one_thing_never_moves_to_its_neighbour(
    tweaker: Tweaker, window: MainWindow, reads: tuple[str, ...]
) -> None:
    holder = QWidget(window.page())
    buttons = {i: QPushButton(words, holder) for i, words in enumerate(reads)}
    first = buttons.pop(reads.index("First"))
    holder.show()
    select(tweaker, first)
    click(tweaker.panel.only)
    choose(tweaker.panel.role, "Heading")

    first.hide()
    QPushButton("Third", holder).show()
    QApplication.processEvents()

    assert {b.font().pointSizeF() for b in buttons.values()} == {LABEL}
    assert "1 not applied" in tweaker.panel.count.text()


def test_a_change_stays_on_a_thing_the_app_names_as_its_neighbour(
    tweaker: Tweaker, window: MainWindow
) -> None:
    holder = QWidget(window.page())
    first, second = (QPushButton(words, holder) for words in ("First", "Second"))
    holder.show()
    select(tweaker, first)
    click(tweaker.panel.only)
    choose(tweaker.panel.role, "Heading")

    first.setText("Second")
    tweaker.look_again()

    assert [b.font().pointSizeF() for b in (first, second)] == [HEADING, LABEL]


def test_a_change_is_not_applied_though_a_dialog_shows_one_alike(
    tweaker: Tweaker, window: MainWindow
) -> None:
    held, dialog = QPushButton("Of a test", window.page()), QDialog(window)
    dialog.setWindowTitle("Of a test")
    other = QPushButton("Another", dialog)
    other.setAutoDefault(False)
    page = QWidget(window.page())
    held.setParent(page)
    twin = QWidget(dialog)
    other.setParent(twin)
    page.show()
    held.show()
    dialog.show()
    select(tweaker, held)
    choose(tweaker.panel.role, "Heading")
    assert other.font().pointSizeF() == HEADING

    held.hide()
    QApplication.processEvents()

    assert other.font().pointSizeF() == HEADING
    assert "1 not applied" in tweaker.panel.count.text()


def test_words_can_be_written_back_over_an_earlier_rewrite(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    select(tweaker, label(window, "House"))
    write(tweaker, "Domus")
    choose(panel.colour, "accent")

    write(tweaker, "House")

    assert label(window, "House").isVisible()
    assert panel.words.text() == "House"
    assert tweaker.changes.changes[-1].describe().endswith("text “Domus” → “House”")

    write(tweaker, "Domus")

    assert panel.count.text() == "2 changes"


def test_a_buttons_own_space_stays_around_its_new_words(
    tweaker: Tweaker, window: MainWindow
) -> None:
    held = QPushButton("  Aid & help", window.page())
    held.setText("  Aid && help ")
    held.show()
    select(tweaker, held)
    assert tweaker.panel.words.text() == "Aid & help"

    write(tweaker, "Help & aid ")

    assert held.text() == "  Help && aid  "
    assert tweaker.panel.words.text() == "Help & aid "

    click(tweaker.panel.undo)

    assert tweaker.panel.words.text() == "Aid & help"


def test_undo_puts_back_the_gap_the_app_did_not_set_since(
    tweaker: Tweaker, window: MainWindow
) -> None:
    holder = QWidget(window.page())
    grid = QGridLayout(holder)
    grid.setHorizontalSpacing(4)
    grid.setVerticalSpacing(8)
    grid.addWidget(held := QLabel("Of a test"))
    holder.show()
    select(tweaker, held)
    choose(tweaker.panel.step, "L")
    assert (grid.horizontalSpacing(), grid.verticalSpacing()) == (18, 18)
    grid.setHorizontalSpacing(24)

    click(tweaker.panel.undo)

    assert (grid.horizontalSpacing(), grid.verticalSpacing()) == (24, 8)
