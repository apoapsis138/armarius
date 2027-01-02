"""The inspector: what a chosen row says, beside its list."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from PySide6.QtCore import QEvent, QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPaintEvent, QPixmap, QResizeEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...catalog import SHIPPED_CODES, BookCodes, Citation
from ...markup import BULLET, escape, markdown_text
from ...port import Passage, Summary
from ...rules import Breakdown
from .. import motion, pictures
from ..markup_html import marked, to_html
from ..places import at
from ..plain_text import plain_label, rich_label
from ..style import gilding, liveries
from ..style.paper import lift
from ..style.pieces import heading as heading_font
from ..style.pieces import serif, text
from ..style.tokens import HEADING, HINT, VALUE, XL, S
from ..themes import Palette
from .layouts import discard, rule
from .reading import LEAF_MARGIN, Reading

#: Opens an abridged entry's complete book text in its own reading window.
MORE = "More"

#: What the inspector shows beside a title: an SVG symbol, or a picture.
Symbol = Path | QPixmap | None

#: Under every idle summary: what the Inspector is for.
IDLE_HINT = "Choose anything on the page to see it here."


@dataclass(frozen=True, slots=True, kw_only=True)
class Manner:
    """How a `Summary` is set out under its title."""

    #: Whether the facts' names are in bold.
    bold: bool = False
    #: How many of the facts share the first line.
    together: int = 1
    #: Whether a total comes in bold after its terms, not before them.
    total_last: bool = False
    #: Where it is printed: on a line of its own, or beside the description.
    source: Literal["line", "aside"] = "line"
    #: What to say under the title in place of what kind of thing it is, which
    #: then opens the words, after its name.
    under: str = ""
    #: Whether a passage is a bold title over dotted lines, or plain lines with
    #: its names in bold wherever they stand.
    listed: Literal["dotted", "plain"] = "dotted"
    #: Whether the facts' names have no colon, and the note is in their ink.
    quiet: bool = False


class Inspect(Protocol):
    """Show a chosen item in a page's Inspector."""

    def __call__(
        self,
        title: str,
        subtitle: str,
        markup: str,
        symbol: Symbol = None,
        action: QWidget | None = None,
        extra: QWidget | None = None,
    ) -> None: ...


PLAIN = Manner()


def summary_markup(
    summary: Summary,
    *,
    breakdown: Breakdown | None = None,
    citation: Citation | None = None,
    manner: Manner = PLAIN,
    idle: bool = False,
    problem: str = "",
    book_codes: BookCodes,
) -> str:
    """Format a port `Summary` (with optional `Breakdown` and `Citation`) into
    the app's markup for the Inspector, `manner` saying how it is set out.
    `problem` is something wrong with its page, said under its facts."""
    label, colon = "b" if manner.bold else "$label", "" if manner.quiet else ":"
    facts = [
        f"[{label}]{escape(fact.label)}{colon}[/] "
        f"{escape(fact.value) if fact.value else '—'}"
        for fact in summary.facts
    ]
    if manner.total_last:
        facts = [
            f"[b]{escape(f'{each.label} {each.value}')}[/]" for each in summary.facts
        ]
    facts[: manner.together] = [" ".join(facts[: manner.together])] if facts else []
    if problem:
        facts.append(marked(f"✘ {problem}"))
    facts += [
        f"{marked(each.mark)} {f'[b]{escape(each.opens)}[/]' if each.opens else ''}"
        f"{escape(each.words)}"
        for each in summary.remarks
    ]
    terms: list[str] = []
    if breakdown is not None:
        for term in breakdown.terms:
            where = escape(term.citation.printed_with(book_codes))
            terms.append(
                f"[$label]{escape(term.label)}:[/] {term.amount:+d} [dim]({where})[/]"
            )
        terms += [f"[dim]{escape(note)}[/]" for note in breakdown.notes]
    description = [_described(summary)] if summary.description else []
    if citation is not None and manner.source == "aside":
        description.append(f"[dim]({escape(citation.printed_with(book_codes))})[/]")
    named = f"[b]{escape(summary.title)}[/] [dim]{escape(summary.subtitle)}[/]"
    if manner.under:
        facts.insert(0, named)
    passages = [
        [_opening(each), *(f"{BULLET} {escape(line)}" for line in each.lines)]
        if manner.listed == "dotted"
        else [
            f"[$label]{escape(each.title)}[/]",
            *(_named(each, n) for n in each.lines),
        ]
        for each in summary.passages
    ]
    note = escape(summary.note)
    parts = [
        *passages,
        *((terms, facts) if manner.total_last else (facts, terms)),
        description,
        [f"[$label]{note}[/]" if manner.quiet else note] if note else [],
    ]
    if citation is not None and manner.source == "line":
        parts.append([f"[$label]Source:[/] [i]{escape(citation.in_full)}[/i]"])
    if idle:
        parts.append([f"[dim]{IDLE_HINT}[/]"])
    return "\n\n".join("\n".join(part) for part in parts if part)


def _described(summary: Summary) -> str:
    """Its description, with the titles of books in italic."""
    if summary.titles is None:
        return markdown_text(summary.description)
    told, rest = "", summary.description
    for title in summary.titles:
        before, found, after = rest.partition(title)
        if found:
            told += f"{escape(before)}[i]{escape(title)}[/i]"
            rest = after
    return told + escape(rest)


def _named(passage: Passage, line: str) -> str:
    """A line of it, with each name in it in bold."""
    if not passage.names:
        return escape(line)
    # The longest first, so a name is never taken for part of another.
    names = sorted(passage.names, key=len, reverse=True)
    told = re.split(rf"(?<!\w)({'|'.join(map(re.escape, names))})(?!\w)", line)
    return "".join(
        f"[b]{escape(part)}[/]" if n % 2 else escape(part)
        for n, part in enumerate(told)
    )


def _opening(passage: Passage) -> str:
    """Its title in bold, or in red if it says what is wrong, and what ends the
    sentence it opens."""
    if not passage.title:
        return escape(passage.lead)
    ink = "$text-error" if passage.problem else "b"
    return f"[{ink}]{escape(passage.title)}[/]{escape(passage.lead)}"


class InkingIn(QWidget):
    """Laid over the inspector while a new item inks in: the bare leaf,
    fading away to show the words on it (for the first part of `at`, 0
    to 1), and a band of light crossing the gilt from left to right. It
    takes no clicks."""

    def __init__(self, inspector: QWidget, p: Palette) -> None:
        super().__init__(inspector)
        self.p, self.at = p, 1.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        rect = QRectF(self.rect())
        bare = 1 - min(1.0, self.at * 1.5)
        if bare > 0:
            painter.setOpacity(bare)
            gilding.gilt_leaf(painter, rect, self.p)
            painter.setOpacity(1.0)
        gilding.sheen(painter, rect, self.at)
        painter.end()


#: The setting that remembers the inspector folded away.
INSPECTOR_FOLDED = "inspector_pane_collapsed"


class Inspector(QFrame):
    """The panel beside every chapter that shows what was last chosen: a
    symbol, a title, a line under it and the details (app markup) in the
    serif, on a gilt leaf (gilding.gilt_leaf). A new item inks in."""

    #: How far a new item's title drifts up as it inks in, in pixels.
    DRIFT = 4

    #: Told each time an item is shown (show_item), so what was chosen
    #: before can let go of its outline.
    shown = Signal()

    def __init__(self, p: Palette, *, book_codes: BookCodes = SHIPPED_CODES) -> None:
        super().__init__()
        self.p, self.book_codes = p, book_codes
        self.setObjectName("inspector")
        lift(self, p, blur=24, drop=0)
        self.setMinimumWidth(280)
        column = self._column = QVBoxLayout(self)
        column.setContentsMargins(LEAF_MARGIN, XL, LEAF_MARGIN, XL)
        top = self.top = QHBoxLayout()
        self.action: QWidget | None = None
        self.reading = Reading()
        self.symbol = plain_label()
        top.addWidget(self.symbol)
        self.title = text("", p["heading"], heading_font(HEADING, p), wrap=True)
        self.title.setContentsMargins(0, 0, 0, self.DRIFT)
        top.addWidget(self.title, 1)
        column.addLayout(top)
        self.subtitle = text("", p["label"], serif(HINT, italic=True), wrap=True)
        column.addWidget(self.subtitle)
        column.addWidget(rule(p))
        #: The words, and those said under them until another item is shown.
        self.body, self.added = rich_label(), rich_label()
        words = QWidget()
        self.under = QVBoxLayout(words)
        self.under.setContentsMargins(0, 0, 0, 0)
        for said in (self.body, self.added):
            said.setFont(serif(VALUE))
            said.setWordWrap(True)
            said.setAlignment(Qt.AlignmentFlag.AlignTop)
            said.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.under.addWidget(said)
        self.added.setContentsMargins(0, S, 0, 0)
        self.added.hide()
        self.under.addStretch(1)
        #: What `show_item` put under the words.
        self.extra: QWidget | None = None
        #: What `show_summary` pinned at the panel's foot outside the scroll area.
        self.foot: QWidget | None = None
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(words)
        column.addWidget(area, 1)
        self.ink = InkingIn(self, p)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        gilding.gilt_leaf(painter, QRectF(self.rect()), self.p)
        # A House theme's mark, watermarked faintly at the leaf's foot.
        liveries.look(self.p).inspector_mark(
            painter, QRectF(self.rect()).adjusted(14, 14, -14, -14), self.p
        )
        painter.end()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.ink.setGeometry(self.rect())

    def _ink_in(self) -> None:
        """The new item inks in on the leaf, its title drifting up a few
        pixels, as a sheen of light crosses the gilt."""
        if not self.isVisible():
            return
        ink = self.ink
        ink.setGeometry(self.rect())
        ink.show()
        ink.raise_()
        # Flush pending polish and layout from show_item (and newly added widgets)
        # before displacing the title so the layout does not snap it back to rest.
        QApplication.sendPostedEvents(None, QEvent.Type.PolishRequest)
        QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
        if (layout := self.layout()) is not None:
            layout.activate()

        def step(value: float) -> None:
            ink.at = value
            drift = round(self.DRIFT * (1 - min(1.0, value * 1.5)))
            self.title.move(self.title.x(), self.top.geometry().top() + drift)
            ink.update()

        def done() -> None:
            self.title.move(self.title.x(), self.top.geometry().top())
            ink.hide()

        motion.tween(ink, step, motion.SLOW, name="ink", done=done)

    def show_item(
        self,
        title: str,
        subtitle: str,
        markup: str,
        symbol: Symbol = None,
        action: QWidget | None = None,
        extra: QWidget | None = None,
    ) -> None:
        """Show an item: `symbol` is an Art's or House's SVG, drawn small in
        the heading colour, or a picture already drawn (an Ability's mark),
        shown at its own size; `action` goes at the top right (a switch),
        and `extra` under the words (pictures of the choices)."""
        self._drop_extras()
        self.extra = extra
        if extra is not None:
            self.under.insertWidget(2, extra)
            extra.show()
        self.action = action
        if action is not None:
            self.top.addWidget(action, 0, Qt.AlignmentFlag.AlignTop)
            action.show()
        self.title.setText(title)
        self.subtitle.setText(subtitle)
        self.subtitle.setVisible(bool(subtitle))
        self.body.setText(to_html(markup, self.p))
        self.body.setVisible(bool(markup))
        if symbol is None:
            self.symbol.hide()
        else:
            if isinstance(symbol, Path):
                symbol = pictures.pixmap(symbol, self.p["heading"], 34, 2.0)
            self.symbol.setPixmap(symbol)
            self.symbol.show()
        self._ink_in()
        self.shown.emit()

    def show_summary(
        self,
        summary: Summary,
        *,
        breakdown: Breakdown | None = None,
        citation: Citation | None = None,
        symbol: Symbol = None,
        action: QWidget | None = None,
        extra: QWidget | None = None,
        manner: Manner = PLAIN,
        idle: bool = False,
        problem: str = "",
    ) -> None:
        """Show a port `Summary` (and optional `Breakdown` and `Citation`)."""
        self.show_item(
            summary.title,
            manner.under or summary.subtitle,
            summary_markup(
                summary,
                breakdown=breakdown,
                citation=citation,
                manner=manner,
                idle=idle,
                problem=problem,
                book_codes=self.book_codes,
            ),
            symbol=symbol,
            action=action,
            extra=extra,
        )
        if summary.abridged and summary.full_description:
            more_button = at(QPushButton(MORE), "Inspector", MORE)
            more_button.setObjectName("edit")
            more_button.clicked.connect(
                lambda: self.reading.open(self.window(), self.p, summary, citation)
            )
            foot = QWidget()
            row = QHBoxLayout(foot)
            row.setContentsMargins(0, S, 0, 0)
            row.addStretch(1)
            row.addWidget(more_button)
            row.addStretch(1)
            self.foot = foot
            self._column.addWidget(foot)
            foot.show()
            self._ink_in()

    def say_under(self, markup: str) -> None:
        """Say more under the words of the item shown, in place of what was
        last said there; nothing for no words."""
        self.added.setText(to_html(markup, self.p))
        self.added.setVisible(bool(markup))

    def _drop_extras(self) -> None:
        """Take away what was said of the last item, its switch, foot and pictures."""
        self.say_under("")
        for widget in (self.extra, self.action, self.foot):
            if widget is not None:
                discard(widget)
        self.extra = self.action = self.foot = None

    def showing(self, title: str, subtitle: str) -> bool:
        """Whether the item shown has this title and line."""
        return (self.title.text(), self.subtitle.text()) == (title, subtitle)
