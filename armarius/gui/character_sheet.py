"""The Character sheet: the portrait, the name and the Characteristics as
cards over a Codex, whose chapters list what the port hands over and whose Inspector shows
whatever was last chosen.

The page only draws what it is handed. Its chapters are a Strategy kept as a
plain dict (`CHAPTERS`), each on the rail only while one of its sections was
handed over, so a sheet a viewer may read part of has a chapter for each part.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from functools import cache, partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QPushButton, QVBoxLayout, QWidget

from ..artwork import Concept, art_symbol
from ..port import Act, Entry, PortraitEdits, SectionView, SheetView
from ..port.diary import DiaryAsk, DiaryPage, asked_by
from ..port.filters import Narrowing
from ..records import UNNAMED
from .acts import table_section, wire_listed_view
from .cards import edit_button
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
    count_parts,
    description_parts,
    known_parts,
    secrets_parts,
)
from .diary_list import DiaryList, DiaryListing, diary_shown
from .health_chapter import HEALTH, health_parts
from .inventory_chapter import LISTS, inventory_parts
from .picks import Pick, Picks, Shown, mark_among
from .pictures import PortraitSource, why_not_drawn
from .places import at
from .planning_chapter import PLANNING, planning_parts
from .portrait_frame import Frame
from .seal import Seal
from .season_panel import SeasonPanel
from .style.pieces import chapter_title, scrolling_page, serif, text
from .style.tokens import HEADING, VALUE, XS, L, M, S
from .themes import Palette
from .tradition_chapter import tradition_parts
from .virtue_cards import virtue_parts
from .waiting import Deliver
from .widgets import Codex, Symbol
from .widgets.inspector import Manner
from .widgets.layouts import rule
from .widgets.ledgers import mark_key
from .xp_table import ability_mark, ability_view

#: Reads a page of a character's Diary; None if it can't be had.
type ReadDiary = Callable[[DiaryAsk, Deliver[DiaryPage | None]], None]


class CharacterSheet(QWidget):
    """One character's sheet. Drawn again after a change, it is given the page
    `before` it, and starts with the same entry chosen and the spells listed
    as they were."""

    def __init__(
        self,
        sheet: SheetView,
        p: Palette,
        move: Callable[[SheetView], None],
        ask: Callable[[Act], object],
        choose: Callable[[PortraitEdits], None],
        make: Callable[[str], None],
        read: PortraitSource,
        exports: Mapping[str, Callable[[SheetView], None]],
        before: QWidget | None = None,
        *,
        open: Callable[[str], None],
        read_diary: ReadDiary,
    ) -> None:
        """`move` has them moved between In Creation and In Play, `ask` makes a
        change they were handed, `choose` has their portrait changed, `make`
        opens the Creation Worksheet of the character with that id and `open`
        the sheet, `read` reads their portrait, `read_diary` a page of their
        Diary, and `exports` writes their sheet to a file, by the `EXPORTS`
        button that does."""
        super().__init__()
        self.sheet, self.p, self.ask, self.exports = sheet, p, ask, exports
        self.open = open
        self.sections = {section.key: section for section in sheet.sections}
        read = cache(read)
        frame = Frame.of_person(
            p, sheet.portrait, sheet.house, read, mourned=sheet.is_dead
        )
        if sheet.portraits is not None:
            frame.offer(partial(choose, sheet.portraits))
        self.codex = Codex(
            p,
            sheet.summary,
            _cant_draw(frame, sheet, read),
            book_codes=sheet.book_codes,
        )
        self.codex.set_foot(SeasonPanel(sheet, p, ask))
        entries = {
            Pick(section.key, entry.key): entry
            for section in sheet.sections
            for entry in section.entries
        }
        shown = _shown(self.sections, p) | {DIARY: diary_shown(p, ask)}
        self.picks = Picks(self.codex, entries, shown)
        self.spells, self.diary_left = SpellsListing(), DiaryListing()
        self.read_diary = read_diary
        #: Once its chapter is shown.
        self.diary: DiaryList | None = None
        same = before if isinstance(before, CharacterSheet) else None
        if same is not None and same.sheet.id != sheet.id:
            same = None
        if same is not None:
            self.spells = same.spells
            if sheet.has_diary:
                on_show = same.diary
                self.diary_left = on_show.as_left() if on_show else same.diary_left
            if (chosen := same.picks.chosen) is not None:
                self.picks.choose(*chosen, quietly=True)

        #: What each chapter that goes by another title is called in `CHAPTERS`.
        self.renamed: dict[str, str] = {}
        for name, chapter in CHAPTERS.items():
            if any(key in self.sections for key in chapter.sections) or (
                name == DIARY and sheet.has_diary
            ):
                title = name
                if name == TRADITION:
                    title = _of_its_own(self.sections["tradition"].title)
                    self.renamed[title] = name
                self._add(title, chapter.icon, partial(chapter.parts, self))

        self.header = CharacterHeader(
            sheet.name,
            sheet.subtitle,
            p,
            frame,
            sheet.labels,
            confidence_box(sheet.confidence, p) if sheet.confidence else None,
            ModeToggle(sheet, p, move, make),
            header_buttons(sheet.acts, p, ask),
            cards := self._cards(),
            self.codex,
            at(Seal(known.known, p, partial(ask, known.act)), "seal")
            if (known := sheet.seal)
            else None,
        )
        if same and cards is not None and same.header.cards is not None:
            cards.carry_on_from(same.header.cards)
        column = QVBoxLayout(self)
        column.setContentsMargins(L, M, M, S)
        column.setSpacing(S)
        column.addWidget(self.header)
        if (said := sheet.season_remark) is not None:
            remark = text(
                f"{said.mark} {said.words}", p["foreground"], serif(VALUE), wrap=True
            )
            remark.setContentsMargins(L, XS, L, XS)
            column.addWidget(remark)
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

    bought = Manner(bold=True, together=2)
    plain = Shown(manner=Manner(bold=True))
    return {
        "tradition_line": Shown(),
        "known_by_name": Shown(shows=False),
        "teaching_requests": Shown(shows=False),
        "tradition": Shown(manner=bought, symbol=ability),
        "hermetic_background": Shown(),
        "personality_traits": plain,
        "reputations": plain,
        "characteristics": Shown(manner=Manner(bold=True, source="aside")),
        "abilities": Shown(manner=bought, symbol=ability),
        "virtues_and_flaws": plain,
        "arts": Shown(manner=Manner(bold=True, together=2), symbol=art),
        "casting_scores": Shown(manner=Manner(bold=True, total_last=True), symbol=art),
        "spells": Shown(manner=Manner(bold=True), symbol=art),
        "personal_gear": plain,
        **dict.fromkeys(LISTS, plain),
        **dict.fromkeys(("raw_vis", "books"), plain),
        **dict.fromkeys(HEALTH, plain),
        **dict.fromkeys(("seasons_ahead", "seasons"), plain),
        **dict.fromkeys(("secrets", "tainted_vis_used"), Shown(shows=False)),
    }


def _on(page: CharacterSheet) -> On:
    return On(p=page.p, picks=page.picks, ask=page.ask, open=page.open)


def _description(page: CharacterSheet) -> list[QWidget]:
    on = _on(page)
    return [
        *description_parts(page.sheet, page.sections, on),
        *health_parts(page.sections, on),
    ]


def _abilities(page: CharacterSheet) -> list[QWidget]:
    section, picks = page.sections["abilities"], page.picks
    table = ability_view(
        section, page.p, picks.chooser(section.key), f"{page.sheet.id}:Abilities"
    )
    picks.listed(section.key, partial(mark_key, table))
    wire_listed_view(table, section, picks, page.ask)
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


def _of_its_own(title: str) -> str:
    """The title of a tradition's chapter, told from any other chapter's."""
    return f"{title} (tradition)" if title in CHAPTERS else title


def _tradition(page: CharacterSheet) -> list[QWidget]:
    (line,) = page.sections["tradition_line"].entries
    listed, widths = page.sections["tradition"], f"{page.sheet.id}:tradition"
    return tradition_parts(line, listed, _on(page), widths)


def _inventory(page: CharacterSheet) -> list[QWidget]:
    return inventory_parts(page.sections, _on(page))


def _planning(page: CharacterSheet) -> list[QWidget]:
    return planning_parts(page.sections, page.sheet, _on(page))


def _diary(page: CharacterSheet) -> list[QWidget]:
    def read(asked: Narrowing, older: int | None, deliver: Deliver[DiaryPage | None]):
        page.read_diary(asked_by(asked, page.sheet.id, older=older), deliver)

    page.diary = DiaryList(
        "character_diary", page.p, page.picks, page.ask, read, page.diary_left
    )
    return [page.diary]


def _secrets(page: CharacterSheet) -> list[QWidget]:
    parts = secrets_parts(page.sections["secrets"], _on(page))
    used = page.sections.get("tainted_vis_used")
    return [*parts, *(count_parts(used, _on(page)) if used else ())]


def _known(page: CharacterSheet) -> list[QWidget]:
    return known_parts(page.sections["known_secrets"], page.p)


#: What Manage writes of the sheet: each button, and what it says it does.
EXPORTS = {
    "Export as Markdown": "Write its sheet as a Markdown file, for notes, a wiki "
    "or a message: the same copy and sheet as Print to PDF.",
    "Print to PDF": "Lay the record out for paper and save it as a PDF to print "
    "or send: choose US Letter or A4, and for a character short or full spells "
    "and a parchment or plain white page.",
}


def _rows_of(p: Palette, rows: Iterable[tuple[QPushButton, str]]) -> QWidget:
    """A row for each button, with what it says it does beside it."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(L)
    grid.setVerticalSpacing(M)
    grid.setColumnStretch(1, 1)
    for row, (button, does) in enumerate(rows):
        grid.addWidget(button, row, 0, Qt.AlignmentFlag.AlignTop)
        said = text(does, p["label"], serif(VALUE, italic=True), wrap=True)
        grid.addWidget(said, row, 1)
    return box


def _exports(page: CharacterSheet) -> QWidget:
    def button(label: str) -> QPushButton:
        write = partial(page.exports[label], page.sheet)
        return edit_button(label, page.p, write, "export")

    return _rows_of(page.p, [(button(each), does) for each, does in EXPORTS.items()])


def _manage(page: CharacterSheet) -> list[QWidget]:
    p = page.p
    display = text("Display", p["heading"], serif(HEADING, caps=True))
    display.setAlignment(Qt.AlignmentFlag.AlignLeft)
    switch = layout_switch(p, page.header.lay)
    parts = [chapter_title("Manage", p)]
    if page.exports:
        parts += [_exports(page), rule(p)]
    if page.sheet.delete is not None:
        parts += [_delete(page, page.sheet.delete), rule(p)]
    return [*parts, display, switch]


def _delete(page: CharacterSheet, act: Act) -> QWidget:
    label = act.label.replace("&", "&&")
    button = edit_button(label, page.p, partial(page.ask, act), "delete", danger=True)
    name = page.sheet.name or UNNAMED
    does = f"Remove {name} from the saga, after saying what goes with them."
    return _rows_of(page.p, [(button, does)])


@dataclass(frozen=True, slots=True, kw_only=True)
class Chapter:
    """A chapter of the sheet: its icon on the rail, the sections it is about
    and what draws the parts of it."""

    icon: Concept
    sections: tuple[str, ...]
    parts: Callable[[CharacterSheet], list[QWidget]]


#: The chapter that goes by the name of their tradition on the rail.
TRADITION = "Magical Tradition"
#: The chapter that is read by itself, a page at a time.
DIARY = "Diary"
#: The chapters by title, in the rail's order.
CHAPTERS: dict[str, Chapter] = {
    "Description": Chapter(
        icon="character",
        sections=("tradition_line", "known_by_name", *PARTS, *HEALTH),
        parts=_description,
    ),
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
    TRADITION: Chapter(icon="tradition", sections=("tradition",), parts=_tradition),
    "Inventory": Chapter(
        icon="inventory",
        sections=("personal_gear", *LISTS, "raw_vis", "books"),
        parts=_inventory,
    ),
    "Planning": Chapter(icon="hourglass", sections=PLANNING, parts=_planning),
    DIARY: Chapter(icon="calendar", sections=(), parts=_diary),
    "Secrets": Chapter(
        icon="secrets",
        sections=("secrets", "tainted_vis_used"),
        parts=_secrets,
    ),
    "Known": Chapter(icon="secrets", sections=("known_secrets",), parts=_known),
    "Manage": Chapter(icon="manage", sections=("characteristics",), parts=_manage),
}
