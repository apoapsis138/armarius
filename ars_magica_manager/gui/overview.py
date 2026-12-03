"""A record's Overview chapter on the desktop: what overviews.py works out
for it, drawn. The Summary (and the latest chapter under it) beside the
box of facts, stacking with the box on top when the chapter is narrow;
then each row of cards, three across (two when narrow), a click choosing
a card's Link for the row's Add Link, Edit, Delete and Open (the
record's Links verbs, section_verbs) and showing it in the Inspector, a
double-click opening its record; then the record's Favours, when the
Overview draws them, and the hint lines.

Pattern: Composite, as every chapter is: sections of widgets in the
Codex; the chapter never asks what kind of record it shows. The verbs
are the Links section's own table-driven SectionOps, drawn over cards
instead of a table."""

from __future__ import annotations

import html
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from PySide6.QtCore import Qt, SignalInstance
from PySide6.QtGui import QMouseEvent, QResizeEvent
from PySide6.QtWidgets import QBoxLayout, QGridLayout, QVBoxLayout, QWidget

from .. import artwork, overviews
from ..commands import SectionOps
from ..forms import go_to as go_to_forms
from ..forms import world as world_forms
from ..models import Neighbour, Saga
from .character_sheet import table_section
from .editing import (
    Chooser,
    RowVerb,
    Run,
    choose_cards,
    follower,
    hint_line,
    section,
    verb_buttons,
)
from .figures import fact_grid, prose
from .pages import card_title, symbol_label
from .style.pieces import CARDS_ACROSS, PAGE_MARGIN
from .style.tokens import HINT, VALUE, M, S
from .themes import Palette
from .widgets import ClickableCard, scrolling_page, serif, text

#: The chapter's width under which the facts box stacks above the
#: Summary and the cards go two across.
NARROW_BELOW = 900
NARROW_ACROSS = 2
#: The facts across the chapter, once the box stacks above the Summary.
FACTS_ACROSS = 3


class RecordCard(ClickableCard):
    """A record named on an Overview: a click chooses it, a double-click
    opens it (`opened`)."""

    def __init__(self, card: overviews.Card, p: Palette) -> None:
        super().__init__(p, pad=12)
        self.opened: Callable[[], None] = lambda: None
        kind = f"{card.kind} · {card.role}" if card.role else card.kind
        card_title(
            self, card.name, kind, p, symbol_label(artwork.icon(card.concept), p)
        )
        if card.note:
            note = text(card.note, p["foreground"], serif(HINT), wrap=True)
            note.setTextFormat(Qt.TextFormat.PlainText)
            self.column.addWidget(note)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        event.accept()
        self.opened()


class _Overview(QWidget):
    """The chapter's body, laid out anew when it crosses NARROW_BELOW."""

    def __init__(
        self, box: QBoxLayout, facts: QWidget, grids: list[QGridLayout]
    ) -> None:
        """`box` holds the facts box and the Summary; `facts` is the box's
        fact grid; `grids` hold the rows' cards."""
        super().__init__()
        self.box, self.facts, self.grids = box, facts, grids
        self.narrow: bool | None = None

    def arrange(self, narrow: bool) -> None:
        if narrow == self.narrow:
            return
        self.narrow = narrow
        # The box is added first: on the right when wide, on top when not.
        self.box.setDirection(
            QBoxLayout.Direction.TopToBottom
            if narrow
            else QBoxLayout.Direction.RightToLeft
        )
        # The facts one under another beside the Summary; across the
        # chapter above it.
        facts = self.facts.layout()
        if isinstance(facts, QGridLayout):
            _reflow(facts, FACTS_ACROSS if narrow else 1)
        across = NARROW_ACROSS if narrow else CARDS_ACROSS
        for grid in self.grids:
            _reflow(grid, across)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.arrange(event.size().width() + 2 * PAGE_MARGIN < NARROW_BELOW)


def _reflow(grid: QGridLayout, across: int) -> None:
    """Lay `grid`'s widgets out again, in their order, `across` a row of
    columns as wide as each other."""
    items = [grid.takeAt(0) for _ in range(grid.count())]
    widgets = [item.widget() for item in items if item is not None]
    for i, widget in enumerate(w for w in widgets if w is not None):
        grid.addWidget(widget, i // across, i % across)
    for column in range(max(across, grid.columnCount())):
        grid.setColumnStretch(column, 1 if column < across else 0)


def _latest(
    latest: overviews.Latest, p: Palette, open_chapter: Callable[[str], None]
) -> QWidget:
    """The latest chapter's line, run in after its label in small
    capitals (so the cards under it stay in sight on a laptop), its season
    a link to the Diary (its first words, when it has no season)."""
    link = latest.when or latest.words.split(" ")[0] or latest.chapter
    rest = f": {latest.words}" if latest.when else latest.words[len(link) :]
    label = (
        f'<span style="color:{p["label"]}; font-variant:small-caps">'
        "Latest chapter</span>&nbsp;&nbsp;"
    )
    line = text(
        f'{label}<a href="diary" style="color:{p["primary"]}; '
        f'text-decoration:underline">{html.escape(link)}</a>'
        f"{html.escape(rest)}",
        p["foreground"],
        serif(VALUE),
        wrap=True,
    )
    line.setTextFormat(Qt.TextFormat.RichText)
    line.setTextInteractionFlags(
        Qt.TextInteractionFlag.LinksAccessibleByMouse
        | Qt.TextInteractionFlag.LinksAccessibleByKeyboard
    )
    line.setToolTip(f"Open the {latest.chapter}")
    line.linkActivated.connect(lambda _href: open_chapter(latest.chapter))
    return line


@dataclass(frozen=True)
class PageParts:
    """What the Overview uses of the page it is on: its palette and run,
    its sections' verbs (section_verbs.ops_of), the Inspector's inspect
    and shown (a chosen card lets go once the Inspector shows something
    else), and how to turn to another chapter."""

    p: Palette
    run: Run
    ops: dict[str, SectionOps]
    inspect: Callable[[str, str, str], None]
    shown: SignalInstance | None
    open_chapter: Callable[[str], None]


#: The words of a card row's buttons: Add Link, as its empty line says.
LINK_NOUNS = ("Add Link", "Edit", "Delete")


def _row(
    saga: Saga, record: Neighbour, row: overviews.CardRow, page: PageParts
) -> tuple[QWidget, QGridLayout | None]:
    """A row of cards under its title, its section's Add Link, Edit and
    Delete and Open on the title's line; and the grid the cards are laid
    out in (None with no cards: the row says so instead). A click
    chooses a card's Link for the verbs and shows it in the Inspector."""
    p, run = page.p, page.run
    cards = list(row.cards)
    drawn = [RecordCard(card, p) for card in cards]
    for card, frame in zip(cards, drawn, strict=True):
        frame.opened = lambda card=card: run(
            go_to_forms.open_link(saga, record, card.link)
        )
        frame.clicked = lambda card=card: page.inspect(
            card.name, row.title, overviews.inspected(card)
        )
    chooser = Chooser()
    choose_cards(drawn, chooser, page.shown, rows=[card.link for card in cards])
    linked = {card.link for card in cards}
    opens: Sequence[RowVerb] = [
        (
            "Open",
            "open",
            lambda i: go_to_forms.open_link(saga, record, i),
            lambda i: i in linked and go_to_forms.opens(saga, record, i),
        )
    ]
    buttons = verb_buttons(
        page.ops[row.section], chooser, run, p, nouns=LINK_NOUNS, more=opens
    )
    if not cards:
        return section(row.title, p, hint_line(row.empty, p), buttons=buttons), None
    holder = QWidget()
    grid = QGridLayout(holder)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(M)
    for card in drawn:
        grid.addWidget(card)
    return section(row.title, p, holder, buttons=buttons), grid


def _favours(record: Neighbour, page: PageParts) -> QWidget:
    """The record's Favours, as its Standing chapter would list them."""
    return table_section(
        f"Favours ({len(record.favours)})",
        world_forms.favour_table(record),
        page.ops[world_forms.FAVOURS_SECTION],
        page.p,
        page.run,
    )


def overview_chapter(
    saga: Saga, record: Neighbour, shown: overviews.Overview, page: PageParts
) -> QWidget:
    """The Overview chapter of `record`, as `shown` works it out."""
    p = page.p
    summary = QWidget()
    column = QVBoxLayout(summary)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(S)
    column.addWidget(
        section(
            "Summary",
            p,
            prose(shown.summary, p)
            if shown.summary
            else text(shown.unwritten, p["dim"], serif(VALUE, italic=True), wrap=True),
        )
    )
    if shown.latest is not None:
        column.addWidget(_latest(shown.latest, p, page.open_chapter))
    column.addStretch(1)
    grid = fact_grid(shown.facts, p, 1, follow=follower(page.run))
    facts = section(shown.facts_title, p, grid)
    top = QWidget()
    box = QBoxLayout(QBoxLayout.Direction.RightToLeft, top)
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(M)
    box.addWidget(facts, 2, Qt.AlignmentFlag.AlignTop)
    box.addWidget(summary, 3)
    rows: list[QWidget] = []
    grids: list[QGridLayout] = []
    for row in shown.rows:
        part, cards = _row(saga, record, row, page)
        rows.append(part)
        if cards is not None:
            grids.append(cards)
    if shown.favours:
        rows.append(_favours(record, page))
    body = _Overview(box, grid, grids)
    stack = QVBoxLayout(body)
    stack.setContentsMargins(0, 0, 0, 0)
    stack.setSpacing(M)
    stack.addWidget(top)
    for part in rows:
        stack.addWidget(part)
    for words in shown.hints:
        stack.addWidget(hint_line(words, p))
    body.arrange(False)
    return scrolling_page(p, body)
