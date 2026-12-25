"""The desktop's page for a creature (the saga page's Compendium
lists them as cards: pages.bestiary_part): its facts and Characteristics
over chapters for its traits, combat, powers and vis, and description and
links. What they say comes from sheets/creature.py; their buttons run
forms/creature.py."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from .. import artwork, creatures, page_summary, section_verbs
from .. import sheet_text as st
from ..forms import go_to as go_to_forms
from ..forms import secrets as secret_forms
from ..forms import virtue as virtue_forms
from ..forms import world as world_forms
from ..grids import Grid
from ..models import Creature, Saga
from ..rules import characteristics as characteristic_rules
from ..sections import (
    CREATURE_ABILITIES_SECTION,
    CREATURE_ATTACKS_SECTION,
    CREATURE_CHARACTERISTICS_SECTION,
    CREATURE_DESCRIPTION_SECTION,
    CREATURE_HEALTH_SECTION,
    CREATURE_INFO_SECTION,
    CREATURE_POWERS_SECTION,
    CREATURE_REPUTATIONS_SECTION,
    CREATURE_TRAITS_SECTION,
    CREATURE_VF_SECTION,
    CREATURE_VIS_SECTION,
)
from ..sheets import creature as crs
from .cards import edit_button
from .direct_edits import fatigue_ladder, wound_track
from .editing import (
    Chooser,
    RunRedrawn,
    empty_line,
    follower,
    run_nothing,
    section,
    verb_buttons,
)
from .figures import fact_grid
from .manage import RecordControls
from .pages import record_header
from .portrait_frame import Frame
from .record_sections import relations, secrets_chapter, table_section, trait_section
from .sections import prose
from .sheet_header import (
    SheetHeader,
    cards_for,
    characteristics_side,
    saved_on,
)
from .style.pieces import scrolling_page, serif, text
from .style.tokens import LABEL, VALUE, L, M, S
from .themes import Palette
from .widgets.codex import Codex
from .widgets.tables import table_view
from .xp_table import ability_mark, ability_view

CHAPTERS = (
    ("Traits", "character"),
    ("Combat", "combat"),
    ("Powers & Vis", "vis"),
    ("Description", "library"),
    ("Secrets", "secrets"),
)


def _none(words: str, p: Palette) -> QWidget:
    return text(words, p["dim"], serif(VALUE, italic=True), wrap=True)


class CreaturePage(QWidget):
    """A creature in the Codex layout; choosing a power or an Ability
    shows it in the inspector."""

    def __init__(
        self,
        saga: Saga,
        creature: Creature,
        p: Palette,
        run: RunRedrawn = run_nothing,
        controls: RecordControls | None = None,
    ) -> None:
        super().__init__()
        self.saga, self.creature, self.p, self.run = saga, creature, p, run
        self.ops = section_verbs.ops_of(saga, creature)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(L, M, M, S)
        outer.setSpacing(S)
        #: Laid out over the Codex's columns, and kept over them, as a
        #: character's is; the creature's symbol in the portrait's frame.
        self.header = SheetHeader(
            Frame.of_symbol(p, creatures.icon_concept(creature)),
            self._header(),
            self._characteristics_side(controls),
            cards_for(
                lambda: self.creature.characteristics,
                p,
                self._inspect_characteristic,
                characteristic_rules.captions(creature.cunning),
                saved_on(saga, creature, lambda: self.header, run),
            ),
            self.title,
        )
        outer.addWidget(self.header)
        self.codex = Codex(p, page_summary.creature(creature))
        builders = {
            "Traits": self._traits,
            "Combat": self._combat,
            "Powers & Vis": self._powers,
            "Description": self._description,
            "Secrets": lambda: secrets_chapter(saga, creature, p, run),
        }
        # Each chapter is built when first on show (Codex.add).
        for name, concept in CHAPTERS:
            if name == "Secrets":
                if secret_forms.shown(creature):
                    self.codex.add(
                        secret_forms.tab_title(creature), concept, builders[name]
                    )
                continue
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

    def _inspect_characteristic(self, name: str) -> None:
        """A clicked Characteristic card: its description and score,
        Cunning's own for a creature with Cunning."""
        creature = self.creature
        self.codex.inspect(
            *characteristic_rules.inspected(
                name,
                getattr(creature.characteristics, name),
                cunning=creature.cunning,
            )
        )

    def _edit(self, section_id: str) -> Callable[[], None] | None:
        """The section's Edit, or None for a seat that may not change the
        creature (section_verbs.ops_of gives it no verbs)."""
        edit = self.ops[section_id].edit
        if edit is None:
            return None
        return lambda: self.run(edit(0))

    def _edits(self, section_id: str) -> dict[str, Callable[[], None]]:
        """The section's Edit button, or none (_edit)."""
        edit = self._edit(section_id)
        return {} if edit is None else {"Edit": edit}

    def _characteristics_side(self, controls: RecordControls | None) -> QWidget:
        """At the end of the name's row: the cards' Characteristics button
        (the form for Characteristics and Soak) where the creature may be
        changed, and the bookmark."""
        edit = self._edit(CREATURE_CHARACTERISTICS_SECTION)
        self.characteristics_edit = (
            None if edit is None else edit_button("Characteristics", self.p, edit)
        )
        if self.characteristics_edit is not None:
            self.characteristics_edit.setToolTip("Edit Characteristics")
        return characteristics_side(
            self.characteristics_edit,
            controls.bookmark(self.p) if controls else None,
        )

    def _header(self) -> QWidget:
        """The name and subtitle with the creature's Edit button, over its
        facts."""
        p, c = self.p, self.creature
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        row = QHBoxLayout()
        named = record_header(c.name, crs.subtitle(c), p)
        self.title = named.title
        row.addWidget(named, 1)
        edit = self._edit(CREATURE_INFO_SECTION)
        if edit is not None:
            button = edit_button("Edit", p, edit)
            button.setToolTip("Edit Creature")
            row.addWidget(button, 0, Qt.AlignmentFlag.AlignTop)
        column.addLayout(row)
        column.addWidget(
            fact_grid(crs.facts(self.saga, c), p, 4, follow=follower(self.run))
        )
        return box

    def _grid(
        self,
        title: str,
        grid: Grid,
        section_id: str,
        inspect: Callable[[int], None] | None = None,
    ) -> QWidget:
        """`grid` as a table under `title`, with its section's Add, Edit
        and Delete acting on the row chosen."""
        p = self.p
        chooser = Chooser()

        def choose(row: int) -> None:
            chooser.choose(row)
            if inspect is not None:
                inspect(row)

        ops = self.ops[section_id]
        body = (
            table_view(grid.table(), p, choose)
            if grid.rows
            else empty_line(ops, p, otherwise=grid.empty)
        )
        buttons = verb_buttons(ops, chooser, self.run, p)
        return section(title, p, body, buttons=buttons)

    def _traits(self) -> QWidget:
        p, c = self.p, self.creature
        chooser = Chooser()
        vf_grid = Grid(
            ["Virtue, Flaw or Quality"],
            [[virtue_forms.vf_name(c, i)] for i in range(len(c.virtues_flaws))],
            list(range(len(c.virtues_flaws))),
            "None yet.",
        )
        vf_body = (
            table_view(vf_grid.table(), p, chooser.choose)
            if c.virtues_flaws
            else empty_line(self.ops[CREATURE_VF_SECTION], p)
        )
        abilities_chooser = Chooser()

        def show(index: object) -> None:
            assert isinstance(index, int)
            abilities_chooser.choose(index)
            ability = c.abilities[index]
            specialty = f"  ·  {ability.specialty}" if ability.specialty else ""
            self.codex.inspect(
                ability.name,
                f"{ability.category} Ability{specialty}",
                # A creature's sheet has no Read in full: the whole text.
                st.ability_info_text(c.abilities, index, c.virtues_flaws, None),
                ability_mark(ability.name, ability.category, p),
            )

        abilities = (
            ability_view(crs.ability_table(c), p, show)
            if c.abilities
            else empty_line(self.ops[CREATURE_ABILITIES_SECTION], p)
        )
        nature = crs.nature_facts(self.saga, c)
        return scrolling_page(
            p,
            section(
                "Characteristics",
                p,
                fact_grid(crs.combat_facts(c), p, 2),
                edits=self._edits(CREATURE_CHARACTERISTICS_SECTION),
            ),
            # The books' notes on its kind: too long for the header.
            *([section("Nature", p, fact_grid(nature, p, 1))] if nature else []),
            section(
                f"Virtues, Flaws and Qualities ({len(c.virtues_flaws)})",
                p,
                vf_body,
                buttons=verb_buttons(
                    self.ops[CREATURE_VF_SECTION], chooser, self.run, p
                ),
            ),
            trait_section(
                "Personality Traits",
                c.personality_traits,
                self.ops[CREATURE_TRAITS_SECTION],
                p,
                self.run,
            ),
            trait_section(
                "Reputations",
                c.reputations,
                self.ops[CREATURE_REPUTATIONS_SECTION],
                p,
                self.run,
            ),
            section(
                f"Abilities ({len(c.abilities)})",
                p,
                abilities,
                buttons=verb_buttons(
                    self.ops[CREATURE_ABILITIES_SECTION],
                    abilities_chooser,
                    self.run,
                    p,
                ),
            ),
        )

    def _combat(self) -> QWidget:
        p, c = self.p, self.creature
        # Its Health figures take clicks where its Health Edit is offered.
        editable = self._edit(CREATURE_HEALTH_SECTION) is not None
        return scrolling_page(
            p,
            self._grid(
                f"Combat ({len(c.attacks)})",
                crs.attacks_grid(c),
                CREATURE_ATTACKS_SECTION,
            ),
            section(
                "Health",
                p,
                (
                    wound_track(
                        c, crs.wound_track(c), p, self.run, editable=editable, when=None
                    )
                    if c.can_be_wounded
                    else _none(crs.wounds_text(c).capitalize() + ".", p)
                ),
                text("Fatigue", p["heading"], serif(LABEL, italic=True)),
                (
                    fatigue_ladder(
                        c, crs.fatigue_track(c), p, self.run, editable=editable
                    )
                    if c.tires
                    else _none(crs.fatigue_levels_text(c).capitalize() + ".", p)
                ),
                fact_grid(crs.combat_facts(c)[1:], p, 2),
                edits=self._edits(CREATURE_HEALTH_SECTION),
            ),
        )

    def _powers(self) -> QWidget:
        p, c = self.p, self.creature

        def inspect(row: int) -> None:
            power = c.powers[row]
            symbol = artwork.art_symbol(power.form) if power.form else None
            self.codex.inspect(
                power.name,
                f"Penetration {creatures.penetration(c, power)}",
                crs.power_text(c, row),
                symbol,
            )

        vis = Grid(
            ["Vis in its body"],
            [[creatures.vis_text(v)] for v in c.vis],
            list(range(len(c.vis))),
            "No vis in its body.",
        )
        return scrolling_page(
            p,
            self._grid(
                f"Powers ({len(c.powers)})",
                crs.powers_grid(c),
                CREATURE_POWERS_SECTION,
                inspect,
            ),
            self._grid("Vis in its body", vis, CREATURE_VIS_SECTION),
        )

    def _description(self) -> QWidget:
        p, c = self.p, self.creature
        parts: list[QWidget] = []
        for label, value in (
            ("Appearance", c.appearance),
            ("Equipment", c.equipment),
            ("Notes", c.notes),
        ):
            if value.strip():
                parts.append(text(label, p["heading"], serif(LABEL, italic=True)))
                parts.append(prose(value.strip(), p, initial=False))
        return scrolling_page(
            p,
            section(
                "Description",
                p,
                *(parts or [_none("Nothing written yet.", p)]),
                edits=self._edits(CREATURE_DESCRIPTION_SECTION),
            ),
            *relations(self.saga, c, p, self.run, links=False),
            table_section(
                f"Links ({len(c.links)})",
                world_forms.link_table(self.saga, c),
                self.ops[world_forms.LINKS_SECTION],
                p,
                self.run,
                empty="No links.",
                opens=lambda row: go_to_forms.link_record(self.saga, c, row),
            ),
        )
