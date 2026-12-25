"""The Character sheet: the name and the Characteristics as cards over a
Codex, whose chapters list what the port hands over and whose Inspector shows
whatever was last chosen.

The page only draws what it is handed. Its chapters are a Strategy kept as a
plain dict (`CHAPTERS`), each on the rail only while one of its sections was
handed over, so a sheet a viewer may read part of has a chapter for each part.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..artwork import Concept, art_symbol
from ..port import Act, Entry, Group, SectionView, SheetView
from ..records import SagaInfo
from .cards import vf_card
from .character_magic import SpellsLeft, magic_parts
from .characteristic_cards import CharacterHeader, CharacteristicCards, layout_switch
from .creation_chapter import creation_entries, creation_parts
from .picks import Pick, Picks, Shown
from .season_panel import SeasonPanel
from .sheet_parts import side_by_side
from .style.pieces import chapter_title, scrolling_page, serif, text
from .style.tokens import HEADING, HINT, L, M, S
from .themes import Palette
from .widgets import Codex, Symbol
from .widgets.inspector import Manner
from .widgets.ledgers import mark_key
from .widgets.places import at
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
        ask: Callable[[Act], None],
        before: QWidget | None = None,
    ) -> None:
        super().__init__()
        self.sheet, self.p = sheet, p
        self.sections = {section.key: section for section in sheet.sections}
        self.codex = Codex(p, sheet.summary)
        self.codex.set_foot(SeasonPanel(info, p))
        entries = {
            Pick(section.key, entry.key): entry
            for section in sheet.sections
            for entry in section.entries
        }
        if sheet.creation is not None:
            entries |= creation_entries(sheet.creation)
        self.picks = Picks(self.codex, entries, _shown(self.sections, p))
        self.spells = SpellsLeft()
        if isinstance(before, CharacterSheet) and before.sheet.id == sheet.id:
            self.spells = before.spells
            if (chosen := before.picks.chosen) is not None:
                self.picks.choose(*chosen, quietly=True)

        if (creation := sheet.creation) is not None:
            self._add(
                "Creation",
                "creation",
                lambda: creation_parts(creation, p, ask, self.picks),
            )
        for title, chapter in CHAPTERS.items():
            if any(key in self.sections for key in chapter.sections):
                self._add(title, chapter.icon, partial(chapter.parts, self))

        self.header = CharacterHeader(
            sheet.name, sheet.subtitle, p, self._cards(), self.codex
        )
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
        cards = CharacteristicCards(section, self.p, self.picks.chooser(section.key))
        self.picks.listed(section.key, cards.mark)
        return cards

    def set_compact(self, compact: bool) -> None:
        """Take less height, for a short window."""
        self.header.set_compact(compact)
        self.codex.set_compact(compact)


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
    return {
        "characteristics": Shown(manner=Manner(bold=True, source="aside")),
        "abilities": Shown(manner=bought, symbol=ability),
        "virtues_and_flaws": Shown(manner=Manner(bold=True)),
        "arts": Shown(manner=bought, symbol=art),
        "casting_scores": Shown(
            manner=Manner(bold=True, total_last=True), symbol=art, worked=True
        ),
        "spells": Shown(manner=Manner(bold=True), symbol=art, worked=True),
    }


def _abilities(page: CharacterSheet) -> list[QWidget]:
    section, picks = page.sections["abilities"], page.picks
    table = ability_view(
        section, page.p, picks.chooser(section.key), f"{page.sheet.id}:Abilities"
    )
    picks.listed(section.key, partial(mark_key, table))
    title = f"{section.title} ({len(section.entries)})"
    return [chapter_title(title, page.p), at(table, section.key)]


def _virtues_and_flaws(page: CharacterSheet) -> list[QWidget]:
    """The Virtues beside the Flaws; one the catalog knows as neither is under
    them both."""
    p, section = page.p, page.sections["virtues_and_flaws"]
    colours = {"virtue": p["text-success"], "flaw": p["text-error"]}
    cards = {
        entry.key: at(
            vf_card(
                entry,
                colours.get(entry.group, p["dim"]),
                p,
                partial(page.picks.choose, section.key, entry.key),
            ),
            section.key,
            entry.key,
        )
        for entry in section.entries
    }

    def mark(key: str) -> None:
        for name, card in cards.items():
            card.set_chosen(name == key)

    def listed(group: Group) -> QWidget:
        column = QWidget()
        stack = QVBoxLayout(column)
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(S)
        stack.addWidget(chapter_title(group.title, p))
        held = [cards[e.key] for e in section.entries if e.group == group.key]
        for card in held:
            stack.addWidget(card)
        if not held:
            stack.addWidget(text(group.empty, p["dim"], serif(HINT, italic=True)))
        stack.addStretch(1)
        return column

    page.picks.listed(section.key, mark)
    return [
        side_by_side(*map(listed, section.groups), spacing=18),
        *(cards[entry.key] for entry in section.entries if not entry.group),
    ]


def _hermetic_magic(page: CharacterSheet) -> list[QWidget]:
    return magic_parts(page.sections, page.p, page.picks, page.sheet.id, page.spells)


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
    "Manage": Chapter(icon="manage", sections=("characteristics",), parts=_manage),
}
