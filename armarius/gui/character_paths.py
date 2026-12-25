"""The Character sheet's chapters for a tradition or a mystery path: a
tradition's Arts and Abilities, a heartbeast and the shape taken, and The
Enigma."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtWidgets import (
    QVBoxLayout,
    QWidget,
)

from .. import (
    seat,
    section_verbs,
    tradition_text,
    traditions,
)
from ..commands import Command
from ..forms import criamon as criamon_forms
from ..forms import heartbeast as heartbeast_forms
from ..forms import sheet_roll as sheet_roll_forms
from ..forms import virtue_states as state_forms
from ..models import (
    IN_HEARTBEAST,
    Character,
    Saga,
    TraditionDef,
)
from ..references import Fact
from ..rules import bjornaer as bj
from ..sections import (
    REFINEMENTS_SECTION,
    STIGMATA_SECTION,
)
from ..sheets import character as cs
from .cards import ClickableCard, edit_button
from .church import ledger as church_ledger
from .editing import (
    Chooser,
    empty_line,
    section,
    verb_buttons,
)
from .figures import (
    fact_grid,
    prose,
)
from .markup_html import plain
from .pages import card_grid, card_title
from .sheet_parts import TextBlock, subheading
from .state_banner import Filling, StateBanner, TakeShapeBanner
from .style.pieces import (
    scrolling_page,
    serif,
    text,
)
from .style.tokens import HINT, VALUE
from .themes import Palette
from .widgets.buttons import changing_button
from .widgets.decks import NewCard
from .widgets.tables import table_view
from .xp_table import ability_view


class Paths:
    """These chapters and the state band, mixed into the page (CharacterSheet),
    whose saga, character, palette and inspector they draw with."""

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
            casting.append(subheading(part.title, p))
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

    def _criamon(self) -> QWidget:
        return _criamon_chapter(
            self.saga, self.character, self.p, self.run, self.inspect
        )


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
