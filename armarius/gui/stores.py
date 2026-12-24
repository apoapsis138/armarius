"""The desktop's page for the Armarium or the Custodia Mirabilium
(stores.py): the filter bar (search, holder and type: page_lists) over a
table of the store's items, with Add, Edit, Delete and Give, and the
chosen item in the inspector, its holder a link that opens it.

What it says comes from the core (stores.py), and what its buttons do
from forms/stores.py and giving.py.
The filters (not the search) are kept in the settings file, so they come
back when the page is drawn again and after a restart.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import QLabel, QTableView, QVBoxLayout, QWidget

from .. import page_lists as pls
from .. import page_summary, saga_index, stores
from ..commands import Choice
from ..forms import library as library_forms
from ..forms import stores as store_forms
from ..models import Saga
from .cards import edit_button
from .character_sheet import section
from .editing import Chooser, Run, follower, give_verb, verb_buttons
from .figures import fact_grid
from .filter_bar import page_list_bar
from .pages import page_header
from .style.pieces import scrolling_page, serif, text
from .style.tokens import VALUE, L, M, S
from .themes import Palette
from .widgets.codex import Codex
from .widgets.rail import offer_rows
from .widgets.tables import table_view

#: The list Find's Spot names on each store's page.
SPOT_LISTS = {stores.ARMARIUM: saga_index.BOOKS, stores.CUSTODIA: saga_index.DEVICES}


class StorePage(QWidget):
    """A store in the Codex layout: one chapter, its list."""

    def __init__(
        self,
        saga: Saga,
        store: stores.Store,
        p: Palette,
        run: Run = lambda _command: None,
    ) -> None:
        super().__init__()
        self.saga, self.store, self.p, self.run = saga, store, p, run
        #: Every item the store holds, and each as its list's entry.
        self.items: list[Any] = store.items(saga)
        self.entries = pls.store_entries(saga, store)
        #: The items the bar lets through, in list order.
        self.shown: list[Any] = []
        self.chooser = Chooser()
        self.ops = store_forms.store_ops(saga, store, lambda: self.shown)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(L, M, M, S)
        outer.setSpacing(S)
        self.header = page_header(store.title, store.subtitle, p, store.icon)
        outer.addWidget(self.header)
        self.codex = Codex(p, page_summary.store(saga, store))
        self.codex.add(store.heading, store.icon, self._chapter)
        outer.addWidget(self.codex, 1)

    def chapters(self) -> list[str]:
        return self.codex.chapters()

    def _chapter(self) -> QWidget:
        p, saga, store = self.p, self.saga, self.store
        self.body = QWidget()
        self.rows = QVBoxLayout(self.body)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.table: QTableView | QLabel | None = None
        self.bar = page_list_bar(
            pls.STORE_LISTS[store.key], lambda: self.entries, p, self._show
        )
        buttons = verb_buttons(
            self.ops,
            self.chooser,
            self.run,
            p,
            more=[give_verb(saga, store.gives, None, lambda: self.shown)],
        )
        if store.key == stores.ARMARIUM and len(store.items(saga)) > 1:
            # Several of the books listed given one owner, or deleted, at once.
            buttons += [
                edit_button(
                    "Change Owner",
                    p,
                    lambda: self.run(library_forms.change_owner(saga, self.shown)),
                    "library",
                ),
                edit_button(
                    "Delete Several",
                    p,
                    lambda: self.run(library_forms.delete_books(saga, self.shown)),
                    "library",
                ),
            ]
        heading = section(
            stores.title(saga, store),
            p,
            self.bar,
            offer_rows(self.body, SPOT_LISTS[store.key], self.choose),
            buttons=buttons,
        )
        return scrolling_page(p, heading)

    def _show(self, shown: list[Choice], said: str) -> None:
        """Draw the table of the items the bar lets through (`shown`), or
        what to say when it lets none through (`said`)."""
        p, saga, store = self.p, self.saga, self.store
        self.shown = [self.items[entry.value] for entry in shown]
        if self.table is not None:
            self.rows.removeWidget(self.table)
            # Hidden now: deleteLater leaves it drawn until the next turn.
            self.table.hide()
            self.table.deleteLater()
        grid = stores.grid(saga, store, self.shown)
        empty = said if self.items else grid.empty
        self.table = (
            table_view(grid.table(), p, self._inspect)
            if self.shown
            else text(empty, p["dim"], serif(VALUE, italic=True), wrap=True)
        )
        self.rows.addWidget(self.table)
        self.chooser.choose(None)

    def _inspect(self, row: int) -> None:
        """Choose row `row` and show its item in the inspector, its
        holder a link that opens it."""
        self.chooser.choose(row)
        saga, store = self.saga, self.store
        item = self.shown[row]
        holder = fact_grid(
            [stores.holder_fact(saga, store, item)],
            self.p,
            1,
            follow=follower(self.run),
        )
        self.codex.inspect(
            store.cells(saga, item)[0],
            stores.subtitle(saga, store, item),
            stores.details(saga, store, item),
            None,
            None,
            holder,
        )

    def choose(self, item_id: str) -> QWidget | None:
        """Choose the row of the item `item_id` (Find), clearing a filter
        that hides it; None when the store has no such item."""
        if not any(item.id == item_id for item in self.store.items(self.saga)):
            return None
        if not any(item.id == item_id for item in self.shown):
            self.bar.clear_search_and_filters()
        row = next(n for n, item in enumerate(self.shown) if item.id == item_id)
        table = self.table
        if isinstance(table, QTableView):
            table.selectRow(row)
        self._inspect(row)
        return table
