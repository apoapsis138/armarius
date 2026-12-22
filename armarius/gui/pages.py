"""The pages at the top, in the Codex's style: the shelf of sagas and a
saga's covenants, and the cards and headings the pages below them share
(the covenant's is covenant.py), such as a familiar's card.

Each is cards and headings over the core's figures (saga_overview);
choosing a card calls back to the window, which opens the next page.
"""

from __future__ import annotations

import html
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict, Unpack

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import (
    artwork,
    battle_muster,
    battles,
    conflicts,
    creatures,
    fights,
    hosting,
    neighbour_filter,
    neighbours,
    page_summary,
    picture_files,
    players,
    seasons,
    seat,
    section_verbs,
    sessions,
    sieges,
    stores,
    story_filter,
    teaching,
    troupe,
    viewing,
    virtual_tabletop,
    world,
)
from .. import bestiary_filter as bf
from .. import page_lists as pls
from .. import saga_overview as ov
from ..actions import NodeKind
from ..commands import Choice, Command, SectionOps
from ..forms import menu as menu_forms
from ..forms.more.saga import CHRONICLE_CHAPTER
from ..joined_games import JoinedGame
from ..models import Character, Creature, Neighbour, Saga, Session, Tribunal
from ..picture_files import PictureSource
from ..references import Fact, Ref
from ..sections import (
    BESTIARY_SECTION,
    CONFLICT_BATTLES_SECTION,
    FIGHTS_SECTION,
    PLAYERS_SECTION,
    SIEGES_SECTION,
)
from ..sheets import character as cs
from ..sheets import creature as crs
from ..sheets import familiar as fs
from ..sheets import region as region_sheet
from ..sheets import saga_content as scs
from ..sheets import stories as stories_sheet
from ..sheets import tribunal as tribunal_sheet
from . import pictures
from .atlas import AtlasChapter
from .editing import empty_line, empty_list, section
from .figures import card_facts, compact_figures, fact_grid
from .filter_bar import FilterBar, page_list_bar
from .medallions import ROOM, Medallion
from .menus import ICONS as menu_icons
from .menus import Placer
from .saga_settings import SettingsChapter
from .style.ornaments import FleuronButton, ShortRule
from .style.pieces import COMPACT_PICTURE, NameTitle
from .style.tokens import HEADING, HINT, LABEL, VALUE, XS, L, M, S
from .themes import Palette
from .troupe_print import print_troupe
from .widgets import (
    CARDS_ACROSS,
    Card,
    CardDeck,
    ClickableCard,
    Codex,
    card_grid,
    chapter_title,
    chip_row,
    clear_layout,
    edit_button,
    relight_chips,
    scrolling_page,
    serif,
    set_anchor,
    text,
)

Open = Callable[[str], None]
#: Draws a section of the saga page, given the inspector.
SectionHook = Callable[[Callable[[str, str, str], None]], QWidget]

#: Saga Settings' chapter id: the storyguide's alone (viewing.STORYGUIDE_ONLY).
SAGA_SETTINGS = "saga-settings"
#: The saga page's chapter of battles, fights and sieges.
CONFLICTS_CHAPTER = "Conflicts"
SETTINGS_CHAPTER = "Saga Settings"


def _ignore(_id: str) -> None:
    """The opener a page uses when its window gave none."""


class SagaHooks(TypedDict, total=False):
    """What the window gives a saga page to open the things its cards name,
    run a command and place the More menu's buttons; any left out does
    nothing."""

    open_content: Callable[[], None]
    open_books: Callable[[], None]
    #: Opens the Armarium or the Custodia Mirabilium, by its key.
    open_store: Open
    open_seasons: Callable[[], None]
    placer: Placer | None
    open_character: Open
    open_laboratory: Open
    open_tribunal: Open
    open_neighbour: Open
    open_creature: Open
    open_familiar: Open
    run: Callable[[Command], None]
    #: Where the page's pictures are read from (the window's saga store).
    picture: PictureSource
    picture_coming: Callable[[str, str], bool] | None
    #: Where a new picture is kept (the window's saga store: in a Joined
    #: game, sent up to the host).
    keep_picture: picture_files.PictureKeeper
    #: Runs a command and calls back with what it ended with, instead of
    #: drawing the page again (the Atlas keeps its place on the map).
    run_ended: Callable[[Command, Callable[[object], None]], None]
    open_fight: Open
    open_siege: Open
    #: Opens a Session's page, from The Troupe's Session cards.
    open_session: Open
    #: Opens the Host for Players window.
    open_hosting: Callable[[], None]
    #: Draws a storyguide seat's line saying the server is behind the
    #: newest release (gui/server_behind.py); None where there is none.
    server_line: Callable[[], QWidget | None]
    #: Draws the Sessions section and the Scenes library, given the
    #: inspector (gui/scenes_section.py).
    sessions: SectionHook
    #: Draws the Players section, given the inspector
    #: (gui/players_section.py).
    players: SectionHook
    #: Draws the written Handouts, given the inspector
    #: (gui/handouts_section.py).
    handouts: SectionHook


#: Saga Management's and the Chronicle chapter's hosting entries, drawn as
#: one Host for Players row.
HOSTING_ACTIONS = frozenset({"host_saga", "stop_hosting"})
#: The Chronicle chapter's id: the storyguide's alone (viewing.STORYGUIDE_ONLY).
CHRONICLE_PART = "chronicle-chapter"
#: What a storyguide joined from a Remote seat reads in place of the
#: Players and Host for Players (ADR 0014).
HOSTS_ONLY_NOTE = (
    "Who may join the saga, and as player or storyguide, is the host's to "
    "change, on their own computer: the Players, and Host for Players."
)
HOSTING_NOTE = (
    "Let the players join the saga with Armarius on their own computers, over "
    "the internet (Remote seats). Issue their invites and manage their seats "
    "there."
)


def divider(words: str, p: Palette) -> QWidget:
    """A quiet break inside a chapter's cards: a gilt rule with a few
    words in italics under it."""
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, XS, 0, 0)
    column.setSpacing(0)
    column.addWidget(ShortRule(p))
    label = text(words, p["label"], serif(LABEL, italic=True))
    label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
    column.addWidget(label)
    return box


class HeaderSymbol(QLabel):
    """A record's symbol (the art at `path`) at the head of its page,
    `size` pixels across, COMPACT_PICTURE in the compact header."""

    def __init__(self, path: Path, colour: str, size: int) -> None:
        super().__init__()
        self.path, self.colour, self.size_ = path, colour, size
        self.set_compact(False)

    def set_compact(self, compact: bool) -> None:
        side = min(self.size_, COMPACT_PICTURE) if compact else self.size_
        self.setPixmap(pictures.pixmap(self.path, self.colour, side, 2.0))


class RecordHeader(QWidget):
    """The header over a record's page (a row: `row`), with its `title`
    and `symbol`. It has two forms, full and compact, the window choosing
    (set_compact): compact, each part told to take its compact form (the
    title, the symbol (a medallion in its place too), its seals and dials,
    and any `switches` the page adds, such as its Characteristic cards'
    one row)."""

    def __init__(self, title: NameTitle, symbol: QWidget | None = None) -> None:
        super().__init__()
        self.title, self.symbol = title, symbol
        self.compact = False
        self.switches: list[Callable[[bool], None]] = []
        #: A medallion symbol's own radius, to go back to from compact.
        self.radius = symbol.radius if isinstance(symbol, Medallion) else 0.0
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(M)
        if symbol is not None:
            self.row.addWidget(symbol, 0, Qt.AlignmentFlag.AlignTop)
        self.row.addWidget(title, 0, Qt.AlignmentFlag.AlignTop)
        self.row.addStretch(1)

    def set_compact(self, compact: bool) -> None:
        """Take the compact form (or the full one); nothing to do when it
        is already in that form."""
        if compact == self.compact:
            return
        self.compact = compact
        self.title.set_compact(compact)
        if isinstance(self.symbol, HeaderSymbol):
            self.symbol.set_compact(compact)
        elif isinstance(self.symbol, Medallion):
            least = min(self.radius, COMPACT_PICTURE / ROOM)
            self.symbol.set_radius(least if compact else self.radius)
        compact_figures(self, compact)
        for switch in self.switches:
            switch(compact)


def record_header(
    title: str, subtitle: str, p: Palette, symbol: QWidget | None = None
) -> RecordHeader:
    """A record's header: `symbol`, the name with a rubricated initial and
    the line under it; the page adds the rest of the row after it."""
    return RecordHeader(NameTitle(title, subtitle, p, cut_subtitle=True), symbol)


def page_header(
    title: str,
    subtitle: str,
    p: Palette,
    concept: str | None = None,
    emblem: QWidget | None = None,
) -> RecordHeader:
    """A page's title: an icon (or `emblem` in its place), the name with a
    rubricated initial and the line under it, as the Character sheet
    opens."""
    symbol = emblem
    if symbol is None and concept is not None:
        symbol = HeaderSymbol(artwork.icon(concept), p["heading"], COMPACT_PICTURE)
    return record_header(title, subtitle, p, symbol)


def card_title(
    card: Card,
    title: str,
    subtitle: str,
    p: Palette,
    symbol: QLabel | None,
    action: QWidget | None = None,
) -> None:
    top = QHBoxLayout()
    top.setSpacing(S)
    if symbol is not None:
        top.addWidget(symbol, 0, Qt.AlignmentFlag.AlignTop)
    names = QVBoxLayout()
    names.setSpacing(0)
    names.addWidget(text(title, p["foreground"], serif(HEADING, bold=True), wrap=True))
    if subtitle:
        names.addWidget(text(subtitle, p["label"], serif(HINT, italic=True), wrap=True))
    top.addLayout(names, 1)
    if action is not None:
        top.addWidget(
            action, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight
        )
    card.column.addLayout(top)


def symbol_label(path: Path, p: Palette, size: int = 36) -> QLabel:
    label = QLabel()
    label.setPixmap(pictures.pixmap(path, p["heading"], size, 2.0))
    return label


def familiar_card(
    figures: fs.FamiliarCard, p: Palette, open_familiar: Open
) -> ClickableCard:
    """A familiar as a card that opens its page."""
    card = ClickableCard(p, pad=12)
    card_title(
        card,
        figures.name,
        figures.subtitle,
        p,
        symbol_label(artwork.icon("familiar"), p, 32),
    )
    card.column.addWidget(text(figures.detail, p["label"]))
    card.clicked = lambda: open_familiar(figures.id)
    return card


@dataclass(frozen=True)
class JoinedShelf:
    """The shelf's Joined games (hosted sagas this computer holds a Remote
    seat in) and what the window does with them."""

    games: Sequence[JoinedGame]
    join: Callable[[], None]
    rejoin: Callable[[JoinedGame], None]
    leave: Callable[[JoinedGame], None]
    change_passcode: Callable[[JoinedGame], None] = lambda _game: None


def _joined_card(game: JoinedGame, p: Palette, joined: JoinedShelf) -> ClickableCard:
    """A Joined game as a card: its name, marked hosted elsewhere, with
    Change Passcode and Leave Saga; choosing it signs in again."""
    card = ClickableCard(p, pad=16)
    card_title(
        card,
        game.saga_name,
        "Hosted elsewhere · join with your passcode",
        p,
        symbol_label(artwork.icon("players"), p),
    )
    change = edit_button(
        "Change Passcode",
        p,
        lambda _checked=False: joined.change_passcode(game),
        "edit",
    )
    leave = edit_button(
        "Leave Saga", p, lambda _checked=False: joined.leave(game), "delete"
    )
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    row.addStretch(1)
    row.addWidget(change)
    row.addWidget(leave)
    buttons = QWidget()
    buttons.setLayout(row)
    card.column.addWidget(buttons)
    card.clicked = lambda: joined.rejoin(game)
    return card


class SagaShelf(QWidget):
    """Every saga as a card; choosing one opens it. Above them, New Saga,
    Join a Saga, Start a Tutorial and Change Save Folder with the folder
    the saves are in;
    each card has a Delete. Joined games follow the sagas, each with Leave
    Game."""

    def __init__(
        self,
        sagas: Sequence[Saga],
        p: Palette,
        open_saga: Open,
        new_saga: Callable[[], None] = lambda: None,
        delete_saga: Open = lambda _saga_id: None,
        change_folder: Callable[[], None] = lambda: None,
        folder: str = "",
        *,
        joined: JoinedShelf | None = None,
        start_tutorial: Callable[[], None] = lambda: None,
    ) -> None:
        super().__init__()
        cards = []
        for saga in sagas:
            figures = ov.saga_card(saga)
            card = ClickableCard(p, pad=16)
            card_title(
                card,
                figures.name,
                figures.subtitle,
                p,
                symbol_label(artwork.icon("saga"), p),
            )
            card.column.addWidget(
                card_facts(
                    [
                        cs.Fact("Covenants", str(figures.covenants)),
                        cs.Fact("Characters", str(figures.characters)),
                    ],
                    p,
                )
            )
            delete = edit_button(
                "Delete",
                p,
                lambda _checked=False, saga_id=figures.id: delete_saga(saga_id),
                "delete",
            )
            card.column.addWidget(delete, 0, Qt.AlignmentFlag.AlignRight)
            card.clicked = lambda saga_id=figures.id: open_saga(saga_id)
            cards.append(card)
        if joined is not None:
            cards += [_joined_card(game, p, joined) for game in joined.games]
        self.new_saga = edit_button("New Saga", p, new_saga, "add")
        self.join_game = edit_button(
            "Join a Saga",
            p,
            joined.join if joined is not None else (lambda: None),
            "players",
        )
        self.join_game.setVisible(joined is not None)
        self.start_tutorial = edit_button(
            "Start a Tutorial", p, start_tutorial, "library"
        )
        self.change_folder = edit_button("Change Save Folder", p, change_folder, "edit")
        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.addWidget(self.new_saga)
        buttons.addWidget(self.join_game)
        buttons.addWidget(self.start_tutorial)
        buttons.addWidget(self.change_folder)
        buttons.addStretch(1)
        actions = QWidget()
        actions.setLayout(buttons)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(
            scrolling_page(
                p,
                page_header(
                    "Sagas",
                    "Choose a saga to open"
                    + (f" · the saves are in {folder}" if folder else ""),
                    p,
                    "saga",
                ),
                actions,
                card_grid(cards)
                if cards
                else text(
                    "No sagas yet: New Saga starts one.",
                    p["dim"],
                    serif(VALUE, italic=True),
                ),
            )
        )


def person_card(
    saga: Saga, character: Character, p: Palette, open_: Open, read: PictureSource
) -> QWidget:
    """A person as a card, with their portrait (or their House's or
    tradition's symbol, or a figure: pictures.person_picture), that opens
    their sheet."""
    figures = ov.person_card(saga, character)
    picture = QLabel()
    picture.setPixmap(pictures.person_picture(character, p["heading"], 40, read))
    card = ClickableCard(p, pad=12)
    card_title(card, figures.name, figures.subtitle, p, picture)
    if figures.detail:
        card.column.addWidget(text(figures.detail, p["label"]))
    card.clicked = lambda: open_(figures.id)
    return card


def lab_card(figures: ov.LabCard, p: Palette, open_: Open) -> QWidget:
    """A laboratory as a card with its main figures, that opens it."""
    card = ClickableCard(p, pad=14)
    card_title(
        card,
        figures.name,
        figures.subtitle,
        p,
        symbol_label(artwork.icon("laboratory"), p),
    )
    card.column.addWidget(card_facts(list(figures.facts), p))
    card.clicked = lambda: open_(figures.id)
    return card


def with_new(cards: list[QWidget], new: QWidget | None) -> list[QWidget]:
    """`cards`, then the New card that adds to them, if there is one."""
    return [*cards, new] if new is not None else cards


def action_rows(rows: Sequence[tuple[QWidget, str]], p: Palette) -> QWidget:
    """Each button beside a line on what it does."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(L)
    grid.setVerticalSpacing(M)
    grid.setColumnStretch(1, 1)
    for row, (button, detail) in enumerate(rows):
        grid.addWidget(button, row, 0, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(
            text(detail, p["label"], serif(VALUE, italic=True), wrap=True), row, 1
        )
    return box


def neighbour_card(
    saga: Saga, neighbour: Neighbour, p: Palette, open_neighbour: Open
) -> ClickableCard:
    """A neighbour as a card that opens its page."""
    card = ClickableCard(p, pad=16)
    card_title(
        card,
        neighbour.name,
        region_sheet.card_subtitle(neighbour),
        p,
        symbol_label(artwork.icon(neighbours.icon_concept(neighbour)), p),
    )
    facts = region_sheet.card_facts(saga, neighbour)
    if facts:
        card.column.addWidget(card_facts(facts, p))
    card.clicked = lambda: open_neighbour(neighbour.id)
    return card


def more_card(
    group_key: str,
    words: tuple[str, str],
    concept: str,
    p: Palette,
    every: set[str],
    redraw: Callable[[], None],
) -> ClickableCard:
    """The card that draws the rest of a group's cards: its title and the
    line under it (`words`) beside the `concept`'s icon; a click adds the
    group to `every` and redraws the cards."""
    card = ClickableCard(p, pad=16)
    title, line = words
    card_title(card, title, line, p, symbol_label(artwork.icon(concept), p))

    def show_all() -> None:
        every.add(group_key)
        # Once the click that asked is over: the redraw removes this card.
        QTimer.singleShot(0, redraw)

    card.clicked = show_all
    return card


def group_cards(
    saga: Saga,
    group_key: str,
    members: list[Neighbour],
    every: set[str],
    p: Palette,
    open_neighbour: Open,
    redraw: Callable[[], None],
) -> QWidget:
    """A group's neighbours as cards, two across: the first few, and a
    card that draws the rest, until `every` holds the group."""
    drawn, held_back = region_sheet.cards_shown(members, group_key in every)
    cards: list[QWidget] = [neighbour_card(saga, n, p, open_neighbour) for n in drawn]
    if held_back:
        words = region_sheet.more_cards(group_key, held_back)
        cards.append(more_card(group_key, words, "region", p, every, redraw))
    return card_grid(cards, 2)


def story_card(
    saga: Saga, story: Neighbour, p: Palette, open_neighbour: Open
) -> ClickableCard:
    """A story as a card that opens its page: its kind's icon, its name,
    its kind and state, and its lead and next stage for the storyguide."""
    card = ClickableCard(p, pad=16)
    card_title(
        card,
        story.name,
        stories_sheet.card_subtitle(story),
        p,
        symbol_label(artwork.icon(stories_sheet.icon_concept(story)), p),
    )
    facts = stories_sheet.card_facts(saga, story)
    if facts:
        card.column.addWidget(card_facts(facts, p))
    card.clicked = lambda: open_neighbour(story.id)
    return card


#: The key the Stories chapter's Show n more card keeps in its `every`.
_ALL_STORIES = "stories"


def _story_due(saga: Saga, p: Palette, open_neighbour: Open) -> list[QWidget]:
    """Story due, with a leaf that opens the story it names; nothing for
    the players, who never see what is still to come."""
    facts = stories_sheet.facts(saga)
    if not facts:
        return []
    beside: dict[str, QWidget] = {}
    story = stories_sheet.due_story(saga)
    if story is not None:
        leaf = FleuronButton(p, f"Open {story.name}")
        leaf.clicked.connect(lambda: open_neighbour(story.id))
        beside["Story due"] = leaf
    return [fact_grid(facts, p, 3, beside)]


def stories_chapter(
    saga: Saga, p: Palette, open_neighbour: Open, new: QWidget | None
) -> QWidget:
    """The saga's Stories chapter: Story due, then the stories' list
    (story_list_part) and the New card that adds one."""
    return scrolling_page(
        p,
        *_story_due(saga, p, open_neighbour),
        story_list_part(saga, p, open_neighbour, new),
    )


def story_list_part(
    saga: Saga, p: Palette, open_neighbour: Open, new: QWidget | None
) -> QWidget:
    """The saga's stories: their heading, the filter bar (by kind,
    state, region and what each Involves) while there are any, a card
    for each the bar lets through that opens its page, two across in the
    order entered (the first few, then a card that draws the rest), and
    the New card that adds one."""
    part = QWidget()
    column = QVBoxLayout(part)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(M)
    # The heading (its count follows the filter) and the cards are drawn
    # again as the bar changes; the bar stays, so its search keeps its place.
    heading = QWidget()
    heading_column = QVBoxLayout(heading)
    heading_column.setContentsMargins(0, 0, 0, 0)
    column.addWidget(heading)
    deck = QWidget()
    deck_column = QVBoxLayout(deck)
    deck_column.setContentsMargins(0, 0, 0, 0)
    every: set[str] = set()

    def fill() -> None:
        clear_layout(heading_column)
        heading_column.addWidget(chapter_title(stories_sheet.title(saga), p))
        clear_layout(deck_column)
        shown = story_filter.shown(saga)
        if not shown:
            deck_column.addWidget(
                text(stories_sheet.empty(saga), p["dim"], serif(VALUE, italic=True))
            )
            return
        drawn, held_back = region_sheet.cards_shown(shown, _ALL_STORIES in every)
        cards: list[QWidget] = [story_card(saga, s, p, open_neighbour) for s in drawn]
        if held_back:
            words = stories_sheet.more_cards(held_back)
            cards.append(more_card(_ALL_STORIES, words, "story", p, every, fill))
        deck_column.addWidget(card_grid(cards, 2))

    if story_filter.every(saga):
        column.addWidget(
            page_list_bar(
                pls.REGION_STORIES,
                lambda: story_filter.entries(saga),
                p,
                lambda _shown, _said: fill(),
                saga_id=saga.id,
            )
        )
    fill()
    column.addWidget(deck)
    if new is not None:
        column.addWidget(card_grid(with_new([], new)))
    return part


def _tribunals_parts(
    saga: Saga, p: Palette, open_tribunal: Open, new: QWidget | None
) -> list[QWidget]:
    """The Tribunals' heading and cards, ending in the New card."""
    courts: list[QWidget] = [
        tribunal_card(saga, t, p, open_tribunal) for t in saga.tribunals
    ]
    listed = with_new(courts, new)
    return [
        chapter_title(f"Tribunals ({len(courts)})", p),
        card_grid(listed, 2)
        if listed
        else text("None.", p["dim"], serif(VALUE, italic=True)),
    ]


def _heading_with(
    title: QWidget, buttons: Sequence[QWidget], spacing: int = 6
) -> QWidget:
    """`title`, with `buttons` at its right when there are any."""
    if not buttons:
        return title
    row = QWidget()
    line = QHBoxLayout(row)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(spacing)
    line.addWidget(title, 1)
    for button in buttons:
        line.addWidget(button, 0, Qt.AlignmentFlag.AlignTop)
    return row


def _view_chips(saga: Saga, p: Palette, then: Callable[[], None]) -> QWidget:
    """By kind or by place: the two ways into the Region. A click lights
    the chip in place (the row is never drawn again) and runs `then`."""
    views = ((region_sheet.BY_KIND, "By kind"), (region_sheet.BY_PLACE, "By place"))

    def show(chosen: str) -> Callable[[], None]:
        def flip() -> None:
            region_sheet.choose_view(saga, chosen)
            relight_chips(row, [view == chosen for view, _words in views], p)
            then()

        return flip

    shown = region_sheet.view(saga)
    row = chip_row(
        "Show", [(words, shown == view, show(view)) for view, words in views], p
    )
    return row


def _by_place(saga: Saga, p: Palette, follow: Callable[[Ref], None]) -> QWidget:
    """The Region by place as one block of lines, indented by depth, each
    name a link (one label, so hundreds of records draw at once)."""
    rows = region_sheet.by_place(saga)
    if not rows:
        return text(
            "No places yet: add one under Places.", p["dim"], serif(VALUE, italic=True)
        )
    by_href: dict[str, Ref] = {}
    lines = []
    for row in rows:
        indent = "&nbsp;" * (4 * row.depth)
        name = html.escape(row.name)
        if row.ref is None:
            lines.append(f"{indent}<b>{name}</b>")
            continue
        href = str(len(by_href))
        by_href[href] = row.ref
        lines.append(
            f'{indent}<a href="{href}" style="color:{p["primary"]}; '
            f'text-decoration:none">{name}</a>'
            f'&nbsp;&nbsp;<span style="color:{p["label"]}">{html.escape(row.what)}</span>'
        )
    label = text("<br>".join(lines), p["foreground"], serif(VALUE), wrap=True)
    label.setTextFormat(Qt.TextFormat.RichText)
    # A wrapped label asks for the width of its longest line; let it take
    # the column's width instead, wrapping the rest.
    label.setMinimumWidth(240)
    label.linkActivated.connect(
        lambda href: follow(by_href[href]) if href in by_href else None
    )
    return label


def region_chapter(
    saga: Saga,
    p: Palette,
    open_neighbour: Open,
    new: QWidget | None,
    open_tribunal: Open,
    new_tribunal: QWidget | None,
    buttons: Sequence[QWidget] = (),
    follow: Callable[[Ref], None] | None = None,
) -> QWidget:
    """The Region: its Tribunals as cards, ending in the New card that
    adds one; its facts, under the Neighbours heading with `buttons`
    (More's actions on the Region) at its right,
    then a line of chips that turns the groups into the Region by place,
    each name a link `follow` opens; the filter bar (page_lists, while
    there are neighbours and the groups show); each group's neighbours
    the bar lets through as cards, and the New card that adds one. Its
    stories are the Stories chapter's (stories_chapter)."""
    facts = fact_grid(region_sheet.facts(saga, showing=False), p, 3)
    opened = follow or (
        lambda found: open_neighbour(found.id) if found.kind == "neighbours" else None
    )

    parts: list[QWidget] = [
        *_tribunals_parts(saga, p, open_tribunal, new_tribunal),
        _heading_with(chapter_title(region_sheet.neighbours_title(saga), p), buttons),
        facts,
    ]

    def holder() -> tuple[QWidget, QVBoxLayout]:
        widget = QWidget()
        column = QVBoxLayout(widget)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(M)
        return widget, column

    # The groups are drawn again as they change; the chips and the bar
    # above them stay, so the chip clicked keeps the focus (were it drawn
    # again, the focus would fall to the New card below and the page
    # scroll down to it) and typing in the search keeps its place.
    groups, groups_column = holder()
    #: The groups whose every card was asked for.
    every: set[str] = set()
    # Stories are listed in their own chapter, never as neighbours.
    any_neighbours = bool(neighbours.listed(saga.neighbours))

    def fill_groups() -> None:
        clear_layout(groups_column)
        if region_sheet.view(saga) == region_sheet.BY_PLACE:
            groups_column.addWidget(_by_place(saga, p, opened))
            return
        for group in neighbours.groups_shown(saga):
            members = neighbour_filter.shown(saga, group.key)
            if not members:
                continue
            groups_column.addWidget(
                chapter_title(region_sheet.group_title(saga, group.key), p)
            )
            groups_column.addWidget(
                group_cards(
                    saga, group.key, members, every, p, open_neighbour, fill_groups
                )
            )
        if any_neighbours and not groups_column.count():
            groups_column.addWidget(
                text(
                    neighbour_filter.nothing_matches(saga),
                    p["dim"],
                    serif(VALUE, italic=True),
                )
            )

    bar = (
        page_list_bar(
            pls.REGION_NEIGHBOURS,
            lambda: neighbour_filter.entries(saga),
            p,
            lambda _shown, _said: fill_groups(),
            saga_id=saga.id,
        )
        if any_neighbours
        else None
    )

    def fill() -> None:
        # Only the groups are filtered, not the Region by place. (Shown
        # only once on the page: a widget shown with no parent is a window.)
        if bar is not None and region_sheet.view(saga) == region_sheet.BY_PLACE:
            bar.hide()
        elif bar is not None and bar.parentWidget() is not None:
            bar.show()
        fill_groups()

    fill()
    chips = _view_chips(saga, p, fill)
    parts += [chips, *([bar] if bar is not None else []), groups]
    if new is not None:
        parts.append(card_grid(with_new([], new), 2))
    elif not any_neighbours:
        parts.append(text("None yet.", p["dim"], serif(VALUE, italic=True)))
    return scrolling_page(p, *parts)


def creature_card(
    saga: Saga, creature: Creature, p: Palette, open_creature: Open
) -> ClickableCard:
    """A creature as a card that opens its page: its Might, Size and
    where it is found."""
    card = ClickableCard(p, pad=16)
    card_title(
        card,
        creature.name,
        crs.subtitle(creature),
        p,
        symbol_label(artwork.icon(creatures.icon_concept(creature)), p),
    )
    facts = [f for f in crs.facts(saga, creature) if f.label in ("Size", "Found at")]
    card.column.addWidget(card_facts(facts, p))
    card.clicked = lambda: open_creature(creature.id)
    return card


def bestiary_part(
    saga: Saga, p: Palette, open_creature: Open, new: QWidget | None
) -> list[QWidget]:
    """The Bestiary: its heading and facts (how many creatures, of which
    realms, always the whole Bestiary), then, while there are creatures,
    the Group by chips and the filter bar (bestiary_filter), the cards the
    bar lets through under the book's realm headings or in one grid, by
    name, and the New card that adds one."""
    parts: list[QWidget] = [
        chapter_title("The Bestiary", p),
        fact_grid(crs.bestiary_facts(saga), p, 3),
    ]
    listed = creatures.listed(saga)
    if not listed:
        return [
            *parts,
            *([card_grid([new])] if new is not None else []),
            empty_list(BESTIARY_SECTION, new is not None, p),
        ]
    by_id = {c.id: c for c in listed}
    # The cards are drawn again as the bar or Group by changes; the chips
    # and the bar stay, so the chip clicked keeps the focus and typing in
    # the search keeps its place.
    deck = CardDeck(lambda i: creature_card(saga, by_id[i], p, open_creature), p)
    #: What the bar lets through last and what it says for none, the bar
    #: once it is built, and how the cards are grouped (read once, then
    #: set by the chips).
    passing: list[list[Choice]] = [[]]
    none_words = [""]
    built: list[FilterBar] = []
    grouping = [bf.group_by()]

    def fill() -> None:
        shown = [str(e.value) for e in passing[0]]
        filters = built[0]
        if not shown:
            deck.draw([], none_words[0])
        elif grouping[0] == bf.BY_NONE:
            deck.draw([("", None, shown)])
        else:
            narrowed = pls.narrows(bf.PAGE, filters.wanted(), filters.search.text())
            deck.draw(
                [
                    (group, title, [c.id for c in under])
                    for group, title, under in crs.bestiary_groups(
                        listed, set(shown), narrowed
                    )
                ]
            )

    def show(shown: list[Choice], nothing: str) -> None:
        passing[0], none_words[0] = shown, nothing
        if built:
            fill()

    def regroup(chosen: str) -> None:
        grouping[0] = chosen
        fill()

    bar = page_list_bar(bf.PAGE, lambda: bf.entries(saga), p, show, rule=bf.rule)
    built.append(bar)
    fill()
    parts += [_group_by_chips(p, grouping[0], regroup), bar, deck]
    if new is not None:
        parts.append(card_grid([new]))
    return parts


def _group_by_chips(p: Palette, now: str, then: Callable[[str], None]) -> QWidget:
    """Group by Realm or None, `now` lit, kept for next time. A click
    lights the chip in place (the row is never drawn again) and runs
    `then` with the way chosen."""
    ways = ((bf.BY_REALM, "Realm"), (bf.BY_NONE, "None"))

    def group(chosen: str) -> Callable[[], None]:
        def flip() -> None:
            bf.choose_group_by(chosen)
            relight_chips(row, [way == chosen for way, _words in ways], p)
            then(chosen)

        return flip

    row = chip_row(
        "Group by", [(words, now == way, group(way)) for way, words in ways], p
    )
    return row


def store_card(
    saga: Saga, store: stores.Store, p: Palette, open_store: Open
) -> ClickableCard:
    """The Armarium's or the Custodia Mirabilium's card (stores.py), that
    opens its page."""
    card = ClickableCard(p, pad=16)
    card_title(
        card,
        store.title,
        store.subtitle,
        p,
        symbol_label(artwork.icon(store.icon), p),
    )
    card.column.addWidget(card_facts(stores.card_facts(saga, store), p))
    card.clicked = lambda: open_store(store.key)
    return card


def battle_card(
    saga: Saga,
    index: int,
    p: Palette,
    run: Callable[[Command], None],
    ops: SectionOps,
) -> QWidget:
    """A battle as a card: its armies, their groups and how its events
    went, with Battle Event, and Edit and Delete from `ops`, the Battles
    list's entry in the core's table (a battle has no page of its own:
    Battle Event plays it)."""
    entry = saga.battles[index]
    row = battles.grid(saga).rows[index]
    card = Card(p, pad=16)
    top = QHBoxLayout()
    top.setSpacing(S)
    top.addWidget(symbol_label(artwork.icon("lord"), p), 0, Qt.AlignmentFlag.AlignTop)
    names = QVBoxLayout()
    names.setSpacing(0)
    names.addWidget(
        text(entry.name, p["foreground"], serif(HEADING, bold=True), wrap=True)
    )
    when = (
        f"{entry.season} {entry.year}"
        + (f", {entry.place}" if entry.place else "")
        + (", at sea" if entry.at_sea else "")
    )
    names.addWidget(text(when, p["label"], serif(HINT, italic=True), wrap=True))
    top.addLayout(names, 1)
    card.column.addLayout(top)
    facts = [
        Fact("Armies", row[1]),
        Fact("Combat groups", row[2]),
        Fact("Ground and numbers", f"{row[3]}, {row[4]}"),
        Fact("Events", row[5]),
    ]
    if entry.at_sea:
        # A fleet battle: its ships, whose count sets the Weight of Numbers.
        facts.insert(2, Fact("Ships", battles.ships_text(saga, entry)))
    card.column.addWidget(card_facts(facts, p))
    plays = (
        []
        if seat.read_only()
        else [
            edit_button(
                "Battle Event",
                p,
                lambda: run(conflicts.command(saga, "conflict_battle_event", index)),
                "combat",
            ),
            set_anchor(
                edit_button(
                    battle_muster.TITLE,
                    p,
                    lambda: run(conflicts.command(saga, "battle_muster", index)),
                    "players",
                ),
                battle_muster.ANCHOR,
            ),
        ]
    )
    _verb_line(card, plays + card_verbs(ops, index, run, p))
    return card


def card_verbs(
    ops: SectionOps, index: int, run: Callable[[Command], None], p: Palette
) -> list[QPushButton]:
    """Edit and Delete for the card of row `index`, from its list's `ops`
    in the core's table (section_verbs.ops_of), so a card offers what its
    list's verbs allow. For a seat that may not change the saga the
    table's ops have no verbs, so the card has none."""
    buttons: list[QPushButton] = []
    if ops.edit is not None:
        edit = ops.edit
        buttons.append(edit_button("Edit", p, lambda: run(edit(index))))
    if ops.remove is not None:
        remove = ops.remove
        buttons.append(edit_button("Delete", p, lambda: run(remove(index)), "delete"))
    return buttons


def _verb_line(card: Card, buttons: list[QPushButton]) -> None:
    """`buttons` along the foot of `card`, from the left (a battle's,
    a fight's and a siege's alike)."""
    if not buttons:
        return
    line = QHBoxLayout()
    line.setSpacing(S)
    for button in buttons:
        line.addWidget(button)
    line.addStretch(1)
    card.column.addLayout(line)


def fight_card(
    saga: Saga,
    index: int,
    p: Palette,
    open_fight: Open,
    run: Callable[[Command], None],
    ops: SectionOps,
) -> ClickableCard:
    """A fight as a card that opens its page: when and where, its sides,
    who still stands and how it goes, with Edit and Delete from `ops`."""
    fight = saga.fights[index]
    row = fights.grid(saga).rows[index]
    card = ClickableCard(p, pad=16)
    card_title(card, fight.name, row[4], p, symbol_label(artwork.icon("combat"), p))
    facts = [Fact("When", row[1]), Fact("Sides", row[2]), Fact("Standing", row[3])]
    card.column.addWidget(card_facts(facts, p))
    _verb_line(card, card_verbs(ops, index, run, p))
    card.clicked = lambda: open_fight(fight.id)
    return card


def siege_card(
    saga: Saga,
    index: int,
    p: Palette,
    open_siege: Open,
    run: Callable[[Command], None],
    ops: SectionOps,
) -> ClickableCard:
    """A siege as a card that opens its page: the castle, the besieger,
    the castle's figures and how long it has run, with Edit and Delete
    from `ops`."""
    siege = saga.sieges[index]
    row = sieges.grid(saga).rows[index]
    card = ClickableCard(p, pad=16)
    card_title(card, siege.name, row[6], p, symbol_label(artwork.icon("covenant"), p))
    facts = [
        Fact("Castle", row[1]),
        Fact("Besieger", row[2]),
        Fact("Garrison", row[3]),
        Fact("Defenses", row[4]),
        Fact("Supplies", row[5]),
    ]
    card.column.addWidget(card_facts(facts, p))
    _verb_line(card, card_verbs(ops, index, run, p))
    card.clicked = lambda: open_siege(siege.id)
    return card


def conflicts_chapter(
    saga: Saga,
    p: Palette,
    run: Callable[[Command], None],
    open_fight: Open,
    open_siege: Open,
) -> QWidget:
    """Conflicts: its facts, then the battles, the fights and the sieges
    as cards, each list with its Add."""
    ops = section_verbs.ops_of(saga, saga)
    parts: list[QWidget] = [
        chapter_title(CONFLICTS_CHAPTER, p),
        fact_grid(conflicts.header_facts(saga), p, 5),
    ]
    for title, section_id, cards in (
        (
            battles.title(saga),
            CONFLICT_BATTLES_SECTION,
            [
                battle_card(saga, i, p, run, ops[CONFLICT_BATTLES_SECTION])
                for i in range(len(saga.battles))
            ],
        ),
        (
            fights.title(saga),
            FIGHTS_SECTION,
            [
                fight_card(saga, i, p, open_fight, run, ops[FIGHTS_SECTION])
                for i in range(len(saga.fights))
            ],
        ),
        (
            sieges.title(saga),
            SIEGES_SECTION,
            [
                siege_card(saga, i, p, open_siege, run, ops[SIEGES_SECTION])
                for i in range(len(saga.sieges))
            ],
        ),
    ):
        add = ops[section_id].add
        parts.append(
            section(
                title,
                p,
                card_grid(cards) if cards else empty_line(ops[section_id], p),
                buttons=[]
                if add is None
                else [edit_button("Add", p, lambda add=add: run(add()), "add")],
            )
        )
    return scrolling_page(p, *parts)


def covenant_card(
    figures: ov.CovenantCard, p: Palette, open_covenant: Callable[[str | None], None]
) -> ClickableCard:
    """A covenant as a card that opens its page; a troupe covenant's with
    its mark and a flourish."""
    card = ClickableCard(p, pad=16, flourished=figures.played)
    card_title(
        card,
        f"{world.TROUPE_GLYPH} {figures.name}" if figures.played else figures.name,
        figures.subtitle,
        p,
        symbol_label(artwork.icon("covenant"), p),
    )
    card.column.addWidget(card_facts(list(figures.facts), p))
    card.clicked = lambda: open_covenant(figures.id)
    return card


def tribunal_card(
    saga: Saga, tribunal: Tribunal, p: Palette, open_tribunal: Open
) -> ClickableCard:
    """A Tribunal as a card with its next meeting, that opens its page."""
    card = ClickableCard(p, pad=16)
    card_title(
        card,
        tribunal.name,
        f"Next meeting: {tribunal_sheet.next_meeting(tribunal)}",
        p,
        symbol_label(artwork.icon("tribunal"), p),
    )
    card.column.addWidget(card_facts(tribunal_sheet.facts(saga, tribunal)[5:], p))
    card.clicked = lambda: open_tribunal(tribunal.id)
    return card


#: How many played Sessions The Troupe shows; the storyguide finds the rest
#: in Saga Content's Sessions.
RECENT_SESSIONS = 3


def session_card(
    saga: Saga, session: Session, p: Palette, open_session: Open = _ignore
) -> ClickableCard:
    """A Session as a card that opens its page: its date, game date and
    storyguide, then who is coming and who played whom."""
    card = ClickableCard(p, pad=12)
    card.clicked = lambda: open_session(session.id)
    game = sessions.game_date(session)
    card_title(
        card,
        sessions.when(session),
        " · ".join(
            part
            for part in (
                sessions.status(session),
                game,
                f"Storyguide: {sessions.storyguide_name(saga, session)}",
            )
            if part
        ),
        p,
        symbol_label(artwork.icon("year"), p, 32),
    )
    for line in (
        sessions.attendance_line(saga, session),
        sessions.castings_line(saga, session),
    ):
        if line:
            card.column.addWidget(text(line, p["foreground"], serif(VALUE), wrap=True))
    return card


def _sessions_part(saga: Saga, p: Palette, open_session: Open) -> list[QWidget]:
    """The Troupe's Next Session, then the other planned ones and the most
    recent played, each card opening its Session's page (where a player
    reads its Chronicle back)."""

    def quiet(words: str) -> QWidget:
        return text(words, p["dim"], serif(VALUE, italic=True), wrap=True)

    coming = sessions.next_planned(saga)
    parts: list[QWidget] = [chapter_title("Next Session", p)]
    parts.append(
        card_grid([session_card(saga, coming, p, open_session)], 2)
        if coming is not None
        else quiet(
            "None planned. Saga Content's Sessions adds one."
            if viewing.current().is_storyguide
            else "None planned."
        )
    )
    others = [s for s in sessions.planned(saga) if s is not coming]
    others += sessions.played(saga)[:RECENT_SESSIONS]
    if others:
        parts.append(chapter_title(f"Sessions ({len(saga.sessions)})", p))
        parts.append(
            card_grid([session_card(saga, s, p, open_session) for s in others], 2)
        )
    return parts


def _stewards_part(saga: Saga, p: Palette) -> list[QWidget]:
    """Each Player's stewarded characters, and whether each has a plan for
    the current season; nothing in a Solo saga."""
    if sessions.is_solo(saga):
        return []
    rows = []
    for player in saga.players:
        kept = sessions.stewarded(saga, player)
        if not kept:
            continue
        names = ", ".join(
            f"{c.name} ({'planned' if sessions.has_current_plan(saga, c) else 'no plan yet'})"
            for c in kept
        )
        rows.append(
            text(f"{player.name}: {names}", p["foreground"], serif(VALUE), wrap=True)
        )
    if not rows:
        return []
    count = sum(len(sessions.stewarded(saga, x)) for x in saga.players)
    return [chapter_title(f"Stewards ({count})", p), *rows]


def _print_troupe_line(
    saga: Saga, p: Palette, run: Callable[[Command], None]
) -> QWidget:
    """Print the Troupe, at the left of a line of its own."""
    line = QWidget()
    row = QHBoxLayout(line)
    row.setContentsMargins(0, 0, 0, 0)
    row.addWidget(
        edit_button(
            "Print the Troupe",
            p,
            lambda: run(print_troupe(saga, lambda: p.dark)),
            menu_icons.get("print", "export"),
        )
    )
    row.addStretch(1)
    return line


#: The Bookmarked groups drawn two across, as their own chapters draw
#: them (stories as the Stories chapter does); the rest CARDS_ACROSS.
_TWO_ACROSS = ("covenant", "laboratory", "tribunal", troupe.STORY_GROUP)


def troupe_chapter(
    saga: Saga,
    p: Palette,
    opens: dict[str, Callable[[Any], None]],
    read: PictureSource,
    new: Callable[[str], QWidget | None] = lambda _spot: None,
    run: Callable[[Command], None] | None = None,
) -> QWidget:
    """The Troupe: the player characters by covenant, the covenants the
    troupe plays, then whatever else the reader has bookmarked, by kind.
    `opens` opens a record of each kind (troupe.KIND_TITLES); `new` is the
    New card at a spot, if any (a player's New Character); with `run`,
    Print the Troupe under the player characters' heading."""
    covenants = {f.id: f for f in ov.covenant_cards(saga)}
    # How each kind of record is drawn as a card.
    cards: dict[str, Callable[[Any], QWidget]] = {
        "character": lambda r: person_card(saga, r, p, opens["character"], read),
        "covenant": lambda r: covenant_card(covenants[r.id], p, opens["covenant"]),
        "laboratory": lambda r: lab_card(
            next(f for f in ov.lab_cards(saga, r.covenant_id) if f.id == r.id),
            p,
            opens["laboratory"],
        ),
        "familiar": lambda r: familiar_card(
            fs.familiar_card(saga, r),
            p,
            opens["familiar"],
        ),
        "tribunal": lambda r: tribunal_card(saga, r, p, opens["tribunal"]),
        "neighbour": lambda r: neighbour_card(saga, r, p, opens["neighbour"]),
        # A story is a neighbour record, opened as one.
        troupe.STORY_GROUP: lambda r: story_card(saga, r, p, opens["neighbour"]),
        "creature": lambda r: creature_card(saga, r, p, opens["creature"]),
    }

    def quiet(words: str) -> QWidget:
        return text(words, p["dim"], serif(VALUE, italic=True), wrap=True)

    # A player seated here (seat.py) is met by their own characters first,
    # then the rest of the troupe's.
    # A storyguide among the Players meets theirs only while Playing.
    looking = viewing.current()
    me = looking.player if not looking.is_storyguide else None
    mine = players.characters_of(saga, me) if me is not None else []
    groups = troupe.player_characters(saga, apart={c.id for c in mine})
    played = sum(len(members) for _, members in groups)
    parts: list[QWidget] = _sessions_part(saga, p, opens.get("session", _ignore))
    if me is not None:
        parts.append(chapter_title(f"Your Characters ({len(mine)})", p))
        listed = with_new([cards["character"](c) for c in mine], new("Your Characters"))
        if not mine:
            parts.append(
                quiet(
                    "None yet. Make one with New Character, or the storyguide "
                    "gives you one to play."
                    if listed
                    else "None yet. The storyguide gives you a character to play."
                )
            )
        if listed:
            parts.append(card_grid(listed))
        asks = [r for c in mine for r in teaching.asked_of(saga, c)]
        parts.extend(
            text(
                f"{teaching.line(saga, r)}: answer it in Teaching Requests on "
                "This Season.",
                p["foreground"],
                serif(VALUE, italic=True),
                wrap=True,
            )
            for r in asks
        )
    heading = "Player Characters" if me is None else "The Troupe's Characters"
    parts.append(chapter_title(f"{heading} ({played})", p))
    if groups and run is not None:
        parts.append(_print_troupe_line(saga, p, run))
    for covenant, members in groups:
        if len(groups) > 1:
            parts.append(
                divider(
                    world.marked_name(covenant) if covenant else "Of no covenant", p
                )
            )
        parts.append(card_grid([cards["character"](c) for c in members]))
    if not groups:
        parts.append(
            quiet(
                "No one yet. A character whose Biographical Detail names their "
                "Player is a player character, and is gathered here."
            )
        )
    parts.extend(_stewards_part(saga, p))
    homes = troupe.troupe_covenants(saga)
    parts.append(chapter_title(f"Troupe Covenants ({len(homes)})", p))
    parts.append(
        card_grid([cards["covenant"](c) for c in homes], 2)
        if homes
        else quiet("None. A covenant's Edit says whether the troupe plays it.")
    )
    marked = troupe.other_bookmarks(saga)
    count = sum(len(records) for _, records in marked)
    parts.append(chapter_title(f"Bookmarked ({count})", p))
    for group, records in marked:
        parts.append(divider(troupe.GROUP_TITLES[group], p))
        parts.append(
            card_grid(
                [cards[group](r) for r in records],
                2 if group in _TWO_ACROSS else CARDS_ACROSS,
            )
        )
    if not marked:
        parts.append(
            quiet(
                "Nothing yet. Bookmark a page you keep going back to, with the "
                "ribbon at the right of its header, and it is kept here."
            )
        )
    return scrolling_page(p, *parts)


class SagaPage(QWidget):
    """A saga as a Codex: The Troupe (its player characters, the troupe's
    covenants and what the reader has bookmarked), The Covenants (its
    covenants, and the characters and laboratories that belong to none,
    each list ending in a New card), The Region (its Tribunals and
    neighbours), Stories (Story due and its tales, threats and
    opportunities), The Atlas (its maps and the records pinned on them),
    Compendium (the Armarium and the Custodia Mirabilium for the
    storyguide, then the Bestiary's creatures), its Conflicts (fights and
    sieges), its Seasons, its Saga Settings (Saga Content among them, as
    Content in Play), and Saga Management."""

    def __init__(
        self,
        saga: Saga,
        p: Palette,
        open_covenant: Callable[[str | None], None],
        **hooks: Unpack[SagaHooks],
    ) -> None:
        super().__init__()
        open_content = hooks.get("open_content", lambda: None)
        open_seasons = hooks.get("open_seasons", lambda: None)
        open_character = hooks.get("open_character", _ignore)
        open_laboratory = hooks.get("open_laboratory", _ignore)
        open_tribunal = hooks.get("open_tribunal", _ignore)
        open_neighbour = hooks.get("open_neighbour", _ignore)
        open_creature = hooks.get("open_creature", _ignore)
        open_familiar = hooks.get("open_familiar", _ignore)
        run = hooks.get("run", lambda _command: None)
        self.open_hosting = hooks.get("open_hosting", lambda: None)
        self.server_line = hooks.get("server_line", lambda: None)
        open_fight = hooks.get("open_fight", _ignore)
        open_siege = hooks.get("open_siege", _ignore)
        self.saga, self.p = saga, p
        #: Where its pictures are read from.
        self.read: PictureSource = hooks.get("picture", picture_files.local_picture)
        self.open_tribunal = open_tribunal
        self.open_neighbour = open_neighbour
        self.placer = hooks.get("placer")
        self.open_covenant = open_covenant
        self.open_character, self.open_laboratory = open_character, open_laboratory
        column = QVBoxLayout(self)
        column.setContentsMargins(L, M, M, S)
        column.setSpacing(S)
        self.header = page_header(saga.name, ov.saga_card(saga).subtitle, p, "saga")
        column.addWidget(self.header)
        if saga.description:
            column.addWidget(
                text(saga.description, p["foreground"], serif(VALUE), wrap=True)
            )
        self.codex = Codex(p, page_summary.saga(saga))
        opens: dict[str, Callable[[Any], None]] = {
            "character": open_character,
            "covenant": open_covenant,
            "laboratory": open_laboratory,
            "familiar": open_familiar,
            "tribunal": open_tribunal,
            "neighbour": open_neighbour,
            "creature": open_creature,
            "session": hooks.get("open_session", _ignore),
        }
        self.codex.add(
            "The Troupe",
            "troupe",
            troupe_chapter(saga, p, opens, self.read, self._new, run),
        )
        self.codex.add("The Covenants", "covenant", self._covenants())
        # The Region, Stories and Compendium are built when first opened: a
        # pack's Tribunal brings hundreds of neighbours and dozens of
        # creatures, too many cards to draw each time the saga opens.
        self.codex.add(
            "The Region",
            "region",
            lambda: region_chapter(
                saga,
                p,
                self.open_neighbour,
                self._new("Neighbours"),
                self.open_tribunal,
                self._new("Tribunals"),
                self._buttons("The Region"),
                lambda found: self._follow(opens, found),
            ),
        )
        self.codex.add(
            "Stories",
            "story",
            lambda: stories_chapter(saga, p, self.open_neighbour, self._new("Stories")),
        )
        # The Atlas is built when first opened: its maps are large pictures.
        run_ended = hooks.get("run_ended", lambda command, _ended: run(command))
        self.codex.add(
            "The Atlas",
            "atlas",
            lambda: AtlasChapter(
                saga,
                p,
                run,
                run_ended,
                self.codex.inspect,
                self.read,
                hooks.get("keep_picture", picture_files.keep_local),
                hooks.get("picture_coming"),
            ),
        )
        #: The store cards Compendium shows, by store, once built.
        self.store_cards: dict[str, ClickableCard] = {}
        #: Saga Content's card, once built: on Saga Settings for the
        #: storyguide, at the top of Compendium for anyone else.
        self.content: ClickableCard | None = None
        open_store = hooks.get("open_store", _ignore)
        self.codex.add(
            "Compendium",
            "library",
            lambda: self._compendium(open_store, open_creature, open_content),
        )
        self.codex.add(
            CONFLICTS_CHAPTER,
            "combat",
            lambda: conflicts_chapter(saga, p, run, open_fight, open_siege),
        )
        self.plays_online = virtual_tabletop.on()
        self.codex.add("Seasons", "season", self._seasons(open_seasons))
        self.settings = SettingsChapter(
            saga,
            p,
            self.codex,
            run,
            self._buttons(SETTINGS_CHAPTER),
            lambda: self._content_card(open_content),
            hooks.get("open_books", lambda: None),
        )
        self.codex.add(SETTINGS_CHAPTER, "edit", self.settings.page, SAGA_SETTINGS)
        sessions_hook, players_hook = hooks.get("sessions"), hooks.get("players")
        if self.plays_online:
            # Built when first opened, as Saga Management is.
            self.codex.add(
                CHRONICLE_CHAPTER,
                "history",
                lambda: self._chronicle(
                    sessions_hook, hooks.get("handouts"), players_hook
                ),
                CHRONICLE_PART,
            )
        self.codex.add(
            "Saga Management",
            "manage",
            # Built when first opened, as The Region is: its Sessions list
            # and buttons are drawn only for the storyguide who looks.
            lambda: self._management(sessions_hook, players_hook),
            "saga-management",
        )
        column.addWidget(self.codex, 1)

    def chapters(self) -> list[str]:
        return self.codex.chapters()

    @staticmethod
    def _follow(opens: dict[str, Callable[[Any], None]], found: Ref) -> None:
        """Open the record a link of the Region by place names."""
        kind = found.kind.removesuffix("s")
        if kind in opens:
            opens[kind](found.id)

    def _new(self, spot: str, hint: str = "") -> QWidget | None:
        return self.placer.new_card(spot, hint=hint) if self.placer else None

    def _buttons(self, spot: str) -> list[QPushButton]:
        return self.placer.buttons(spot) if self.placer else []

    def _covenants(self) -> QWidget:
        p, saga = self.p, self.saga
        figures = ov.covenant_cards(saga)
        troupe = sum(f.played for f in figures)
        covenants: list[QWidget] = [
            covenant_card(f, p, self.open_covenant) for f in figures
        ]
        people = [
            person_card(saga, c, p, self.open_character, self.read)
            for c in ov.members(saga, None)
        ]
        labs = [lab_card(f, p, self.open_laboratory) for f in ov.lab_cards(saga, None)]
        parts: list[QWidget] = []
        for title, cards, across in (
            ("Covenants", covenants, 2),
            ("Unassigned Characters", people, CARDS_ACROSS),
            ("Unassigned Laboratories", labs, 2),
        ):
            listed = with_new(cards, self._new(title))
            parts.append(chapter_title(f"{title} ({len(cards)})", p))
            if title == "Covenants" and 0 < troupe < len(cards):
                # The troupe's covenants, then a divider, then the rest.
                parts.append(card_grid(cards[:troupe], across))
                parts.append(divider("Other covenants", p))
                listed = listed[troupe:]
            parts.append(
                card_grid(listed, across)
                if listed
                else text("None.", p["dim"], serif(VALUE, italic=True))
            )
        return scrolling_page(p, *parts)

    def _seasons(self, open_seasons: Callable[[], None]) -> QWidget:
        p, saga = self.p, self.saga
        kept = len(viewing.season_records(saga))
        past = ClickableCard(p, pad=16)
        card_title(
            past,
            "The Seasons Played",
            "What everyone did each season, and what it gave them",
            p,
            symbol_label(artwork.icon("season"), p),
        )
        past.column.addWidget(card_facts([cs.Fact("Recorded", str(kept))], p))
        past.clicked = open_seasons
        self.seasons = past
        rows = self._rows("Seasons")
        progress = (
            f" ({saga.season_day} days passed, {seasons.days_remaining(saga)} remaining)"
            if saga.season_day
            else ""
        )
        return scrolling_page(
            p,
            chapter_title("The Date", p),
            text(
                f"It is {saga.current_season} {saga.current_year}{progress}. Advance Season, "
                "at the top of the window, plays the rest of the season out.",
                p["foreground"],
                serif(VALUE),
                wrap=True,
            ),
            *([action_rows(rows, p)] if rows else []),
            chapter_title("Records", p),
            card_grid([past], 2),
        )

    def _content_card(self, open_content: Callable[[], None]) -> ClickableCard:
        """Saga Content's card, for Saga Settings' Content in Play: the
        books in play and what else it holds, counted."""
        p = self.p
        content = ClickableCard(p, pad=16)
        card_title(
            content,
            "Saga Content",
            "The books in play, catalogs, House Rules and spells",
            p,
            symbol_label(artwork.icon("library"), p),
        )
        content.column.addWidget(card_facts(scs.header_facts(self.saga), p))
        content.clicked = open_content
        self.content = content
        return content

    def _compendium(
        self, open_store: Open, open_creature: Open, open_content: Callable[[], None]
    ) -> QWidget:
        """Compendium: for the storyguide, the Armarium's and the
        Custodia Mirabilium's cards (one for each of stores.STORES); for
        anyone else, who has no Saga Settings, Saga Content's card; then
        the Bestiary."""
        p, saga = self.p, self.saga
        parts: list[QWidget] = []
        for store in stores.STORES.values():
            if viewing.reads(part=store.section):
                self.store_cards[store.key] = store_card(saga, store, p, open_store)
        if self.store_cards:
            parts.append(chapter_title("Compendium", p))
            parts.append(card_grid(list(self.store_cards.values()), 2))
        if not viewing.reads(part=SAGA_SETTINGS):
            # Saga Content is everyone's to read; the storyguide meets its
            # card on Saga Settings, so it is shown here only to the rest.
            parts.append(chapter_title("Content in Play", p))
            parts.append(card_grid([self._content_card(open_content)], 2))
        parts += bestiary_part(saga, p, open_creature, self._new("Creatures"))
        return scrolling_page(p, *parts)

    def _rows(self, spot: str) -> list[tuple[QPushButton, str]]:
        """The actions placed at `spot`, each with what it does; the
        hosting ones as one Host for Players row (gui/hosting.py starts,
        stops and manages Remote seats). While the Chronicle chapter is
        shown, Saga Management leaves out what the registry places there."""
        placed = self.placer.placed_buttons(spot) if self.placer else []
        rows: list[tuple[QPushButton, str]] = []
        for item, button in placed:
            if spot != CHRONICLE_CHAPTER and self._in_chronicle(item.action):
                continue
            if item.action in HOSTING_ACTIONS:
                if not any(row[0].objectName() == "hosting" for row in rows):
                    rows.append(self._hosting_row())
                continue
            rows.append((button, menu_forms.management_note(item.action)))
        return rows

    def _in_chronicle(self, action: str) -> bool:
        return self.plays_online and menu_forms.lives_at(
            action, NodeKind.SAGA, CHRONICLE_CHAPTER
        )

    def _who_joins(self, players: SectionHook | None) -> list[QWidget]:
        """The Players section: the host's alone; a storyguide joined from
        a Remote seat reads why not instead (ADR 0014), then whether the
        server it joined is behind the newest release. The Host for Players
        row is drawn with the chapter's other action rows."""
        p = self.p
        if not viewing.current().hosts:
            server = self.server_line()
            return [
                text(HOSTS_ONLY_NOTE, p["dim"], serif(VALUE, italic=True), wrap=True),
                *([server] if server is not None else []),
            ]
        if players is not None and viewing.reads(part=PLAYERS_SECTION):
            return [players(self.codex.inspect)]
        return []

    def _chronicle(
        self,
        sessions: SectionHook | None,
        handouts: SectionHook | None,
        players: SectionHook | None,
    ) -> QWidget:
        """The Chronicle chapter: what the storyguide prepares and runs play
        with. Sessions and the Scenes library, the written Handouts, then
        the Players and Host for Players."""
        p = self.p
        parts: list[QWidget] = [
            hook(self.codex.inspect) for hook in (sessions, handouts) if hook
        ]
        parts += self._who_joins(players)
        rows = self._rows(CHRONICLE_CHAPTER)
        if rows:
            parts.append(action_rows(rows, p))
        return scrolling_page(p, chapter_title(CHRONICLE_CHAPTER, p), *parts)

    def _management(
        self, sessions: SectionHook | None, players: SectionHook | None = None
    ) -> QWidget:
        """Saga Management: import and export; with the Virtual Tabletop
        preview off, also the Players, Host for Players and the Sessions."""
        p = self.p
        rows = self._rows("Saga Management")
        parts: list[QWidget] = [
            action_rows(rows, p)
            if rows
            else text("Nothing to manage.", p["dim"], serif(VALUE, italic=True))
        ]
        if not self.plays_online:
            # Who may sign in, beside Host for Players; a remote storyguide's
            # sentence after the Sessions.
            joins = self._who_joins(players)
            sessions_part = [sessions(self.codex.inspect)] if sessions else []
            if viewing.current().hosts:
                parts += joins + sessions_part
            else:
                parts += sessions_part + joins
        return scrolling_page(p, chapter_title("Saga Management", p), *parts)

    def _hosting_row(self) -> tuple[QPushButton, str]:
        """Host for Players, opening the window that hosts and manages."""
        button = edit_button(
            "Host for Players", self.p, self.open_hosting, menu_icons["host_saga"]
        )
        button.setObjectName("hosting")
        if hosting.HOST.running:
            return button, menu_forms.management_note("stop_hosting")
        return button, HOSTING_NOTE
