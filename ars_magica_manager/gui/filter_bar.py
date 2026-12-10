"""The filter bar over a desktop picker, built from the core's
declaration of its filters (commands.bar, catalog_filters): the search
box with the count, Show everything and Clear filters at its right, then
the filters on a row under it, which goes on to a second line where they
don't fit.

Each kind of filter draws its own way (Builder over the declaration): a
facet of 2 to 4 values as chips, filled when chosen; a facet of more, or
one declared never chips (Book), as a drop-down; a level range as From
and To (a Diary's years over the years its entries have); a tick as a
check box. A facet whose values change in number (Show
everything) is drawn again by the same rule; a choice only lights its
chips again, in place.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .. import catalog_filters as cf
from .. import page_lists as pls
from ..catalog_filters import Facet, Filter, LevelRange, Option, Tick
from ..commands import Choice, search_prompt
from ..filter_state import Waiting, blank, facet_options
from ..page_lists import PageList
from .style.tokens import HINT, LABEL, XS, S
from .themes import Palette
from .widgets import (
    FlowLayout,
    chip_row,
    clear_layout,
    filter_choice,
    level_box,
    relight_chips,
    serif,
    text,
)

#: How narrow the search box may be squeezed (pixels).
SHRINK_TO = 48


class FilterBar(QWidget):
    """Search, the count and `filters` over `choices`: `changed` is called
    whenever the search or a filter changes. `controls` holds each filter's
    control by its name (a level range's as its From and To)."""

    def __init__(
        self,
        filters: Sequence[Filter],
        choices: Sequence[Choice],
        p: Palette,
        changed: Callable[[], None],
    ) -> None:
        super().__init__()
        self.p = p
        self.filters = tuple(filters)
        self._changed = changed
        self._chosen: dict[str, Any] = blank(self.filters)
        #: The values kept for Show everything (filter_state.Waiting).
        self.waits = Waiting(self.filters)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(XS)
        top = QHBoxLayout()
        top.setSpacing(S)
        self.search = QLineEdit()
        self.search.setPlaceholderText(search_prompt())
        self.search.textChanged.connect(lambda _words: self._changed())
        top.addWidget(self.search, 1)
        #: "312 of 1,319": the entries listed of those there are.
        self.count = text("", p["dim"], serif(HINT, italic=True))
        top.addWidget(self.count)
        # The search row ends in what widens the list again (a picker's
        # Show everything, then Clear filters), so the filters' row has
        # the picker's whole width.
        self._top = top
        self.clear = QPushButton("Clear filters")
        self.clear.setFont(serif(LABEL))
        self.clear.clicked.connect(self.clear_filters)
        top.addWidget(self.clear)
        column.addLayout(top)
        #: Each filter's control, by its name.
        self.controls: dict[str, Any] = {}
        #: The facets drawn as chips, with what they offer.
        self._chips: dict[Facet, list[Option]] = {}
        #: The facets hidden, offering one value or none (Facet.shows).
        self._hidden: set[str] = set()
        #: The filters a page's own rule keeps off the bar (withhold).
        self._withheld: set[str] = set()
        #: The filters, in the declaration's order: each control at its
        #: whole width, the row going on to a second line where they don't
        #: fit (a large font, a narrow picker) rather than cut one to "A…"
        #: or widen the picker.
        self.row = FlowLayout(spacing=XS)
        column.addLayout(self.row)
        for each in self.filters:
            self._add(each, choices)
        self._show_clear()
        self.search.setMinimumWidth(SHRINK_TO)

    def _add(self, each: Filter, choices: Sequence[Choice]) -> None:
        if isinstance(each, Facet):
            values = facet_options(each, choices)
            self.row.addWidget(self._facet_control(each, values))
            self._show_facet(each, values)
        elif isinstance(each, LevelRange):
            lowest, highest = each.span(
                value
                for choice in choices
                for name, value in choice.facets
                if name == each.name
            )
            low, high = (
                level_box(words, lowest, highest, each.step)
                for words in (f"{each.name} from", "to")
            )
            # From and To stay on one line together.
            ends = QWidget()
            pair = QHBoxLayout(ends)
            pair.setContentsMargins(0, 0, 0, 0)
            pair.setSpacing(XS)
            for spin in (low, high):
                spin.valueChanged.connect(
                    lambda _v, name=each.name, ends=(low, high): self._set(
                        name, tuple(_level(s) for s in ends)
                    )
                )
                pair.addWidget(spin)
            self.row.addWidget(ends)
            self.controls[each.name] = (low, high)
            # Fitted to entries all of one year, it would narrow nothing.
            if each.fitted and lowest == highest:
                ends.setVisible(False)
                self._hidden.add(each.name)
        elif isinstance(each, Tick):
            tick = QCheckBox(each.name)
            tick.toggled.connect(lambda on, name=each.name: self._set(name, on))
            self.controls[each.name] = tick
            self.row.addWidget(tick)

    def _facet_control(self, each: Facet, values: list[Option]) -> QWidget:
        """`each`'s control for `values`, chips or a drop-down as their
        number says, kept in `controls` by its name."""
        if each.draws_as_chips(_values(values)):
            holder = QWidget()
            QHBoxLayout(holder).setContentsMargins(0, 0, 0, 0)
            self.controls[each.name] = holder
            self._chips[each] = values
            self._draw_chips(each, values)
            return holder
        self._chips.pop(each, None)
        combo = filter_choice(each.prompt, values)
        # As wide as "Any Technique", not as its longest value (a book's
        # whole title), so the row fits the picker's width.
        combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        combo.setMinimumContentsLength(len(each.prompt))
        combo.currentIndexChanged.connect(
            lambda _i, name=each.name, box=combo: self._set(name, box.currentData())
        )
        # The chosen value's words in full, where the box cuts them short,
        # from the start and after every change.
        combo.setToolTip(combo.currentText())
        combo.currentIndexChanged.connect(
            lambda _i, box=combo: box.setToolTip(box.currentText())
        )
        self.controls[each.name] = combo
        return combo

    def _show_facet(self, each: Facet, values: list[Option]) -> None:
        """Show `each` only while it offers a choice (Facet.shows); hidden,
        it wants any."""
        shown = each.shows(_values(values))
        self.controls[each.name].setVisible(shown and each.name not in self._withheld)
        if shown:
            self._hidden.discard(each.name)
        else:
            self._hidden.add(each.name)
            self._chosen[each.name] = None

    def _show_clear(self) -> None:
        """Clear filters only while some filter is on show."""
        self.clear.setVisible(
            any(f.name not in self._hidden | self._withheld for f in self.filters)
        )

    def withhold(self, name: str, held: bool) -> None:
        """Keep the facet `name` off the bar while `held` (a page's own
        rule: the Bestiary's Form while Realm is Mundane), wanting any; or
        put it back, at any, once it isn't. Lists nothing again: the rule
        runs as the list is drawn."""
        if held == (name in self._withheld):
            return
        control = self.controls[name]
        if held:
            self._withheld.add(name)
            self._chosen[name] = None
            if isinstance(control, QComboBox):
                control.blockSignals(True)
                control.setCurrentIndex(0)
                control.setToolTip(control.currentText())
                control.blockSignals(False)
            else:
                each = next(f for f in self._chips if f.name == name)
                self._light_chips(each)
        else:
            self._withheld.discard(name)
        control.setVisible(not held and name not in self._hidden)
        self._show_clear()

    def _draw_chips(self, each: Facet, values: list[Option]) -> None:
        holder: QWidget = self.controls[each.name]
        layout = holder.layout()
        assert layout is not None
        clear_layout(layout)
        layout.addWidget(
            chip_row(
                f"{each.name}:",
                [
                    (
                        option.words,
                        lit,
                        lambda v=option.value: self._pick_chip(each, v),
                    )
                    for option, lit in zip(values, self._lit(each, values), strict=True)
                ],
                self.p,
            )
        )

    def _lit(self, each: Facet, values: list[Option]) -> list[bool]:
        """Whether each of `values` is `each`'s choice now, in order."""
        chosen = self._chosen[each.name]
        return [option.value == chosen for option in values]

    def _light_chips(self, each: Facet) -> None:
        """Light `each`'s chips as its choice now stands, in place: the row
        is not drawn again, so the chip clicked keeps the focus (drawn
        again, the focus would fall to what follows the bar, a table whose
        first row would open)."""
        lit = self._lit(each, self._chips[each])
        relight_chips(self.controls[each.name], lit, self.p)

    def _pick_chip(self, each: Facet, value: str) -> None:
        """Choose `value`, or, chosen already, go back to any."""
        self._chosen[each.name] = None if self._chosen[each.name] == value else value
        self._light_chips(each)
        self._changed()

    def _set(self, name: str, wanted: Any) -> None:
        self._chosen[name] = wanted
        self._changed()

    def wanted(self) -> dict[str, Any]:
        """What each filter wants now, by name (its blank: any)."""
        return dict(self._chosen)

    def shown(self) -> set[str]:
        """The names of the filters on show (a facet with one value or
        none is left off the row)."""
        return {f.name for f in self.filters} - self._hidden

    def narrowed(self) -> bool:
        """Whether any filter is set."""
        return any(self._chosen[f.name] != f.blank for f in self.filters)

    def add_to_row(self, widget: QWidget) -> None:
        """Put a picker's own control (Show everything) on the search
        row, before Clear filters."""
        self._top.insertWidget(self._top.indexOf(self.clear), widget)

    def offer(self, choices: Sequence[Choice]) -> None:
        """Offer each facet the values `choices` have (Show everything
        adding books out of play), keeping what is chosen; a facet left
        with one value is hidden, and one given more shown."""
        for each in self.filters:
            if not isinstance(each, Facet):
                continue
            values = facet_options(each, choices)
            if each.draws_as_chips(_values(values)) != (each in self._chips):
                # Chips or a drop-down as the values now number, as if
                # the bar were built with them.
                old = self.controls[each.name]
                self.row.replace(old, self._facet_control(each, values))
            control = self.controls[each.name]
            self._show_facet(each, values)
            if each in self._chips:
                if self._chosen[each.name] not in _values(values):
                    self._chosen[each.name] = None
                if values == self._chips[each]:
                    self._light_chips(each)
                else:
                    self._chips[each] = values
                    self._draw_chips(each, values)
                continue
            assert isinstance(control, QComboBox)
            control.blockSignals(True)
            while control.count() > 1:
                control.removeItem(1)
            for option in values:
                control.addItem(option.words, option.value)
            control.setCurrentIndex(max(0, control.findData(self._chosen[each.name])))
            control.setToolTip(control.currentText())
            control.blockSignals(False)
            self._chosen[each.name] = control.currentData()
        self._show_clear()

    def choose(self, chosen: dict[str, Any]) -> None:
        """Set each filter to what `chosen` wants (a page list's kept
        filters, or a picker's remembered ones, read back), the list
        redrawn once; a hidden facet stays at any. A withheld one is put
        back first, as `chosen` may free it (a Realm other than Mundane
        with a Form): the page's rule withholds it again if not."""
        with self._listing_once():
            for name in list(self._withheld):
                self.withhold(name, False)
            for each in self.filters:
                if each.name in self._hidden:
                    continue
                wanted = chosen.get(each.name, each.blank)
                control = self.controls[each.name]
                if each in self._chips:
                    self._chosen[each.name] = wanted
                    self._light_chips(each)
                elif isinstance(control, QComboBox):
                    control.setCurrentIndex(max(0, control.findData(wanted)))
                elif isinstance(control, QCheckBox):
                    control.setChecked(bool(wanted))
                elif isinstance(control, tuple):
                    for spin, end in zip(control, wanted, strict=True):
                        _reach(spin, end)
                    # Set here, not by the boxes' signal, which a box
                    # widened to reach its old any doesn't send (its value
                    # unchanged).
                    self._chosen[each.name] = tuple(_level(s) for s in control)

    def refresh(self) -> None:
        """List again, as when the search or a filter changes (the
        entries listed changed)."""
        self._changed()

    def show_everything(self, on: bool, listed: Sequence[Choice]) -> None:
        """Show everything ticked (`on`) or cleared, `listed` the entries
        it lists now: offer them, then choose the values that waited for
        it, or, cleared, keep waiting each value only its entries offered
        (filter_state.Waiting), and list again."""
        wanted = self.waits.show_everything(on, self.wanted(), listed)
        self.offer(listed)
        if wanted:
            self.choose(self.wanted() | wanted)
        else:
            self.refresh()

    def show_count(self, shown: int, total: int) -> None:
        """Say how many are listed, or, while the filters chosen have a
        problem (a level range from above its end), the problem."""
        problem = cf.problem(self.filters, self._chosen)
        self.count.setText(problem or cf.count(shown, total))

    def clear_filters(self) -> None:
        """Every filter back to any, the list redrawn once."""
        with self._listing_once():
            for control in self.controls.values():
                if isinstance(control, QComboBox):
                    control.setCurrentIndex(0)
                elif isinstance(control, QCheckBox):
                    control.setChecked(False)
                elif isinstance(control, tuple):
                    for spin in control:
                        spin.setValue(spin.minimum())
            self._chosen = blank(self.filters)
            for each in self._chips:
                self._light_chips(each)

    def clear_search_and_filters(self) -> None:
        """The search emptied and every filter back to any, the list
        redrawn once: what Find does before it shows a row they hide."""
        with self._listing_once():
            self.search.clear()
            self.clear_filters()

    @contextmanager
    def _listing_once(self) -> Iterator[None]:
        """Hold back listing again while the search and the controls
        change inside, then list once."""
        changed, self._changed = self._changed, lambda: None
        try:
            yield
        finally:
            self._changed = changed
        changed()


def page_list_bar(
    page: PageList,
    listed: Callable[[], Sequence[Choice]],
    p: Palette,
    show: Callable[[list[Choice], str], None],
    beside: Sequence[QWidget] = (),
    saga_id: str | None = None,
    everything: Callable[[], Sequence[Choice]] | None = None,
    rule: Callable[[FilterBar], None] | None = None,
) -> FilterBar:
    """The filter bar over a page list (page_lists), built from its
    declaration as a picker's is: whenever the search or a filter changes,
    `show` gets the entries of those `listed` that match and what to say
    should none (page_lists.nothing_matches), the count says how many, and
    the filters (not the search) are kept for the next time the page
    opens. It starts on the filters last kept, and writes only when they
    change from there: opening it, or typing a search, writes nothing
    (but for an old name saved back once as its id, page_lists.kept).
    `beside` goes on the search row (Saga Content's Show
    everything, whose entries, with those listed, are `everything`: the
    filters kept are read back over them, and a value only they offer
    waits for it); when it changes what is listed, call the bar's
    `show_everything`. `saga_id`, for a list the core narrows
    (the Region's, whose Edit and Delete act on the rows shown): the bar
    starts from the filters and words chosen there (page_lists.chosen), so
    the page drawn again after a save keeps them, and tells the core of
    each change first (page_lists.choose). `rule`, a page's own rule
    between its filters (the Bestiary's: bestiary_filter.rule), runs on
    the bar first whenever a filter changes, before anything is kept or
    listed."""
    start, typed = pls.starting(page, saga_id, everything or listed)
    # What the bar wanted last; None until `choose(start)` sets it, which
    # writes nothing even where the bar can't take what was kept (a
    # hidden facet's value).
    had: list[dict[str, Any] | None] = [None]

    def changed() -> None:
        if rule is not None:
            rule(bar)
        now = bar.wanted()
        kept = bar.waits.kept(now, bar.shown())
        if had[0] is not None and now != had[0]:
            pls.keep(page, now, kept)
        had[0] = now
        if saga_id is not None:
            pls.choose(page, saga_id, now, bar.search.text())
        entries = listed()
        shown = pls.matching(page, entries, bar.search.text(), now)
        show(shown, pls.nothing_matches(page, now))
        bar.show_count(len(shown), len(entries))

    def let_go() -> None:
        # Pressed comes before the filters clear: a value waiting for
        # Show everything is let go of too.
        names = bar.waits.let_go()
        if names:
            pls.keep(page, bar.wanted() | dict.fromkeys(names), bar.shown() | names)

    entries = listed()
    bar = FilterBar(page.filters, entries, p, changed)
    bar.search.setPlaceholderText(search_prompt(page.things))
    bar.clear.pressed.connect(let_go)
    for widget in beside:
        bar.add_to_row(widget)
    bar.choose(bar.waits.open(start, entries))
    # After the filters, which tell the core of no words while it is empty.
    bar.search.setText(typed)
    return bar


def _values(options: Sequence[Option]) -> list[str]:
    """The values a facet's `options` choose, in order."""
    return [option.value for option in options]


def _level(spin: QSpinBox) -> int | None:
    # Anything typed below the lowest figure (one step above the box's
    # any) reads as any.
    return None if spin.value() < spin.minimum() + spin.singleStep() else spin.value()


def _reach(spin: QSpinBox, end: int | None) -> None:
    """Set a From or To to `end` (None: any), widening a fitted box that
    doesn't reach it (a year kept from entries since deleted)."""
    if end is None:
        spin.setValue(spin.minimum())
        return
    if end < spin.minimum() + spin.singleStep():
        spin.setMinimum(end - spin.singleStep())
    if end > spin.maximum():
        spin.setMaximum(end)
    spin.setValue(end)
