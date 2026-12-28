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
from functools import partial

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPaintEvent, QPixmap
from PySide6.QtWidgets import (
    QGridLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..artwork import Concept
from ..markup import escape
from ..port import (
    Act,
    Budget,
    Entry,
    Fact,
    Meter,
    Passage,
    Phrase,
    Picked,
    SectionView,
    StepView,
    Typed,
    WorksheetView,
    XpRows,
)
from ..rules import Check, Mark
from .acts import list_buttons, table_section
from .cards import PageHeader, as_written, edit_button
from .markup_html import MARK_COLOURS
from .picks import Pick, Picks, Shown
from .places import at
from .plain_text import set_plain_tooltip
from .sections import dim_line, fact_grid, link_line, section
from .sheet_parts import TextBlock
from .step_abilities import AbilitiesTable, TableActions, xp_entries
from .style.pieces import scrolling_page, serif, text
from .style.tokens import HINT, LABEL, VALUE, XS, L, M, S
from .themes import Palette
from .widgets import Codex
from .widgets.inspector import Manner
from .widgets.ledgers import mark_key, rows_model, rows_view
from .xp_table import grouped_names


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
    ) -> None:
        super().__init__()
        self.sheet, self.p, self.ask, self.table_actions = sheet, p, ask, actions
        self.header = PageHeader(sheet.name, sheet.subtitle, p, "character")
        self.codex = Codex(p, sheet.summary)
        self.codex.set_before_turn(self._flush_on_turn)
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
            for listed in (*step.sections, *filter(None, (step.listed,))):
                shown[listed.key] = Shown(manner=Manner(bold=True))
                for entry in listed.entries:
                    entries[Pick(listed.key, entry.key)] = entry
            if step.table is not None:
                bought = Manner(bold=True, together=2, source="none", under=step.title)
                shown[step.key] = Shown(manner=bought)
                stage_id = step.table.stage_id
                current = actions.initial.get(stage_id) or step.table.initial_rows()
                self._tables[stage_id] = current
                entries |= xp_entries(step.key, current.rows)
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
                self._tables[step.table.stage_id] = step.table.initial_rows()
                self.codex.rebuild_later(old, partial(self._step, step))

    def flush_edit(self) -> bool:
        """Commit any open in-place edit on the active step; False if refused."""
        table = self._active_table()
        return True if table is None else table.flush_all()

    def transient_state(self) -> dict[str, Typed]:
        """The active step's live edit and held 0-xp rows, to carry across an
        in-place redraw on the same step."""
        table = self._active_table()
        if table is None:
            return {}
        if not (table.editing.xp or table.editing.specialties or table.editing.added):
            return {}
        return {table.table.stage_id: table.editing}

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

    def _step(self, step: StepView) -> QWidget:
        p = self.p
        points = BudgetView(p, self.picks.chooser(f"fact:{step.key}"))
        points.show_budget(
            Budget(meters=step.meters, facts=step.facts, phrases=step.phrases)
        )
        parts: list[QWidget] = [points]
        if (review := step.review) is not None:
            parts.append(book_text(f"{escape(review.title)}:", p))
            parts.append(_lines(review, p))
        buttons = [self._act(step, act) for act in step.acts]
        if step.table is not None:
            current = self._tables[step.table.stage_id]
            parts.append(
                AbilitiesTable(
                    step,
                    step.table,
                    current,
                    p,
                    self.table_actions,
                    self.picks,
                    points.show_budget,
                    self._remove,
                )
            )
            rows = xp_entries(step.key, current.rows)
            paid = SectionView(
                key=step.key,
                title=step.title,
                columns=("Ability",),
                entries=tuple(rows.values()),
            )
            buttons += list_buttons(
                paid, p, self.picks, self.ask, _takes_off, labels=("Edit…",)
            )
        if (listed := step.listed) is not None:
            buttons = self._listed_with(listed, parts) + buttons
        return scrolling_page(
            p,
            section(step.title, p, *parts, buttons=buttons),
            *(
                table_section(
                    each, p, self.picks, self.ask, self._listed(each), but=_takes_off
                )
                for each in step.sections
            ),
            section("Creation Checks", p, checks_view(step.checks, p)),
        )

    def _listed_with(
        self, listed: SectionView, parts: list[QWidget]
    ) -> list[QPushButton]:
        """Put what the step itself lists after its other `parts`; the buttons
        for it."""
        p, picks = self.p, self.picks
        if listed.entries:
            view = grouped_names(listed, p, picks.chooser(listed.key))
            picks.listed(listed.key, partial(mark_key, view))
            parts.append(at(view, listed.key))
        else:
            parts.append(dim_line(listed.empty, p))
        return list_buttons(listed, p, picks, self.ask, labels=listed.entry_acts)

    def _act(self, step: StepView, act: Act) -> QPushButton:
        icon: Concept = "saga" if act.intent == "move_to_play" else "edit"
        button = edit_button(act.label, self.p, partial(self.ask, act), icon)
        return at(button, step.key, act.label)

    def _listed(self, listed: SectionView) -> QWidget:
        """A section of the step as a table, the last of its columns a number.
        One that can be taken off ends in a × to do it."""
        columns, numeric = listed.columns, {len(listed.columns) - 1}
        removes = {
            row: act
            for row, entry in enumerate(listed.entries)
            for act in entry.acts
            if _takes_off(act)
        }
        rows = [(entry.key, entry.cells) for entry in listed.entries]
        model = rows_model((*columns, *([""] if removes else [])), rows, numeric)
        view = rows_view(model, self.p, self.picks.chooser(listed.key), stretch=0)
        for row, act in removes.items():
            view.setIndexWidget(model.index(row, len(columns)), self._remove(act))
        view.setAccessibleName(listed.title)
        self.picks.listed(listed.key, partial(mark_key, view))
        return at(view, listed.key)

    def _remove(self, act: Act) -> QPushButton:
        button = QPushButton("×")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        words = act.in_full.replace("Delete", "Remove", 1)
        button.setAccessibleName(words)
        set_plain_tooltip(button, words)
        button.clicked.connect(partial(self.ask, act))
        return button

    def set_compact(self, compact: bool) -> None:
        """Take less height, for a short window."""
        self.header.set_compact(compact)
        self.codex.set_compact(compact)


def _takes_off(act: Act) -> bool:
    return act.intent == "take_off"


def step_mark(mark: Mark, p: Palette) -> QIcon:
    """A step's mark on the rail, in its colour."""
    side, ratio = 20, 2.0
    pixmap = QPixmap(round(side * ratio), round(side * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setFont(serif(VALUE, symbols=True))
    painter.setPen(QColor(p[MARK_COLOURS[mark]]))
    painter.drawText(QRectF(0, 0, side, side), Qt.AlignmentFlag.AlignCenter, mark)
    painter.end()
    return QIcon(pixmap)


def book_text(words: str, p: Palette) -> TextBlock:
    """Markup in the book face at the value size, as a sheet's running text
    is; a mark, which the book face hasn't, from the symbol face."""
    block = TextBlock(words, p)
    block.setFont(serif(VALUE, symbols=True))
    return block


def _lines(passage: Passage, p: Palette) -> TextBlock:
    """A passage's lines, indented and in a fixed-pitch font."""
    return TextBlock("\n".join(f"  {escape(it)}" for it in passage.lines), p, mono=True)


def checks_view(checks: Sequence[Check], p: Palette) -> QWidget:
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
        page = text(check.citation.printed, p["label"], serif(HINT, italic=True))
        grid.addWidget(said, row, 0)
        grid.addWidget(as_written(page), row, 1, corner)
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
        for meter in budget.meters[len(self.bars) :]:
            self.bars.append(MeterBar(meter, self.p))
            self.column.addWidget(self.bars[-1])
        for bar, meter in zip(self.bars, budget.meters, strict=True):
            bar.show_meter(meter)
        said = budget.facts, budget.phrases
        if said != (self.budget.facts, self.budget.phrases):
            self._say(*said)
        self.budget = budget

    def _say(self, facts: Sequence[Fact], phrases: Sequence[Phrase]) -> None:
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
            words = "\n".join(
                f"{escape(each.words)}[b]{escape(each.stressed)}[/]" for each in phrases
            )
            column.addWidget(book_text(words, self.p))
        self.column.addWidget(self._under)


class MeterBar(QWidget):
    """A budget as a bar that fills as it is spent: in the mark colour while
    some is left, red and marked once it is over, with what it is and the sums
    beside it."""

    HEIGHT = 26

    def __init__(self, meter: Meter, p: Palette) -> None:
        super().__init__()
        self.p = p
        self.setFixedHeight(self.HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.show_meter(meter)

    def show_meter(self, meter: Meter) -> None:
        self.meter = meter
        said = f"{meter.label}: {meter.words}"
        set_plain_tooltip(self, said)
        self.setAccessibleName(said)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        meter, p = self.meter, self.p
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        whole = QRectF(self.rect())
        label_width = min(220.0, whole.width() * 0.3)
        words_width = min(200.0, whole.width() * 0.3)
        track = QRectF(
            whole.left() + label_width,
            whole.center().y() - 6,
            whole.width() - label_width - words_width - 12,
            12,
        )
        middle = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        painter.setFont(serif(LABEL, caps=True))
        painter.setPen(QColor(p["label"]))
        label = QRectF(0, 0, label_width - 8, whole.height())
        painter.drawText(label, middle, meter.label)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["track"]))
        painter.drawRoundedRect(track, 6, 6)
        if meter.spent > 0:
            share = 1.0 if meter.total <= 0 else min(meter.spent / meter.total, 1.0)
            filled = QRectF(track)
            filled.setWidth(max(track.width() * share, track.height()))
            painter.setBrush(QColor(p["text-error" if meter.over else "mark"]))
            painter.drawRoundedRect(filled, 6, 6)
        painter.setFont(serif(LABEL, symbols=True))
        painter.setPen(QColor(p["text-error" if meter.over else "label"]))
        words = QRectF(track.right() + 12, 0, words_width, whole.height())
        said = f"✘ {meter.words}" if meter.over else meter.words
        painter.drawText(words, middle, said)
        painter.end()
