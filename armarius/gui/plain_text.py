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
    """Base for a label class whose words are shown as written."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setTextFormat(Qt.TextFormat.PlainText)


class RichLabel(QLabel):
    """Base for a label class that renders trusted markup."""

    def __init__(self, html_text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(html_text, parent)
        self.setTextFormat(Qt.TextFormat.RichText)


def plain_label(text: str = "", parent: QWidget | None = None) -> QLabel:
    """A label whose text is always rendered as plain text."""
    return PlainLabel(text, parent)


def rich_label(html_text: str = "", parent: QWidget | None = None) -> QLabel:
    """A label explicitly opting into Qt rich text for trusted markup."""
    return RichLabel(html_text, parent)


def plain_tooltip(text: str) -> str:
    """Format `text` so Qt's QToolTip renders it literally, never as HTML."""
    return Qt.convertFromPlainText(text) if text and Qt.mightBeRichText(text) else text


def set_plain_tooltip(widget: _HasToolTip, text: str) -> None:
    """Set `widget`'s tooltip so `text` renders literally, never as HTML."""
    widget.setToolTip(plain_tooltip(text))
