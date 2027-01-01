"""Waiting for the mouse button to come up before a page is drawn again."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtWidgets import QApplication


class ReleaseWatcher(QObject):
    """Fires a callback once the active mouse press releases, so a `FocusOut`
    mid-click never replaces the pressed control before click delivery."""

    def __init__(self, parent: QObject, on_release: Callable[[], None]) -> None:
        super().__init__(parent)
        self._on_release = on_release
        self._installed = False

    def arm(self) -> None:
        if self._installed:
            return
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.installEventFilter(self)
            self._installed = True

    def disarm(self) -> None:
        if not self._installed:
            return
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.removeEventFilter(self)
        self._installed = False

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.MouseButtonRelease:
            self.disarm()
            QTimer.singleShot(0, self._on_release)
        return False
