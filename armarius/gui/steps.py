"""The steps open over a page: each a window of its own, over the one before."""

from __future__ import annotations

import shiboken6
from PySide6.QtWidgets import QDialog, QWidget


class Steps:
    """The steps open over `window` now, the top one last."""

    def __init__(self, window: QWidget) -> None:
        self.window = window
        self._steps: list[QDialog] = []

    def open(self) -> list[QDialog]:
        return [step for step in self._steps if shiboken6.isValid(step)]

    def present(self, dialog: QDialog) -> int:
        """Show a step as a window over the page and wait for it. A change
        draws the page again and deletes what it held, so a step opened from
        a widget on it belongs to the window instead."""
        parent, window = dialog.parentWidget(), self.window
        if parent is not window and (parent is None or parent.window() is window):
            dialog.setParent(window, dialog.windowFlags())
        self._steps.append(dialog)
        try:
            return dialog.exec()
        finally:
            if dialog in self._steps:
                self._steps.remove(dialog)

    def cancel(self) -> None:
        """Cancel every open step, the top one first. Each is forgotten at
        once, as its `exec` may not return until a later notice closes."""
        steps, self._steps = self.open(), []
        for step in reversed(steps):
            step.reject()
