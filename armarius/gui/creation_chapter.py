"""The Character sheet's Creation chapter, while they are being made: how each
step stands, and what the experience has bought."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..port import Act, CreationView, Entry, Fact, LedgerLine, Summary
from .cards import CARD_KEYS, as_written, card_key
from .picks import Pick, Picks
from .style.pieces import chapter_title, serif, text
from .style.sheet import styled
from .style.tokens import HINT, LABEL, VALUE, L, S
from .themes import Palette
from .widgets import button_row, printed_citation, rule
from .widgets.places import at

#: What the steps and the ledger are listed as (`Pick.section`).
CREATION = "creation"


class _EntryRow(QFrame):
    """One clickable, keyboard-focusable row in a section table."""

    PRESS_KEYS = CARD_KEYS

    def __init__(self, p: Palette, on_choose: Callable[[], None]) -> None:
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
        self._on_choose()
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not card_key(self, event, self._on_choose):
            super().keyPressEvent(event)


def _aligned(widget: QWidget) -> QWidget:
    """Ignore horizontal sizeHint so stretch factors align every row's columns."""
    widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    return widget


def _column_row(
    widgets: Sequence[tuple[QWidget, int]],
) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(L)
    for widget, stretch in widgets:
        row.addWidget(_aligned(widget), stretch)
    return row


def _header_row(
    p: Palette,
    columns: Sequence[str],
    stretches: Sequence[int],
    *,
    right_last: bool = False,
) -> QWidget:
    box = QWidget()
    items: list[tuple[QWidget, int]] = []
    for place, (name, stretch) in enumerate(zip(columns, stretches, strict=True)):
        label = text(name, p["label"], serif(LABEL, caps=True))
        if right_last and place == len(columns) - 1:
            label.setAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
        items.append((label, stretch))
    box.setLayout(_column_row(items))
    return box


def creation_entries(creation: CreationView) -> dict[Pick, Entry]:
    """Each step and each thing bought, as the Inspector shows it."""
    entries: dict[Pick, Entry] = {}
    for check in creation.steps:
        entries[Pick(CREATION, f"step {check.step}")] = Entry(
            key=check.step,
            cells=(check.step,),
            citation=check.citation,
            details=Summary(title=check.step, note=f"{check.mark} {check.words}"),
        )
    for key, line in _bought(creation):
        experience = Fact(label="Experience", value=line.amount)
        entries[Pick(CREATION, key)] = Entry(
            key=key,
            cells=(line.bought,),
            details=Summary(
                title=line.bought, subtitle=line.source, facts=(experience,)
            ),
        )
    return entries


def _bought(creation: CreationView) -> list[tuple[str, LedgerLine]]:
    """Each line of the ledger with a key of its own: a thing may be bought
    twice from one source."""
    seen: Counter[str] = Counter()
    lines: list[tuple[str, LedgerLine]] = []
    for line in creation.ledger:
        key = f"{line.bought} · {line.source}"
        seen[key] += 1
        lines.append((f"{key} {seen[key]}", line))
    return lines


def creation_parts(
    creation: CreationView, p: Palette, ask: Callable[[Act], None], picks: Picks
) -> list[QWidget]:
    """How each creation step stands, then the ledger of what was bought."""
    rows: dict[str, _EntryRow] = {}

    def entry_row(key: str) -> _EntryRow:
        row = rows[key] = _EntryRow(p, partial(picks.choose, CREATION, key))
        return at(row, CREATION, key)

    def mark(key: str) -> None:
        for name, row in rows.items():
            row.set_chosen(name == key)

    heading = chapter_title("Creation", p)
    if creation.acts:
        heading = _beside(
            heading, *(_act(each, ask, "creation", main=True) for each in creation.acts)
        )
    steps, steps_col = _table_box(
        p, ("Step", "How It Stands", "Page"), (3, 9, 2), right_last=True
    )
    for check in creation.steps:
        steps_col.addWidget(rule(p))
        row = entry_row(f"step {check.step}")
        ink = p["text-error"] if check.mark == "✘" else p["foreground"]
        said = f"{check.mark} {check.words}"
        stands = as_written(text(said, ink, serif(VALUE, symbols=True), wrap=True))
        page = as_written(
            text(printed_citation(check.citation), p["label"], serif(HINT, italic=True))
        )
        page.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.column.addLayout(
            _column_row([(_value(check.step, p, bold=True), 3), (stands, 9), (page, 2)])
        )
        steps_col.addWidget(row)

    ledger, ledger_col = _table_box(
        p, ("Bought", "From", "Experience", ""), (4, 3, 3, 3)
    )
    for key, line in _bought(creation):
        ledger_col.addWidget(rule(p))
        row = entry_row(key)
        action_box = (
            button_row(*(_act(each, ask, key) for each in line.acts), align_right=True)
            if line.acts
            else QWidget()
        )
        row.column.addLayout(
            _column_row(
                [
                    (_value(line.bought, p, bold=True), 4),
                    (_value(line.source, p), 3),
                    (_value(line.amount, p), 3),
                    (action_box, 3),
                ]
            )
        )
        ledger_col.addWidget(row)
    if not creation.ledger:
        ledger_col.addWidget(_none(p))
    bought = chapter_title(f"Creation Ledger ({len(creation.ledger)})", p)
    picks.listed(CREATION, mark)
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


def _act(
    act: Act, ask: Callable[[Act], None], row: str, *, main: bool = False
) -> QPushButton:
    button = at(QPushButton(act.label), CREATION, row, act.label)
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
