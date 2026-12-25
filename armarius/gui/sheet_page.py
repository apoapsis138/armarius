"""A record's sheet inside the Codex frame, drawn from what the core's port
says of it (ADR 0051).

Each section the port hands over becomes one chapter on the side rail (with a
Creation chapter first while the character is still being made). Clicking or
pressing Enter/Space on any entry row shows its full details, breakdown and
citation in the Inspector.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..artwork import Concept
from ..catalog import Citation
from ..port import Act, CreationView, Entry, Fact, SectionView, SheetView, Summary
from ..records import SagaInfo
from ..rules import Breakdown
from .cards import CARD_KEYS, as_written, card_key, page_header
from .season_panel import SeasonPanel
from .style.pieces import (
    NameTitle,
    chapter_title,
    scrolling_page,
    serif,
    text,
)
from .style.sheet import styled
from .style.tokens import HINT, LABEL, VALUE, L, M, S
from .themes import Palette
from .widgets import Codex, button_row, printed_citation, rule

#: How much of the width the first column, each other and the page get.
NAME, CELL, PAGE = 4, 2, 2

#: Callback invoked when a sheet row is chosen to populate the Inspector.
type PickRow = Callable[[_EntryRow, Summary, Breakdown | None, Citation | None], None]

#: Each known section key's rail icon; unknown keys fall back to "abilities".
_SECTION_ICONS: dict[str, Concept] = {
    "abilities": "abilities",
    "virtues_and_flaws": "virtues_and_flaws",
    "spells": "spells",
}


class SheetPage(QWidget):
    """A record's page: its header above a Codex of chapters and Inspector."""

    def __init__(self, header: QWidget, codex: Codex) -> None:
        super().__init__()
        self.header = header
        self.codex = codex
        column = QVBoxLayout(self)
        column.setContentsMargins(L, M, M, S)
        column.setSpacing(S)
        column.addWidget(header)
        column.addWidget(codex, 1)

    def set_compact(self, compact: bool) -> None:
        """Compact both the page header and the chapter rail on short windows."""
        title = self.header.findChild(NameTitle)
        if title is not None:
            title.set_compact(compact)
        self.codex.set_compact(compact)


class _EntryRow(QFrame):
    """One clickable, keyboard-focusable row in a section table."""

    PRESS_KEYS = CARD_KEYS

    def __init__(self, p: Palette, on_choose: Callable[[_EntryRow], None]) -> None:
        super().__init__()
        self._on_choose = on_choose
        self._chosen = False
        styled(self, p, "sheetRow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, S, 0, S)
        self.column.setSpacing(S)

    def set_chosen(self, chosen: bool) -> None:
        if chosen == self._chosen:
            return
        self._chosen = chosen
        self.setProperty("chosen", chosen)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._on_choose(self)
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not card_key(self, event, lambda: self._on_choose(self)):
            super().keyPressEvent(event)


def sheet_page(
    sheet: SheetView,
    info: SagaInfo,
    p: Palette,
    concept: Concept,
    ask: Callable[[Act], None],
) -> SheetPage:
    """Build `sheet` inside a Codex frame: one chapter on the rail per section
    (plus Creation first when In Creation), the read-only season card at the
    rail's foot, and the port's Summary in the Inspector."""
    header = page_header(sheet.name, sheet.subtitle, p, concept)
    codex = Codex(p, sheet.summary)
    codex.set_foot(SeasonPanel(info, p))
    chosen: list[_EntryRow] = []

    def clear_chosen() -> None:
        for row in chosen:
            row.set_chosen(False)
        chosen.clear()

    codex.inspector.shown.connect(clear_chosen)

    def pick_row(
        row: _EntryRow,
        summary: Summary,
        breakdown: Breakdown | None = None,
        citation: Citation | None = None,
    ) -> None:
        codex.inspect_summary(summary, breakdown=breakdown, citation=citation)
        row.set_chosen(True)
        chosen.append(row)

    if sheet.creation is not None:
        creation = sheet.creation
        codex.add(
            "Creation",
            "creation",
            lambda c=creation: scrolling_page(p, *_creation(c, p, ask, pick_row)),
        )
    for section in sheet.sections:
        icon = _SECTION_ICONS.get(section.key, "abilities")
        codex.add(
            section.title,
            icon,
            partial(_section_chapter, section, p, pick_row),
        )
    return SheetPage(header, codex)


def _section_chapter(
    section: SectionView,
    p: Palette,
    pick_row: PickRow,
) -> QScrollArea:
    return scrolling_page(
        p,
        chapter_title(f"{section.title} ({len(section.entries)})", p),
        _section(section, p, pick_row),
    )


def _aligned(widget: QWidget) -> QWidget:
    """Ignore horizontal sizeHint so stretch factors align every row's columns."""
    widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    return widget


def _column_row(
    widgets: Sequence[tuple[QWidget, int, Qt.AlignmentFlag | None]],
) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(L)
    for widget, stretch, align in widgets:
        if align is None:
            row.addWidget(_aligned(widget), stretch)
        else:
            row.addWidget(_aligned(widget), stretch, align)
    return row


def _header_row(
    p: Palette,
    columns: Sequence[str],
    stretches: Sequence[int],
    *,
    right_last: bool = False,
) -> QWidget:
    box = QWidget()
    items: list[tuple[QWidget, int, Qt.AlignmentFlag | None]] = []
    for at, (name, stretch) in enumerate(zip(columns, stretches, strict=True)):
        label = text(name, p["label"], serif(LABEL, caps=True))
        if right_last and at == len(columns) - 1:
            label.setAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
        items.append((label, stretch, None))
    box.setLayout(_column_row(items))
    return box


def _creation(
    creation: CreationView,
    p: Palette,
    ask: Callable[[Act], None],
    pick_row: PickRow,
) -> list[QWidget]:
    """How each creation step stands, then the ledger of what was bought."""
    heading = chapter_title("Creation", p)
    if creation.acts:
        heading = _beside(
            heading, *(_act(each, ask, main=True) for each in creation.acts)
        )
    steps, steps_col = _table_box(
        p, ("Step", "How It Stands", "Page"), (3, 9, 2), right_last=True
    )
    for check in creation.steps:
        steps_col.addWidget(rule(p))
        summary = Summary(
            title=check.step,
            note=f"{check.mark} {check.words}",
        )
        row = _EntryRow(
            p,
            lambda r, s=summary, c=check.citation: pick_row(r, s, None, c),
        )
        ink = p["text-error"] if check.mark == "✘" else p["foreground"]
        stands = as_written(
            text(
                f"{check.mark} {check.words}",
                ink,
                serif(VALUE, symbols=True),
                wrap=True,
            )
        )
        page = as_written(
            text(printed_citation(check.citation), p["label"], serif(HINT, italic=True))
        )
        page.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.column.addLayout(
            _column_row(
                [
                    (_value(check.step, p, bold=True), 3, None),
                    (stands, 9, None),
                    (page, 2, None),
                ]
            )
        )
        steps_col.addWidget(row)

    ledger, ledger_col = _table_box(
        p, ("Bought", "From", "Experience", ""), (4, 3, 3, 3)
    )
    for line in creation.ledger:
        ledger_col.addWidget(rule(p))
        summary = Summary(
            title=line.bought,
            subtitle=line.source,
            facts=(Fact(label="Experience", value=line.amount),),
        )
        row = _EntryRow(p, lambda r, s=summary: pick_row(r, s, None, None))
        action_box = (
            button_row(*(_act(each, ask) for each in line.acts), align_right=True)
            if line.acts
            else QWidget()
        )
        row.column.addLayout(
            _column_row(
                [
                    (_value(line.bought, p, bold=True), 4, None),
                    (_value(line.source, p), 3, None),
                    (_value(line.amount, p), 3, None),
                    (action_box, 3, None),
                ]
            )
        )
        ledger_col.addWidget(row)
    if not creation.ledger:
        ledger_col.addWidget(_none(p))
    bought = chapter_title(f"Creation Ledger ({len(creation.ledger)})", p)
    return [heading, steps, bought, ledger]


def _beside(heading: QWidget, *buttons: QPushButton) -> QWidget:
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.addWidget(heading, 1)
    row.addWidget(
        button_row(*buttons, align_right=True), 0, Qt.AlignmentFlag.AlignBottom
    )
    return box


def _act(act: Act, ask: Callable[[Act], None], *, main: bool = False) -> QPushButton:
    button = QPushButton(act.label)
    button.setObjectName("edit")
    button.setProperty("main", main)
    if act.in_full:
        button.setAccessibleName(act.in_full)
    button.clicked.connect(lambda _checked=False: ask(act))
    return button


def _table_box(
    p: Palette,
    columns: Sequence[str],
    stretches: Sequence[int],
    *,
    right_last: bool = False,
) -> tuple[QWidget, QVBoxLayout]:
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(0)
    column.addWidget(_header_row(p, columns, stretches, right_last=right_last))
    return box, column


def _value(words: str, p: Palette, *, bold: bool = False) -> QLabel:
    return as_written(text(words, p["foreground"], serif(VALUE, bold=bold), wrap=True))


def _none(p: Palette) -> QWidget:
    return text("None yet.", p["dim"], serif(VALUE, italic=True))


def _entry_summary(entry: Entry, section: SectionView) -> Summary:
    if entry.details is not None:
        return entry.details
    title = entry.cells[0] if entry.cells else section.title
    facts = tuple(
        Fact(label=col, value=val)
        for col, val in zip(section.columns[1:], entry.cells[1:], strict=False)
        if val
    )
    return Summary(title=title, facts=facts, note=entry.note)


def _section(
    section: SectionView,
    p: Palette,
    pick_row: PickRow,
) -> QWidget:
    last = len(section.columns)
    stretches = (NAME, *(CELL,) * (last - 1), PAGE)
    box, column = _table_box(p, (*section.columns, "Page"), stretches, right_last=True)
    for entry in section.entries:
        column.addWidget(rule(p))
        summary = _entry_summary(entry, section)
        row = _EntryRow(
            p,
            lambda r, s=summary, b=entry.breakdown, c=entry.citation: pick_row(
                r, s, b, c
            ),
        )
        items: list[tuple[QWidget, int, Qt.AlignmentFlag | None]] = []
        for at, cell in enumerate(entry.cells):
            items.append((_value(cell, p, bold=at == 0), stretches[at], None))
        if entry.note:
            at = len(entry.cells)
            span = sum(stretches[at:last])
            items.append((_value(entry.note, p), span, None))
        elif len(entry.cells) < last:
            for at in range(len(entry.cells), last):
                items.append((QWidget(), stretches[at], None))
        cited = entry.citation
        page_text = printed_citation(cited) if cited is not None else ""
        where = as_written(text(page_text, p["label"], serif(HINT, italic=True)))
        where.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        items.append((where, PAGE, None))
        row.column.addLayout(_column_row(items))
        if (made := entry.breakdown) is not None and entry.inline_breakdown:
            row.column.addWidget(_worked(made, p))
        column.addWidget(row)
    if not section.entries:
        column.addWidget(_none(p))
    return box


def _worked(made: Breakdown, p: Palette) -> QWidget:
    """Each term that makes an entry's total, with its page."""
    terms = " + ".join(
        f"{line.label} {line.amount} (p. {line.citation.page})" for line in made.lines
    )
    words = as_written(text(terms, p["label"], serif(HINT), wrap=True))
    words.setIndent(L)
    return words
