"""The tweaker over one window of the app: its panel, and what it asks of the
window while it is open."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QWidget

from armarius.gui.window import MainWindow


class Tweaker:
    """A panel beside `window`, a window of its own."""

    def __init__(self, window: MainWindow) -> None:
        self.window = window
        self.panel = QWidget()
        self.panel.setWindowTitle("UI tweaker")
        self.panel.show()
        self._ask = window.ask
        window.ask = self._ask_beside_the_panel

    def close(self) -> None:
        self.window.ask = self._ask
        self.panel.close()

    def _ask_beside_the_panel(self, dialog: QDialog) -> int:
        # Application-modal, a dialog would shut the panel off too.
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        return self._ask(dialog)
