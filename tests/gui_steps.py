"""Answering the desktop's dialogs in tests, without showing them.

`answering(window, ...)` makes the window's `ask` answer each dialog it
opens, in turn, and records them:

- a FieldsDialog: a dict of field key -> what to type (a string, or a
  select's value, or a bool for a check, or a picker's value), then Save;
  a callable instead (`pick`, `list_add`, `list_edit(row)`,
  `list_delete(row)`) acts on the field as clicking it does, its own
  steps answered by the answers that follow; or, for the whole answer, a
  callable given the form that answers it (`press_enter`);
- a ChooseDialog: the label of the entry to choose (`everything(label)`
  ticks Show everything first);
- a MenuDrop (a menu): the label of the entry to pick;
- a ConfirmDialog: True (yes) or False, an Other (one of its other
  answers), an answer's words, or a callable that answers it;
- a ChooseFile's Open window (QFileDialog): the path of the file;
- None (any dialog): cancel.

A dialog that refuses its answer (a form with a bad entry) is recorded
with its error and counts as cancelled. A message the window shows (a
refusal, the notes after a step) goes to `window.told` as (title, words).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QEnterEvent, QIcon
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QLabel,
    QPushButton,
    QWidget,
)

from ars_magica_manager.commands import Other
from ars_magica_manager.gui.figures import FatigueLadder, WoundBox, WoundTrack
from ars_magica_manager.gui.filter_bar import FilterBar
from ars_magica_manager.gui.forms import (
    ChooseDialog,
    ConfirmDialog,
    FieldsDialog,
    MenuDrop,
)
from ars_magica_manager.gui.widgets import Codex
from ars_magica_manager.paths import APP_NAME


def bar_overflow(bar: FilterBar) -> list[str]:
    """The filter bar's controls cut short or running past its right edge."""
    wrong = []
    for name, control in bar.controls.items():
        for each in control if isinstance(control, tuple) else (control,):
            if not each.isVisible():
                continue
            right = each.mapTo(bar, each.rect().topRight()).x()
            if each.width() < each.minimumSizeHint().width() or right > bar.width():
                wrong.append(name)
    return wrong


def answering(window: Any, *answers: Any) -> list[QDialog]:
    """Answer the next dialogs `window` opens with `answers`; the dialogs
    asked, appended as they open."""
    asked: list[QDialog] = []
    queue = list(answers)

    def ask(dialog: QDialog) -> int:
        asked.append(dialog)
        if not queue:
            raise AssertionError(f"Unexpected dialog: {dialog.windowTitle()}")
        answer = queue.pop(0)
        if answer is None:
            return QDialog.DialogCode.Rejected
        if isinstance(dialog, FieldsDialog) and callable(answer):
            return answer(dialog)
        if isinstance(dialog, FieldsDialog):
            for key, value in answer.items():
                if callable(value):
                    value(dialog, key)
                else:
                    dialog.set_value(key, value)
            dialog.try_save()
        elif isinstance(dialog, ChooseDialog):
            if callable(answer):
                answer(dialog)
            else:
                dialog.choose(answer)
            dialog.try_save()
        elif isinstance(dialog, MenuDrop):
            if callable(answer):
                answer(dialog)
            else:
                dialog.choose(answer)
            return dialog.result()
        elif isinstance(dialog, ConfirmDialog):
            if callable(answer):
                return answer(dialog)
            if isinstance(answer, str):
                return answer_with(dialog, answer)
            if isinstance(answer, Other):
                assert answer.index < len(dialog.others), "no such other answer"
                dialog.others[answer.index].click()
                return dialog.result()
            return (
                QDialog.DialogCode.Accepted if answer else QDialog.DialogCode.Rejected
            )
        elif isinstance(dialog, QFileDialog):
            dialog.selectFile(str(answer))
            return QDialog.DialogCode.Accepted
        return dialog.result()

    window.ask = ask
    window.told = []
    window.tell = lambda title, words: window.told.append((title, words))
    return asked


def answer_with(question: ConfirmDialog, label: str) -> int:
    """Click the question's answer called `label`, as the user does; the
    question's result."""
    found = [b for b in question.answer_buttons() if b.text() == label]
    assert found, f"no answer {label!r} among {question.answers()}"
    found[0].click()
    return question.result()


def press_enter(question: QDialog) -> int:
    """Press Enter in the question, shown, as the user does, on whatever
    has the focus; the question's result."""
    question.show()
    QTest.keyClick(question.focusWidget() or question, Qt.Key.Key_Return)
    question.hide()
    return question.result()


def answer_row(question: ConfirmDialog) -> list[str]:
    """The question's buttons' words, left to right, as drawn."""
    row = question.buttons_row
    found = (row.itemAt(i).widget() for i in range(row.count()))
    return [b.text() for b in found if isinstance(b, QPushButton) and not b.isHidden()]


def everything(label: str):
    """Tick a list's Show everything, then choose `label`."""

    def act(dialog: ChooseDialog) -> None:
        dialog.everything.setChecked(True)
        dialog.choose(label)

    return act


def pick(form: FieldsDialog, key: str) -> None:
    """Run a picker field's chooser."""
    form.pick(key)


def _list_button(words: str, row: int | None = None):
    def act(form: FieldsDialog, key: str) -> None:
        field = form.inputs[key]
        if row is not None:
            field.choose(row)  # type: ignore[attr-defined]
        field.buttons[words].click()  # type: ignore[attr-defined]

    return act


#: Add an entry to a list field.
list_add = _list_button("Add")


def list_edit(row: int):
    """Edit a list field's entry `row`."""
    return _list_button("Edit", row)


def list_delete(row: int):
    """Delete a list field's entry `row`."""
    return _list_button("Delete", row)


def buttons(page: QWidget, words: str) -> list[QPushButton]:
    """The page's section buttons called `words` (Add, Edit, Delete...),
    in page order."""
    return [
        b
        for b in page.findChildren(QPushButton)
        if b.objectName() == "edit" and b.text().strip() == words
    ]


def count_chapter_builds(monkeypatch: Any) -> dict[int, list[str]]:
    """From now on, the chapters each Codex builds, by the Codex's id, in
    order: a chapter handed over built counts at once, one handed over as a
    builder when it builds (Codex.add)."""
    seen: dict[int, list[str]] = {}
    real = Codex.add

    def counting(
        codex: Codex,
        name: str,
        icon: str | QIcon,
        page: QWidget | Callable[[], QWidget],
        part: str = "",
    ) -> None:
        mine = seen.setdefault(id(codex), [])
        if isinstance(page, QWidget):
            before = codex.rail.count()
            real(codex, name, icon, page, part)
            if codex.rail.count() > before:
                mine.append(name)
            return
        build = page

        def counted() -> QWidget:
            mine.append(name)
            return build()

        real(codex, name, icon, counted, part)

    monkeypatch.setattr(Codex, "add", counting)
    return seen


def open_chapter(page: QWidget | None, name: str) -> None:
    """Turn the record page `page` to its chapter `name`, which is built
    only when first turned to (Codex.add)."""
    codex = getattr(page, "codex", None)
    assert isinstance(codex, Codex), page
    codex.open_chapter(name)


def section_buttons(page: QWidget, title: str) -> dict[str, QPushButton]:
    """The buttons beside the section titled `title` (its title's text,
    any count in brackets left off), by their words (an icon's, by its
    accessible name)."""
    for label in page.findChildren(QLabel):
        if label.text().split(" (")[0] != title:
            continue
        box = label.parentWidget()
        holder = box.parentWidget() if box is not None else None
        if holder is None:
            continue
        found = {
            (b.text().strip() or b.accessibleName()): b
            for b in holder.findChildren(QPushButton)
            if b.objectName() == "edit" and b.parentWidget() is holder
        }
        if found:
            return found
    raise AssertionError(f"No section {title!r} with buttons")


def fatigue_chip(page: QWidget, name: str) -> QWidget:
    """The Fatigue chip showing `name` (Winded, Tired...) on the page's
    Health section."""
    [ladder] = page.findChildren(FatigueLadder)
    return ladder.chip(name)


def fact_value(page: QWidget, label: str) -> str:
    """The value shown under the fact labelled `label` (Wound Penalty)."""
    for found in page.findChildren(QLabel):
        cell = found.parentWidget()
        if found.text() == label and cell is not None:
            return cell.findChildren(QLabel)[1].text()
    raise AssertionError(f"No fact {label!r}")


def wound_box(page: QWidget, name: str) -> WoundBox:
    """The box of the wound called `name` (Light, Medium...) on the page's
    Health section."""
    [track] = page.findChildren(WoundTrack)
    return track.box(name)


def click(
    widget: QWidget,
    button: Qt.MouseButton = Qt.MouseButton.LeftButton,
    at: QPoint | None = None,
) -> None:
    """Click `widget` with the mouse, as the user does (at its middle, or
    at the point `at` on it)."""
    QTest.mouseClick(widget, button, Qt.KeyboardModifier.NoModifier, at or QPoint())


def hover(widget: QWidget) -> None:
    """Bring the pointer over `widget`, as the user does before a click
    (an offscreen click alone doesn't)."""
    at = QPointF(widget.rect().center())
    QApplication.sendEvent(widget, QEnterEvent(at, at, QPointF(widget.mapToGlobal(at))))


def click_minus(box: WoundBox) -> None:
    """Hover over a wound box and click its − badge, where it is drawn."""
    hover(box)
    click(box, at=box.badge.center().toPoint())


def assert_framed(window: Any) -> None:
    """`window` (a viewer) wears the app's frame (no system title bar, the
    app's name on its own), with Close at the end of its buttons row."""
    assert window.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert window.drag.title == APP_NAME
    row = window.buttons_row
    last = row.itemAt(row.count() - 1).widget()
    assert isinstance(last, QPushButton) and last.text() == "Close"
