"""A form's question answered from a long list: search and filters over it, and
the highlighted one's facts at its right. The highlighted one is what is
picked, or where several may be taken each row has a tick box, and ticking one
asks what it needs to know first.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import (
    QEvent,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QSignalBlocker,
    Qt,
)
from PySide6.QtGui import QColor, QFontMetrics, QHelpEvent, QKeyEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QScrollArea,
    QSplitter,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from ..markup import escape, markdown_text
from ..port import Answer, Entry, Question, SectionView, Ticked
from ..port.filters import nothing_matches
from .also_asked import AlsoAskedField
from .cards import edit_button
from .filter_bar import FilterBar
from .markup_html import to_html
from .plain_text import plain_tooltip, rich_label
from .style.pieces import serif, text
from .style.tokens import VALUE, XS, M
from .themes import Palette
from .widgets.reading import LONG_ENTRY_HINT, READ_IN_FULL, Reading

#: The keys the search box hands to the list, and those that submit its form.
_LIST_KEYS = (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_PageUp, Qt.Key.Key_PageDown)
_SUBMIT_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter)
_KEY = Qt.ItemDataRole.UserRole
_TICKED, _UNTICKED = Qt.CheckState.Checked, Qt.CheckState.Unchecked


@dataclass(frozen=True, slots=True, kw_only=True)
class Asks:
    """What the field asks of the window it is in."""

    #: Told of an answer the person gave.
    said: Callable[[Answer], None]
    #: Told why one couldn't be ticked.
    refused: Callable[[str], None]
    #: Asks what ticking an entry with that key needs to know; checks `still`
    #: before opening a follow-up and delivers None if cancelled.
    tick: Callable[
        [
            str,
            tuple[Ticked, ...],
            Callable[[], bool],
            Callable[[Ticked | None], None],
        ],
        None,
    ]
    #: Agrees to the answers as they stand.
    agree: Callable[[], None]


def _facts_of(entry: Entry, *, grouped: bool) -> str:
    """What is said beside the list of the highlighted one, as markup. In a list
    with groups that starts with its name and ends its facts with its note,
    which says where it is printed."""
    if (details := entry.details) is None:
        return ""
    facts_block = ""
    for it in details.facts:
        facts_block += (" " if it.runs_on else "\n") if facts_block else ""
        facts_block += f"[b]{escape(it.label)}:[/] {escape(it.value)}"
    parts = [facts_block] if facts_block else []
    if grouped:
        name = f"[b]{escape(details.title)}[/] {escape(details.subtitle)}".rstrip()
        parts = ["\n".join(filter(None, (name, facts_block, escape(details.note))))]
    if details.description:
        parts.append(markdown_text(details.description))
    if details.description and details.abridged:
        parts.append(f"[dim]{LONG_ENTRY_HINT}[/]")
    noted = grouped and bool(details.note)
    said = noted or any(it.label == "Source" for it in details.facts)
    if entry.citation and not said:
        parts.append(f"[dim]Source: {escape(entry.citation.printed)}[/]")
    return "\n\n".join(parts)


class _ElidedTipDelegate(QStyledItemDelegate):
    """Shows the full plain-text label in a tooltip on hover only when the
    hovered row is wider than the viewport."""

    def helpEvent(
        self,
        event: QHelpEvent,
        view: QAbstractItemView,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> bool:
        if event.type() == QEvent.Type.ToolTip and index.isValid():
            words = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
            style = view.style()
            margin = style.pixelMetric(QStyle.PixelMetric.PM_FocusFrameHMargin) + 1
            box = style.pixelMetric(QStyle.PixelMetric.PM_IndicatorWidth) + margin
            spacing = view.spacing() if isinstance(view, QListWidget) else 0
            room = view.viewport().width() - (2 * (spacing + margin) + 2 * XS + M + box)
            if words and QFontMetrics(view.font()).horizontalAdvance(words) > room:
                QToolTip.showText(event.globalPos(), plain_tooltip(words), view)
            else:
                QToolTip.hideText()
            return True
        return super().helpEvent(event, view, option, index)


class ListedField(QWidget):
    def __init__(
        self, question: Question, listing: SectionView, asks: Asks, p: Palette
    ) -> None:
        super().__init__()
        self.question, self.listing, self.asks, self.p = question, listing, asks, p
        self._by_key: dict[str, Entry] = {e.key: e for e in listing.entries}
        self._picks, self._on_show, self._alive = question.kind == "pick", False, True
        self._draft_pick: Answer = question.now
        self._draft_ticks: tuple[Ticked, ...] = (
            question.now if isinstance(question.now, tuple) else ()
        )
        self._ticked_values: frozenset[str] = frozenset(
            t.value for t in self._draft_ticks
        )
        self._pending_ticks: dict[str, set[int]] = {}
        self._tick_gen = 0
        self.destroyed.connect(lambda: setattr(self, "_alive", False))
        #: Drawn by the window under the list, with what the ticks would do.
        self.also = AlsoAskedField(p, self._also_said)
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.bar = self._bar(listing)
        self.column.addWidget(self.bar)
        self.list = self._list()
        split = QSplitter()
        split.addWidget(self.list)
        split.addWidget(self._facts_pane())
        # Rows that say why they are left out at first are longer.
        split.setSizes([450, 230] if self.bar.beyond else [360, 320])
        self.column.addWidget(split, 1)
        self.empty = text("", p["dim"], serif(VALUE, italic=True))
        self.column.addWidget(self.empty)
        self.refilter()

    def _bar(self, listing: SectionView) -> FilterBar:
        bar = FilterBar(listing, f"add {listing.key}", self.p, self.refilter)
        bar.search.setClearButtonEnabled(True)
        bar.search.installEventFilter(self)
        self.setFocusProxy(bar.search)
        return bar

    def _list(self) -> QListWidget:
        """One line a row, one too long for it ending in "…" with the whole of
        it as its tooltip."""
        listed = QListWidget()
        listed.setObjectName("chooseList")
        listed.setProperty("lists", self.listing.key)
        listed.setAccessibleName(self.listing.title)
        listed.setFont(serif(VALUE))
        listed.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        listed.setTextElideMode(Qt.TextElideMode.ElideRight)
        listed.setWordWrap(False)
        listed.setItemDelegate(_ElidedTipDelegate(listed))
        listed.currentRowChanged.connect(self._highlight)
        if self._picks:
            listed.itemDoubleClicked.connect(self._agree)
        else:
            listed.itemChanged.connect(self._tick)
        return listed

    def _facts_pane(self) -> QWidget:
        self.facts = rich_label()
        self.facts.setFont(serif(VALUE))
        self.facts.setWordWrap(True)
        self.facts.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.facts)
        self.again = edit_button("Tick another copy", self.p, self._tick_again, "add")
        self.again.hide()
        self.reading = Reading()
        self.read = edit_button(
            READ_IN_FULL, self.p, self._read_in_full, "read_in_full"
        )
        self.read.hide()
        pane = QWidget()
        column = QVBoxLayout(pane)
        # A gutter between the list's scroll bar and the words.
        column.setContentsMargins(M, 0, 0, 0)
        column.addWidget(scroll, 1)
        buttons = QHBoxLayout()
        buttons.addWidget(self.read)
        buttons.addWidget(self.again)
        buttons.addStretch(1)
        column.addLayout(buttons)
        return pane

    def _set_draft_ticks(self, ticks: tuple[Ticked, ...]) -> None:
        self._draft_ticks = ticks
        self._ticked_values = frozenset(t.value for t in ticks)

    def show_question(self, question: Question) -> None:
        """Show the question as it now stands, its list drawn again only if
        that has changed."""
        self.question, self._on_show = question, True
        self._draft_pick = question.now
        self._set_draft_ticks(question.now if isinstance(question.now, tuple) else ())
        self.also.show_question(question, self.again)
        listing = question.listing
        if listing not in (None, self.listing) and not self._relisted(listing):
            words, show_all = self.bar.search.text(), self.bar.asked.show_all
            self.listing = listing
            self._by_key = {e.key: e for e in listing.entries}
            old, self.bar = self.bar, self._bar(self.listing)
            self.column.replaceWidget(old, self.bar)
            old.hide()
            old.deleteLater()
            self.bar.search.setText(words)
            self.bar.show_all.setChecked(show_all)
            self.refilter()
            return
        if self._picks:
            self._say_picked()
            return
        self._sync_checks()

    def _relisted(self, listing: SectionView) -> bool:
        """Say what a list of the same entries now says of each, in the rows as
        they are; False if it lists others."""

        def kept(each: SectionView) -> list[tuple[object, ...]]:
            return [(e.key, e.group, e.facets, e.is_beyond) for e in each.entries]

        if kept(listing) != kept(self.listing):
            return False
        self.listing, self._by_key = listing, {e.key: e for e in listing.entries}
        with QSignalBlocker(self.list):
            for item in self._items():
                item.setText(self._row_words(self._by_key[str(item.data(_KEY))]))
        self._highlight()
        return True

    def changeEvent(self, event: QEvent) -> None:
        """What is asked of the ticks is drawn elsewhere in the window, and a
        list nothing more can be said to takes it along."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange:
            self.also.setEnabled(self.isEnabled())

    def _row_words(self, entry: Entry) -> str:
        name, *rest = entry.cells
        rest = rest if self.listing.groups else [f"[{it}]" for it in rest]
        return "  ".join((name, *rest))

    def _sync_checks(self) -> None:
        with QSignalBlocker(self.list):
            for item in self._items():
                item.setCheckState(self._state(str(item.data(_KEY))))
        self._show_again()

    def refilter(self) -> None:
        """List what the search and filters let through, under their groups'
        headings if the list is headed, those with the words in their name first."""
        asked, before = self.bar.asked, self._highlighted()
        was = before.key if before else self._draft_pick
        words = asked.words.lower().split()
        titles = {group.key: group.title for group in self.listing.groups}
        order = {key: at for at, key in enumerate(titles)}

        def place(entry: Entry) -> tuple[int, bool]:
            unnamed = any(w not in entry.cells[0].lower() for w in words)
            # One of no group comes before the first heading, not under the last.
            at = order.get(entry.group, len(order)) if entry.group else -1
            return at, unnamed

        entries = sorted(filter(asked.lets_through, self.listing.entries), key=place)
        under = ""
        with QSignalBlocker(self.list):
            self.list.clear()
            for entry in entries:
                if entry.group != under:
                    under = entry.group
                    if self.listing.headed:
                        self.list.addItem(self._heading(titles.get(under, "")))
                item = QListWidgetItem(self._row_words(entry))
                item.setData(_KEY, entry.key)
                if not self._picks:
                    item.setCheckState(self._state(entry.key))
                self.list.addItem(item)
        self.bar.show_count(len(entries))
        self.empty.setText("" if entries else nothing_matches(asked))
        self.empty.setVisible(not entries)
        rows = {item.data(_KEY): self.list.row(item) for item in self._items()}
        self.list.setCurrentRow(rows.get(was, next(iter(rows.values()), -1)))
        self._highlight()

    def _heading(self, title: str) -> QListWidgetItem:
        """A row over a group's entries, which can't be chosen or ticked."""
        head = QListWidgetItem(title)
        head.setFlags(Qt.ItemFlag.NoItemFlags)
        head.setFont(serif(VALUE, bold=True, caps=True))
        head.setForeground(QColor(self.p["heading"]))
        return head

    def _items(self) -> list[QListWidgetItem]:
        """The entries' rows: a heading's has no `_KEY`."""
        rows = (self.list.item(row) for row in range(self.list.count()))
        return [item for item in rows if item.data(_KEY)]

    @property
    def _ticks(self) -> tuple[Ticked, ...]:
        return self._draft_ticks

    @property
    def is_tick_pending(self) -> bool:
        return bool(self._pending_ticks)

    def _state(self, key: str) -> Qt.CheckState:
        held = key in self._ticked_values or key in self._pending_ticks
        return _TICKED if held else _UNTICKED

    def _highlighted(self) -> Entry | None:
        item = self.list.currentItem()
        # Nothing is current in a list just emptied, whatever its stubs say.
        key = item.data(_KEY) if self.list.currentRow() >= 0 else ""
        return self._by_key.get(str(key)) if key else None

    def _highlight(self, _row: int = 0) -> None:
        entry, grouped = self._highlighted(), bool(self.listing.groups)
        said = to_html(_facts_of(entry, grouped=grouped), self.p) if entry else ""
        self.facts.setText(said if entry else "")
        details = entry.details if entry else None
        self.read.setVisible(details is not None and details.abridged)
        self._show_again()
        if self._picks:
            self._say_picked()

    def _read_in_full(self) -> None:
        entry = self._highlighted()
        if entry is not None and entry.details is not None:
            self.reading.open(self.window(), self.p, entry.details, entry.citation)

    def _say_picked(self) -> None:
        """Have the highlighted one be the answer, once the window shows the
        question."""
        entry = self._highlighted()
        picked = entry.key if entry else ""
        if self._on_show and picked != self._draft_pick:
            self._draft_pick = picked
            self.asks.said(picked)

    def _show_again(self) -> None:
        entry = self._highlighted()
        self.again.setVisible(
            entry is not None
            and entry.key in self.question.again
            and entry.key in self._ticked_values
        )

    def _agree(self, _item: QListWidgetItem) -> None:
        self.asks.agree()

    def _tick(self, item: QListWidgetItem) -> None:
        key = str(item.data(_KEY))
        if item.checkState() == _UNTICKED:
            self._pending_ticks.pop(key, None)
            self._set_draft_ticks(tuple(t for t in self._draft_ticks if t.value != key))
            self.asks.said(self._draft_ticks)
            self._show_again()
        elif self._state(key) == _UNTICKED:
            self._take(key)

    def _also_said(self, value: str, yes: bool) -> None:
        if (also := self.question.also) is None:
            return
        self._set_draft_ticks(
            tuple(
                each.saying(also.key, yes=yes) if each.value == value else each
                for each in self._draft_ticks
            )
        )
        self.asks.said(self._draft_ticks)

    def _tick_again(self) -> None:
        if (entry := self._highlighted()) is not None:
            self._take(entry.key)

    def _take(self, key: str) -> None:
        """Tick the one with that key, once it has been asked what it needs to
        be."""
        self._tick_gen += 1
        gen = self._tick_gen
        self._pending_ticks.setdefault(key, set()).add(gen)

        def still() -> bool:
            return self._alive and gen in self._pending_ticks.get(key, ())

        def done(ticked: Ticked | None) -> None:
            if not still():
                return
            gens = self._pending_ticks[key]
            gens.discard(gen)
            if not gens:
                self._pending_ticks.pop(key, None)
            if ticked is not None:
                self._set_draft_ticks((*self._draft_ticks, ticked))
                self.asks.said(self._draft_ticks)
            self._sync_checks()

        self.asks.tick(key, self._ticks, still, done)

    def settle(self) -> bool:
        """Apply any pending debounced search before the form agrees."""
        self.bar.flush_search()
        return True

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Up, Down, PgUp and PgDn typed in the search box move the list, so the
        keyboard chooses without leaving the box; Enter flushes a pending
        search before submitting."""
        if (
            isinstance(event, QKeyEvent)
            and watched is self.bar.search
            and event.type() == QEvent.Type.KeyPress
            and event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
            == Qt.KeyboardModifier.NoModifier
        ):
            if event.key() in _LIST_KEYS:
                self.bar.flush_search()
                QApplication.sendEvent(self.list, event)
                return True
            if event.key() in _SUBMIT_KEYS:
                self.bar.flush_search()
        return super().eventFilter(watched, event)
