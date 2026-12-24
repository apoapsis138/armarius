"""The desktop laboratory page, in the Codex layout: a header with the
name, whose sanctum it is and its aura as a seal; the eight
Characteristics as a compass rose beside their cards; then chapters for the
Lab Totals, Virtues & Flaws, Specializations and Features, the stores and
the seasons, with the inspector beside them.

What it says comes from the shared core (sheets/laboratory.py and the
modules it reads). Its Edit buttons and each list's Add, Edit and
Delete run the core's forms (forms/laboratory.py, forms/vis.py); Edit and
Delete act on the card or row last clicked.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFontMetricsF, QIcon, QResizeEvent
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import (
    artwork,
    deeds,
    giving,
    lab_planning,
    page_summary,
    picture_files,
    research_text,
    saga_index,
    seasons,
    section_verbs,
    vis,
)
from .. import books as bk
from .. import lab_texts as lt
from .. import laboratories as labs
from .. import page_lists as pls
from .. import saga_overview as ov
from ..actions import NodeKind
from ..arts import ART_ABBREVIATIONS, Form, Technique
from ..commands import Choice, SectionOps
from ..forms import lab_plan as lab_plan_forms
from ..forms import laboratory as lf
from ..forms import library as library_forms
from ..forms import menu as menu_forms
from ..forms import menu_steps
from ..markup import escape, markdown_text, plural
from ..models import Book, Laboratory, Saga
from ..rules import magical_focus
from ..sections import LAB_ITEMS_SECTION, LAB_TRAITS_SECTION
from ..sheets import laboratory as ls
from . import pictures
from .bookmark import with_bookmark
from .cards import ClickableCard, edit_button
from .character_sheet import (
    TextBlock,
    columns_text,
    connections_section,
    device_section,
    section,
    side_by_side,
    trait_section,
)
from .diary_list import diary_list
from .editing import (
    Chooser,
    Run,
    choose_cards,
    empty_line,
    give_verb,
    listed_ops,
    verb_buttons,
)
from .figures import CompassRose, aura_seal, bar_list, fact_grid, trait_list
from .filter_bar import page_list_bar
from .fold import QWIDGETSIZE_MAX
from .manage import RecordControls
from .markup_html import plain
from .menus import Placer
from .pages import HeaderSymbol, RecordHeader, action_rows, card_grid, record_header
from .research import research_chapter
from .style.pieces import (
    Card,
    chapter_title,
    own_sheet,
    scrolling_page,
    serif,
    text,
    tier_badge,
)
from .style.pieces import heading as heading_font
from .style.tokens import HEADING, HINT, LABEL, PAGE_TITLE, VALUE, L, M, S
from .themes import Palette
from .timeline import Calendar, legend, season_text
from .widgets.buttons import changing_button
from .widgets.codex import Codex
from .widgets.inspector import Symbol
from .widgets.layouts import clear_layout
from .widgets.rail import offer_rows
from .widgets.tables import arts_heat_grid, table_view

#: The chapters, in order, with each one's icon (artwork.ICON_NAMES).
CHAPTERS = (
    ("Lab Totals", "laboratory"),
    ("Virtues & Flaws", "magic"),
    ("Specializations", "lab_text"),
    ("Stores", "vis"),
    ("Seasons", "season"),
)


def _sign_colour(value: float, p: Palette) -> str:
    if value > 0:
        return p["text-success"]
    if value < 0:
        return p["text-error"]
    return p["dim"]


#: A Characteristic card's height: least height with its working line (full),
#: and fixed height without it (compact).
CARD_HEIGHT = (70, 56)


class _WorkingLine(QLabel):
    """A Characteristic card's working line: 'left · right' on one line where
    there is room, split onto two lines when the card narrows."""

    def __init__(self, left: str, right: str, colour: str) -> None:
        self.left_text = left
        self.right_text = right
        self.one_line = f"{left} · {right}"
        self.two_lines = f"{left}\n{right}"
        super().__init__(self.one_line)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(own_sheet(f"color:{colour}; background:transparent"))
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)

    def _one_line_width(self) -> int:
        margins = self.contentsMargins()
        width = math.ceil(QFontMetricsF(self.font()).horizontalAdvance(self.one_line))
        return width + margins.left() + margins.right()

    def _wrapped_width(self) -> int:
        fm = QFontMetricsF(self.font())
        margins = self.contentsMargins()
        widest = max(
            fm.horizontalAdvance(self.left_text), fm.horizontalAdvance(self.right_text)
        )
        return math.ceil(widest) + margins.left() + margins.right()

    def _height_for_lines(self, lines: int) -> int:
        fm = QFontMetricsF(self.font())
        margins = self.contentsMargins()
        return math.ceil(fm.lineSpacing() * lines) + margins.top() + margins.bottom()

    def minimumSizeHint(self) -> QSize:
        lines = 2 if "\n" in self.text() else 1
        return QSize(self._wrapped_width(), self._height_for_lines(lines))

    def sizeHint(self) -> QSize:
        lines = 2 if "\n" in self.text() else 1
        return QSize(self._one_line_width(), self._height_for_lines(lines))

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        lines = 1 if width >= self._one_line_width() else 2
        return self._height_for_lines(lines)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        want = (
            self.one_line if self.width() >= self._one_line_width() else self.two_lines
        )
        if want != self.text():
            self.setText(want)
            self.updateGeometry()


class LaboratoryPage(QWidget):
    """One laboratory in the Codex layout."""

    def __init__(
        self,
        saga: Saga,
        lab: Laboratory,
        palette: Palette,
        run: Run = lambda _command: None,
        controls: RecordControls | None = None,
        placer: Placer | None = None,
        open_owner: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        self.saga, self.lab, self.p = saga, lab, palette
        #: Opens the magus whose sanctum it is.
        self.open_owner = open_owner
        self.run = run
        self.controls = controls
        self.placer = placer
        outer = QVBoxLayout(self)
        outer.setContentsMargins(L, M, M, S)
        outer.setSpacing(S)
        outer.addWidget(
            with_bookmark(
                self._header(), controls.bookmark(palette) if controls else None
            )
        )
        self.codex = Codex(palette, page_summary.laboratory(saga, lab))
        self.inspector = self.codex.inspector
        outer.addWidget(self._characteristics())
        builders = {
            "Lab Totals": self._totals,
            "Virtues & Flaws": self._virtues_flaws,
            "Specializations": self._specializations,
            "Stores": self._stores,
            "Seasons": self._seasons,
        }
        # Each chapter is built when first on show (Codex.add).
        for name, concept in CHAPTERS:
            self.codex.add(name, concept, builders[name])
            if name == "Lab Totals" and research_text.under_way(saga, lab):
                self.codex.add("Research", "lab_text", self._research)
        if controls is not None:
            self.codex.add("Manage", "manage", partial(controls.chapter, palette))
        outer.addWidget(self.codex, 1)

    def chapters(self) -> list[str]:
        return self.codex.chapters()

    def _research(self) -> QWidget:
        """The owner's research under way, read only: the goals are kept on
        the magus's sheet."""
        owner = self.saga.character(self.lab.owner_id)
        assert owner is not None
        return research_chapter(
            self.saga,
            owner,
            self.p,
            None,
            lambda title, subtitle, markup: self.inspect(title, subtitle, markup),
            only=research_text.under_way(self.saga, self.lab),
        )

    def inspect(
        self, title: str, subtitle: str, markup: str, symbol: Symbol | None = None
    ) -> None:
        self.codex.inspect(title, subtitle, markup, symbol)

    # Above the chapters

    def _header(self) -> RecordHeader:
        """The laboratory's symbol (its owner's House), name and line, its
        capacity, Aura, owner and Edit; compact, its Characteristic cards
        sit in one row too (_lay_cards)."""
        p, saga, lab = self.p, self.saga, self.lab
        magus = ls.owner(saga, lab)
        house = artwork.person_symbol(magus) if magus else None
        self.header = record_header(
            lab.name,
            ls.subtitle(saga, lab),
            p,
            HeaderSymbol(house or artwork.icon("laboratory"), p["heading"], 56),
        )
        self.header.switches.append(self._lay_cards)
        row = self.header.row
        row.addWidget(fact_grid(ls.capacity_facts(lab), p, 3))
        row.addSpacing(10)
        row.addWidget(aura_seal(saga, ls.aura(saga, lab), p))
        mode = self.controls.mode(p) if self.controls is not None else None
        if mode is not None:
            row.addWidget(mode, 0, Qt.AlignmentFlag.AlignTop)
        self.owner_button = None
        if magus is not None and self.open_owner is not None:
            self.owner_button = edit_button(magus.name, p, self.open_owner, "character")
            # The magus's portrait, House or tradition, as their cards show.
            self.owner_button.setIcon(
                QIcon(
                    pictures.person_picture(
                        magus,
                        p["label"],
                        14,
                        self.controls.picture
                        if self.controls
                        else picture_files.local_picture,
                    )
                )
            )
            self.owner_button.setToolTip(f"Open {magus.name}'s sheet")
            row.addWidget(self.owner_button, 0, Qt.AlignmentFlag.AlignTop)
        self.identity_button = changing_button(
            "Edit", p, lambda: self.run(lf.identity_form(saga, lab))
        )
        self.identity_button.setToolTip("Edit the laboratory's Identity")
        row.addWidget(self.identity_button, 0, Qt.AlignmentFlag.AlignTop)
        return self.header

    def _lay_cards(self, compact: bool) -> None:
        """The Characteristic cards four to a row beside the compass rose,
        or all eight in one row while the header is compact, without the
        rose and each without its working line (entered and from Virtues &
        Flaws), which its inspector shows."""
        grid = self.card_grid
        while grid.count():
            grid.takeAt(0)
        across = len(self.characteristic_cards) if compact else 4
        for i, card in enumerate(self.characteristic_cards):
            grid.addWidget(card, i // across, i % across)
            if compact:
                card.setFixedHeight(CARD_HEIGHT[1])
            else:
                card.setMinimumHeight(CARD_HEIGHT[0])
                card.setMaximumHeight(QWIDGETSIZE_MAX)
        for working in self.working_lines:
            working.setVisible(not compact)
        # The rose is the cards' figures drawn again, as tall as two rows.
        self.rose.setVisible(not compact)
        for column in range(len(self.characteristic_cards)):
            grid.setColumnStretch(column, 1 if column < across else 0)

    def _characteristics(self) -> QWidget:
        """The eight Characteristics: a compass rose of them, and a card
        each with its total and where it comes from."""
        p = self.p
        rows = ls.characteristics(self.lab, self.saga)
        cards = []
        self.working_lines: list[QLabel] = []
        for characteristic in rows:
            card = ClickableCard(p, pad=6)
            card.column.setSpacing(0)
            number = text(
                f"{characteristic.total:+d}" if characteristic.total else "0",
                _sign_colour(characteristic.total, p),
                serif(HEADING, bold=True),
            )
            number.setAlignment(Qt.AlignmentFlag.AlignCenter)
            caption = text(characteristic.name, p["label"], serif(LABEL, caps=True))
            caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
            from_vf = characteristic.virtues + characteristic.flaws
            working = _WorkingLine(
                f"{characteristic.manual:+d} entered",
                f"{from_vf:+d} Virtues & Flaws",
                p["dim"],
            )
            self.working_lines.append(working)
            card.column.addWidget(number)
            card.column.addWidget(caption)
            card.column.addWidget(working)
            card.clicked = lambda row=characteristic: self.inspect(
                row.name, "Laboratory Characteristic", ls.characteristic_text(row)
            )
            cards.append(card)
        self.characteristic_cards = cards
        box = QWidget()
        line = QHBoxLayout(box)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(M)
        self.rose = CompassRose(rows, p)
        line.addWidget(self.rose, 1, Qt.AlignmentFlag.AlignVCenter)
        holder = QWidget()
        self.card_grid = QGridLayout(holder)
        self.card_grid.setContentsMargins(0, 0, 0, 0)
        self.card_grid.setSpacing(M)
        line.addWidget(holder, 3, Qt.AlignmentFlag.AlignVCenter)
        self._lay_cards(self.header.compact)
        return section(
            "Characteristics",
            p,
            box,
            edits={"Edit": lambda: self.run(lf.characteristics_form(self.lab))},
        )

    # Chapters

    def _totals(self) -> QWidget:
        p, saga, lab = self.p, self.saga, self.lab
        totals = ls.lab_totals(saga, lab)
        magus = ls.owner(saga, lab)
        if totals is None:
            self.totals_view = None
            return scrolling_page(
                p,
                chapter_title("Lab Totals", p),
                text(
                    "Lab Totals are worked out for the magus who works here: "
                    "give the laboratory an owner to see them.",
                    p["dim"],
                    serif(VALUE, italic=True),
                    wrap=True,
                ),
            )
        assert magus is not None

        def show(technique: Technique, form: Form) -> None:
            self.inspect(
                f"{technique} {form}",
                f"{ART_ABBREVIATIONS[technique]}{ART_ABBREVIATIONS[form]} Lab Total"
                f"  ·  {magus.name}",
                ls.lab_total_text(totals[technique, form]),
                artwork.art_symbol(form),
            )

        self.totals_view = arts_heat_grid(
            {pair: int(total.total) for pair, total in totals.items()}, p, show
        )
        base, by_activity = Card(p), Card(p)
        base.column.addWidget(
            text("Base Lab Total", p["heading"], heading_font(HEADING, p))
        )
        base.column.addWidget(
            columns_text(lab_planning.base_lab_total_text(saga, lab, magus), p)
        )
        by_activity.column.addWidget(
            text("By Activity", p["heading"], heading_font(HEADING, p))
        )
        by_activity.column.addWidget(
            columns_text(lab_planning.activity_totals_text(saga, lab, magus), p)
        )
        return scrolling_page(
            p,
            chapter_title(f"Lab Totals  ·  {magus.name} working here", p),
            self.totals_view,
            *(
                [TextBlock(escape(focus), p)]
                if (focus := magical_focus.summary(magus))
                else []
            ),
            side_by_side(base, by_activity, spacing=14),
        )

    def _table(self) -> dict[str, SectionOps]:
        """The core's Add, Edit and Delete for each of the sheet's sections,
        built once for the page being drawn."""
        return section_verbs.ops_of(self.saga, self.lab)

    def _virtues_flaws(self) -> QWidget:
        p, lab = self.p, self.lab
        columns = []
        table = self._table()
        section_of_side = {
            side: section_id
            for section_id, side in section_verbs.VIRTUE_FLAW_SIDES[Laboratory].items()
        }
        for side, tone in (("Virtue", "text-success"), ("Flaw", "text-error")):
            column = QWidget()
            stack = QVBoxLayout(column)
            stack.setContentsMargins(0, 0, 0, 0)
            stack.setSpacing(S)
            points = labs.vf_points(lab, side)
            chooser = Chooser()
            cards = [
                self._vf_card(card, p[tone])
                for card in ls.virtue_flaw_cards(lab, side, self.saga)
            ]
            choose_cards(cards, chooser)
            ops = table[section_of_side[side]]
            stack.addWidget(
                section(
                    f"{side}s  ·  {plural(points, 'point')}",
                    p,
                    *(cards or [empty_line(ops, p)]),
                    buttons=verb_buttons(
                        ops,
                        chooser,
                        self.run,
                        p,
                    ),
                )
            )
            stack.addStretch(1)
            columns.append(column)
        warnings = labs.vf_warnings(lab, self.saga)
        return scrolling_page(
            p,
            *([TextBlock(warnings, p)] if warnings else []),
            side_by_side(*columns, spacing=18),
            # A Warping laboratory's traits, adding up to its Warping (DE p.
            # 289).
            trait_section(
                "Personality Traits",
                lab.personality_traits,
                table[LAB_TRAITS_SECTION],
                p,
                self.run,
            ),
        )

    def _vf_card(self, card: ls.VirtueFlawCard, colour: str) -> ClickableCard:
        p, lab = self.p, self.lab
        frame = ClickableCard(p, edge=colour, pad=10)
        top = QHBoxLayout()
        top.addWidget(
            text(card.name, p["foreground"], serif(HEADING, bold=True), wrap=True), 1
        )
        top.addWidget(tier_badge(card.tier, colour, p), 0, Qt.AlignmentFlag.AlignTop)
        frame.column.addLayout(top)
        if card.summary:
            frame.column.addWidget(text(card.summary, p["label"], wrap=True))
        frame.column.addWidget(text(card.category, p["dim"], serif(LABEL, caps=True)))
        frame.clicked = lambda: self.inspect(
            card.name,
            f"{card.tier}  ·  {card.category}",
            labs.vf_info_text(lab, card.index, self.saga),
        )
        return frame

    def _specializations(self) -> QWidget:
        p, lab = self.p, self.lab
        rows = ls.specializations(self.saga, lab)
        parts: list[QWidget] = []
        for kind in ("Activity", "Art"):
            group = [s for s in rows if s.kind == kind]
            if group:
                parts.append(self._specialization_group(kind, group))
        if not parts:
            parts += [
                chapter_title("Specializations", p),
                text("None yet.", p["dim"], serif(VALUE, italic=True)),
            ]
        parts.append(self._specialty_sources())
        parts.append(self._features())
        parts.append(self._magic_items())
        parts.append(self._named_section("Rooms", "section-lab-rooms", "a room"))
        parts.append(connections_section(self.saga, lab, p, self.run))
        return scrolling_page(p, *parts)

    def _specialization_group(
        self, kind: str, group: list[ls.Specialization]
    ) -> QWidget:
        """One kind's Specializations as bars; clicking one shows where
        its points come from, and Turn Off/On drops it from (or brings it
        back to) the Lab Totals."""
        p, lab = self.p, self.lab
        chooser = Chooser()

        def show(index: int) -> None:
            chooser.choose(index)
            name = group[index].name
            self.inspect(
                name,
                f"{kind} Specialization",
                ls.specialization_text(self.saga, lab, name),
            )

        ops = SectionOps(rows=lambda: [s.name for s in group])
        toggle = (
            "Turn Off/On",
            "edit",
            lambda row: lf.toggle_specialization(self.saga, lab, group[row].name),
            lambda _row: True,
        )
        return section(
            f"{kind} Specializations",
            p,
            bar_list([(s.name, s.points, s.counts) for s in group], p, show),
            buttons=verb_buttons(ops, chooser, self.run, p, more=[toggle]),
        )

    def _specialty_sources(self) -> QWidget:
        """The Specialization points typed in from sources the app doesn't
        work out itself, each a row to choose."""
        p, lab = self.p, self.lab
        chooser = Chooser()
        rows = [
            (
                f"{entry.specialization or 'needs a Specialization'}"
                + (f"  ·  {entry.source}" if entry.source else ""),
                entry.points,
            )
            for entry in lab.specialties
        ]
        ops = self._table()[section_verbs.LAB_SPECIALTIES_SECTION]
        return section(
            f"Specialization sources ({len(rows)})",
            p,
            trait_list(rows, p, chooser.choose)
            if rows
            else empty_line(ops, p, otherwise="None recorded."),
            buttons=verb_buttons(
                ops,
                chooser,
                self.run,
                p,
            ),
        )

    def _features(self) -> QWidget:
        p, lab = self.p, self.lab
        features = ls.feature_cards(lab)
        cards = []
        for feature in features:
            card = ClickableCard(p, pad=10)
            card.column.addWidget(
                text(feature.name, p["foreground"], serif(HEADING, bold=True))
            )
            card.column.addWidget(
                text(feature.kind, p["label"], serif(HINT, italic=True))
            )
            if feature.problem:
                card.column.addWidget(text(feature.problem, p["text-warning"]))
            card.clicked = lambda index=feature.index, name=feature.name: self.inspect(
                name, "Feature", labs.feature_info_text(lab, index)
            )
            cards.append(card)
        return self._card_section(
            f"Features ({len(features)})",
            cards,
            self._table()[section_verbs.LAB_FEATURES_SECTION],
            "None yet.",
        )

    def _magic_items(self) -> QWidget:
        """What the lab's magic items give it: a card for each effect, with
        Add, Edit and Delete."""
        p, lab, saga = self.p, self.lab, self.saga
        items = ls.item_cards(saga, lab)
        cards = []
        for item in items:
            card = ClickableCard(p, pad=10)
            card.column.addWidget(
                text(item.name, p["foreground"], serif(HEADING, bold=True))
            )
            card.column.addWidget(
                text(item.gives, p["label"], serif(HINT, italic=True))
            )
            if item.problem:
                card.column.addWidget(text(item.problem, p["text-warning"]))
            card.clicked = lambda index=item.index, name=item.name: self.inspect(
                name, "Magic Item", labs.item_info_text(saga, lab, index)
            )
            cards.append(card)
        return self._card_section(
            f"Magic Items ({len(items)})",
            cards,
            self._table()[LAB_ITEMS_SECTION],
            "None yet.",
        )

    def _card_section(
        self, title: str, cards: list[ClickableCard], ops: SectionOps, none: str
    ) -> QWidget:
        """A titled grid of cards with the list's Add, Edit and Delete,
        acting on the card last clicked."""
        p = self.p
        chooser = Chooser()
        choose_cards(cards, chooser)
        return section(
            title,
            p,
            card_grid(cards, 3) if cards else empty_line(ops, p, otherwise=none),
            buttons=verb_buttons(ops, chooser, self.run, p),
        )

    def _named_section(self, title: str, section_id: str, noun: str) -> QWidget:
        """Rooms or Equipment & Stores: a card for each, with Add, Edit and
        Delete."""
        p = self.p
        entries = getattr(self.lab, lf.NAMED_LISTS[section_id].attr)
        cards = []
        for index, entry in enumerate(entries):
            card = ClickableCard(p, pad=10)
            card.column.addWidget(
                text(entry.name, p["foreground"], serif(HEADING, bold=True))
            )
            if entry.description:
                card.column.addWidget(
                    text(_first_line(entry.description), p["label"], wrap=True)
                )
            card.clicked = lambda index=index, name=entry.name: self.inspect(
                name, "", labs.named_info_text(entries, index, noun)
            )
            cards.append(card)
        return self._card_section(
            f"{title} ({len(entries)})",
            cards,
            self._table()[section_id],
            "None recorded.",
        )

    def _stores(self) -> QWidget:
        """Raw vis as a phial for each Art, then the equipment and stores,
        Arcane Connections and books."""
        p, saga, lab = self.p, self.saga, self.lab
        phials = []
        for index, art in enumerate(sorted(lab.raw_vis)):
            pawns = lab.raw_vis[art]
            card = ClickableCard(p, pad=10)
            top = QHBoxLayout()
            symbol = QLabel()
            name = art.title()
            symbol.setPixmap(
                pictures.pixmap(artwork.art_symbol(name), p["heading"], 30, 2.0)
            )
            top.addWidget(symbol)
            words = QVBoxLayout()
            words.setSpacing(0)
            words.addWidget(text(name, p["foreground"], serif(VALUE, italic=True)))
            words.addWidget(
                text(f"{pawns} {'pawn' if pawns == 1 else 'pawns'}", p["label"])
            )
            top.addLayout(words, 1)
            top.addWidget(text(str(pawns), p["heading"], serif(PAGE_TITLE, bold=True)))
            card.column.addLayout(top)
            card.clicked = lambda index=index, name=name: self.inspect(
                f"{name} vis",
                "Raw Vis",
                labs.raw_vis_info_text(lab, index),
                artwork.art_symbol(name),
            )
            phials.append(card)
        connections = []
        for index, connection in enumerate(lab.arcane_connections):
            card = ClickableCard(p, pad=10)
            card.column.addWidget(
                text(connection.to, p["foreground"], serif(HEADING, bold=True))
            )
            card.column.addWidget(
                text(labs.connection_state(connection).capitalize(), p["label"])
            )
            card.clicked = lambda index=index, to=connection.to: self.inspect(
                f"Arcane Connection to {to}", "", labs.connection_info_text(lab, index)
            )
            connections.append(card)
        books = lt.other_books_of(saga, "laboratory", lab.id)
        book_cards = []
        for book in books:
            card = ClickableCard(p, pad=10)
            card.column.addWidget(
                text(book.name, p["foreground"], serif(HEADING, bold=True), wrap=True)
            )
            card.clicked = lambda book=book: self.inspect(
                book.name, "", bk.detail_text(saga, book)
            )
            book_cards.append(card)
        chosen_book = Chooser()
        choose_cards(book_cards, chosen_book)

        def choose_book(book_id: str) -> QWidget | None:
            index = next((n for n, b in enumerate(books) if b.id == book_id), None)
            if index is None:
                return None
            book_cards[index].clicked()
            return book_cards[index]

        none = "None recorded."
        chooser = Chooser()
        choose_cards(phials, chooser)
        table = self._table()
        return scrolling_page(
            p,
            section(
                "Raw Vis",
                p,
                card_grid(phials, 4)
                if phials
                else empty_line(
                    table[section_verbs.LAB_RAW_VIS_SECTION], p, otherwise=none
                ),
                buttons=verb_buttons(
                    table[section_verbs.LAB_RAW_VIS_SECTION],
                    chooser,
                    self.run,
                    p,
                    more=[give_verb(saga, giving.VIS, lab, lambda: vis.held(lab))],
                ),
            ),
            self._named_section("Equipment & Stores", "section-lab-items", "an item"),
            self._card_section(
                f"Arcane Connections ({len(connections)})",
                connections,
                table[section_verbs.LAB_CONNECTIONS_SECTION],
                none,
            ),
            device_section(
                saga,
                "laboratory",
                lab.id,
                table["section-lab-devices"],
                p,
                self.run,
                self.inspect,
            ),
            self._lab_texts(),
            section(
                f"Books ({len(books)})",
                p,
                offer_rows(card_grid(book_cards, 3), saga_index.BOOKS, choose_book)
                if book_cards
                else text(none, p["dim"], serif(VALUE, italic=True)),
                buttons=verb_buttons(
                    library_forms.book_ops(
                        saga, lambda: books, bk.owner_value("laboratory", lab.id)
                    ),
                    chosen_book,
                    self.run,
                    p,
                    more=[give_verb(saga, giving.BOOK, lab, lambda: books)],
                ),
            ),
        )

    def _lab_texts(self) -> QWidget:
        """The laboratory's Lab Texts, read for its owner, under the filter
        bar of Lab Texts' filters (page_lists: kind, Arts, level, readable
        only), which come back as last chosen; Add, Edit and Delete for
        the text clicked."""
        p, saga, lab = self.p, self.saga, self.lab
        reader = saga.character(lab.owner_id) if lab.owner_id else None
        every = lt.texts_of(saga, "laboratory", lab.id)
        entries = pls.lab_text_entries(saga, reader, every)
        shown: list[Book] = []
        chooser = Chooser()
        holder = QVBoxLayout()
        holder.setContentsMargins(0, 0, 0, 0)
        box = QWidget()
        box.setLayout(holder)

        def inspect(index: int) -> None:
            chooser.choose(index)
            book = shown[index]
            self.inspect(book.name, "Lab Text", lt.detail_text(saga, reader, book))

        def show(passing: list[Choice], said: str) -> None:
            shown[:] = [every[entry.value] for entry in passing]
            chooser.choose(None)
            clear_layout(holder)
            holder.addWidget(
                table_view(lt.text_table(saga, reader, shown), p, inspect)
                if shown
                else text(
                    said if every else "None recorded.",
                    p["dim"],
                    serif(VALUE, italic=True),
                )
            )

        bar = page_list_bar(pls.LAB_TEXTS, lambda: entries, p, show)
        ops = library_forms.book_ops(
            saga, lambda: shown, bk.owner_value("laboratory", lab.id), "Lab Text"
        )
        part = section(
            f"Lab Texts ({len(every)})",
            p,
            bar,
            box,
            buttons=[
                *verb_buttons(
                    ops,
                    chooser,
                    self.run,
                    p,
                    more=[give_verb(saga, giving.BOOK, lab, lambda: shown)],
                ),
                *self._texts_read(),
            ],
        )
        self.lab_text_bar = bar
        return part

    def _texts_read(self) -> list[QPushButton]:
        """Whose Lab Texts the owner reads, which decides the readable ones."""
        owner = self.saga.character(self.lab.owner_id)
        if (
            owner is None
            or owner.type != "magus"
            or not menu_forms.lives_at(
                "lab_text_access", NodeKind.LABORATORY, "Lab Texts"
            )
        ):
            return []
        return [
            edit_button(
                "Texts Read",
                self.p,
                lambda: self.run(menu_steps.lab_text_access(self.saga, owner)),
                "lab_text",
            )
        ]

    def _seasons(self) -> QWidget:
        p, saga, lab = self.p, self.saga, self.lab
        self.calendar = Calendar(
            ov.calendar_rows(saga, ov.lab_seasons(saga, lab)),
            p,
            lambda who, when, season: self.inspect(who, when, season_text(season)),
            who=lab.name,
            saga=saga,
        )
        return scrolling_page(
            p,
            self._planning(),
            *self._season_work(),
            # Titled as the character sheet's calendar is, by the one
            # section builder, so no heading stands alone over nothing.
            section("Seasons", p, legend(p), self.calendar),
            self._diary(),
        )

    def _diary(self) -> QWidget:
        """The laboratory's Diary as cards, newest first, under the filter
        bar of a Diary's filters (page_lists: Activity, years, Season),
        which come back as last chosen; Add, Edit and Delete for the card
        clicked."""
        p, lab = self.p, self.lab
        ops = self._table()[section_verbs.LAB_DIARY_SECTION]
        # The card clicked, by its place among those listed (oldest first,
        # though shown newest first).
        diary = Chooser()
        # The entries the bar lets through, by their place in the Diary.
        shown: list[int] = []

        def card(index: int) -> ClickableCard:
            entry = lab.diary[index]
            made = ClickableCard(p, pad=8)
            made.column.addWidget(
                text(
                    f"{entry.season} {entry.year}  ·  {entry.activity or '—'}",
                    p["label"],
                    serif(LABEL, caps=True),
                )
            )
            if entry.name:
                made.column.addWidget(text(entry.name, p["foreground"], serif(VALUE)))
            made.clicked = lambda: self.inspect(
                "Diary", "", labs.diary_info_text(lab.diary, index)
            )
            return made

        def draw(listed_now: list[int]) -> QWidget:
            if diary.index is not None and shown[diary.index] not in listed_now:
                # The entry inspected is filtered out: let go of it.
                self.inspect("Diary", "", labs.diary_info_text(lab.diary, None))
            shown[:] = listed_now
            diary.choose(None)
            rows = list(reversed(range(len(shown))))
            cards = [card(shown[row]) for row in rows]
            choose_cards(cards, diary, rows=rows)
            return card_grid(cards, 2)

        bar, box = diary_list(
            pls.LAB_DIARY,
            pls.diary_entries(lab.diary),
            p,
            draw,
            lambda: empty_line(ops, p, otherwise="Nothing written yet."),
        )
        self.lab_diary_bar = bar
        return section(
            f"Diary ({len(lab.diary)})",
            p,
            bar,
            box,
            buttons=verb_buttons(listed_ops(ops, lambda: shown), diary, self.run, p),
        )

    def _planning(self) -> QWidget:
        """The owner's lab work from this season on, with New Spell, and
        Plan and Clear for the season chosen."""
        p, saga, lab = self.p, self.saga, self.lab
        chooser = Chooser()

        def show(index: int) -> None:
            chooser.choose(index)
            self.inspect(
                "Lab work",
                "",
                seasons.lab_queue_info(saga, lab, index, plan_hint="Click Plan"),
            )

        return section(
            "Planning",
            p,
            table_view(seasons.lab_queue_table(saga, lab), p, show),
            buttons=verb_buttons(
                lab_plan_forms.planning_ops(saga, lab, lambda: chooser.index),
                chooser,
                self.run,
                p,
                nouns=lab_plan_forms.NOUNS,
            ),
        )

    def _season_work(self) -> list[QWidget]:
        """A Season's Work: the lab work besides the plan (binding the
        owner's familiar, a Longevity Ritual again), each button beside a
        line on what it does (none: no section)."""
        placed = self.placer.placed_buttons(deeds.SEASON_WORK) if self.placer else []
        rows = [(button, deeds.LAB_NOTES[item.action]) for item, button in placed]
        if not rows:
            return []
        return [section(deeds.SEASON_WORK, self.p, action_rows(rows, self.p))]


def _first_line(words: str) -> str:
    line = words.strip().splitlines()[0] if words.strip() else ""
    line = plain(markdown_text(line))
    return line if len(line) <= 90 else line[:87] + "…"
