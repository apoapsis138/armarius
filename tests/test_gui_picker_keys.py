"""The desktop picker's keys, size and rows (ChooseDialog): it opens with
focus in the search box, Up, Down, PgUp and PgDn move the list while
typing, a clear button empties the search, F3 shows everything, a row too
long for the list ends in "…" with the whole text in a tooltip and no
sideways scroll bar, and every picker is the same size."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QListWidgetItem, QToolButton

from ars_magica_manager import commands
from ars_magica_manager.commands import Choice
from ars_magica_manager.forms import cast_spell
from ars_magica_manager.forms import spell as spell_forms
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.choices import PickerButton
from ars_magica_manager.gui.forms import ChooseDialog, FieldsDialog, step_dialog
from ars_magica_manager.gui.style.tokens import XS, M
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.models import Character, Saga


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _add_a_spell(books_in_play: list[str] | None = None) -> ChooseDialog:
    """Add a spell; with `books_in_play` the others are out of play."""
    magus = Character(id="m", name="Magus", type="magus")
    saga = Saga(id="s", name="Saga", characters=[magus], books_in_play=books_in_play)
    step = spell_forms.known_spell_ops(saga, magus).add
    assert step is not None
    choose = step()
    assert isinstance(choose, commands.Choose)
    dialog = step_dialog(choose, SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    return dialog


def _opened(dialog: ChooseDialog) -> ChooseDialog:
    dialog.show()
    QApplication.processEvents()
    return dialog


@pytest.mark.usefixtures("app")
def test_cast_target_opens_a_picker_and_search_selects_the_character() -> None:
    caster = Character(id="caster", name="Caster", type="magus")
    target = Character(id="wulf", name="Wulf of the Wood", type="grog")
    saga = Saga(
        id="s",
        name="Saga",
        characters=[
            caster,
            target,
            *(Character(f"grog-{i}", f"Grog {i}", "grog") for i in range(16)),
        ],
    )

    def search(dialog: QDialog) -> int:
        assert isinstance(dialog, ChooseDialog)
        _opened(dialog)
        assert dialog.focusWidget() is dialog.search
        QTest.keyClicks(dialog.search, "wulf")
        assert dialog.shown() == [target.name]
        QTest.keyClick(dialog.search, Qt.Key.Key_Return)
        return dialog.result()

    form = step_dialog(cast_spell.cast_form(saga, caster), SCRIPTORUM, None, ask=search)
    assert isinstance(form, FieldsDialog)
    button = form.inputs["target"].findChild(PickerButton)
    assert button is not None
    assert button.text() == "No one"
    button.click()
    assert button.text() == target.name
    form.try_save()
    assert form.values["target"] == target.id


@pytest.mark.usefixtures("app")
def test_the_picker_opens_with_focus_in_the_search_box() -> None:
    dialog = _opened(_add_a_spell())

    assert dialog.focusWidget() is dialog.search


@pytest.mark.usefixtures("app")
def test_down_and_up_in_the_search_box_move_the_chosen_row() -> None:
    dialog = _opened(_add_a_spell())
    first = dialog.list.currentRow()

    QTest.keyClick(dialog.search, Qt.Key.Key_Down)
    QTest.keyClick(dialog.search, Qt.Key.Key_Down)
    moved = dialog.list.currentRow()
    QTest.keyClick(dialog.search, Qt.Key.Key_Up)

    assert moved > first
    assert first < dialog.list.currentRow() < moved
    assert dialog.focusWidget() is dialog.search


@pytest.mark.usefixtures("app")
def test_shift_down_stays_with_the_search_box() -> None:
    dialog = _opened(_add_a_spell())
    first = dialog.list.currentRow()

    QTest.keyClick(dialog.search, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)

    assert dialog.list.currentRow() == first


@pytest.mark.usefixtures("app")
def test_the_clear_button_empties_the_search() -> None:
    dialog = _opened(_add_a_spell())
    everything = len(dialog.shown())
    dialog.search.setText("Lance")
    assert len(dialog.shown()) < everything
    [clear] = dialog.search.findChildren(QToolButton)

    clear.click()

    assert dialog.search.text() == ""
    assert len(dialog.shown()) == everything


@pytest.mark.usefixtures("app")
def test_f3_shows_everything_and_f3_again_hides_it() -> None:
    dialog = _opened(_add_a_spell(books_in_play=[]))
    in_play = len(dialog.shown())

    QTest.keyClick(dialog.search, Qt.Key.Key_F3)
    listed = len(dialog.shown())
    QTest.keyClick(dialog.search, Qt.Key.Key_F3)

    assert listed > in_play
    assert len(dialog.shown()) == in_play


LONG = "Tale of " + " and ".join(["the Wandering Quaesitor"] * 6)


def _row(dialog: ChooseDialog, label: str) -> QListWidgetItem:
    [item] = dialog.list.findItems(label, Qt.MatchFlag.MatchExactly)
    return item


@pytest.mark.usefixtures("app")
def test_a_long_row_ends_in_an_ellipsis_with_a_tooltip_and_no_sideways_scroll() -> None:
    dialog = _opened(
        ChooseDialog("Choose a tale", [Choice(LONG, 1), Choice("Short", 2)], SCRIPTORUM)
    )

    assert _row(dialog, LONG).toolTip() == LONG
    assert _row(dialog, "Short").toolTip() == ""
    assert not dialog.list.horizontalScrollBar().isVisible()


@pytest.mark.usefixtures("app")
def test_a_row_only_a_little_narrower_than_the_list_still_has_its_tooltip() -> None:
    """A row's padding and the style's text margin take room too, so a
    label a few pixels narrower than the list is drawn ending in "…"."""
    dialog = _opened(ChooseDialog("Choose a tale", [Choice("x", 1)], SCRIPTORUM))
    metrics = QFontMetrics(dialog.list.font())
    near = "Tale"
    while metrics.horizontalAdvance(near + "x") < dialog.list.viewport().width() - 8:
        near += "x"
    dialog = _opened(ChooseDialog("Choose a tale", [Choice(near, 1)], SCRIPTORUM))

    assert _row(dialog, near).toolTip() == near


#: How far apart (summed over red, green and blue) a pixel must be from
#: the row's background to count as the text's ink, not antialiased paper.
INK = 60


def _ink_right(dialog: ChooseDialog, item: QListWidgetItem) -> int:
    """The x of the rightmost pixel the row's text draws, in the list's
    viewport: the first column from the right unlike the row's background."""
    picture = dialog.list.viewport().grab().toImage()
    ratio = picture.devicePixelRatio()
    rect = dialog.list.visualItemRect(item)
    ys = [int(y * ratio) for y in range(rect.top() + 2, rect.bottom() - 1)]
    # A long row's rect runs on past the viewport, which clips it.
    right = int(min(rect.right(), dialog.list.viewport().width()) * ratio) - 1
    ground = picture.pixelColor(right, ys[len(ys) // 2])

    def unlike(x: int, y: int) -> bool:
        c = picture.pixelColor(x, y)
        return (
            abs(c.red() - ground.red())
            + abs(c.green() - ground.green())
            + abs(c.blue() - ground.blue())
            > INK
        )

    for x in range(right, 0, -1):
        if any(unlike(x, y) for y in ys):
            return int(x / ratio)
    raise AssertionError("the row drew no text")


@pytest.mark.usefixtures("app")
def test_a_rows_text_ends_a_gutter_short_of_the_scroll_bar() -> None:
    tales = [Choice(f"Tale {n}", n) for n in range(40)]
    dialog = _opened(
        ChooseDialog("Choose a tale", [*tales, Choice(LONG, 99)], SCRIPTORUM)
    )
    dialog.list.scrollToBottom()
    QApplication.processEvents()
    assert dialog.list.verticalScrollBar().isVisible()

    gap = dialog.list.viewport().width() - _ink_right(dialog, _row(dialog, LONG))

    assert gap >= M


def _short_of_the_list(less: int, step: commands.Choose | None = None) -> str:
    """A label `less` pixels narrower than the list's viewport (give or
    take a narrow letter), measured in a picker like the one a test opens."""
    measure = ChooseDialog("Choose a tale", [Choice("x", 1)], SCRIPTORUM, step=step)
    _opened(measure)
    width = measure.list.viewport().width() - less
    metrics = QFontMetrics(measure.list.font())
    measure.close()
    label = "Tale"
    while metrics.horizontalAdvance(label) < width:
        label += "i"
    return label


@pytest.mark.usefixtures("app")
def test_a_row_reaching_into_the_gutter_has_its_tooltip() -> None:
    """The gutter takes room too: a label that would end inside it is
    drawn ending in "…", so it gets its whole text as a tooltip."""
    near = _short_of_the_list(M + 10)
    dialog = _opened(ChooseDialog("Choose a tale", [Choice(near, 1)], SCRIPTORUM))

    assert _row(dialog, near).toolTip() == near


def _batch_step(label: str) -> commands.Choose:
    """A picker with tick boxes, offering one row."""
    return commands.Choose(
        "Choose tales",
        lambda: [Choice(label, 1)],
        lambda value: value,
        kind=commands.PickerKind.RECORD,
        batch=commands.BatchPick(
            lambda value, _picked: commands.Picked(value),
            lambda _picked: "",
            lambda _value: False,
        ),
    )


@pytest.mark.usefixtures("app")
def test_a_ticked_row_crowded_by_its_tick_box_has_its_tooltip() -> None:
    """The tick box before each row's text takes room too."""
    near = _short_of_the_list(M + 2 * XS + 14, _batch_step("x"))
    step = _batch_step(near)
    dialog = _opened(
        ChooseDialog("Choose tales", step.choices(), SCRIPTORUM, step=step)
    )

    assert _row(dialog, near).toolTip() == near


@pytest.mark.usefixtures("app")
def test_the_preview_text_starts_a_gutter_past_the_list() -> None:
    dialog = _picker_without_details(commands.PickerKind.CATALOG)
    list_right = dialog.list.mapTo(dialog, QPoint(dialog.list.width(), 0)).x()

    text_left = dialog.details.mapTo(dialog, QPoint(0, 0)).x()

    assert text_left - list_right >= M


@pytest.mark.usefixtures("app")
def test_every_picker_is_720_by_620_with_or_without_details() -> None:
    with_details = _opened(_add_a_spell())
    without = _opened(ChooseDialog("Choose a tale", [Choice("Short", 2)], SCRIPTORUM))

    assert (with_details.width(), with_details.height()) == (720, 620)
    assert (without.width(), without.height()) == (720, 620)


def _picker_without_details(kind: commands.PickerKind) -> ChooseDialog:
    step = commands.Choose(
        "Choose a tale",
        lambda: [Choice("Short", 2)],
        lambda value: value,
        kind=kind,
        catalog="spells" if kind is commands.PickerKind.CATALOG else "",
    )
    return _opened(ChooseDialog("Choose a tale", step.choices(), SCRIPTORUM, step=step))


@pytest.mark.usefixtures("app")
def test_a_catalog_picker_always_has_its_details_pane() -> None:
    catalog = _picker_without_details(commands.PickerKind.CATALOG)
    record = _picker_without_details(commands.PickerKind.RECORD)

    assert catalog.details.isVisibleTo(catalog)
    assert not record.details.isVisibleTo(record)


@pytest.mark.usefixtures("app")
def test_nothing_matching_in_a_picker_with_nothing_to_clear_says_only_so() -> None:
    everything = _opened(_add_a_spell(books_in_play=[]))
    alone = _opened(ChooseDialog("Choose a tale", [Choice("Short", 2)], SCRIPTORUM))
    for dialog in (everything, alone):
        QTest.keyClicks(dialog.search, "zzqx")

    # Every filter on Any: nothing to clear, only Show everything to tick.
    assert everything.empty.text() == "Nothing matches: tick Show everything."
    everything.bar.choose(everything.bar.wanted() | {"Form": "Ignem"})
    assert everything.empty.text() == (
        "Nothing matches: clear the filters or tick Show everything."
    )
    # No filters and no Show everything: nothing to clear or tick.
    assert alone.empty.text() == "Nothing matches."


@pytest.mark.usefixtures("app")
def test_an_empty_list_that_show_everything_would_fill_says_to_tick_it() -> None:
    step = commands.Choose(
        "Choose a tale",
        list,
        lambda value: value,
        others=lambda: [commands.not_offered(Choice("Short", 2), "book not in play")],
        kind=commands.PickerKind.RECORD,
    )
    dialog = _opened(
        ChooseDialog("Choose a tale", [], SCRIPTORUM, others=step.others, step=step)
    )
    bare = _opened(ChooseDialog("Choose a tale", [], SCRIPTORUM))

    assert dialog.empty.text() == "Nothing matches: tick Show everything."
    assert bare.empty.text() == "Nothing matches."


@pytest.mark.usefixtures("app")
def test_nothing_matching_with_everything_shown_only_says_clear_the_filters() -> None:
    dialog = _opened(_add_a_spell(books_in_play=[]))
    dialog.everything.setChecked(True)
    QTest.keyClicks(dialog.search, "zzqx")
    assert dialog.empty.text() == "Nothing matches."
    dialog.bar.choose(dialog.bar.wanted() | {"Form": "Ignem"})

    assert dialog.empty.text() == "Nothing matches: clear the filters."


@pytest.mark.usefixtures("app")
def test_the_search_prompt_names_the_things_searched() -> None:
    named = _add_a_spell()
    unnamed = ChooseDialog("Choose a tale", [Choice("Short", 2)], SCRIPTORUM)

    assert (
        named.search.placeholderText() == "Search spells by name or Arts (e.g. CrIg)…"
    )
    assert unnamed.search.placeholderText() == "Search…"
