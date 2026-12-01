"""A question or notice window is tall enough for every line of its text:
a wrapped label doesn't make its window grow by itself, and a window that
cut off its last paragraph went unnoticed until a screen was drawn."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog

from ars_magica_manager.form_spec import DialogField
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import ConfirmDialog, FieldsDialog, NoticeDialog
from ars_magica_manager.gui.style import tokens
from ars_magica_manager.gui.themes import PALETTES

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
