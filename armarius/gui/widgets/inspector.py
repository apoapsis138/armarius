"""The inspector: what a chosen row says, beside its list."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPaintEvent, QPixmap, QResizeEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from ...catalog import Citation
from ...markup import BULLET, escape, markdown_text
from ...port import Passage, Summary
from ...rules import Breakdown
from .. import motion, pictures
from ..cards import as_written
from ..markup_html import to_html
from ..places import at
from ..plain_text import plain_label, rich_label
from ..style import gilding, liveries
from ..style.paper import lift
from ..style.pieces import heading as heading_font
from ..style.pieces import serif, text
from ..style.tokens import HEADING, HINT, VALUE, XL, S
from ..themes import Palette
from .layouts import button_row, discard, rule

#: What the inspector shows beside a title: an SVG symbol, or a picture.
Symbol = Path | QPixmap | None

#: Under every idle summary: what the Inspector is for.
IDLE_HINT = "Choose anything on the page to see it here."

#: Label for the button that opens an abridged entry's full book text.
READ_IN_FULL = "Read in full"

#: Under an abridged description: how to see the rest.
LONG_ENTRY_HINT = f"A long entry: {READ_IN_FULL} shows all of it."


@dataclass(frozen=True, slots=True, kw_only=True)
class Manner:
    """How a `Summary` is set out under its title."""

    #: Whether the facts' names are in bold.
    bold: bool = False
    #: How many of the facts share the first line.
    together: int = 1
    #: Whether a total comes in bold after its terms, not before them.
    total_last: bool = False
    #: Where it is printed: on a line of its own, beside the description, or
    #: left out.
    source: Literal["line", "aside", "none"] = "line"
    #: What to say under the title in place of what kind of thing it is, which
    #: then opens the words, after its name.
    under: str = ""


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
) -> str:
    """Format a port `Summary` (with optional `Breakdown` and `Citation`) into
    the app's markup for the Inspector, `manner` saying how it is set out.
    `problem` is something wrong with its page, said under its facts."""
    label = "b" if manner.bold else "$label"
    facts = [
        f"[{label}]{escape(fact.label)}:[/] {escape(fact.value) if fact.value else '—'}"
        for fact in summary.facts
    ]
    if manner.total_last:
        facts = [
            f"[b]{escape(f'{each.label} {each.value}')}[/]" for each in summary.facts
        ]
    facts[: manner.together] = [" ".join(facts[: manner.together])] if facts else []
    if problem:
        facts.append(f"[$text-error]✘[/] {escape(problem)}")
    terms: list[str] = []
    if breakdown is not None:
        for term in breakdown.lines:
            where = escape(term.citation.printed)
            terms.append(
                f"[$label]{escape(term.label)}:[/] {term.amount:+d} [dim]({where})[/]"
            )
        terms += [f"[dim]{escape(note)}[/]" for note in breakdown.notes]
    printed = escape(citation.printed) if citation is not None else ""
    description = [markdown_text(summary.description)] if summary.description else []
    if printed and manner.source == "aside":
        description.append(f"[dim]({printed})[/]")
    named = f"[b]{escape(summary.title)}[/] [dim]{escape(summary.subtitle)}[/]"
    if manner.under:
        facts.insert(0, named)
    passages = [
        [_opening(each), *(f"{BULLET} {escape(line)}" for line in each.lines)]
        for each in summary.passages
    ]
    parts = [
        *passages,
        *((terms, facts) if manner.total_last else (facts, terms)),
        description,
        [f"[dim]{LONG_ENTRY_HINT}[/]"] if description and summary.abridged else [],
        [escape(summary.note)] if summary.note else [],
    ]
    if printed and manner.source == "line":
        parts.append([f"[$label]Source:[/] [i]{printed}[/i]"])
    if idle:
        parts.append([f"[dim]{IDLE_HINT}[/]"])
    return "\n\n".join("\n".join(part) for part in parts if part)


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


#: Where the inspector's text starts, from its left and right edges.
INSPECTOR_MARGIN = 26


#: The setting that remembers the inspector folded away.
INSPECTOR_FOLDED = "inspector_pane_collapsed"


def _reading_dialog(
    parent: QWidget,
    p: Palette,
    summary: Summary,
    citation: Citation | None,
) -> QDialog:
    """Read-only window showing an abridged entry's complete book text."""
    dialog = QDialog(parent)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
    dialog.setWindowTitle(summary.title)
    dialog.resize(620, 520)
    outer = QVBoxLayout(dialog)
    outer.setContentsMargins(INSPECTOR_MARGIN, XL, INSPECTOR_MARGIN, XL)
    title = as_written(
        text(summary.title, p["heading"], heading_font(HEADING, p), wrap=True)
    )
    outer.addWidget(title)
    if summary.subtitle:
        outer.addWidget(
            as_written(
                text(summary.subtitle, p["label"], serif(HINT, italic=True), wrap=True)
            )
        )
    outer.addWidget(rule(p))
    parts = [markdown_text(summary.full_description)]
    if citation is not None:
        parts.append("")
        parts.append(f"[$label]Source:[/] [i]{escape(citation.printed)}[/i]")
    body = rich_label(to_html("\n".join(parts), p))
    body.setFont(serif(VALUE))
    body.setWordWrap(True)
    body.setAlignment(Qt.AlignmentFlag.AlignTop)
    body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setWidget(body)
    outer.addWidget(scroll, 1)
    close = QPushButton("Close")
    close.setObjectName("edit")
    close.clicked.connect(dialog.accept)
    outer.addWidget(button_row(close, align_right=True))
    return dialog


class Inspector(QFrame):
    """The panel beside every chapter that shows what was last chosen: a
    symbol, a title, a line under it and the details (app markup) in the
    serif, on a gilt leaf (gilding.gilt_leaf). A new item inks in."""

    #: How far a new item's title drifts up as it inks in, in pixels.
    DRIFT = 4

    #: Told each time an item is shown (show_item), so what was chosen
    #: before can let go of its outline.
    shown = Signal()

    def __init__(self, p: Palette) -> None:
        super().__init__()
        self.p = p
        self.setObjectName("inspector")
        lift(self, p, blur=24, drop=0)
        self.setMinimumWidth(280)
        column = QVBoxLayout(self)
        column.setContentsMargins(INSPECTOR_MARGIN, XL, INSPECTOR_MARGIN, XL)
        top = self.top = QHBoxLayout()
        self.action: QWidget | None = None
        self._reading: QDialog | None = None
        self.symbol = plain_label()
        top.addWidget(self.symbol)
        self.title = as_written(
            text("", p["heading"], heading_font(HEADING, p), wrap=True)
        )
        self.title.setContentsMargins(0, 0, 0, self.DRIFT)
        top.addWidget(self.title, 1)
        column.addLayout(top)
        self.subtitle = as_written(
            text("", p["label"], serif(HINT, italic=True), wrap=True)
        )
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

        def step(value: float) -> None:
            ink.at = value
            drift = round(self.DRIFT * (1 - min(1.0, value * 1.5)))
            self.title.setContentsMargins(0, drift, 0, self.DRIFT - drift)
            ink.update()

        ink.show()
        ink.raise_()
        motion.tween(ink, step, motion.SLOW, name="ink", done=ink.hide)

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
        self._ink_in()
        self._drop_extras()
        self.extra = extra
        if extra is not None:
            self.under.insertWidget(2, extra)
        self.action = action
        if action is not None:
            self.top.addWidget(action, 0, Qt.AlignmentFlag.AlignTop)
        self.title.setText(title)
        self.subtitle.setText(subtitle)
        self.subtitle.setVisible(bool(subtitle))
        self.body.setText(to_html(markup, self.p))
        if symbol is None:
            self.symbol.hide()
        else:
            if isinstance(symbol, Path):
                symbol = pictures.pixmap(symbol, self.p["heading"], 34, 2.0)
            self.symbol.setPixmap(symbol)
            self.symbol.show()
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
        shown_extra = extra
        if summary.abridged and summary.full_description:
            read_button = at(QPushButton(READ_IN_FULL), "Inspector", READ_IN_FULL)
            read_button.setObjectName("edit")
            read_button.clicked.connect(
                lambda _checked=False, s=summary, c=citation: self._open_reading(s, c)
            )
            read_row = button_row(read_button)
            if shown_extra is None:
                shown_extra = read_row
            else:
                box = QWidget()
                stack = QVBoxLayout(box)
                stack.setContentsMargins(0, 0, 0, 0)
                stack.addWidget(shown_extra)
                stack.addWidget(read_row)
                shown_extra = box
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
            ),
            symbol=symbol,
            action=action,
            extra=shown_extra,
        )

    def _open_reading(self, summary: Summary, citation: Citation | None) -> None:
        if self._reading is not None and isValid(self._reading):
            self._reading.close()
        owner = self.window()
        dialog = _reading_dialog(owner, self.p, summary, citation)
        self._reading = dialog

        def forget() -> None:
            if self._reading is dialog:
                self._reading = None

        dialog.destroyed.connect(forget)
        dialog.show()

    def say_under(self, markup: str) -> None:
        """Say more under the words of the item shown, in place of what was
        last said there; nothing for no words."""
        self.added.setText(to_html(markup, self.p))
        self.added.setVisible(bool(markup))

    def _drop_extras(self) -> None:
        """Take away what was said of the last item, its switch and pictures."""
        self.say_under("")
        for widget in (self.extra, self.action):
            if widget is not None:
                discard(widget)
        self.extra = self.action = None

    def showing(self, title: str, subtitle: str) -> bool:
        """Whether the item shown has this title and line."""
        return (self.title.text(), self.subtitle.text()) == (title, subtitle)

    def clear(self) -> None:
        """Show nothing, as when the item shown has gone from its list:
        no ink, and nothing told (`shown`), as nothing new is shown."""
        self._drop_extras()
        self.title.setText("")
        self.subtitle.setText("")
        self.subtitle.hide()
        self.body.setText("")
        self.symbol.hide()
