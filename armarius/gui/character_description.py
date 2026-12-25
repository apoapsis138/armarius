"""The Character sheet's Description chapter: who the character is, their
Hermetic Background, traits, health and aging."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import lab_texts as lt
from .. import lineage as lineages
from .. import (
    marriages,
    seat,
    section_verbs,
    world,
)
from ..actions import NodeKind
from ..commands import Form
from ..forms import character as cf
from ..forms import condition as condition_forms
from ..forms import constant_effect as constant_forms
from ..forms import covers as cover_forms
from ..forms import heartbeast as heartbeast_forms
from ..forms import menu as menu_forms
from ..forms import menu_steps
from ..forms import notes_goals as goal_forms
from ..forms import proxy as proxy_forms
from ..forms import virtue_states as state_forms
from ..rules import body, conditions
from ..sections import (
    CONDITIONS_SECTION,
    CONSTANT_EFFECTS_SECTION,
    NOTES_SECTION,
    PROXY_SECTION,
)
from ..sheets import character as cs
from ..sheets import familiar as fs
from ..tables import Table
from .cards import edit_button
from .direct_edits import fatigue_ladder, wound_track
from .editing import (
    Chooser,
    RowVerb,
    section,
    verb_buttons,
)
from .figures import (
    fact_grid,
    prose,
)
from .pages import card_grid, familiar_card
from .record_sections import (
    connections_section,
    relations,
    table_section,
    trait_section,
)
from .sheet_parts import TextBlock, subheading
from .style.pieces import (
    own_sheet,
    scrolling_page,
    serif,
    text,
)
from .style.tokens import VALUE
from .themes import Palette
from .widgets.buttons import changing_button
from .widgets.tables import table_view


class Description:
    """The Description chapter, mixed into the page (CharacterSheet), whose saga,
    character, palette and inspector it draws with."""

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
                subheading("Appearance", p),
                prose(c.description.physical_description, p, initial=False),
                subheading("Biography", p),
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
            subheading("Fatigue", p),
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
