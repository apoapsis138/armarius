"""The written Handouts list: a table under the filter bar (page_lists: a
search, and the Story each belongs to), with Add, Edit and Delete, and
Preview, Share and Show on the chosen row. Saga Content's Handouts chapter shows
it, or, with the Virtual Tabletop preview on, the saga page's Chronicle
chapter."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QVBoxLayout, QWidget

from .. import handouts, section_verbs, viewing, virtual_tabletop
from .. import page_lists as pls
from ..forms import handouts as handout_forms
from ..forms import show as show_forms
from ..models import Saga
from ..sections import HANDOUTS_SECTION
from .character_sheet import section
from .editing import Chooser, RowVerb, Run, choose_rows, empty_line, verb_buttons
from .filter_bar import page_list_bar
from .style.tokens import VALUE
from .themes import Palette
from .widgets import cells_table, serif, text

#: Shows a Handout in the inspector: its title, "Handout" and its words.
Inspect = Callable[[str, str, str], None]


def handouts_section(saga: Saga, p: Palette, run: Run, inspect: Inspect) -> QWidget:
    """The written Handouts, narrowed by the filter bar as the core says
    (handouts.shown) so Edit and Delete act on the rows shown; choosing one
    reads it in the inspector."""
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, 0, 0, 0)
    holder = QVBoxLayout()
    if saga.handouts:
        column.addWidget(
            page_list_bar(
                pls.HANDOUTS,
                lambda: handouts.entries(saga),
                p,
                lambda _shown, _said: _fill(saga, p, run, inspect, holder),
                saga_id=saga.id,
            )
        )
    else:
        _fill(saga, p, run, inspect, holder)
    column.addLayout(holder)
    return box


def _fill(
    saga: Saga, p: Palette, run: Run, inspect: Inspect, holder: QVBoxLayout
) -> None:
    """Put the Handouts section, as narrowed now, into `holder`."""
    while holder.count():
        item = holder.takeAt(0)
        old = item.widget() if item is not None else None
        if old is not None:
            old.setParent(None)
            old.deleteLater()
    shown = handouts.shown(saga)
    chooser = Chooser()
    rows = cells_table(
        handouts.COLUMNS,
        [handouts.cells(saga, h) for h in shown],
        p,
        lambda row: inspect(
            shown[row].title or "(untitled)",
            "Handout",
            handouts.detail(saga, shown[row]),
        ),
    )
    choose_rows(rows, chooser)
    ops = section_verbs.ops_of(saga, saga)[HANDOUTS_SECTION]
    empty = (
        text(handouts.nothing_matches(saga), p["dim"], serif(VALUE, italic=True))
        if saga.handouts
        else empty_line(ops, p, part=HANDOUTS_SECTION)
    )
    # Preview and Show (the More registry's preview_handout and
    # show_handout), each offered by the same core rule the registry asks;
    # Show only while the Virtual Tabletop is on.
    more: list[RowVerb] = [
        (
            "Preview",
            "lab_text",
            lambda row: handout_forms.preview_handout(saga, row),
            lambda row: (
                viewing.offers("preview_handout")
                and handout_forms.offers_preview(saga, row)
            ),
        )
    ]
    # Share (the registry's share_handout), on a Handout its viewer owns.
    more.append(
        (
            "Share",
            "lab_text",
            lambda row: handout_forms.share_handout(saga, row),
            lambda row: handout_forms.offers_share(saga, row),
        )
    )
    if virtual_tabletop.on():
        more.append(
            (
                "Show",
                "lab_text",
                lambda row: show_forms.show_handout(saga, row),
                lambda row: show_forms.offers_handout(saga, row),
            )
        )
    holder.addWidget(
        section(
            handouts.title(saga),
            p,
            rows if shown else empty,
            buttons=verb_buttons(
                ops,
                chooser,
                run,
                p,
                nouns=("Add a Handout", "Edit", "Delete"),
                more=more,
                part=HANDOUTS_SECTION,
            ),
            part=HANDOUTS_SECTION,
        )
    )
