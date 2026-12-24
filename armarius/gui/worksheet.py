"""The desktop Creation Worksheet: a covenant, laboratory or character In
Creation, walked through the book's steps.

It is a Codex, drawn with the sheet's own pieces: the rail lists the
steps, each marked (its one marker, the row's icon) with how its creation
checks stand; the chapter shows the chosen step as a sheet section (its
budget and what's spent as field rows, its list, and its buttons beside
its heading: Add, Edit and Delete for the row clicked and the step's
own), then its checks; the inspector shows the row clicked. The last
step's buttons end with Move to In Play. What every step shows and does
comes from the core (worksheet.py); its
buttons run the core's commands through the window, which saves the saga
and draws the page again at the same step.
"""

from __future__ import annotations

import html
from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QModelIndex, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPaintEvent, QPixmap
from PySide6.QtWidgets import (
    QLabel,
    QPushButton,
    QSizePolicy,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from .. import page_summary, seat
from .. import step_abilities as sa
from .. import worksheet as ws
from .. import worksheet_feedback as feedback
from ..commands import Command, SectionOps
from ..forms import worksheet as wf
from ..markup import PROBLEM_GLYPH, escape
from ..models import Character, Saga
from ..models.common import value_for
from ..models.holdings import HolderKind
from ..references import Fact
from ..rules import creation as rules
from ..tables import Table
from .cards import edit_button
from .character_sheet import TextBlock, aligned_parts, is_aligned
from .editing import Chooser, Run, hint_line, section, verb_buttons
from .figures import fact_grid
from .markup_html import plain, to_html
from .pages import page_header
from .step_abilities import AbilitiesTable, Drafts, Pick
from .style.pieces import scrolling_page, serif
from .style.tokens import LABEL, VALUE, XS, L, M, S
from .themes import Palette
from .widgets.buttons import set_anchor
from .widgets.codex import Codex
from .widgets.tables import table_view

#: The record kinds' icons (artwork.ICON_NAMES).
_ICONS: dict[HolderKind, str] = {
    "character": "character",
    "covenant": "covenant",
    "laboratory": "laboratory",
}


class WorksheetPage(QWidget):
    """The worksheet for `record`. `played` is called once Move to In Play
    has moved it (to leave the worksheet for the record's page)."""

    def __init__(
        self,
        saga: Saga,
        record: wf.Record,
        palette: Palette,
        run: Run = lambda _command: None,
        played: Callable[[Command], None] | None = None,
        pick: Pick = lambda _command: None,
        drafts: Drafts | None = None,
    ) -> None:
        super().__init__()
        self.saga, self.record, self.p = saga, record, palette
        self.run = run
        #: Asks a command's steps without saving; what it picked (None: none).
        self.pick = pick
        #: The window's unsaved Abilities tables (step_abilities.Draft).
        self.drafts: Drafts = drafts if drafts is not None else {}
        self.played = played or run
        outer = QVBoxLayout(self)
        outer.setContentsMargins(L, M, M, S)
        outer.setSpacing(S)
        progress = ws.progress(saga, record)
        # A record's header, so the window draws it compact on a short
        # screen as it does a record's own page.
        self.header = page_header(
            record.name,
            f"Creation Worksheet · {ws.mode(record)} · "
            + plain(ws.progress_text(saga, record, progress)).replace("\n", " · "),
            palette,
            value_for(_ICONS, ws.record_kind(record), None),
        )
        outer.addWidget(self.header)
        self.broken = broken_line(saga, record, palette, self.open_step)
        outer.addWidget(self.broken)
        self.codex = Codex(palette, page_summary.worksheet(saga, record))
        self.steps = rules.steps_for(record)
        # Each step is built when first on show (Codex.add).
        for step, status in ws.step_statuses(saga, record):
            self.codex.add(
                step.title, step_mark(status, palette), partial(self._step, step)
            )
        outer.addWidget(self.codex, 1)

    def chapters(self) -> list[str]:
        return self.codex.chapters()

    def open_step(self, key: str) -> None:
        """Show the step `key` (rules.creation's step keys)."""
        self.codex.rail.setCurrentRow([s.key for s in self.steps].index(key))

    def _step(self, step: rules.Step) -> QWidget:
        """The step as a sheet section, its own buttons beside its
        heading, then what it has spent so far and its checks."""
        saga, record, p = self.saga, self.record, self.p
        panel = ws.panel_for(record, step.key)
        budget = panel.budget(saga, record)
        bars = [MeterBar(meter, p) for meter in feedback.meters(saga, record, step.key)]
        spell_bar = next((bar for bar in bars if bar.meter.unit == "levels"), None)
        shown: list[QWidget] = [bar for bar in bars if bar is not spell_bar]
        slot = Slot()
        if budget:
            slot.put(budget_view(budget, p))
            shown.append(slot)
        own = self._own_buttons(step, panel)
        typed = isinstance(record, Character) and step.key in ws.TABLE_STEPS
        table_parts: list[QWidget] = [] if panel.table_title else shown
        if typed:
            assert isinstance(record, Character)
            # Under the meters, in the step's own section (as A4 drew it);
            # the budget lines move with the typing, as the meters do.
            table_parts.append(
                AbilitiesTable(
                    saga,
                    record,
                    step.key,
                    p,
                    run=self.run,
                    pick=self.pick,
                    inspect=lambda name, details: self.codex.inspect(
                        name, step.title, details
                    ),
                    meters=bars,
                    spell_bar=spell_bar,
                    budget=lambda after: slot.put(
                        budget_view(panel.budget(saga, after), p)
                    ),
                    drafts=self.drafts,
                )
            )
        step_list = panel.list
        if (
            typed
            and step_list is not None
            and step_list.add is None
            and not step_list.rows(saga, record)
        ):
            # Nothing the table doesn't type, and nothing to add: no list.
            step_list = None
        parts: list[QWidget] = [
            self._list(step, step_list, shown, own)
            if step_list is not None
            else section(step.title, p, *shown, buttons=own)
        ]
        if typed and panel.table_title:
            parts.extend(self._grouped(panel))
            parts.append(section(panel.table_title, p, *table_parts))
        if step.key == "virtues_flaws" and isinstance(record, Character):
            # One row chosen across both tables: choosing a Virtue takes the
            # choice from the Flaws, so Edit never acts on a row the
            # inspector isn't showing.
            chosen: list[tuple[Chooser, QTableView]] = []
            parts.extend(
                self._virtue_flaw_table(record, side, chosen)
                for side in ("Virtue", "Flaw")
            )
        if feedback.shows_ledger(record, step.key) and not (
            # The Arts grid shows the Arts the ledger would.
            isinstance(record, Character)
            and typed
            and sa.art_grid(record, step.key) is not None
        ):
            assert isinstance(record, Character)
            # A table step's Abilities are in its table: the Arts only.
            table = feedback.ledger(record, step.key, arts_only=typed)
            if table.rows or not typed:
                parts.append(
                    section(
                        "Experience So Far",
                        p,
                        table_view(table, p, lambda _row: None)
                        if table.rows
                        else hint_line("No experience spent yet.", p),
                    )
                )
        if not (typed and panel.table_title):
            parts.extend(self._grouped(panel))
        found = rules.checks(saga, record, step.key)
        parts.append(section("Creation Checks", p, book_text(ws.check_lines(found), p)))
        return scrolling_page(p, *parts)

    def _virtue_flaw_table(
        self,
        character: Character,
        side: str,
        tables: list[tuple[Chooser, QTableView]],
    ) -> QWidget:
        """One side of the worksheet, with its own chooser, Edit for the row
        chosen (or double-clicked) where it names something to change, and
        row removals. Choosing a row clears the choice in the other
        `tables` (each side adds itself)."""
        saga, p = self.saga, self.p
        rows = ws.virtue_flaw_rows(saga, character, side)
        title = f"{side}s"
        editable = not seat.read_only()
        columns = ["Name", "Tier", "Type", "Points"]
        if editable:
            columns.append("")
        chooser = Chooser()

        def inspect(index: int) -> None:
            for other, view in tables:
                if other is not chooser:
                    view.setCurrentIndex(QModelIndex())
                    other.choose(None)
            chooser.choose(index)
            row = rows[index]
            self.codex.inspect(plain(row.label), title, row.details)

        def can_edit(index: int) -> bool:
            return rows[index].edit is not None

        def edit(index: int) -> Command:
            start = rows[index].edit
            assert start is not None
            return start()

        def open_row(index: int) -> None:
            if editable and can_edit(index):
                self.run(edit(index))

        table = table_view(
            Table(
                columns,
                [list(row.cells or []) + ([""] if editable else []) for row in rows],
                markup=True,
            ),
            p,
            inspect,
            open_row,
        )
        table.setAccessibleName(title)
        tables.append((chooser, table))
        for column, width in enumerate((64, 128, 66), 1):
            table.setColumnWidth(column, width)
        buttons: list[QPushButton] = []
        if editable:
            buttons.append(
                edit_button(
                    f"Add {title}…",
                    p,
                    lambda: self.run(ws.batch_virtues_flaws(saga, character, side)),
                    "add",
                )
            )
            buttons.extend(
                verb_buttons(
                    SectionOps(rows=lambda: [plain(row.label) for row in rows]),
                    chooser,
                    self.run,
                    p,
                    more=[("Edit…", "edit", edit, can_edit)],
                )
            )
            for index, row in enumerate(rows):
                if (remove := row.delete) is None:
                    continue
                button = QPushButton("×")
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.setAccessibleName(f"Remove {plain(row.label)}")
                button.setToolTip(button.accessibleName())
                button.clicked.connect(
                    lambda _checked=False, start=remove: self.run(start())
                )
                table.setIndexWidget(
                    table.model().index(index, len(columns) - 1), button
                )
        return section(title, p, table, buttons=buttons)

    def _action_button(self, action: ws.Action) -> QPushButton:
        return set_anchor(
            edit_button(
                action.label,
                self.p,
                lambda start=action.start: self.run(start()),
                "edit",
            ),
            action.anchor,
        )

    def _grouped(self, panel: ws.Panel) -> list[QWidget]:
        """The step's titled sections of grouped buttons, each with the
        panel's line."""
        saga, record, p = self.saga, self.record, self.p
        groups: dict[str, list[QPushButton]] = {}
        for action in panel.actions(saga, record):
            if action.group:
                button = self._action_button(action)
                groups.setdefault(action.group, []).append(button)
        return [
            section(
                title,
                p,
                hint_line(panel.group_hint(saga, record), p),
                buttons=buttons,
            )
            for title, buttons in groups.items()
        ]

    def _own_buttons(self, step: rules.Step, panel: ws.Panel) -> list[QPushButton]:
        """The step's own buttons (its panel's ungrouped actions; Move to In
        Play on the last step), drawn as a section's are."""
        saga, record, p = self.saga, self.record, self.p
        buttons = [
            self._action_button(action)
            for action in panel.actions(saga, record)
            if not action.group
        ]
        if step is self.steps[-1]:
            buttons.append(
                edit_button(
                    "Move to In Play",
                    p,
                    lambda: self.played(wf.move_to_play(saga, record)),
                    "saga",
                )
            )
        return buttons

    def _list(
        self,
        step: rules.Step,
        step_list: ws.StepList,
        above: list[QWidget],
        own: list[QPushButton],
    ) -> QWidget:
        """The step's list under `above` (its budget), with Add, and Edit
        and Delete for the row clicked (greyed out on a row that can't
        take them), then the step's `own` buttons."""
        saga, record, p = self.saga, self.record, self.p
        rows = step_list.rows(saga, record)
        chooser = Chooser()
        add = step_list.add
        ops = SectionOps(
            add=(lambda: add(saga, record)) if add is not None else None,
            rows=lambda: [plain(row.label).strip().split("  ")[0] for row in rows],
            anchor=step_list.anchor,
        )

        def verb(which: str) -> Callable[[int], Command]:
            def start(index: int) -> Command:
                act = getattr(rows[index], which)
                assert act is not None
                return act()

            return start

        more = []
        if step_list.edit_label is not None:
            more.append(
                (
                    step_list.edit_label,
                    "edit",
                    verb("edit"),
                    lambda index: rows[index].edit is not None,
                )
            )
        more.append(
            (
                step_list.delete_label,
                "delete",
                verb("delete"),
                lambda index: rows[index].delete is not None,
            )
        )

        def show(index: int) -> None:
            chooser.choose(index)
            row = rows[index]
            name = (
                plain(row.cells[0]).strip()
                if row.cells
                else plain(row.label).strip().split("  ")[0]
            )
            self.codex.inspect(name, step.title, row.details or escape(name))

        table = Table(
            step_list.columns,
            [row.cells or [row.label] for row in rows],
            [None if row.heading else index for index, row in enumerate(rows)],
            markup=True,
        )
        body: QWidget = (
            table_view(table, p, show) if rows else hint_line(step_list.hint, p)
        )
        verbs = verb_buttons(
            ops,
            chooser,
            self.run,
            p,
            nouns=(step_list.add_label, "", ""),
            more=more,
        )
        return section(step.title, p, *above, body, buttons=[*verbs, *own])


def step_mark(status: rules.StepStatus, p: Palette) -> QIcon:
    """A step's one marker on the rail: the core's glyph for how its
    checks stand (forms.worksheet.MARK_GLYPHS), in its colour."""
    glyph, colour = wf.MARK_GLYPHS[status]
    side, ratio = 20, 2.0
    pixmap = QPixmap(round(side * ratio), round(side * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setFont(serif(VALUE, symbols=True))
    painter.setPen(QColor(p[colour]))
    painter.drawText(QRectF(0, 0, side, side), Qt.AlignmentFlag.AlignCenter, glyph)
    painter.end()
    return QIcon(pixmap)


def book_text(words: str, p: Palette) -> TextBlock:
    """Core text (app markup) in the book face at the value size, as a
    sheet's running text is; a check's mark, which the book face hasn't,
    from the symbol face."""
    block = TextBlock(words, p)
    block.setFont(serif(VALUE, symbols=True))
    return block


def budget_view(words: str, p: Palette) -> QWidget:
    """A step's budget: its `label: value` lines as the sheet's field rows
    (small-caps labels over their values, fact_grid), the core's indented
    columns (a tally) in a fixed-pitch font so they line up, and any other
    line as text in the book face."""
    runs: list[tuple[str, list[str]]] = []
    for line in words.splitlines():
        kind = (
            "aligned"
            if is_aligned(line)
            else "columns"
            if line.startswith("  ")
            else "text"
        )
        if runs and runs[-1][0] == kind:
            runs[-1][1].append(line)
        else:
            runs.append((kind, [line]))
    parts = [_run_view(kind, lines, p) for kind, lines in runs]
    if len(parts) == 1:
        return parts[0]
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(XS)
    for part in parts:
        column.addWidget(part)
    return box


class Slot(QWidget):
    """A place on the page whose one widget can be swapped for another (a
    step's budget lines, drawn again as the Abilities table is typed in)."""

    def __init__(self) -> None:
        super().__init__()
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self.shown: QWidget | None = None

    def put(self, widget: QWidget) -> None:
        if self.shown is not None:
            self._layout.removeWidget(self.shown)
            self.shown.hide()
            self.shown.deleteLater()
        self._layout.addWidget(widget)
        self.shown = widget


def _run_view(kind: str, lines: list[str], p: Palette) -> QWidget:
    """One run of a budget's lines, by its kind (budget_view)."""
    if kind == "aligned":
        parts = list(map(aligned_parts, lines))
        facts = [Fact(label, plain(value).strip()) for label, value in parts]
        grid = fact_grid(facts, p)
        # A value's own markup (a total's bold) stays: fact_grid sets plain
        # words, each fact's label then its value.
        values = grid.findChildren(QLabel)[1::2]
        for shown, fact, (_, value) in zip(values, facts, parts, strict=True):
            if value.strip() != fact.value and not fact.missing:
                shown.setTextFormat(Qt.TextFormat.RichText)
                shown.setText(to_html(value.strip(), p))
        return grid
    if kind == "columns":
        return TextBlock("\n".join(lines), p, mono=True)
    return book_text("\n".join(lines), p)


class MeterBar(QWidget):
    """A step's budget as a bar that fills as it is spent: in the mark
    colour while some is left, red once it is over, with what it is and the sums beside it."""

    HEIGHT = 26

    def __init__(self, meter: feedback.Meter, p: Palette) -> None:
        super().__init__()
        self.meter, self.p = meter, p
        self.setFixedHeight(self.HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setToolTip(f"{meter.label}: {meter.words()}")

    def show_meter(self, meter: feedback.Meter) -> None:
        """Show `meter` instead: the budget as typed, before it is saved."""
        self.meter = meter
        self.setToolTip(f"{meter.label}: {meter.words()}")
        self.update()

    def colour(self) -> str:
        return self.p["text-error"] if self.meter.over else self.p["mark"]

    @staticmethod
    def label_font() -> QFont:
        """What the bar is, labelled as a sheet's field is (fact_grid)."""
        return serif(LABEL, caps=True)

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
        painter.setFont(self.label_font())
        painter.setPen(QColor(p["label"]))
        painter.drawText(
            QRectF(0, 0, label_width - 8, whole.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            meter.label,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["track"]))
        painter.drawRoundedRect(track, 6, 6)
        share = 1.0 if meter.total <= 0 else min(meter.spent / meter.total, 1.0)
        if meter.spent > 0:
            filled = QRectF(track)
            filled.setWidth(max(track.width() * share, track.height()))
            painter.setBrush(QColor(self.colour()))
            painter.drawRoundedRect(filled, 6, 6)
        painter.setFont(serif(LABEL))
        painter.setPen(QColor(p["text-error"] if meter.over else p["label"]))
        painter.drawText(
            QRectF(track.right() + 12, 0, words_width, whole.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            f"{PROBLEM_GLYPH} {meter.words()}" if meter.over else meter.words(),
        )
        painter.end()


def broken_line(
    saga: Saga, record: wf.Record, p: Palette, open_step: Callable[[str], None]
) -> QLabel:
    """One line naming each step with a broken creation rule and how many,
    each a link to that step (its rules in the tooltip); hidden while none
    is broken."""
    found = feedback.broken(saga, record)
    by_step: dict[str, list[feedback.Broken]] = {}
    for rule in found:
        by_step.setdefault(rule.step, []).append(rule)
    colour = p["text-error"]
    links = "  ·  ".join(
        f'<a href="{step}" style="color:{colour}">'
        f"{html.escape(rules[0].step_title)} ({len(rules)})</a>"
        for step, rules in by_step.items()
    )
    line = QLabel(f'<span style="color:{colour}">Rules broken: </span>{links}')
    line.setTextFormat(Qt.TextFormat.RichText)
    line.setWordWrap(True)
    line.setFont(serif(VALUE, italic=True))
    line.setToolTip("\n".join(rule.words() for rule in found))
    line.linkActivated.connect(open_step)
    line.setVisible(bool(found))
    return line
