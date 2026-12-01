"""The Armarium and the Custodia Mirabilium (stores.py) as the terminal
draws them: one sheet for either store, its search and filters (holder
and type: page_lists, kept for the next launch) over the list of the
store's items, the chosen one's details docked below.

The list's Add, Edit and Delete are the core's (forms/stores.py),
counting into the rows the search and filters show now; More's Give
gives the chosen row's item (sections.GIVE_SECTIONS)."""

from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.widget import Widget
from textual.widgets import Input, Static, TabbedContent, TabPane

from .... import page_lists as pls
from .... import stores
from ....commands import Choice
from ....forms import stores as store_forms
from ....markup import aligned
from ....models import Saga
from ..filter_row import PageListBar
from ..widgets import SelectableList, SheetSection, fact_markup
from .base import SheetView

#: A store's tab, by its key: the sheet's one tab.
TABS = {stores.ARMARIUM: "tab-armarium", stores.CUSTODIA: "tab-custodia"}


def list_id(store: stores.Store) -> str:
    return f"{store.section.removeprefix('section-')}-list"


class StoreSheetView(SheetView):
    """A store: its filter, then its list over the chosen item's details."""

    def __init__(self, saga: Saga, store: stores.Store) -> None:
        super().__init__(saga)
        self.store = store
        self.INITIAL_TAB = TABS[store.key]
        self._read()
        self._chosen: Any | None = None
        self.bar = PageListBar(
            pls.STORE_LISTS[store.key],
            lambda: self._entries,
            self._list,
            prefix="store",
        )
        self._shown: list[Any] = [self._items[e.value] for e in self.bar.matching()]
        self.state_ops[store.section] = store_forms.store_ops(
            saga, store, lambda: self._shown
        )

    def _read(self) -> None:
        """Read the store's items again, and each one's entry."""
        self._items: list[Any] = self.store.items(self.saga)
        self._entries = pls.store_entries(self.saga, self.store)

    @property
    def shown(self) -> list[Any]:
        """The items listed, in row order."""
        return self._shown

    def tab_first_stop(self, pane: TabPane) -> Widget | None:
        """The list, not the filter above it: a, e and d act there."""
        found = pane.query(f"#{list_id(self.store)}")
        return found.first() if found else super().tab_first_stop(pane)

    def _item_list(self) -> SelectableList:
        return self.query_one(f"#{list_id(self.store)}", SelectableList)

    def marked(self) -> list[Any]:
        """The items marked (Space or Ctrl+click) for acting on together:
        the Armarium's books only."""
        rows = self._item_list().checked_data_indexes
        return [self._shown[i] for i in rows if i < len(self._shown)]

    def chosen(self) -> Any | None:
        """The item on the chosen row."""
        row = self._item_list().selected_data_index
        return self._shown[row] if row is not None and row < len(self._shown) else None

    def compose(self) -> ComposeResult:
        with TabbedContent(initial=self.INITIAL_TAB):
            yield self._tab(self.store.heading, TABS[self.store.key], self._store_tab)

    def _store_tab(self) -> ComposeResult:
        store = self.store
        with Vertical(classes="panel-body"):
            yield self.bar
            self._on_refresh(store.section, self._refilter)
            with (
                VerticalScroll(),
                SheetSection(title=self._title(), id=store.section),
            ):
                yield SelectableList(
                    self._rows(),
                    id=list_id(store),
                    # Several books are given one owner, or deleted, at once.
                    multi=store.key == stores.ARMARIUM,
                )
            yield self._panel(store.section, self._details, id="store-details")

    def _title(self) -> str:
        """The store's title with all it holds (the bar counts those
        listed)."""
        return stores.title(self.saga, self.store)

    def _rows(self) -> list[tuple[int | None, str]]:
        if self._items and not self._shown:
            return [(None, f"[dim]{pls.NOTHING_MATCHES}[/]")]
        return stores.grid(self.saga, self.store, self._shown).lines()

    def _details(self) -> str:
        item = self._chosen
        if item is not None and item not in self._shown:
            item = self._chosen = None
        if item is None:
            return stores.details(self.saga, self.store, None)
        holder = stores.holder_fact(self.saga, self.store, item)
        return "\n".join(
            [
                aligned([(holder.label, fact_markup(holder))]),
                "",
                stores.details(self.saga, self.store, item),
            ]
        )

    def _refilter(self) -> None:
        """Re-read the store (after an add, edit, delete or gift) and list
        what matches; the holders and types offered follow what the store
        holds now."""
        self._read()
        self._set_section_title(
            self.query_one(f"#{self.store.section}", SheetSection), self._title()
        )
        self.bar.offer()

    def _list(self, shown: list[Choice]) -> None:
        """List the items of the entries `shown` (the chosen item stays
        chosen while it is listed)."""
        self._shown = [self._items[entry.value] for entry in shown]
        try:
            rows = self._item_list()
        except NoMatches:
            return
        chosen = self._chosen
        rows.set_rows(self._rows())
        if chosen is not None and chosen in self._shown:
            rows.select_data_index(self._shown.index(chosen))

    def choose(self, item_id: str) -> bool:
        """Choose the row of the item `item_id` (Find), clearing the search
        and the filters when they hide it; False when the store has no such
        item."""
        found = next((item for item in self._items if item.id == item_id), None)
        if found is None:
            return False
        # Chosen first: the list drawn again when the cleared search and
        # filters post their changes keeps it.
        self._chosen = found
        if found not in self._shown:
            self.query_one("#store-search", Input).value = ""
            self.bar.row.clear()
            self.bar.refilter()
        return self._item_list().select_data_index(self._shown.index(found))

    def on_selectable_list_chosen(self, event: SelectableList.Chosen) -> None:
        if event.selectable_list.id != list_id(self.store):
            return
        event.stop()
        index = event.data_index
        self._chosen = self._shown[index] if 0 <= index < len(self._shown) else None
        self.query_one("#store-details", Static).update(self._details())
