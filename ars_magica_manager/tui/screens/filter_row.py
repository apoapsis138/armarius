"""The terminal's filter row, built from the core's declaration of a list's
filters (catalog_filters) as the desktop's bar is (gui/filter_bar.py): a
facet as a drop-down, a level range as From and To, a tick as a check
box, and under them Clear filters and the count. A picker (ChooseScreen)
and a page list (PageListBar) both use it.

Its widgets' ids start with the `prefix` it is given ("choose": the row
`#choose-filters`, a filter `#choose-filter-1`, a range's ends
`#choose-filter-2-from`/`-to`, `#choose-clear` and `#choose-count`).
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from typing import Any

from rich.console import Console, ConsoleOptions, RenderResult
from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.css.query import NoMatches
from textual.message import Message
from textual.widgets import Button, Checkbox, Input, Label, Select, Static
from textual.widgets._select import SelectCurrent

from ... import page_lists as pls
from ...catalog_filters import (
    Facet,
    Filter,
    LevelRange,
    Tick,
    clamp_level,
    count,
    cut_label,
    problem,
)
from ...commands import Choice, Waiting, blank, facet_options, search_prompt
from ...markup import escape
from ...page_lists import PageList
from .widgets import FILTER_BAR_CLASS

#: The columns a compact drop-down takes besides its words: a space either
#: side and the arrow.
SELECT_CHROME = 4


class _CutLabel:
    """A drop-down's chosen words, cut to the width they are drawn at
    (cut_label), so the start and a clashing "(2)" both show."""

    def __init__(self, words: str) -> None:
        self.words = words

    def __rich_console__(
        self, console: Console, options: ConsoleOptions
    ) -> RenderResult:
        yield Text(cut_label(self.words, options.max_width), no_wrap=True)

    def __str__(self) -> str:
        return self.words


class FilterSelect(Select[str]):
    """A filter's drop-down, given each value's words unescaped: closed,
    it shows the value chosen cut to fit (_CutLabel); open, its list
    keeps them whole."""

    def __init__(self, options: Sequence[tuple[str, str]], **kwargs: Any) -> None:
        self._words = {value: words for words, value in options}
        super().__init__([(escape(words), v) for words, v in options], **kwargs)

    def offer(self, options: Sequence[tuple[str, str]]) -> None:
        """Offer `options` as (words, value) instead (Select.set_options)."""
        self._words = {value: words for words, value in options}
        self.set_options([(escape(words), v) for words, v in options])

    def watch_value(self, value: object) -> None:
        # After Select's own watcher has put the whole words in.
        if not isinstance(value, str) or value not in self._words:
            return
        try:
            label = self.query_one(SelectCurrent).query_one("#label", Static)
        except NoMatches:
            return
        label.update(_CutLabel(self._words[value]))


class FilterRow(Vertical):
    """`filters` over `choices`, each starting at what `chosen` wants (its
    blank: any). Posts FilterRow.Changed whenever a filter changes;
    `chosen` holds what each filter wants, by name."""

    DEFAULT_CSS = """
    FilterRow {
        height: auto;
    }

    FilterRow .filter-controls {
        width: 1fr;
        height: 1;
    }

    /* A drop-down gives up width where the row is narrow (a sheet beside
       the tree at 120 columns), so the last one stays on screen, but never
       so much that its "Any Technique" is cut (its min-width, in compose). */
    FilterRow .filter-controls Select {
        width: 1fr;
        max-width: 17;
        margin-right: 1;
    }

    /* A level from 0 to 100, and "from" before one is typed (no padding,
       in compose), or the row's last drop-down runs off a sheet at 120
       columns. */
    FilterRow .filter-controls Input {
        width: 4;
        margin-right: 1;
    }

    FilterRow .filter-controls Label, FilterRow .filter-controls Checkbox {
        margin-right: 1;
    }

    /* A drop-down, a box and a button each draw their words one cell in;
       Level does too, so it lines up with the search when the drop-downs
       before it are hidden. */
    FilterRow .filter-controls Label {
        padding-left: 1;
    }

    FilterRow .filter-count-row {
        width: 1fr;
        height: 1;
        margin-bottom: 1;
    }

    FilterRow .filter-count {
        width: 1fr;
        text-align: right;
        color: $text-muted;
    }
    """

    class Changed(Message):
        """A filter of the row changed (or Clear filters set them all to
        any: `cleared`)."""

        def __init__(self, row: FilterRow, cleared: bool = False) -> None:
            super().__init__()
            self.row = row
            self.cleared = cleared

    def __init__(
        self,
        filters: Sequence[Filter],
        choices: Sequence[Choice],
        *,
        prefix: str,
        chosen: dict[str, Any] | None = None,
    ) -> None:
        super().__init__()
        self.filters = tuple(filters)
        self.prefix = prefix
        self._choices = list(choices)
        #: What each filter wants, by name (its blank: any); a hidden
        #: facet's (Facet.shows) is any from the start, as a page list
        #: fills its list before the row is drawn.
        self.chosen: dict[str, Any] = blank(self.filters) | (chosen or {})
        for each in self.filters:
            if isinstance(each, Facet) and not self._shows(each):
                self.chosen[each.name] = None

    def compose(self) -> ComposeResult:
        with Horizontal(id=f"{self.prefix}-filters", classes="filter-controls"):
            for index, each in enumerate(self.filters):
                key = f"{self.prefix}-filter-{index}"
                wanted = self.chosen[each.name]
                if isinstance(each, Facet):
                    values = facet_options(each, self._choices)
                    # The value is given here, not set afterwards: set
                    # before the Select is drawn, it shows "Any Form".
                    # A blank isn't a value it takes, so it is left out.
                    kept = (
                        {"value": wanted}
                        if wanted in (v for _words, v in values)
                        else {}
                    )
                    select = FilterSelect(
                        values,
                        prompt=each.prompt,
                        id=key,
                        compact=True,
                        **kept,
                    )
                    # Never narrower than its "Any …" whole.
                    select.styles.min_width = len(each.prompt) + SELECT_CHROME
                    # One value or none narrows nothing (Facet.shows):
                    # hidden.
                    select.display = each.shows([v for _words, v in values])
                    yield select
                elif isinstance(each, LevelRange):
                    yield Label(each.name)
                    for end, typed in zip(("from", "to"), wanted, strict=True):
                        box = Input(
                            "" if typed is None else str(typed),
                            placeholder=end,
                            type="integer",
                            id=f"{key}-{end}",
                            compact=True,
                        )
                        # Every column for the words: the app's padding
                        # for a compact box would leave "fr".
                        box.styles.padding = 0
                        yield box
                elif isinstance(each, Tick):
                    yield Checkbox(each.name, bool(wanted), id=key, compact=True)
        # Clear filters and the count share the line under the row, which
        # a spell picker's five filters fill at 120 columns.
        with Horizontal(id=f"{self.prefix}-count-row", classes="filter-count-row"):
            clear = Button("Clear filters", id=f"{self.prefix}-clear", compact=True)
            clear.display = self._any_shown()
            yield clear
            yield Static(id=f"{self.prefix}-count", classes="filter-count")

    def _any_shown(self) -> bool:
        """Whether some filter is on show: a range, a tick, or a facet
        offering a choice."""
        return bool(self.shown())

    def _shows(self, each: Facet) -> bool:
        """Whether `each` is on show over the entries now (Facet.shows)."""
        return each.shows(_values(each, self._choices))

    def narrowed(self) -> bool:
        """Whether any filter is set."""
        return any(self.chosen[f.name] != f.blank for f in self.filters)

    def shown(self) -> set[str]:
        """The names of the filters on show (a facet with one value or
        none is left off the row)."""
        return {
            each.name
            for each in self.filters
            if not isinstance(each, Facet) or self._shows(each)
        }

    def show_count(self, shown: int, total: int) -> None:
        """Say how many are listed, or, while the filters chosen have a
        problem (a level range from above its end), the problem."""
        said = problem(self.filters, self.chosen) or count(shown, total)
        self.query_one(f"#{self.prefix}-count", Static).update(said)

    def offer(self, choices: Sequence[Choice]) -> bool:
        """Offer each facet's drop-down the values `choices` have (a
        picker's F3 adding books out of play), keeping what is chosen; a
        facet left with one value is hidden, and one given more shown.
        Whether a value chosen is no longer offered (and so let go)."""
        self._choices = list(choices)
        dropped = False
        with self.prevent(Select.Changed):
            for index, each in enumerate(self.filters):
                if not isinstance(each, Facet):
                    continue
                values = facet_options(each, choices)
                select = self.query_one(f"#{self.prefix}-filter-{index}", FilterSelect)
                offered = [v for _words, v in values]
                select.display = shown = each.shows(offered)
                kept = self.chosen[each.name]
                select.offer(values)
                if shown and kept in offered:
                    select.value = kept
                elif kept is not None:
                    self.chosen[each.name] = None
                    dropped = True
        self.query_one(f"#{self.prefix}-clear", Button).display = self._any_shown()
        return dropped

    def choose(self, wanted: dict[str, str]) -> None:
        """Set each facet named in `wanted` to its value there, where its
        drop-down is on show and offers it; each change is posted as a
        choice is."""
        for index, each in enumerate(self.filters):
            if isinstance(each, Facet) and each.name in wanted and self._shows(each):
                select = self.query_one(f"#{self.prefix}-filter-{index}", Select)
                if wanted[each.name] in _values(each, self._choices):
                    select.value = wanted[each.name]

    def next_value(self) -> None:
        """The first filter's next value, after the last back to any (a
        picker's F2)."""
        first = self.filters[0] if self.filters else None
        if not isinstance(first, Facet):
            return
        offered = _values(first, self._choices)
        if not first.shows(offered):
            return
        values: list[str | None] = [None, *offered]
        now = self.chosen[first.name]
        at = values.index(now) if now in values else 0
        following = values[(at + 1) % len(values)]
        select = self.query_one(f"#{self.prefix}-filter-0", Select)
        if following is None:
            select.clear()
        else:
            select.value = following

    def clear(self) -> None:
        """Every filter back to any; one Changed is posted."""
        with self.prevent(Select.Changed, Checkbox.Changed, Input.Changed):
            for select in self.query(Select).results(Select):
                select.clear()
            for tick in self.query(Checkbox).results(Checkbox):
                tick.value = False
            for typed in self.query(Input).results(Input):
                typed.value = ""
        self.chosen = blank(self.filters)
        self.post_message(self.Changed(self, cleared=True))

    def _filter_at(self, widget_id: str | None) -> tuple[Filter, str] | None:
        """The filter a row widget sets, and which end of a range ("")."""
        index, _, end = (
            (widget_id or "").removeprefix(f"{self.prefix}-filter-").partition("-")
        )
        if not index.isdigit():
            return None
        return self.filters[int(index)], end

    def _set(self, name: str, wanted: Any) -> None:
        if self.chosen[name] != wanted:
            self.chosen[name] = wanted
            self.post_message(self.Changed(self))

    def on_select_changed(self, event: Select.Changed) -> None:
        event.stop()
        found = self._filter_at(event.select.id)
        if found is not None:
            self._set(
                found[0].name, event.value if isinstance(event.value, str) else None
            )

    def on_checkbox_changed(self, event: Checkbox.Changed) -> None:
        event.stop()
        found = self._filter_at(event.checkbox.id)
        if found is not None:
            self._set(found[0].name, event.value)

    def on_input_changed(self, event: Input.Changed) -> None:
        event.stop()
        found = self._filter_at(event.input.id)
        if found is None:
            return
        each, end = found
        low, high = self.chosen[each.name]
        typed = (
            clamp_level(int(event.value)) if event.value.lstrip("-").isdigit() else None
        )
        if typed is not None and str(typed) != event.value:
            # Out of range, shown as the level it is taken as, as the
            # desktop's box won't go past its ends.
            event.input.value = str(typed)
        self._set(each.name, (typed, high) if end == "from" else (low, typed))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == f"{self.prefix}-clear":
            event.stop()
            self.clear()


def _values(each: Facet, choices: Sequence[Choice]) -> list[str]:
    """The values the facet `each` offers over `choices`, in its order."""
    return [value for _words, value in facet_options(each, choices)]


class PageListBar(Vertical):
    """A page list's search box and filter row (page_lists), built from its
    declaration as a picker's row is: whenever the search or a filter
    changes, `show` gets the entries of those `listed` that match, the
    count says how many, and the filters (not the search) are kept for the
    next launch. It starts on the filters last kept. `beside` goes at the
    search box's right (Saga Content's Show everything). `saga_id`, for a
    list the core narrows (the Region's, whose Edit and Delete act on the
    rows shown): the bar starts from the filters and words chosen there
    (page_lists.chosen), so the sheet built again keeps them, and tells
    the core of each change first (page_lists.choose). In a sheet
    section, the section's stop is the list under it, not its search
    (widgets.section_stop).

    Ids start with `prefix`: the search box is `#<prefix>-search`."""

    DEFAULT_CSS = """
    PageListBar {
        height: auto;
        padding: 0 1;
    }

    PageListBar .page-list-search-row {
        height: 1;
        width: 1fr;
        margin-bottom: 1;
    }

    PageListBar .page-list-search-row Input {
        width: 1fr;
        margin-right: 2;
    }
    """

    def __init__(
        self,
        page: PageList,
        listed: Callable[[], Sequence[Choice]],
        show: Callable[[list[Choice]], None],
        *,
        prefix: str,
        beside: Sequence[Any] = (),
        saga_id: str | None = None,
        everything: Callable[[], Sequence[Choice]] | None = None,
    ) -> None:
        super().__init__(classes=FILTER_BAR_CLASS)
        self.page = page
        self.listed = listed
        self._show = show
        self._saga_id = saga_id
        self.prefix = prefix
        self._beside = list(beside)
        #: The search and the filters the list was last shown for.
        self._drawn: tuple[str, dict[str, Any]] | None = None
        entries = listed()
        chosen, self._typed = pls.starting(
            page, saga_id, everything or (lambda: entries)
        )
        #: The values kept for Show everything (commands.Waiting).
        self.waits = Waiting(page.filters)
        self.row = FilterRow(
            page.filters,
            entries,
            prefix=prefix,
            chosen=self.waits.open(chosen, entries),
        )

    def compose(self) -> ComposeResult:
        with Horizontal(classes="page-list-search-row"):
            yield Input(
                self._typed,
                placeholder=search_prompt(self.page.things),
                id=f"{self.prefix}-search",
                compact=True,
            )
            yield from self._beside
        yield self.row

    def on_mount(self) -> None:
        self.refilter()

    def matching(self, entries: Sequence[Choice] | None = None) -> list[Choice]:
        """The entries listed (or `entries`) that match the search and the
        filters; before the bar is drawn, the words it starts with."""
        listed = self.listed() if entries is None else entries
        return pls.matching(self.page, listed, self._words(), self.row.chosen)

    def _words(self) -> str:
        try:
            return self.query_one(f"#{self.prefix}-search", Input).value
        except NoMatches:
            return self._typed

    def refilter(self) -> None:
        """Show the entries that match again (after the search, a filter or
        the list's entries changed)."""
        if self._saga_id is not None:
            pls.choose(self.page, self._saga_id, dict(self.row.chosen), self._words())
        self._drawn = (self._words(), dict(self.row.chosen))
        entries = self.listed()
        shown = self.matching(entries)
        self._show(shown)
        self.row.show_count(len(shown), len(entries))

    def _changed(self) -> None:
        """Show again after the search or a filter changed, unless it is
        what is shown already (show_all's own changes, arriving after it):
        drawn again, the list would let go of the row chosen."""
        if (self._words(), self.row.chosen) != self._drawn:
            self.refilter()

    def offer(self) -> None:
        """Offer the filters the values the entries listed now have (Show
        everything, a spell learnt), then show again; a value no longer
        offered goes back to any, and that is kept (a facet left off the
        row keeps what was saved for it)."""
        before = dict(self.row.chosen)
        self.row.offer(self.listed())
        if self.row.chosen != before:
            self._keep()
        self.refilter()

    def show_everything(self, on: bool) -> None:
        """Show everything ticked (`on`) or cleared: offer the entries
        listed now (offer), then choose the values that waited for it,
        or, cleared, keep waiting each value only its entries offered
        (commands.Waiting)."""
        wanted = self.waits.show_everything(on, dict(self.row.chosen), self.listed())
        self.offer()
        if wanted:
            self.row.choose(wanted)

    def show_all(self) -> None:
        """Empty the search and set every filter to any, kept so, and show
        every entry (Find landing on a row they hide)."""
        self.query_one(f"#{self.prefix}-search", Input).value = ""
        self.row.clear()
        self._keep()
        self.refilter()

    def _keep(self, forgotten: Collection[str] = ()) -> None:
        """Keep the filters chosen for the next launch (page_lists.keep);
        one waiting for Show everything keeps what it had, unless
        `forgotten` (Clear filters let it go)."""
        self.waits.forget_replaced(self.row.chosen)
        pls.keep(
            self.page,
            self.row.chosen,
            self.waits.kept(self.row.shown()) | set(forgotten),
        )

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == f"{self.prefix}-search":
            event.stop()
            self._changed()

    def on_filter_row_changed(self, event: FilterRow.Changed) -> None:
        event.stop()
        # Clear filters lets go of a value waiting for Show everything too.
        self._keep(self.waits.let_go() if event.cleared else ())
        self._changed()
