"""The UI tweaker's Arrange tab, offscreen: a thing is moved, placed, laid out
in more columns or hidden, kept so through a redraw and put back exactly."""

from __future__ import annotations

import gc

import pytest
from gui_kit import app_fixture  # noqa: F401
from PySide6.QtCore import QEvent, QPoint
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QScrollBar, QWidget
from test_gui_ui_tweaker import (
    click,
    label,
    redraw,
    tweaker_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
)
from test_gui_ui_tweaker_changes import choose, select

from armarius.gui.window import MainWindow
from tools.ui_tweaker.address import words_of
from tools.ui_tweaker.outline import Outline
from tools.ui_tweaker.session import Tweaker

BACKGROUND = ("House", "Prima", "Domus Magna", "Age of Apprenticeship")


def settle() -> None:
    for _ in range(3):
        QApplication.processEvents()


def spot(window: MainWindow, words: str) -> tuple[int, int]:
    """How far down and along the window `words` are drawn."""
    at = label(window, words).mapTo(window, QPoint(0, 0))
    return at.y(), at.x()


def in_order(window: MainWindow, *words: str) -> list[str]:
    """`words` as they are read on screen: along each row, then down."""
    settle()
    return sorted(words, key=lambda each: spot(window, each))


def select_section(tweaker: Tweaker, title: str) -> QWidget:
    """Select the whole section headed `title`."""
    select(tweaker, label(tweaker.window, title))
    click(tweaker.panel.up)
    click(tweaker.panel.up)
    assert tweaker.selected is not None
    return tweaker.selected


def drawn(widget: QWidget) -> list[object]:
    """All that is in `widget`, in drawing order, and where each thing is."""
    settle()
    return [
        (type(child), words_of(child), child.geometry(), drawn(child))
        for child in widget.children()
        if isinstance(child, QWidget)
        and not isinstance(child, Outline)
        and child.isVisible()
    ]


def test_a_field_moves_whole_and_stays_moved_through_a_redraw(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    before = drawn(window.page())
    select(tweaker, label(window, "Muscaria"))

    click(panel.arrows["left"])

    assert in_order(window, *BACKGROUND)[:3] == ["Prima", "House", "Domus Magna"]
    (name_down, name_along), value = spot(window, "Prima"), spot(window, "Muscaria")
    assert (value[0] > name_down, value[1]) == (True, name_along)
    assert panel.count.text() == "1 change"

    redraw(window)
    assert in_order(window, "House", "Prima") == ["Prima", "House"]
    assert tweaker.selected is label(window, "Muscaria")

    # From where it now is, not from where the app put it.
    click(panel.arrows["down"])
    assert in_order(window, *BACKGROUND)[-1] == "Prima"

    click(panel.undo)
    click(panel.undo)
    assert drawn(window.page()) == before


def test_a_section_moves_down_the_page_and_back(
    tweaker: Tweaker, window: MainWindow
) -> None:
    before = drawn(window.page())
    select_section(tweaker, "At a Glance")
    titles = ("At a Glance", "Hermetic Background")

    click(tweaker.panel.arrows["down"])
    assert in_order(window, *titles) == list(reversed(titles))

    click(tweaker.panel.arrows["up"])
    assert in_order(window, *titles) == list(titles)
    assert tweaker.panel.count.text() == "2 changes"

    click(tweaker.panel.reset)
    assert drawn(window.page()) == before


def test_a_button_moves_along_its_row(tweaker: Tweaker, window: MainWindow) -> None:
    def left_of(words: str) -> int:
        settle()
        found = button(window, words)
        select(tweaker, found)
        return found.mapTo(window, QPoint(0, 0)).x()

    assert left_of("In Play") < left_of("Edit")

    click(tweaker.panel.arrows["left"])

    assert left_of("Edit") < left_of("In Play")


@pytest.mark.parametrize(
    ("way", "why"),
    [
        ("up", "Can't move up: it is already in the top row."),
        ("left", "Can't move left: it is already in the first column."),
    ],
)
def test_a_move_there_is_no_room_for_says_why_and_changes_nothing(
    tweaker: Tweaker, window: MainWindow, way: str, why: str
) -> None:
    panel = tweaker.panel
    before = drawn(window.page())
    select(tweaker, label(window, "House"))
    arrow = next(b for each, b in panel.arrows.items() if each == way)

    click(arrow)

    assert panel.said.text() == why
    assert arrow.isEnabled()
    assert panel.count.text() == "0 changes"
    assert drawn(window.page()) == before

    select(tweaker, label(window, "Prima"))
    assert panel.said.text() == ""


def test_sections_one_under_another_do_not_move_sideways(
    tweaker: Tweaker, window: MainWindow
) -> None:
    select_section(tweaker, "At a Glance")

    click(tweaker.panel.arrows["right"])

    said = tweaker.panel.said.text()
    assert said == "Can't move right: these are one under another."
    assert tweaker.panel.count.text() == "0 changes"


def test_columns_are_counted_and_changed_one_at_a_time(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    before = drawn(window.page())
    select(tweaker, label(window, "House"))
    assert panel.columns.text() == "3"

    click(panel.more)

    assert panel.columns.text() == "4"
    assert in_order(window, *BACKGROUND) == list(BACKGROUND)
    assert len({spot(window, name)[0] for name in BACKGROUND}) == 1

    for _ in range(4):
        click(panel.fewer)
    assert panel.columns.text() == "1"
    assert panel.said.text() == "Can't take a column away: there is only one."
    assert panel.count.text() == "4 changes"
    settle()
    assert len({spot(window, name)[1] for name in BACKGROUND}) == 1

    click(panel.reset)
    assert drawn(window.page()) == before


def test_a_tables_columns_and_a_windows_place_are_greyed(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    settle()
    assert not panel.hide_it.isEnabled()

    section = select_section(tweaker, "Personality Traits (3)")
    trait = section.findChildren(QLabel)[-1]
    select(tweaker, trait)

    assert (panel.fewer.isEnabled(), panel.more.isEnabled()) == (False, False)
    assert panel.columns.text() == ""
    assert panel.hide_it.isEnabled()

    while tweaker.selected is not window:
        click(panel.up)
    assert not any(button.isEnabled() for button in panel.arrows.values())
    assert not panel.hide_it.isEnabled()


def test_place_beside_puts_it_to_the_right_of_the_thing_clicked(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    before = drawn(window.page())
    select(tweaker, label(window, "Covenant"))

    click(panel.beside)
    assert panel.beside.text() == "✓ Placing beside"
    assert panel.said.text() == "Click the thing to place it beside."
    assert not panel.hide_it.isEnabled()
    click(label(window, "Muscaria"))

    assert in_order(window, "House", "Prima", "Covenant", "Domus Magna") == [
        "House",
        "Prima",
        "Covenant",
        "Domus Magna",
    ]
    # What it left closes up.
    assert in_order(window, "Age", "Type", "Size") == ["Age", "Type", "Size"]
    assert panel.beside.text() == "Place beside"

    redraw(window)
    gc.collect()
    assert in_order(window, "Prima", "Covenant") == ["Prima", "Covenant"]

    click(panel.undo)
    gc.collect()
    redraw(window)
    assert drawn(window.page()) == before


def test_a_section_is_placed_beside_the_section_clicked_in(
    tweaker: Tweaker, window: MainWindow
) -> None:
    before = drawn(window.page())
    select_section(tweaker, "At a Glance")

    click(tweaker.panel.beside)
    click(label(window, "House"))

    settle()
    glance = spot(window, "At a Glance")
    background = spot(window, "Hermetic Background")
    assert glance[1] > background[1]
    assert glance[0] == background[0]

    click(tweaker.panel.reset)
    assert drawn(window.page()) == before


def test_move_to_frames_the_section_pointed_at_and_puts_it_last_there(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    before = drawn(window.page())
    section = select_section(tweaker, "At a Glance")
    select(tweaker, label(window, "Prima"))

    def frames() -> list[Outline]:
        found = window.findChildren(Outline)
        return [each for each in found if each.isVisible() and each.dashed]

    click(panel.move_to)
    assert panel.move_to.text() == "✓ Moving to"
    assert panel.said.text() == "Click the card or section to move it to."
    age = label(window, "Age")
    QApplication.sendEvent(age, QEvent(QEvent.Type.Enter))
    [frame] = frames()
    assert frame.geometry().contains(
        section.rect().translated(section.mapTo(window, QPoint(0, 0)))
    )
    QApplication.sendEvent(window, QEvent(QEvent.Type.Leave))
    assert frames() == []

    click(age)

    assert frames() == []
    assert in_order(window, "Age", "Size", "Prima", "Hermetic Background") == [
        "Age",
        "Size",
        "Prima",
        "Hermetic Background",
    ]
    assert "At a Glance" in tweaker.changes.changes[0].describe()

    click(panel.undo)
    assert drawn(window.page()) == before


def test_cancel_waits_for_no_click(tweaker: Tweaker, window: MainWindow) -> None:
    panel = tweaker.panel
    select(tweaker, label(window, "Prima"))
    assert not panel.cancel.isVisibleTo(panel)

    click(panel.move_to)
    click(panel.cancel)

    assert (panel.move_to.text(), panel.said.text()) == ("Move to", "")
    click(label(window, "Age"))
    assert tweaker.selected is label(window, "Age")
    assert panel.count.text() == "0 changes"


def test_a_hidden_field_stays_selected_until_something_else_is(
    tweaker: Tweaker, window: MainWindow
) -> None:
    def shown() -> list[str]:
        settle()
        names = ("Prima", "Muscaria", "House")
        labels = window.findChildren(QLabel)
        return [w.text() for w in labels if w.isVisible() and w.text() in names]

    panel = tweaker.panel
    before = drawn(window.page())
    select(tweaker, label(window, "Prima"))

    click(panel.hide_it)

    assert shown() == ["House"]
    assert panel.hide_it.text() == "Show"
    assert not any(o.isVisible() for o in window.findChildren(Outline))

    redraw(window)
    tweaker.look_again()
    assert shown() == ["House"]
    assert panel.hide_it.text() == "Show"

    click(panel.hide_it)
    assert sorted(shown()) == ["House", "Muscaria", "Prima"]
    click(panel.undo)
    assert shown() == ["House"]

    select(tweaker, label(window, "House"))
    assert panel.hide_it.text() == "Hide"
    click(panel.undo)
    assert drawn(window.page()) == before


def test_a_hidden_thing_is_still_hidden_when_its_screen_is_opened_again(
    tweaker: Tweaker, window: MainWindow
) -> None:
    select(tweaker, label(window, "Prima"))
    click(tweaker.panel.hide_it)

    window.open_worksheet("mag1")
    settle()
    window.open_character("mag1")
    settle()

    shown = [w.text() for w in window.findChildren(QLabel) if w.isVisible()]
    assert "House" in shown
    assert not {"Prima", "Muscaria"} & set(shown)


def test_showing_a_thing_leaves_the_one_beside_it_hidden(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    house = label(window, "House")
    select(tweaker, label(window, "Prima"))
    click(panel.beside)
    click(house)
    select(tweaker, house)
    click(panel.hide_it)

    select(tweaker, label(window, "Prima"))
    click(panel.hide_it)
    click(panel.hide_it)

    assert label(window, "Prima").isVisible()
    assert not house.isVisible()


def test_a_click_just_after_a_redraw_is_for_the_thing_drawn_anew(
    tweaker: Tweaker, window: MainWindow
) -> None:
    def redrawn() -> None:
        window.redraw_in_place()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)

    panel = tweaker.panel
    select(tweaker, label(window, "House"))
    redrawn()
    click(panel.more)
    assert panel.columns.text() == "4"
    click(panel.undo)

    click(panel.beside)
    redrawn()
    click(label(window, "Age"))
    assert in_order(window, "Age", "House", "Size") == ["Age", "House", "Size"]


@pytest.mark.parametrize(
    ("onto", "words", "why"),
    [
        ("beside", "Age", "Can't place it there: that is the thing itself."),
        ("room", "Age", "Can't move it there: that is the thing itself."),
        ("room", "Leandro", "Can't move it there: that is not in a card or section."),
    ],
)
def test_a_place_it_cannot_go_is_refused_and_said(
    tweaker: Tweaker, window: MainWindow, onto: str, words: str, why: str
) -> None:
    panel = tweaker.panel
    before = drawn(window.page())
    select_section(tweaker, "At a Glance")

    click(panel.beside if onto == "beside" else panel.move_to)
    click(label(window, words))

    assert panel.said.text() == why
    assert panel.count.text() == "0 changes"
    assert drawn(window.page()) == before


def test_show_original_puts_all_back_until_it_is_turned_off(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    before = drawn(window.page())
    select(tweaker, label(window, "Prima"))
    click(panel.arrows["left"])
    click(panel.move_to)
    click(label(window, "Age"))
    select(tweaker, label(window, "Domus Magna"))
    click(panel.hide_it)
    after = drawn(window.page())

    click(panel.original)
    assert drawn(window.page()) == before
    assert not panel.hide_it.isEnabled()

    click(panel.original)
    assert drawn(window.page()) == after


def test_the_switch_leaves_a_move_for_the_one_thing_it_was_made_to(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    select(tweaker, label(window, "Prima"))
    choose(panel.colour, "accent")
    click(panel.arrows["left"])
    click(panel.only)
    click(panel.all_alike)

    look, move = tweaker.changes.changes
    assert (look.target.only, move.target.only) == (False, True)
    assert in_order(window, "House", "Prima") == ["Prima", "House"]
    # Selected again where it now is, it is still the thing they were made to.
    select(tweaker, label(window, "House"))
    select(tweaker, label(window, "Prima"))
    click(panel.only)
    assert tweaker.changes.changes[0].target.only


def test_what_the_app_adds_beside_a_moved_thing_is_kept(
    tweaker: Tweaker, window: MainWindow
) -> None:
    section = select_section(tweaker, "At a Glance")
    page = section.parentWidget()
    assert page is not None
    click(tweaker.panel.arrows["down"])
    column = page.layout()
    assert column is not None

    column.addWidget(QLabel("Added by the app"))
    settle()
    click(tweaker.panel.undo)

    titles = ("At a Glance", "Hermetic Background", "Added by the app")
    assert in_order(window, *titles) == list(titles)


def test_the_screen_comes_to_rest_with_things_moved(
    tweaker: Tweaker, window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Short enough that what is moved brings scroll bars and takes them away.
    window.resize(1000, 600)
    settle()
    select(tweaker, label(window, "Prima"))
    click(tweaker.panel.beside)
    click(label(window, "Age"))
    click(tweaker.panel.more)
    click(tweaker.panel.hide_it)
    settle()
    refreshed: list[object] = []

    with monkeypatch.context() as patched:
        patched.setattr(tweaker.changes, "refresh", refreshed.append)
        for _ in range(5):
            tweaker.look_again()
            settle()

    assert refreshed == []


def button(window: MainWindow, words: str) -> QPushButton:
    return next(
        found
        for found in window.page().findChildren(QPushButton)
        if found.isVisible() and words_of(found).strip() == words
    )


@pytest.mark.parametrize(
    ("words", "levels", "beside"),
    [
        # The page's own two parts: side by side they need a wider window.
        ("Stamina", 3, "House"),
        # Into a card, whose style takes the margins off a label.
        ("Biographical Detail", 2, "0"),
        # Next to a label it is already in one layout with.
        ("Hermetic Background", 2, "Age"),
    ],
)
def test_a_large_part_placed_elsewhere_goes_back_exactly(
    tweaker: Tweaker, window: MainWindow, words: str, levels: int, beside: str
) -> None:
    size, before = window.size(), drawn(window.page())
    select(tweaker, label(window, words))
    for _ in range(levels):
        click(tweaker.panel.up)

    click(tweaker.panel.beside)
    click(label(window, beside))
    settle()
    assert tweaker.panel.count.text() == "1 change"
    assert window.size() == size

    click(tweaker.panel.undo)
    assert drawn(window.page()) == before


def test_a_field_placed_in_a_row_that_wraps_goes_back(
    tweaker: Tweaker, window: MainWindow
) -> None:
    before = drawn(window.page())
    select(tweaker, label(window, "Prima"))

    click(tweaker.panel.beside)
    click(button(window, "Edit"))
    settle()
    assert spot(window, "Prima")[0] < spot(window, "At a Glance")[0]

    click(tweaker.panel.undo)
    assert drawn(window.page()) == before


def test_what_would_be_lost_with_the_page_or_is_qts_own_is_refused(
    tweaker: Tweaker, window: MainWindow
) -> None:
    panel = tweaker.panel
    select(tweaker, label(window, "›"))
    click(panel.move_to)
    click(label(window, "Age"))
    said = panel.said.text()
    assert said == "Can't move it there: only a part of the page can go there."

    window.resize(1000, 600)
    settle()
    select(tweaker, label(window, "Prima"))
    click(panel.beside)
    click(next(b for b in window.page().findChildren(QScrollBar) if b.isVisible()))
    assert panel.count.text() == "0 changes"


def test_closing_leaves_the_page_as_the_app_built_it(
    tweaker: Tweaker, window: MainWindow
) -> None:
    page = window.page()
    before = drawn(page)
    select(tweaker, label(window, "Prima"))
    click(tweaker.panel.beside)
    click(label(window, "Age"))
    select(tweaker, label(window, "House"))
    click(tweaker.panel.hide_it)

    tweaker.close()
    window.show()

    assert drawn(page) == before
