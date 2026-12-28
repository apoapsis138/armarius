"""A Codex: a rail of pages, the page chosen and the inspector beside it."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QEvent, QModelIndex, QObject, Qt, Signal
from PySide6.QtGui import QIcon, QKeyEvent, QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ... import artwork
from ...catalog import Citation
from ...port import Summary
from ...rules import Breakdown
from .. import motion, pictures
from ..cards import CARD_KEYS
from ..fold import FoldingPane
from ..places import at
from ..plain_text import set_plain_tooltip
from ..style.tokens import XS, M, S
from ..themes import Palette
from .inspector import INSPECTOR_FOLDED, PLAIN, Inspector, Manner, Symbol
from .layouts import rule
from .rail import FOOT_GAP, rail_list, row_padding, shorten_rows
from .rows import row_chooser


class Codex(QSplitter):
    """The Codex body every record's page shares: a rail of chapters on
    the left, the chosen chapter in the middle and the inspector, which
    shows whatever was last chosen, on the right; its left-edge grip folds
    it to a strip (fold.FoldingPane), giving the chapter its room."""

    #: The Codex was resized, its columns laid out again (with
    #: splitterMoved, what a header lined up with them listens to).
    resized = Signal()
    #: The chapter's and inspector's widths when it opens.
    SIZES = (900, 340)
    #: The rail's least and greatest width (rail_width): a label longer
    #: than the greatest is cut short with "…", whole in its tooltip.
    RAIL_LEAST, RAIL_MOST = 180, 240
    #: The chapter's least width: a section's own (about 540) with the
    #: page's margins, so a narrow window (the compact header lets one be
    #: narrower than the full header did) never sets a chapter scrolling
    #: sideways.
    CHAPTER_LEAST = 560

    def __init__(self, p: Palette, summary: Summary, problem: str = "") -> None:
        """`summary` is the page's record as the inspector shows it while
        nothing is chosen (from the port), with any `problem` the page has."""
        super().__init__()
        self.p = p
        self.inspector = Inspector(p)
        self.show_idle = partial(
            self.inspector.show_summary, summary, idle=True, problem=problem
        )
        self.show_idle()
        #: The inspector, folding to a strip via its left-edge grip; as it
        #: was last left on this computer, on every page.
        self.inspector_pane = FoldingPane(p, "Inspector", INSPECTOR_FOLDED)
        self.inspector_pane.set_body(self.inspector)
        at(self.inspector_pane.fold_button, "Inspector", "fold")
        at(self.inspector_pane.strip, "Inspector", "open")
        self.inspector_pane.restore()
        self.inspector_pane.folded.connect(self._inspector_folded)
        #: The inspector's width while open, given back when it opens again.
        self._open_width = self.SIZES[1]
        self.rail = rail_list(p)
        #: The row of its own at the rail's foot (pin).
        self.pinned_row: QListWidget | None = None
        #: The rail's row of the chapter the pinned row stands for, hidden
        #: there; None where the row is a command (pin).
        self._pinned_chapter: int | None = None
        #: What a click on the pinned row runs, off its chapter (pin).
        self._pinned_action: Callable[[], None] = lambda: None
        #: The rows are drawn short, for a short window (set_compact).
        self.compact = False
        #: The rows are drawn short, as the full rows would not all fit
        #: above the rail's foot (_fit_rows).
        self._crowded = False
        self._style_rail()
        # The viewport's own resize: the rail's comes before its viewport
        # has its new height.
        self.rail.viewport().installEventFilter(self)
        self.pages = QStackedWidget()
        self.pages.setMinimumWidth(self.CHAPTER_LEAST)
        #: Chapters not drawn yet, by row: built when first turned to.
        self._later: dict[int, Callable[[], QWidget]] = {}
        #: Turning only moves the place, building nothing, until the page
        #: knows the chapter it opens at (settle): a page reopened at its
        #: Diary never builds its first chapter on the way.
        self._held = True
        #: A row whose builder failed during mouse press so release's `clicked`
        #: signal does not immediately re-run the same failing builder.
        self._skip_next_click: int | None = None
        #: Optional hook run before turning to another chapter (e.g. flushing an
        #: in-place edit on the chapter being left).
        self._before_turn: Callable[[], None] | None = None
        self.rail.currentRowChanged.connect(self._turn_to)
        self.rail.clicked.connect(self._retry_clicked)
        self.setHandleWidth(1)
        #: The rail, with room at its foot for what the window puts there
        #: (the season's panel: set_foot).
        self.side = QWidget()
        column = self._side = QVBoxLayout(self.side)
        column.setContentsMargins(0, 0, 0, M)
        column.setSpacing(S)
        column.addWidget(self.rail, 1)
        self.foot: QWidget | None = None
        self.addWidget(self.side)
        self.addWidget(self.pages)
        self.addWidget(self.inspector_pane)
        # Folded, never dragged shut: only its strip opens it again.
        self.setCollapsible(2, False)
        self.setStretchFactor(1, 1)
        self.fit_rail()
        chapter, inspector = self.SIZES
        self.setSizes(
            [
                self.rail_width(),
                *self._room(chapter, inspector, self.inspector_pane.collapsed),
            ]
        )

    def _room(self, chapter: int, inspector: int, folded: bool) -> tuple[int, int]:
        """The chapter's and the inspector's widths out of the room the two
        share: folded, the chapter takes all but the strip."""
        wanted = self.inspector_pane.folded_width() if folded else self._open_width
        return max(self.CHAPTER_LEAST, chapter + inspector - wanted), wanted

    def _inspector_folded(self, folded: bool) -> None:
        """Folded, the chapter takes the inspector's room; opened again,
        the inspector takes the width it had back from the chapter."""
        rail, chapter, inspector = self.sizes()
        if folded:
            self._open_width = inspector
        self.setSizes([rail, *self._room(chapter, inspector, folded)])

    def add(
        self,
        name: str,
        icon: artwork.Concept | QIcon,
        page: QWidget | Callable[[], QWidget],
    ) -> None:
        """Add a chapter, with its `icon` (a concept, artwork.ICON_NAMES,
        or an icon drawn already); the first one added is shown. A chapter
        given as a function that builds it is built only when first on show
        (settle, chapter), so a page opening draws one chapter, not all of
        them."""
        if not isinstance(page, QWidget):
            self._later[self.pages.count()] = page
            page = QWidget()
        self.pages.addWidget(page)
        drawn = (
            icon
            if isinstance(icon, QIcon)
            else pictures.icon(icon, self.p["label"], 20)
        )
        QListWidgetItem(drawn, name, self.rail)
        if self.rail.count() == 1:
            self.rail.setCurrentRow(0)
        self.fit_rail()
        self._fit_rows()

    def _label_width(self, row: int) -> int:
        """The width the rail's row `row` needs to show its whole label:
        its icon, label and padding, the chosen row's mark and the rule's
        clearance (FOOT_GAP), which is where the scroll bar goes when the
        rail scrolls, so a label that fits fits beside it too."""
        return self.rail.sizeHintForIndex(self.rail.model().index(row, 0)).width() + (
            FOOT_GAP
        )

    def rail_width(self) -> int:
        """The rail's width: its longest label's (or its foot's, the season
        card, if wider), never under RAIL_LEAST nor past RAIL_MOST. The rail,
        the side under it and a header lined up with the Codex
        (sheet_header.HeaderGrid) all take this."""
        widths = [self._label_width(row) for row in range(self.rail.count())]
        if self.foot is not None:
            widths.append(self.foot.minimumSizeHint().width() + FOOT_GAP)
        return max(self.RAIL_LEAST, min(self.RAIL_MOST, max(widths, default=0)))

    def fit_rail(self) -> None:
        """Set the rail to rail_width, each label cut short past it
        showing the whole of it as its tooltip; again whenever a label or
        the foot changes. A header lined up with the rail follows it
        (resized)."""
        width = self.rail_width()
        for row in range(self.rail.count()):
            item = self.rail.item(row)
            set_plain_tooltip(
                item, item.text() if self._label_width(row) > width else ""
            )
        if self.side.minimumWidth() != width:
            self.side.setFixedWidth(width)
            self.resized.emit()

    def short_rows(self) -> bool:
        """Whether the rail's rows are drawn short: on a short window, or
        where the full rows would not all fit above the rail's foot."""
        return self.compact or self._crowded

    def _fit_rows(self) -> None:
        """Draw the rows short while the full rows would not all fit in
        the rail, so every chapter shows above its foot when it can."""
        rail = self.rail
        rows = [row for row in range(rail.count()) if not rail.isRowHidden(row)]
        full = sum(rail.sizeHintForRow(row) for row in rows)
        # Each row as tall as it would be with the full padding.
        grow = row_padding(short=False) - row_padding(self.short_rows())
        full += 2 * grow * len(rows)
        if self.pinned_row is not None:
            # The pinned row at full height too: it is drawn short with the
            # rail's, so its room would come and go with theirs.
            full += 2 * grow
        crowded = full > rail.viewport().height()
        if crowded != self._crowded:
            self._crowded = crowded
            self._style_rail()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.rail.viewport():
            if event.type() == QEvent.Type.Resize:
                self._fit_rows()
            elif event.type() == QEvent.Type.MouseButtonPress:
                self._skip_next_click = None
        if (
            watched is self.pinned_row
            and isinstance(event, QKeyEvent)
            and event.type() == QEvent.Type.KeyPress
            and event.key() in CARD_KEYS
        ):
            # Enter or Space on the pinned row does what a click does.
            self._pinned_clicked()
            return True
        return super().eventFilter(watched, event)

    def _style_rail(self) -> None:
        """The rail's look: its rows' padding, shorter when short_rows."""
        short = self.short_rows()
        shorten_rows(self.rail, short)
        pinned = self.pinned_row
        if pinned is not None:
            # As tall as one of the rail's rows, short or full.
            shorten_rows(pinned, short)
            pinned.setFixedHeight(pinned.sizeHintForRow(0) + 2 * pinned.frameWidth())

    def set_compact(self, compact: bool) -> None:
        """Draw the rail's rows short (a short window, so every chapter
        shows) or at full height."""
        if compact == self.compact:
            return
        self.compact = compact
        self._style_rail()
        self._fit_rows()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.resized.emit()

    def pin(self, name: str, icon: artwork.Concept, action: Callable[[], None]) -> None:
        """A row of its own at the rail's foot, under a thin rule and above
        what set_foot puts there, drawn as the rail's rows are. Where the
        page has a chapter called `name`, the row is that chapter, moved
        from the rail to its foot: lit while it is on show, and turning to
        it when clicked. Elsewhere a click, Enter or Space runs `action`,
        and the row is never lit. Once a page."""
        if self.pinned_row is not None:
            return
        row = self.pinned_row = rail_list(self.p)
        row.setAccessibleName(name)
        row.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        QListWidgetItem(pictures.icon(icon, self.p["label"], 20), name, row)
        chapters = self.chapters()
        if name in chapters:
            self._pinned_chapter = chapters.index(name)
            self.rail.setRowHidden(self._pinned_chapter, True)
            self.rail.currentRowChanged.connect(self._light_pinned)
            self._light_pinned(self.rail.currentRow())
        self._pinned_action = action
        row.clicked.connect(self._pinned_clicked)
        row.installEventFilter(self)
        part = QWidget()
        column = QVBoxLayout(part)
        # Clear of the rule beside the rail, as the season's panel is.
        column.setContentsMargins(0, 0, FOOT_GAP, 0)
        column.setSpacing(XS)
        column.addWidget(rule(self.p))
        column.addWidget(row)
        self._side.insertWidget(1, part)
        self._style_rail()
        self._fit_rows()

    def _light_pinned(self, row: int) -> None:
        """Light the pinned row while its chapter is on show."""
        pinned = self.pinned_row
        if pinned is None:
            return
        if row == self._pinned_chapter:
            pinned.setCurrentRow(0)
        else:
            pinned.clearSelection()

    def _pinned_clicked(self, _index: QModelIndex | None = None) -> None:
        """The pinned row clicked: turn to its chapter (nothing, if on show
        already), or run its command."""
        if self._pinned_chapter is not None:
            self.rail.setCurrentRow(self._pinned_chapter)
            return
        if self.pinned_row is not None:
            self.pinned_row.clearSelection()
        self._pinned_action()

    def set_foot(self, widget: QWidget) -> None:
        """Put `widget` at the foot of the rail, in place of any there."""
        column = self._side
        if self.foot is not None:
            # Deleting it takes it out of its row.
            self.foot.deleteLater()
        self.foot = widget
        # Clear of the rule beside the rail, as the chapters' text is.
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, FOOT_GAP, 0)
        row.addWidget(widget)
        column.addLayout(row)
        self.fit_rail()

    def chapter(self, row: int) -> QWidget:
        """The chapter at `row`, built if it was not yet: once, unless its
        builder fails, when it is tried again next time. Built where the
        page stood, it is on show if the page was."""
        build = self._later.get(row)
        page = self.pages.widget(row)
        assert page is not None
        if build is None:
            return page
        built = build()
        del self._later[row]
        on_show = self.pages.currentWidget() is page
        self.pages.insertWidget(row, built)
        self.pages.removeWidget(page)
        if on_show:
            self.pages.setCurrentWidget(built)
        page.deleteLater()
        return built

    def settle(self) -> None:
        """Build the chapter on show, now that the page has the one it
        opens at; from now on a chapter is built when turned to. Opening a
        chapter or showing the page settles it too."""
        if not self._held:
            return
        row = self.rail.currentRow()
        if row >= 0:
            self.chapter(row)
        self._held = False

    def showEvent(self, event: QShowEvent) -> None:
        self.settle()
        super().showEvent(event)

    def _retry_clicked(self, index: QModelIndex) -> None:
        """Clicking a chapter whose builder failed earlier retries it."""
        row = index.row()
        if self._skip_next_click == row:
            self._skip_next_click = None
            return
        self._skip_next_click = None
        if row in self._later and row == self.rail.currentRow():
            self._turn_to(row)

    def set_before_turn(self, hook: Callable[[], None] | None) -> None:
        """Run `hook` before turning from the current chapter to another."""
        self._before_turn = hook

    def rebuild_later(self, row: int, build: Callable[[], QWidget]) -> None:
        """Discard the built chapter at `row` so turning back to it calls `build`."""
        old = self.pages.widget(row)
        if old is None:
            return
        self._later[row] = build
        self.pages.insertWidget(row, QWidget())
        self.pages.removeWidget(old)
        old.deleteLater()

    def _turn_to(self, row: int) -> None:
        if self._held:
            # Only the place: the chapter is built when the page settles.
            self.pages.setCurrentIndex(row)
            return
        if self._before_turn is not None:
            self._before_turn()

        def turn() -> QWidget | None:
            try:
                page = self.chapter(row) if row >= 0 else None
            except Exception:
                if QApplication.mouseButtons() & Qt.MouseButton.LeftButton:
                    self._skip_next_click = row
                raise
            self.pages.setCurrentIndex(row)
            return page

        motion.turn_page(self.pages, turn)

    def chapters(self) -> list[str]:
        return [self.rail.item(i).text() for i in range(self.rail.count())]

    def tab_parts(self) -> list[QWidget]:
        """Where Tab goes first on a record's page, in order: the rail
        (with what is at its foot), the chapter on show, the inspector
        (or its strip, folded)."""
        return [self.side, self.pages, self.inspector_pane]

    def choose_row(self, listed: str, record_id: str) -> bool:
        """Choose `record_id`'s row of the `listed` list on the chapter on
        show (offer_rows), and scroll it into view; False when the
        chapter hasn't it."""
        row = self.rail.currentRow()
        if row < 0:
            return False
        chapter = self.chapter(row)
        for widget in (chapter, *chapter.findChildren(QWidget)):
            offered = row_chooser(widget)
            if offered is None or offered[0] != listed:
                continue
            shown = offered[1](record_id)
            if shown is None:
                continue
            scroll = shown.parentWidget()
            while scroll is not None and not isinstance(scroll, QScrollArea):
                scroll = None if scroll is chapter else scroll.parentWidget()
            if scroll is not None:
                scroll.ensureWidgetVisible(shown)
            return True
        return False

    def open_chapter(self, name: str) -> bool:
        """Turn to `name`; on a page not yet settled, it is the chapter the
        page opens at, built now (settle). Returns False (leaving the current
        chapter on show) if `name` is not on the rail. Re-opening a chapter
        whose lazy builder previously failed retries it."""
        names = self.chapters()
        if name not in names:
            self.settle()
            return False
        row = names.index(name)
        if self.rail.currentRow() != row:
            self.rail.setCurrentRow(row)
        elif not self._held and row in self._later:
            self._turn_to(row)
        self.settle()
        return True

    def _pulse_if_folded(self) -> None:
        if self.inspector_pane.collapsed:
            self.inspector_pane.pulse()

    def inspect(
        self,
        title: str,
        subtitle: str,
        markup: str,
        symbol: Symbol = None,
        action: QWidget | None = None,
        extra: QWidget | None = None,
    ) -> None:
        self.inspector.show_item(title, subtitle, markup, symbol, action, extra)
        self._pulse_if_folded()

    def inspect_summary(
        self,
        summary: Summary,
        *,
        breakdown: Breakdown | None = None,
        citation: Citation | None = None,
        symbol: Symbol = None,
        action: QWidget | None = None,
        extra: QWidget | None = None,
        manner: Manner = PLAIN,
    ) -> None:
        """Show a port `Summary` (and optional `Breakdown` and `Citation`) in
        the Inspector, pulsing its folded strip if collapsed."""
        self.inspector.show_summary(
            summary,
            breakdown=breakdown,
            citation=citation,
            symbol=symbol,
            action=action,
            extra=extra,
            manner=manner,
        )
        self._pulse_if_folded()
