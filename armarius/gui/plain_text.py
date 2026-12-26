"""Plain-text Qt label and tooltip helpers.

Qt's QLabel defaults to AutoText and QToolTip sniffs HTML with
Qt.mightBeRichText, so text containing angle brackets can be read as HTML.
Ported gui/ modules construct labels through `plain_label` / `rich_label`
(or subclass `PlainLabel` / `RichLabel`) and set tooltips through
`set_plain_tooltip`.
"""

from __future__ import annotations

from typing import Protocol

from PySide6.QtGui import Qt
from PySide6.QtWidgets import QLabel, QWidget


class _HasToolTip(Protocol):
    def setToolTip(self, tip: str, /) -> None: ...


class PlainLabel(QLabel):
    """A QLabel subclass that always renders its text as plain text."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setTextFormat(Qt.TextFormat.PlainText)


class RichLabel(QLabel):
    """A QLabel subclass explicitly opting into Qt rich text for trusted markup."""

    def __init__(self, html_text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(html_text, parent)
        self.setTextFormat(Qt.TextFormat.RichText)


def plain_label(text: str = "", parent: QWidget | None = None) -> QLabel:
    """A QLabel that always renders its text as plain text."""
    label = QLabel(text, parent)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


def rich_label(html_text: str = "", parent: QWidget | None = None) -> QLabel:
    """A QLabel explicitly opting into Qt rich text for trusted markup."""
    label = QLabel(html_text, parent)
    label.setTextFormat(Qt.TextFormat.RichText)
    return label


def set_plain_tooltip(widget: _HasToolTip, text: str) -> None:
    """Set `widget`'s tooltip so `text` renders literally, never as HTML."""
    tip = Qt.convertFromPlainText(text) if text and Qt.mightBeRichText(text) else text
    widget.setToolTip(tip)
