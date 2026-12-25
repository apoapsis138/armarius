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

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QImage,
    QMouseEvent,
    QPixmap,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import (
    artwork,
    deeds,
    page_summary,
    picture_files,
    portraits,
    seat,
    section_verbs,
    traditions,
    viewing,
)
from .. import sheet_text as st
from ..commands import Command, Form, SectionOps
from ..forms import character as cf
from ..forms import menu as menu_forms
from ..forms import religion as religion_forms
from ..forms import secrets as secret_forms
from ..forms import sheet_roll as sheet_roll_forms
from ..markup import plural
from ..models import (
    LINE,
    Character,
    Saga,
)
from ..models.definitions import ROLL_CHARACTERISTICS
from ..picture_files import PictureSource
from ..rules import aging as aging_rules
from ..rules import bjornaer as bj
from ..rules import characteristics as characteristic_rules
from ..rules import criamon as criamon_rules
from ..sheets import character as cs
from ..sheets import laboratory as labs_sheet
from . import pictures
from .cards import ClickableCard, edit_button
from .character_chapters import LaterChapters
from .character_description import Description
from .character_magic import HermeticMagic
from .character_paths import Paths
from .character_supplements import SupplementChapters
from .editing import (
    Chooser,
    RunRedrawn,
    choose_cards,
    empty_line,
    run_nothing,
    section,
    verb_buttons,
)
from .figures import (
    Dial,
)
from .manage import RecordControls
from .menus import Placer
from .record_sections import read_in_full_button, secrets_chapter, vf_card
from .sheet_header import (
    Frame,
    SheetHeader,
    cards_for,
    characteristics_side,
    saved_on,
)
from .sheet_parts import PointsLine, side_by_side
from .style.pieces import (
    STATUS,
    NameTitle,
    pill,
    scrolling_page,
    serif,
    text,
)
from .style.tokens import HEADING, LABEL, XS, L, M, S
from .themes import Palette
from .widgets.buttons import changing_button
from .widgets.codex import Codex
from .widgets.decks import Pips
from .widgets.inspector import Symbol
from .widgets.layouts import FlowBlock, WrapBeforeCut
from .xp_table import ability_mark, ability_view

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


class CharacterSheet(
    HermeticMagic,
    Description,
    LaterChapters,
    Paths,
    SupplementChapters,
    QWidget,
):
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

    def _placed(self, section_name: str) -> list[QWidget]:
        """The More menu's buttons placed beside `section_name`."""
        return list(self.placer.buttons(section_name)) if self.placer else []

    def _table(self) -> dict[str, SectionOps]:
        """The core's Add, Edit and Delete for each of the sheet's sections,
        built once for the page being drawn."""
        return section_verbs.ops_of(self.saga, self.character)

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
