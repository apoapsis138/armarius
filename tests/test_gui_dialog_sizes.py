"""A question or notice window is tall enough for every line of its text:
a wrapped label doesn't make its window grow by itself, and a window that
cut off its last paragraph went unnoticed until a screen was drawn."""

from __future__ import annotations

import itertools
import os
from collections.abc import Iterator
from typing import Any

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, list_add
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QApplication, QDialog, QListWidget

from ars_magica_manager.commands import Choice, Choose, Picked, PickerKind
from ars_magica_manager.form_spec import DialogField, ListEditor
from ars_magica_manager.forms.scenes import scene_fields
from ars_magica_manager.gui import forms, pictures
from ars_magica_manager.gui.forms import ConfirmDialog, FieldsDialog, NoticeDialog
from ars_magica_manager.gui.style import tokens, window_frame
from ars_magica_manager.gui.style.tokens import VALUE, Role
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.widgets import serif
from ars_magica_manager.models import Character, Saga
from ars_magica_manager.style.palettes import Palette

LONG = (
    "Delete the covenant Fengheld?\n\n"
    "Its laboratories and the characters who live there are kept, with no "
    "covenant. Its books, vis and wealth go with it, and its Diary too.\n\n"
    "This cannot be undone, and the players' copies change at once."
)


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application  # pyright: ignore[reportReturnType]


def _fits(dialog: QDialog) -> None:
    dialog.show()
    QApplication.processEvents()
    layout = dialog.layout()
    assert layout is not None
    needed = layout.totalHeightForWidth(dialog.width())
    assert dialog.height() >= needed, (
        f"{type(dialog).__name__} is {dialog.height()} tall; its text needs {needed}"
    )


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("kind", ["confirm", "notice"])
def test_a_long_question_or_notice_fits_its_window(kind: str) -> None:
    p = PALETTES[0]
    dialog = (
        ConfirmDialog(LONG, p, yes_label="Delete")
        if kind == "confirm"
        else NoticeDialog("Deleted", LONG, p)
    )
    _fits(dialog)


@pytest.mark.usefixtures("app")
def test_dialogs_open_at_the_scales_widths() -> None:
    p = PALETTES[0]
    short = FieldsDialog("Add a Clause", [DialogField("name", "Name", "text", "")], p)
    question = ConfirmDialog("Delete the clause?", p, yes_label="Delete")
    notice = NoticeDialog("Deleted", "The clause is gone.", p)
    for dialog in (short, question, notice):
        dialog.show()
    QApplication.processEvents()
    assert [short.width(), question.width(), notice.width()] == [
        tokens.WIDE,
        tokens.NARROW,
        tokens.NARROW,
    ]


@pytest.mark.usefixtures("app")
def test_a_long_heading_keeps_its_dialogs_width() -> None:
    p = PALETTES[0]
    form = FieldsDialog(
        "Add a Laboratory Personality Trait",
        [DialogField("name", "Name", "text", "")],
        p,
    )
    notice = NoticeDialog("The Laboratories Were Moved", "Both are at the tower.", p)
    for dialog in (form, notice):
        dialog.show()
    QApplication.processEvents()
    assert [form.width(), notice.width()] == [tokens.WIDE, tokens.NARROW]


NAMES = ["Aurulentus", "Leandro", "Mira", "Tiberius", "Cnut", "Hild", "Odo"]


def _adds(form: FieldsDialog, names: list[str]) -> Iterator[Any]:
    """Add `names` to the form's Regulars one at a time, as the user does,
    checking each lands on a row of its own above the list's buttons;
    yields the list after each."""
    answering(form, *names)
    listed: Any = form.inputs["regulars"]
    for added, _name in enumerate(names, 1):
        list_add(form, "regulars")
        QApplication.processEvents()
        assert listed.height() >= listed.minimumSizeHint().height(), added
        assert (
            listed.list.geometry().bottom() < listed.buttons["Add"].geometry().top()
        ), added
        yield listed


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("hint", ["", "The actors usually there: characters, lords."])
def test_a_list_field_grows_its_form_as_entries_are_added(hint: str) -> None:
    """Each entry added to a form's list gets a row of its own, and the
    window grows to hold it: the list never scrolls by itself. (The first
    takes the row "(none)" held, so the heights are compared from it
    on.)"""
    field = DialogField(
        "regulars",
        "Regulars",
        "picker",
        [],
        items=ListEditor(
            str,
            lambda _item: Choose(
                "Choose a Name",
                lambda: [Choice(name, name) for name in NAMES],
                Picked,
                kind=PickerKind.RECORD,
            ),
            "Regulars",
        ),
        hint=hint,
    )
    form = FieldsDialog(
        "Add a Scene", [DialogField("title", "Title", "text", ""), field], PALETTES[0]
    )
    form.show()
    QApplication.processEvents()
    heights: list[int] = []
    for added, listed in enumerate(_adds(form, NAMES), 1):
        _shows_every_row(listed.list)
        heights.append(form.height())
    grew = [after > before for before, after in itertools.pairwise(heights)]
    assert grew == [True] * (len(NAMES) - 1)


def _shows_every_row(view: QListWidget) -> None:
    """The list is tall and wide enough for all its rows, with no scroll
    bar of its own."""
    assert view.horizontalScrollBar().maximum() == 0
    assert view.verticalScrollBar().maximum() == 0
    last = view.visualItemRect(view.item(view.count() - 1))
    assert last.bottom() <= view.viewport().height()


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("titled", [False, True])
def test_a_list_row_too_long_for_its_list_wraps(titled: bool) -> None:
    lead = "Sacrifice: " if titled else ""
    long = lead + "The Initiate sacrifices a greater enchanted item " * 4
    field = DialogField(
        "parts",
        "Script components",
        "picker",
        [lead + "Short", long],
        items=ListEditor(str, lambda _item: None, "Components"),
    )
    form = FieldsDialog("Plan Season", [field], PALETTES[0])
    form.show()
    QApplication.processEvents()
    listed: Any = form.inputs["parts"]
    short, wrapped = (
        listed.list.visualItemRect(listed.list.item(row)) for row in (0, 1)
    )
    assert wrapped.height() > short.height()
    assert wrapped.right() <= listed.list.viewport().width()
    _shows_every_row(listed.list)


def _long_list(rows: list[str]) -> DialogField:
    return DialogField(
        "parts",
        "Parts",
        "picker",
        rows,
        items=ListEditor(str, lambda _item: None, "Parts"),
    )


def _settled() -> None:
    for _turn in range(5):
        QApplication.processEvents()


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("width", [640, 920])
def test_resizing_a_form_with_wrapped_rows_settles(
    width: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A list that rewraps leaves the window's size alone. Growing the
    window from the list's own resize once ran against the screen's edge
    until the stack overflowed."""
    monkeypatch.setattr(
        forms,
        "keep_on_screen",
        lambda window: window.resize(min(window.width(), 720), 720),
    )
    form = FieldsDialog("Plan", [_long_list(["word " * 40] * 8)], PALETTES[0])
    form.show()
    _settled()
    form.resize(width, 720)
    _settled()
    assert (form.width(), form.height()) == (width, 720)
    _shows_every_row(form.inputs["parts"].list)  # type: ignore[union-attr]


@pytest.mark.usefixtures("app")
def test_a_wider_field_shown_still_widens_a_form_with_a_wrapped_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The test screen is narrower than the widened form.
    monkeypatch.setattr(forms, "keep_on_screen", lambda _window: None)
    form = FieldsDialog(
        "Plan",
        [
            DialogField("on", "On", "check", False),
            DialogField(
                "wide",
                "A very long label " * 7,
                "text",
                "",
                show_if=lambda values: bool(values.get("on")),
            ),
            _long_list(["word " * 40] * 3),
        ],
        PALETTES[0],
    )
    form.show()
    _settled()
    before = form.width()
    form.set_value("on", True)
    _settled()
    assert form.width() > before


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    "rows",
    [["Short: text", "A very long title " * 8 + ": text"], ["x" * 300]],
)
def test_a_row_that_cannot_keep_its_columns_or_words_still_wraps(
    rows: list[str],
) -> None:
    """A title wider than half the list drops the two columns, and a word
    wider than the list breaks, so nothing is drawn out of sight."""
    form = FieldsDialog("Plan", [_long_list(rows)], PALETTES[0])
    form.show()
    _settled()
    listed: Any = form.inputs["parts"]
    width = listed.list.viewport().width()
    assert listed.rows.column_for(width) == 0
    last = listed.list.visualItemRect(listed.list.item(len(rows) - 1))
    assert last.height() >= 2 * QFontMetrics(serif(VALUE)).height()
    _shows_every_row(listed.list)


@pytest.mark.usefixtures("app")
def test_a_list_field_grows_in_a_form_that_scrolls() -> None:
    """In a form taller than its window, whose fields scroll (the Scene
    form), the list still gets the room its rows need."""
    saga = Saga(id="s", name="Saga")
    saga.characters = [
        Character(id=name.lower(), name=name, type="magus") for name in NAMES[:3]
    ]
    form = FieldsDialog("Add a Scene", scene_fields(saga, None), PALETTES[0])
    form.resize(form.width(), 480)
    form.show()
    QApplication.processEvents()
    assert form.body.height() > form.area.viewport().height()
    for _listed in _adds(form, NAMES[:3]):
        pass


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    ("title", "words"),
    [
        ("Hide the Secret Again", "Murion's raven is the storyguide's again."),
        ("Cross the Threshold into the Regio", "You cross into the second level."),
    ],
)
def test_a_wrapped_notice_title_gets_the_height_of_its_lines(
    monkeypatch: pytest.MonkeyPatch, title: str, words: str
) -> None:
    """A notice title that wraps is as tall as its lines, and its window
    holds them: at 150% Windows scaling (the title set half as large again,
    the room the same) it wrapped but kept a one-line height, cutting a
    line off."""
    as_set = window_frame.title_font

    def scaled(size: float | Role, p: Palette) -> QFont:
        font = as_set(size, p)
        font.setPointSizeF(font.pointSizeF() * 1.5)
        return font

    monkeypatch.setattr(window_frame, "title_font", scaled)
    notice = NoticeDialog(title, words, PALETTES[0])
    short = NoticeDialog("Give", words, PALETTES[0])
    _fits(notice)
    _fits(short)
    heading = notice.heading
    assert heading.wordWrap()
    assert heading.height() >= heading.heightForWidth(heading.width())
    # The window grows by the title's extra lines and nothing else: the
    # gap under the words stays as a one-line title's notice has it.
    grew = heading.height() - short.heading.height()
    assert notice.height() - short.height() == grew


@pytest.mark.usefixtures("app")
def test_a_heading_word_wider_than_the_room_keeps_its_dialog_narrow() -> None:
    """A word wider than a notice's room (as another system's fonts can set
    one) steps the heading down rather than widening the window, and the
    word still fits whole."""
    notice = NoticeDialog(
        "Pneumonoultramicroscopicsilicovolcanoconiosis", "It is long.", PALETTES[0]
    )
    notice.show()
    QApplication.processEvents()
    margins = notice.column.contentsMargins()
    room = tokens.NARROW - margins.left() - margins.right()
    assert notice.width() == tokens.NARROW
    assert notice.heading.minimumSizeHint().width() <= room
