"""Widgets shared by the screens: the bottom bar, the selectable list, sheet
sections and layout rows, the details panel, and small display helpers."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from typing import Any, ClassVar, Protocol, runtime_checkable

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import (
    Horizontal,
    ScrollableContainer,
    Vertical,
    VerticalScroll,
)
from textual.content import Content
from textual.events import Click, Focus
from textual.message import Message
from textual.screen import Screen
from textual.scroll_view import ScrollView
from textual.widget import Widget
from textual.widgets import (
    Button,
    Collapsible,
    Footer,
    OptionList,
    Static,
)
from textual.widgets._collapsible import CollapsibleTitle
from textual.widgets._footer import FooterKey
from textual.widgets._tabbed_content import ContentTabs
from textual.widgets.option_list import Option

from ... import actions, references, viewing, world
from ...markup import EmptyNote, escape
from ...models import Attitude
from ...references import Fact
from .update import UpdateLine


def _sign_colored(value: float, text: str) -> str:
    """Wraps `text` in Textual markup coloured by the sign of `value`, in
    the active theme's text colours: positive $text-success, negative
    $text-error, zero left plain."""
    if value == 0:
        return text
    colour = "$text-success" if value > 0 else "$text-error"
    return f"[{colour}]{text}[/]"


class ThemeBar(Static):
    """The app's active theme name, at the right end of the row above the
    footer (see BottomBar)."""

    DEFAULT_CSS = """
    ThemeBar {
        width: auto;
        height: 1;
        padding: 0 1;
        color: $text-muted;
    }
    """

    def on_mount(self) -> None:
        self.watch(self.app, "theme", self._show_theme, init=True)

    def _show_theme(self, theme_name: str) -> None:
        self.update(f"Theme: {theme_name.replace('-', ' ').title()}")


class BottomBar(Vertical):
    """Docks a status row directly above the Footer: where focus is (set
    by the screen with set_where()) and, at its right end, the
    ThemeBar.

    Both dock to the same screen edge independently otherwise (Textual's
    dock arrangement doesn't stack same-edge docked siblings -- they'd
    overlap on the same row), so this wraps them in one bottom-docked
    container where Footer's own `dock: bottom` pins it to the container's
    last row and the status row, undocked, takes the row above it in
    normal flow.
    """

    DEFAULT_CSS = """
    BottomBar {
        dock: bottom;
        height: 2;
    }

    BottomBar #status-row {
        width: 1fr;
        height: 1;
    }

    BottomBar #where-bar {
        width: 1fr;
        height: 1;
        padding: 0 1;
    }
    """

    def __init__(
        self, right_actions: Iterable[str] = (), *, update_line: bool = False
    ) -> None:
        super().__init__()
        self._right_actions = frozenset(right_actions)
        self._where = ""
        #: Whether the status row may show the App update notice's short
        #: line (a saga's, once a sitting).
        self._update_line = update_line

    def compose(self) -> ComposeResult:
        with Horizontal(id="status-row"):
            yield Static(id="where-bar")
            if self._update_line:
                yield UpdateLine(id="update-line")
            yield ThemeBar(id="theme-bar")
        yield SplitFooter(self._right_actions)

    @property
    def where(self) -> str:
        """Where focus is, as last set (markup)."""
        return self._where

    def set_where(self, where: str) -> None:
        """Show `where` (markup) as the place focus is."""
        if where != self._where:
            self._where = where
            self.query_one("#where-bar", Static).update(where)


class SplitFooter(Footer):
    """A Footer whose keys for `right_actions` sit at its right end, just
    left of the command palette's ^p, instead of in the row of keys on the
    left (e.g. the saga picker's "? About this App")."""

    DEFAULT_CSS = """
    SplitFooter .footer-spacer {
        width: 1fr;
        height: 1;
    }
    SplitFooter FooterKey.-first-right {
        border-left: vkey $foreground 20%;
    }
    """

    def __init__(self, right_actions: frozenset[str] = frozenset()) -> None:
        super().__init__()
        self._right_actions = right_actions
        #: The keys last composed (see _shown_keys), and whether a rebuild
        #: is already waiting for the next refresh.
        self._shown: tuple[Any, ...] | None = None
        self._rebuild_pending = False
        #: While held (see hold), whether the keys were asked to change.
        self._held = False
        self._asked_while_held = False
        #: How many times the keys were rebuilt (the performance guard tests
        #: count these).
        self.rebuilds = 0

    def on_mount(self) -> None:
        super().on_mount()
        self.app.screen_change_signal.subscribe(self, self._screen_changed)

    def hold(self) -> None:
        """Wait to rebuild until release(): for a change made in several
        steps, such as a tab switch (the old tab hides, losing focus, then a
        tab built on its first visit mounts, then focus moves into it), so
        a slow PC, which refreshes between the steps, rebuilds once too."""
        self._held = True

    def release(self) -> None:
        """End a hold(), rebuilding once if the keys were asked to change."""
        self._held = False
        if self._asked_while_held:
            self._asked_while_held = False
            # Through this Footer's own queue: the caller may be another
            # widget or the app, and compose binds to the one running it.
            self.call_later(self._rebuild_after_refresh)

    def bindings_changed(self, screen: Screen) -> None:
        """Rebuild the keys when they changed -- once per refresh, however
        many times the screen asked (Footer rebuilds on every request, and
        every focus move, tab switch and list row asks)."""
        self._bindings_ready = True
        if not screen.app.app_focus:
            return
        if self.is_attached and screen is self.screen:
            if self._held:
                self._asked_while_held = True
            else:
                self._rebuild_after_refresh()

    @property
    def idle(self) -> bool:
        """Whether no rebuild is held back or waiting to run."""
        return not (self._held or self._asked_while_held or self._rebuild_pending)

    @staticmethod
    def of(screen: Screen) -> SplitFooter | None:
        """`screen`'s SplitFooter, if it has one."""
        return next(iter(screen.query(SplitFooter)), None)

    def _rebuild_after_refresh(self) -> None:
        if self.is_attached and not self._rebuild_pending:
            self._rebuild_pending = self.call_after_refresh(self._rebuild_if_changed)

    def _screen_changed(self, screen: Screen) -> None:
        """Ask again for a rebuild still pending when this Footer's screen
        comes back on top. call_after_refresh runs its callback on the
        screen on top when the Footer handles it, and a screen closed
        before it next idles (a creation worksheet closed at once) drops
        it: _rebuild_pending would stay set and the keys never rebuild."""
        if screen is self.screen and self._rebuild_pending:
            self._rebuild_pending = False
            self._rebuild_after_refresh()

    async def _rebuild_if_changed(self) -> None:
        self._rebuild_pending = False
        if not self.is_attached:
            return
        shown = self._shown_keys()
        if shown == self._shown:
            return
        self._shown = shown
        self.rebuilds += 1
        await self.recompose()

    def _shown_keys(self) -> tuple[Any, ...]:
        """What compose() would show: each shown binding with its state."""
        return tuple(
            (
                key,
                binding.action,
                binding.description,
                binding.group,
                enabled,
                tooltip,
            )
            for key, (_, binding, enabled, tooltip) in (
                self.screen.active_bindings.items()
            )
            if binding.show
        )

    def compose(self) -> ComposeResult:
        right: list[FooterKey] = []
        for widget in super().compose():
            if (
                isinstance(widget, FooterKey)
                and widget.action in self._right_actions
                and not widget.has_class("-grouped")
            ):
                right.append(widget.add_class("-right"))
            else:
                yield widget
        if right:
            # Takes up the free width, pushing the keys after it right; one
            # divider sets the group apart.
            right[0].add_class("-first-right")
            yield Static(classes="footer-spacer")
            yield from right


@runtime_checkable
class OffersAdd(Protocol):
    """A screen that says whether its a key adds to a section."""

    def offers_add(self, section_id: str) -> bool:
        """Whether a adds to `section_id` for whoever is signed in."""
        ...


#: What an empty list outside any section says.
NONE_RECORDED = "[dim](none recorded)[/]"


def _stands_in(rows: Sequence[tuple[int | None, str]]) -> bool:
    """Whether `rows` are no rows at all: none, or only notes standing in
    for them (markup.EmptyNote), not headings or lines of data."""
    return all(isinstance(label, EmptyNote) for _, label in rows)


class SelectableList(OptionList):
    """The standard "selectable list" (see DESIGN.md, UI Conventions): rows
    that each carry a selector -- a dim `○`, or a bold `●` in the theme's
    primary colour on the chosen row -- with at most one row chosen at a
    time.

    Rows are `(data index, label)` pairs: the data index is the entry's
    position in whatever list the sheet keeps its data in (it becomes the
    Option id, so a filtered list still maps back to the true entry), and
    the label is markup -- escape user text with `escape()` first. A list
    with no rows (none, or only notes standing in for them: markup.EmptyNote)
    shows one disabled row: in a section with words for it
    (actions.EMPTY_WORDS) the section's sentence, naming a when the screen
    offers it there (OffersAdd); elsewhere its notes, or "(none recorded)".

    A row with a `None` data index is a **header**: a disabled, unselectable
    separator (bold text, no marker) for sections whose data doesn't split
    cleanly into two side-by-side lists (e.g. Abilities' several categories,
    unlike Virtues/Flaws' two). Headers are skipped by keyboard navigation
    the same way the empty-list placeholder already is.

    Choosing a row (arrow keys or click) moves the marker and posts
    `SelectableList.Chosen(data_index)`; the owning view reacts (fills a
    details panel...). Nothing is chosen until the user picks a row, and
    `set_rows()` clears the choice. Lists given the same `group` (e.g.
    Virtues and Flaws, which share one details panel) have one choice
    between them: choosing a row in one unchooses the others.

    With `multi=True`, rows can also be *checked* for acting on several at
    once: Space (or Ctrl+click) toggles a green check in front of a row,
    independently of the chosen one, and posts `SelectableList.Checked`.
    `set_rows()` clears the checks too.
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("space", "toggle_check", "Mark"),
    ]

    DEFAULT_CSS = """
    SelectableList,
    SelectableList:focus {
        height: auto;
        max-height: 14;
        border: none;
        padding: 0;
        background: transparent;
    }

    /* The marker is the selection indicator: a solid highlight bar would
       swallow it, so the bar is neutralised (normal and focused) and the
       chosen row is just bold. */
    SelectableList > .option-list--option-highlighted,
    SelectableList:focus > .option-list--option-highlighted {
        background: transparent;
        color: $foreground;
        text-style: bold;
    }
    """

    class Chosen(Message):
        """A row was chosen; `data_index` is its entry's data index."""

        def __init__(self, selectable_list: SelectableList, data_index: int) -> None:
            super().__init__()
            self.selectable_list = selectable_list
            self.data_index = data_index

        @property
        def control(self) -> SelectableList:
            return self.selectable_list

    class Moved(Message):
        """The chosen row changed. Unlike Chosen, which the owning view
        handles and stops, this one is for the screen (its where-am-I
        row)."""

    class Checked(Message):
        """The set of checked rows changed (multi lists only)."""

        def __init__(self, selectable_list: SelectableList) -> None:
            super().__init__()
            self.selectable_list = selectable_list

        @property
        def control(self) -> SelectableList:
            return self.selectable_list

    def __init__(
        self,
        rows: Sequence[tuple[int | None, str]] | None = None,
        *,
        id: str | None = None,
        multi: bool = False,
        group: str | None = None,
    ) -> None:
        super().__init__(id=id, compact=True)
        self.multi = multi
        self.group = group
        self._rows: list[tuple[int | None, str]] = []
        self._given: list[tuple[int | None, str]] = []  # as set, before any sentence
        self._marked: int | None = None
        self._checked: set[int] = set()  # list positions
        self._add_rows(rows or [])

    def _prompt(self, position: int) -> str:
        index, label = self._rows[position]
        if index is None:  # header row
            return f"[b]{label}[/]"
        marker = "[$text-primary]●[/]" if position == self._marked else "[dim]○[/]"
        if not self.multi:
            return f"{marker} {label}"
        check = "[$text-success]✔[/]" if position in self._checked else " "
        return f"{check} {marker} {label}"

    def _render_row(self, position: int | None) -> None:
        if position is not None and position < len(self._rows):
            self.replace_option_prompt_at_index(position, self._prompt(position))

    def _add_rows(self, rows: Sequence[tuple[int | None, str]]) -> None:
        # Added after construction on purpose: OptionList(*options)
        # highlights its first row, and nothing should be chosen until the
        # user picks one.
        self._given = list(rows)
        self._rows = list(rows)
        if _stands_in(self._rows):
            # No rows yet: the section's sentence stands in for any note
            # the rows bring.
            sentence = self._section_sentence()
            if sentence is not None or not self._rows:
                self._rows = []
                self.add_option(Option(sentence or NONE_RECORDED, disabled=True))
                return
        self.add_options(
            Option(
                self._prompt(position),
                id=(str(index) if index is not None else None),
                disabled=index is None,
            )
            for position, (index, _) in enumerate(self._rows)
        )

    def _section_sentence(self) -> str | None:
        """What the list says with no rows, from its section's words
        (actions.EMPTY_WORDS): the nearest section around it, else the tab
        it is on. None where that has no words, or before it is mounted and
        knows its section."""
        if not self.is_attached:
            return None
        for widget in self.ancestors:
            if widget.id in actions.EMPTY_WORDS:
                screen = self.screen
                adds = isinstance(screen, OffersAdd) and screen.offers_add(widget.id)
                sentence = actions.empty_sentence(widget.id, "a" if adds else "")
                return f"[$label]{escape(sentence)}[/]"
            if isinstance(widget, Collapsible):
                return None  # its own section has no words: not the tab's
        return None

    def on_mount(self) -> None:
        # Built before it knew its section: with no rows, it says its
        # section's sentence now.
        if _stands_in(self._given):
            self.clear_options()
            self._add_rows(self._given)

    def set_rows(self, rows: Sequence[tuple[int | None, str]]) -> None:
        """Replace all rows (synchronous; nothing is checked afterwards).
        Nothing is chosen either, unless the list has focus: a focused list
        always has a row to act on, so the row at the old position is chosen
        again (the nearest one), or the first when the list had no rows and
        gains some. A focused list whose row another list took keeps none."""
        position = None
        if self.has_focus:
            if self.highlighted is not None:
                position = self.highlighted
            elif not any(index is not None for index, _ in self._rows):
                position = 0
        self.clear_options()
        self._marked = None
        self._checked = set()
        self._add_rows(rows)
        if position is not None:
            self._choose_near(position)
        if self.is_mounted:
            self.screen.refresh_bindings()

    def choose_near(self, position: int) -> None:
        """Choose the row at list position `position`, or the nearest one
        that can be chosen (posts Chosen)."""
        self._choose_near(position)

    def _choose_near(self, position: int) -> None:
        """Choose the row at list position `position`, else the nearest one
        below or above it that can be chosen (headers can't)."""
        count = len(self._rows)
        for candidate in (*range(position, count), *range(count - 1, -1, -1)):
            if 0 <= candidate < count and self._rows[candidate][0] is not None:
                self.highlighted = candidate
                return

    def on_focus(self, event: Focus) -> None:
        # A focused list always has a row to act on: the one
        # chosen before, else the first.
        if self.highlighted is None:
            self._choose_near(0)

    def on_resize(self) -> None:
        # A list that grows or shrinks (a details panel taking rows from
        # it) keeps its chosen row in sight while it has focus.
        if self.has_focus:
            self.scroll_to_highlight()

    def bring_chosen_into_view(self) -> bool:
        """Scroll the chosen row into sight: within the list when the list
        scrolls, and in the tab that scrolls around it (a section low on a
        long tab, or a tab with little room left).
        True once the row is in sight (or nothing scrolls around it)."""
        self.scroll_to_highlight()
        position = self.highlighted
        if position is None:
            return True
        self._update_lines()
        line = self._index_to_line.get(position)
        if line is None:
            return True
        tab = next(
            (
                w
                for w in self.ancestors
                if isinstance(w, ScrollableContainer) and w.max_scroll_y
            ),
            None,
        )
        # The chosen row's screen row, then the least scroll that shows it.
        row = self.region.y + line - round(self.scroll_y)
        if tab is not None and not tab.region.y <= row < tab.region.bottom:
            by = (
                row - tab.region.y
                if row < tab.region.y
                else row - tab.region.bottom + 1
            )
            tab.scroll_to(y=tab.scroll_y + by, animate=False, immediate=True)
            row = self.region.y + line - round(self.scroll_y)
        # In sight: inside the list's own window, and the tab's.
        in_tab = tab is None or tab.region.y <= row < tab.region.bottom
        return in_tab and self.region.y <= row < self.region.bottom

    def relabel(self, labels: list[str]) -> None:
        """New labels for the same rows, in order (e.g. re-laid-out columns);
        the chosen row and any checks stay as they are."""
        if len(labels) != len(self._rows):
            return
        self._rows = [(index, label) for (index, _), label in zip(self._rows, labels)]
        for position in range(len(self._rows)):
            self._render_row(position)

    @property
    def row_count(self) -> int:
        """Number of rows, header rows included."""
        return len(self._rows)

    @property
    def selected_data_index(self) -> int | None:
        """Data index of the chosen row, or None if none is chosen."""
        option = self.highlighted_option
        return int(option.id) if option is not None and option.id else None

    @property
    def chosen_text(self) -> str:
        """The chosen row's first column as plain text ("" with none)."""
        position = self.highlighted
        if position is None or position >= len(self._rows):
            return ""
        plain = Content.from_markup(self._rows[position][1]).plain.strip()
        return re.split(r"\s{2,}", plain, maxsplit=1)[0]

    @property
    def checked_data_indexes(self) -> list[int]:
        """Data indexes of the checked rows, in list order."""
        # Only rows with a data index can be checked (the others are disabled).
        return [
            index
            for p in sorted(self._checked)
            if (index := self._rows[p][0]) is not None
        ]

    def clear_selection(self) -> None:
        """Unchoose everything. Posts no message."""
        self._mark(None)
        self.highlighted = None

    def select_data_index(self, index: int) -> bool:
        """Choose the row whose data index is `index`, as if the user had
        (posts Chosen); False, choosing nothing, if no row has it."""
        for position, (data_index, _) in enumerate(self._rows):
            if data_index == index:
                self.highlighted = position
                return True
        return False

    def _clear_group(self) -> None:
        """Unchoose the other lists in this list's group."""
        if self.group is None:
            return
        for other in self.screen.query(SelectableList):
            if other is not self and other.group == self.group:
                other.clear_selection()

    def _mark(self, row: int | None) -> None:
        """Move the selector marker to list position `row` (None: no marker)."""
        previous = self._marked
        if previous == row:
            return
        self._marked = row
        self._render_row(previous)
        self._render_row(row)

    def toggle_check(self, position: int) -> None:
        """Check or uncheck the row at list position `position`."""
        if not self.multi or not 0 <= position < len(self._rows):
            return
        self._checked ^= {position}
        self._render_row(position)
        self.post_message(self.Checked(self))

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action == "toggle_check":
            return self.multi and bool(self._rows)
        return True

    def action_toggle_check(self) -> None:
        if self.highlighted is not None:
            self.toggle_check(self.highlighted)

    async def _on_click(self, event: Click) -> None:
        if self.multi and event.ctrl:
            clicked = event.style.meta.get("option")
            if clicked is not None:
                event.stop()
                self.toggle_check(clicked)
                return
        await super()._on_click(event)

    def on_option_list_option_highlighted(
        self, event: OptionList.OptionHighlighted
    ) -> None:
        event.stop()
        if event.option.id is None:  # the disabled "(none recorded)" row
            return
        self._mark(event.option_index)
        self._clear_group()
        self.post_message(self.Chosen(self, int(event.option.id)))
        self.post_message(self.Moved())
        # A key can depend on the chosen row (e.g. More on a Charged Item).
        self.screen.refresh_bindings()


class ToggleList(SelectableList):
    """A SelectableList whose chosen row Space turns on or off (e.g. the lab's
    Specializations): it posts `ToggleList.Toggled` and the owner decides
    what that means and how the row then looks. Replaces the multi-select
    "Mark" binding, so a ToggleList is never `multi`."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("space", "toggle_row", "On/Off"),
    ]

    class Toggled(Message):
        """Space on the chosen row; `data_index` is its entry's data index."""

        def __init__(self, toggle_list: ToggleList, data_index: int) -> None:
            super().__init__()
            self.toggle_list = toggle_list
            self.data_index = data_index

        @property
        def control(self) -> ToggleList:
            return self.toggle_list

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action == "toggle_row":
            return self.selected_data_index is not None
        return super().check_action(action, parameters)

    def action_toggle_row(self) -> None:
        index = self.selected_data_index
        if index is not None:
            self.post_message(self.Toggled(self, index))


class SectionTitle(CollapsibleTitle, inherit_bindings=False):
    """A sheet section's title: a CollapsibleTitle without its Enter key.
    Collapsing is the workspace's `c` (or a second click), never a side
    effect of where focus happens to be."""


def section_of(widget: Widget | None) -> Collapsible | None:
    """The sheet section `widget` is in (or is), if any."""
    if widget is None:
        return None
    for ancestor in widget.ancestors_with_self:
        if isinstance(ancestor, Collapsible):
            return ancestor
    return None


def is_stop(widget: Widget) -> bool:
    """Whether Tab can stop on `widget` inside a sheet: a list or a field,
    not a button (the mouse's; its action has a key), a section title (see
    section_stop) or a container that is only focusable to scroll."""
    if not widget.focusable or isinstance(
        widget, (Button, CollapsibleTitle, ContentTabs)
    ):
        return False
    # Lists and trees scroll too (ScrollView is a ScrollableContainer).
    return isinstance(widget, ScrollView) or not isinstance(widget, ScrollableContainer)


#: The class of a list's search and filter row (filter_row.PageListBar):
#: its section's stop is the list under it, so its keys act on a row
#: rather than typing into the search (/ goes to the search).
FILTER_BAR_CLASS = "page-list-bar"


def section_stop(section: Collapsible) -> Widget:
    """Where focus goes when `section` takes it: its first list or field
    (past a filter row) while it's open and has one, else its title."""
    if not section.collapsed:
        stops = [
            widget
            for widget in section.query("*")
            if is_stop(widget) and section_of(widget) is section
        ]
        for widget in stops:
            if not any(a.has_class(FILTER_BAR_CLASS) for a in widget.ancestors):
                return widget
        if stops:
            return stops[0]
    return section.query_one(CollapsibleTitle)


def first_stop(container: Widget) -> Widget | None:
    """The first place Tab would stop inside `container`: its first
    section's stop, or a list or field outside any section (a flat tab)."""
    for widget in container.query("*"):
        if isinstance(widget, Collapsible):
            return section_stop(widget)
        if is_stop(widget):
            return widget
    return None


def sheet_focus_chain(chain: Sequence[Widget]) -> list[Widget]:
    """`chain` (a screen's focus chain) with one stop per sheet section: a section's
    lists and fields, or its title when it has none; never a button, the tab strip or a
    scrolling container."""
    stops: list[Widget] = []
    for widget in chain:
        if isinstance(widget, CollapsibleTitle):
            section = section_of(widget)
            if section is None or section_stop(section) is widget:
                stops.append(widget)
        elif is_stop(widget):
            stops.append(widget)
    return stops


class FocusableSection(Collapsible):
    """What every sheet section shares: a click anywhere in it makes it the
    focused section, so the keys and the Footer follow the mouse."""

    # The focused section stands out by its rule and title, wherever in it
    # focus is (a list's chosen row is only bold).
    DEFAULT_CSS = """
    FocusableSection:focus-within {
        border-top: hkey $primary;
    }

    FocusableSection:focus-within > CollapsibleTitle {
        color: $text-primary;
        text-style: bold;
    }

    FocusableSection > CollapsibleTitle:focus {
        color: $block-cursor-foreground;
    }
    """

    def focus_section(self) -> None:
        """Give the section focus, at its stop (see section_stop)."""
        section_stop(self).focus()

    def on_click(self, event: Click) -> None:
        # Unless the click already focused something inside (a list row),
        # which is focus enough and should keep the arrow keys.
        focused = self.screen.focused
        if focused is None or self not in focused.ancestors_with_self:
            self.focus_section()


class SheetSection(FocusableSection):
    """A sheet section (on every sheet): a Collapsible that starts
    expanded. Textual's own default is collapsed, so every sheet section
    goes through this (project convention: sections are open by default,
    the user can still collapse them).

    A click on the title of a section that isn't the focused one only
    focuses it; a click on the focused section's title collapses or expands
    it. From the keyboard that is the workspace's `c`.

    A section only the storyguide reads (viewing.STORYGUIDE_ONLY, by its
    id) is not shown to anyone else."""

    def __init__(self, *children: Widget, title: str, **kwargs: Any) -> None:
        kwargs.setdefault("collapsed", False)
        super().__init__(*children, title=title, **kwargs)
        if self.id and not viewing.reads(part=self.id):
            self.display = False
        self._title = SectionTitle(
            label=title,
            collapsed_symbol="▶",
            expanded_symbol="▼",
            collapsed=self.collapsed,
        )

    def toggle(self) -> None:
        """Collapse or expand, keeping focus in the section. A collapsed
        section has no chosen row: e and d never act on one out of sight."""
        self.collapsed = not self.collapsed
        if self.collapsed:
            for rows in self.query(SelectableList):
                rows.clear_selection()
        self.focus_section()

    def _on_collapsible_title_toggle(self, event: Message) -> None:
        # A click on the title. prevent_default() keeps Collapsible's own
        # handler from flipping `collapsed` (see PinnedCollapsible).
        event.stop()
        event.prevent_default()
        if getattr(self.screen, "section_before_focus", None) is self:
            self.toggle()
        else:
            self.focus_section()


#: The gap, in columns, between side-by-side lists (sections).
LIST_COLUMN_GAP = 2
#: The gap between side-by-side blocks of text (info panels, totals).
TEXT_COLUMN_GAP = 4


class TwoColumns(Horizontal):
    """A full-width row whose children share it equally, each as tall as its
    content: the side-by-side panels and sections of the sheets. Columns
    are LIST_COLUMN_GAP apart, or TEXT_COLUMN_GAP with `text=True` (blocks
    of text rather than lists) -- set here only, so every sheet matches."""

    DEFAULT_CSS = f"""
    TwoColumns {{
        width: 1fr;
        height: auto;
    }}

    TwoColumns > * {{
        width: 1fr;
        height: auto;
        margin-right: {LIST_COLUMN_GAP};
    }}

    TwoColumns.-text > * {{
        margin-right: {TEXT_COLUMN_GAP};
    }}

    TwoColumns > *:last-child {{
        margin-right: 0;
    }}
    """

    def __init__(self, *children: Widget, text: bool = False, **kwargs: Any) -> None:
        super().__init__(*children, **kwargs)
        self.set_class(text, "-text")


class StackingColumns(Horizontal):
    """A row of columns side by side that stacks them one above the other
    (the `-stacked` class) whenever the row is too narrow for all of them at
    once. Each column is as wide as its content or, with `equal=True`, gets
    an equal share of the row (like TwoColumns) -- then it stacks as soon as
    any column's content is wider than its share. Call restack() after
    changing a column's content; a resize re-checks by itself. Its columns
    are blocks of text, TEXT_COLUMN_GAP apart (the gap is each column's
    right margin, so it counts when measuring)."""

    DEFAULT_CSS = f"""
    StackingColumns {{
        width: 1fr;
        height: auto;
    }}

    StackingColumns > * {{
        width: auto;
        height: auto;
        margin-right: {TEXT_COLUMN_GAP};
    }}

    StackingColumns > *:last-child {{
        margin-right: 0;
    }}

    StackingColumns.-equal > * {{
        width: 1fr;
    }}

    StackingColumns.-stacked {{
        layout: vertical;
    }}

    StackingColumns.-equal.-stacked > * {{
        width: auto;
    }}
    """

    def __init__(self, *children: Widget, equal: bool = False, **kwargs: Any) -> None:
        super().__init__(*children, **kwargs)
        self.equal = equal
        self.set_class(equal, "-equal")

    def on_resize(self) -> None:
        self.restack()

    def restack(self) -> None:
        if not self.size.width:
            return  # not laid out yet; on_resize will come
        columns = [child for child in self.children if child.display]
        if not columns:
            return
        widths = [
            child.get_content_width(self.size, self.app.size)
            + child.styles.gutter.width
            for child in columns
        ]
        margins = sum(child.styles.margin.width for child in columns)
        if self.equal:
            needed = max(widths) * len(columns) + margins
        else:
            needed = sum(widths) + margins
        self.set_class(needed > self.size.width, "-stacked")


class PinnedCollapsible(FocusableSection):
    """A Collapsible that is permanently expanded and ignores toggling.

    Used for each sheet's always-visible top panel. It
    stays a real Collapsible (with a focusable CollapsibleTitle) so the
    focus-ancestry dispatch in WorkspaceScreen treats it like every other
    section, but it can never be collapsed.
    """

    def __init__(self, *children: Widget, title: str, id: str | None = None) -> None:
        super().__init__(
            *children, title=title, collapsed=False, expanded_symbol="", id=id
        )
        self._title = SectionTitle(
            label=title, collapsed_symbol="▶", expanded_symbol="", collapsed=False
        )

    def _on_collapsible_title_toggle(self, event: Message) -> None:
        # Textual dispatches a message to every class in the MRO's handler
        # of the same name, so stop() alone isn't enough -- prevent_default()
        # is what keeps Collapsible's own handler from flipping `collapsed`.
        event.stop()
        event.prevent_default()


#: A details panel's height in rows, padding included: it fits its text,
#: from one line (nothing chosen) up to 12, beyond which the text scrolls.
DETAILS_PANEL_MIN_HEIGHT = 3
DETAILS_PANEL_MAX_HEIGHT = 12


class PanelText(Static):
    """The text of a DetailsPanel. Updating it scrolls the panel back to the
    top, so a newly chosen row never opens part-way down."""

    def update(self, content: Any = "", *, layout: bool = True) -> None:
        super().update(content, layout=layout)
        if isinstance(self.parent, DetailsPanel):
            self.parent.scroll_home(animate=False)


class AttitudeSeal(Static):
    """An attitude toward a player covenant on one line: "◉ −1 Wary" in its
    colour."""

    DEFAULT_CSS = """
    AttitudeSeal { width: auto; height: 1; }
    """

    def __init__(self, attitude: Attitude | None, **kwargs: Any) -> None:
        super().__init__(world.seal_markup(world.attitude_score(attitude)), **kwargs)

    def show(self, attitude: Attitude | None) -> None:
        self.update(world.seal_markup(world.attitude_score(attitude)))


class DetailsPanel(VerticalScroll):
    """A selectable list's details panel: one per tab, docked below the
    tab's scrolling part on a shaded background, as tall as its text
    between DETAILS_PANEL_MIN_HEIGHT and DETAILS_PANEL_MAX_HEIGHT rows;
    longer text scrolls inside it (mouse wheel). It holds one
    PanelText, which carries the id (or class) the sheet updates it by --
    query it as a Static. Not focusable, so it adds no stop to the focus chain."""

    can_focus = False

    DEFAULT_CSS = f"""
    DetailsPanel.details-panel {{
        width: 1fr;
        height: auto;
        min-height: {DETAILS_PANEL_MIN_HEIGHT};
        max-height: {DETAILS_PANEL_MAX_HEIGHT};
        margin-top: 1;
        padding: 1 2;
        background: $panel;
        /* an accent edge ties it to the list it explains */
        border-left: outer $accent;
    }}

    DetailsPanel > PanelText {{
        width: 1fr;
        height: auto;
    }}
    """

    def __init__(
        self, text: str, *, id: str | None = None, text_classes: str = ""
    ) -> None:
        """`id` and `text_classes` go on the text (the panel is its parent)."""
        super().__init__(
            PanelText(text, id=id, classes=text_classes), classes="details-panel"
        )


class TableHeader(Static):
    """The column headings above a table-like list (books, spells, Arts,
    inhabitants...), in muted text."""

    DEFAULT_CSS = """
    TableHeader {
        width: 1fr;
        height: auto;
        color: $text-muted;
    }
    """


#: The mark after a record's name on its sheet, for the storyguide: known
#: to the players, or hidden from them (viewing.py). The desktop draws its
#: seal under the bookmark ribbon instead.
KNOWN_MARK, HIDDEN_MARK = "👁", "🚫"


def marked_title(record: Any) -> str:
    """A record's name for its sheet's top panel (markup), with 👁 while the
    players know of it or 🚫 while it is hidden from them; no mark on the
    troupe's own records, nor for anyone but the storyguide."""
    name = escape(record.name)
    if not viewing.can_be_unknown(record) or not viewing.offers("reveal"):
        return name
    return f"{name} {KNOWN_MARK if viewing.is_known(record) else HIDDEN_MARK}"


def fact_markup(fact: Fact) -> str:
    """A fact's value as markup, each record it names a link that opens
    it (the workspace's open_ref); a record the reader may not know of is
    not named (viewing.scrub)."""
    shown = viewing.scrub(fact)
    if shown is None:
        return ""
    fact = shown
    return "".join(
        escape(words)
        if found is None
        else f"[@click=screen.open_ref({found.kind!r}, {found.id!r})]{escape(words)}[/]"
        for words, found in references.segments(fact.value, fact.refs)
    )
