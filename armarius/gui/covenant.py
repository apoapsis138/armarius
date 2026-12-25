"""The desktop covenant page, read-only, in the Codex layout: a header
with the name, its Tribunal and season, the Aegis and living conditions,
and the aura and Loyalty as seals; then chapters for its attributes (the
description, Boons and Hooks, Reputations), its Charter of Covenant and
clauses, its people, covenfolk,
laboratories, possessions, treasury, library, seasons, Diary and Build
Points, with the inspector beside them.

The characters who belong to no covenant get the same page with only
their people, laboratories and seasons.

What it says comes from the shared core (sheets/covenant.py and
saga_overview.py).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from .. import (
    artwork,
    boon_hook_text,
    catalog,
    deeds,
    giving,
    guest_stays,
    hermetic_works,
    manors,
    mobile_covenants,
    page_summary,
    picture_files,
    players,
    saga_index,
    seasons,
    section_verbs,
    story_chapters,
    town_charter,
    viewing,
    vis,
    vis_harvest,
    world,
)
from .. import books as bk
from .. import covenant_build as cov_build
from .. import covenant_diary as cov_diary
from .. import covenfolk_ledger as ledger
from .. import inhabitants as inh
from .. import library_holding as lh
from .. import page_lists as pls
from .. import possessions as pos
from .. import saga_overview as ov
from ..actions import NodeKind
from ..commands import Form, SectionOps
from ..covenants import boon_hook_problems
from ..forms import covenant as covenant_forms
from ..forms import covenant_history, menu_steps
from ..forms import creation as creation_forms
from ..forms import inhabitant as inhabitant_forms
from ..forms import land_shaping as land_forms
from ..forms import library as library_forms
from ..forms import menu as menu_forms
from ..forms import season as season_forms
from ..forms import secrets as secret_forms
from ..forms import take_up as take_up_forms
from ..forms import world as world_forms
from ..models import (
    FULL,
    INHABITANT_KINDS,
    LINE,
    POSSESSION_KINDS,
    Book,
    Covenant,
    IncomeSource,
    Possession,
    Saga,
)
from ..rules import covenfolk, library
from ..sections import (
    COV_CHARTER_LORDS_SECTION,
    COV_CHARTER_TERMS_SECTION,
    COV_DIARY_TAB,
    GUESTS_SECTION,
    WHEREABOUTS_SECTION,
)
from ..sheets import character as cs
from ..sheets import covenant as cvs
from ..sheets import familiar as fs
from ..tables import Table
from .ahead import ahead_section, undertakings_section
from .bookmark import with_bookmark
from .cards import ClickableCard, edit_button
from .charter import charter_section, clauses_section
from .diary_list import diary_list
from .editing import (
    Chooser,
    RowVerb,
    Run,
    choose_cards,
    empty_line,
    give_verb,
    opening,
    record_at,
    section,
    verb_buttons,
)
from .figures import (
    Bookcase,
    SeasonSeal,
    attitude_seal,
    aura_seal,
    fact_grid,
    ledger_grid,
    loyalty_seal,
    shelf,
)
from .heraldry import arms_section, neighbours_arms
from .manage import RecordControls
from .markup_html import plain
from .medallions import Medallion
from .menus import Placer
from .pages import (
    HeaderSymbol,
    Open,
    RecordHeader,
    card_grid,
    familiar_card,
    lab_card,
    person_card,
    record_header,
    with_new,
)
from .polemic import charter_strength_verbs
from .record_sections import (
    connections_section,
    device_section,
    read_in_full_button,
    relations,
    secrets_chapter,
    table_section,
    trait_section,
)
from .region import KindChapters
from .sections import prose
from .sheet_parts import TextBlock, columns_text, side_by_side
from .ships import ships_section
from .style.pieces import (
    Card,
    badge,
    chapter_title,
    scrolling_page,
    serif,
    text,
    tier_badge,
)
from .style.pieces import heading as heading_font
from .style.tokens import HEADING, HINT, LABEL, PAGE_TITLE, VALUE, XS, L, M, S
from .themes import Palette
from .timeline import SeasonTimeline, legend, season_text
from .widgets.buttons import changing_button
from .widgets.codex import Codex
from .widgets.inspector import Symbol
from .widgets.layouts import chip_row, clear_layout
from .widgets.tables import offer_rows, table_view

#: The Treasury section's id, its help topic.
PURCHASES_SECTION = "section-eco-purchases"


def _titled(title: str, widget: QWidget, p: Palette) -> QWidget:
    """A ledger titled inside its section: room above the title in small
    capitals, and the title close to its ledger."""
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, M, 0, 0)
    column.setSpacing(XS)
    column.addWidget(text(title, p["heading"], heading_font(HEADING, p, caps=True)))
    column.addWidget(widget)
    return box


def _none(words: str, p: Palette) -> QLabel:
    return text(words, p["dim"], serif(VALUE, italic=True))


def _points_line(total: QLabel, buttons: Sequence[QWidget], height: int) -> QWidget:
    """The line under a Boons or Hooks title: its points, and the section's
    rarer buttons at the far end, so they leave the title's own row alone."""
    line = QWidget()
    line.setMinimumHeight(height)
    row = QHBoxLayout(line)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(XS)
    row.addWidget(total, 1)
    for button in buttons:
        row.addWidget(button)
    return line


class CovenantPage(QWidget):
    """A covenant in the Codex layout. Choosing a person or a laboratory
    opens their page; choosing anything else shows it in the inspector."""

    def __init__(
        self,
        saga: Saga,
        covenant_id: str | None,
        p: Palette,
        open_character: Open,
        open_laboratory: Open,
        open_familiar: Open = lambda _id: None,
        run: Run = lambda _command: None,
        controls: RecordControls | None = None,
        placer: Placer | None = None,
    ) -> None:
        super().__init__()
        self.saga, self.p = saga, p
        self.run = run
        self.controls = controls
        self.placer = placer
        self.open_character, self.open_laboratory = open_character, open_laboratory
        self.open_familiar = open_familiar
        #: Where its pictures are read from (the window's saga store).
        self._read = controls.picture if controls else picture_files.local_picture
        self.covenant_id = covenant_id
        #: Each inhabitant, possession and treasury table, by its kind.
        self.tables: dict[str, QTableView] = {}
        covenant = saga.covenant(covenant_id)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(L, M, M, S)
        outer.setSpacing(S)
        outer.addWidget(
            with_bookmark(
                self._header(covenant), controls.bookmark(p) if controls else None
            )
        )
        self.codex = Codex(p, page_summary.covenant(saga, covenant_id))
        self.inspector = self.codex.inspector
        labs = ov.lab_cards(saga, covenant_id)
        chapters = []
        # Every covenant's Hermetic Works (its Aegis, then its Hermetic
        # Projects) follows its first chapter.
        if covenant is not None and covenant.detail != FULL:
            # A Line or Sketch covenant: one chapter of what it is to the
            # saga, its Hermetic Works, Charter and Diary.
            chapters += [
                ("Sketch", "covenant", lambda: self._sketch(covenant)),
                (hermetic_works.TITLE, "covenant", lambda: self._works(covenant)),
                ("Charter", "charter", lambda: self._charter(covenant)),
                ("Diary", "year", lambda: self._diary(covenant)),
            ]
        elif covenant is not None:
            chapters += [
                ("Overview", "key", lambda: self._attributes(covenant)),
                ("Charter", "charter", lambda: self._charter(covenant)),
            ]
        if covenant is None or covenant.detail == FULL:
            chapters.append(("People", "character", self._people))
        if covenant is not None and covenant.detail == FULL:
            chapters += [
                ("Covenfolk", "players", lambda: self._covenfolk(covenant)),
                (hermetic_works.TITLE, "covenant", lambda: self._works(covenant)),
            ]
        full = covenant is None or covenant.detail == FULL
        if full and (covenant is not None or labs):
            chapters.append(("Laboratories", "laboratory", lambda: self._labs(labs)))
        if covenant is not None and full:
            chapters += [
                ("Library", "library", lambda: self._library(covenant)),
                ("Treasury", "income", lambda: self._treasury(covenant)),
                ("Inventory", "vis", lambda: self._possessions(covenant)),
            ]
            if deeds.MANORS not in deeds.covenant_interests_off(covenant):
                chapters.append(
                    ("Manors", "place", lambda: self._manors(covenant)),
                )
        if full:
            chapters.append(("Seasons", "season", self._seasons))
        if covenant is not None and full:
            chapters += [
                ("Diary", "year", lambda: self._diary(covenant)),
                ("History", "history", lambda: self._history(covenant)),
            ]
        if covenant is not None and secret_forms.shown(covenant):
            chapters.append(
                (
                    secret_forms.tab_title(covenant),
                    "secrets",
                    lambda: secrets_chapter(self.saga, covenant, p, self.run),
                )
            )
        if covenant is not None and full:
            chapters.append(("Build", "covenant", lambda: self._build(covenant)))
        # Each chapter is built when first on show (Codex.add).
        for name, concept, build in chapters:
            self.codex.add(name, concept, build)
        if covenant is not None and controls is not None:
            self.codex.add("Manage", "manage", partial(controls.chapter, p))
        outer.addWidget(self.codex, 1)

    def chapters(self) -> list[str]:
        return self.codex.chapters()

    def inspect(
        self,
        title: str,
        subtitle: str,
        markup: str,
        symbol: Symbol | None = None,
        extra: QWidget | None = None,
    ) -> None:
        self.codex.inspect(title, subtitle, markup, symbol, extra=extra)

    def _table(self, covenant: Covenant) -> dict[str, SectionOps]:
        """The core's Add, Edit and Delete for each of the covenant sheet's
        sections, built once for the page being drawn."""
        return section_verbs.ops_of(self.saga, covenant)

    # Above the chapters

    def _header(self, covenant: Covenant | None) -> RecordHeader:
        p, saga = self.p, self.saga
        box = self.header = record_header(
            covenant.name if covenant else "Unassigned",
            cvs.subtitle(saga, covenant)
            if covenant
            else "Characters who belong to no covenant",
            p,
            HeaderSymbol(artwork.icon("covenant"), p["heading"], 56),
        )
        row = box.row
        if covenant is None:
            return box
        if covenant.detail != FULL:
            row.addWidget(fact_grid(cvs.sketch_facts(saga, covenant), p, 3))
            row.addSpacing(10)
            if covenant.detail != LINE:
                row.addWidget(aura_seal(saga, cvs.aura(covenant), p))
            for target in world_forms.attitude_targets(saga, covenant):
                seal = attitude_seal(world.attitude_toward(covenant, target.id), p)
                seal.setToolTip(f"Toward {target.name}: {seal.toolTip()}")
                seal.setAccessibleName(f"Toward {target.name}: {seal.accessibleName()}")
                seal.setAccessibleDescription(seal.toolTip())
                row.addWidget(seal)
            row.addWidget(
                self._edit_button(
                    lambda: world_forms.sketch_covenant_form(saga, covenant)
                ),
                0,
                Qt.AlignmentFlag.AlignTop,
            )
            return box
        row.addWidget(fact_grid(cvs.charter_facts(saga, covenant), p, 2))
        row.addSpacing(10)
        row.addWidget(aura_seal(saga, cvs.aura(covenant), p))
        row.addWidget(loyalty_seal(saga, cvs.loyalty(saga, covenant), p))
        row.addWidget(self._season_badge(covenant))
        mode = self.controls.mode(p) if self.controls is not None else None
        if mode is not None:
            row.addWidget(mode, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(
            self._edit_button(lambda: covenant_forms.covenant_form(saga, covenant)),
            0,
            Qt.AlignmentFlag.AlignTop,
        )
        return box

    def _season_badge(self, covenant: Covenant) -> SeasonSeal:
        """The covenant's own season (its Covenant Season, not the saga's
        present one) as a seal beside the aura and Loyalty, its name under
        it as theirs are."""
        return SeasonSeal(
            self.saga,
            covenant.covenant_season,
            f"{covenant.covenant_season} covenant",
            self.p,
        )

    def _edit_button(self, form: Callable[[], Form]) -> QPushButton:
        """The header's Edit, opening Edit Covenant."""
        button = changing_button("Edit", self.p, lambda: self.run(form()))
        button.setToolTip("Edit Covenant")
        return button

    # Chapters

    def _attributes(self, covenant: Covenant) -> QWidget:
        """Its arms, the description, Reputations, and the Boons beside
        the Hooks."""
        p = self.p
        boons, hooks = cvs.boon_hook_points(covenant)
        balance = (
            p["foreground"]
            if boons < hooks
            else p["text-success"]
            if boons == hooks
            else p["text-error"]
        )
        # Both columns' lines are as tall as the Hooks' buttons, so their
        # first cards stay level.
        placed = self.placer.buttons("Hooks") if self.placer else []
        line_height = max((b.sizeHint().height() for b in placed), default=0)
        columns = []
        table = self._table(covenant)
        section_of_kind = {
            kind: section_id
            for section_id, kind in section_verbs.BOON_HOOK_KINDS.items()
        }
        for kind, points, tone in (
            ("Boon", boons, "text-success"),
            ("Hook", hooks, "text-error"),
        ):
            column = QWidget()
            stack = QVBoxLayout(column)
            stack.setContentsMargins(0, 0, 0, 0)
            stack.setSpacing(S)
            chooser = Chooser()
            ops = table[section_of_kind[kind]]
            heading = section(
                f"{kind}s", p, buttons=verb_buttons(ops, chooser, self.run, p)
            )
            stack.addWidget(heading)
            total = text(
                f"{points:g} {'point' if points == 1 else 'points'}"
                + (" spent" if kind == "Boon" else " provided"),
                balance,
                serif(LABEL, italic=True),
            )
            stack.addWidget(
                _points_line(total, placed if kind == "Hook" else [], line_height)
            )
            cards = cvs.boon_hook_cards(covenant, kind)
            frames = [
                self._boon_hook_card(covenant, card, p[tone], section_of_kind[kind])
                for card in cards
            ]
            choose_cards(frames, chooser)
            for frame in frames:
                stack.addWidget(frame)
            if not cards:
                stack.addWidget(empty_line(ops, p))
            stack.addStretch(1)
            columns.append(column)
        others = neighbours_arms(self.saga, covenant, p)
        parts: list[QWidget] = [
            arms_section(covenant, p, self.run),
            *([others] if others is not None else []),
            section(
                "The Covenant",
                p,
                prose(covenant.notes.strip(), p),
                edits={
                    "Edit Description": lambda: self.run(
                        covenant_forms.description_form(covenant)
                    ),
                },
            ),
            trait_section(
                "Reputations",
                covenant.reputations,
                table[section_verbs.COVENANT_REPUTATIONS_SECTION],
                p,
                self.run,
            ),
            connections_section(self.saga, covenant, p, self.run),
            *self._whereabouts(covenant),
        ]
        if not covenant.played:
            parts += relations(self.saga, covenant, p, self.run)
        problems = boon_hook_problems(
            covenant, catalog.load_covenant_boon_hook_catalog_by_id()
        )
        for problem in problems:
            parts.append(text(problem, p["text-error"], wrap=True))
        parts.append(side_by_side(*columns, spacing=18))
        return scrolling_page(p, *parts)

    def _charter(self, covenant: Covenant) -> QWidget:
        """Its Charter of Covenant and clauses; then, for a full covenant,
        the town charter of its Chartered Town Boon and the towns it
        charters as a Charter Lord."""
        p, saga = self.p, self.saga
        parts: list[QWidget] = [
            charter_section(saga, covenant, p, self.run),
            clauses_section(
                saga,
                covenant,
                p,
                self.run,
                lambda title, subtitle, markup: self.inspect(title, subtitle, markup),
            ),
        ]
        if covenant.detail == FULL:
            parts += self._own_charter(covenant)
        return scrolling_page(p, *parts)

    def _own_charter(self, covenant: Covenant) -> list[QWidget]:
        """The covenant's own charter, for the Chartered Town Boon: its
        lords and terms, as a town's Charter chapter shows them; and the
        towns it charters, for the Charter Lord Hook."""
        p, saga = self.p, self.saga
        found: list[QWidget] = []
        if town_charter.has_boon_hook(covenant, town_charter.CHARTERED_TOWN):
            charter = town_charter.charter_of(covenant)
            ops = self._table(covenant)
            grid = town_charter.lords_grid(saga, charter)
            chooser = Chooser()

            def choose(row: int) -> None:
                chooser.choose(row)
                if row in grid.keys:
                    self.inspect(
                        grid.rows[grid.keys.index(row)][0],
                        "Charter lord",
                        town_charter.lord_info(saga, charter, row),
                    )

            found.append(
                section(
                    "Charter " + town_charter.lords_title(saga, charter),
                    p,
                    table_view(grid.table(), p, choose)
                    if grid.rows
                    else empty_line(
                        ops[COV_CHARTER_LORDS_SECTION], p, otherwise=grid.empty
                    ),
                    buttons=verb_buttons(
                        ops[COV_CHARTER_LORDS_SECTION],
                        chooser,
                        self.run,
                        p,
                        more=charter_strength_verbs(saga, charter),
                    ),
                )
            )
            ticks = []
            for column in town_charter.terms_columns(saga, charter):
                block = TextBlock(column, p)
                block.setFont(serif(VALUE))
                ticks.append(block)
            terms = ops[COV_CHARTER_TERMS_SECTION].edit
            found.append(
                section(
                    "Charter Terms",
                    p,
                    fact_grid(town_charter.terms_facts(saga, charter), p, 3),
                    side_by_side(*ticks),
                    edits=(
                        {"Edit Terms": lambda: self.run(terms(0))}
                        if terms is not None
                        else None
                    ),
                )
            )
        if town_charter.has_boon_hook(covenant, town_charter.CHARTER_LORD):
            found.append(
                section(
                    "Towns It Charters",
                    p,
                    TextBlock(town_charter.chartered_towns_text(saga, covenant), p),
                )
            )
        return found

    def _sketch(self, covenant: Covenant) -> QWidget:
        """A Line or Sketch covenant: its arms, its magi and their votes
        (straight after the arms, so long prose doesn't push them off the
        screen), who it is, What Matters, and its attitude to each player
        covenant, the favours owed, its links and its connections. A Line
        covenant has no magi or What Matters."""
        p, saga = self.p, self.saga
        ops = self._table(covenant)
        summary = covenant.summary.strip()
        parts: list[QWidget] = [arms_section(covenant, p, self.run)]
        in_the_saga = section(
            "In the Saga",
            p,
            prose(summary, p)
            if summary
            else _none("Not written yet: edit the covenant to say.", p),
        )
        if covenant.detail == LINE:
            parts.append(in_the_saga)
        else:

            def show(index: int) -> None:
                magus = world.covenant_magi(saga, covenant)[index]
                self.inspect(
                    magus.name,
                    f"{magus.detail} · {covenant.name}",
                    cs.statblock_text(saga, magus),
                )

            parts.append(
                table_section(
                    world_forms.magi_title(saga, covenant),
                    world_forms.magi_table(saga, covenant),
                    ops[world_forms.MAGI_SECTION],
                    p,
                    self.run,
                    empty="No magi written down.",
                    on_choose=show,
                    opens=record_at(lambda: world.covenant_magi(saga, covenant)),
                )
            )
            parts.append(in_the_saga)
            parts.append(
                section(
                    "What Matters",
                    p,
                    TextBlock(world_forms.what_matters_text(covenant), p),
                    edits={
                        "Edit": lambda: self.run(
                            world_forms.what_matters_form(covenant)
                        )
                    },
                    buttons=self.placer.buttons("Hooks") if self.placer else [],
                )
            )
        parts += relations(saga, covenant, p, self.run)
        # A sketch lists its guests only while it has some.
        if guest_stays.guests(saga, covenant):
            parts.append(self._guests(covenant))
        parts += self._whereabouts(covenant)
        parts.append(connections_section(saga, covenant, p, self.run))
        parts.append(
            text(
                "A sketch covenant counts toward its Tribunal's roster and votes. "
                "It plays no seasons, and the yearly step leaves it alone, until "
                "it is promoted.",
                p["dim"],
                serif(VALUE, italic=True),
                wrap=True,
            )
        )
        return scrolling_page(p, *parts)

    def _boon_hook_card(
        self, covenant: Covenant, card: cvs.BoonHookCard, colour: str, section_id: str
    ) -> ClickableCard:
        p = self.p
        frame = ClickableCard(p, edge=colour, pad=10)
        top = QHBoxLayout()
        top.addWidget(
            text(card.name, p["foreground"], serif(HEADING, bold=True), wrap=True), 1
        )
        top.addWidget(tier_badge(card.tier, colour, p), 0, Qt.AlignmentFlag.AlignTop)
        frame.column.addLayout(top)
        words = card.category or "—"
        if card.note:
            words += f"  ·  {card.note}"
        frame.column.addWidget(text(words, p["label"], serif(LABEL, caps=True)))
        frame.clicked = lambda: self.inspect(
            card.name,
            f"{card.tier}  ·  {card.category}" if card.category else card.tier,
            boon_hook_text.boon_hook_info_text(covenant, card.index),
            extra=read_in_full_button(covenant, section_id, card.index, p, self.run),
        )
        return frame

    def _people(self) -> QWidget:
        """Each group of people (every group, so each can be added to),
        ending in a New card for one more of its kind."""
        p, saga = self.p, self.saga
        parts: list[QWidget] = []
        for title, people in ov.people_groups(saga, self.covenant_id, every=True):
            cards = [
                person_card(saga, character, p, self.open_character, self._read)
                for character in people
            ]
            kind, words = ov.NEW_PERSON[title]
            new = (
                self.placer.new_card(
                    "People",
                    words,
                    creation_forms.new_character_form(saga, self.covenant_id, kind),
                )
                if self.placer and players.may_make(viewing.seated_player(), kind)
                else None
            )
            listed = with_new(cards, new)
            if listed:
                parts += [
                    chapter_title(f"{title} ({len(people)})", p),
                    card_grid(listed),
                ]
        familiars = fs.familiars_in(saga, self.covenant_id)
        if familiars:
            cards = [
                familiar_card(fs.familiar_card(saga, f), p, self.open_familiar)
                for f in familiars
            ]
            parts += [
                chapter_title(f"Familiars ({len(familiars)})", p),
                card_grid(cards),
            ]
        if not parts:
            parts.append(_none("No one yet.", p))
        return scrolling_page(p, *parts)

    def _covenfolk(self, covenant: Covenant) -> QWidget:
        """Loyalty's four figures over its situational modifiers, the
        Household's staffing and inhabitants, and a table for each kind of
        inhabitant; choosing a figure or a line shows its working in the
        Inspector (covenfolk_ledger)."""
        p, saga, run = self.p, self.saga, self.run
        parts: list[QWidget] = [
            section(
                "Loyalty",
                p,
                self._loyalty_figures(covenant),
                text(
                    ledger.meaning_line(saga, covenant),
                    p["label"],
                    serif(HINT, italic=True),
                    wrap=True,
                ),
                self._ledger(
                    "Loyalty",
                    ["Situational Modifier", "Setting"],
                    ledger.modifier_lines(saga, covenant),
                ),
                edits={
                    "Edit": lambda: run(inhabitant_forms.loyalty_form(saga, covenant))
                },
            ),
            section(
                "Household",
                p,
                _titled(
                    "Staffing",
                    self._ledger(
                        "Staffing",
                        ["Role", "Have", "Needed", "Standing"],
                        ledger.staffing_lines(saga, covenant),
                    ),
                    p,
                ),
                _titled(
                    "Inhabitants",
                    self._ledger(
                        "Inhabitants",
                        ["Group", "People", "Points", "£ a Year"],
                        ledger.household_lines(saga, covenant),
                        footed=True,
                    ),
                    p,
                ),
                edits={
                    "Edit Inhabitants": lambda: run(
                        inhabitant_forms.population_form(saga, covenant)
                    ),
                    "Edit Miscellaneous": lambda: run(
                        inhabitant_forms.misc_form(covenant)
                    ),
                },
            ),
        ]

        def more(kind: str) -> list[RowVerb]:
            if kind not in inh.FAMILIARITY_KINDS:
                return []

            def entries() -> list:
                return covenfolk.entries_for_kind(saga, covenant, kind)

            def has(row: int) -> bool:
                return row < len(entries())

            return [
                (
                    "Recruit",
                    "add",
                    lambda row: inhabitant_forms.recruit_form(
                        saga, covenant, entries()[row]
                    ),
                    has,
                ),
                (
                    "Depart",
                    "delete",
                    lambda row: inhabitant_forms.depart_form(
                        saga, covenant, entries()[row]
                    ),
                    has,
                ),
            ]

        table = self._table(covenant)
        parts += self._every_kind(
            cvs.inhabitant_groups(saga, covenant),
            {kind: inh.KIND_TITLES[kind] for kind in INHABITANT_KINDS},
            lambda kind: table[f"section-inh-{kind}"],
            more,
        )
        parts.append(self._guests(covenant))
        return scrolling_page(p, *parts)

    def _loyalty_figures(self, covenant: Covenant) -> QWidget:
        """Base Loyalty, Modifiers, Loyalty Points and the Prevailing score
        as four small cards in a row; choosing one shows its working."""
        p = self.p
        cards = []
        figures = ledger.figures(self.saga, covenant)
        for figure in figures:
            card = ClickableCard(p, pad=8)
            number = text(figure.value, p["heading"], serif(HEADING, bold=True))
            number.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label = text(figure.caption, p["label"], serif(LABEL, caps=True))
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            card.column.addWidget(number)
            card.column.addWidget(label)
            cards.append(card)

        def choose(chosen: int) -> None:
            for i, card in enumerate(cards):
                card.set_chosen(i == chosen)
            figure = figures[chosen]
            self.inspect(f"{figure.caption}  {figure.value}", "Loyalty", figure.detail)

        for i, card in enumerate(cards):
            card.clicked = lambda i=i: choose(i)
        return card_grid(cards, len(cards))

    def _ledger(
        self,
        heading: str,
        columns: list[str],
        lines: Sequence[ledger.Line],
        *,
        footed: bool = False,
    ) -> QWidget:
        """A ledger of `lines`, its last column on the right; choosing a
        line shows its working in the Inspector under `heading`."""
        table = Table(
            columns,
            [[line.name, *line.cells] for line in lines],
            markup=True,
            stretch=0,
            footed=footed,
        )

        def show(row: int) -> None:
            if 0 <= row < len(lines):
                line = lines[row]
                self.inspect(line.name, heading, line.detail)

        return table_view(table, self.p, show)

    def _whereabouts(self, covenant: Covenant) -> list[QWidget]:
        """Where it is now, its route and this season's vis, then its
        stops, with Add, Edit, Delete and Plan Route: shown with a stop or
        a Mobile Hook."""
        if not mobile_covenants.shows(covenant):
            return []
        p, saga = self.p, self.saga
        grid = mobile_covenants.grid(saga, covenant)
        chooser = Chooser()
        summary = TextBlock(mobile_covenants.summary_text(saga, covenant), p)
        summary.setFont(serif(VALUE))
        widget = section(
            mobile_covenants.title(covenant),
            p,
            summary,
            table_view(grid.table(), p, chooser.choose)
            if grid.rows
            else empty_line(
                self._table(covenant)[WHEREABOUTS_SECTION], p, otherwise=grid.empty
            ),
            buttons=[
                *verb_buttons(
                    self._table(covenant)[WHEREABOUTS_SECTION], chooser, self.run, p
                ),
                edit_button(
                    mobile_covenants.ROUTE_TITLE,
                    p,
                    lambda: self.run(mobile_covenants.plan_route(saga, covenant)),
                    "place",
                ),
            ],
        )
        widget.setObjectName(WHEREABOUTS_SECTION)
        return [widget]

    def _guests(self, covenant: Covenant) -> QWidget:
        """The magi staying at the covenant as its guests, with Edit (their
        Stay as Guest), Open and Pay the Fee; the chosen one's terms go to
        the inspector, and a double-click opens them."""
        saga = self.saga
        grid = guest_stays.grid(saga, covenant)

        def show(row: int) -> None:
            self.inspect(
                grid.rows[row][0],
                "A guest",
                guest_stays.detail_text(saga, covenant, row),
            )

        widget = table_section(
            guest_stays.title(saga, covenant),
            grid.table(),
            self._table(covenant)[GUESTS_SECTION],
            self.p,
            self.run,
            empty=grid.empty,
            on_choose=show,
            opens=record_at(lambda: guest_stays.guests(saga, covenant)),
            more=[
                (
                    guest_stays.PAY_TITLE,
                    "vis",
                    lambda row: guest_stays.pay_form(saga, covenant, row),
                    lambda row: guest_stays.can_pay(saga, covenant, row),
                )
            ],
        )
        widget.setObjectName(GUESTS_SECTION)
        return widget

    def _groups(
        self,
        groups: Sequence[cvs.Group],
        ops: Callable[[str], SectionOps | None] = lambda _kind: None,
        more: Callable[[str], Sequence[RowVerb]] = lambda _kind: (),
        trail: Callable[[str], Sequence[QWidget]] = lambda _kind: (),
    ) -> list[QWidget]:
        """Each group's table under its title, with the buttons of its
        `ops`, `more` and `trail` (by its kind) beside the title; choosing
        a row shows its details in the inspector, and is the row they act
        on."""
        return [
            self._group(
                group, ops(group.kind), more(group.kind), trail=trail(group.kind)
            )
            for group in groups
        ]

    def _group(
        self,
        group: cvs.Group,
        ops: SectionOps | None,
        more: Sequence[RowVerb] = (),
        lead: Sequence[QWidget] = (),
        trail: Sequence[QWidget] = (),
    ) -> QWidget:
        """A table under its title; `lead` are buttons before its verbs,
        `trail` after them. A table one of whose rows names a character
        has Open, and a double-click on such a row opens them."""
        p = self.p
        chooser = Chooser()
        column = 1 if group.kind == "purchases" else 0
        more, on_open = opening(
            self.run,
            record_at(lambda: group.records) if any(group.records) else None,
            more,
        )

        def show(row: int) -> None:
            chooser.choose(row)
            if 0 <= row < len(group.details):
                keys = group.table.keys
                first = keys.index(row) if keys is not None else row
                self.inspect(
                    plain(group.table.rows[first][column]),
                    group.title.split(" (")[0],
                    group.details[row],
                )

        buttons = [
            *lead,
            *(
                verb_buttons(ops, chooser, self.run, p, more=more)
                if ops is not None
                else []
            ),
            *trail,
        ]
        if not group.table.rows:
            empty = (
                _none("None recorded.", p)
                if ops is None
                else empty_line(ops, p, otherwise="None recorded.")
            )
            return section(group.title, p, empty, buttons=buttons)
        view = table_view(group.table, p, show, on_open)
        self.tables[group.kind] = view
        return section(group.title, p, view, buttons=buttons)

    def _every_kind(
        self,
        groups: Sequence[cvs.Group],
        titles: dict[str, str],
        ops: Callable[[str], SectionOps],
        more: Callable[[str], Sequence[RowVerb]] = lambda _kind: (),
    ) -> list[QWidget]:
        """A section for every kind in `titles`, those with no rows too, so
        each can be added to."""
        by_kind = {group.kind: group for group in groups}
        return self._groups(
            [
                by_kind.get(kind)
                or cvs.Group(kind, f"{title} (0)", cvs.Table([], []), [])
                for kind, title in titles.items()
            ],
            ops,
            more,
        )

    def _labs(self, labs: Sequence[ov.LabCard]) -> QWidget:
        """The laboratories as cards, ending in a New Laboratory card."""
        p = self.p
        cards = [lab_card(figures, p, self.open_laboratory) for figures in labs]
        listed = with_new(
            cards, self.placer.new_card("Laboratories") if self.placer else None
        )
        return scrolling_page(
            p,
            chapter_title(f"Laboratories ({len(labs)})", p),
            card_grid(listed, 2) if listed else _none("No laboratories yet.", p),
        )

    def _settle_verb(
        self, covenant: Covenant, sources: Sequence[Possession | IncomeSource]
    ) -> RowVerb:
        """Settle: the contested resource at the chosen row."""
        saga = self.saga
        return (
            "Settle",
            "charter",
            lambda row: covenant_forms.settle_form(saga, covenant, sources[row]),
            lambda row: row < len(sources) and sources[row].contested,
        )

    def _harvest_verb(
        self, covenant: Covenant, sources: Sequence[Possession]
    ) -> RowVerb:
        """Harvest: the vis source at the chosen row, greyed with the reason
        while it can't be harvested now (vis_harvest)."""
        saga = self.saga

        def can(row: int) -> bool | str:
            if row >= len(sources):
                return False
            return vis_harvest.refusal(saga, sources[row]) or True

        return (
            "Harvest",
            "vis",
            lambda row: covenant_forms.harvest_form(saga, covenant, sources[row]),
            can,
        )

    def _possessions(self, covenant: Covenant) -> QWidget:
        saga = self.saga

        def more(kind: str) -> list[RowVerb]:
            if kind == "vis_source":
                sources = [
                    e.record
                    for e in pos.entries_for_kind(saga, covenant, kind)
                    if e.record is not None
                ]
                verbs = [self._settle_verb(covenant, sources)]
                if saga.harvest_vis_by_hand:
                    verbs.append(self._harvest_verb(covenant, sources))
                return verbs
            if kind == "vis_store":
                return [
                    give_verb(saga, giving.VIS, covenant, lambda: vis.held(covenant))
                ]
            if kind not in giving.GEAR_KINDS:
                return []
            return [
                give_verb(
                    saga,
                    giving.GEAR,
                    covenant,
                    lambda: [
                        e.record for e in pos.entries_for_kind(saga, covenant, kind)
                    ],
                )
            ]

        table = self._table(covenant)
        return scrolling_page(
            self.p,
            # The ships are ledger entries of their own (gui.ships).
            *(
                []
                if deeds.SHIPS in deeds.covenant_interests_off(covenant)
                else [ships_section(saga, covenant, self.p, self.run, self.inspect)]
            ),
            *self._every_kind(
                cvs.possession_groups(saga, covenant),
                {
                    kind: pos.KIND_TITLES[kind]
                    for kind in POSSESSION_KINDS
                    if kind != "ship"
                },
                lambda kind: table[f"section-pos-{kind}"],
                more,
            ),
            device_section(
                saga,
                "covenant",
                covenant.id,
                table["section-cov-devices"],
                self.p,
                self.run,
                self.inspect,
            ),
        )

    def _year_account(self, figures: cvs.Treasury, covenant: Covenant) -> list[QWidget]:
        """The year's three figures, what settling would bring, and how to
        cover a deficit Wealth can't."""
        p = self.p
        account = []
        for caption, value, colour in (
            ("Annual Income", f"{figures.income} £", p["text-success"]),
            ("Annual Expense", f"{figures.expenditure} £", p["text-error"]),
            (
                "Surplus" if figures.balance >= 0 else "Deficit",
                f"{figures.balance:+d} £",
                p["text-success"] if figures.balance >= 0 else p["text-error"],
            ),
        ):
            card = Card(p, pad=12)
            number = text(value, colour, serif(PAGE_TITLE, bold=True))
            number.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label = text(caption, p["label"], serif(LABEL, caps=True))
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            card.column.addWidget(number)
            card.column.addWidget(label)
            account.append(card)
        parts: list[QWidget] = [
            chapter_title(f"The Year's Account  ·  {self.saga.current_year}", p),
            card_grid(account, 3),
        ]
        if figures.settling:
            parts.append(
                text(figures.settling, p["label"], serif(VALUE, italic=True), wrap=True)
            )
        if figures.ways_out.rows:
            short = Card(p)
            short.column.addWidget(
                text(
                    f"£{-figures.balance - covenant.economics.wealth} "
                    "short once Wealth is spent. The book's ways out (DE pp. 195-196):",
                    p["text-error"],
                    serif(VALUE),
                    wrap=True,
                )
            )
            short.column.addWidget(table_view(figures.ways_out, p, lambda _row: None))
            parts.append(section("Covering the Deficit", p, short))
        elif figures.status:
            parts.append(text(figures.status, p["text-error"], serif(VALUE), wrap=True))
        return parts

    def _treasury(self, covenant: Covenant) -> QWidget:
        """The year's account as a ledger: what comes in against what goes
        out and the balance, the covenant's wealth, then the tables."""
        p = self.p
        saga = self.saga
        figures = cvs.treasury(saga, covenant)
        parts = self._year_account(figures, covenant)
        parts += [
            section(
                "Wealth",
                p,
                fact_grid(figures.wealth, p, 5),
                edits={"Edit": lambda: self.run(covenant_forms.wealth_form(covenant))},
                buttons=self.placer.buttons("Wealth") if self.placer else [],
            ),
            section(
                "What the Year Is Reckoned On",
                p,
                ledger_grid(figures.reckoned, p, 3),
            ),
        ]

        table = self._table(covenant)
        economics_sections = {
            "income": section_verbs.INCOME_SECTION,
            "expenditure": section_verbs.EXPENDITURE_SECTION,
            "savings": section_verbs.SAVINGS_SECTION,
        }

        def ops(kind: str) -> SectionOps:
            return table[economics_sections[kind]]

        def more(kind: str) -> list[RowVerb]:
            if kind != "income":
                return []
            sources = covenant.economics.income_sources
            verbs = [self._settle_verb(covenant, sources)]
            if menu_forms.lives_at("improve", NodeKind.COVENANT, "Income"):
                verbs.insert(
                    0,
                    (
                        "Improve",
                        "income",
                        lambda row: menu_steps.improve_form(
                            saga, sources[row], covenant
                        ),
                        lambda _row: True,
                    ),
                )
            return verbs

        def placed(kind: str) -> list[QWidget]:
            # The More actions placed at Income (Shape the Land), after its
            # own verbs; Improve is drawn as a row verb above, acting on the
            # source chosen.
            if kind != "income" or self.placer is None:
                return []
            return [
                button
                for item, button in self.placer.placed_buttons("Income")
                if item.action != "improve"
            ]

        parts += self._groups(figures.groups, ops, more, placed)
        if figures.crafts.rows:
            parts.append(
                section(
                    "Craft by Craft",
                    p,
                    table_view(figures.crafts, p, lambda _row: None),
                )
            )
        purchases = self._group(
            figures.purchases,
            covenant_forms.purchase_ops(saga, covenant),
            lead=[
                edit_button(
                    "Buy from Goods",
                    p,
                    lambda: self.run(covenant_forms.buy_from_goods(saga, covenant)),
                    "income",
                )
            ],
        )
        purchases.setObjectName(PURCHASES_SECTION)
        parts.append(purchases)
        parts.append(
            text(
                "These go onto Sundry. When the year closes each purchase is written "
                "in the Diary under Purchases & Sales, and the list starts again.",
                p["label"],
                serif(VALUE, italic=True),
                wrap=True,
            )
        )
        if covenant.land_projects:
            land = section(
                "Land Works",
                p,
                TextBlock(land_forms.land_works_text(saga, covenant), p),
            )
            land.setObjectName(land_forms.LAND_WORKS_SECTION)
            parts.append(land)
        return scrolling_page(p, *parts)

    def _manors(self, covenant: Covenant) -> QWidget:
        """The covenant's manors, kennels, mews and stables, under their
        check beside its income, as a lord's Manors chapter shows them."""
        saga = self.saga
        return KindChapters(
            saga,
            manors.manors_of(covenant),
            self.p,
            self.run,
            self._table(covenant),
            self.codex,
        ).chapter(manors.COVENANT_TAB)

    def _works(self, covenant: Covenant) -> QWidget:
        """The covenant's Hermetic Works: its Aegis of the Hearth
        (hermetic_works.py), then its Hermetic Projects and the shown one's
        tower, works and craft devices (hermetic_projects.py)."""
        saga = self.saga
        return KindChapters(
            saga,
            manors.manors_of(covenant),
            self.p,
            self.run,
            self._table(covenant),
            self.codex,
        ).chapter(hermetic_works.tab(saga, covenant))

    def _history(self, covenant: Covenant) -> QWidget:
        """Everything dated written about the covenant, in its eras
        (forms.covenant_history)."""
        saga = self.saga
        return KindChapters(
            saga,
            manors.manors_of(covenant),
            self.p,
            self.run,
            self._table(covenant),
            self.codex,
        ).chapter(covenant_history.TAB)

    def _library(self, covenant: Covenant) -> QWidget:
        """The Library, in the view last chosen (library_holding.library_view):
        the books on their shelves, or the Library by subject."""
        holder = QWidget()
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(M)

        def fill() -> None:
            clear_layout(column)
            shown = lh.library_view()
            switch = self._library_switch(shown, fill)
            parts = (
                self._by_subject(covenant, switch)
                if shown == lh.SUBJECTS
                else self._shelves(covenant, switch)
            )
            for part in parts:
                column.addWidget(part)

        fill()
        return scrolling_page(self.p, holder)

    def _library_switch(self, shown: str, then: Callable[[], None]) -> QWidget:
        """Show: Shelves or By subject, the one shown lit."""

        def show(view: str) -> Callable[[], None]:
            def flip() -> None:
                lh.remember_library_view(view)
                then()

            return flip

        return chip_row(
            "Show",
            [
                ("Shelves", shown == lh.SHELVES, show(lh.SHELVES)),
                ("By subject", shown == lh.SUBJECTS, show(lh.SUBJECTS)),
            ],
            self.p,
        )

    def _by_subject(self, covenant: Covenant, switch: QWidget) -> list[QWidget]:
        """The Library by subject, `switch` under its title: a row per
        subject (its Holding, best summa, books and research bonus);
        choosing one shows it in the inspector. Add starts a summa on the
        chosen subject; Set Up Research Library opens on it."""
        p, saga = self.p, self.saga
        found = lh.holdings(saga, covenant)
        chosen: list[lh.Holding] = []

        def choose(index: int) -> None:
            holding = found[index]
            chosen[:] = [holding]
            symbol = artwork.art_symbol(holding.name) if holding.kind == "art" else None
            self.inspect(
                holding.name,
                f"{covenant.name}'s library",
                bk.subject_detail_text(saga, holding),
                symbol,
            )

        def add() -> None:
            self.run(
                library_forms.subject_book_form(
                    saga, covenant, chosen[0] if chosen else None
                )
            )

        def research() -> None:
            start = chosen[0].name if chosen else ""
            self.run(library_forms.research_walkthrough(saga, covenant, start))

        buttons = [
            changing_button("Add", p, add, "add"),
            changing_button("Set Up Research Library", p, research, "library"),
        ]
        body: QWidget = (
            table_view(lh.subjects_table(found), p, choose)
            if found
            else _none("No summae or tractatus yet.", p)
        )
        return [
            section(
                f"Library ({len(library.books_in_covenant(saga, covenant))})",
                p,
                buttons=buttons,
            ),
            switch,
            body,
        ]

    def _shelves(self, covenant: Covenant, switch: QWidget) -> list[QWidget]:
        """The books on their shelves, a summa as tall as its level."""
        p, saga = self.p, self.saga
        books = library.books_in_covenant(saga, covenant)
        chooser = Chooser()

        def listed() -> list[Book]:
            return library.books_in_covenant(saga, covenant)

        ops = library_forms.book_ops(
            saga, listed, bk.owner_value("covenant", covenant.id)
        )

        def show(spine: cvs.Spine) -> None:
            book = spine.book
            chooser.choose(next(i for i, b in enumerate(books) if b is book))
            symbol = artwork.art_symbol(spine.art) if spine.art else None
            self.inspect(
                book.name,
                book.type + (f"  ·  {spine.subject}" if spine.subject else ""),
                bk.detail_text(saga, book),
                symbol,
            )

        parts: list[QWidget] = [
            section(
                f"Library ({len(books)})",
                p,
                *([] if books else [_none("No books yet.", p)]),
                buttons=[
                    *verb_buttons(
                        ops,
                        chooser,
                        self.run,
                        p,
                        more=[give_verb(saga, giving.BOOK, covenant, listed)],
                    ),
                    *(
                        [
                            edit_button(
                                label,
                                p,
                                lambda form=form: self.run(form(saga, listed())),
                                "library",
                            )
                            for label, form in (
                                ("Change Owner", library_forms.change_owner),
                                ("Delete Several", library_forms.delete_books),
                            )
                        ]
                        if len(books) > 1
                        else []
                    ),
                    *(self.placer.buttons("Library") if self.placer else []),
                ],
            ),
            switch,
        ]
        for title, spines in cvs.shelves(saga, covenant):
            case = shelf(spines, p, show)

            def choose_book(book_id: str, case: Bookcase = case) -> QWidget | None:
                figure = next(
                    (f for f in case.books if f.spine.book.id == book_id), None
                )
                if figure is not None:
                    show(figure.spine)
                return figure

            parts += [
                chapter_title(f"{title} ({len(spines)})", p),
                offer_rows(case, saga_index.BOOKS, choose_book),
            ]
        return parts

    def _seasons(self) -> QWidget:
        p, saga = self.p, self.saga
        people = [
            c
            for _title, group in ov.people_groups(saga, self.covenant_id)
            for c in group
        ]
        self.timeline = SeasonTimeline(
            ov.timeline(saga, people),
            p,
            lambda name, when, season: self.codex.inspect(
                name, when, season_text(season)
            ),
        )
        covenant = saga.covenant(self.covenant_id)
        plans = (
            [
                self._season_list(covenant, kind, title)
                for kind, title in seasons.SEASON_KINDS
            ]
            if covenant is not None
            else []
        )
        ahead = (
            [
                ahead_section(saga, p, self.run, self.inspect, covenant),
                # Begin Project, Travel and the hunt: Undertakings.
                undertakings_section(saga, p, self.run, covenant),
            ]
            if covenant is not None
            else []
        )
        return scrolling_page(
            p,
            *ahead,
            chapter_title(
                f"Seasons  ·  now {saga.current_season} {saga.current_year}",
                p,
                emblem=Medallion(
                    saga, saga.current_season, saga.current_year, p, radius=20, now=True
                ),
            ),
            *plans,
            legend(p),
            self.timeline,
        )

    def _season_list(self, covenant: Covenant, kind: str, title: str) -> QWidget:
        """The covenant's people of `kind` and what each has planned this
        season, with Plan, Clear and Open for the one chosen; a
        double-click opens them."""
        p, saga = self.p, self.saga
        people = seasons.covenant_people(saga, covenant, kind)
        chooser = Chooser()
        more, on_open = opening(
            self.run, record_at(lambda: seasons.covenant_people(saga, covenant, kind))
        )

        def show(index: int) -> None:
            chooser.choose(index)
            self.inspect(
                people[index].name,
                f"{saga.current_season} {saga.current_year}",
                seasons.season_info_text(
                    saga, people[index], "Click Plan to plan the season."
                ),
            )

        table = seasons.season_table(saga, covenant, kind)
        return section(
            seasons.season_title(saga, covenant, kind, title),
            p,
            table_view(table, p, show, on_open)
            if table.rows
            else _none("Nobody here.", p),
            buttons=verb_buttons(
                self._table(covenant)[f"section-cov-seasons-{kind}"],
                chooser,
                self.run,
                p,
                nouns=season_forms.COVENANT_NOUNS,
                more=more,
            ),
        )

    def _diary(self, covenant: Covenant) -> QWidget:
        """The covenant's Diary as cards, newest first, under the filter
        bar (page_lists.COVENANT_DIARY: Category, years, Season), which
        comes back as last chosen; Add, Edit, Delete, Take Up the Tale and
        Open the Story for the card clicked among those shown."""
        p = self.p
        chooser = Chooser()
        ops = self._table(covenant)[section_verbs.COVENANT_DIARY_SECTION]
        # The cards the viewer may read, by their place in the Diary.
        drawn = {entry.index: entry for entry in cvs.diary_cards(covenant.diary)}

        def draw(rows: list[int]) -> QWidget:
            if chooser.index is not None and chooser.index not in rows:
                # The entry inspected is filtered out: let go of it.
                self.inspect("Diary", "", cov_diary.info_text(covenant, None))
            cards = [self._diary_card(covenant, drawn[row]) for row in rows]
            chooser.choose(None)
            choose_cards(cards, chooser, rows=rows)
            return card_grid(cards, 2)

        bar, box = diary_list(
            pls.COVENANT_DIARY,
            pls.covenant_diary_entries(covenant.diary),
            p,
            draw,
            lambda: empty_line(ops, p, otherwise="Nothing written yet."),
        )
        self.covenant_diary_bar = bar
        return scrolling_page(
            p,
            section(
                f"Diary ({len(drawn)})",
                p,
                bar,
                box,
                buttons=verb_buttons(
                    ops,
                    chooser,
                    self.run,
                    p,
                    more=[
                        (
                            story_chapters.TAKE_UP,
                            "more",
                            lambda row: take_up_forms.command(
                                self.saga, COV_DIARY_TAB, row, covenant
                            ),
                            lambda row: take_up_forms.offered(
                                self.saga, COV_DIARY_TAB, row, covenant
                            ),
                        ),
                        (
                            take_up_forms.OPEN_STORY,
                            "story",
                            lambda row: take_up_forms.open_story(
                                self.saga, covenant, row
                            ),
                            lambda row: take_up_forms.opens_story(
                                self.saga, covenant, row
                            ),
                        ),
                    ],
                ),
            ),
        )

    def _diary_card(self, covenant: Covenant, entry: cvs.DiaryCard) -> ClickableCard:
        """A Diary line's card: when, a Story Event's status, its name, and
        its Category and amounts; clicked, the Inspector shows it."""
        p = self.p
        card = ClickableCard(p, pad=10)
        top = QHBoxLayout()
        top.addWidget(text(entry.when, p["label"], serif(HINT, italic=True)), 1)
        if entry.status:
            top.addWidget(
                badge(
                    entry.status,
                    p["text-warning"] if entry.status == "Open" else p["dim"],
                    p,
                )
            )
        card.column.addLayout(top)
        card.column.addWidget(
            text(
                entry.name or "—",
                p["foreground"],
                serif(HEADING, bold=True),
                wrap=True,
            )
        )
        details = "  ·  ".join(part for part in (entry.category, entry.amounts) if part)
        if details:
            card.column.addWidget(text(details, p["label"], wrap=True))
        card.clicked = lambda index=entry.index, name=entry.name: self.inspect(
            name, "Diary", cov_diary.info_text(covenant, index, self.saga)
        )
        return card

    def _build(self, covenant: Covenant) -> QWidget:
        p, saga = self.p, self.saga
        table, counted = Card(p), Card(p)
        table.column.addWidget(columns_text(cov_build.table_text(saga, covenant), p))
        counted.column.addWidget(
            text("What's Counted", p["heading"], heading_font(HEADING, p))
        )
        counted.column.addWidget(columns_text(cov_build.items_text(saga, covenant), p))
        return scrolling_page(
            p,
            chapter_title(cov_build.title(saga, covenant), p),
            side_by_side(table, counted, spacing=14),
        )
