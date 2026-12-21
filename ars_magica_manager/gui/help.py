"""The Help page: the help pages (help_text.py), opened with ? or F1 or
the top bar's Help on the help for the page on show.

The topics are listed on the left under THIS SCREEN, REFERENCE, HOW-TO
GUIDES and ALL PAGES (help_text.contents), with a box that filters
them; the chosen topic's page is on the right, drawn from its Markdown
and scrolled to the topic. A `help:` link shows that topic; a web link
opens in the browser. Go there (the button under the list, or a `go:`
link) turns back to the page Help was opened from, at the chapter the topic
describes.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, Qt, QUrl
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFontMetricsF,
    QResizeEvent,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .. import help_text as ht
from . import pictures
from .pages import page_header
from .style.pieces import data_font, own_sheet, serif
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


class HelpPage(QWidget):
    """Help, opened on `here` (the topic ids for the page it was opened
    from, most specific first; `where` names that page). `places` are the
    chapters of that page Go there can open, by help topic, and `go` opens
    one."""

    def __init__(
        self,
        p: Palette,
        here: list[str],
        where: str = "",
        places: dict[str, str] | None = None,
        go: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        self.p = p
        self.book = ht.book()
        self.here = here
        self.places = places or {}
        self.go = go
        self._page_shown: str | None = None
        #: The topic on show.
        self.topic_id: str | None = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(L, M, M, S)
        outer.setSpacing(S)
        self.header = page_header(
            "Help", f"Opened on {where}" if where else "", p, "help"
        )
        outer.addWidget(self.header)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter topics")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._list)
        self.topics = QListWidget()
        self.topics.currentItemChanged.connect(self._chosen)
        side = QWidget()
        column = QVBoxLayout(side)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.filter)
        column.addWidget(self.topics, 1)
        self.go_there = QPushButton("Go there")
        self.go_there.setToolTip("Close Help and open this part of the page")
        self.go_there.clicked.connect(lambda: self.go_to(self.topic_id or ""))
        column.addWidget(self.go_there)
        #: Why a Go there link can't be followed from here.
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setStyleSheet(own_sheet(f"color:{p['text-warning']};"))
        self.note.hide()
        column.addWidget(self.note)
        self.page = MeasuredPage()
        self.page.setOpenLinks(False)
        self.page.anchorClicked.connect(self._link)
        self.page.setStyleSheet(
            f"QTextBrowser {{ background:{p['surface']}; color:{p['foreground']};"
            " border:none; padding:8px 14px; }"
        )
        split = QSplitter()
        split.addWidget(side)
        split.addWidget(self.page)
        split.setStretchFactor(1, 1)
        split.setSizes([300, 900])
        row = QHBoxLayout()
        row.addWidget(split)
        outer.addLayout(row, 1)
        self._list()
        start = self._here()
        self.show_topic(start[0] if start else "keys")

    def _here(self) -> list[str]:
        return [t for t in dict.fromkeys(self.here) if t in self.book.topics]

    # The topic list

    def _list(self, query: str = "") -> None:
        self.topics.blockSignals(True)
        self.topics.clear()
        for heading, entries in ht.contents(self.book, self.here, query):
            item = QListWidgetItem(heading, self.topics)
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            font = item.font()
            font.setBold(True)
            item.setFont(font)
            for entry in entries:
                listed = QListWidgetItem(
                    "    " * (entry.indent + 1) + entry.title, self.topics
                )
                listed.setData(_TOPIC, entry.id)
        self.topics.blockSignals(False)
        if query.strip():
            first = self._item(lambda _item: True)
            if first is not None:
                self.topics.setCurrentItem(first)

    def entries(self) -> list[str]:
        """The topic list as shown: headings and titles."""
        return [self.topics.item(i).text().strip() for i in range(self.topics.count())]

    def _item(
        self, matches: Callable[[QListWidgetItem], bool]
    ) -> QListWidgetItem | None:
        for i in range(self.topics.count()):
            item = self.topics.item(i)
            if item.data(_TOPIC) is not None and matches(item):
                return item
        return None

    def _chosen(self, item: QListWidgetItem | None) -> None:
        topic_id = item.data(_TOPIC) if item is not None else None
        if topic_id:
            self._show(topic_id)

    # The page

    def show_topic(self, topic_id: str) -> None:
        """Choose `topic_id` in the list (its first listing) and show it;
        a topic on a page, not listed, is shown all the same."""
        item = self._item(lambda listed: listed.data(_TOPIC) == topic_id)
        if item is not None:
            self.topics.setCurrentItem(item)
        else:
            self._show(topic_id)

    def _show(self, topic_id: str) -> None:
        found = ht.page_text(self.book, topic_id)
        if found is None:
            return
        page_id, markdown = found
        self.topic_id = topic_id
        self.go_there.setEnabled(self.go is not None and topic_id in self.places)
        self.note.hide()
        if page_id != self._page_shown:
            self._page_shown = page_id
            self.page.setMarkdown(markdown)
            self._rubricate()
        self._scroll_to(topic_id)

    def show_plain(self, title: str, words: str) -> None:
        """Show `words` as plain text under `title`: never drawn as Markdown
        or HTML, for text from outside the app (an App update's notes)."""
        self.topics.blockSignals(True)
        self.topics.setCurrentRow(-1)
        self.topics.blockSignals(False)
        self.topic_id = None
        self._page_shown = None
        self.go_there.setEnabled(False)
        self.note.hide()
        self.page.setPlainText(f"{title}\n\n{words}")
        self.page.verticalScrollBar().setValue(0)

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

    def _scroll_to(self, topic_id: str) -> None:
        """Scroll the page to `topic_id`'s heading (its top for a page)."""
        bar = self.page.verticalScrollBar()
        topic = self.book.topic(topic_id)
        if topic is None or topic.level < 3:
            bar.setValue(0)
            return
        found = self.page.document().find(
            topic.title, 0, QTextDocument.FindFlag.FindCaseSensitively
        )
        while not found.isNull() and found.block().blockFormat().headingLevel() == 0:
            found = self.page.document().find(
                topic.title, found, QTextDocument.FindFlag.FindCaseSensitively
            )
        if found.isNull():
            return
        found.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        bar.setValue(
            int(
                self.page.document()
                .documentLayout()
                .blockBoundingRect(found.block())
                .top()
            )
        )

    def go_to(self, place: str) -> None:
        """Go there: open `place` (a tab's or section's topic) on the page
        Help was opened from, or say why it can't be."""
        chapter = self.places.get(place)
        if self.go is not None and chapter is not None:
            self.go(chapter)
            return
        self.note.setText(self.book.not_here(place))
        self.note.show()

    def _link(self, url: QUrl) -> None:
        href = url.toString()
        if href.startswith(ht.GO):
            self.go_to(href.removeprefix(ht.GO))
        elif href.startswith("help:"):
            self.show_topic(href.removeprefix("help:"))
        elif href.startswith(("http://", "https://")):
            QDesktopServices.openUrl(url)

    def shown_text(self) -> str:
        """The page on show, as plain text."""
        return self.page.toPlainText()
