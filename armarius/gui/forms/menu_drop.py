"""A choice dropped as a menu from the button that asks it."""

from __future__ import annotations

from typing import Any

import shiboken6
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QAbstractButton, QApplication, QDialog, QMenu, QWidget

from ...commands import Choice
from ..markup_html import plain
from ..widgets.buttons import ANCHOR


def _menu_words(text: str) -> str:
    """`text` as a menu entry shows it: an & doubled, or Qt takes it for a
    shortcut."""
    return plain(text).replace("&", "&&")


class MenuDrop(QDialog):
    """A menu (a Choose of kind commands.PickerKind.MENU): its few entries
    drop from `anchor`, the button that asks it (at the pointer when it
    isn't on show), headed by the Choose's title, each entry's detail its
    tooltip. exec() returns Accepted once an entry is picked, `chosen`
    then holding its value; clicking away cancels. The dialog itself is
    never shown: it stands in for the menu wherever a step's window is
    asked (MainWindow.ask), as the other steps' windows do."""

    def __init__(
        self,
        title: str,
        choices: list[Choice],
        anchor: QAbstractButton | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(plain(title))
        self.choices = choices
        self.chosen: Any = None
        #: The button the menu drops from.
        self.anchor = anchor
        self.menu = QMenu(self)
        self.menu.setToolTipsVisible(True)
        # A section's words are drawn or not as the style likes, and the
        # app's draws a bare rule: the question heads it as an entry that
        # can't be picked.
        heading = self.menu.addAction(_menu_words(title))
        heading.setEnabled(False)
        self.menu.addSeparator()
        for choice in choices:
            action = self.menu.addAction(_menu_words(choice.label))
            action.setToolTip(plain(choice.detail))
            action.triggered.connect(
                lambda _checked=False, value=choice.value: self._pick(value)
            )

    def entries(self) -> list[str]:
        """The entries' labels, as listed."""
        return [plain(choice.label) for choice in self.choices]

    def choose(self, label: str) -> None:
        """Pick the entry called `label`, as clicking it does."""
        self._pick(self.choices[self.entries().index(label)].value)

    def _pick(self, value: Any) -> None:
        self.chosen = value
        self.setResult(QDialog.DialogCode.Accepted)

    def exec(self) -> int:
        self.setResult(QDialog.DialogCode.Rejected)
        anchor = self.anchor
        if anchor is not None and shiboken6.isValid(anchor) and anchor.isVisible():
            self.menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))
        else:
            self.menu.exec(QCursor.pos())
        # Never shown, so never closed: let go of it and its menu, as
        # Window.exec does.
        self.deleteLater()
        return self.result()


def anchor_button(parent: QWidget | None, anchor: str) -> QAbstractButton | None:
    """The button in `parent`'s window marked with a menu's `anchor`
    (widgets.buttons.set_anchor), never one that only has the same words: of
    several (Open Handouts and Manage's Handouts), the one with the focus,
    which a click or a key on it gives, else the one under the pointer,
    else the first on show, else the first; None when there is none."""
    window = parent.window() if parent is not None else QApplication.activeWindow()
    if window is None or not anchor:
        return None
    found = [
        button
        for button in window.findChildren(QAbstractButton)
        if button.property(ANCHOR) == anchor
    ]
    focused = window.focusWidget()
    ranked = sorted(
        found,
        key=lambda b: (b is not focused, not b.underMouse(), not b.isVisibleTo(window)),
    )
    return ranked[0] if ranked else None
