"""The desktop Character sheet in the Codex layout: a header
with the name and the character's state at a glance, the
Characteristics as cards, a rail of chapters on the left and an
inspector on the right that shows whatever was last chosen.

What it says comes from the shared core (sheets/character.py and the
modules it reads); only how it is drawn is here. The tables are Qt Model/View: a
QStandardItemModel of the core's rows, shown by a view (a proxy model
sorts and filters the spells). Every choice is a signal the inspector
listens to.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from functools import partial
from typing import Any

from PySide6.QtCore import QModelIndex, QSize, QSortFilterProxyModel, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QIcon,
    QImage,
    QMouseEvent,
    QPixmap,
    QResizeEvent,
    QShowEvent,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableView,
    QToolButton,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from .. import (
    artwork,
    casting_text,
    catalog,
    connections,
    deeds,
    entry_reading,
    giving,
    marriages,
    page_summary,
    picture_files,
    portraits,
    saga_index,
    seasons,
    seat,
    section_verbs,
    tradition_text,
    traditions,
    viewing,
    vis,
    world,
)
from .. import books as bk
from .. import enchanted_devices as ed
from .. import lab_texts as lt
from .. import laboratories as labs
from .. import lineage as lineages
from .. import page_lists as pls
from .. import saga_overview as ov
from .. import sheet_text as st
from .. import spells as spl
from ..actions import NodeKind
from ..arts import (
    ART_ABBREVIATIONS,
    FORMS,
    TECHNIQUES,
    Technique,
    is_art,
    is_technique,
)
from ..arts import Form as ArtForm
from ..commands import Choice, Command, Form, SectionOps
from ..forms import agents as agent_forms
from ..forms import character as cf
from ..forms import church as church_forms
from ..forms import condition as condition_forms
from ..forms import constant_effect as constant_forms
from ..forms import covers as cover_forms
from ..forms import criamon as criamon_forms
from ..forms import device as device_forms
from ..forms import go_to as go_to_forms
from ..forms import heartbeast as heartbeast_forms
from ..forms import menu as menu_forms
from ..forms import menu_steps, player_handouts, row_cast
from ..forms import notes_goals as goal_forms
from ..forms import power as power_forms
from ..forms import proxy as proxy_forms
from ..forms import read_in_full as read_forms
from ..forms import religion as religion_forms
from ..forms import reveal as reveal_forms
from ..forms import season as season_forms
from ..forms import secrets as secret_forms
from ..forms import sheet_roll as sheet_roll_forms
from ..forms import virtue_states as state_forms
from ..forms import whereabouts as whereabouts_forms
from ..forms import world as world_forms
from ..markup import escape, plural
from ..models import (
    CHARGED,
    IN_HEARTBEAST,
    LINE,
    Agent,
    Character,
    Saga,
    ScoredTrait,
    TraditionDef,
)
from ..models.definitions import ROLL_CHARACTERISTICS
from ..picture_files import PictureSource
from ..references import Fact
from ..rules import activities as season_rules
from ..rules import agents as agent_rules
from ..rules import aging as aging_rules
from ..rules import bjornaer as bj
from ..rules import body, conditions, enchantment, faiths, hybrid_magic, library
from ..rules import characteristics as characteristic_rules
from ..rules import criamon as criamon_rules
from ..sections import (
    AGENTS_SECTION,
    CANON_SECTION,
    CHAR_AHEAD_SECTION,
    CONDITIONS_SECTION,
    CONSTANT_EFFECTS_SECTION,
    COVERS_SECTION,
    NOTES_SECTION,
    ORDINATIONS_SECTION,
    PETITIONS_SECTION,
    POWERS_SECTION,
    PROXY_SECTION,
    REFINEMENTS_SECTION,
    SECRETS_SECTION,
    STIGMATA_SECTION,
)
from ..sheets import character as cs
from ..sheets import familiar as fs
from ..sheets import laboratory as labs_sheet
from ..tables import Table
from . import marks, motion, pictures
from .cards import ClickableCard, edit_button
from .church import ledger as church_ledger
from .diary_list import diary_list
from .direct_edits import fatigue_ladder, wound_track
from .editing import (
    Chooser,
    RowVerb,
    Run,
    RunRedrawn,
    choose_cards,
    choose_rows,
    empty_line,
    follower,
    give_verb,
    listed_ops,
    opening,
    run_nothing,
    section,
    verb_buttons,
)
from .figures import (
    Dial,
    fact_grid,
    prose,
    trait_list,
)
from .filter_bar import FilterBar, page_list_bar
from .manage import RecordControls
from .markup_html import plain, to_html
from .medallions import Medallion
from .menus import Placer
from .pages import action_rows, card_grid, card_title, familiar_card
from .research import research_chapter
from .sheet_header import (
    Frame,
    SheetHeader,
    cards_for,
    characteristics_side,
    saved_on,
)
from .state_banner import Filling, StateBanner, TakeShapeBanner
from .style.pieces import (
    STATUS,
    NameTitle,
    chapter_title,
    data_font,
    own_sheet,
    pill,
    scrolling_page,
    serif,
    text,
    tier_badge,
)
from .style.pieces import heading as heading_font
from .style.tokens import DATA, HEADING, HINT, LABEL, VALUE, XS, L, M, S
from .themes import Palette
from .timeline import Calendar, legend, season_text
from .widgets.buttons import changing_button, roll_die, set_anchor
from .widgets.codex import Codex
from .widgets.decks import NewCard, Pips
from .widgets.inspector import Symbol
from .widgets.layouts import FlowBlock, WrapBeforeCut
from .widgets.rail import choose_key, offer_rows
from .widgets.rows import ROW_HEIGHT, XP_BAR, XP_FROM, TallRows, XpBarDelegate
from .widgets.tables import arts_heat_grid, table_view
from .widgets.tables import table_style as _table_style

#: An Art's symbol in a table, in pixels.
ART_SYMBOL = 20
#: Row heights of the tables.
ROW = ROW_HEIGHT
#: An Ability's mark in its row, the taller row it needs, and the mark
#: drawn large, with its engraved lines, in the panel beside the chapter.
ABILITY_MARK = 24
ABILITY_ROW = 34
ABILITY_MARK_LARGE = 64
#: An Ability table's Score column, which a chosen row's d10 sits beside.
ABILITY_SCORE = 2

#: Roll from the sheet (forms.sheet_roll), and the spot (menu_forms.
#: SPOT_SECTIONS) that sets it out for each section whose chosen row it rolls.
ROLL = "sheet_roll"
ROLL_SPOTS = {
    section: spot
    for spot, section in menu_forms.SPOT_SECTIONS.items()
    if section in (sheet_roll_forms.ABILITIES, sheet_roll_forms.CHARACTERISTICS)
}

#: The chapters, in order, with each one's icon (artwork.ICON_NAMES).
CHAPTERS = (
    ("Statblock", "character"),
    ("Description", "character"),
    ("Abilities", "library"),
    ("Virtues & Flaws", "magic"),
    # His faith and what it lets him do, and a cleric's career; its icon
    # is his faith's (forms.religion.icon).
    ("Religion", "church"),
    ("Hermetic Magic", "enchanted_item"),
    # A Criamon magus's path, its stations and his stigmata.
    ("The Enigma", "twilight"),
    ("Research", "lab_text"),
    ("Inventory", "combat"),
    ("Agents", "faction"),
    # What he does in play from the supplements, under his interests.
    ("Deeds", "deeds"),
    ("Planning", "season"),
    ("Diary", "year"),
    ("Secrets", "secrets"),
)

#: A status tone's colour (character_sheet.condition).
TONES = {cs.GOOD: "text-success", cs.WARNING: "text-warning", cs.BAD: "text-error"}


def _fixed_font() -> QFont:
    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    font.setFamilies(["Cascadia Mono", "Consolas", font.family()])
    return font


class TextBlock(QLabel):
    """Core text (app markup) as a selectable, wrapping label."""

    def __init__(
        self, words: str, palette: Palette, *, pre: bool = False, mono: bool = False
    ) -> None:
        """`pre` keeps runs of spaces; `mono` also sets a fixed-pitch font,
        for the core's tables padded into columns."""
        super().__init__(to_html(words, palette, pre=pre or mono))
        if mono:
            self.setFont(_fixed_font())
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)


class PointsLine(TextBlock):
    """The creation points under a Characteristic card's description in
    the inspector while `name`'s card is edited In Creation, set again
    (show_points) at each change of the score."""

    def __init__(self, name: str, palette: Palette) -> None:
        super().__init__("", palette)
        self.name, self.p = name, palette
        self.setFont(serif(VALUE))
        self.setContentsMargins(0, S, 0, 0)

    def show_points(self, points: str) -> None:
        self.setText(to_html(points, self.p))


_ALIGNED = re.compile(r"^\[\$label\](.*?):\s*\[/\] (.*)$")


def is_aligned(line: str) -> bool:
    """Whether `line` is one of the core's `label: value` lines
    (markup.aligned)."""
    return _ALIGNED.match(line) is not None


def aligned_parts(line: str) -> tuple[str, str]:
    """One of the core's `label: value` lines (is_aligned) as its label,
    without the colon, and its value (markup)."""
    match = _ALIGNED.match(line)
    assert match is not None, line
    return match.group(1).strip(), match.group(2)


def label_values(words: str, palette: Palette) -> QWidget:
    """The core's `label: value` lines (markup.aligned) as a two-column
    grid, since a proportional font can't line them up with spaces; any
    other text as a TextBlock."""
    lines = [_ALIGNED.match(line) for line in words.splitlines()]
    if not lines or not all(lines):
        return TextBlock(words, palette)
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(M)
    grid.setVerticalSpacing(XS)
    for row, match in enumerate(lines):
        assert match is not None
        grid.addWidget(
            text(f"{match.group(1)}:", palette["label"]),
            row,
            0,
            Qt.AlignmentFlag.AlignTop,
        )
        grid.addWidget(TextBlock(match.group(2), palette), row, 1)
    grid.setColumnStretch(1, 1)
    grid.setRowStretch(len(lines), 1)
    return box


_GAP = re.compile(r"\s{2,}")
_BOLD_LINE = re.compile(r"^\[b\](.*)\[/\]$")


def columns_text(words: str, p: Palette) -> QWidget:
    """The core's text padded into columns with spaces, as a grid, since
    the page's proportional type can't line them up: a line in bold stays
    bold in every cell, and the first column doesn't wrap."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(M)
    grid.setVerticalSpacing(XS)
    rows = []
    for line in words.splitlines():
        bold = _BOLD_LINE.match(line.strip())
        inner = bold.group(1) if bold else line
        cells = _GAP.split(inner.strip()) if inner.strip() else [""]
        if bold:
            cells = [f"[b]{cell}[/]" if cell else "" for cell in cells]
        if inner.startswith("  ") and len(cells) > 1:
            cells.insert(0, "")
        rows.append(cells)
    width = max((len(cells) for cells in rows), default=1)
    for row, cells in enumerate(rows):
        if len(cells) == 1:
            grid.addWidget(TextBlock(cells[0] or " ", p), row, 0, 1, width)
            continue
        for column, cell in enumerate(cells):
            block = TextBlock(cell, p)
            if column == 0:
                block.setWordWrap(False)
            span = width - column if column == len(cells) - 1 else 1
            grid.addWidget(block, row, column, 1, span)
    grid.setColumnStretch(width - 1, 1)
    return box


def side_by_side(*widgets: QWidget, spacing: int = 24) -> QWidget:
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(spacing)
    for widget in widgets:
        row.addWidget(widget, 1, Qt.AlignmentFlag.AlignTop)
    return box


def secrets_chapter(
    saga: Saga, record: Any, p: Palette, run: Callable[[Command], None]
) -> QWidget:
    """A record's Secrets chapter (forms/secrets.py): the storyguide's list
    of every secret, each revealed or not, with Add, Edit, Delete, Reveal,
    Hide and Split; for anyone else (viewing.py) its Known section, the
    secrets revealed."""
    if not secret_forms.storyguides(record):
        return scrolling_page(
            p, section("Known", p, TextBlock(secret_forms.known_text(record), p))
        )
    table = Table(
        ["Secret", "Revealed"],
        [
            [escape(secret_forms.title_of(s)), secret_forms.state_text(s)]
            for s in record.secrets
        ],
        markup=True,
    )

    def is_revealed(row: int) -> bool:
        return 0 <= row < len(record.secrets) and record.secrets[row].revealed

    verbs: list[RowVerb] = [
        (
            "Reveal",
            "open",
            lambda row: reveal_forms.reveal_secret(saga, record, row),
            lambda row: 0 <= row < len(record.secrets) and not is_revealed(row),
        ),
        (
            "Hide Again",
            "secrets",
            lambda row: reveal_forms.conceal_secret(saga, record, row),
            is_revealed,
        ),
        (
            "Split",
            "edit",
            lambda row: secret_forms.split(record, row),
            lambda row: secret_forms.splits(record, row),
        ),
    ]
    return scrolling_page(
        p,
        table_section(
            f"Secrets ({len(record.secrets)})",
            table,
            section_verbs.ops_of(saga, record)[SECRETS_SECTION],
            p,
            run,
            empty=secret_forms.NONE_YET,
            more=verbs,
        ),
        TextBlock(secret_forms.secrets_text(record), p)
        if record.secrets
        else QWidget(),
    )


def connections_section(
    saga: Saga, record: Any, p: Palette, run: Callable[[Command], None]
) -> QWidget:
    """A character's, covenant's or laboratory's Connections: the records
    that point at it or that it sits in (connections.py), each name a
    link that opens it."""
    found = connections.facts(saga, record)
    return section(
        "Connections",
        p,
        fact_grid(found, p, 2, follow=follower(run))
        if found
        else text("No connections.", p["dim"], serif(VALUE, italic=True)),
    )


def trait_section(
    title: str,
    traits: list[ScoredTrait],
    ops: SectionOps,
    p: Palette,
    run: Callable[[Command], None],
    more: Sequence[QWidget] = (),
) -> QWidget:
    """A Personality Traits or Reputations section, with Add, Edit and
    Delete for the row clicked (`ops`, the section's entry in the core's
    table), and `more`: the page's own buttons placed there (Reward or
    Punish on a grog)."""
    chooser = Chooser()
    # A Reputation marked bad (an Academic one) keeps a positive score.
    rows = [(f"{t.name} (bad)" if t.bad else t.name, t.score) for t in traits]
    return section(
        f"{title} ({len(rows)})",
        p,
        trait_list(rows, p, chooser.choose, [st.trait_xp(t) for t in traits])
        if rows
        else empty_line(ops, p, otherwise="None recorded."),
        buttons=[*verb_buttons(ops, chooser, run, p), *more],
    )


def device_section(
    saga: Saga,
    kind: str,
    holder_id: str,
    ops: SectionOps,
    p: Palette,
    run: Callable[[Command], None],
    inspect: Callable[[str, str, str], None],
) -> QWidget:
    """The Enchanted Devices a character, laboratory or covenant holds:
    each device and its effects, with Add, Edit and Delete for the row
    clicked (`ops`, the sheet's Devices entry in the core's table), and
    Instill an Effect, Use a Charge and Use (an effect) where they can act
    (device_forms)."""
    chooser = Chooser()
    targets = ed.device_targets(saga, kind, holder_id)

    def show(index: int) -> None:
        chooser.choose(index)
        device, effect = targets[index]
        name = enchantment.effect_name(effect) if effect is not None else device.name
        inspect(name, "Enchanted Device", ed.target_info_text(saga, targets[index]))

    more = [
        (
            "Instill",
            "magic",
            lambda row: device_forms.instill(saga, kind, holder_id, row),
            lambda row: device_forms.can_take_effect(targets[row][0]),
        ),
        (
            "Use Charge",
            "enchanted_item",
            lambda row: device_forms.use_charge(saga, kind, holder_id, row),
            lambda row: targets[row][1] is None and targets[row][0].type == CHARGED,
        ),
        (
            "Use",
            "magic",
            lambda row: device_forms.use_effect(saga, kind, holder_id, row),
            lambda row: ed.can_use(*targets[row]),
        ),
    ]
    holder = vis.find_holder(saga, kind, holder_id)
    if holder is not None:
        more.append(
            give_verb(saga, giving.DEVICE, holder, lambda: [t[0] for t in targets])
        )
    devices = len(enchantment.held_by(saga, kind, holder_id))
    table = ed.device_table(saga, kind, holder_id)
    view = table_view(table, p, show)
    offer_rows(
        view,
        saga_index.DEVICES,
        lambda device_id: choose_key(
            view, table, saga_index.device_row(saga, kind, holder_id, device_id)
        ),
    )
    return section(
        f"Enchanted Devices ({devices})",
        p,
        view if targets else empty_line(ops, p, otherwise="None recorded."),
        buttons=verb_buttons(ops, chooser, run, p, more=more),
    )


class _ShownRows(QSortFilterProxyModel):
    """A sorting model that shows only the rows whose first column's
    UserRole is among those a filter bar lets through (all, until told).
    The `unsorted` column (the row Casts) isn't sorted by: clicking its
    header keeps the order there was."""

    def __init__(self, unsorted: int) -> None:
        super().__init__()
        self._shown: set[int] | None = None
        self._unsorted = unsorted

    def sort(
        self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder
    ) -> None:
        if column != self._unsorted:
            super().sort(column, order)

    def show_only(self, shown: set[int]) -> None:
        self.beginFilterChange()
        self._shown = shown
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model = self.sourceModel()
        index = model.index(source_row, 0, source_parent)
        return (
            self._shown is None or index.data(Qt.ItemDataRole.UserRole) in self._shown
        )


def _offer_spell_rows(
    view: QTableView, proxy: QSortFilterProxyModel, character: Character, bar: FilterBar
) -> None:
    """Let Find choose a Known Spell's row (offer_rows), through the
    sorted view to the spell's place in spells_known; where `bar`'s
    search or filters hide it, they are cleared first, so it is chosen."""

    def row_of(index: int | None) -> int | None:
        return next(
            (
                r
                for r in range(proxy.rowCount())
                if index is not None
                and proxy.index(r, 0).data(Qt.ItemDataRole.UserRole) == index
            ),
            None,
        )

    def choose(spell_id: str) -> QWidget | None:
        index = saga_index.spell_row(character, spell_id)
        if index is None:
            return None
        row = row_of(index)
        if row is None:
            bar.clear_search_and_filters()
            row = row_of(index)
        if row is None:
            return None
        view.selectRow(row)
        return view

    offer_rows(view, saga_index.SPELLS, choose)


def _fit_height(view: QAbstractItemView, rows: int, row: int = ROW) -> None:
    """Show every row, so the chapter scrolls rather than the table."""
    header = view.horizontalHeader() if isinstance(view, QTableView) else None
    if isinstance(view, QTreeView):
        header = view.header()
    top = header.sizeHint().height() if header is not None else 0
    view.setFixedHeight(rows * row + top + 2 * view.frameWidth() + 2)
    view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)


def _item(words: str = "", *, font: QFont | None = None) -> QStandardItem:
    item = QStandardItem(words)
    item.setEditable(False)
    if font is not None:
        item.setFont(font)
    return item


#: How far each experience bar reached when last drawn, by its table's
#: memory and its row's name: what a bar that moved grows from.
_XP_DRAWN: dict[tuple[str, str], float] = {}


class XpTable(QTreeView):
    """Arts or Abilities as a table grouped under headings, the last column
    an experience bar to the next score. A row's `key` (an Art's name or
    an Ability's index) goes to `on_choose` when the row is chosen. Rows
    are `row` pixels tall, with `icon`-pixel symbols. Given a `memory`
    (whose table this is, as "character id:Abilities"), a bar that has
    moved since that table was last drawn grows to its new length when
    the table is first shown: from where it was, or from nothing for a
    score that went up."""

    def __init__(
        self,
        columns: Sequence[str],
        p: Palette,
        on_choose: Callable[[object], None],
        *,
        row: int = ROW,
        icon: int = ART_SYMBOL,
        memory: str = "",
    ) -> None:
        super().__init__()
        self.p, self.on_choose, self.row = p, on_choose, row
        self.memory = memory
        self.bars: list[tuple[str, QStandardItem, float]] = []
        self.grows = False
        self.model_ = QStandardItemModel(0, len(columns))
        self.model_.setHorizontalHeaderLabels(list(columns))
        self.setModel(self.model_)
        self.setItemDelegate(TallRows(row))
        self.xp_bars = XpBarDelegate(p, row)
        self.setItemDelegateForColumn(len(columns) - 1, self.xp_bars)
        self.setRootIsDecorated(False)
        self.setIndentation(10)
        self.setUniformRowHeights(True)
        self.setIconSize(QSize(icon, icon))
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        _table_style(self, p)
        self.rows = 0
        self.selectionModel().currentRowChanged.connect(self._chosen)
        #: The chosen row's d10, if the table rolls (die_on_chosen).
        self.row_die: QToolButton | None = None
        self._die_column = 0

    def group(self, title: str) -> QStandardItem:
        head = _item(title, font=heading_font(HEADING, self.p, caps=True))
        head.setForeground(QBrush(QColor(self.p["heading"])))
        head.setSelectable(False)
        self.model_.appendRow(head)
        self.setFirstColumnSpanned(self.model_.rowCount() - 1, self.rootIndex(), True)
        self.rows += 1
        return head

    def add(
        self,
        group: QStandardItem | None,
        key: object,
        cells: Sequence[QStandardItem],
        fraction: float,
        bar: str,
    ) -> None:
        cells[0].setData(key, Qt.ItemDataRole.UserRole)
        last = _item()
        last.setData((fraction, bar), XP_BAR)
        (group or self.model_).appendRow([*cells, last])
        self.rows += 1
        self.bars.append((cells[0].text(), last, fraction))

    def finish(self) -> None:
        if self.memory:
            for name, cell, fraction in self.bars:
                drawn = _XP_DRAWN.get((self.memory, name))
                _XP_DRAWN[(self.memory, name)] = fraction
                if drawn is not None and drawn != fraction:
                    cell.setData(drawn if fraction > drawn else 0.0, XP_FROM)
                    self.grows = True
        self.expandAll()
        header = self.header()
        for column in range(self.model_.columnCount() - 1):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(
            self.model_.columnCount() - 1, QHeaderView.ResizeMode.Stretch
        )
        header.setStretchLastSection(True)
        _fit_height(self, self.rows, self.row)

    def sizeHintForRow(self, row: int) -> int:
        return self.row

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self.grows:
            self.grows = False
            motion.tween(self, self._grow, motion.SLOW, name="grow")

    def _grow(self, value: float) -> None:
        self.xp_bars.at = value
        self.viewport().update()

    def _chosen(self, current: QModelIndex, _previous: QModelIndex) -> None:
        key = current.siblingAtColumn(0).data(Qt.ItemDataRole.UserRole)
        if key is not None:
            self.on_choose(key)

    def die_on_chosen(self, roll: Callable[[object], None], column: int) -> None:
        """A d10 (roll_die) just after the chosen row's text in `column`,
        on that row only, rolling its key."""

        def press() -> None:
            key = self._chosen_key()
            if key is not None:
                roll(key)

        self.row_die = roll_die(self.p, press, self.viewport())
        self._die_column = column
        # The column keeps room for the die after its text.
        header = self.header()
        width = max(header.sectionSizeHint(column), self.sizeHintForColumn(column))
        header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(column, width + self.row_die.width() + XS)
        self.selectionModel().currentRowChanged.connect(self._place_die)
        header.sectionResized.connect(self._place_die)
        # Folding a group moves the rows under it, or hides the chosen one.
        self.expanded.connect(self._place_die)
        self.collapsed.connect(self._place_die)

    def _chosen_key(self) -> object:
        return self.currentIndex().siblingAtColumn(0).data(Qt.ItemDataRole.UserRole)

    def _place_die(self, *_args: object) -> None:
        die = self.row_die
        if die is None:
            return
        cell = self.currentIndex().siblingAtColumn(self._die_column)
        rect = self.visualRect(cell)
        if self._chosen_key() is None or not rect.isValid():
            # No row chosen, or its group folded away.
            die.hide()
            return
        font = cell.data(Qt.ItemDataRole.FontRole)
        words = QFontMetrics(font if isinstance(font, QFont) else self.font())
        # The score is centred in its cell: the die goes just after it.
        after = rect.center().x() + words.horizontalAdvance(str(cell.data() or "")) // 2
        die.move(after + XS, rect.top() + (rect.height() - die.height()) // 2)
        die.show()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._place_die()


def _score_item(score: str) -> QStandardItem:
    font = data_font(DATA)
    font.setBold(True)
    item = _item(score, font=font)
    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    return item


def _xp_words(xp: int, next_xp: int) -> str:
    return f"{xp} / {next_xp} xp"


class CharacterSheet(QWidget):
    """One character's sheet in the Codex layout."""

    def __init__(
        self,
        saga: Saga,
        character: Character,
        palette: Palette,
        open_familiar: Callable[[str], None] = lambda _id: None,
        run: RunRedrawn = run_nothing,
        controls: RecordControls | None = None,
        placer: Placer | None = None,
        open_sanctum: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        self.saga, self.character, self.p = saga, character, palette
        self.open_familiar = open_familiar
        #: Opens the magus's laboratory, or creates it while they have none.
        self.open_sanctum = open_sanctum
        self.run = run
        self.controls = controls
        self.placer = placer
        outer = QVBoxLayout(self)
        outer.setContentsMargins(L, M, M, S)
        outer.setSpacing(S)
        # In heartbeast shape the cards show the shape's numbers, so they
        # can't be typed into.
        shaped = bj.in_shape(character)
        #: Laid out over the Codex's columns, and kept over them.
        self.header = SheetHeader(
            self._portrait(),
            self._header(),
            self._characteristics_side(),
            cards_for(
                lambda: bj.as_played(self.character).characteristics,
                palette,
                self._inspect_characteristic,
                # An animal grog has Cunning, not Intelligence.
                characteristic_rules.captions(bool(character.animal)),
                None if shaped else saved_on(saga, character, lambda: self.header, run),
                None if shaped else self._typed_characteristic,
                self._characteristic_roll(),
                self._band if self._offers_band() else None,
            ),
            self.title,
        )
        outer.addWidget(self.header)

        self.codex = Codex(
            palette, page_summary.character(saga, character, self.portrait.problem)
        )
        self.inspector = self.codex.inspector
        builders = {
            "Statblock": self._statblock,
            "Description": self._description,
            "Abilities": self._abilities,
            "Virtues & Flaws": self._virtues_flaws,
            "Hermetic Magic": self._hermetic,
            "Research": self._research,
            "Inventory": self._inventory,
            "Agents": self._agents,
            "Religion": self._religion,
            "The Enigma": self._criamon,
            "Deeds": self._deeds,
            "Planning": self._planning,
            "Diary": self._diary,
            "Secrets": lambda: secrets_chapter(saga, character, palette, run),
        }
        # Each chapter is built when first on show (Codex.add).
        for name, concept in CHAPTERS:
            if name in _left_out(saga, character):
                continue
            if name == "Religion":
                concept = religion_forms.icon(character)
            if name == "Secrets":
                if secret_forms.shown(character):
                    self.codex.add(
                        secret_forms.tab_title(character), concept, builders[name]
                    )
                continue
            self.codex.add(name, concept, builders[name])
            if name == "Hermetic Magic" or (
                name == "Virtues & Flaws" and character.type != "magus"
            ):
                for tradition in traditions.of(character):
                    self.codex.add(
                        tradition.title, "magic", partial(self._tradition, tradition)
                    )
        if controls is not None:
            manage = controls
            self.codex.add(
                "Manage",
                "manage",
                lambda: manage.chapter(
                    palette,
                    display=[self.header.switch(palette)],
                ),
            )
        outer.addWidget(self.codex, 1)
        self.header.follow(self.codex)

    def chapters(self) -> list[str]:
        return self.codex.chapters()

    def open_chapter(self, name: str) -> None:
        self.codex.open_chapter(name)

    def inspect(
        self,
        title: str,
        subtitle: str,
        markup: str,
        symbol: Symbol = None,
        extra: QWidget | None = None,
    ) -> None:
        self.codex.inspect(title, subtitle, markup, symbol, extra=extra)

    def _inspect_characteristic(self, name: str, extra: QWidget | None = None) -> None:
        """A clicked Characteristic card: its description, score and Aging
        Points, with any `extra` under them."""
        c = self.character
        self.inspect(
            *characteristic_rules.inspected(
                name,
                getattr(bj.as_played(c).characteristics, name),
                cunning=bool(c.animal),
                aging_points=c.aging.aging_points.get(name, 0),
                lowered_by_aging=not aging_rules.unaging(c),
            ),
            extra=extra,
        )

    def _typed_characteristic(self, name: str, score: int) -> None:
        """A Characteristic card being edited In Creation: the creation
        points with the score typed, under the card's description in the
        inspector, the line alone changed as the score does."""
        base = score - characteristic_rules.epitome_bonus(self.character, name)
        points = cf.characteristic_points(self.saga, self.character, name, base)
        if points is None:
            return
        shown = self.codex.inspector.extra
        if isinstance(shown, PointsLine) and shown.name == name:
            shown.show_points(points)
            return
        line = PointsLine(name, self.p)
        line.show_points(points)
        self._inspect_characteristic(name, extra=line)

    # The header

    def _portrait(self) -> Portrait:
        """The portrait over the rail, the largest 4:5 its track holds."""
        self.portrait = Portrait(
            self.saga,
            self.character,
            self.p,
            self.run,
            self.controls.picture if self.controls else picture_files.local_picture,
            self.controls.keep if self.controls else picture_files.keep_local,
            self.controls.picture_lacks if self.controls else None,
        )
        return self.portrait

    def _header(self) -> QWidget:
        """The name with a rubricated initial, the line under it, and
        Confidence, Warping, Decrepitude and condition."""
        p, c = self.p, self.character
        box = QWidget()
        row = WrapBeforeCut(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(M)
        self.title = NameTitle(c.name, cs.subtitle(self.saga, c), p, cuts=True)
        row.addWidget(self.title, 1, Qt.AlignmentFlag.AlignTop)

        b = c.background
        confidence = QVBoxLayout()
        confidence.setSpacing(XS)
        confidence.addWidget(text("Confidence", p["label"], serif(LABEL, caps=True)))
        pips = QHBoxLayout()
        pips.addWidget(
            text(str(b.confidence_score), p["foreground"], serif(HEADING, bold=True))
        )
        pips.addWidget(
            Pips(b.confidence_points, max(5, b.confidence_points), p["mark"])
        )
        confidence.addLayout(pips)
        confidence.addStretch(1)
        row.addLayout(confidence)
        row.addSpacing(10)
        warping = Dial(cs.warping_dial(c), "Warping", p["text-warning"], p)
        row.addWidget(warping)
        row.addWidget(Dial(cs.decrepitude_dial(c), "Decrepitude", p["text-error"], p))
        status = QVBoxLayout()
        status.setSpacing(XS)
        for words, tone in cs.condition(c):
            status.addWidget(pill(STATUS, words, p[TONES[tone]], p))
        status.addStretch(1)
        row.addLayout(status)
        # The buttons in a block that wraps onto further lines where the
        # row is short of room, before the name and the line under it are
        # cut short (WrapBeforeCut); never taller than the dials, so the
        # header is never taller for it.
        buttons = FlowBlock(tallest=warping.minimumHeight())
        row.keep(self.title, buttons)
        mode = self.controls.mode(p) if self.controls is not None else None
        if mode is not None:
            buttons.flow.addWidget(mode)
        self.sanctum_button = self._sanctum_button()
        if self.sanctum_button is not None:
            buttons.flow.addWidget(self.sanctum_button)
        self.info_edit = changing_button(
            "Edit",
            p,
            lambda: self.run(cf.character_info_form(self.saga, c)),
        )
        self.info_edit.setToolTip("Edit Character Info")
        buttons.flow.addWidget(self.info_edit)
        buttons.flow.addWidget(self._characteristics_edit())
        row.addWidget(buttons, 0, Qt.AlignmentFlag.AlignTop)
        return box

    def _sanctum_button(self) -> QPushButton | None:
        """A magus's Sanctum, one click from their sheet: New Sanctum while
        they have none."""
        c, open_sanctum = self.character, self.open_sanctum
        if c.type != "magus" or open_sanctum is None:
            return None
        lab = labs_sheet.sanctum(self.saga, c)
        if lab is None and not viewing.offers("create_laboratory"):
            return None
        button = edit_button(
            "Sanctum" if lab is not None else "New Sanctum",
            self.p,
            open_sanctum,
            "laboratory",
        )
        button.setToolTip(
            f"Open {lab.name}" if lab is not None else "Create their laboratory"
        )
        return button

    def _characteristics_edit(self) -> QPushButton:
        """The cards' Characteristics button (their form), after Edit, only
        while the character is In Creation (In Play the cards are edited
        one at a time)."""
        self.characteristics_edit = changing_button(
            "Characteristics",
            self.p,
            lambda: self.run(cf.characteristics_form(self.saga, self.character)),
        )
        self.characteristics_edit.setToolTip("Edit Characteristics")
        if not self.character.in_creation:
            self.characteristics_edit.hide()
        return self.characteristics_edit

    def _characteristics_side(self) -> QWidget:
        """At the end of the name's row: the bookmark."""
        return characteristics_side(
            None, self.controls.bookmark(self.p) if self.controls else None
        )

    # Chapters

    def _statblock(self) -> QWidget:
        """A Line or Sketch character as the books print an NPC; each part
        is edited where it lives, in the header or its own chapter."""
        p = self.p
        parts: list[QWidget] = []
        for heading, words in cs.statblock(self.saga, self.character):
            parts += [_subheading(heading, p), TextBlock(words, p)]
        return scrolling_page(
            p,
            section(
                "Statblock",
                p,
                *parts,
                edits={
                    "Edit": lambda: self.run(
                        cf.character_info_form(self.saga, self.character)
                    )
                },
            ),
        )

    def _edit_buttons(
        self, forms: dict[str, Form], *names: str, label: str = "Edit"
    ) -> dict[str, Callable[[], None]]:
        """The Edit buttons for the forms `names`: one called `label`, or one
        per form named for it."""
        return {
            (label if len(names) == 1 else name): (
                lambda form=forms[name]: self.run(form)
            )
            for name in names
        }

    def _description(self) -> QWidget:
        """Who the character is, in the book's type: facts with small-caps
        labels, prose with a rubricated initial, and traits, wounds and
        Fatigue drawn rather than listed."""
        saga, c, p = self.saga, self.character, self.p
        forms = cf.description_edits(saga, c)
        parts: list[QWidget] = [
            section("At a Glance", p, fact_grid(cs.glance_facts(saga, c), p, 6))
        ]
        if c.type == "magus":
            parts += self._hermetic_sections(forms)
        # One above the other: side by side, with their buttons, they are
        # wider than the chapter beside the inspector.
        table = self._table()
        parts.append(
            trait_section(
                "Personality Traits",
                c.personality_traits,
                table[section_verbs.PERSONALITY_TRAITS_SECTION],
                p,
                self.run,
                self._placed("Personality Traits"),
            )
        )
        parts.append(
            trait_section(
                "Reputations",
                c.reputations,
                table[section_verbs.REPUTATIONS_SECTION],
                p,
                self.run,
                self._placed("Reputations"),
            )
        )
        if goal_forms.shown(saga, c):
            parts.append(self._notes_goals())
        if world.holds_standing(saga, c):
            parts += relations(saga, c, p, self.run, links=False)
        parts += self._biography_sections(forms)
        parts += self._health_sections(forms)
        if c.conditions:
            parts.append(self._conditions())
        parts.append(self._constant_effects())
        if cover_forms.shown(c):
            parts.append(self._covers())
        return scrolling_page(p, *parts)

    def _notes_goals(self) -> QWidget:
        """Notes & Goals (forms/notes_goals.py): the player's own notes and
        goals, for those who read them; a goal shared, for the troupe."""
        saga, c, p = self.saga, self.character, self.p
        table = Table(
            ["Notes & Goals", "Aim", "Read by"],
            goal_forms.table_rows(saga, c),
            markup=True,
        )
        plan: RowVerb = (
            "Plan",
            "open",
            lambda row: goal_forms.plan_form(saga, c, row),
            lambda row: goal_forms.plans(saga, c, row),
        )
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(
            table_section(
                goal_forms.title(saga, c),
                table,
                self._table()[NOTES_SECTION],
                p,
                self.run,
                empty="No goals yet.",
                more=[plan],
            )
        )
        column.addWidget(TextBlock(goal_forms.text(saga, c), p))
        return box

    def _hermetic_sections(self, forms: dict[str, Form]) -> list[QWidget]:
        """A magus's Hermetic Background, and his familiar (or the card to
        bind one)."""
        saga, c, p = self.saga, self.character, self.p
        parts: list[QWidget] = []
        sigil = c.hermetic.wizards_sigil
        lineage: list[QWidget] = [fact_grid(cs.hermetic_facts(c), p)]
        if sigil:
            lineage.append(_sigil(sigil, p))
        lineage.append(TextBlock(lt.access_text(saga, c), p))
        parts.append(
            section(
                "Hermetic Background",
                p,
                *lineage,
                edits=self._edit_buttons(forms, "Hermetic Background"),
                buttons=self._texts_read(),
            )
        )
        if proxy_forms.shown(c):
            tribunal = section(
                "Tribunal",
                p,
                TextBlock(proxy_forms.text(saga, c), p),
                edits={"Edit": lambda: self.run(proxy_forms.form(saga, c))},
            )
            tribunal.setObjectName(PROXY_SECTION)
            parts.append(tribunal)
        familiar = saga.familiar_of(c.id)
        if familiar is not None:
            parts.append(
                section(
                    "Familiar",
                    p,
                    familiar_card(
                        fs.familiar_card(saga, familiar), p, self.open_familiar
                    ),
                )
            )
        elif self.placer is not None and not heartbeast_forms.shown(c):
            bind = self.placer.new_card(
                "Familiar", hint="Bind one: the familiar is shown here."
            )
            if bind is not None:
                parts.append(section("Familiar", p, card_grid([bind], 2)))
        return parts

    def _biography_sections(self, forms: dict[str, Form]) -> list[QWidget]:
        """Biographical Detail, connections, lineage and marriages."""
        saga, c, p = self.saga, self.character, self.p
        parts: list[QWidget] = []
        parts.append(
            section(
                "Biographical Detail",
                p,
                fact_grid(cs.biographical_facts(saga, c), p, 4),
                _subheading("Appearance", p),
                prose(c.description.physical_description, p, initial=False),
                _subheading("Biography", p),
                prose(c.description.biography, p),
                edits=self._edit_buttons(forms, "Biographical Detail"),
            )
        )
        parts.append(connections_section(saga, c, p, self.run))
        if lineages.shown(saga, c):
            line = section("Lineage", p, TextBlock(lineages.text(saga, c), p))
            line.setObjectName(lineages.SECTION)
            parts.append(line)
        if marriages.of_character(saga, c):
            wed = section(
                "Marriages", p, TextBlock(marriages.character_text(saga, c), p)
            )
            wed.setObjectName(marriages.CHARACTER_SECTION)
            parts.append(wed)
        return parts

    def _health_sections(self, forms: dict[str, Form]) -> list[QWidget]:
        """Health (wounds and Fatigue) and Aging."""
        saga, c, p = self.saga, self.character, self.p
        parts: list[QWidget] = []
        health: list[QWidget] = [
            wound_track(
                c,
                cs.wound_track(c),
                p,
                self.run,
                editable=not seat.read_only(),
                when=body.today(saga),
            ),
            _subheading("Fatigue", p),
            fatigue_ladder(
                c, cs.fatigue_track(c), p, self.run, editable=not seat.read_only()
            ),
            fact_grid(cs.health_facts(c, saga), p, 4),
        ]
        parts.append(
            section(
                "Health",
                p,
                *health,
                # The Fatigue chips set the level, so only Wounds has an
                # Edit button here.
                edits=self._edit_buttons(forms, "Wounds", label="Wounds"),
                buttons=[*self._placed("Health"), *self._enter_state()],
            )
        )
        aging = cs.aging_facts(c)
        frailty = cs.frailty_markup(c, saga)
        effects = c.aging.effects
        if c.aging.twilight_scars.strip():
            effects = (effects + "\n\n" if effects else "") + (
                "Twilight Scars: " + "; ".join(c.aging.twilight_scars.splitlines())
            )
        parts.append(
            section(
                "Aging",
                p,
                *([TextBlock(frailty, p)] if frailty else []),
                *([fact_grid(aging, p, 4)] if aging else []),
                *([prose(effects, p, initial=False)] if effects or not aging else []),
                edits=self._edit_buttons(forms, "Aging"),
                buttons=self._placed("Aging"),
            )
        )
        return parts

    def _enter_state(self) -> list[QWidget]:
        """Health's button entering a Virtue's state not held; a held one
        is left from the state band."""
        offer = state_forms.health_offer(self.character)
        if offer is None:
            return []
        return [changing_button(offer.label, self.p, lambda: self.run(offer.step()))]

    def _placed(self, section_name: str) -> list[QWidget]:
        """The More menu's buttons placed beside `section_name`."""
        return list(self.placer.buttons(section_name)) if self.placer else []

    def _table(self) -> dict[str, SectionOps]:
        """The core's Add, Edit and Delete for each of the sheet's sections,
        built once for the page being drawn."""
        return section_verbs.ops_of(self.saga, self.character)

    def _covers(self) -> QWidget:
        """The character's deep covers and personae (HoH:S pp. 87-89)."""
        p, c = self.p, self.character
        chooser = Chooser()
        rows = cover_forms.table(c)
        chooser.listeners.append(
            lambda index: (
                self.inspect(
                    c.covers[index].name or "A cover",
                    c.covers[index].kind,
                    cover_forms.info(c, index),
                )
                if index is not None and index < len(c.covers)
                else None
            )
        )
        line = cover_forms.personae_line(c, saga=self.saga)
        widget = section(
            cover_forms.title(c),
            p,
            table_view(rows, p, chooser.choose)
            if rows.rows
            else TextBlock(cover_forms.EMPTY, p),
            *([TextBlock(line, p)] if line else []),
            buttons=[
                *verb_buttons(self._table()[COVERS_SECTION], chooser, self.run, p),
                *self._placed("Covers"),
            ],
        )
        widget.setObjectName(COVERS_SECTION)
        return widget

    def _conditions(self) -> QWidget:
        """The Conditions spells have left on the character, each ended by
        the storyguide or its Duration (ADR 0002)."""
        p, c = self.p, self.character
        chooser = Chooser()
        chooser.listeners.append(
            lambda index: (
                self.inspect(
                    conditions.name(c.conditions[index]),
                    c.conditions[index].duration,
                    condition_forms.info(c, index),
                )
                if index is not None and index < len(c.conditions)
                else None
            )
        )
        widget = section(
            condition_forms.title(c),
            p,
            table_view(condition_forms.table(c), p, chooser.choose),
            buttons=verb_buttons(
                self._table()[CONDITIONS_SECTION],
                chooser,
                self.run,
                p,
                nouns=("Add", "Edit", "End"),
            ),
        )
        widget.setObjectName(CONDITIONS_SECTION)
        return widget

    def _constant_effects(self) -> QWidget:
        """The supernatural effects on the character all the time, and the
        Warping each gives a year (DE pp. 390-391)."""
        p, c = self.p, self.character
        chooser = Chooser()
        rows = constant_forms.table(c)
        chooser.listeners.append(
            lambda index: (
                self.inspect(
                    c.constant_effects[index].name or "A constant effect",
                    c.constant_effects[index].realm,
                    constant_forms.info(c, index),
                )
                if index is not None and index < len(c.constant_effects)
                else None
            )
        )
        total = constant_forms.total_line(c)
        return section(
            constant_forms.title(c),
            p,
            table_view(rows, p, chooser.choose)
            if rows.rows
            else TextBlock(constant_forms.EMPTY, p),
            *([TextBlock(total, p)] if total else []),
            buttons=verb_buttons(
                self._table()[CONSTANT_EFFECTS_SECTION], chooser, self.run, p
            ),
        )

    def _abilities(self) -> QWidget:
        p, c = self.p, self.character
        chooser = Chooser()
        ops = self._table()[section_verbs.ABILITIES_SECTION]

        rows = cs.abilities_chapter_table(c)
        self.ability_table = ability_view(
            rows,
            p,
            lambda index: self._show_ability(chooser, index),
            memory=f"{c.id}:Abilities",
            roll=self._roller(sheet_roll_forms.ABILITIES),
        )
        # Roll opens on the chosen Ability, as Cast on the chosen spell.
        placer = (
            self.placer.choosing(sheet_roll_forms.ABILITIES, lambda: chooser.index)
            if self.placer
            else None
        )
        return scrolling_page(
            p,
            section(
                f"Abilities ({len(rows)})",
                p,
                self.ability_table,
                buttons=[
                    *verb_buttons(ops, chooser, self.run, p),
                    *(placer.buttons("Abilities") if placer else []),
                ],
            ),
        )

    def _characteristic_roll(self) -> Callable[[str], None] | None:
        """Roll from the sheet on a chosen Characteristic card (its
        attribute name), where the page sets Roll out; else None."""
        roll = self._roller(sheet_roll_forms.CHARACTERISTICS)
        if roll is None:
            return None
        return lambda name: roll(ROLL_CHARACTERISTICS.index(name.title()))

    def _roller(self, section: str) -> Callable[[object], None] | None:
        """Roll from the sheet with a row of `section` chosen (an
        Ability's index, or a Characteristic's), where the page sets Roll
        out there; else None."""
        placer, spot = self.placer, ROLL_SPOTS[section]
        if placer is None or not placer.offers(spot, ROLL):
            return None

        def roll(row: object) -> None:
            assert isinstance(row, int)
            act = placer.acting(ROLL, section, row)
            if act is not None:
                act()

        return roll

    def _show_ability(self, chooser: Chooser, index: object) -> None:
        """The Ability at `index` in the inspector (the Abilities chapter's
        or a tradition's), Read in full under a long one's summary."""
        assert isinstance(index, int)
        p, c = self.p, self.character
        chooser.choose(index)
        ability = c.abilities[index]
        specialty = f"  ·  {ability.specialty}" if ability.specialty else ""
        self.inspect(
            ability.name,
            f"{ability.category} Ability{specialty}",
            st.ability_info_text(c.abilities, index, c.virtues_flaws),
            ability_mark(ability.name, ability.category, p),
            extra=read_in_full_button(
                c, section_verbs.ABILITIES_SECTION, index, p, self.run
            ),
        )

    def _heartbeast(self, tradition: TraditionDef) -> list[QWidget]:
        saga, c, p = self.saga, self.character, self.p
        if tradition.id != bj.CULT_TRADITION or not heartbeast_forms.shown(c):
            return []

        def edit() -> None:
            self.run(heartbeast_forms.heartbeast_form(saga, c))

        beast = heartbeast_forms.view(c)
        buttons: list[QWidget] = []
        below: list[QWidget] = []
        if beast is None:
            if seat.read_only():
                return []
            cards: list[QWidget] = [
                NewCard(
                    "Add heartbeast",
                    "familiar",
                    p,
                    edit,
                    "Stat it up: its shape's numbers are shown here.",
                )
            ]
        else:
            card = ClickableCard(p, pad=12)
            card_title(card, beast.species, beast.card_line, p, None)
            card.clicked = partial(self._show_heartbeast, beast)
            cards = [card]
            if beast.inner_line:
                inner = ClickableCard(p, pad=12)
                edit_inner: QWidget | None = None
                inner_form = heartbeast_forms.inner_form(saga, c)
                if inner_form is not None and not seat.read_only():
                    edit_inner = changing_button(
                        "Edit",
                        p,
                        partial(self.run, inner_form),
                    )
                    edit_inner.setAccessibleName("Edit inner heartbeast")
                card_title(
                    inner,
                    beast.inner_title,
                    beast.inner_line,
                    p,
                    None,
                    action=edit_inner,
                )
                inner.clicked = partial(
                    self._show_heartbeast, heartbeast_forms.inner_view(c) or beast
                )
                cards.append(inner)
            buttons = self._shape_buttons()
            buttons.append(changing_button("Edit", p, edit))
            if not seat.read_only():
                below = [card_grid(self._take_banners(), 2)]
        sections: list[QWidget] = [
            section("Heartbeast", p, card_grid(cards, 2), *below, buttons=buttons)
        ]
        if beast is not None and beast.inner_line:
            ops = self._table()[REFINEMENTS_SECTION]
            ref_rows = heartbeast_forms.refinements_table(c)
            ref_chooser = Chooser()

            def show_refinement(index: int | None) -> None:
                ref_chooser.choose(index)
                if index is not None:
                    title, subtitle, body = heartbeast_forms.refinement_info(c, index)
                    if title:
                        self.inspect(title, subtitle, body)

            sections.append(
                section(
                    f"Refinements ({len(ref_rows.rows)})",
                    p,
                    table_view(ref_rows, p, show_refinement)
                    if ref_rows.rows
                    else empty_line(ops, p),
                    buttons=verb_buttons(ops, ref_chooser, self.run, p),
                )
            )
        return sections

    def _take_banners(self) -> list[QWidget]:
        saga, c, p = self.saga, self.character, self.p
        outer = bj.in_shape(c) and not bj.in_inner(c)
        banners: list[QWidget] = [
            TakeShapeBanner(
                p,
                heartbeast_forms.LEAVE_OUTER if outer else heartbeast_forms.TAKE_OUTER,
                partial(
                    self.run,
                    heartbeast_forms.switch_shape(c, "" if outer else IN_HEARTBEAST),
                ),
            )
        ]
        if bj.in_inner(c):
            leave = heartbeast_forms.switch_shape(c, "")
            banners.append(
                TakeShapeBanner(
                    p, heartbeast_forms.LEAVE_INNER, partial(self.run, leave)
                )
            )
        elif bj.may_take_inner(c):
            banners.append(
                TakeShapeBanner(
                    p,
                    heartbeast_forms.TAKE_INNER,
                    lambda: self.run(heartbeast_forms.take_inner(saga, c)),
                )
            )
        return banners

    def _shape_buttons(self) -> list[QWidget]:
        saga, c, p = self.saga, self.character, self.p
        buttons: list[QWidget] = []
        if self._characteristic_roll() is not None:
            buttons.append(
                edit_button(
                    "Roll to change",
                    p,
                    lambda: self.run(heartbeast_forms.change_roll(saga, c)),
                    "d10",
                )
            )
        return buttons

    def _offers_band(self) -> bool:
        """Whether the sheet keeps the state band: the character has a
        Virtue's state, or a heartbeast's shape, to enter."""
        c = self.character
        return (
            state_forms.offers_state(c) or heartbeast_forms.shown(c) or bj.in_shape(c)
        )

    def _band(self) -> QWidget:
        """The state band, filled with the shape and each state held."""
        c, p = self.character, self.p
        fillings: list[Filling] = []
        buttons: list[QWidget] = []
        shape = heartbeast_forms.band_words(c)
        if shape is not None:
            fillings.append(Filling(*shape))
            buttons += self._return_buttons()
        for state in state_forms.held(c):
            fillings.append(Filling(state.title, state.note))
            buttons.append(
                changing_button(state.leave_label, p, partial(self.run, state.leave))
            )
        return StateBanner(p, fillings, buttons)

    def _return_buttons(self) -> list[QWidget]:
        magus, p = self.character, self.p
        back = heartbeast_forms.switch_shape(magus, "")
        buttons: list[QWidget] = []
        if (
            bj.in_inner(magus)
            and bj.has(magus, bj.EPITOME)
            and bj.epitome_chosen(magus)
            and not seat.read_only()
        ):
            mf_btn = changing_button(
                heartbeast_forms.MYTHIC_FEAT_TITLE,
                p,
                lambda: self.run(
                    heartbeast_forms.mythic_feat_command(self.saga, magus)
                ),
                "troupe",
            )
            mf_btn.setAccessibleName(heartbeast_forms.MYTHIC_FEAT_TITLE)
            buttons.append(mf_btn)
        buttons += [
            *self._shape_buttons(),
            changing_button("Return", p, partial(self.run, back), "familiar"),
        ]
        if bj.in_inner(magus):
            outer = heartbeast_forms.switch_shape(magus, IN_HEARTBEAST)
            buttons.append(
                changing_button(
                    "Return to Heartbeast Form",
                    p,
                    partial(self.run, outer),
                    "familiar",
                )
            )
        return buttons

    def _show_heartbeast(self, beast: heartbeast_forms.Heartbeast) -> None:
        p = self.p
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(fact_grid(beast.facts, p))
        column.addWidget(text(beast.shape, p["heading"], serif(HINT, italic=True)))
        column.addWidget(fact_grid(beast.characteristics, p, 4))
        for weapon in beast.weapons:
            column.addWidget(text(weapon.name, p["heading"], serif(HINT, italic=True)))
            column.addWidget(fact_grid(weapon.totals, p, 4))
        column.addWidget(fact_grid(beast.notes, p, 1))
        self.inspect(beast.species, beast.owner, "", extra=box)

    def _tradition(self, tradition: TraditionDef) -> QWidget:
        """A tradition's chapter: what the tradition is, and the
        character's Arts and Abilities of it, grouped by the part they
        play, with Add limited to the tradition's own."""
        p, c = self.p, self.character
        chooser = Chooser()
        verbs = self._table()
        ops = verbs[traditions.tradition_section(tradition.id)]
        rows = cs.tradition_table(c, tradition)
        table = ability_view(
            rows,
            p,
            lambda index: self._show_ability(chooser, index),
            category=lambda row: c.abilities[row.index].category,
            memory=f"{c.id}:{tradition.id}",
            roll=self._roller(sheet_roll_forms.ABILITIES),
        )
        effects = Chooser()
        effect_rows = tradition_text.effect_table(self.saga, c, tradition)
        bonds = Chooser()
        bond_rows = tradition_text.bond_table(c, tradition)
        casting: list[QWidget] = []
        for part in tradition_text.casting_parts(self.saga, c, tradition):
            casting.append(_subheading(part.title, p))
            if part.table:
                casting.append(TextBlock(part.table, p, mono=True))
            casting.append(TextBlock(part.notes, p))
        return scrolling_page(
            p,
            prose(tradition.description, p),
            *self._heartbeast(tradition),
            section(
                f"Arts and Abilities ({len(rows)})",
                p,
                table,
                buttons=verb_buttons(ops, chooser, self.run, p),
            ),
            section(
                f"Effects and Items ({len(effect_rows.rows)})",
                p,
                table_view(effect_rows, p, effects.choose)
                if effect_rows.rows
                else empty_line(
                    verbs[traditions.effects_section(tradition.id)],
                    p,
                    otherwise="None recorded.",
                ),
                buttons=verb_buttons(
                    verbs[traditions.effects_section(tradition.id)],
                    effects,
                    self.run,
                    p,
                ),
            ),
            section(
                f"Bound Beings ({len(bond_rows.rows)})",
                p,
                table_view(bond_rows, p, bonds.choose)
                if bond_rows.rows
                else TextBlock("[dim]None bound.[/]", p),
                TextBlock(tradition_text.bonds_text(tradition, c), p),
                buttons=verb_buttons(
                    verbs[traditions.bonds_section(tradition.id)],
                    bonds,
                    self.run,
                    p,
                ),
            ),
            section(
                "Casting",
                p,
                *(
                    casting
                    or [
                        TextBlock(
                            tradition_text.casting_text(self.saga, c, tradition), p
                        )
                    ]
                ),
            ),
            section(
                "Magical Defenses",
                p,
                TextBlock(tradition_text.defenses_text(c, tradition), p),
            ),
            section(
                "Seasons",
                p,
                TextBlock(tradition_text.seasons_text(self.saga, c, tradition), p),
            ),
            section(
                "Warping",
                p,
                TextBlock(tradition_text.warping_text(self.saga, c, tradition), p),
            ),
            *(
                [
                    section(
                        "Pools",
                        p,
                        TextBlock(tradition_text.pools_text(c, tradition), p),
                        buttons=verb_buttons(
                            verbs[traditions.pools_section(tradition.id)],
                            Chooser(),
                            self.run,
                            p,
                        ),
                    )
                ]
                if tradition.pools
                else []
            ),
        )

    def _virtues_flaws(self) -> QWidget:
        """The Virtues beside the Flaws, as cards, each side with its Add,
        Edit and Delete (Edit changes only what it names: its Ability, Art or
        Characteristic); under both, the page's own buttons (Gain or Lose in
        Play) on a strip across the page, then the powers."""
        p, c = self.p, self.character
        placed = self.placer.buttons("Virtues & Flaws") if self.placer else []
        strip = [section("During the Saga", p, buttons=placed)] if placed else []
        columns = []
        table = self._table()
        section_of_side = {
            side: section_id
            for section_id, side in section_verbs.VIRTUE_FLAW_SIDES[Character].items()
        }
        for side, tone in (("Virtue", "text-success"), ("Flaw", "text-error")):
            chooser = Chooser()
            ops = table[section_of_side[side]]
            points = cs.virtue_flaw_points(c, side, self.saga)
            cards = [
                self._vf_card(card, p[tone], section_of_side[side])
                for card in cs.virtue_flaw_cards(c, side, self.saga)
            ]
            choose_cards(cards, chooser, self.inspector.shown)
            column = QWidget()
            stack = QVBoxLayout(column)
            stack.setContentsMargins(0, 0, 0, 0)
            stack.setSpacing(S)
            stack.addWidget(
                section(
                    f"{side}s  ·  {plural(points, 'point')}",
                    p,
                    *(cards or [empty_line(ops, p)]),
                    buttons=verb_buttons(ops, chooser, self.run, p),
                )
            )
            stack.addStretch(1)
            columns.append(column)
        return scrolling_page(
            p, side_by_side(*columns, spacing=18), *strip, self._powers()
        )

    def _powers(self) -> QWidget:
        """The powers the character's Virtues grant, with their Initiative,
        Fatigue and Penetration, and what each Virtue has left."""
        p, c = self.p, self.character
        chooser = Chooser()
        rows = power_forms.table(c)
        chooser.listeners.append(
            lambda index: (
                self.inspect(
                    c.powers[index].name or "A power",
                    c.powers[index].virtue,
                    power_forms.info(c, index, self.saga),
                )
                if index is not None and index < len(c.powers)
                else None
            )
        )
        ops = self._table()[POWERS_SECTION]
        return section(
            power_forms.title(c),
            p,
            table_view(rows, p, chooser.choose) if rows.rows else empty_line(ops, p),
            TextBlock("\n".join(power_forms.budget_lines(c, self.saga)), p),
            buttons=verb_buttons(ops, chooser, self.run, p),
        )

    def _vf_card(
        self, card: cs.VirtueFlawCard, colour: str, section_id: str
    ) -> ClickableCard:
        c = self.character
        return vf_card(
            card,
            colour,
            self.p,
            lambda: self.inspect(
                card.name,
                f"{card.tier}  ·  {card.category}",
                st.vf_info_text(c.virtues_flaws, card.index),
                extra=read_in_full_button(c, section_id, card.index, self.p, self.run),
            ),
        )

    def _texts_read(self) -> list[QPushButton]:
        """Whose Lab Texts they read, beside the lines that say so."""
        if not menu_forms.lives_at(
            "lab_text_access", NodeKind.CHARACTER, "Hermetic Background"
        ):
            return []
        return [
            edit_button(
                "Texts Read",
                self.p,
                lambda: self.run(menu_steps.lab_text_access(self.saga, self.character)),
                "lab_text",
            )
        ]

    def _hermetic(self) -> QWidget:
        p, saga, c = self.p, self.saga, self.character
        spells = Chooser()
        moving = self.placer.buttons("Current Location") if self.placer else []
        others = self.placer.buttons("Magic Outside the Lab") if self.placer else []
        parts: list[QWidget] = [
            *(
                [
                    section(
                        "Current Location",
                        p,
                        TextBlock(whereabouts_forms.where_line(saga, c), p),
                        buttons=moving,
                    )
                ]
                if moving
                else []
            ),
            section(
                "Magical Arts",
                p,
                self._arts(),
                edits={"Edit": lambda: self.run(cf.arts_form(c))},
            ),
            chapter_title("Casting Scores", p),
            self._casting_grid(),
            *(
                [TextBlock(escape("\n".join(halved)), p)]
                if (halved := casting_text.halved_notes(self.casting_scores))
                else []
            ),
            *(
                [TextBlock("\n".join(virtues), p)]
                if (virtues := casting_text.casting_virtue_lines(c))
                else []
            ),
            *(
                [TextBlock(escape("\n".join(hybrid)), p)]
                if (hybrid := hybrid_magic.summary(c))
                else []
            ),
            *(
                [TextBlock("\n".join(casting_text.certamen_lines(c)), p)]
                if c.type == "magus"
                else []
            ),
            self._known_spells(spells),
            self._raw_vis(),
            *([section("Magic Outside the Lab", p, buttons=others)] if others else []),
        ]
        return scrolling_page(p, *parts)

    def _known_spells(self, spells: Chooser) -> QWidget:
        """Known Spells: Add, Edit and Delete beside the title, and the cast
        buttons on a row of their own, opening on the chosen spell."""
        p, c = self.p, self.character
        placer = (
            self.placer.choosing(
                section_verbs.KNOWN_SPELLS_SECTION,
                lambda: spells.row(len(c.spells_known)),
            )
            if self.placer
            else None
        )
        beside, own = placer.split("Known Spells") if placer else ([], [])
        return section(
            f"Known Spells ({len(c.spells_known)})",
            p,
            self._spells(spells),
            buttons=[
                *verb_buttons(
                    self._table()[section_verbs.KNOWN_SPELLS_SECTION],
                    spells,
                    self.run,
                    p,
                ),
                *beside,
            ],
            own_row=own,
        )

    def _research(self) -> QWidget:
        return research_chapter(
            self.saga,
            self.character,
            self.p,
            self.run,
            lambda title, subtitle, markup: self.inspect(title, subtitle, markup),
        )

    def _show_art(self, art: object) -> None:
        assert is_art(art)
        kind = "Technique" if is_technique(art) else "Form"
        self.inspect(
            art,
            f"{kind}  ·  {ART_ABBREVIATIONS[art]}",
            cs.art_info_text(self.character, art),
            artwork.art_symbol(art),
        )

    def _arts(self) -> QWidget:
        """The Arts as tables like the Abilities, the Techniques beside the
        Forms: each Art with its symbol, score and experience."""
        p, c = self.p, self.character
        views = []
        for title, arts in (("Technique", TECHNIQUES), ("Form", FORMS)):
            table = XpTable(
                [title, "Score", "Experience"],
                p,
                self._show_art,
                memory=f"{c.id}:{title}",
            )
            for row in cs.art_rows(c, arts):
                name = _item(row.art, font=serif(VALUE, italic=True))
                symbol = artwork.art_symbol(row.art)
                name.setIcon(
                    QIcon(pictures.pixmap(symbol, p["foreground"], ART_SYMBOL, 2.0))
                )
                name.setToolTip(f"{row.art} ({row.abbreviation})")
                table.add(
                    None,
                    row.art,
                    [name, _score_item(row.score)],
                    row.fraction,
                    _xp_words(row.xp, row.next_xp),
                )
            table.finish()
            views.append(table)
        self.technique_view, self.form_view = views
        return side_by_side(*views, spacing=14)

    def _casting_grid(self) -> QWidget:
        """Every Casting Score as a heat map, Forms across and Techniques
        down; choosing a cell shows its terms. Keeps the scores for the
        note under the grid."""
        scores = self.casting_scores = cs.casting_grid(self.saga, self.character)

        def show(technique: Technique, form: ArtForm) -> None:
            self.inspect(
                f"{technique} {form}",
                f"{ART_ABBREVIATIONS[technique]}{ART_ABBREVIATIONS[form]}"
                " Casting Score",
                cs.casting_cell_text(
                    scores[technique, form],
                    cs.spontaneous_score(self.saga, self.character, technique, form),
                    self.character,
                ),
                artwork.art_symbol(form),
            )

        self.casting_view = arts_heat_grid(
            {pair: int(score.total) for pair, score in scores.items()},
            self.p,
            show,
            {pair: casting_text.halved_mark(score) for pair, score in scores.items()},
        )
        return self.casting_view

    def _known_spell_shower(self) -> Callable[[QModelIndex, QModelIndex], None]:
        """What Known Spells does as its current row changes: the spell in
        the inspector, or, when the filters hid every spell, nothing."""
        saga, c = self.saga, self.character
        #: The title and line the inspector was last given for a spell here.
        last_shown: tuple[str, str] | None = None

        def show(current: QModelIndex, _previous: QModelIndex) -> None:
            nonlocal last_shown
            index = current.siblingAtColumn(0).data(Qt.ItemDataRole.UserRole)
            if index is None:
                # The spell shown was hidden by the filters with every
                # other: cleared, unless something else is shown since.
                inspector = self.codex.inspector
                if last_shown is not None and inspector.showing(*last_shown):
                    inspector.clear()
                return
            known = c.spells_known[index]
            spell = catalog.find_spell(saga, known.spell_id)
            subtitle = (
                f"{spl.shorthand(spell)}  ·  {spell.range}/{spell.duration}/{spell.target}"
                if spell
                else ""
            )
            symbol = artwork.art_symbol(spell.form) if spell else None
            title = spell.name if spell else known.spell_id
            self.inspect(
                title, subtitle, cs.known_spell_info_text(saga, c, index), symbol
            )
            last_shown = (title, subtitle)

        return show

    def _row_casts(
        self,
        view: QTableView,
        proxy: QSortFilterProxyModel,
        rows: Sequence[cs.SpellRow],
    ) -> None:
        """A Cast button in each Known Spells row's last cell, casting that
        row's spell (row_cast): set again for rows the filters bring back,
        since a filtered-out row's button goes with it."""
        saga, c, p = self.saga, self.character, self.p
        named = {row.index: row.name for row in rows}

        def cast(index: int) -> Callable[[], None]:
            spell_id = c.spells_known[index].spell_id
            return lambda: self.run(row_cast.row_cast(saga, c, spell_id))

        def place(*_args: object) -> None:
            last = proxy.columnCount() - 1
            for r in range(proxy.rowCount()):
                cell = proxy.index(r, last)
                if view.indexWidget(cell) is not None:
                    continue
                index = proxy.index(r, 0).data(Qt.ItemDataRole.UserRole)
                button = edit_button("Cast", p, cast(index), "magic")
                button.setAccessibleName(f"Cast {named[index]}")
                button.setToolTip(f"Cast {named[index]}")
                button.setAutoDefault(True)  # Enter presses it, as Space does
                view.setIndexWidget(cell, button)

        place()
        proxy.layoutChanged.connect(place)
        proxy.rowsInserted.connect(place)
        proxy.modelReset.connect(place)

    def _spells(self, chooser: Chooser | None = None) -> QWidget:
        """Known Spells as a table that sorts by any column, under the
        filter bar of the spells catalog's filters (page_lists), which come
        back as last chosen; choosing a row chooses it for `chooser`."""
        p, saga, c = self.p, self.saga, self.character
        rows = cs.spell_table(saga, c)
        model = _spell_model(rows, p)
        casts = model.columnCount() - 1
        proxy = _ShownRows(unsorted=casts)
        proxy.setSourceModel(model)
        view = QTableView()
        view.setModel(proxy)
        view.setSortingEnabled(True)
        view.sortByColumn(2, Qt.SortOrder.DescendingOrder)
        view.setIconSize(QSize(18, 18))
        view.verticalHeader().hide()
        view.verticalHeader().setDefaultSectionSize(ROW)
        view.setShowGrid(False)
        view.setAlternatingRowColors(True)
        view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = view.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)

        def keep_sort(section: int, _order: Qt.SortOrder) -> None:
            # The Casts' header isn't sorted by (_ShownRows): its arrow
            # goes back to the column the rows are sorted by.
            if section == casts:
                header.setSortIndicator(proxy.sortColumn(), proxy.sortOrder())

        header.sortIndicatorChanged.connect(keep_sort)
        _table_style(view, p)
        _fit_height(view, max(len(rows), 1))
        view.selectionModel().currentRowChanged.connect(self._known_spell_shower())
        if chooser is not None:
            choose_rows(view, chooser, lambda row: rows[row].index)
        if row_cast.casts_from_rows(saga, c):
            self._row_casts(view, proxy, rows)
        else:
            view.setColumnHidden(casts, True)

        entries = pls.known_spell_entries(saga, c)
        #: What the table says when the search and filters hide every spell
        #: (shown or hidden, and worded, by the bar as it starts).
        empty = text("", p["dim"], serif(HINT, italic=True))

        def show_only(shown: list[Choice], said: str) -> None:
            proxy.show_only({entry.value for entry in shown})
            empty.setText(said)
            empty.setVisible(bool(entries) and not shown)

        bar = page_list_bar(pls.CHARACTER_SPELLS, lambda: entries, p, show_only)
        _offer_spell_rows(view, proxy, c, bar)
        self.spell_view, self.spell_bar, self.spell_empty = view, bar, empty
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(bar)
        column.addWidget(empty)
        column.addWidget(view)
        return box

    def _inventory(self) -> QWidget:
        p, saga, c = self.p, self.saga, self.character
        parts: list[QWidget] = [self._raw_vis()]
        natural = cs.natural_weapons_table(c, self.saga)
        if natural is not None:
            parts.append(
                section(
                    f"Natural Weapons · {bj.form_name(c)} shape",
                    p,
                    table_view(natural, p, lambda _row: None),
                )
            )
        gear = Chooser()

        def show_item(index: int) -> None:
            gear.choose(index)
            self.inspect(
                c.inventory[index].name, "", cs.inventory_item_text(c, index, self.saga)
            )

        tables: list[QWidget] = []
        for title, table in cs.inventory_tables(c):
            tables.append(text(title, p["label"], serif(VALUE, italic=True)))
            tables.append(table_view(table, p, show_item))
        parts.append(
            section(
                cs.gear_title(c),
                p,
                *(
                    tables
                    or [
                        empty_line(
                            self._table()[section_verbs.INVENTORY_SECTION],
                            p,
                            otherwise="None recorded.",
                        )
                    ]
                ),
                buttons=[
                    *verb_buttons(
                        self._table()[section_verbs.INVENTORY_SECTION],
                        gear,
                        self.run,
                        p,
                        more=[give_verb(saga, giving.GEAR, c, lambda: c.inventory)],
                    ),
                    *(self.placer.buttons("Personal Gear") if self.placer else []),
                ],
            )
        )
        parts.append(
            device_section(
                saga,
                "character",
                c.id,
                self._table()["section-char-devices"],
                p,
                self.run,
                self.inspect,
            )
        )
        books = library.books_owned_by(saga, "character", c.id)
        chosen_book = Chooser()

        def show_book(index: int) -> None:
            chosen_book.choose(index)
            self.inspect(books[index].name, "", bk.detail_text(saga, books[index]))

        book_table = bk.book_table(saga, books)
        book_view = offer_rows(
            table_view(book_table, p, show_book),
            saga_index.BOOKS,
            lambda book_id: choose_key(
                book_view,
                book_table,
                next((n for n, b in enumerate(books) if b.id == book_id), None),
            ),
        )
        parts.append(
            section(
                f"Books ({len(books)})",
                p,
                book_view if books else TextBlock("[dim]None recorded.[/]", p),
                buttons=verb_buttons(
                    SectionOps(rows=lambda: [b.name for b in books]),
                    chosen_book,
                    self.run,
                    p,
                    more=[give_verb(saga, giving.BOOK, c, lambda: books)],
                ),
            )
        )
        return scrolling_page(p, *parts)

    def _agents(self) -> QWidget:
        """The people he controls through personal bonds: the limit and
        the Agency experience, the ledger, Add, Edit and Delete, and
        Impress, Spend Agency Experience, Set a Task and Resolve the Task
        on the chosen agent, who shows in full in the inspector."""
        saga, p, c = self.saga, self.p, self.character
        chooser = Chooser()

        def show(index: int) -> None:
            chooser.choose(index)
            name, subtitle = agent_forms.inspector_title(c, index)
            self.inspect(name, subtitle, agent_forms.info(c, index))

        def offered(test: Callable[[Agent], bool]) -> Callable[[int], bool]:
            return lambda row: row < len(c.agents) and test(c.agents[row])

        more: list[RowVerb] = [
            (
                "Impress",
                "character",
                lambda row: agent_forms.impress(saga, c, row),
                offered(agent_rules.can_impress),
            ),
            (
                "Spend Agency Experience",
                "season",
                lambda row: agent_forms.spend(c, row),
                offered(lambda found: agent_rules.can_spend(c, found)),
            ),
            (
                "Set a Task",
                "faction",
                lambda row: agent_forms.set_task(saga, c, row),
                offered(agent_rules.may_be_asked),
            ),
            (
                "Resolve the Task",
                "in_play",
                lambda row: agent_forms.resolve(saga, c, row),
                offered(agent_rules.recruited),
            ),
        ]
        return scrolling_page(
            p,
            section(
                agent_forms.title(c),
                p,
                TextBlock(agent_forms.header(c, saga=saga), p),
                table_view(agent_forms.table(c), p, show)
                if c.agents
                else empty_line(self._table()[AGENTS_SECTION], p),
                TextBlock(f"[dim]{escape(agent_forms.NOT_AGENTS)}[/]", p),
                buttons=verb_buttons(
                    self._table()[AGENTS_SECTION], chooser, self.run, p, more=more
                ),
            ),
        )

    def _raw_vis(self) -> QWidget:
        """The character's raw vis, by Art, with Add, Edit and Delete, and
        Give while there is someone to give it to."""
        c, p = self.character, self.p
        chooser = Chooser()
        # The Hermetic and Inventory chapters' lists share one set of verbs.
        ops = self._table()[section_verbs.RAW_VIS_SECTIONS[0]]
        return section(
            "Raw Vis",
            p,
            table_view(cs.raw_vis_table(c.raw_vis), p, chooser.choose)
            if c.raw_vis
            else empty_line(ops, p, otherwise="None recorded."),
            buttons=verb_buttons(
                ops,
                chooser,
                self.run,
                p,
                more=[give_verb(self.saga, giving.VIS, c, lambda: vis.held(c))],
            ),
        )

    def _planning(self) -> QWidget:
        """This Season: the plan and what it will give, with Plan, Edit
        and Clear (a grog's Yearly Update instead), then A Season's Work
        and the Seasons Ahead."""
        saga, p, c = self.saga, self.p, self.character
        table = self._table()
        buttons = verb_buttons(
            table[section_verbs.SEASON_SECTION],
            Chooser(),
            self.run,
            p,
            nouns=season_forms.season_nouns(c),
            part=seat.PLANS_PART,
        )
        # Plan Copying and Clear Copying.
        buttons += self.placer.buttons("This Season") if self.placer else []
        this_season = section(
            f"This Season ({saga.current_season} {saga.current_year})",
            p,
            TextBlock(seasons.plan_text(saga, c, "Click Plan to plan the season."), p),
            buttons=buttons,
            emblem=Medallion(
                saga, saga.current_season, saga.current_year, p, radius=20, now=True
            ),
            part=seat.PLANS_PART,
        )
        work = self._season_work()
        if not season_rules.is_planned(c):
            return scrolling_page(p, this_season, *work)
        chooser = Chooser()
        info = TextBlock(seasons.ahead_info(saga, c, None, "Click Edit"), p)

        def show(index: int) -> None:
            chooser.choose(index)
            info.setText(to_html(seasons.ahead_info(saga, c, index, "Click Edit"), p))

        ahead = section(
            seasons.ahead_title(saga),
            p,
            table_view(seasons.ahead_table(saga, c), p, show),
            info,
            buttons=verb_buttons(
                table[CHAR_AHEAD_SECTION],
                chooser,
                self.run,
                p,
                nouns=season_forms.PLAN_NOUNS,
            ),
        )
        return scrolling_page(p, this_season, *work, ahead)

    def _season_work(self) -> list[QWidget]:
        """A Season's Work: the supplements' season-long actions, each
        button beside a line on what it does (none: no section)."""
        placed = self.placer.placed_buttons(deeds.SEASON_WORK) if self.placer else []
        rows = [(button, deeds.SEASON_NOTES[item.action]) for item, button in placed]
        return (
            [section(deeds.SEASON_WORK, self.p, action_rows(rows, self.p))]
            if rows
            else []
        )

    def _deeds(self) -> QWidget:
        """The actions the supplements bring for play, a section for each
        interest (deeds.INTERESTS), each button beside a line on what it
        does; while he is In Creation, only a line saying they wait."""
        p, c = self.p, self.character
        if c.in_creation:
            return scrolling_page(
                p,
                TextBlock(
                    f"[dim]{c.name}'s deeds open once the character is In Play.[/]",
                    p,
                ),
            )
        sections = []
        for interest in deeds.INTERESTS:
            placed = self.placer.placed_buttons(interest) if self.placer else []
            rows = [(button, deeds.NOTES[item.action]) for item, button in placed]
            if rows:
                sections.append(section(interest, p, action_rows(rows, p)))
        if not sections:
            return scrolling_page(
                p,
                TextBlock(
                    "[dim]Nothing here yet: deeds from the saga's books show here when "
                    "they fit this character.[/]",
                    p,
                ),
            )
        return scrolling_page(p, *sections)

    def _diary(self) -> QWidget:
        """The character's seasons as a calendar, a row per year, over the
        Diary's entries."""
        saga, c, p, diary = self.saga, self.character, self.p, self.character.diary
        self.calendar = Calendar(
            ov.calendar(saga, c),
            p,
            lambda who, when, season: self.inspect(who, when, season_text(season)),
            who=c.name,
            saga=saga,
        )
        # The row clicked among those listed.
        entries = Chooser()
        # The entries the bar lets through, by their place in the Diary.
        shown: list[int] = []

        def show_entry(row: int) -> None:
            entries.choose(row)
            self.inspect("Diary", "", labs.diary_info_text(diary, shown[row]))

        def draw(listed_now: list[int]) -> QWidget:
            if entries.index is not None and shown[entries.index] not in listed_now:
                # The entry inspected is filtered out: let go of it.
                self.inspect("Diary", "", labs.diary_info_text(diary, None))
            shown[:] = listed_now
            entries.choose(None)
            return table_view(
                labs.diary_table([diary[index] for index in shown]), p, show_entry
            )

        bar, box = diary_list(
            pls.CHARACTER_DIARY,
            pls.diary_entries(diary),
            p,
            draw,
            lambda: empty_line(
                self._table()[section_verbs.DIARY_SECTION],
                p,
                otherwise="None recorded.",
            ),
        )
        self.diary_bar = bar

        # A player's Handouts, from any character they play (VTT preview).
        handouts = (
            [
                section(
                    "Handouts",
                    p,
                    TextBlock(
                        "[dim]Yours, those Shared with you, and what has been "
                        "Shown to you.[/]",
                        p,
                    ),
                    buttons=[
                        set_anchor(
                            edit_button(
                                "Open Handouts",
                                p,
                                lambda: self.run(player_handouts.mine(saga, c)),
                            ),
                            player_handouts.MINE,
                        )
                    ],
                )
            ]
            if player_handouts.offered_on(saga, c)
            else []
        )
        return scrolling_page(
            p,
            *handouts,
            section("Seasons", p, legend(p), self.calendar),
            section(
                f"Diary ({len(diary)})",
                p,
                bar,
                box,
                buttons=verb_buttons(
                    listed_ops(
                        self._table()[section_verbs.DIARY_SECTION], lambda: shown
                    ),
                    entries,
                    self.run,
                    p,
                ),
            ),
        )

    def _criamon(self) -> QWidget:
        return _criamon_chapter(
            self.saga, self.character, self.p, self.run, self.inspect
        )

    def _religion(self) -> QWidget:
        """His Faith (Edit Religion, and the actions his faith offers him),
        then, for a Christian with The Church in play, the Church's
        sections: Holy Orders (Edit Holy Orders, Perform an Exorcism) and
        the Ordinations for one who may hold orders, the Petitions and the
        Canon Court for all, as ledger entries, each with Add, Edit and
        Delete; the chosen one shows in the inspector."""
        saga, p, c = self.saga, self.p, self.character
        faith = section(
            "Faith",
            p,
            fact_grid(
                [Fact(k, plain(v)) for k, v in religion_forms.faith_facts(c)], p, 3
            ),
            prose(religion_forms.faith_note(c), p, initial=False),
            edits={
                "Edit Religion": lambda: self.run(religion_forms.religion_form(saga, c))
            },
            buttons=self._placed("Faith"),
        )
        parts: list[QWidget] = [faith]
        if not religion_forms.church_shown(saga, c):
            return scrolling_page(p, *parts)
        ops = self._table()
        career = c.church
        lists = [
            (
                church_forms.petitions_title(career),
                PETITIONS_SECTION,
                church_forms.petition_entries(c),
                "[dim]None yet: Add petitions the Church.[/]",
            ),
            (
                church_forms.canon_title(career),
                CANON_SECTION,
                church_forms.case_entries(c),
                "[dim]None yet: Add records a case.[/]",
            ),
        ]
        if religion_forms.orders_shown(saga, c):
            words = TextBlock(church_forms.orders_desk_text(saga, c), p)
            words.setFont(serif(VALUE))
            parts.append(
                section(
                    "Holy Orders",
                    p,
                    fact_grid(
                        [Fact(k, plain(v)) for k, v in church_forms.orders_facts(c)],
                        p,
                        3,
                    ),
                    *([prose(career.notes.strip(), p)] if career.notes.strip() else []),
                    words,
                    edits={
                        "Edit Holy Orders": lambda: self.run(
                            church_forms.holy_orders_form(saga, c)
                        ),
                        # Any clergyman's, not a layman's or a monk's.
                        **(
                            {
                                "Perform an Exorcism": lambda: self.run(
                                    church_forms.exorcism_form(saga, c)
                                )
                            }
                            if faiths.may_exorcise(c)
                            else {}
                        ),
                    },
                )
            )
            lists.insert(
                0,
                (
                    church_forms.ordinations_title(career),
                    ORDINATIONS_SECTION,
                    church_forms.ordination_entries(c),
                    church_forms.ordination_rows(c)[0][1],
                ),
            )
        for title, section_id, entries, empty in lists:
            chooser = Chooser()
            parts.append(
                section(
                    title,
                    p,
                    church_ledger(entries, p, chooser, self.inspect, empty)
                    if entries
                    else empty_line(ops[section_id], p, otherwise=plain(empty)),
                    buttons=verb_buttons(ops[section_id], chooser, self.run, p),
                )
            )
        return scrolling_page(p, *parts)


def _criamon_chapter(
    saga: Saga,
    c: Character,
    p: Palette,
    run: Callable[[Command], None],
    inspect: Callable[[str, str, str], None],
) -> QWidget:
    """The path (Change Path, Follow an Avenue), its five stations as
    ledger entries, and the stigmata with Add, Edit and Delete; the
    chosen one shows in the inspector."""
    ops = section_verbs.ops_of(saga, c)
    words = TextBlock(criamon_forms.path_desk_text(saga, c), p)
    words.setFont(serif(VALUE))
    notes = c.enigma.notes.strip()
    path = section(
        criamon_forms.path_title(c),
        p,
        fact_grid(
            [Fact(k, plain(v)) for k, v in criamon_forms.path_facts(saga, c)], p, 3
        ),
        *([prose(notes, p)] if notes else []),
        words,
        edits={
            "Change Path": lambda: run(criamon_forms.path_form(saga, c)),
            "Follow an Avenue": lambda: run(criamon_forms.avenue_form(saga, c)),
        },
    )
    stations = section(
        criamon_forms.stations_title(c),
        p,
        church_ledger(
            criamon_forms.station_entries(c),
            p,
            Chooser(),
            inspect,
            criamon_forms.stations_empty(c),
        ),
    )
    chooser = Chooser()
    stigmata = section(
        criamon_forms.stigmata_title(c),
        p,
        church_ledger(
            criamon_forms.stigma_entries(c),
            p,
            chooser,
            inspect,
            criamon_forms.STIGMATA_EMPTY,
        )
        if c.enigma.stigmata
        else empty_line(ops[STIGMATA_SECTION], p),
        buttons=verb_buttons(ops[STIGMATA_SECTION], chooser, run, p),
    )
    return scrolling_page(p, path, stations, stigmata)


def _left_out(saga: Saga, character: Character) -> set[str]:
    """The chapters the character's sheet doesn't have: Hermetic Magic but
    for a magus, the Statblock but for a Line or Sketch character, and
    what only play needs (Inventory, Agents, Deeds, Planning, Research) for those. A Line character
    has no scores either."""
    left = set()
    if character.type != "magus":
        left |= {"Hermetic Magic", "Research"}
    if cs.has_statblock(character):
        left |= {"Inventory", "Agents", "Deeds", "Planning", "Research"}
    else:
        left.add("Statblock")
    if character.detail == LINE:
        left |= {"Abilities", "Virtues & Flaws", "Hermetic Magic", "Research"}
    if cs.has_statblock(character) or not religion_forms.shows(saga, character):
        left.add("Religion")
    if cs.has_statblock(character) or not criamon_rules.has_enigma_tab(character):
        left.add("The Enigma")
    return left | deeds.chapters_off(character)


def ability_view(
    rows: Sequence[cs.AbilityRow],
    p: Palette,
    show: Callable[[object], None],
    *,
    category: Callable[[cs.AbilityRow], str] | None = None,
    memory: str = "",
    roll: Callable[[object], None] | None = None,
) -> XpTable:
    """Abilities as a table grouped by category, each with its mark,
    specialty, score and experience; choosing one calls `show` with its
    index. `category` gives the Ability category a row's mark falls back
    to, when rows are grouped under other headings (a tradition's Arts).
    With a `roll`, the chosen row has a d10 beside its score, rolling
    its index."""
    table = XpTable(
        ["Ability", "Specialty", "Score", "Experience"],
        p,
        show,
        row=ABILITY_ROW,
        icon=ABILITY_MARK,
        memory=memory,
    )
    groups: dict[str, QStandardItem] = {}
    for row in rows:
        if row.category not in groups:
            groups[row.category] = table.group(row.category)
        specialty = _item(row.specialty, font=serif(HINT, italic=True))
        specialty.setForeground(QBrush(QColor(p["label"])))
        name = _item(row.name)
        kind = category(row) if category is not None else row.category
        name.setIcon(ability_icon(row.name, kind, p))
        table.add(
            groups[row.category],
            row.index,
            [name, specialty, _score_item(row.score)],
            row.fraction,
            _xp_words(row.xp, row.next_xp),
        )
    table.finish()
    if roll is not None:
        table.die_on_chosen(roll, ABILITY_SCORE)
    return table


class Portrait(Frame):
    """The character's portrait in the header's gilt frame: the House
    symbol (or a figure, for one with no House) while they have none, or
    while the one chosen can't be drawn, which is marked ✘ and said why
    (`problem`, plain text, for the idle Inspector; none at a seat until
    the host says it hasn't the picture, `lacks`). Clicking it chooses
    one, or asks to change the one chosen."""

    def __init__(
        self,
        saga: Saga,
        character: Character,
        p: Palette,
        run: Callable[[Command], None],
        read: PictureSource,
        keep: picture_files.PictureKeeper = picture_files.keep_local,
        lacks: Callable[[str, str], bool] | None = None,
    ) -> None:
        loaded = pictures.load_portrait(character, read, lacks)
        super().__init__(
            p,
            pictures.pixmap(
                artwork.person_mark(character), p["heading"], Frame.SYMBOL, 2.0
            ),
            QPixmap.fromImage(loaded) if isinstance(loaded, QImage) else None,
        )
        self.problem = ""
        if isinstance(loaded, pictures.PictureProblem):
            self.broken = True
            self.problem = portraits.cant_draw(
                loaded.message(), seat.may_change(saga, character)
            )
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked = lambda: run(
            portraits.portrait(saga, character, keep, pictures.why_not_drawn)
        )
        self.setToolTip(
            "Change the portrait"
            if self.has_picture() or self.broken
            else "Choose a portrait"
        )

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.clicked()
        super().mousePressEvent(event)


def ability_icon(name: str, category: str, p: Palette) -> QIcon:
    """An Ability's mark as its row shows it, untinted when chosen."""
    mark = marks.pixmap(name, category, p["foreground"], ABILITY_MARK)
    icon = QIcon(mark)
    icon.addPixmap(mark, QIcon.Mode.Selected)
    return icon


def ability_mark(name: str, category: str, p: Palette) -> QPixmap:
    """An Ability's mark as the panel beside the chapter shows it."""
    return marks.pixmap(name, category, p["heading"], ABILITY_MARK_LARGE)


def read_in_full_button(
    record: object,
    section: str,
    index: int,
    p: Palette,
    run: Callable[[Command], None],
) -> QPushButton | None:
    """Read in full, under a long entry's summary in the inspector: the
    row at `index` of `section` (a Virtue or Flaw, an Ability, a Boon or
    Hook), by the More registry's read_in_full rule; None for an entry
    short enough to show whole."""
    if not read_forms.offered(record, section, index):
        return None
    return edit_button(
        entry_reading.READ_TITLE,
        p,
        lambda: run(read_forms.read_in_full(record, section, index)),
        "lab_text",
    )


def vf_card(
    card: cs.VirtueFlawCard, colour: str, p: Palette, on_click: Callable[[], None]
) -> ClickableCard:
    """A Virtue or Flaw as a card edged in `colour`: its name, tier, summary,
    what's wrong with it (✘) and category."""
    frame = ClickableCard(p, edge=colour, pad=10)
    top = QHBoxLayout()
    top.addWidget(text(card.name, p["foreground"], serif(HEADING, bold=True)))
    top.addStretch(1)
    top.addWidget(tier_badge(card.tier, colour, p), 0, Qt.AlignmentFlag.AlignTop)
    frame.column.addLayout(top)
    if card.summary:
        frame.column.addWidget(text(card.summary, p["label"], wrap=True))
    if card.problem:
        problem = text(card.problem, p["text-error"], wrap=True)
        problem.setTextFormat(Qt.TextFormat.PlainText)
        frame.column.addWidget(problem)
    frame.column.addWidget(text(card.category, p["dim"], serif(LABEL, caps=True)))
    frame.clicked = on_click
    return frame


def _subheading(words: str, p: Palette) -> QLabel:
    label = text(words, p["heading"], serif(LABEL, italic=True))
    label.setContentsMargins(0, S, 0, 0)
    return label


def _sigil(sigil: str, p: Palette) -> QWidget:
    """The Wizard's Sigil, set apart as a quotation."""
    label = text(
        f"Wizard's Sigil: \u201c{sigil}\u201d",
        p["foreground"],
        serif(VALUE, italic=True),
        wrap=True,
    )
    label.setStyleSheet(
        own_sheet(
            f"color:{p['foreground']}; background:transparent;"
            f" border-left:3px solid {p['accent']}; padding-left:10px"
        )
    )
    return label


def _spell_model(rows: Sequence[cs.SpellRow], p: Palette) -> QStandardItemModel:
    """The known spells as a model a table view shows, one row each."""
    columns = [
        "Spell",
        "Arts",
        "Level",
        "Range",
        "Duration",
        "Target",
        "Mastery",
        # Each row's Cast (CharacterSheet._row_casts); empty for a seat
        # that may not act for the magus.
        "",
    ]
    model = QStandardItemModel(0, len(columns))
    model.setHorizontalHeaderLabels(columns)
    for row in rows:
        name = _item(row.name, font=serif(LABEL))
        name.setData(row.index, Qt.ItemDataRole.UserRole)
        if row.form:
            name.setIcon(
                QIcon(
                    pictures.pixmap(
                        artwork.art_symbol(row.form), p["foreground"], 18, 2.0
                    )
                )
            )
        level = _item()
        level.setData(
            row.level if row.level is not None else -1, Qt.ItemDataRole.DisplayRole
        )
        if row.level is None:
            # A General spell known at no level: set from Edit.
            level.setText(row.level_text)
            level.setForeground(QBrush(QColor(p["dim"])))
            if row.level_text:
                level.setToolTip("A General spell known at no level: Edit sets it")
        mastery = _item("★" * row.mastery if row.mastery else "")
        mastery.setForeground(QBrush(QColor(p["mark"])))
        mastery.setToolTip(f"Mastery {row.mastery}")
        duration = row.duration + (", Ritual" if row.ritual else "")
        model.appendRow(
            [
                name,
                _item(row.arts),
                level,
                _item(row.range),
                _item(duration),
                _item(row.target),
                mastery,
                _item(),
            ]
        )
    return model


# -- the world pieces every record shares: a section of rows with the
# core's Add, Edit and Delete, and a record's Attitude, Favours and Links --


def table_section(
    title: str,
    table: Table,
    ops: SectionOps,
    p: Palette,
    run: Run,
    *,
    empty: str = "None yet.",
    on_choose: Callable[[int], None] | None = None,
    more: Sequence[RowVerb] = (),
    nouns: tuple[str, str, str] = ("Add", "Edit", "Delete"),
    opens: Callable[[int], object | None] | None = None,
) -> QWidget:
    """`table` under `title`, with the core's Add, Edit and Delete (named
    `nouns`, and `more`) acting on the row chosen. Given `opens` (the
    record a row names, None for none), Open follows Delete and a
    double-click on a row opens it too. Empty, it says what adds the first
    (editing.empty_line; `empty` for a section with no words in the
    table)."""
    chooser = Chooser()

    def choose(row: int) -> None:
        chooser.choose(row)
        if on_choose is not None:
            on_choose(row)

    more, on_open = opening(run, opens, more)
    body = (
        table_view(table, p, choose, on_open)
        if table.rows
        else empty_line(ops, p, otherwise=empty)
    )
    return section(
        title,
        p,
        body,
        buttons=verb_buttons(ops, chooser, run, p, nouns=nouns, more=more),
    )


def favours_section(record: Any, ops: SectionOps, p: Palette, run: Run) -> QWidget:
    """A world record's Favours owed, as a table with `ops`' verbs."""
    return table_section(
        f"Favours ({len(record.favours)})",
        world_forms.favour_table(record),
        ops,
        p,
        run,
    )


def relations(
    saga: Saga,
    record: Any,
    p: Palette,
    run: Run,
    *,
    attitude: bool = True,
    links: bool = True,
) -> list[QWidget]:
    """A world record's Attitude toward each player covenant, the favours
    owed and its links (left off when the page draws its own)."""
    ops = section_verbs.ops_of(saga, record)
    parts: list[QWidget] = []
    if attitude:
        parts.append(
            table_section(
                "Attitude",
                world_forms.attitude_table(saga, record),
                ops[world_forms.ATTITUDE_SECTION],
                p,
                run,
            )
        )
    parts.append(favours_section(record, ops[world_forms.FAVOURS_SECTION], p, run))
    if not links:
        return parts
    parts += [
        table_section(
            f"{world_forms.links_title(record)} ({len(record.links)})",
            world_forms.link_table(saga, record),
            ops[world_forms.LINKS_SECTION],
            p,
            run,
            opens=lambda row: go_to_forms.link_record(saga, record, row),
        ),
    ]
    return parts
