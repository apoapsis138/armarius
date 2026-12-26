"""A long entry's whole text, read in a window of its own."""

from __future__ import annotations

from typing import Final

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from ...catalog import Citation
from ...markup import escape, markdown_text
from ...port import Summary
from ..cards import as_written
from ..markup_html import to_html
from ..plain_text import rich_label
from ..style.pieces import heading as heading_font
from ..style.pieces import serif, text
from ..style.tokens import HEADING, HINT, VALUE, XL
from ..themes import Palette
from .layouts import button_row, rule

READ_IN_FULL: Final = "Read in full"

LONG_ENTRY_HINT: Final = f"A long entry: {READ_IN_FULL} shows all of it."

LEAF_MARGIN: Final = 26

_NAME: Final = "reading"


class Reading:
    """The one entry open to be read from a place that offers it."""

    def __init__(self) -> None:
        self.window: QDialog | None = None

    def open(
        self, owner: QWidget, p: Palette, summary: Summary, citation: Citation | None
    ) -> None:
        """Show the entry's whole text in place of the one open before."""
        if self.window is not None and isValid(self.window):
            self.window.close()
        window = self.window = _reading_window(owner, p, summary, citation)

        def forget() -> None:
            if self.window is window:
                self.window = None

        window.destroyed.connect(forget)
        window.show()


def close_readings(window: QWidget) -> None:
    """Close every entry open to be read over `window`, whichever page it was
    opened from."""
    for each in window.findChildren(QDialog, _NAME):
        each.close()


def _reading_window(
    parent: QWidget,
    p: Palette,
    summary: Summary,
    citation: Citation | None,
) -> QDialog:
    """Read-only window showing an abridged entry's complete book text."""
    dialog = QDialog(parent)
    dialog.setObjectName(_NAME)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
    dialog.setWindowTitle(summary.title)
    dialog.resize(620, 520)
    outer = QVBoxLayout(dialog)
    outer.setContentsMargins(LEAF_MARGIN, XL, LEAF_MARGIN, XL)
    title = as_written(
        text(summary.title, p["heading"], heading_font(HEADING, p), wrap=True)
    )
    outer.addWidget(title)
    if summary.subtitle:
        outer.addWidget(
            as_written(
                text(summary.subtitle, p["label"], serif(HINT, italic=True), wrap=True)
            )
        )
    outer.addWidget(rule(p))
    parts = [markdown_text(summary.full_description)]
    if citation is not None:
        parts.append("")
        parts.append(f"[$label]Source:[/] [i]{escape(citation.printed)}[/i]")
    body = rich_label(to_html("\n".join(parts), p))
    body.setFont(serif(VALUE))
    body.setWordWrap(True)
    body.setAlignment(Qt.AlignmentFlag.AlignTop)
    body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setWidget(body)
    outer.addWidget(scroll, 1)
    close = QPushButton("Close")
    close.setObjectName("edit")
    close.clicked.connect(dialog.accept)
    outer.addWidget(button_row(close, align_right=True))
    return dialog
