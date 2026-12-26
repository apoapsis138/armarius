"""The Character sheet: the portrait, the name and the Characteristics as
cards over a Codex, whose chapters list what the port hands over and whose Inspector shows
whatever was last chosen.

The page only draws what it is handed. Its chapters are a Strategy kept as a
plain dict (`CHAPTERS`), each on the rail only while one of its sections was
handed over, so a sheet a viewer may read part of has a chapter for each part.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import cache, partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..artwork import Concept, art_symbol
from ..port import Act, Entry, PortraitEdits, SectionView, SheetView
from ..records import SagaInfo
from .acts import table_section
from .character_magic import SpellsListing, magic_parts
from .characteristic_cards import (
    CharacterHeader,
    CharacteristicCards,
    Edits,
    ModeToggle,
    confidence_box,
    header_buttons,
    layout_switch,
)
from .description_chapter import (
    PARTS,
    On,
    description_parts,
    known_parts,
    secrets_parts,
)
from .picks import Pick, Picks, Shown, mark_among
from .pictures import PortraitSource, why_not_drawn
from .places import at
from .portrait_frame import Frame
from .season_panel import SeasonPanel
from .style.pieces import chapter_title, scrolling_page, serif, text
from .style.tokens import HEADING, L, M, S
from .themes import Palette
from .virtue_cards import virtue_parts
from .widgets import Codex, Symbol
from .widgets.inspector import Manner
from .widgets.ledgers import mark_key
from .xp_table import ability_mark, ability_view


class CharacterSheet(QWidget):
    """One character's sheet. Drawn again after a change, it is given the page
    `before` it, and starts with the same entry chosen and the spells listed
    as they were."""

    def __init__(
        self,
        sheet: SheetView,
        info: SagaInfo,
        p: Palette,
        move: Callable[[SheetView], None],
        ask: Callable[[Act], object],
        choose: Callable[[PortraitEdits], None],
        make: Callable[[str], None],
        read: PortraitSource,
        before: QWidget | None = None,
    ) -> None:
        """`move` has them moved between In Creation and In Play, `ask` makes a
        change they were handed, `choose` has their portrait changed, `make`
        opens the Creation Worksheet of the character with that id, and `read`
        reads their portrait."""
        super().__init__()
        self.sheet, self.p, self.ask = sheet, p, ask
        self.sections = {section.key: section for section in sheet.sections}
        read = cache(read)
        frame = Frame.of_person(p, sheet.portrait, sheet.house, read)
        if sheet.portraits is not None:
            frame.offer(partial(choose, sheet.portraits))
        self.codex = Codex(p, sheet.summary, _cant_draw(frame, sheet, read))
        self.codex.set_foot(SeasonPanel(info, p))
        entries = {
            Pick(section.key, entry.key): entry
            for section in sheet.sections
            for entry in section.entries
        }
        self.picks = Picks(self.codex, entries, _shown(self.sections, p))
        self.spells = SpellsListing()
        same = before if isinstance(before, CharacterSheet) else None
        if same is not None and same.sheet.id != sheet.id:
            same = None
        if same is not None:
            self.spells = same.spells
            if (chosen := same.picks.chosen) is not None:
                self.picks.choose(*chosen, quietly=True)

        for title, chapter in CHAPTERS.items():
            if any(key in self.sections for key in chapter.sections):
                self._add(title, chapter.icon, partial(chapter.parts, self))

        self.header = CharacterHeader(
            sheet.name,
            sheet.subtitle,
            p,
            frame,
            confidence_box(sheet.confidence, p) if sheet.confidence else None,
            ModeToggle(sheet, p, move, make),
            header_buttons(sheet.acts, p, ask),
            cards := self._cards(),
            self.codex,
        )
        if same and cards is not None and same.header.cards is not None:
            cards.carry_on_from(same.header.cards)
        column = QVBoxLayout(self)
        column.setContentsMargins(L, M, M, S)
        column.setSpacing(S)
        column.addWidget(self.header)
        column.addWidget(self.codex, 1)

    def _add(
        self, title: str, icon: Concept, parts: Callable[[], list[QWidget]]
    ) -> None:
        self.codex.add(title, icon, lambda: scrolling_page(self.p, *parts()))

    def _cards(self) -> CharacteristicCards | None:
        section = self.sections.get("characteristics")
        if section is None:
            return None
        scores, say = self.sheet.scores, self.codex.inspector.say_under
        edits = Edits(scores=scores, ask=self.ask, say=say) if scores else None
        choose = self.picks.chooser(section.key)
        cards = CharacteristicCards(section, self.p, choose, edits)
        self.picks.listed(section.key, mark_among(cards.cards))
        return cards

    def set_compact(self, compact: bool) -> None:
        """Take less height, for a short window."""
        self.header.set_compact(compact)
        self.codex.set_compact(compact)


def _cant_draw(frame: Frame, sheet: SheetView, read: PortraitSource) -> str:
    """What is said of a portrait that can't be drawn, and why for whoever may
    choose another; empty if it can."""
    if not frame.broken:
        return ""
    if sheet.portraits is None:
        return "The portrait can't be drawn."
    try:
        why = why_not_drawn(read(sheet.portrait))
    except OSError as error:
        why = f"{error.strerror}."
    return (
        f"The portrait can't be drawn: {why[:1].lower()}{why[1:]} "
        "Click the portrait to choose another."
    )


def _shown(sections: dict[str, SectionView], p: Palette) -> dict[str, Shown]:
    """How the Inspector shows the entries of each section."""
    abilities = sections.get("abilities")
    types = {g.key: g.title for g in abilities.groups} if abilities else {}

    def ability(entry: Entry) -> Symbol:
        kind = types.get(entry.group)
        return ability_mark(entry.cells[0], kind, p) if kind else None

    def art(entry: Entry) -> Symbol:
        return art_symbol(entry.art) if entry.art else None

    bought = Manner(bold=True, together=2, source="none")
    plain = Shown(manner=Manner(bold=True))
    return {
        "personality_traits": plain,
        "reputations": plain,
        "characteristics": Shown(manner=Manner(bold=True, source="aside")),
        "abilities": Shown(manner=bought, symbol=ability),
        "virtues_and_flaws": plain,
        "arts": Shown(manner=bought, symbol=art),
        "casting_scores": Shown(manner=Manner(bold=True, total_last=True), symbol=art),
        "spells": Shown(manner=Manner(bold=True), symbol=art),
        "secrets": Shown(shows=False),
    }


def _on(page: CharacterSheet) -> On:
    return On(p=page.p, picks=page.picks, ask=page.ask)


def _description(page: CharacterSheet) -> list[QWidget]:
    return description_parts(page.sheet, page.sections, _on(page))


def _abilities(page: CharacterSheet) -> list[QWidget]:
    section, picks = page.sections["abilities"], page.picks
    table = ability_view(
        section, page.p, picks.chooser(section.key), f"{page.sheet.id}:Abilities"
    )
    picks.listed(section.key, partial(mark_key, table))
    title = f"{section.title} ({len(section.entries)})"
    shown = at(table, section.key)
    return [table_section(section, page.p, picks, page.ask, shown, title=title)]


def _virtues_and_flaws(page: CharacterSheet) -> list[QWidget]:
    listed = page.sections["virtues_and_flaws"]
    return virtue_parts(listed, page.p, page.picks, page.ask)


def _hermetic_magic(page: CharacterSheet) -> list[QWidget]:
    return magic_parts(
        page.sections, page.p, page.picks, page.ask, page.sheet.id, page.spells
    )


def _secrets(page: CharacterSheet) -> list[QWidget]:
    return secrets_parts(page.sections["secrets"], _on(page))


def _known(page: CharacterSheet) -> list[QWidget]:
    return known_parts(page.sections["known_secrets"], page.p)


def _manage(page: CharacterSheet) -> list[QWidget]:
    p = page.p
    display = text("Display", p["heading"], serif(HEADING, caps=True))
    display.setAlignment(Qt.AlignmentFlag.AlignLeft)
    return [chapter_title("Manage", p), display, layout_switch(p, page.header.lay)]


@dataclass(frozen=True, slots=True, kw_only=True)
class Chapter:
    """A chapter of the sheet: its icon on the rail, the sections it is about
    and what draws the parts of it."""

    icon: Concept
    sections: tuple[str, ...]
    parts: Callable[[CharacterSheet], list[QWidget]]


#: The chapters by title, in the rail's order.
CHAPTERS: dict[str, Chapter] = {
    "Description": Chapter(icon="character", sections=tuple(PARTS), parts=_description),
    "Abilities": Chapter(icon="abilities", sections=("abilities",), parts=_abilities),
    "Virtues & Flaws": Chapter(
        icon="virtues_and_flaws",
        sections=("virtues_and_flaws",),
        parts=_virtues_and_flaws,
    ),
    "Hermetic Magic": Chapter(
        icon="spells",
        sections=("arts", "casting_scores", "spells"),
        parts=_hermetic_magic,
    ),
    "Secrets": Chapter(icon="secrets", sections=("secrets",), parts=_secrets),
    "Known": Chapter(icon="secrets", sections=("known_secrets",), parts=_known),
    "Manage": Chapter(icon="manage", sections=("characteristics",), parts=_manage),
}
