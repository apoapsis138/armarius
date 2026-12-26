"""The Help page: the help topics (help_topics.py), opened with ? or F1 or the
title bar's Help on those of the page on show (help_over.py).

The topics are listed on the left under THIS SCREEN, REFERENCE, HOW-TO
GUIDES and ALL PAGES (topic_list), with a box that filters
them; the chosen topic's page is on the right, drawn from its Markdown
and scrolled to the topic. A `help:` link shows that topic; a web link
opens in the browser. Go there, the button under the list, turns back to the
page Help was opened on, at the chapter the topic describes.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from PySide6.QtCore import QEvent, Qt, QUrl
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFontMetricsF,
    QResizeEvent,
    QTextCharFormat,
    QTextCursor,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..help_topics import (
    KEYS,
    HelpGroup,
    HelpTopic,
    help_book,
    leads_to,
    page_text,
    topic_list,
)
from . import pictures
from .cards import PageHeader
from .places import at
from .plain_text import set_plain_tooltip
from .style.pieces import data_font, serif
from .style.tokens import DATA, VALUE, L, M, S
from .themes import Palette

#: An entry's topic id, on its list item.
_TOPIC = Qt.ItemDataRole.UserRole
#: The page's measure: about this many characters to a line, as a book's.
MEASURE = 75
#: Running text whose mean letter width sets the measure.
_SAMPLE = "The quick brown fox jumps over the lazy dog, and then rests a while. "


class MeasuredPage(QTextBrowser):
    """Help's page: the body in the book face at the value size, set to
    about MEASURE characters a line in a column centred in the space by
    the viewport's margins (a document's root frame ignores its own side
    margins). The wheel still scrolls over the bands beside the column."""

    def __init__(self) -> None:
        super().__init__()
        body = serif(VALUE)
        self.setFont(body)
        self.document().setDefaultFont(body)
        # The column holds MEASURE characters of running text plus the
        # document's margins. A sentence's mean advance, not the font's
        # average character width, which runs wide for a book face.
        mean = QFontMetricsF(body).horizontalAdvance(_SAMPLE) / len(_SAMPLE)
        self.measure = round(mean * MEASURE + 2 * self.document().documentMargin())

    def resizeEvent(self, event: QResizeEvent) -> None:
        bar = self.verticalScrollBar()
        room = self.contentsRect().width() - (bar.width() if bar.isVisible() else 0)
        side = max(0, (room - self.measure) // 2)
        self.setViewportMargins(side, 0, side, 0)
        super().resizeEvent(event)

    def event(self, event: QEvent) -> bool:
        # A wheel over the bands beside the column lands on the frame, not
        # the viewport, and a scroll area leaves it unhandled there.
        if event.type() == QEvent.Type.Wheel and isinstance(event, QWheelEvent):
            QApplication.sendEvent(self.viewport(), event)
            return True
        return super().event(event)


class TopicList(QListWidget):
    """The topics under their headings. A title too long for the list ends in
    "…", with the whole of it as its tooltip."""

    def __init__(self) -> None:
        super().__init__()
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def fill(self, groups: Sequence[HelpGroup]) -> None:
        self.clear()
        for group in groups:
            heading = QListWidgetItem(group.heading, self)
            heading.setFlags(Qt.ItemFlag.NoItemFlags)
            font = heading.font()
            font.setBold(True)
            heading.setFont(font)
            for entry in group.entries:
                indent = "    " * (2 if entry.indented else 1)
                item = QListWidgetItem(indent + entry.topic.title, self)
                item.setData(_TOPIC, entry.topic.id)
        self._tell_cut_titles()

    def topic_items(self) -> list[QListWidgetItem]:
        items = [self.item(row) for row in range(self.count())]
        return [item for item in items if item.data(_TOPIC) is not None]

    def _tell_cut_titles(self) -> None:
        room = self.viewport().width()
        for item in self.topic_items():
            cut = self.sizeHintForIndex(self.indexFromItem(item)).width() > room
            set_plain_tooltip(item, item.text().strip() if cut else "")

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._tell_cut_titles()


class HelpPage(QWidget):
    """Help, opened on `here` (the topic ids for the page it was opened
    from, most specific first; `where` names that page). `places` are the
    chapters of that page Go there can open, by help topic, and `go` opens
    one."""

    def __init__(
        self,
        p: Palette,
        here: Sequence[str],
        where: str,
        places: Mapping[str, str],
        go: Callable[[str], None],
    ) -> None:
        super().__init__()
        self.p = p
        self.here = here
        self.where = where
        self.places = places
        self.go = go
        self._page_shown: str | None = None
        #: The topic on show.
        self.topic_id = ""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(L, M, M, S)
        outer.setSpacing(S)
        self.header = PageHeader("Help", f"Opened on {where}", p, "help")
        self.set_compact = self.header.set_compact
        outer.addWidget(self.header)
        self.filter = at(QLineEdit(), "Help", "filter")
        self.filter.setPlaceholderText("Filter topics")
        self.filter.setAccessibleName("Filter topics")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._list)
        self.topics = at(TopicList(), "Help", "topics")
        self.topics.setAccessibleName("Topics")
        self.topics.currentItemChanged.connect(self._chosen)
        # A click on the row already chosen goes back to its topic.
        self.topics.itemClicked.connect(self._chosen)
        side = QWidget()
        column = QVBoxLayout(side)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.filter)
        column.addWidget(self.topics, 1)
        self.go_there = at(QPushButton("Go there"), "Help", "go there")
        set_plain_tooltip(self.go_there, "Close Help and open this part of the page")
        self.go_there.clicked.connect(lambda: self.go(self.places[self.topic_id]))
        column.addWidget(self.go_there)
        self.page = at(MeasuredPage(), "Help", "page")
        self.page.setAccessibleName("Topic")
        self.page.setOpenLinks(False)
        self.page.anchorClicked.connect(self._link)
        self.page.setStyleSheet(
            f"QTextBrowser {{ background:{p['surface']}; color:{p['foreground']};"
            " border:none; padding:8px 14px; }"
        )
        self.split = QSplitter()
        self.split.addWidget(side)
        self.split.addWidget(self.page)
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([300, 900])
        row = QHBoxLayout()
        row.addWidget(self.split)
        outer.addLayout(row, 1)
        self._list()

    def start(self, before: HelpPage | None = None) -> None:
        """Show the first topic of the screen, or Keys if it has none yet; or
        what `before`, the Help drawn again in this one's place, showed. Once
        it has its size, which says how far down a topic is."""
        if before is None:
            known = help_book().topics
            first = next((id for id in self.here if id in known), KEYS)
            self.show_topic(first)
            return
        self.split.setSizes(before.split.sizes())
        self.filter.setText(before.filter.text())
        self.show_topic(before.topic_id)
        self.page.verticalScrollBar().setValue(before.page.verticalScrollBar().value())

    # The topic list

    def _list(self, query: str = "") -> None:
        self.topics.blockSignals(True)
        self.topics.fill(topic_list(help_book(), self.here, query))
        self.topics.blockSignals(False)
        if query.strip() and (found := self.topics.topic_items()):
            self.topics.setCurrentItem(found[0])

    def _chosen(self, item: QListWidgetItem | None) -> None:
        if item is not None and (topic_id := item.data(_TOPIC)):
            self._show(topic_id)

    # The page

    def show_topic(self, topic_id: str) -> None:
        """Show `topic_id`, and choose its first row in the list: for a topic
        not listed, the page it is on, or no row if that isn't either."""
        topic = help_book().topics.get(topic_id)
        if topic is None:
            return
        rows = {
            self.topics.item(row).data(_TOPIC): row
            for row in reversed(range(self.topics.count()))
        }
        self.topics.setCurrentRow(rows.get(topic_id, rows.get(topic.page_id, -1)))
        self._show(topic_id)

    def _show(self, topic_id: str) -> None:
        topic = help_book().topics.get(topic_id)
        if topic is None:
            return
        self.topic_id = topic_id
        self.go_there.setEnabled(topic_id in self.places)
        if topic.page_id != self._page_shown:
            self._page_shown = topic.page_id
            self.page.setMarkdown(page_text(help_book(), topic_id) or "")
            self._rubricate()
        self._scroll_to(topic)

    def _rubricate(self) -> None:
        """Set the page's headings in the serif, in the heading colour,
        as the rest of the app's are, and its inline code and key names
        (marked fixed pitch; a code block is set in the monospace family
        instead, and keeps it) in the data face. The ranges are found
        first and applied together in one edit block, since merging a
        format can split the fragments being walked and relayout on each
        call."""
        heading = QTextCharFormat()
        heading.setForeground(QColor(self.p["heading"]))
        heading.setFontFamilies([pictures.SERIF])
        link = QTextCharFormat()
        link.setForeground(QColor(self.p["primary"]))
        code = QTextCharFormat()
        code.setFont(data_font(DATA))
        code.setFontFixedPitch(False)
        document = self.page.document()
        # A long page is laid out a part at a time. An edit before the rest is
        # laid out leaves the end of it with no height, so it isn't drawn.
        document.size()
        ranges: list[tuple[int, int, QTextCharFormat]] = []
        block = document.begin()
        while block.isValid():
            if block.blockFormat().headingLevel():
                ranges.append((block.position(), block.length() - 1, heading))
            fragments = block.begin()
            while not fragments.atEnd():
                fragment = fragments.fragment()
                found = fragment.charFormat() if fragment.isValid() else None
                if found is not None and found.isAnchor():
                    ranges.append((fragment.position(), fragment.length(), link))
                elif found is not None and found.fontFixedPitch():
                    ranges.append((fragment.position(), fragment.length(), code))
                fragments += 1
            block = block.next()
        cursor = QTextCursor(document)
        cursor.beginEditBlock()
        for start, length, format_ in ranges:
            cursor.setPosition(start)
            cursor.setPosition(start + length, QTextCursor.MoveMode.KeepAnchor)
            cursor.mergeCharFormat(format_)
        cursor.endEditBlock()

    def _scroll_to(self, topic: HelpTopic) -> None:
        """Scroll the page to `topic`'s heading, whose words no other heading
        on the page has; to its top for a page."""
        document = self.page.document()
        top = 0.0
        block = document.begin()
        while topic.id != topic.page_id and block.isValid():
            if block.blockFormat().headingLevel() and block.text() == topic.title:
                top = document.documentLayout().blockBoundingRect(block).top()
                break
            block = block.next()
        self.page.verticalScrollBar().setValue(int(top))

    def _link(self, url: QUrl) -> None:
        found = leads_to(help_book(), url.toString())
        if isinstance(found, HelpTopic):
            self.show_topic(found.id)
        elif found is not None:
            QDesktopServices.openUrl(url)
