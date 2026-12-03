"""A record's Overview chapter on the desktop: what overviews.py works out
for it, drawn. The Summary (with the latest chapter, then its Arms, under
it) beside the box of facts, stacking with the box on top when the
chapter is narrow; then each row of cards, three across (two when
narrow), a click choosing a card's Link for the row's Add Link, Edit,
Delete and Open (the record's Links verbs, section_verbs) and showing it
in the Inspector, a double-click opening its record; the rows of records
pointing back at it (Linked from, In stories) have no verbs, and a click
opens the card's record; then the record's Favours, when the Overview
draws them, and the hint lines.

Pattern: Composite, as every chapter is: sections of widgets in the
Codex; the chapter never asks what kind of record it shows. The verbs
are the Links section's own table-driven SectionOps, a row for each card
(world.card_link_ops) instead of each Link."""

from __future__ import annotations

import html
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from PySide6.QtCore import Qt, SignalInstance
from PySide6.QtGui import QMouseEvent, QResizeEvent
from PySide6.QtWidgets import QBoxLayout, QGridLayout, QVBoxLayout, QWidget

from .. import artwork, overviews
from ..commands import SectionOps
from ..forms import go_to
from ..forms import world as world_forms
from ..models import Neighbour, Saga
from .character_sheet import favours_section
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
from .heraldry import arms_section
from .pages import card_title, story_card, symbol_label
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
        _add_note(self, card.note, p)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        event.accept()
        self.opened()


def _add_note(frame: ClickableCard, note: str, p: Palette) -> None:
    """The note on a card's Link, under the card's title; none without."""
    if note:
        line = text(note, p["foreground"], serif(HINT), wrap=True)
        line.setTextFormat(Qt.TextFormat.PlainText)
        frame.column.addWidget(line)


class _Overview(QWidget):
    """The chapter's body, laid out anew when it crosses NARROW_BELOW."""

    def __init__(
        self, box: QBoxLayout, facts: QWidget | None, grids: list[QGridLayout]
    ) -> None:
        """`box` holds the facts box (if any) and the Summary; `facts` is
        the box's fact grid (None with no box); `grids` hold the rows'
        cards."""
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
        facts = self.facts.layout() if self.facts is not None else None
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
    shown: SignalInstance
    open_chapter: Callable[[str], None]


#: The words of a card row's buttons: Add Link, as its empty line says.
LINK_NOUNS = ("Add Link", "Edit", "Delete")


def _grid(drawn: Sequence[QWidget]) -> tuple[QWidget, QGridLayout]:
    """`drawn` cards in a grid (laid out across by _Overview.arrange)."""
    holder = QWidget()
    grid = QGridLayout(holder)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(M)
    for card in drawn:
        grid.addWidget(card)
    return holder, grid


def _back_row(
    saga: Saga, row: overviews.CardRow, page: PageParts
) -> tuple[QWidget, QGridLayout]:
    """A row of the records that point back at the Overview's record:
    no verbs, a click opening the card's record; a story drawn as the
    Stories chapter draws it."""
    p = page.p
    follow = follower(page.run)
    drawn: list[ClickableCard] = []
    for card in row.cards:
        target = card.target
        assert target is not None, "only a book or possession has no page"
        story = saga.neighbour(target.id) if row.stories else None
        if story is not None:
            frame = story_card(saga, story, p, lambda _id, t=target: follow(t))
            _add_note(frame, card.note, p)
        else:
            frame = RecordCard(card, p)
            frame.clicked = lambda t=target: follow(t)
        drawn.append(frame)
    holder, grid = _grid(drawn)
    return section(row.title, p, holder), grid


def _row(
    saga: Saga, record: Neighbour, row: overviews.CardRow, page: PageParts
) -> tuple[QWidget, QGridLayout | None]:
    """A row of cards under its title, its section's Add Link, Edit and
    Delete and Open on the title's line; and the grid the cards are laid
    out in (None with no cards: the row says so instead). A click
    chooses a card for the verbs (world.card_link_ops: they act on its
    Link) and shows it in the Inspector."""
    if not row.section:
        return _back_row(saga, row, page)
    p, run = page.p, page.run
    cards = list(row.cards)
    drawn = [RecordCard(card, p) for card in cards]
    for card, frame in zip(cards, drawn, strict=True):
        target = card.target
        if target is not None:
            frame.opened = lambda t=target: follower(run)(t)
        frame.clicked = lambda card=card: page.inspect(
            card.name, row.title, overviews.inspected(card)
        )
    chooser = Chooser()
    choose_cards(drawn, chooser, page.shown)
    opens: Sequence[RowVerb] = [
        (
            "Open",
            "open",
            lambda i: go_to.open_ref(cards[i].target),
            lambda i: cards[i].target is not None,
        )
    ]
    ops = world_forms.card_link_ops(saga, record, page.ops[row.section], cards)
    buttons = verb_buttons(ops, chooser, run, p, nouns=LINK_NOUNS, more=opens)
    if not cards:
        return section(row.title, p, hint_line(row.empty, p), buttons=buttons), None
    holder, grid = _grid(drawn)
    return section(row.title, p, holder, buttons=buttons), grid


def overview_chapter(
    saga: Saga,
    record: Neighbour,
    overview: overviews.Overview,
    page: PageParts,
    facts_edits: dict[str, Callable[[], None]] | None = None,
) -> QWidget:
    """The Overview chapter of `record`, as `overview` works it out;
    `facts_edits` sit beside the facts box's title (a place's Cross the
    Threshold)."""
    p = page.p
    summary = QWidget()
    column = QVBoxLayout(summary)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(S)
    column.addWidget(
        section(
            "Summary",
            p,
            prose(overview.summary, p)
            if overview.summary
            else text(
                overview.unwritten, p["dim"], serif(VALUE, italic=True), wrap=True
            ),
        )
    )
    if overview.latest is not None:
        column.addWidget(_latest(overview.latest, p, page.open_chapter))
    if overview.arms:
        column.addWidget(arms_section(record, p, page.run))
    column.addStretch(1)
    top = QWidget()
    box = QBoxLayout(QBoxLayout.Direction.RightToLeft, top)
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(M)
    # A kind that works nothing out, and offers nothing to do there, has
    # no box beside its Summary.
    grid: QWidget | None = None
    if overview.facts or facts_edits:
        grid = fact_grid(overview.facts, p, 1, follow=follower(page.run))
        facts = section(overview.facts_title, p, grid, edits=facts_edits)
        box.addWidget(facts, 2, Qt.AlignmentFlag.AlignTop)
    box.addWidget(summary, 3)
    rows: list[QWidget] = []
    grids: list[QGridLayout] = []
    for row in overview.rows:
        part, cards = _row(saga, record, row, page)
        rows.append(part)
        if cards is not None:
            grids.append(cards)
    if overview.favours:
        rows.append(
            favours_section(record, page.ops[world_forms.FAVOURS_SECTION], p, page.run)
        )
    body = _Overview(box, grid, grids)
    stack = QVBoxLayout(body)
    stack.setContentsMargins(0, 0, 0, 0)
    stack.setSpacing(M)
    stack.addWidget(top)
    for part in rows:
        stack.addWidget(part)
    for words in overview.hints:
        stack.addWidget(hint_line(words, p))
    body.arrange(False)
    return scrolling_page(p, body)
