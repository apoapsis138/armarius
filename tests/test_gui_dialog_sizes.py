"""A question or notice window is tall enough for every line of its text:
a wrapped label doesn't make its window grow by itself, and a window that
cut off its last paragraph went unnoticed until a screen was drawn."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog

from ars_magica_manager.commands import Picked
from ars_magica_manager.form_spec import DialogField, ListEditor
from ars_magica_manager.forms.scenes import scene_fields
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import (
    ConfirmDialog,
    FieldsDialog,
    NoticeDialog,
    _ListField,  # pyright: ignore[reportPrivateUsage]
)
from ars_magica_manager.gui.style import tokens
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.models import Saga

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


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("hint", ["", "The actors usually there: characters, lords."])
def test_a_list_field_grows_its_form_as_entries_are_added(hint: str) -> None:
    """Each entry added to a form's list gets a row of its own above the
    list's buttons, and the window grows to hold it: the list's new height
    once reached the window a step late (or never, under a hint), so the
    rows ran under Add, Edit and Delete."""
    field = DialogField(
        "regulars",
        "Regulars",
        "picker",
        [],
        items=ListEditor(str, lambda _item: None, "Regulars"),
        hint=hint,
    )
    form = FieldsDialog(
        "Add a Scene", [DialogField("title", "Title", "text", ""), field], PALETTES[0]
    )
    form.show()
    QApplication.processEvents()
    names = iter(["Aurulentus", "Leandro", "Mira", "Tiberius", "Cnut", "Hild", "Odo"])
    form.run = lambda _step: (True, Picked(next(names)))  # pyright: ignore[reportAttributeAccessIssue]
    listed = form.inputs["regulars"]
    assert isinstance(listed, _ListField)
    for added in range(1, 8):
        listed.buttons["Add"].click()
        QApplication.processEvents()
        last = listed.list.visualItemRect(listed.list.item(added - 1))
        shown = min(added, field.rows)
        assert listed.list.height() >= shown * last.height(), added
        assert listed.list.geometry().bottom() < listed.buttons["Add"].geometry().top()
        assert listed.height() >= listed.minimumSizeHint().height(), added


def _adds_three(form: FieldsDialog) -> _ListField:
    """Add three entries to `form`'s Regulars, checking each lands whole."""
    names = iter(["Aurulentus", "Leandro", "Mira"])
    form.run = lambda _step: (True, Picked(next(names)))  # pyright: ignore[reportAttributeAccessIssue]
    listed = form.inputs["regulars"]
    assert isinstance(listed, _ListField)
    for added in range(1, 4):
        listed.buttons["Add"].click()
        QApplication.processEvents()
        assert listed.height() >= listed.minimumSizeHint().height(), added
        assert listed.list.geometry().bottom() < listed.buttons["Add"].geometry().top()
    return listed


@pytest.mark.usefixtures("app")
def test_a_list_field_grows_in_a_form_that_scrolls() -> None:
    """In a form taller than its window, whose fields scroll, the list still
    gets the room its rows need: the fields are laid out afresh for the
    width they are given, not as they were for another."""
    form = FieldsDialog(
        "Add a Scene", scene_fields(Saga(id="s", name="Saga"), None), PALETTES[0]
    )
    form.show()
    QApplication.processEvents()
    assert form.body.height() > form.area.viewport().height()
    _adds_three(form)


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
