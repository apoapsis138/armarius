"""The desktop familiar page in the Codex layout: a header
with the name, whose familiar it is, its Size, Soak and Magic Resistance
and its Magic Might as a seal, over its Characteristics; then chapters
for its bond and Cords (each in its metal), Virtues and Flaws, combat and health, Abilities
and Bond Powers, with the inspector beside them.

What it says comes from the shared core (sheets/familiar.py and
familiars.py), and its Edit, Add
and Delete buttons run the core's forms (forms/familiar.py and
forms/trait.py).
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from .. import artwork, page_summary, seat, section_verbs
from .. import familiars as fam
from .. import sheet_text as st
from ..commands import SectionOps
from ..forms import familiar as ff
from ..forms import trait_roll as trait_roll_forms
from ..markup import plural
from ..models import Familiar, Saga
from ..rules import characteristics as characteristic_rules
from ..sheets import familiar as fs
from .cards import ClickableCard, edit_button
from .direct_edits import fatigue_ladder, wound_track
from .editing import (
    Chooser,
    RunRedrawn,
    choose_cards,
    empty_line,
    run_nothing,
    section,
    verb_buttons,
)
from .figures import CordFigure, Seal, fact_grid
from .manage import RecordControls
from .pages import card_grid, card_title, symbol_label
from .portrait_frame import Frame
from .record_sections import read_in_full_button, trait_section
from .sheet_header import (
    SheetHeader,
    cards_for,
    characteristics_side,
    saved_on,
)
from .sheet_parts import side_by_side
from .style.pieces import Card, NameTitle, badge, mix, scrolling_page, serif, text
from .style.tokens import HEADING, LABEL, VALUE, L, M, S
from .themes import Palette
from .widgets.buttons import changing_button
from .widgets.codex import Codex
from .widgets.inspector import Symbol
from .widgets.tables import cells_table
from .xp_table import ability_mark, ability_view

CHAPTERS = (
    ("Identity & Cords", "familiar"),
    ("Virtues & Flaws", "magic"),
    ("Combat & Health", "combat"),
    ("Abilities", "library"),
    ("Bond Powers", "enchanted_item"),
)
from .virtue_cards import vf_card


class FamiliarPage(QWidget):
    """A familiar in the Codex layout; choosing anything shows it in the
    inspector."""

    def __init__(
        self,
        saga: Saga,
        familiar: Familiar,
        p: Palette,
        run: RunRedrawn = run_nothing,
        controls: RecordControls | None = None,
    ) -> None:
        super().__init__()
        self.saga, self.familiar, self.p = saga, familiar, p
        self.run = run
        self.edits = ff.edits(familiar)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(L, M, M, S)
        outer.setSpacing(S)
        #: Laid out over the Codex's columns, and kept over them, as a
        #: character's is.
        self.header = SheetHeader(
            Frame.of_symbol(p, "familiar"),
            self._header(),
            self._characteristics_side(controls),
            cards_for(
                lambda: self.familiar.characteristics,
                p,
                lambda name: self.inspect(
                    *characteristic_rules.inspected(
                        name,
                        getattr(self.familiar.characteristics, name),
                        cunning=self.familiar.cunning,
                    )
                ),
                characteristic_rules.captions(self.familiar.cunning),
                edit=saved_on(saga, familiar, lambda: self.header, run),
            ),
            self.title,
        )
        outer.addWidget(self.header)
        self.codex = Codex(p, page_summary.familiar(familiar))
        self.inspector = self.codex.inspector
        builders = {
            "Identity & Cords": self._identity,
            "Virtues & Flaws": self._virtues_flaws,
            "Combat & Health": self._combat,
            "Abilities": self._abilities,
            "Bond Powers": self._powers,
        }
        # Each chapter is built when first on show (Codex.add).
        for name, concept in CHAPTERS:
            self.codex.add(name, concept, builders[name])
        if controls is not None:
            manage = controls
            self.codex.add(
                "Manage",
                "manage",
                lambda: manage.chapter(p, display=[self.header.switch(p)]),
            )
        outer.addWidget(self.codex, 1)
        self.header.follow(self.codex)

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

    def _table(self) -> dict[str, SectionOps]:
        """The core's Add, Edit and Delete for each of the sheet's sections,
        built once for the page being drawn."""
        return section_verbs.ops_of(self.saga, self.familiar)

    def _edit(self, *names: str, label: str = "Edit") -> dict[str, Callable[[], None]]:
        """Edit buttons for the forms `names`: one called `label`, or one
        per form named for it."""
        return {
            (label if len(names) == 1 else name): (
                lambda form=self.edits[name]: self.run(form)
            )
            for name in names
        }

    # Above the chapters

    def _characteristics_side(self, controls: RecordControls | None) -> QWidget:
        """At the end of the name's row: the cards' Characteristics button
        (the form for Characteristics and Soak), and the bookmark."""
        form = self.edits["Characteristics"]
        self.characteristics_edit = changing_button(
            "Characteristics", self.p, lambda: self.run(form)
        )
        self.characteristics_edit.setToolTip(form.title)
        return characteristics_side(
            self.characteristics_edit,
            controls.bookmark(self.p) if controls else None,
        )

    def _header(self) -> QWidget:
        """The name and whose familiar it is, its facts, its Magic Might as
        a seal, and its Edit button."""
        p, f = self.p, self.familiar
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(M)
        self.title = NameTitle(
            f.name or "(unnamed)", fs.subtitle(self.saga, f), p, cuts=True
        )
        row.addWidget(self.title, 1, Qt.AlignmentFlag.AlignTop)
        row.addWidget(fact_grid(fs.header_facts(f), p, 2))
        row.addSpacing(10)
        pool = fs.might_pool(f)
        row.addWidget(
            Seal(
                str(f.magic_might),
                "Magic Might",
                p["realm-Magic"],
                f"Magic Might {f.magic_might}" + (f": {pool}" if pool else ""),
                p,
            )
        )
        form = self.edits["Familiar"]
        edit = changing_button("Edit", p, lambda: self.run(form))
        edit.setToolTip(form.title)
        row.addWidget(edit, 0, Qt.AlignmentFlag.AlignTop)
        return box

    # Chapters

    def _identity(self) -> QWidget:
        """How the bond was made, its three Cords, and the familiar's
        Personality Traits and Reputations."""
        p, f = self.p, self.familiar
        cords = []
        for cord in fs.cords(f):
            metal = p[f"cord-{cord.name.split()[0].lower()}"]
            card = Card(p, pad=10, edge=metal)
            top = QHBoxLayout()
            top.addWidget(text(cord.name, p["foreground"], serif(HEADING, bold=True)))
            top.addStretch(1)
            top.addWidget(
                text(
                    f"+{cord.score}",
                    mix(metal, p["foreground"], 0.3).name(),
                    serif(HEADING, bold=True),
                )
            )
            card.column.addLayout(top)
            card.column.addWidget(CordFigure(cord.score, metal, p))
            card.column.addWidget(text(cord.effect, p["label"], wrap=True))
            card.column.addStretch(1)
            card.column.addWidget(
                text(plural(cord.cost, "point"), p["dim"], serif(LABEL, caps=True))
            )
            cords.append(card)
        table = self._table()
        return scrolling_page(
            p,
            section(
                "The Bond",
                p,
                fact_grid(fs.binding_facts(f), p, 4),
                edits=self._edit("Binding & Cords"),
            ),
            section("Cords", p, card_grid(cords, 3)),
            # One above the other: side by side, their buttons would make
            # the chapter wider than the space beside the inspector.
            trait_section(
                "Personality Traits",
                f.personality_traits,
                table[section_verbs.FAMILIAR_TRAITS_SECTION],
                p,
                self.run,
                [
                    edit_button(
                        "Roll",
                        p,
                        lambda: self.run(trait_roll_forms.roll_form(self.saga, f)),
                    )
                ],
            ),
            trait_section(
                "Reputations",
                f.reputations,
                table[section_verbs.FAMILIAR_REPUTATIONS_SECTION],
                p,
                self.run,
            ),
        )

    def _virtues_flaws(self) -> QWidget:
        p, f = self.p, self.familiar
        columns = []
        table = self._table()
        section_of_side = {
            side: section_id
            for section_id, side in section_verbs.VIRTUE_FLAW_SIDES[Familiar].items()
        }
        for side, tone in (("Virtue", "text-success"), ("Flaw", "text-error")):
            column = QWidget()
            stack = QVBoxLayout(column)
            stack.setContentsMargins(0, 0, 0, 0)
            stack.setSpacing(S)
            points = fs.vf_points(f, side)
            chooser = Chooser()
            cards = [
                vf_card(
                    card,
                    p[tone],
                    p,
                    lambda card=card, where=section_of_side[side]: self.inspect(
                        card.name,
                        f"{card.tier}  ·  {card.category}",
                        fam.vf_info_text(f, card.index),
                        extra=read_in_full_button(f, where, card.index, p, self.run),
                    ),
                )
                for card in fs.vf_cards(f, side)
            ]
            choose_cards(cards, chooser, self.inspector.shown)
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
        return scrolling_page(p, side_by_side(*columns, spacing=18))

    def _combat(self) -> QWidget:
        """The wounds it has on its Size's Damage Table, its Fatigue, and
        its natural weapons."""
        p, f = self.p, self.familiar
        weapons = fs.natural_weapons(f)
        chooser = Chooser()

        def choose(row: int) -> None:
            chooser.choose(row)
            self.inspect(
                weapons.rows[row][0],
                "Natural Weapon",
                fam.natural_weapon_info_text(f, row),
            )

        self.weapons = cells_table(weapons.columns, weapons.rows, p, choose)
        return scrolling_page(
            p,
            section(
                "Health",
                p,
                wound_track(
                    f,
                    fs.wound_track(f),
                    p,
                    self.run,
                    editable=not seat.read_only(),
                    when=None,
                ),
                text("Fatigue", p["heading"], serif(LABEL, italic=True)),
                fatigue_ladder(
                    f, fs.fatigue_track(f), p, self.run, editable=not seat.read_only()
                ),
                fact_grid(fs.health_facts(f), p, 4),
                edits=self._edit("Wounds", label="Wounds"),
            ),
            section(
                f"Natural Weapons & Attacks ({len(f.natural_weapons)})",
                p,
                self.weapons
                if f.natural_weapons
                else empty_line(
                    self._table()[section_verbs.FAMILIAR_WEAPONS_SECTION], p
                ),
                buttons=verb_buttons(
                    self._table()[section_verbs.FAMILIAR_WEAPONS_SECTION],
                    chooser,
                    self.run,
                    p,
                ),
            ),
        )

    def _abilities(self) -> QWidget:
        p, f = self.p, self.familiar
        chooser = Chooser()

        def show(index: object) -> None:
            assert isinstance(index, int)
            chooser.choose(index)
            ability = f.abilities[index]
            specialty = f"  ·  {ability.specialty}" if ability.specialty else ""
            self.inspect(
                ability.name,
                f"{ability.category} Ability{specialty}",
                st.ability_info_text(f.abilities, index, f.virtues_flaws),
                ability_mark(ability.name, ability.category, p),
                extra=read_in_full_button(
                    f, section_verbs.FAMILIAR_ABILITIES_SECTION, index, p, self.run
                ),
            )

        self.ability_table = ability_view(fs.ability_table(f), p, show)
        return scrolling_page(
            p,
            section(
                f"Abilities ({len(f.abilities)})",
                p,
                text(
                    "Shares its magus's Language scores.",
                    p["label"],
                    serif(VALUE, italic=True),
                ),
                self.ability_table,
                buttons=verb_buttons(
                    self._table()[section_verbs.FAMILIAR_ABILITIES_SECTION],
                    chooser,
                    self.run,
                    p,
                ),
            ),
        )

    def _powers(self) -> QWidget:
        """Each Bond Power as a card with its Form's symbol."""
        p, f = self.p, self.familiar
        cards = []
        for power in fs.bond_power_cards(f):
            form = artwork.art_symbol(power.form) if power.form else None
            card = ClickableCard(p, pad=12)
            card_title(
                card,
                power.name,
                power.arts or "No Arts set",
                p,
                symbol_label(form, p, 36)
                if form
                else symbol_label(artwork.icon("enchanted_item"), p, 32),
            )
            figures = QHBoxLayout()
            figures.addWidget(badge(f"Level {power.level}", p["mark"], p))
            figures.addWidget(
                text(
                    f"{power.uses}  ·  Penetration {power.penetration}",
                    p["label"],
                )
            )
            figures.addStretch(1)
            card.column.addLayout(figures)
            card.clicked = (
                lambda index=power.index, name=power.name, arts=(power.arts): (
                    self.inspect(
                        name,
                        arts,
                        fam.bond_power_info_text(f, index),
                        artwork.art_symbol(f.bond_powers[index].form)
                        if f.bond_powers[index].form
                        else None,
                    )
                )
            )
            cards.append(card)
        chooser = Chooser()
        choose_cards(cards, chooser)
        return scrolling_page(
            p,
            section(
                f"Bond Powers ({len(cards)})",
                p,
                card_grid(cards, 2)
                if cards
                else empty_line(
                    self._table()[section_verbs.FAMILIAR_POWERS_SECTION], p
                ),
                buttons=verb_buttons(
                    self._table()[section_verbs.FAMILIAR_POWERS_SECTION],
                    chooser,
                    self.run,
                    p,
                ),
            ),
        )
