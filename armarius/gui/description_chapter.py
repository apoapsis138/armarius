"""The Character sheet's Description chapter, who the character is, and their
Secrets: all of them for whoever runs the character, and what has been revealed
for everyone else.

Each part is drawn from the section the port hands over, and is left off the
page without one, so a viewer sees no sign of what they may not read.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPushButton, QTableView, QWidget

from ..markup import escape, markdown_text
from ..port import Act, Entry, Fact, SectionView, SheetView
from .acts import (
    act_buttons,
    list_buttons,
    table_section,
    wire_listed_view,
    wire_listed_widgets,
)
from .picks import Picks, mark_among
from .places import at
from .score_bars import Band, trait_list
from .sections import dim_line, fact_grid, plain_line, prose, section
from .sheet_parts import TextBlock, subheading
from .style.tokens import XL, S
from .themes import Palette
from .widgets.ledgers import mark_key, rows_model, rows_view

type Sections = dict[str, SectionView]


@dataclass(frozen=True, slots=True, kw_only=True)
class On:
    """The page a part is drawn on."""

    p: Palette
    picks: Picks
    #: Asks what an act of the page asks.
    ask: Callable[[Act], object]
    #: Opens the sheet of the character with that id.
    open: Callable[[str], None]


def _part(title: str, p: Palette, *widgets: QWidget) -> QWidget:
    return _spaced(section(title, p, *widgets))


def _spaced(part: QWidget) -> QWidget:
    """A section with room under it before the next."""
    part.setContentsMargins(0, 0, 0, S)
    return part


def facts_of(
    entries: Sequence[Entry],
    p: Palette,
    columns: int,
    choose: Callable[[str], None] | None = None,
    open: Callable[[str], None] | None = None,
) -> QWidget:
    return fact_grid(_as_facts(entries), p, columns, choose=choose, open=open)


def _as_facts(entries: Sequence[Entry]) -> list[Fact]:
    return [
        Fact(
            label=entry.cells[0],
            value=entry.cells[1],
            citation=entry.citation,
            details=entry.details,
            opens=entry.opens,
        )
        for entry in entries
    ]


def _cells(entries: Sequence[Entry]) -> list[tuple[str, str]]:
    return [(entry.cells[0], entry.cells[1]) for entry in entries]


def _background(listed: SectionView, on: On) -> QWidget:
    p = on.p
    short = [each for each in listed.entries if not each.group]
    choose = on.picks.chooser(listed.key)
    parts: list[QWidget] = [facts_of(short, p, 3, choose, on.open)]
    for group in listed.groups:
        entries = [each for each in listed.entries if each.group == group.key]
        if group.short:
            parts.append(subheading(group.title, p))
            parts.append(facts_of(entries, p, 3, open=on.open))
        else:
            parts += [facts_of((entry,), p, 1) for entry in entries]
    return _spaced(table_section(listed, p, on.picks, on.ask, *parts))


def _scores(listed: SectionView, on: On) -> QWidget:
    """Scores as bars, each chosen by its row."""
    p, entries = on.p, listed.entries
    if entries:
        rows = [(entry.cells[0], entry.score or 0) for entry in entries]
        xp = [entry.cells[2] if len(entry.cells) > 2 else "" for entry in entries]
        choose, bands = on.picks.chooser(listed.key), list[Band]()
        shown = trait_list(rows, p, lambda row: choose(entries[row].key), xp, bands)
        marked = {entry.key: band for entry, band in zip(entries, bands, strict=True)}
        on.picks.listed(listed.key, mark_among(marked))
        wire_listed_widgets(marked, listed, on.picks, on.ask)
    else:
        shown = dim_line(listed.empty, p)
    title = _counted(listed)
    return _spaced(
        table_section(listed, p, on.picks, on.ask, at(shown, listed.key), title=title)
    )


def _rows(listed: SectionView, on: On, stretch: int) -> QTableView:
    """A table with a row for each entry, which takes its acts; `stretch` is the
    column that has the spare room."""
    p, picks = on.p, on.picks
    rows = [(entry.key, entry.cells) for entry in listed.entries]
    table = rows_view(
        rows_model(listed.columns, rows, ()), p, picks.chooser(listed.key), stretch
    )
    picks.listed(listed.key, partial(mark_key, table))
    wire_listed_view(table, listed, picks, on.ask)
    return table


def _goals(listed: SectionView, on: On) -> QWidget:
    p = on.p
    if listed.entries:
        shown = _rows(listed, on, listed.columns.index("Goal"))
    else:
        shown = dim_line(listed.empty, p)
    title, parts = _counted(listed), [at(shown, listed.key), _why_not(listed, on)]
    return _spaced(table_section(listed, p, on.picks, on.ask, *parts, title=title))


def _why_not(listed: SectionView, on: On) -> QLabel:
    """Says why what is greyed out for the one chosen is so, while anything is."""
    line = plain_line("", on.p["label"])
    whys = {
        entry.key: "\n".join(act.why_not for act in entry.acts if act.why_not)
        for entry in listed.entries
    }

    def choose(key: str) -> None:
        line.setText(whys.get(key, ""))
        line.setVisible(bool(line.text()))

    line.hide()
    on.picks.listed(listed.key, choose)
    return line


def _notes(listed: SectionView, on: On) -> QWidget:
    p = on.p
    parts = [prose(entry.cells[0], p, initial=False) for entry in listed.entries]
    shown = parts or [dim_line(listed.empty, p)]
    return _spaced(table_section(listed, p, on.picks, on.ask, *shown))


def _detail(listed: SectionView, on: On) -> QWidget:
    """The short facts, then each thing written at length under its heading. A
    Biography opens with a drop cap."""
    p = on.p
    parts = [facts_of([each for each in listed.entries if not each.group], p, 4)]
    for group in listed.groups:
        parts.append(subheading(group.title, p))
        written = [each.cells[1] for each in listed.entries if each.group == group.key]
        parts += [
            prose(words, p, initial=group.key == "Biography") for words in written
        ] or [dim_line(group.empty, p)]
    return _spaced(table_section(listed, p, on.picks, on.ask, *parts))


#: What draws each section of Description, in the order they are shown.
PARTS: dict[str, Callable[[SectionView, On], QWidget]] = {
    "goals": _goals,
    "hermetic_background": _background,
    "personality_traits": _scores,
    "reputations": _scores,
    "notes": _notes,
    "biographical_detail": _detail,
}


def _glance(sheet: SheetView, line: SectionView | None, on: On) -> QWidget:
    """What is seen of them at once, with the tradition they belong to."""
    if line is None:
        return _part("At a Glance", on.p, fact_grid(sheet.glance, on.p, 6))
    facts = (*sheet.glance, *_as_facts(line.entries))
    shown = fact_grid(facts, on.p, 6, choose=on.picks.chooser(line.key))
    buttons = list_buttons(line, on.p, on.picks, on.ask)
    return _spaced(section("At a Glance", on.p, shown, buttons=buttons))


def _known_by_name(listed: SectionView, on: On) -> QWidget:
    """A row for each Player, with the button that has them forget at its end."""
    p, columns = on.p, (*listed.columns, "")
    model = rows_model(columns, [(x.key, x.cells) for x in listed.entries], ())
    table = rows_view(model, p, on.picks.chooser(listed.key), stretch=1)
    table.setAccessibleName(listed.title)
    on.picks.listed(listed.key, partial(mark_key, table))
    wire_listed_view(table, listed, on.picks, on.ask)
    table.setColumnWidth(0, table.columnWidth(0) + 3 * XL)
    last = len(columns) - 1
    for place, entry in enumerate(listed.entries):
        for act in entry.acts:
            press = partial(_press, on.ask, act)
            button = at(QPushButton(f"✘ {act.label}"), listed.key, act.in_full)
            button.setObjectName("marked")
            button.setAccessibleName(act.in_full)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(press)
            table.setIndexWidget(model.index(place, last), button)
            wide = button.sizeHint().width()
            table.setColumnWidth(last, max(table.columnWidth(last), wide))
    return _part(_counted(listed), p, at(table, listed.key))


def _press(ask: Callable[[Act], object], act: Act, _checked: bool = False) -> None:
    ask(act)


def description_parts(sheet: SheetView, sections: Sections, on: On) -> list[QWidget]:
    known_to = sections.get("known_by_name")
    return [
        _glance(sheet, sections.get("tradition_line"), on),
        *([_known_by_name(known_to, on)] if known_to else []),
        *(draw(sections[key], on) for key, draw in PARTS.items() if key in sections),
    ]


def _counted(listed: SectionView) -> str:
    return f"{listed.title} ({len(listed.entries)})"


def _written_out(listed: SectionView, p: Palette) -> TextBlock:
    """Every Secret in full, one after another."""
    said = [
        f"[b]{escape(title)}[/]  [$label]{escape(state)}[/]\n"
        + markdown_text(entry.details.description if entry.details else "")
        for entry, (title, state) in zip(
            listed.entries, _cells(listed.entries), strict=True
        )
    ]
    return TextBlock("\n\n".join(said), p)


def count_parts(listed: SectionView, on: On) -> list[QWidget]:
    """Each count as a heading of its own, with what may be done with it."""
    return [
        section(
            ": ".join(entry.cells),
            on.p,
            buttons=act_buttons(replace(listed, acts=entry.acts), on.p, on.ask),
        )
        for entry in listed.entries
    ]


def secrets_parts(listed: SectionView, on: On) -> list[QWidget]:
    p, picks = on.p, on.picks
    if listed.entries:
        table = _rows(listed, on, 0)
        shown, written = at(table, listed.key), [_written_out(listed, p)]
    else:
        shown, written = dim_line(listed.empty, p), []
    title = _counted(listed)
    chapter = table_section(listed, p, picks, on.ask, shown, title=title)
    return [_spaced(chapter), *written]


def known_parts(listed: SectionView, p: Palette) -> list[QWidget]:
    return [_part(listed.title, p, _written_out(listed, p))]
