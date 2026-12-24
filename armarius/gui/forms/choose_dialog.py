"""A searchable list to choose from."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QEvent, QObject, QSignalBlocker, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QKeyEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QScrollArea,
    QSplitter,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from ...catalog_filters import nothing_listed
from ...catalog_filters import problem as filter_problem
from ...commands import (
    RECENT,
    Choice,
    Choose,
    Finished,
    Picked,
    PickerKind,
    Refuse,
    bar,
    counted,
    drive,
    has_words,
    heading,
    in_headings,
    name_first,
    search_prompt,
)
from ...filter_state import PickerMemory, passes, remembered, restored
from ..cards import edit_button
from ..filter_bar import FilterBar
from ..handout_copy import copy_window
from ..markup_html import plain, to_html
from ..style.pieces import serif, text
from ..style.tokens import PICKER_HEIGHT, PICKER_WIDTH, VALUE, XS, M
from ..themes import Palette
from ..widgets.layouts import rule
from .window import Ask, FormWindow

#: The button under a picker's preview that reads an entry in full.
READ_IN_FULL = "Read in full"


#: The keys the search box hands to the list.
_LIST_KEYS = (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_PageUp, Qt.Key.Key_PageDown)


class ChooseDialog(FormWindow):
    """A searchable list of `choices`, with the highlighted one's details
    beside it, and Read in full under them for an entry that can be read
    (Choice.read); `chosen` holds the value picked, after exec() returns
    Accepted (a double-click picks too). `memory` is the main window's
    memory of pickers' filters, handed down by whoever opens the picker;
    without it nothing is remembered."""

    def __init__(
        self,
        title: str,
        choices: list[Choice],
        p: Palette,
        parent: QWidget | None = None,
        *,
        empty: str = "",
        others: Callable[[], list[Choice]] | None = None,
        step: Choose | None = None,
        memory: PickerMemory | None = None,
        ask: Ask | None = None,
    ) -> None:
        super().__init__(title, p, "Choose", parent)
        if ask is not None:
            self.ask = ask
        self.batch = step.batch if step is not None else None
        self._ticks: list[tuple[int, Any]] = []
        #: The entries Show everything adds, worked out once.
        self.not_offered = others() if others is not None else []
        self.filters = bar(step, choices, self.not_offered) if step is not None else ()
        if step is not None:
            # In the step's order: under its headings, or A-Z (in_headings).
            order = in_headings(step, choices, filters=self.filters)
            choices = [choices[i] for i in order]
        self.offered = choices
        self.choices = choices
        #: The positions in `choices` of Show everything's entries.
        self._extra: set[int] = set()
        self.chosen: Any = None
        #: The Choose drawn, for its filters and recent entries.
        self.step = step
        self.recent = step.recent() if step is not None and step.recent else []
        #: The step's empty sentence, for a list with nothing to offer.
        self.empty_words = plain(empty)
        #: Search, the count, the step's filters and Clear filters.
        self.bar = self._make_bar(step, choices)
        self.search = self.bar.search
        self.column.addWidget(self.bar)
        #: Lists the entries not offered too, each marked with why; only
        #: for a list that has any.
        self.everything = QCheckBox("Show everything")
        self.everything.setToolTip(
            "Also list what isn't offered here (from books not in play, or "
            "what the rules say can't be taken), marked with why. F3 ticks or "
            "clears it."
        )
        self.everything.toggled.connect(self._list_everything)
        #: Whether the list has Show everything (which nothing matching
        #: names): only when it would add something.
        self.has_others = bool(self.not_offered)
        self.everything.setVisible(self.has_others)
        self.bar.add_to_row(self.everything)
        self.list = self._make_list()
        details = self._make_details(p)
        split = QSplitter()
        split.addWidget(self.list)
        split.addWidget(details)
        split.setSizes([360, 320])
        # A catalog picker always shows its entry's details; another only
        # when some choice has any.
        catalog = step is not None and step.kind is PickerKind.CATALOG
        if not catalog and not any(choice.detail for choice in choices):
            details.hide()
        self.column.addWidget(split, 1)
        self.empty = text(plain(empty), p["dim"], serif(VALUE, italic=True))
        self.column.addWidget(self.empty)
        self.list.currentRowChanged.connect(self._show)
        self._picker_controls()
        self.save.clicked.connect(self.try_save)
        self.finish()
        self._list_first(step, choices, memory)
        self.resize(PICKER_WIDTH, PICKER_HEIGHT)
        # Typing starts at once: the search box, not the title bar's button.
        self.search.setFocus()
        self.search.installEventFilter(self)

    def _picker_controls(self) -> None:
        if self.batch is None:
            self.list.itemDoubleClicked.connect(lambda _item: self.try_save())
            return
        self._batch_summary = QLabel()
        self._batch_summary.setFont(serif(VALUE))
        self._batch_summary.setTextFormat(Qt.TextFormat.RichText)
        self._batch_summary.setWordWrap(True)
        self._batch_summary.setAlignment(Qt.AlignmentFlag.AlignTop)
        foot = QScrollArea()
        foot.setWidgetResizable(True)
        foot.setWidget(self._batch_summary)
        foot.setFixedHeight(111)
        self.column.addWidget(foot)
        self.list.itemChanged.connect(self._tick)
        self._show_batch()

    def _show_batch(self) -> None:
        assert self.batch is not None
        preview = self.batch.preview(self._picked_values())
        words = (
            f"[$text-error]{preview.why}[/]" if isinstance(preview, Refuse) else preview
        )
        self._batch_summary.setText(to_html(words, self.p))
        self.save.setText(f"Add {len(self._ticks)}")
        self.save.setEnabled(bool(self._ticks) and not isinstance(preview, Refuse))
        self._show_repeat(self._highlighted())

    def _picked_values(self) -> list[Any]:
        return [value for _, value in self._ticks]

    def _ticked(self, choice: Choice) -> bool:
        return any(key == id(choice) for key, _ in self._ticks)

    def _tick(self, item: QListWidgetItem) -> None:
        choice = self._choice_at(item)
        if self.batch is None or choice is None:
            return
        checked = item.checkState() == Qt.CheckState.Checked
        if checked == self._ticked(choice):
            return
        if checked:
            if not self._prepare_tick(choice):
                with QSignalBlocker(self.list):
                    item.setCheckState(Qt.CheckState.Unchecked)
        else:
            self.error.hide()
            self._ticks = [
                (key, value) for key, value in self._ticks if key != id(choice)
            ]
        self._show_batch()

    def _prepare_tick(self, choice: Choice) -> bool:
        from .steps import ask_question  # cycle: a step may draw this list

        assert self.batch is not None
        self.error.hide()
        outcome = drive(
            self.batch.prepare(choice.value, self._picked_values()),
            lambda step: ask_question(step, self.p, self, self.ask, memory=self.memory),
        )
        if isinstance(outcome, Finished) and isinstance(outcome.end, Picked):
            self._ticks.append((id(choice), outcome.end.value))
            return True
        if isinstance(outcome, Refuse):
            self.refuse(outcome.why)
        return False

    def _repeat_tick(self) -> None:
        if (choice := self._highlighted()) is not None and self._prepare_tick(choice):
            self._show_batch()

    def _show_repeat(self, choice: Choice | None) -> None:
        if self.batch is not None:
            self.repeat.setVisible(
                choice is not None
                and self._ticked(choice)
                and self.batch.repeatable(choice.value)
            )

    def _list_first(
        self, step: Choose | None, choices: list[Choice], memory: PickerMemory | None
    ) -> None:
        """List the entries on opening, under the filters this picker had
        last (the window's `memory`) with what the step starts on over
        them (Choose.starts_on), or none."""
        #: The window's memory of each picker's filters, which this one
        #: opens with and keeps its own in under its id
        #: (filter_state.PickerMemory); none for a picker that declares no id.
        self.memory = memory if step is not None and step.picker else None
        #: The filters as last remembered: the memory is written only when
        #: they change from these, so opening a picker that offers less of
        #: its catalog (a value let go) forgets nothing.
        self._had: dict[str, Any] = {}
        starts_on = step.starts_on if step is not None else {}
        if step is not None and (self.memory is not None or starts_on):
            kept = self.memory.get(step.picker) if self.memory is not None else None
            if starts_on:
                kept = {**(kept if isinstance(kept, dict) else {}), **starts_on}
            had = restored(self.filters, kept, choices, self.not_offered)
            # A value only Show everything offers waits for it
            # (filter_state.Waiting).
            self._had = self.bar.waits.open(had, choices)
            # Choosing them lists the entries (refilter).
            self.bar.choose(self._had)
        else:
            self.refilter("")

    def _make_bar(self, step: Choose | None, choices: list[Choice]) -> FilterBar:
        """The filter bar, its search box prompting with what is listed,
        with a button that empties it."""
        filters = FilterBar(
            self.filters, choices, self.p, lambda: self.refilter(self.search.text())
        )
        filters.search.setPlaceholderText(
            search_prompt(step.things, step.search_hint) if step else search_prompt()
        )
        filters.search.setClearButtonEnabled(True)
        # Pressed comes before the filters clear: a value waiting for Show
        # everything is let go of too.
        filters.clear.pressed.connect(self._let_go_of_waiting)
        return filters

    def _let_go_of_waiting(self) -> None:
        """Forget the values waiting for Show everything, here and in the
        window's memory (Clear filters)."""
        names = self.bar.waits.let_go()
        if names and self.memory is not None and self.step is not None:
            picker = self.step.picker
            self.memory[picker] = remembered(
                self.memory.get(picker), dict.fromkeys(names), names
            )

    def _make_details(self, p: Palette) -> QWidget:
        """The highlighted entry's details beside the list (`details`),
        scrolling, with Read in full under them."""
        self.details = QLabel()
        self.details.setTextFormat(Qt.TextFormat.RichText)
        self.details.setWordWrap(True)
        self.details.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.details)
        #: Under the preview, for a list with an entry to read (a long
        #: catalog entry): on while such an entry is highlighted.
        self.read_button = edit_button(READ_IN_FULL, p, self.read_in_full, "lab_text")
        self.read_button.setEnabled(False)
        details = QWidget()
        beside = QVBoxLayout(details)
        # A gutter between the list's scroll bar and the preview's text.
        beside.setContentsMargins(M, 0, 0, 0)
        beside.addWidget(scroll, 1)
        buttons = QHBoxLayout()
        buttons.addWidget(self.read_button)
        if self.batch is not None:
            self.repeat = edit_button("Tick another copy", p, self._repeat_tick, "add")
            self.repeat.hide()
            buttons.addWidget(self.repeat)
        buttons.addStretch(1)
        beside.addLayout(buttons)
        return details

    def _make_list(self) -> QListWidget:
        """The list of choices: one line a row, a row too long for it
        ending in "…" (its tooltip has the whole), each a gutter (M) short
        of the scroll bar, and never a sideways scroll bar."""
        listed = QListWidget()
        # Only the right: the rest of a row's padding is the theme's.
        listed.setStyleSheet(f"QListWidget::item {{ padding-right: {M}px; }}")
        listed.setFont(serif(VALUE))
        listed.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        listed.setTextElideMode(Qt.TextElideMode.ElideRight)
        listed.setWordWrap(False)
        listed.viewport().installEventFilter(self)
        return listed

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Up, Down, PgUp and PgDn typed in the search box move the list,
        so the keyboard chooses without leaving the box (with Shift or
        Ctrl held they stay the box's own)."""
        if (
            watched is self.search
            and isinstance(event, QKeyEvent)
            and event.type() == QEvent.Type.KeyPress
            and event.key() in _LIST_KEYS
            and event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
            == Qt.KeyboardModifier.NoModifier
        ):
            QApplication.sendEvent(self.list, event)
            return True
        if watched is self.list.viewport() and event.type() == QEvent.Type.Resize:
            self._tip_long_rows()
        return super().eventFilter(watched, event)

    def _tip_long_rows(self) -> None:
        """Give each row too long for the list its whole text as a tooltip
        (the list ends it in "…"); a row that fits has none."""
        # Each side loses the row's padding (the theme's XS on the left,
        # the gutter M on the right) and the style's text margin, and a
        # chosen row its left border (within another XS); a row with a tick
        # box loses the box and its margin too.
        style = self.list.style()
        margin = style.pixelMetric(QStyle.PixelMetric.PM_FocusFrameHMargin) + 1
        room = (
            self.list.viewport().width()
            - 2 * (self.list.spacing() + margin)
            - 2 * XS
            - M
        )
        if self.batch is not None:
            room -= style.pixelMetric(QStyle.PixelMetric.PM_IndicatorWidth) + margin
        for row in range(self.list.count()):
            item = self.list.item(row)
            font = item.data(Qt.ItemDataRole.FontRole) or self.list.font()
            wide = QFontMetrics(font).horizontalAdvance(item.text())
            item.setToolTip(item.text() if wide > room else "")

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """F3 ticks or clears Show everything, as in every picker."""
        if event.key() == Qt.Key.Key_F3 and self.everything.isVisibleTo(self):
            self.everything.toggle()
            return
        super().keyPressEvent(event)

    def _list_everything(self, on: bool) -> None:
        self.choices = [*self.offered, *(self.not_offered if on else [])]
        self._extra = set()
        if self.step is not None:
            every = self.choices
            order = in_headings(
                self.step, every, len(self.offered), filters=self.filters
            )
            self.choices = [every[i] for i in order]
            self._extra = {at for at, i in enumerate(order) if i >= len(self.offered)}
        self.bar.show_everything(on, self.choices)

    def refilter(self, words: str) -> None:
        """List the choices whose label or search words have every word
        typed and that every filter lets through, under their headings,
        those whose name has the words first (name_first); with nothing
        typed or chosen, the recent ones first."""
        wanted = words.lower().split()
        chosen = self.bar.wanted()
        kept = self.bar.waits.kept(chosen, self.bar.shown())
        if self.memory is not None and self.step is not None and chosen != self._had:
            self._had = chosen
            picker = self.step.picker
            self.memory[picker] = remembered(self.memory.get(picker), chosen, kept)
        narrowed = bool(wanted) or self.bar.narrowed()
        self.read_button.setVisible(any(choice.read for choice in self.choices))
        self.list.clear()
        listed: list[tuple[str, Choice, int]] = []
        if not narrowed:
            listed += [(RECENT, choice, -1 - i) for i, choice in enumerate(self.recent)]
        for index, choice in enumerate(self.choices):
            haystack = f"{plain(choice.label)} {choice.search}"
            typed = choice.action or has_words(haystack, words)
            if typed and passes(choice, chosen, self.filters):
                under = (
                    heading(self.step, choice, index not in self._extra)
                    if self.step is not None
                    else ""
                )
                listed.append((under, choice, index))
        if wanted:
            # What is typed is in no recent entry's list (narrowed).
            order = name_first(
                [choice for _, choice, _ in listed],
                wanted,
                [under for under, _, _ in listed],
            )
            listed = [listed[i] for i in order]
        heading_now = ""
        for under, choice, index in listed:
            if heading_now == RECENT and under != RECENT:
                self._add_rule()
            if under and under != heading_now:
                head = QListWidgetItem(under)
                head.setFlags(Qt.ItemFlag.NoItemFlags)
                head.setFont(serif(VALUE, bold=True, caps=True))
                head.setForeground(QColor(self.p["heading"]))
                self.list.addItem(head)
            heading_now = under
            item = QListWidgetItem(plain(choice.label))
            item.setData(Qt.ItemDataRole.UserRole, index)
            if self.batch is not None and index not in self._extra:
                item.setCheckState(
                    Qt.CheckState.Checked
                    if self._ticked(choice)
                    else Qt.CheckState.Unchecked
                )
            if choice.action:
                font = QFont(self.list.font())
                font.setItalic(True)
                item.setFont(font)
            self.list.addItem(item)
        self._tip_long_rows()
        self.bar.show_count(
            counted([choice for _, choice, index in listed if index >= 0]),
            counted(self.choices),
        )
        # With nothing at all to offer, typing can't help: its own sentence.
        entries = bool(self.choices or self.not_offered or self.recent)
        said = nothing_listed(
            listed=len(listed),
            records=counted([choice for _, choice, _ in listed]),
            narrowed=narrowed and entries,
            can_show_more=self.has_others and not self.everything.isChecked(),
            filtered=self.bar.narrowed(),
            own=self.empty_words,
            problem=filter_problem(self.filters, chosen),
        )
        self.empty.setText(said)
        self.empty.setVisible(bool(said))
        if listed:
            self.list.setCurrentRow(self._first_entry())

    def _add_rule(self) -> None:
        """A thin line across the list, which nothing can choose: after
        the recent entries, so what follows (an action, a list with no
        headings) doesn't read as recent too."""
        item = QListWidgetItem()
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        item.setSizeHint(QSize(0, 2 * XS + 1))
        self.list.addItem(item)
        holder = QWidget()
        around = QVBoxLayout(holder)
        # No margin above or below: the style sheet's row padding already
        # takes most of the row, and the line is centred in what is left.
        around.setContentsMargins(XS, 0, XS, 0)
        around.addWidget(rule(self.p), 0, Qt.AlignmentFlag.AlignVCenter)
        self.list.setItemWidget(item, holder)

    def _first_entry(self) -> int:
        """The row of the first record listed (not a heading), or of the
        first action when no record is."""
        rows = [
            row
            for row in range(self.list.count())
            if self.list.item(row).data(Qt.ItemDataRole.UserRole) is not None
        ]
        records = [
            row
            for row in rows
            if not (choice := self._choice_at(self.list.item(row))) or not choice.action
        ]
        return (records or rows)[0]

    def _choice_at(self, item: QListWidgetItem) -> Choice | None:
        index = item.data(Qt.ItemDataRole.UserRole)
        if index is None:
            return None
        return self.recent[-1 - index] if index < 0 else self.choices[index]

    def shown(self) -> list[str]:
        """The labels listed now (headings left out)."""
        return [
            self.list.item(i).text()
            for i in range(self.list.count())
            if self.list.item(i).data(Qt.ItemDataRole.UserRole) is not None
        ]

    def _highlighted(self) -> Choice | None:
        item = self.list.currentItem()
        return self._choice_at(item) if item is not None else None

    def _show(self, row: int) -> None:
        item = self.list.item(row)
        choice = self._choice_at(item) if item is not None else None
        self.details.setText(to_html(choice.detail, self.p) if choice else "")
        self.read_button.setEnabled(choice is not None and choice.read is not None)
        self._show_repeat(choice)

    def read_in_full(self) -> None:
        """The highlighted entry's page, in the window a shown Handout
        opens in, over the picker; closing it leaves the list as it was."""
        choice = self._highlighted()
        if choice is not None and choice.read is not None:
            copy_window(choice.read(), self.p, self).exec()

    def choose(self, label: str) -> None:
        """Highlight the (first) listed entry called `label`."""
        rows = [
            row
            for row in range(self.list.count())
            if self.list.item(row).data(Qt.ItemDataRole.UserRole) is not None
        ]
        self.list.setCurrentRow(rows[self.shown().index(label)])

    def try_save(self) -> None:
        if self.batch is not None:
            if self.save.isEnabled():
                self.chosen = self._picked_values()
                self.accept()
            return
        choice = self._highlighted()
        if choice is None:
            self.refuse("Choose one first.")
            return
        self.chosen = choice.value
        self.accept()
