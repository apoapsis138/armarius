"""The list views in the workspace's detail pane: books (and Lab Texts),
House Rules, players and the saga's spells."""

from __future__ import annotations

from collections.abc import Callable

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.css.query import NoMatches
from textual.widgets import (
    Checkbox,
    Collapsible,
    Static,
)

from .... import books as bk
from .... import house_rules as hr
from .... import lab_texts as lt
from .... import library_holding as lh
from .... import page_lists as pls
from .... import players as pl
from .... import sessions as ss
from .... import spells as spl
from ....boon_hook_text import counted
from ....commands import Choice
from ....models import (
    Book,
    Character,
    Player,
    Saga,
    Spell,
)
from ....sections import (
    HOUSE_RULES_SECTION,
    PLAYERS_SECTION,
    SESSIONS_SECTION,
    SPELL_SECTION,
)
from ....sections import LIBRARY_SUBJECTS_SECTION as SUBJECTS_SECTION
from ..filter_row import PageListBar
from ..widgets import (
    DETAILS_PANEL_MAX_HEIGHT,
    DETAILS_PANEL_MIN_HEIGHT,
    DetailsPanel,
    SelectableList,
    SheetSection,
    TableHeader,
    TwoColumns,
)

#: Rows a docked book list keeps however short the screen (see
#: _fit_panel); and what its section takes besides the rows: its title,
#: padding and column header.
BOOK_LIST_MIN_ROWS = 5
_BOOK_SECTION_CHROME = 5


class BookListView(Vertical):
    """A list of books (the standard selectable list, under a column header)
    with a details panel for the chosen one.

    `books` is called whenever the list is (re)built, so it always reflects
    the saga: the covenant Library tab passes "every book in the covenant", a
    laboratory or character its own books, the saga's Unassigned Books node
    the books with no owner. Docked (Library tab, Unassigned Books), the
    list stretches down to its details panel docked below it (the Library
    tab adds a read-only Summary above it). Inline (a character's or
    laboratory's Inventory tab) it's just a section with no panel of its
    own: Chosen bubbles up to the sheet, which shows the book in the tab's
    shared panel, and `group` shares one choice with the tab's other lists.
    """

    DEFAULT_CSS = """
    BookListView {
        height: auto;
    }

    BookListView.docked {
        height: 1fr;
    }

    BookListView .books-body {
        height: 1fr;
    }

    /* Docked, the book list fills the space down to the details panel. */
    BookListView.docked .books-section {
        height: 1fr;
    }

    BookListView.docked .books-section.-collapsed {
        height: auto;
    }

    BookListView.docked .books-section > Contents {
        height: 1fr;
    }

    BookListView.docked SelectableList,
    BookListView.docked SelectableList:focus {
        height: 1fr;
        max-height: 100%;
    }

    /* A row narrower than its columns is cut short, not wrapped onto a
       second line: one book, one row. */
    BookListView SelectableList, BookListView .books-header {
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }

    """

    def __init__(
        self,
        saga: Saga,
        books: Callable[[], list[Book]],
        *,
        section_id: str,
        title: str = "Books",
        summary: bool = False,
        docked: bool = True,
        group: str | None = None,
        research: Callable[[], str] | None = None,
        subjects: Callable[[], list[lh.Holding]] | None = None,
    ) -> None:
        """`research`: the Summary's Research count (plain text, "" for
        none), for a covenant's library; `subjects`: its Library by subject
        (library_holding.holdings), listed in a By subject section, worked
        out only while that section is open."""
        super().__init__(classes="docked" if docked else "")
        self.group = group
        self._research = research
        self._subjects_source = subjects
        #: The Library's view (library_holding.library_view): which of Books
        #: and By subject is open, read once here.
        self._view = lh.library_view() if subjects else lh.SHELVES
        self._subjects: list[lh.Holding] = (
            subjects() if subjects and self._view == lh.SUBJECTS else []
        )
        self.saga = saga
        self._books_source = books
        self.section_id = section_id
        self.title_text = title
        self.summary = summary
        self.docked = docked
        #: Grouped: the books of one codex are listed together.
        self._books: list[Book] = bk.grouped(saga, books())
        #: Width of the Subject column, fitted to the list (see on_resize).
        self._subject_cols = bk.SUBJECT_MIN_WIDTH

    def index_of(self, book_id: str) -> int | None:
        """The data index of the book `book_id`'s row, None when it isn't
        listed."""
        return next((n for n, b in enumerate(self._books) if b.id == book_id), None)

    def _summary(self) -> tuple[str, str]:
        research = self._research() if self._research else ""
        return bk.summary_texts(self._books, self.saga, research=research)

    def _title(self, checked: int = 0) -> str:
        title = counted(self.title_text, len(self._books))
        return title + (f" - {checked} marked" if checked else "")

    def _rows(self) -> list[tuple[int, str]]:
        return [
            (i, bk.row_label(self.saga, b, self._subject_cols))
            for i, b in enumerate(self._books)
        ]

    def _header(self) -> str:
        # Two more columns than the header's own indent: the check mark.
        return "  " + bk.table_header(self._subject_cols)

    def on_resize(self) -> None:
        """Give the Subject column whatever room the list has, and keep
        rows for the list on a short screen."""
        self._fit_panel()
        # The section's padding, then the check mark and selector (4 chars).
        cols = bk.subject_width(self.size.width - 4 - 4)
        if cols == self._subject_cols:
            return
        self._subject_cols = cols
        try:
            self.query_one(".books-header", Static).update(self._header())
            self._list().relabel([label for _, label in self._rows()])
        except NoMatches:
            return

    def _list(self) -> SelectableList:
        """The books' own list (a covenant's Library also lists subjects)."""
        return self.query_one(f"#{self.section_id}-list", SelectableList)

    def _subject_rows(self) -> list[tuple[int | None, str]]:
        return [(i, lh.subject_label(h)) for i, h in enumerate(self._subjects)]

    def selected_subject(self) -> lh.Holding | None:
        """The subject chosen in the By subject list, if any."""
        try:
            index = self.query_one(
                f"#{SUBJECTS_SECTION}-list", SelectableList
            ).selected_data_index
        except NoMatches:
            return None
        if index is None or index >= len(self._subjects):
            return None
        return self._subjects[index]

    def _fit_panel(self) -> None:
        """On a short screen the details panel gives up rows (its text
        scrolls) so the list keeps BOOK_LIST_MIN_ROWS of them: the panel
        grows to fit its text, up to DETAILS_PANEL_MAX_HEIGHT, and below it
        a big Summary left the list none."""
        if not self.docked:
            return
        try:
            panel = self.query_one(DetailsPanel)
            summary = (
                self.query_one("#section-lib-summary").outer_size.height
                if self.summary
                else 0
            )
        except NoMatches:
            return
        spare = self.size.height - summary - _BOOK_SECTION_CHROME - BOOK_LIST_MIN_ROWS
        # The panel's top margin is outside its height.
        cap = max(DETAILS_PANEL_MIN_HEIGHT, min(DETAILS_PANEL_MAX_HEIGHT, spare - 1))
        panel.styles.max_height = cap

    def _above_list(self) -> ComposeResult:
        """What the section shows over its column header (Lab Texts' search
        and filters): nothing."""
        yield from ()

    def _book_list(self) -> ComposeResult:
        # Closed while a covenant's Library shows its subjects instead.
        with SheetSection(
            title=self._title(),
            id=self.section_id,
            classes="books-section",
            collapsed=self._view == lh.SUBJECTS,
        ):
            yield from self._above_list()
            yield TableHeader(self._header(), classes="books-header")
            yield SelectableList(
                self._rows(), id=f"{self.section_id}-list", multi=True, group=self.group
            )

    def compose(self) -> ComposeResult:
        if not self.docked:
            yield from self._book_list()
            return
        with Vertical(classes="books-body"):
            if self.summary:
                left, right = self._summary()
                with (
                    SheetSection(title="Summary", id="section-lib-summary"),
                    TwoColumns(id="lib-summary-body", text=True),
                ):
                    yield Static(left, id="lib-summary-left")
                    yield Static(right, id="lib-summary-right")
            yield from self._book_list()
            if self._subjects_source is not None:
                # Under Books, which it takes turns with: one open at a time,
                # as last shown (library_holding.library_view).
                with SheetSection(
                    title="By subject",
                    id=SUBJECTS_SECTION,
                    classes="books-section",
                    collapsed=self._view != lh.SUBJECTS,
                ):
                    yield TableHeader(lh.subject_header(), classes="subjects-header")
                    yield SelectableList(
                        self._subject_rows(), id=f"{SUBJECTS_SECTION}-list"
                    )
        yield DetailsPanel(bk.detail_text(self.saga, None), text_classes="books-panel")

    @property
    def books(self) -> list[Book]:
        """The books listed, in row order."""
        return self._books

    def checked_books(self) -> list[Book]:
        """The books marked (Space / Ctrl+click) for acting on together."""
        try:
            indexes = self._list().checked_data_indexes
        except NoMatches:
            return []
        return [self._books[i] for i in indexes if i < len(self._books)]

    def on_collapsible_expanded(self, event: Collapsible.Expanded) -> None:
        """Books and By subject take turns: opening one closes the other,
        and the Library opens on it next time, as on the desktop."""
        if self._subjects_source is None:
            return
        opened = event.collapsible.id
        if opened not in (SUBJECTS_SECTION, self.section_id):
            return
        other = self.section_id if opened == SUBJECTS_SECTION else SUBJECTS_SECTION
        self.query_one(f"#{other}", Collapsible).collapsed = True
        self._view = lh.SUBJECTS if opened == SUBJECTS_SECTION else lh.SHELVES
        lh.remember_library_view(self._view)
        if self._view == lh.SUBJECTS:
            self._refresh_subjects()

    def _refresh_subjects(self) -> None:
        """Work out the subjects again and list them."""
        assert self._subjects_source is not None
        self._subjects = self._subjects_source()
        self.query_one(f"#{SUBJECTS_SECTION}-list", SelectableList).set_rows(
            self._subject_rows()
        )

    def on_selectable_list_checked(self, event: SelectableList.Checked) -> None:
        event.stop()
        section = self.query_one(f"#{self.section_id}", Collapsible)
        section.title = self._title(len(self.checked_books()))

    def selected_book(self) -> Book | None:
        index = self._list().selected_data_index
        return (
            self._books[index]
            if index is not None and index < len(self._books)
            else None
        )

    def on_selectable_list_chosen(self, event: SelectableList.Chosen) -> None:
        if not self.docked:
            return  # the sheet shows it
        event.stop()
        if event.selectable_list.id == f"{SUBJECTS_SECTION}-list":
            holding = self.selected_subject()
            if holding is not None:
                self.query_one(".books-panel", Static).update(
                    bk.subject_detail_text(self.saga, holding)
                )
            return
        book = (
            self._books[event.data_index]
            if event.data_index < len(self._books)
            else None
        )
        self.query_one(".books-panel", Static).update(bk.detail_text(self.saga, book))

    def rebuild(self) -> None:
        """Re-read the books (an edit can add one, remove one or move it to
        another owner's list) and re-render; the chosen book stays chosen if
        it's still listed, with its panel refreshed."""
        try:
            chosen = self.selected_book()
            self._books = bk.grouped(self.saga, self._books_source())
            self.query_one(f"#{self.section_id}", Collapsible).title = self._title()
            if self.summary:
                left, right = self._summary()
                self.query_one("#lib-summary-left", Static).update(left)
                self.query_one("#lib-summary-right", Static).update(right)
            if self._subjects_source is not None and self._view == lh.SUBJECTS:
                self._refresh_subjects()  # worked out again only while shown
            rows = self._list()
            rows.set_rows(self._rows())
            if chosen is not None and any(b is chosen for b in self._books):
                # Posts Chosen, which refreshes the panel.
                rows.highlighted = next(
                    i for i, b in enumerate(self._books) if b is chosen
                )
            elif self.docked:
                self.query_one(".books-panel", Static).update(
                    bk.detail_text(self.saga, None)
                )
        except NoMatches:
            return  # the sheet is being replaced


class HouseRulesView(Vertical):
    """The saga's House Rules: its user-made Virtues, Flaws,
    Boons and Hooks in one list, stretching down to the details panel of
    the chosen one."""

    DEFAULT_CSS = """
    HouseRulesView {
        height: 1fr;
    }

    HouseRulesView .house-rules-body {
        height: 1fr;
    }
    """

    def __init__(self, saga: Saga) -> None:
        super().__init__()
        self.saga = saga
        self._entries = hr.all_entries(saga)

    def _title(self) -> str:
        return counted("House Rules", len(self._entries))

    def _rows(self) -> list[tuple[int, str]]:
        return [
            (i, hr.row_label(kind, entry))
            for i, (kind, entry) in enumerate(self._entries)
        ]

    def compose(self) -> ComposeResult:
        with (
            Vertical(classes="house-rules-body"),
            SheetSection(title=self._title(), id=HOUSE_RULES_SECTION),
        ):
            yield TableHeader("  " + hr.table_header())
            yield SelectableList(self._rows(), id="house-rules-list")
        yield DetailsPanel(hr.detail_text(self.saga, None), id="house-rules-panel")

    def selected_entry(self) -> tuple[str, hr.Entry] | None:
        index = self.query_one("#house-rules-list", SelectableList).selected_data_index
        if index is None or index >= len(self._entries):
            return None
        return self._entries[index]

    @property
    def entries(self) -> list[tuple[str, hr.Entry]]:
        return self._entries

    def on_selectable_list_chosen(self, event: SelectableList.Chosen) -> None:
        event.stop()
        chosen = (
            self._entries[event.data_index]
            if event.data_index < len(self._entries)
            else None
        )
        self.query_one("#house-rules-panel", Static).update(
            hr.detail_text(self.saga, chosen)
        )

    def rebuild(self) -> None:
        """Re-read the entries after an add, edit or delete."""
        try:
            self._entries = hr.all_entries(self.saga)
            self.query_one(f"#{HOUSE_RULES_SECTION}", Collapsible).title = self._title()
            self.query_one("#house-rules-list", SelectableList).set_rows(self._rows())
            self.query_one("#house-rules-panel", Static).update(
                hr.detail_text(self.saga, None)
            )
        except NoMatches:
            return  # the view is being replaced


class PlayersView(Vertical):
    """Who can sign in to the saga from a browser, in one list
    stretching down to the details panel of the chosen player."""

    DEFAULT_CSS = """
    PlayersView {
        height: 1fr;
    }

    PlayersView .players-body {
        height: 1fr;
    }
    """

    def __init__(self, saga: Saga) -> None:
        super().__init__()
        self.saga = saga

    def _title(self) -> str:
        return counted("Players", len(self.saga.players))

    def _rows(self) -> list[tuple[int, str]]:
        return [(i, pl.row_label(p)) for i, p in enumerate(self.saga.players)]

    def compose(self) -> ComposeResult:
        with (
            Vertical(classes="players-body"),
            SheetSection(title=self._title(), id=PLAYERS_SECTION),
        ):
            yield TableHeader("  " + pl.table_header())
            yield SelectableList(self._rows(), id="players-list")
        yield DetailsPanel(pl.detail_text(self.saga, None), id="players-panel")

    def selected_player(self) -> Player | None:
        index = self.query_one("#players-list", SelectableList).selected_data_index
        if index is None or index >= len(self.saga.players):
            return None
        return self.saga.players[index]

    def on_selectable_list_chosen(self, event: SelectableList.Chosen) -> None:
        event.stop()
        players = self.saga.players
        chosen = players[event.data_index] if event.data_index < len(players) else None
        self.query_one("#players-panel", Static).update(
            pl.detail_text(self.saga, chosen)
        )

    def rebuild(self) -> None:
        """Re-read the players after an add, edit or delete."""
        try:
            self.query_one(f"#{PLAYERS_SECTION}", Collapsible).title = self._title()
            self.query_one("#players-list", SelectableList).set_rows(self._rows())
            self.query_one("#players-panel", Static).update(
                pl.detail_text(self.saga, None)
            )
        except NoMatches:
            return  # the view is being replaced


class SessionsView(Vertical):
    """The evenings of play, planned (soonest first) then played (newest
    first), in one list stretching down to the chosen Session's details."""

    DEFAULT_CSS = """
    SessionsView {
        height: 1fr;
    }

    SessionsView .sessions-body {
        height: 1fr;
    }
    """

    def __init__(self, saga: Saga) -> None:
        super().__init__()
        self.saga = saga

    def _title(self) -> str:
        return counted("Sessions", len(self.saga.sessions))

    def _rows(self) -> list[tuple[int, str]]:
        return [
            (i, ss.row_label(self.saga, s))
            for i, s in enumerate(ss.in_order(self.saga))
        ]

    def compose(self) -> ComposeResult:
        with (
            Vertical(classes="sessions-body"),
            SheetSection(title=self._title(), id=SESSIONS_SECTION),
        ):
            yield TableHeader("  " + ss.table_header())
            yield SelectableList(self._rows(), id="sessions-list")
        yield DetailsPanel(ss.detail_text(self.saga, None), id="sessions-panel")

    def on_selectable_list_chosen(self, event: SelectableList.Chosen) -> None:
        event.stop()
        shown = ss.in_order(self.saga)
        chosen = shown[event.data_index] if event.data_index < len(shown) else None
        self.query_one("#sessions-panel", Static).update(
            ss.detail_text(self.saga, chosen)
        )

    def rebuild(self) -> None:
        """Re-read the Sessions after an add, edit or delete."""
        try:
            self.query_one(f"#{SESSIONS_SECTION}", Collapsible).title = self._title()
            self.query_one("#sessions-list", SelectableList).set_rows(self._rows())
            self.query_one("#sessions-panel", Static).update(
                ss.detail_text(self.saga, None)
            )
        except NoMatches:
            return  # the view is being replaced


class LabTextListView(BookListView):
    """A laboratory's Lab Texts database: the book list with the
    Lab Texts' own columns (lab_texts.table_header), under its search and
    filters (page_lists, kept for the next launch), read for one reader,
    the laboratory's owner (`reader`, called as the list is built). Always
    inline: the sheet's shared panel shows the chosen text."""

    def __init__(
        self,
        saga: Saga,
        books: Callable[[], list[Book]],
        reader: Callable[[], Character | None],
        *,
        section_id: str,
        group: str | None = None,
    ) -> None:
        self._all_texts = books
        self._reader = reader
        #: The entries the bar has just matched, while it lists them.
        self._matched: list[Choice] | None = None
        self.bar = PageListBar(
            pls.LAB_TEXTS,
            lambda: pls.lab_text_entries(saga, reader(), books()),
            self._list_matching,
            prefix="lab-text",
        )
        super().__init__(
            saga,
            self._shown,
            section_id=section_id,
            title="Lab Texts",
            docked=False,
            group=group,
        )
        self._layout = lt.Columns()

    @property
    def reader(self) -> Character | None:
        return self._reader()

    def _shown(self) -> list[Book]:
        """The texts the search and the filters let through."""
        texts = self._all_texts()
        matched = self.bar.matching() if self._matched is None else self._matched
        return [texts[entry.value] for entry in matched]

    def _list_matching(self, shown: list[Choice]) -> None:
        """List the texts of the entries the bar matched (not matching
        them again)."""
        self._matched = shown
        try:
            super().rebuild()
        finally:
            self._matched = None

    def _above_list(self) -> ComposeResult:
        yield self.bar

    def rebuild(self) -> None:
        """List the texts again (after a book edit, or the owner changed):
        the filters offer the values the texts have now, and the bar counts
        them."""
        if self.bar.is_mounted:
            self.bar.offer()
        else:
            super().rebuild()

    def _title(self, checked: int = 0) -> str:
        """Every text the lab holds (the bar counts those listed)."""
        title = counted(self.title_text, len(self._all_texts()))
        return title + (f" - {checked} marked" if checked else "")

    def _rows(self) -> list[tuple[int | None, str]]:
        if not self._books and self._all_texts():
            return [(None, f"[dim]{pls.NOTHING_MATCHES}[/]")]
        reader = self._reader()
        return [
            (i, lt.row_label(self.saga, reader, b, self._layout))
            for i, b in enumerate(self._books)
        ]

    def _header(self) -> str:
        return "  " + lt.table_header(self._layout)

    def on_resize(self) -> None:
        """Give the Name column whatever room the list has (and the Sigil
        column only where it fits)."""
        layout = lt.columns(self.size.width - 4 - 4)
        if layout == self._layout:
            return
        self._layout = layout
        try:
            self.query_one(".books-header", Static).update(self._header())
            self.query_one(SelectableList).relabel([label for _, label in self._rows()])
        except NoMatches:
            return

    def detail_text(self, index: int | None) -> str:
        book = (
            self._books[index]
            if index is not None and index < len(self._books)
            else None
        )
        return lt.detail_text(self.saga, self._reader(), book)


class SpellListView(Vertical):
    """The saga's Spells view: the filter row of the spells catalog's filters
    (page_lists, as Add a spell offers them; they come back as last
    chosen), the list of spells (the catalog plus the saga's own) stretching
    down to a scrolling details panel. The search looks in names and
    descriptions (every word must match); Show everything adds the spells
    the saga leaves out, each row saying so.
    """

    DEFAULT_CSS = """
    SpellListView {
        height: 1fr;
    }

    /* The list and the panel share the height 2:1, so both stay usable on
       a small terminal. */
    SpellListView #section-spells {
        height: 2fr;
    }

    SpellListView #section-spells.-collapsed {
        height: auto;
    }

    SpellListView #section-spells > Contents {
        height: 1fr;
    }

    SpellListView SelectableList,
    SpellListView SelectableList:focus {
        height: 1fr;
        max-height: 100%;
    }

    """

    def __init__(self, saga: Saga) -> None:
        super().__init__()
        self.saga = saga
        self._read()
        self._shown: list[Spell] = []
        self._everything = Checkbox(
            "Show everything", id="spell-everything", compact=True
        )
        self._everything.tooltip = (
            "Also list the spells from books not in play or hidden in this saga."
        )
        self.bar = PageListBar(
            pls.SAGA_CONTENT_SPELLS,
            self._listed,
            self._list,
            prefix="spell",
            beside=[self._everything],
            everything=lambda: self._entries,
        )
        self._match()

    def _match(self) -> None:
        """The spells the bar lets through, before it is drawn."""
        self._shown = [self._all[e.value] for e in self.bar.matching()]

    def _read(self) -> None:
        """Read the spells again (after an edit, or the books in play
        changed): each one's entry and why the saga leaves it out."""
        self._all: list[Spell] = spl.all_spells(self.saga)
        self._entries = pls.spell_entries(self.saga, self._all)
        self._left_out = pls.left_out(self.saga, self._all)

    def _listed(self) -> list[Choice]:
        """The spells' entries listed: those in play, and with Show
        everything those the saga leaves out too."""
        return pls.listed(self._entries, self._left_out, self._everything.value)

    def compose(self) -> ComposeResult:
        yield self.bar
        with SheetSection(title="Spells", id=SPELL_SECTION):
            yield TableHeader(spl.table_header())
            yield SelectableList(self._rows(), id="spell-list")
        yield DetailsPanel(spl.detail_text(self.saga, None), id="spell-panel-text")

    def _rows(self) -> list[tuple[int, str]]:
        return [(i, spl.row_label(self.saga, s)) for i, s in enumerate(self._shown)]

    @property
    def shown(self) -> list[Spell]:
        """The spells listed, in row order (after the filters)."""
        return self._shown

    def selected_spell(self) -> Spell | None:
        index = self.query_one("#spell-list", SelectableList).selected_data_index
        return (
            self._shown[index]
            if index is not None and index < len(self._shown)
            else None
        )

    def refilter(self) -> None:
        """Read the spells again (after an edit) and list those that match;
        the chosen spell stays chosen if it's still listed. The filters
        offer the values the spells have now (the saga's first own spell
        adds its Book); before the bar is drawn, those it will list."""
        self._read()
        if self.bar.is_mounted:
            self.bar.offer()
        else:
            self._match()

    def _list(self, shown: list[Choice]) -> None:
        try:
            rows = self.query_one("#spell-list", SelectableList)
        except NoMatches:
            return
        chosen = self.selected_spell()
        self._shown = [self._all[entry.value] for entry in shown]
        rows.set_rows(self._rows())
        position = next((i for i, sp in enumerate(self._shown) if sp is chosen), None)
        if position is not None:
            rows.highlighted = position  # posts Chosen -> refreshes the panel
        else:
            self._show(None)

    def _show(self, spell: Spell | None) -> None:
        self.query_one("#spell-panel-text", Static).update(
            spl.detail_text(self.saga, spell)
        )

    def on_checkbox_changed(self, event: Checkbox.Changed) -> None:
        if event.checkbox is self._everything:
            event.stop()
            self.bar.show_everything(event.value)

    def on_selectable_list_chosen(self, event: SelectableList.Chosen) -> None:
        event.stop()
        index = event.data_index
        self._show(self._shown[index] if index < len(self._shown) else None)
