"""The fifteen Arts on a Creation Worksheet step, Techniques beside Forms, each
with a box for the step's xp and the score it makes."""

from __future__ import annotations

from functools import partial
from itertools import batched

from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView

from ..port import XpRow
from .picks import Picks
from .places import at
from .step_edits import CHANGE_ARROW, StepEdits
from .style.pieces import data_font, serif
from .style.tokens import DATA, LABEL, VALUE, M, S
from .themes import Palette
from .widgets.ledgers import KEY, mark_key, rows_model, rows_view

#: The Techniques, and each half of the Forms, are this many.
_LINES = 5
_HEADS = ("Technique", "Xp", "Score", "Form", "Xp", "Score", "Form", "Xp", "Score")
_HEADS_BEFORE = (
    "Technique",
    "Before",
    "Xp",
    "Score",
    "Form",
    "Before",
    "Xp",
    "Score",
    "Form",
    "Before",
    "Xp",
    "Score",
)
#: Fits three figures and the box's arrows (tighter when Before shares the row).
_XP_WIDTH, _XP_WIDTH_BEFORE = 82, 54


def arts_key(step: str) -> str:
    """The section a step's Arts are chosen in, apart from its Abilities."""
    return f"{step}:arts"


def arts_grid(
    edits: StepEdits, arts: tuple[XpRow, ...], p: Palette, picks: Picks
) -> QTableView:
    """`arts`, in the book's order, down three columns."""
    section = arts_key(edits.step.key)
    has_before = any(art.earlier for art in arts)
    heads = _HEADS_BEFORE if has_before else _HEADS
    stride = 4 if has_before else 3
    columns = tuple(batched(arts, _LINES, strict=True))
    lines = [
        (
            line[0].key,
            [
                words
                for art in line
                for words in (
                    (art.name, str(art.earlier[0] or ""), "", "")
                    if has_before
                    else (art.name, "", "")
                )
            ],
        )
        for line in zip(*columns, strict=True)
    ]
    figures = {place for place, _ in enumerate(heads) if place % stride}
    model = rows_model(heads, lines, numeric=figures)
    choose = picks.chooser(section)
    view = rows_view(model, p, choose, stretch=0)
    view.setAccessibleName("Arts")
    view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)

    def come_to(key: str) -> None:
        mark_key(view, key)
        choose(key)

    xp_offset = 2 if has_before else 1
    score_offset = 3 if has_before else 2
    for across, column in enumerate(columns):
        for down, art in enumerate(column):
            cells = [model.item(down, stride * across + n) for n in range(stride)]
            for cell in cells:
                cell.setData(art.key, KEY)
            cells[0].setFont(serif(VALUE))
            edits.stands_in(art.key, come_to, cells[score_offset])
            view.setIndexWidget(cells[xp_offset].index(), edits.xp_box(art))
    _fit(view, stride)
    picks.listed(section, partial(mark_key, view))
    return at(view, section)


def _fit(view: QTableView, stride: int) -> None:
    """Give each Score room for one being raised, so that no column moves as
    it is typed, and the names the rest."""
    bold = data_font(DATA)
    bold.setBold(True)
    header = view.horizontalHeader()
    if stride == 4:
        header.setMinimumSectionSize(36)
        before_w = QFontMetrics(serif(LABEL, caps=True)).horizontalAdvance("Before") + S
        raised = QFontMetrics(bold).horizontalAdvance(f"11{CHANGE_ARROW}14") + S
        for name in range(0, len(_HEADS_BEFORE), 4):
            header.setSectionResizeMode(name, QHeaderView.ResizeMode.Stretch)
            view.setColumnWidth(name + 1, before_w)
            view.setColumnWidth(name + 2, _XP_WIDTH_BEFORE)
            view.setColumnWidth(name + 3, raised)
        return
    raised = QFontMetrics(bold).horizontalAdvance(f"11{CHANGE_ARROW}14") + M
    for name in range(0, len(_HEADS), 3):
        header.setSectionResizeMode(name, QHeaderView.ResizeMode.Stretch)
        view.setColumnWidth(name + 1, _XP_WIDTH)
        view.setColumnWidth(name + 2, max(raised, view.columnWidth(name + 2)))
