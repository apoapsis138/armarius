"""The titled parts of a page, and the plain things they are made of: facts,
a line of help, a line of links. None of them reads a saga."""

from __future__ import annotations

import html
from collections.abc import Callable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..port import Fact
from .cards import as_written
from .style.ornaments import FleuronRule
from .style.pieces import chapter_title, serif, text
from .style.tokens import HINT, LABEL, VALUE, XL, XS, S
from .themes import Palette

#: Facts to a row of `fact_grid`.
_ACROSS = 3


def section(
    title: str, p: Palette, *widgets: QWidget, buttons: Sequence[QWidget] = ()
) -> QWidget:
    """A titled part of a chapter, with its `buttons` on the title's own line,
    above its rule, so they read as this part's and not the one above."""
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(S)
    if buttons:
        head = QVBoxLayout()
        head.setSpacing(XS)
        row = QHBoxLayout()
        row.setSpacing(XS)
        row.addWidget(chapter_title(title, p, rule=False), 1)
        for button in buttons:
            row.addWidget(button, 0, Qt.AlignmentFlag.AlignBottom)
        head.addLayout(row)
        head.addWidget(FleuronRule(p))
        column.addLayout(head)
    else:
        column.addWidget(chapter_title(title, p))
    for widget in widgets:
        column.addWidget(widget)
    return box


def hint_line(words: str, p: Palette) -> QLabel:
    """A line of help in small italics."""
    return text(words, p["label"], serif(HINT, italic=True), wrap=True)


def fact_grid(facts: Sequence[Fact], p: Palette) -> QWidget:
    """Facts as small-caps labels over their values in the book face."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(XL)
    grid.setVerticalSpacing(S)
    for place, fact in enumerate(facts):
        cell = QVBoxLayout()
        cell.setSpacing(0)
        cell.addWidget(text(fact.label, p["label"], serif(LABEL, caps=True)))
        value = text(fact.value, p["foreground"], serif(VALUE), wrap=True)
        cell.addWidget(as_written(value))
        cell.addStretch(1)
        grid.addLayout(cell, *divmod(place, _ACROSS))
    for column in range(_ACROSS):
        grid.setColumnStretch(column, 1)
    return box


def link_line(
    words: str,
    links: Sequence[tuple[str, str]],
    colour: str,
    follow: Callable[[str], None],
) -> QLabel:
    """`words`, then links in the same `colour`, each a key and what it says;
    clicking one, or Enter on it, calls `follow` with its key."""
    said = "  ·  ".join(
        f'<a href="{html.escape(key)}" style="color:{colour}">{html.escape(link)}</a>'
        for key, link in links
    )
    line = QLabel(f'<span style="color:{colour}">{html.escape(words)} </span>{said}')
    line.setTextFormat(Qt.TextFormat.RichText)
    line.setWordWrap(True)
    line.setFont(serif(VALUE, italic=True))
    line.setTextInteractionFlags(
        Qt.TextInteractionFlag.LinksAccessibleByMouse
        | Qt.TextInteractionFlag.LinksAccessibleByKeyboard
    )
    line.linkActivated.connect(follow)
    return line
