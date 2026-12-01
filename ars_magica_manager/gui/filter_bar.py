"""The filter bar over a desktop picker, built from the core's
declaration of its filters (commands.bar, catalog_filters): the search
box with the count, Show everything and Clear filters at its right, then
the filters on one row under it.

Each kind of filter draws its own way (Builder over the declaration): a
facet of 2 to 4 values as chips, filled when chosen; a facet of more, or
one declared never chips (Book), as a drop-down; a level range as From
and To; a tick as a check box.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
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
from ..catalog_filters import Facet, Filter, LevelRange, Tick
from ..commands import Choice, blank, facet_options, search_prompt
from ..page_lists import PageList
from .style.tokens import HINT, LABEL, XS, S
from .themes import Palette
from .widgets import (
    ANY_LEVEL,
    chip_row,
    clear_layout,
    filter_choice,
    level_box,
    serif,
    text,
)

#: How narrow a filter's control may be squeezed (pixels).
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
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(XS)
        top = QHBoxLayout()
        top.setSpacing(S)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search…")
        self.search.textChanged.connect(lambda _words: changed())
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
        self.clear.setVisible(bool(self.filters))
        top.addWidget(self.clear)
        column.addLayout(top)
        #: Each filter's control, by its name.
        self.controls: dict[str, Any] = {}
        #: The facets drawn as chips, with what they offer: (words, value).
        self._chips: dict[Facet, list[tuple[str, str]]] = {}
        #: The filters, in the declaration's order.
        self.row = QHBoxLayout()
        # Tight, as one group: a spell picker's five fit its width.
        self.row.setSpacing(XS)
        for each in self.filters:
            self._add(each, choices)
        # Each drop-down and range takes its full width where there's room
        # and gives some up where there isn't (a large font, a narrow
        # picker), so the row widens the picker only for its chips and
        # ticks. Chips keep their whole words: a drop-down's chosen value
        # can be read in its list, a cut chip's can't. A tick keeps its
        # whole label ("Ritual", not "Ritua").
        whole_width = [self.controls[each.name] for each in self._chips]
        for index in range(self.row.count()):
            item = self.row.itemAt(index)
            control = item.widget() if item is not None else None
            if isinstance(control, QCheckBox):
                control.setMinimumWidth(control.sizeHint().width())
            elif control is not None and not any(control is c for c in whole_width):
                control.setMinimumWidth(
                    min(control.minimumSizeHint().width(), SHRINK_TO)
                )
        self.search.setMinimumWidth(SHRINK_TO)
        self.row.addStretch(1)
        column.addLayout(self.row)

    def _add(self, each: Filter, choices: Sequence[Choice]) -> None:
        if isinstance(each, Facet):
            values = facet_options(each, choices)
            if each.draws_as_chips([value for _words, value in values]):
                holder = QWidget()
                QHBoxLayout(holder).setContentsMargins(0, 0, 0, 0)
                self.controls[each.name] = holder
                self._chips[each] = values
                self._draw_chips(each, values)
                self.row.addWidget(holder)
                return
            combo = filter_choice(cf.any_label(each.name), values)
            # As wide as "Any Technique", not as its longest value (a
            # book's whole title), so the row fits the picker's width.
            combo.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            combo.setMinimumContentsLength(len(cf.any_label(each.name)))
            combo.currentIndexChanged.connect(
                lambda _i, name=each.name, box=combo: self._set(name, box.currentData())
            )
            combo.currentIndexChanged.connect(
                lambda _i, box=combo: box.setToolTip(box.currentText())
            )
            self.controls[each.name] = combo
            # A facet nothing listed has (a Tribunal's lands before any
            # place names one) offers nothing to choose.
            if not values:
                combo.hide()
            self.row.addWidget(combo)
        elif isinstance(each, LevelRange):
            low, high = level_box(f"{each.name} from"), level_box("to")
            for spin in (low, high):
                spin.valueChanged.connect(
                    lambda _v, name=each.name, ends=(low, high): self._set(
                        name, tuple(_level(s) for s in ends)
                    )
                )
                self.row.addWidget(spin)
            self.controls[each.name] = (low, high)
        elif isinstance(each, Tick):
            tick = QCheckBox(each.name)
            tick.toggled.connect(lambda on, name=each.name: self._set(name, on))
            self.controls[each.name] = tick
            self.row.addWidget(tick)

    def _draw_chips(self, each: Facet, values: list[tuple[str, str]]) -> None:
        holder: QWidget = self.controls[each.name]
        layout = holder.layout()
        assert layout is not None
        clear_layout(layout)
        chosen = self._chosen[each.name]
        layout.addWidget(
            chip_row(
                f"{each.name}:",
                [
                    (
                        words,
                        v == chosen,
                        lambda v=v: self._pick_chip(each, values, v),
                    )
                    for words, v in values
                ],
                self.p,
                fill=True,
            )
        )

    def _pick_chip(
        self, each: Facet, values: list[tuple[str, str]], value: str
    ) -> None:
        """Choose `value`, or, chosen already, go back to any."""
        self._chosen[each.name] = None if self._chosen[each.name] == value else value
        self._draw_chips(each, values)
        self._changed()

    def _set(self, name: str, wanted: Any) -> None:
        self._chosen[name] = wanted
        self._changed()

    def wanted(self) -> dict[str, Any]:
        """What each filter wants now, by name (its blank: any)."""
        return dict(self._chosen)

    def narrowed(self) -> bool:
        """Whether any filter is set."""
        return any(self._chosen[f.name] != f.blank for f in self.filters)

    def add_to_row(self, widget: QWidget) -> None:
        """Put a picker's own control (Show everything) on the search
        row, before Clear filters."""
        self._top.insertWidget(self._top.indexOf(self.clear), widget)

    def offer(self, choices: Sequence[Choice]) -> None:
        """Offer each facet the values `choices` have (Show everything
        adding books out of play), keeping what is chosen."""
        for each in self.filters:
            if not isinstance(each, Facet):
                continue
            values = facet_options(each, choices)
            control = self.controls[each.name]
            if each in self._chips:
                if self._chosen[each.name] not in (v for _words, v in values):
                    self._chosen[each.name] = None
                self._chips[each] = values
                self._draw_chips(each, values)
                continue
            assert isinstance(control, QComboBox)
            control.blockSignals(True)
            while control.count() > 1:
                control.removeItem(1)
            for words, value in values:
                control.addItem(words, value)
            control.setCurrentIndex(max(0, control.findData(self._chosen[each.name])))
            control.setToolTip(control.currentText())
            control.setVisible(bool(values))
            control.blockSignals(False)
            self._chosen[each.name] = control.currentData()

    def choose(self, chosen: dict[str, Any]) -> None:
        """Set each filter to what `chosen` wants (a page list's kept
        filters, read back), the list redrawn once."""
        changed, self._changed = self._changed, lambda: None
        for each in self.filters:
            wanted = chosen.get(each.name, each.blank)
            control = self.controls[each.name]
            if each in self._chips:
                self._chosen[each.name] = wanted
                self._draw_chips(each, self._chips[each])
            elif isinstance(control, QComboBox):
                control.setCurrentIndex(max(0, control.findData(wanted)))
            elif isinstance(control, QCheckBox):
                control.setChecked(bool(wanted))
            elif isinstance(control, tuple):
                for spin, end in zip(control, wanted, strict=True):
                    spin.setValue(ANY_LEVEL if end is None else end)
        self._changed = changed
        changed()

    def refresh(self) -> None:
        """List again, as when the search or a filter changes (the
        entries listed changed)."""
        self._changed()

    def show_count(self, shown: int, total: int) -> None:
        self.count.setText(cf.count(shown, total))

    def clear_filters(self) -> None:
        """Every filter back to any, the list redrawn once."""
        changed, self._changed = self._changed, lambda: None
        for control in self.controls.values():
            if isinstance(control, QComboBox):
                control.setCurrentIndex(0)
            elif isinstance(control, QCheckBox):
                control.setChecked(False)
            elif isinstance(control, tuple):
                for spin in control:
                    spin.setValue(ANY_LEVEL)
        self._chosen = blank(self.filters)
        for each, values in self._chips.items():
            self._draw_chips(each, values)
        self._changed = changed
        changed()


def page_list_bar(
    page: PageList,
    listed: Callable[[], Sequence[Choice]],
    p: Palette,
    show: Callable[[list[Choice]], None],
    beside: Sequence[QWidget] = (),
    narrow: Callable[[dict[str, Any], str], None] | None = None,
) -> FilterBar:
    """The filter bar over a page list (page_lists), built from its
    declaration as a picker's is: whenever the search or a filter changes,
    `show` gets the entries of those `listed` that match, the count says
    how many, and the filters (not the search) are kept for the next time
    the page opens. It starts on the filters last kept, and writes only
    when they change from there: opening it, or typing a search, writes
    nothing. `beside` goes on the search row (Saga Content's Show
    everything); when it changes what is listed, `offer` the bar the
    entries, then `refresh` it. `narrow`, when given, is told the filters
    and the search first, for a list the core narrows (the Region's, whose
    Edit and Delete act on the rows shown)."""
    start = pls.kept(page, listed())
    had = [start]

    def changed() -> None:
        if bar.wanted() != had[0]:
            had[0] = bar.wanted()
            pls.keep(page, had[0])
        if narrow is not None:
            narrow(bar.wanted(), bar.search.text())
        entries = listed()
        shown = pls.matching(page, entries, bar.search.text(), bar.wanted())
        show(shown)
        bar.show_count(len(shown), len(entries))

    bar = FilterBar(page.filters, listed(), p, changed)
    bar.search.setPlaceholderText(search_prompt(page.things))
    for widget in beside:
        bar.add_to_row(widget)
    bar.choose(start)
    return bar


def _level(spin: QSpinBox) -> int | None:
    return None if spin.value() == ANY_LEVEL else spin.value()
