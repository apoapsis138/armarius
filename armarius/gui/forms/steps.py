"""Running a step: the dialog each kind of step is asked in, its answer, and
a chain of steps run one after another.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import QDialog, QFileDialog, QHBoxLayout, QPushButton, QWidget

from ... import form_spec
from ...commands import (
    CANCELLED,
    Cancelled,
    Choose,
    ChooseFile,
    Confirm,
    Empty,
    Finished,
    Form,
    Other,
    PickerKind,
    Question,
    Read,
    drive,
)
from ...filter_state import PickerMemory
from ...form_spec import DialogField
from ...forms import printing
from ...handout_layout import FOLLOW, Reading
from ...markup import escape
from ...shows import GONE_NOTE
from ..handout_copy import copy_window
from ..handout_page import HandoutWindow
from ..handout_print import print_handout
from ..markup_html import plain
from ..themes import Palette
from .cards_dialog import CardsDialog
from .choose_dialog import ChooseDialog
from .fields_dialog import FieldsDialog
from .menu_drop import MenuDrop, anchor_button
from .window import Ask, ConfirmDialog, NoticeDialog

Step = Question


def step_dialog(
    step: Step,
    p: Palette,
    parent: QWidget | None,
    *,
    ask: Ask | None = None,
    memory: PickerMemory | None = None,
) -> QDialog | None:
    """The dialog that asks `step` (None: a list with nothing in it); a
    picker remembers its filters in `memory` (the main window's), and a
    form hands it on to the pickers its fields open."""
    if isinstance(step, ChooseFile):
        return file_dialog(step, parent)
    if isinstance(step, Read):
        return read_dialog(step, p, parent, ask)
    if isinstance(step, Form) and step.cards is not None:
        return CardsDialog(
            step.title,
            step.dialog_fields(),
            step.cards(),
            step.cards_lead,
            p,
            parent,
            save_label=step.save_label,
            cancel_label=step.cancel_label,
            ask=ask,
        )
    if isinstance(step, Form):
        dialog = FieldsDialog(
            step.title,
            # Led by its Advanced toggle, kept by its own id or help topic,
            # if it has Advanced rows.
            form_spec.with_advanced(
                step.dialog_fields(), step.advanced_id or step.help_id or step.title
            ),
            p,
            parent,
            validate=step.validate,
            live=step.live,
            save_label=step.save_label,
            ask=ask,
            picture=step.picture,
            inspector=step.inspector,
            cancel_label=step.cancel_label,
            preview=step.preview,
        )
        if step.alternative:
            dialog.offer_alternative(step.alternative)
        if step.cancel_by_default:
            dialog.cancel_first()
        dialog.memory = memory
        dialog.follow_title(step.live_title)
        if step.hold_save:
            dialog.hold_save()
        return dialog
    if isinstance(step, Choose):
        choices = step.choices()
        if not choices and step.others is None:
            return None
        if step.kind is PickerKind.MENU:
            return MenuDrop(
                step.title, choices, anchor_button(parent, step.anchor), parent
            )
        return ChooseDialog(
            step.title,
            choices,
            p,
            parent,
            empty=step.empty,
            others=step.others,
            step=step,
            memory=memory,
            ask=ask,
        )
    return ConfirmDialog(
        step.question,
        p,
        parent,
        yes_label=step.yes_label,
        title=step.title,
        other_labels=step.labels[1:],
        default_index=step.default_index,
    )


def read_dialog(
    step: Read, p: Palette, parent: QWidget | None, ask: Ask | None = None
) -> QDialog:
    """The window that shows `step`: a Reading on its Stationery, or its
    words under its title, with Save as PDF beside Close when it prints."""
    if isinstance(step.page, Reading):
        window: HandoutWindow | FieldsDialog = copy_window(
            step.page, p, parent, follows=True
        )
    else:
        window = FieldsDialog(
            step.title,
            [DialogField("_shown", "", "info", step.page)],
            p,
            parent,
            save_label="Close",
            ask=ask,
        )
    if step.printed is not None:
        offer_pdf(window, window.buttons_row, step.printed, p, ask)
    return window


def reply(step: Step, dialog: QDialog) -> Any:
    """What an (accepted) dialog holds, as commands.steps wants the answer:
    the form's values, a page's (none, or the record a link followed),
    the chosen value, the file's path, or True (an Other for one of a
    question's other answers)."""
    if isinstance(step, Read):
        if isinstance(dialog, HandoutWindow) and dialog.followed is not None:
            return {FOLLOW: dialog.followed}
        return {}
    if isinstance(step, Form):
        assert isinstance(dialog, FieldsDialog | CardsDialog)
        return dialog.values
    if isinstance(step, Choose):
        assert isinstance(dialog, ChooseDialog | MenuDrop)
        return dialog.chosen
    if isinstance(step, ChooseFile):
        assert isinstance(dialog, QFileDialog)
        return Path(dialog.selectedFiles()[0])
    if isinstance(dialog, ConfirmDialog) and dialog.chosen_other is not None:
        return Other(dialog.chosen_other)
    return True


def answer(step: Step, dialog: QDialog) -> object:
    """Run `step`'s apply with what its (accepted) dialog holds: the next
    step, or what the steps end with."""
    given = reply(step, dialog)
    if isinstance(step, Confirm):
        if isinstance(given, Other):
            return step.others[given.index].apply()
        return step.apply()
    return step.apply(given)


def ask_question(
    question: Question,
    p: Palette,
    parent: QWidget | None,
    ask: Ask,
    *,
    memory: PickerMemory | None = None,
) -> object:
    """Show one step as a window: the answer commands.steps wants, or
    CANCELLED when the user backs out. A picker remembers its filters in
    `memory` (step_dialog)."""
    dialog = step_dialog(question, p, parent, ask=ask, memory=memory)
    assert dialog is not None  # commands.steps ends an empty Choose itself
    if ask(dialog) != QDialog.DialogCode.Accepted:
        return CANCELLED
    return reply(question, dialog)


def file_dialog(step: ChooseFile, parent: QWidget | None) -> QFileDialog:
    """The system's Open window for a ChooseFile (its Save window for one
    that saves): files of its kind, in the folder it starts on."""
    kind = step.suffix.removeprefix(".").upper()
    patterns = " ".join(f"*{suffix}" for suffix in step.suffixes)
    dialog = QFileDialog(
        parent, plain(step.title), str(step.start), f"{kind} files ({patterns})"
    )
    if step.save:
        dialog.setFileMode(QFileDialog.FileMode.AnyFile)
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix(step.suffix.removeprefix("."))
        if step.start.suffix:
            dialog.selectFile(step.start.name)
    else:
        dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptOpen)
    return dialog


class _Withdrawn(Exception):
    """The Show being saved was withdrawn while its paper or file was
    asked: nothing is written."""


#: A window whose Save as PDF is asking (offer_pdf), and one closed
#: meanwhile, to be deleted once its questions are done.
_ASKING = "pdf-asking"


_DELETE_WHEN_DONE = "delete-when-done"


def delete_once_closed(window: QDialog) -> None:
    """Have Qt delete `window` once it closes, so its parent keeps none.
    One closed while its Save as PDF asks (offer_pdf; a Show withdrawn
    meanwhile) waits until the questions are done: they run their own
    event loop under it, and deleted in it they would go with it."""

    def closed() -> None:
        if window.property(_ASKING):
            window.setProperty(_DELETE_WHEN_DONE, True)
        else:
            window.deleteLater()

    window.finished.connect(lambda _result: closed())


def offer_pdf(
    dialog: QDialog,
    row: QHBoxLayout,
    printed: Callable[[], Any],
    p: Palette,
    ask: Ask | None = None,
    *,
    still: Callable[[], bool] = lambda: True,
) -> QPushButton:
    """A Save as PDF button at the front of `row`, under a Handout's copy:
    it saves the pages `printed` builds (print_handouts.document) after
    asking the paper and where (printing.handout_pdf_form), then says
    where they went; nothing, once `still` says the copy isn't held (its
    Show withdrawn meanwhile)."""
    asks: Ask = ask or (lambda shown: shown.exec())
    button = QPushButton("Save as PDF...")
    button.setObjectName("save-pdf")
    button.setToolTip("Save it as a PDF, to print or keep.")

    def draw(doc: Any, options: Any, path: Path) -> int:
        if not still():
            raise _Withdrawn
        return print_handout(doc, path, options)

    def save() -> None:
        doc = printed()
        steps = printing.handout_pdf_form(
            doc.title, lambda options, path: draw(doc, options, path)
        )
        dialog.setProperty(_ASKING, True)
        try:
            try:
                done, end = run_steps(steps, p, dialog, asks)
            except _Withdrawn:
                done, end = True, [GONE_NOTE]
            if done and isinstance(end, list) and end:
                words = escape("\n".join(str(line) for line in end))
                asks(NoticeDialog("Save as PDF", words, p, dialog))
        finally:
            dialog.setProperty(_ASKING, False)
            if dialog.property(_DELETE_WHEN_DONE):
                dialog.deleteLater()

    button.clicked.connect(lambda _checked=False: save())
    row.insertWidget(0, button)
    return button


def run_steps(
    step: object,
    p: Palette,
    parent: QWidget | None,
    ask: Ask,
    *,
    memory: PickerMemory | None = None,
) -> tuple[bool, object]:
    """Run `step` and the steps it leads to, each as a window; whether
    every one was answered, and what the last led to (a Picked value, a
    Refuse...). Its pickers remember their filters in `memory`."""
    outcome = drive(
        step, lambda question: ask_question(question, p, parent, ask, memory=memory)
    )
    if isinstance(outcome, Cancelled):
        return False, None
    if isinstance(outcome, Empty):
        NoticeDialog(outcome.title, outcome.why, p, parent).exec()
        return False, None
    return True, outcome.end if isinstance(outcome, Finished) else outcome
