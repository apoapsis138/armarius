"""The filter bar over a long list: the search box with the count and Clear
filters at its right, then a control for each of the port's facets on a row
under it, which goes on to a second line where they don't fit. A list that
leaves entries out at first has **Show all** at the end of that row.

A facet of 2 to 4 values is drawn as chips, filled when chosen; one of more, or
the Book, as a drop-down; a level as From and To. The filters, but not the
words typed, are kept in the app's settings for the next sheet.
"""

from __future__ import annotations

import os
import weakref
from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import cast

import shiboken6
from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QHideEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .. import settings
from ..port import SectionView
from ..port.filters import (
    ANY_LEVEL,
    LEVEL,
    LOWEST_LEVEL,
    Narrowing,
    as_saved,
    count,
    from_saved,
    offered,
)
from . import motion
from .places import at
from .plain_text import set_plain_tooltip
from .style.pieces import serif, text
from .style.tokens import HINT, LABEL, XS, S
from .themes import Palette
from .widgets import FlowLayout, choice_chips, relight_chips
from .widgets.combos import filter_choice, level_box

#: How narrow the search box may be squeezed (pixels).
SHRINK_TO = 48
#: The app setting holding each list's filters, by its name.
PAGE_FILTERS = "page_filters"
#: The most values a facet has chips for, and the one that never has them.
MOST_CHIPS, NEVER_CHIPS = 4, "Book"
#: Coalesce rapid search keystrokes and filter setting writes (ms).
SEARCH_DEBOUNCE_MS, SAVE_DEBOUNCE_MS = 120, 250
#: Live filter bars that may hold a debounced settings write.
_ACTIVE_BARS: weakref.WeakSet[FilterBar] = weakref.WeakSet()


def flush_pending_filters() -> None:
    """Persist any debounced filter writes held by live FilterBars."""
    for bar in list(_ACTIVE_BARS):
        if shiboken6.isValid(bar):
            bar.flush_kept()


class FilterBar(QWidget):
    """Search and filters over the entries of `section`, kept as `kept_as`.
    `asked` is what they let through, starting from the filters last kept and
    `words`; `changed` is called whenever it changes."""

    _quit_wired: bool = False

    def __init__(
        self,
        section: SectionView,
        kept_as: str,
        p: Palette,
        changed: Callable[[], None],
        *,
        words: str = "",
        search_delay_ms: int = SEARCH_DEBOUNCE_MS,
        save_delay_ms: int = SAVE_DEBOUNCE_MS,
    ) -> None:
        super().__init__()
        self.p, self.kept_as, self._changed = p, kept_as, changed
        self._search_delay_ms, self._save_delay_ms = search_delay_ms, save_delay_ms
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.timeout.connect(self._fire_search)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self.flush_kept)
        self._pending_keep: dict[str, object] | None = None
        flush_pending_filters()
        _ACTIVE_BARS.add(self)
        if not FilterBar._quit_wired and (app := QApplication.instance()) is not None:
            app.aboutToQuit.connect(flush_pending_filters)
            FilterBar._quit_wired = True
        self.entries = section.entries
        #: How many are left out until all are asked for.
        self.beyond = sum(entry.is_beyond for entry in section.entries)
        self.facets = offered(section.entries)
        levelled = any(f.label == LEVEL for e in section.entries for f in e.facets)
        kept = _kept(_kept(settings.load_settings(), PAGE_FILTERS), kept_as)
        asked = replace(from_saved(kept, self.facets), words=words)
        self.asked = asked if levelled else replace(asked, levels=ANY_LEVEL)
        shown = {*self.facets, *([LEVEL] if levelled else [])}
        #: What was kept for filters these entries give no control for.
        self._hidden = {name: v for name, v in kept.items() if name not in shown}

        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(XS)
        column.addLayout(self._search_row(section, words, filters=bool(shown)))
        self._chips: dict[str, QWidget] = {}
        self._boxes: dict[str, QComboBox] = {}
        self._levels: tuple[QSpinBox, ...] = ()
        self.show_all = at(QCheckBox("Show all"), section.key, "show all")
        self.show_all.setFont(serif(LABEL))
        self.show_all.toggled.connect(self._show_all)
        under = QHBoxLayout()
        under.addLayout(self._filter_row(section.key, levelled=levelled), 1)
        under.addWidget(self.show_all, 0, Qt.AlignmentFlag.AlignVCenter)
        self.show_all.setHidden(not self.beyond)
        column.addLayout(under)
        self._draw()

    def _search_row(
        self, section: SectionView, words: str, *, filters: bool
    ) -> QHBoxLayout:
        top = QHBoxLayout()
        top.setSpacing(S)
        self.search = at(QLineEdit(words), section.key, "search")
        self.search.setPlaceholderText(f"Search {section.key}…")
        self.search.setAccessibleName(f"Search {section.title}")
        self.search.setMinimumWidth(SHRINK_TO)
        self.search.textChanged.connect(self._typed)
        top.addWidget(self.search, 1)
        self.count = text("", self.p["dim"], serif(HINT, italic=True))
        top.addWidget(self.count)
        clear = at(QPushButton("Clear filters"), section.key, "clear")
        clear.setFont(serif(LABEL))
        clear.clicked.connect(self.clear_filters)
        top.addWidget(clear)
        if not filters:
            clear.hide()
        return top

    def _filter_row(self, key: str, *, levelled: bool) -> FlowLayout:
        row = FlowLayout(spacing=XS)
        for name, values in self.facets.items():
            if name == LEVEL:
                continue
            if name != NEVER_CHIPS and len(values) <= MOST_CHIPS:
                control = self._chips[name] = self._chip_row(key, name, values)
            else:
                control = self._boxes[name] = self._drop_down(name, values)
                at(control, key, name)
            row.addWidget(control)
        if levelled:
            self._levels = level_box("Level from"), level_box("to")
            # From and To stay on one line together.
            ends = QWidget()
            pair = QHBoxLayout(ends)
            pair.setContentsMargins(0, 0, 0, 0)
            pair.setSpacing(XS)
            for spin, name in zip(self._levels, ("Lowest", "Highest"), strict=True):
                at(spin, key, name).setAccessibleName(f"{name} level")
                spin.valueChanged.connect(self._level_set)
                pair.addWidget(spin)
            row.addWidget(ends)
        return row

    def _chip_row(self, key: str, name: str, values: tuple[str, ...]) -> QWidget:
        """A chip for each value; one clicked while lit goes back to any."""

        def pick(value: str) -> None:
            self._choose(name, None if self.asked.chosen.get(name) == value else value)

        return choice_chips(f"{name}:", values, pick, self.p, key, name)

    def _drop_down(self, name: str, values: tuple[str, ...]) -> QComboBox:
        combo = filter_choice(f"Any {name}", [(value, value) for value in values])
        combo.setAccessibleName(name)

        def chosen(_index: int) -> None:
            self._choose(name, combo.currentData())

        combo.currentIndexChanged.connect(chosen)
        return combo

    def _choose(self, name: str, value: str | None) -> None:
        chosen = {k: v for k, v in self.asked.chosen.items() if k != name}
        if value is not None:
            chosen[name] = value
        self._ask(replace(self.asked, chosen=chosen))

    def _level_set(self, _value: int) -> None:
        low, high = (
            None if spin.value() < LOWEST_LEVEL else spin.value()
            for spin in self._levels
        )
        self._ask(replace(self.asked, levels=(low, high)))

    def _show_all(self, on: bool) -> None:
        self._ask(replace(self.asked, show_all=on))

    def _typed(self, words: str) -> None:
        self.asked = replace(self.asked, words=words)
        delay = (
            0
            if not words or os.environ.get(motion.ENV_VAR) == "off"
            else self._search_delay_ms
        )
        if delay > 0:
            self._search_timer.start(delay)
        else:
            self._search_timer.stop()
            self._changed()

    def _fire_search(self) -> None:
        self._changed()

    def flush_search(self) -> None:
        """Apply any debounced search text immediately."""
        if self._search_timer.isActive():
            self._search_timer.stop()
            self._changed()

    def flush_kept(self) -> None:
        """Persist any debounced filter settings to disk immediately."""
        if shiboken6.isValid(self._save_timer):
            self._save_timer.stop()
        if self._pending_keep is not None:
            filters, self._pending_keep = self._pending_keep, None
            _keep(self.kept_as, filters)

    def hideEvent(self, event: QHideEvent) -> None:
        self.flush_kept()
        super().hideEvent(event)

    def clear_filters(self) -> None:
        """Let any through, and keep no filter for the next sheet either."""
        self._hidden = {}
        self._ask(Narrowing(words=self.asked.words))

    def _ask(self, asked: Narrowing) -> None:
        """Narrow by these filters, and keep them."""
        self._search_timer.stop()
        self.asked = asked
        self._draw()
        self._pending_keep = as_saved(asked, self._hidden)
        if self._save_delay_ms > 0:
            self._save_timer.start(self._save_delay_ms)
        else:
            self.flush_kept()
        self._changed()

    def _draw(self) -> None:
        """Set every control to what is asked for, in place, so the one just
        used keeps the focus."""
        with QSignalBlocker(self.show_all):
            self.show_all.setChecked(self.asked.show_all)
        for name, row in self._chips.items():
            chosen = self.asked.chosen.get(name)
            relight_chips(row, [v == chosen for v in self.facets[name]], self.p)
        for name, combo in self._boxes.items():
            with QSignalBlocker(combo):
                combo.setCurrentIndex(
                    max(0, combo.findData(self.asked.chosen.get(name)))
                )
            # The value in full, where the box cuts it short.
            set_plain_tooltip(combo, combo.currentText())
        for spin, level in zip(self._levels, self.asked.levels, strict=False):
            with QSignalBlocker(spin):
                spin.setValue(spin.minimum() if level is None else level)

    def show_count(self, shown: int) -> None:
        """Say how many are listed, or what is wrong with what is asked for."""
        among = len(self.entries) - (0 if self.asked.show_all else self.beyond)
        self.count.setText(self.asked.problem() or count(shown, among))


def _kept(settings_: Mapping[str, object], name: str) -> dict[str, object]:
    """The settings kept together as `name`, none if they aren't that."""
    kept = settings_.get(name)
    return cast(dict[str, object], kept) if isinstance(kept, dict) else {}


def _keep(name: str, filters: dict[str, object]) -> None:
    """Keep a list's filters; ones that can't be written last as long as the
    page."""
    try:
        settings.update_settings(
            **{
                PAGE_FILTERS: {
                    **_kept(settings.load_settings(), PAGE_FILTERS),
                    name: filters,
                }
            }
        )
    except OSError:
        pass
