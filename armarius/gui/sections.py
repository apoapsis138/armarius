"""The titled parts of a page, and the plain things they are made of: facts,
prose, a line of help, a line of links. None of them reads a saga."""

from __future__ import annotations

import html
from collections.abc import Callable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..markup import markdown_text
from ..port import Fact
from .markup_html import to_html
from .plain_text import rich_label
from .style.ornaments import FleuronRule
from .style.pieces import chapter_title, initial_letter, serif, text
from .style.tokens import HINT, LABEL, VALUE, XL, XS, S
from .themes import Palette

#: The shortest text that opens with a drop cap, in characters: a line or
#: two ("A nice place") reads better plain.
DROP_CAP_LENGTH = 120

#: How wide the buttons beside a heading may be, and each line of them under
#: it: a chapter beside the Inspector in a window 1280 wide is about 720.
SIDE_WIDTH, LINE_WIDTH = 440, 680
#: How wide the labels of facts a line each are, in pixels.
FACT_LABEL = 162


def section(
    title: str,
    p: Palette,
    *widgets: QWidget,
    buttons: Sequence[QWidget] = (),
    title_alone: bool = False,
) -> QWidget:
    """A titled part of a chapter, with its `buttons` on the title's own line,
    above its rule, so they read as this part's and not the one above. Those
    there is no room for go on lines under it, so no page scrolls sideways.
    With `title_alone` they all do, so that a part beside another stays level
    with it as its buttons come and go."""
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
        if title_alone:
            beside, under = [], _lines_of(buttons, LINE_WIDTH)
        else:
            beside, *under = _lines_of(buttons, SIDE_WIDTH)
        for button in beside:
            row.addWidget(button, 0, Qt.AlignmentFlag.AlignBottom)
        head.addLayout(row)
        for line in under:
            more = QHBoxLayout()
            more.setSpacing(XS)
            more.addStretch(1)
            for button in line:
                more.addWidget(button)
            head.addLayout(more)
        head.addWidget(FleuronRule(p))
        column.addLayout(head)
    else:
        column.addWidget(chapter_title(title, p))
    for widget in widgets:
        column.addWidget(widget)
    return box


def _lines_of(buttons: Sequence[QWidget], first: int) -> list[list[QWidget]]:
    """`buttons` as a line up to `first` wide, then lines of LINE_WIDTH. One
    that is hidden for now counts too, as it may be shown later."""
    lines: list[list[QWidget]] = [[]]
    used = 0
    for button in buttons:
        width = button.sizeHint().width()
        most = first if len(lines) == 1 else LINE_WIDTH
        if lines[-1] and used + width > most:
            lines.append([])
            used = 0
        lines[-1].append(button)
        used += width
    return lines


def hint_line(words: str, p: Palette) -> QLabel:
    """A line of help in small italics."""
    return text(words, p["label"], serif(HINT, italic=True), wrap=True)


def plain_line(words: str, ink: str) -> QLabel:
    """A line said as plainly as what it is of."""
    return text(words, ink, serif(VALUE, symbols=True), wrap=True)


def dim_line(words: str, p: Palette) -> QLabel:
    """What is said where there is nothing to show."""
    return text(words, p["dim"], serif(VALUE, italic=True))


def advice_line(words: str, p: Palette) -> QLabel:
    """What the rules say of a section, over what it lists."""
    font = serif(VALUE, italic=True, symbols=True)
    return text(words, p["label"], font, wrap=True)


def prose(words: str, p: Palette, *, initial: bool = True) -> QWidget:
    """Free text in the book face, with its formatting (markdown_text),
    opening with a rubricated initial that hangs beside it, as the
    character's name does, when it opens with a letter and is
    DROP_CAP_LENGTH long or more; nothing recorded is a dim italic line."""
    if not words.strip():
        return dim_line("Nothing recorded yet.", p)
    initial = initial and words[:1].isalpha() and len(words.strip()) >= DROP_CAP_LENGTH
    shown = markdown_text(words[1:] if initial else words)
    body = text(to_html(shown, p), p["foreground"], serif(VALUE), wrap=True)
    body.setTextFormat(Qt.TextFormat.RichText)
    body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    if not initial:
        return body
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(XS)
    row.addWidget(initial_letter(words[0], p, 30), 0, Qt.AlignmentFlag.AlignTop)
    row.addWidget(body, 1, Qt.AlignmentFlag.AlignTop)
    return box


def fact_grid(
    facts: Sequence[Fact],
    p: Palette,
    columns: int = 3,
    choose: Callable[[str], None] | None = None,
    *,
    wrap: bool = True,
    open: Callable[[str], None] | None = None,
) -> QWidget:
    """Facts as small-caps labels over their values in the book face, a dim
    dash for one with none, so the ones that have stand out. One with details
    and a `choose` handler draws its value as a link that opens those details,
    and one of a character with an `open` handler, as a link to their sheet."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(XL)
    grid.setVerticalSpacing(S)
    for place, fact in enumerate(facts):
        cell = QVBoxLayout()
        cell.setSpacing(0)
        cell.addWidget(text(fact.label, p["label"], serif(LABEL, caps=True), wrap=wrap))
        follow, to = (open, fact.opens) if fact.opens else (choose, fact.label)
        if follow and fact.value and (fact.opens or fact.details is not None):
            colour = p["heading"]
            link = rich_label(
                f'<a href="{html.escape(to)}" '
                f'style="color:{colour};text-decoration:underline">'
                f"{html.escape(fact.value)}</a>"
            )
            link.setFont(serif(VALUE))
            link.setWordWrap(True)
            link.setTextInteractionFlags(
                Qt.TextInteractionFlag.LinksAccessibleByMouse
                | Qt.TextInteractionFlag.LinksAccessibleByKeyboard
            )
            link.linkActivated.connect(follow)
            cell.addWidget(link)
        else:
            ink = p["foreground"] if fact.value else p["dim"]
            value = text(fact.value or "—", ink, serif(VALUE), wrap=True)
            cell.addWidget(value)
        cell.addStretch(1)
        grid.addLayout(cell, *divmod(place, columns))
    for column in range(columns):
        grid.setColumnStretch(column, 1)
    return box


def fact_rows(facts: Sequence[Fact], p: Palette) -> QWidget:
    """Facts a line each, the value beside its small-caps label. One that says
    something is wrong is in the colour of that."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(0)
    grid.setVerticalSpacing(XS)
    grid.setColumnMinimumWidth(0, FACT_LABEL)
    grid.setColumnStretch(1, 1)
    top = Qt.AlignmentFlag.AlignTop
    for row, fact in enumerate(facts):
        ink = p["text-error" if fact.problem else "foreground"]
        value = text(fact.value, ink, serif(VALUE, symbols=True), wrap=True)
        grid.addWidget(
            text(fact.label, p["label"], serif(LABEL, caps=True)), row, 0, top
        )
        grid.addWidget(value, row, 1)
    return box


def link_line(
    words: str,
    links: Sequence[tuple[str, str]],
    colour: str,
    follow: Callable[[str], None],
    *,
    plain: bool = False,
) -> QLabel:
    """`words`, if any, then links in the same `colour`, each a key and what it
    says; clicking one, or Enter on it, calls `follow` with its key. In italics,
    unless they are `plain`."""
    opening = f"{html.escape(words)} " if words else ""
    said = "  ·  ".join(
        f'<a href="{html.escape(key)}" style="color:{colour}">{html.escape(link)}</a>'
        for key, link in links
    )
    line = rich_label(f'<span style="color:{colour}">{opening}</span>{said}')
    line.setWordWrap(True)
    line.setFont(serif(VALUE, italic=not plain))
    line.setTextInteractionFlags(
        Qt.TextInteractionFlag.LinksAccessibleByMouse
        | Qt.TextInteractionFlag.LinksAccessibleByKeyboard
    )
    line.linkActivated.connect(follow)
    return line
