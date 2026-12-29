"""The Creation Worksheet of a character being made, walked through the book's
steps.

It is a Codex, drawn with the sheet's own pieces: the rail lists the steps,
each marked with how its checks stand; the chapter shows the chosen step, what
it has spent and what may be done there, then its checks; the Inspector shows
the row chosen. What every step shows comes from the port, and what its
buttons do goes back through the window, which draws the page again.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from functools import partial

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QResizeEvent
from PySide6.QtWidgets import (
    QGridLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..artwork import Concept, art_symbol
from ..catalog import BookCodes
from ..markup import escape
from ..port import (
    Act,
    Budget,
    Edit,
    Entry,
    Fact,
    Passage,
    Picked,
    SectionView,
    StepView,
    Typed,
    WorksheetView,
    XpRow,
    XpRows,
)
from ..rules import Check, Mark, as_art
from .acts import list_buttons, table_section, wire_row_actions
from .arts_grid import arts_key
from .cards import PageHeader, edit_button
from .image_cache import cached_image
from .markup_html import MARK_COLOURS
from .picks import Pick, Picks, Shown
from .places import Place, at
from .plain_text import set_plain_tooltip
from .points_strip import MeterBar, PointsStrip, fit_bars
from .sections import dim_line, fact_grid, link_line, section
from .sheet_parts import TextBlock
from .step_abilities import AbilitiesTable
from .step_edits import TableActions
from .step_lab_years import LabYearsSection, lab_entries, lab_section_key
from .step_spells import spells_part
from .step_years import (
    YearStrip,
    detach_year_labs,
    flush_year_labs,
    transient_year_labs,
)
from .style.pieces import PinnedPage, scrolling_page, serif, text
from .style.tokens import HINT, VALUE, XS, L, M, S
from .themes import Palette
from .widgets import Codex, Symbol
from .widgets.inspector import Manner
from .widgets.ledgers import mark_key, rows_model, rows_view

#: Below this window height a step's points are words alone. A 1366x768 laptop
#: has 720 above its taskbar, so it keeps the bars.
BARS_FROM = 680


class WorksheetPage(QWidget):
    """The Worksheet as the port hands it over. Drawn again after a change, it
    is given the page `before` it, and starts with the same row chosen."""

    def __init__(
        self,
        sheet: WorksheetView,
        p: Palette,
        ask: Callable[[Act], None],
        actions: TableActions,
        before: QWidget | None = None,
        *,
        window_height: int,
    ) -> None:
        super().__init__()
        self.sheet, self.p, self.ask, self.table_actions = sheet, p, ask, actions
        self.header = PageHeader(sheet.name, sheet.subtitle, p, "character")
        self.codex = Codex(p, sheet.summary, book_codes=sheet.book_codes)
        self.codex.before_turn = self._flush_on_turn
        entries: dict[Pick, Entry] = {}
        shown: dict[str, Shown] = {}
        self._tables: dict[str, XpRows] = {}
        for step in sheet.steps:
            fact_section = f"fact:{step.key}"
            for fact in step.facts:
                if fact.details is not None:
                    shown[fact_section] = Shown()
                    entries[Pick(fact_section, fact.label)] = Entry(
                        key=fact.label,
                        cells=(fact.label, fact.value),
                        citation=fact.citation,
                        details=fact.details,
                    )
            for listed in (*step.sections, *step.spells):
                shown[listed.key] = Shown(manner=Manner(bold=True))
                for entry in listed.entries:
                    entries[Pick(listed.key, entry.key)] = entry
            if step.lab_years is not None:
                lab_key = lab_section_key(step.lab_years.stage_id)
                shown[lab_key] = Shown(manner=Manner(bold=True))
                for entry in lab_entries(step.lab_years):
                    entries[Pick(lab_key, entry.key)] = entry
            if step.table is not None:
                bought = Manner(bold=True, together=2, under=step.title)
                shown[step.key] = Shown(manner=bought)
                stage_id = step.table.stage_id
                current = actions.initial.get(stage_id) or step.table.initial_rows()
                self._tables[stage_id] = current
                entries |= xp_entries(step.key, current.rows)
                entries |= xp_entries(arts_key(step.key), current.arts)
                shown[arts_key(step.key)] = Shown(
                    manner=Manner(bold=True, together=2), symbol=_art_of
                )
        self._has_bars = window_height >= BARS_FROM
        self.picks = Picks(self.codex, entries, shown)
        if (
            isinstance(before, WorksheetPage)
            and before.sheet.id == sheet.id
            and (chosen := before.picks.chosen) is not None
        ):
            self.picks.choose(*chosen, quietly=True)
        for step in sheet.steps:
            self.codex.add(
                step.title, step_mark(step.mark, p), partial(self._step, step)
            )
        column = QVBoxLayout(self)
        column.setContentsMargins(L, M, M, S)
        column.setSpacing(S)
        column.addWidget(self.header)
        if (broken := self._broken()) is not None:
            column.addWidget(at(broken, "broken"))
        column.addWidget(self.codex, 1)

    def _broken(self) -> QLabel | None:
        """One line naming each step with a broken rule and how many, each a
        link to that step; None while none is broken."""
        found = {
            step.title: [check for check in step.checks if check.mark == "✘"]
            for step in self.sheet.steps
        }
        found = {title: broken for title, broken in found.items() if broken}
        if not found:
            return None
        line = link_line(
            "Rules broken:",
            [(title, f"{title} ({len(broken)})") for title, broken in found.items()],
            self.p["text-error"],
            self._turn_to,
        )
        set_plain_tooltip(
            line,
            "\n".join(
                f"{title}: {check.words}"
                for title, broken in found.items()
                for check in broken
            ),
        )
        return line

    def _turn_to(self, title: str) -> None:
        self.codex.open_chapter(title)

    def _active_table(self) -> AbilitiesTable | None:
        current = self.codex.pages.currentWidget()
        return None if current is None else current.findChild(AbilitiesTable)

    def _flush_on_turn(self) -> None:
        self.flush_edit()
        table = self._active_table()
        if table is None or not table.editing.added:
            return
        old = self.codex.pages.currentIndex()
        if 0 <= old < len(self.sheet.steps):
            step = self.sheet.steps[old]
            if step.table is not None:
                table.detach()
                tables = (each.key for each in (*step.sections, *step.spells))
                for listed in (step.key, arts_key(step.key), *tables):
                    self.picks.clear_listed(listed)
                self._tables[step.table.stage_id] = step.table.initial_rows()
                self.codex.rebuild_later(old, partial(self._step, step))

    def fallback_focus(self, place: Place) -> Place | None:
        table = self._active_table()
        return None if table is None else table.fallback_place(place)

    def flush_edit(self) -> bool:
        """Commit any open in-place edit on the active step; False if refused."""
        current = self.codex.pages.currentWidget()
        if current is None:
            return True
        if (table := current.findChild(AbilitiesTable)) is not None and not (
            table.flush_all()
        ):
            return False
        return flush_year_labs(current)

    def transient_state(self) -> dict[str, Typed]:
        """The active step's live edit and held 0-xp rows, to carry across an
        in-place redraw on the same step."""
        table = self._active_table()
        if table is None:
            return {}
        if not (table.editing.xp or table.editing.specialties or table.editing.added):
            return {}
        return {table.table.stage_id: table.editing}

    def transient_ages(self) -> dict[str, int | None]:
        """Selected year of the active step's table, if any."""
        table = self._active_table()
        return {} if table is None else {table.table.stage_id: table.table.age}

    def transient_lab_state(self) -> dict[tuple[str, int], Edit[int]]:
        """Unsaved lab-seasons edits on the active step."""
        return transient_year_labs(self.codex.pages.currentWidget())

    def hold_added(self, stage_id: str, picked: Picked) -> bool:
        """Keep a newly picked 0-xp Ability on the active step if it matches."""
        table = self._active_table()
        if table is None or table.table.stage_id != stage_id:
            return False
        table.hold_added(picked)
        return True

    def detach(self) -> None:
        """Disable teardown focus saves before this page is replaced."""
        for table in self.findChildren(AbilitiesTable):
            table.detach()
        detach_year_labs(self)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        has_bars = self.window().height() >= BARS_FROM
        if has_bars != self._has_bars:
            self._has_bars = has_bars
            for years in self.findChildren(YearStrip):
                years.show_bars(has_bars)
            for strip in self.findChildren(PointsStrip):
                strip.show_bars(has_bars)

    def _step(self, step: StepView) -> QWidget:
        p = self.p
        strip: YearStrip | PointsStrip | None = None
        if step.years is not None:
            strip = YearStrip(
                step.key,
                step.years,
                p,
                has_bars=self._has_bars,
                actions=self.table_actions,
            )
        elif step.pins_meters:
            strip = PointsStrip(p, has_bars=self._has_bars)
        # Empty, it would leave a gap over the table.
        points = (
            BudgetView(p, self.picks.chooser(f"fact:{step.key}"))
            if strip is None or step.facts or step.phrases
            else None
        )

        def show_budget(budget: Budget) -> None:
            if strip is not None:
                strip.show_meters(budget.meters)
                budget = replace(budget, meters=())
            if points is not None:
                points.show_budget(budget)

        show_budget(Budget(meters=step.meters, facts=step.facts, phrases=step.phrases))
        parts: list[QWidget] = [] if points is None else [points]
        if step.empty_note:
            parts.append(book_text(escape(step.empty_note), p))
        if (review := step.review) is not None:
            parts.append(book_text(f"{escape(review.title)}:", p))
            parts.append(_lines(review, p))
        buttons = [self._act(step, act) for act in step.acts]
        if step.table is not None:
            current = self._tables[step.table.stage_id]
            table = AbilitiesTable(
                step,
                step.table,
                current,
                p,
                self.table_actions,
                self.picks,
                show_budget,
                self.ask,
            )
            rows = xp_entries(step.key, current.rows)
            paid = SectionView(
                key=step.key,
                title=step.title,
                columns=("Ability",),
                entries=tuple(rows.values()),
            )
            for_rows = list_buttons(
                paid, p, self.picks, self.ask, labels=("Edit…", "Delete")
            )
            if table.arts is None:
                parts.append(table)
                buttons += for_rows
            else:
                parts += [
                    section("Arts", p, table.arts),
                    section("Abilities", p, table, buttons=for_rows),
                ]
        head = [strip] if strip is not None else parts
        heading = section(step.title, p, *head, buttons=buttons)
        lab_parts = (
            (
                LabYearsSection(
                    step.lab_years, p, self.picks, self.ask, self.table_actions
                ),
            )
            if step.lab_years is not None
            else ()
        )
        area = scrolling_page(
            p,
            *(parts if strip is not None else [heading]),
            *(
                table_section(each, p, self.picks, self.ask, self._listed(each))
                for each in step.sections
            ),
            *(spells_part(each, p, self.picks, self.ask) for each in step.spells),
            *lab_parts,
            section(
                "Creation Checks",
                p,
                checks_view(step.checks, p, self.sheet.book_codes),
            ),
        )
        return area if strip is None else PinnedPage(heading, area)

    def _act(self, step: StepView, act: Act) -> QPushButton:
        icon: Concept = "saga" if act.intent == "move_to_play" else "edit"
        button = edit_button(act.label, self.p, partial(self.ask, act), icon)
        return at(button, step.key, act.label)

    def _listed(self, listed: SectionView) -> QWidget:
        """A section of the step as a table, the last of its columns a number."""
        if not listed.entries and listed.empty:
            return dim_line(listed.empty, self.p)
        columns, numeric = listed.columns, {len(listed.columns) - 1}
        rows = [(entry.key, entry.cells) for entry in listed.entries]
        model = rows_model(columns, rows, numeric)
        choose = self.picks.chooser(listed.key)
        view = rows_view(model, self.p, choose, stretch=0)
        view.setAccessibleName(listed.title)
        self.picks.listed(listed.key, partial(mark_key, view))
        wire_row_actions(
            view,
            {entry.key: entry.acts for entry in listed.entries},
            [(act.label, partial(self.ask, act)) for act in listed.acts],
            self.ask,
            choose,
        )
        return at(view, listed.key)

    def set_compact(self, compact: bool) -> None:
        """Take less height, for a short window."""
        self.header.set_compact(compact)
        self.codex.set_compact(compact)


def _art_of(entry: Entry) -> Symbol:
    return art_symbol(entry.art) if entry.art else None


def xp_entries(step: str, rows: tuple[XpRow, ...]) -> dict[Pick, Entry]:
    """Each row of a step's table, as the Inspector shows it."""
    return {
        Pick(step, row.key): Entry(
            key=row.key,
            cells=(row.name,),
            details=row.details,
            acts=row.acts,
            breakdown=row.breakdown,
            citation=row.citation,
            art=as_art(row.key),
        )
        for row in rows
    }


@cached_image
def _step_mark_pixmap(mark: Mark, colour: str) -> QPixmap:
    side, ratio = 20, 2.0
    pixmap = QPixmap(round(side * ratio), round(side * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setFont(serif(VALUE, symbols=True))
    painter.setPen(QColor(colour))
    painter.drawText(QRectF(0, 0, side, side), Qt.AlignmentFlag.AlignCenter, mark)
    painter.end()
    return pixmap


def step_mark(mark: Mark, p: Palette) -> QIcon:
    """A step's mark on the rail, in its colour."""
    return QIcon(_step_mark_pixmap(mark, p[MARK_COLOURS[mark]]))


def book_text(words: str, p: Palette) -> TextBlock:
    """Markup in the book face at the value size, as a sheet's running text
    is; a mark, which the book face hasn't, from the symbol face."""
    block = TextBlock(words, p)
    block.setFont(serif(VALUE, symbols=True))
    return block


def _lines(passage: Passage, p: Palette) -> TextBlock:
    """A passage's lines, indented and in a fixed-pitch font."""
    return TextBlock("\n".join(f"  {escape(it)}" for it in passage.lines), p, mono=True)


def checks_view(checks: Sequence[Check], p: Palette, book_codes: BookCodes) -> QWidget:
    """Each creation check, marked, with the page of its rule at the right."""
    if not checks:
        return book_text("No creation checks at this step.", p)
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(L)
    grid.setVerticalSpacing(XS)
    grid.setColumnStretch(0, 1)
    corner = Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight
    for row, check in enumerate(checks):
        mark = f"[${MARK_COLOURS[check.mark]}]{check.mark}[/]"
        if check.mark == "○":
            mark = check.mark
        line = f"{check.step}: {check.words}" if check.words else check.step
        said = book_text(f"{mark} {escape(line)}", p)
        page = text(
            check.citation.printed_with(book_codes),
            p["label"],
            serif(HINT, italic=True),
        )
        grid.addWidget(said, row, 0)
        grid.addWidget(page, row, 1, corner)
    return box


class BudgetView(QWidget):
    """How a step's points stand: its bars, its facts and its lines of words,
    shown again as they are typed in the step's table."""

    def __init__(self, p: Palette, choose: Callable[[str], None] | None = None) -> None:
        super().__init__()
        self.p, self._choose = p, choose
        self.budget = Budget(meters=())
        self.bars: list[MeterBar] = []
        self._under: QWidget | None = None
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(S)

    def show_budget(self, budget: Budget) -> None:
        added = fit_bars(self.bars, budget.meters, partial(MeterBar, p=self.p))
        start = len(self.bars) - len(added)
        for offset, bar in enumerate(added):
            self.column.insertWidget(start + offset, bar)
        said = budget.facts, budget.phrases
        if said != (self.budget.facts, self.budget.phrases):
            self._say(*said)
        self.budget = budget

    def _say(self, facts: Sequence[Fact], phrases: Sequence[str]) -> None:
        if self._under is not None:
            self.column.removeWidget(self._under)
            self._under.hide()
            self._under.deleteLater()
        self._under = QWidget()
        column = QVBoxLayout(self._under)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(XS)
        if facts:
            column.addWidget(fact_grid(facts, self.p, choose=self._choose))
        if phrases:
            column.addWidget(book_text(escape("\n".join(phrases)), self.p))
        self.column.addWidget(self._under)
