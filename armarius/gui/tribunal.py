"""The desktop Tribunal page in the Codex layout: a header with its name, when it
next meets and its facts, over its chapters: the Roster of its covenants and magi of
note, worked out from the covenants that belong to it, its Docket of cases, the
Meeting being held, its Peripheral Code, its Treasury, its Diary, and Manage.

What it says comes from the shared core (sheets/tribunal.py), and its
buttons run the core's forms (forms/tribunal.py)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from functools import partial
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .. import (
    acta,
    artwork,
    hall,
    meeting,
    meeting_run,
    page_summary,
    seat,
    section_verbs,
    tribunal_packages,
    tribunal_proxies,
    tribunals,
    viewing,
    vote_fixes,
    world,
)
from .. import page_lists as pls
from ..commands import Act, Command, Form, Refuse, SectionOps, Then, followed, notes
from ..forms import polemic as polemic_forms
from ..forms import proxy as proxy_forms
from ..forms import secrets as secret_forms
from ..forms import tribunal as tribunal_forms
from ..forms import wizards_war
from ..markup import aligned, escape, markdown_text
from ..models import Case, Covenant, Saga, Tribunal, TribunalDiaryEntry
from ..sections import (
    BUSINESS_SECTION,
    CASES_SECTION,
    CODE_SECTION,
    PAST_CASES_SECTION,
    ROSTER_SECTION,
    TREASURY_SECTION,
    TRIB_DIARY_SECTION,
    VOTE_SECTION,
)
from ..sheets import character as cs
from ..sheets import tribunal as tribunal_sheet
from ..sheets.tribunal import Grid
from ..tribunal_packages.rhine import gild_tree
from . import hall as gui_hall
from . import marks, motion, print_sheet
from .bookmark import with_bookmark
from .cards import edit_button
from .diary_list import diary_list
from .editing import (
    Chooser,
    RowVerb,
    Run,
    empty_line,
    opening,
    record_at,
    section,
    verb_buttons,
)
from .figures import fact_grid
from .hall import GrandHall, OpeningCard
from .ledger_rows import ledger_rows
from .manage import RecordControls
from .markup_html import to_html
from .pages import HeaderSymbol, RecordHeader, record_header
from .polemic import ArgumentsChapter
from .record_sections import secrets_chapter
from .sections import prose
from .sheet_parts import TextBlock
from .style.pieces import (
    FILTER,
    PAGE_MARGIN,
    light_chip,
    pill,
    scrolling_page,
    serif,
    text,
)
from .style.tokens import LABEL, VALUE, XS, L, M, S
from .themes import Palette
from .widgets.buttons import ToggleSwitch, changing_button, set_anchor
from .widgets.codex import Codex
from .widgets.tables import table_view


def _none(words: str, p: Palette) -> QLabel:
    return text(words, p["dim"], serif(VALUE, italic=True), wrap=True)


#: How long the proxies stepper rests before its count is kept (ms).
PROXIES_SETTLE_MS = 400

#: How many of each debate's rows its case panel has shown, by saga,
#: Tribunal, case and first line: a row comes in once, and is there after.
SHOWN: dict[tuple[str, str, str, str], int] = {}
#: The pause before each new row of a debate comes in (ms).
ROW_MS = 600

#: Each Hold unattended under way, by saga and Tribunal: a page drawn
#: while it runs shows its step in the step bar, and takes no clicks.
UNATTENDED: dict[tuple[str, str], meeting_run.Unattended] = {}
#: The pause between the steps Hold unattended holds, each shown in the
#: step bar as it is held (ms).
UNATTENDED_STEP_MS = 150


#: How the window runs a step of Hold unattended for a saga, quietly (no
#: sound, the page not drawn again), then hands on the page on show:
#: False, run nothing, once another saga (or another copy of it) is open.
HeldRun = Callable[[Saga, Command, Callable[[QWidget | None], None]], bool]


def hold_unattended(page: TribunalPage) -> None:
    """Hold unattended's run, a step at a time on the event loop (the saga
    is only ever changed there, never beside the desktop's own timers).
    Each step is held through the window's run, which saves it: while a
    form is open elsewhere the run waits for it, and the next tick tries
    again. The step bar says which step is being held; once the meeting
    is closed, or it stops, the page is drawn again and how each case
    ended is told. A step that fails stops the run, and says why."""
    saga, tribunal, run, held_run = page.saga, page.tribunal, page.run, page.held_run
    key = (saga.id, tribunal.id)
    held = meeting_run.Unattended(saga, tribunal)
    UNATTENDED[key] = held
    timer = QTimer(page.window())
    timer.setInterval(UNATTENDED_STEP_MS)
    # The window closed mid-run takes the timer with it: each step held
    # was saved, and a page drawn again takes clicks.
    timer.destroyed.connect(lambda: UNATTENDED.pop(key, None))

    def stop() -> None:
        timer.stop()
        timer.deleteLater()
        UNATTENDED.pop(key, None)

    def one_step() -> Any:
        try:
            held.step()
        except Exception as error:  # noqa: BLE001 - said, and the run ends
            held.stopped = f"{type(error).__name__}: {error}"
        return None

    finished: list[bool] = []

    def told() -> Any:
        finished.append(True)
        # Ended before the page is drawn again, so that it takes clicks.
        UNATTENDED.pop(key, None)
        return notes(*(escape(line) for line in held.finish()))

    def shown_now(shown: QWidget | None) -> None:
        # Saved, the page isn't drawn again for each step: the step bar of
        # the Tribunal's page, if it is the one on show, says which is next.
        if isinstance(shown, TribunalPage) and shown.tribunal.id == tribunal.id:
            shown.show_unattended(held.now())

    def tick() -> None:
        if held.done:
            # Told once the window runs it (a form open elsewhere first).
            run(Act(told, title=meeting_run.HOLD_UNATTENDED))
            if finished:
                stop()
            return
        step = Act(one_step, title=meeting_run.HOLD_UNATTENDED)
        if held_run is None:
            run(step)
        elif not held_run(saga, step, shown_now):
            stop()

    timer.timeout.connect(tick)
    timer.start()


def what_happens(markup: str, p: Palette) -> QWidget:
    """A What happens toggle (a FILTER pill, as on each step's form) over
    `markup`, which shows only while it is on."""
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, S, 0, 0)
    column.setSpacing(S)
    rest = TextBlock(markup, p)
    rest.setFont(serif(VALUE))  # the inspector's own face, as the line above
    rest.setVisible(False)

    def flip() -> None:
        on = rest.isHidden()
        light_chip(button, on, p["label"], p)
        rest.setVisible(on)

    button = pill(FILTER, "What happens", p["label"], p, on_click=flip)
    button.setObjectName("what-happens")
    row = QHBoxLayout()
    row.addWidget(button)
    row.addStretch(1)
    column.addLayout(row)
    column.addWidget(rest)
    return box


def roll_controls(
    saga: Saga, tribunal: Tribunal, covenant: Covenant, p: Palette, run: Run
) -> QWidget:
    """Under a covenant chosen at the roll call: a stepper for the proxies
    it carries, the Presiding Quaesitor's ruling on them and, where the
    Tribunal's customs ask one, a switch for whether it shows its
    credential. Each change is kept at once."""
    record = meeting.record(saga, tribunal)
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, S, 0, 0)
    grid.setHorizontalSpacing(M)
    grid.setVerticalSpacing(S)

    def change(make: Callable[[], None]) -> None:
        run(meeting.at_the_roll(tribunal, make))

    def label(words: str, row: int, field: QWidget) -> None:
        name = text(words, p["label"], serif(LABEL, caps=True))
        name.setBuddy(field)
        field.setAccessibleName(words)
        grid.addWidget(name, row, 0)
        grid.addWidget(field, row, 1, Qt.AlignmentFlag.AlignLeft)

    proxies = QSpinBox()
    proxies.setRange(0, 999)
    proxies.setValue(meeting.carried(tribunal, record, covenant))
    # Kept once typed, not at each figure typed, and once the arrows have
    # rested, not at each step: keeping it draws the page (and the
    # stepper) again.
    proxies.setKeyboardTracking(False)
    settle = QTimer(box)
    settle.setSingleShot(True)
    settle.setInterval(PROXIES_SETTLE_MS)
    #: The count waiting for the stepper to rest (None: nothing waits).
    pending: list[int | None] = [None]

    def keep() -> None:
        count, pending[0] = pending[0], None
        if count is not None:
            change(lambda: meeting.set_proxies(saga, tribunal, covenant, count))

    def stepped(count: int) -> None:
        pending[0] = count
        settle.start()

    settle.timeout.connect(keep)
    proxies.valueChanged.connect(stepped)
    # Taken away before it rests (another wedge chosen), the count is
    # still kept, once the inspector has moved on.
    box.destroyed.connect(lambda: QTimer.singleShot(0, keep))
    label("Proxies", 0, proxies)
    ruling = QComboBox()
    ruling.addItems(list(meeting.RULINGS))
    ruling.setCurrentText(meeting.ruling(record, covenant))
    ruling.setEnabled(meeting.carried(tribunal, record, covenant) > 0)
    ruling.currentTextChanged.connect(
        lambda choice: change(
            lambda: meeting.set_ruling(saga, tribunal, covenant, choice)
        )
    )
    label("Quaesitor", 1, ruling)
    credential = tribunal_packages.of(tribunal).credential
    if credential:
        showing = meeting.shows(saga, tribunal, record, covenant)
        switch = ToggleSwitch(
            showing,
            p,
            lambda: change(
                lambda: meeting.set_shows(saga, tribunal, covenant, not showing)
            ),
        )
        label(f"Shows its {credential}", 2, switch)
    grid.setColumnStretch(2, 1)
    return box


class TribunalPage(QWidget):
    """A Tribunal in the Codex layout."""

    def __init__(
        self,
        saga: Saga,
        tribunal: Tribunal,
        p: Palette,
        run: Run = lambda _command: None,
        controls: RecordControls | None = None,
        held_run: HeldRun | None = None,
    ) -> None:
        super().__init__()
        self.saga, self.tribunal, self.p, self.run = saga, tribunal, p, run
        #: The window's quiet run, for Hold unattended's steps; without
        #: one, each step is run as any other.
        self.held_run = held_run
        outer = QVBoxLayout(self)
        outer.setContentsMargins(L, M, M, S)
        outer.setSpacing(S)
        outer.addWidget(
            with_bookmark(self._header(), controls.bookmark(p) if controls else None)
        )
        self.codex = Codex(p, page_summary.tribunal(saga, tribunal))
        self.ops = section_verbs.ops_of(saga, tribunal)
        # Either section's Hold may hold the roll call and open the meeting.
        for opens in (BUSINESS_SECTION, VOTE_SECTION):
            self.ops[opens] = self._with_opening_card(self.ops[opens])
        # Each chapter is built when first on show (Codex.add).
        self.codex.add("Roster", "tribunal", self._roster)
        self.codex.add("History", "history", self._history)
        self.codex.add("Docket", "worksheet", self._docket)
        # Polemic (Transforming Mythic Europe), while its book is in play.
        if polemic_forms.tab_offered(saga):
            self.codex.add(
                "Arguments",
                "worksheet",
                partial(ArgumentsChapter, saga, tribunal, p, run, self.codex.inspect),
            )
        self.codex.add("Meeting", "tribunal", self._meeting)
        self.codex.add("Peripheral Code", "lab_text", self._code)
        self.codex.add("Treasury", "income", self._treasury)
        for extra in tribunal_packages.of(tribunal).tabs:
            self.codex.add(extra.title, extra.icon, partial(self._package_tab, extra))
        self.codex.add("Diary", "year", self._diary)
        if secret_forms.shown(tribunal):
            self.codex.add(
                secret_forms.tab_title(tribunal),
                "secrets",
                partial(secrets_chapter, saga, tribunal, p, run),
            )
        if controls is not None:
            self.codex.add("Manage", "manage", partial(controls.chapter, p))
        outer.addWidget(self.codex, 1)
        #: The step bar's Now line, which Hold unattended sets as it runs.
        self.now_line: TextBlock | None = None
        # While Hold unattended runs, the page takes no clicks.
        self.setEnabled((saga.id, tribunal.id) not in UNATTENDED)

    def show_unattended(self, now: str) -> None:
        """The step Hold unattended is holding, in the step bar."""
        if self.now_line is not None:
            self.now_line.setText(to_html(aligned([("Now", escape(now))]), self.p))

    def chapters(self) -> list[str]:
        return self.codex.chapters()

    def _package_tab(self, extra: tribunal_packages.PackageTab) -> QWidget:
        """A chapter the Tribunal's package adds (tribunal_packages)."""
        return scrolling_page(
            self.p,
            *self._package_words(extra),
            *(self._package_list(entry) for entry in extra.lists),
        )

    def _edit(self) -> None:
        self.run(tribunal_forms.edit_tribunal_form(self.saga, self.tribunal))

    def _package_words(self, extra: tribunal_packages.PackageTab) -> list[QWidget]:
        """A package tab's section of words, if it has one: its facts, what
        it says, and its More commands as its own buttons."""
        words = extra.text
        if words is None:
            return []
        saga, tribunal, p = self.saga, self.tribunal, self.p
        facts = [cs.Fact(k, v) for k, v in words.facts(saga, tribunal)]
        said = TextBlock(words.text(saga, tribunal), p)
        said.setFont(serif(VALUE))
        edits = {
            verb.label: lambda build=verb.build: self.run(build(saga, tribunal, 0))
            for verb in words.more
        }
        return [section(words.title, p, fact_grid(facts, p, 3), said, edits=edits)]

    def _package_list(self, entry: tribunal_packages.PackageList) -> QWidget:
        """A package's list: ruled off as ledger entries when it gives them
        as cards, else a table; the chosen row shows in the inspector. A
        list whose rows name a record opens it, by Open or a double-click."""
        saga, tribunal, p = self.saga, self.tribunal, self.p
        title = entry.section_title(saga, tribunal)
        grid = entry.grid(saga, tribunal)
        info = entry.info
        cards = entry.cards(saga, tribunal) if entry.cards is not None else []
        named = entry.opens
        opens = (lambda row: named(saga, tribunal, row)) if named is not None else None

        def inspect(row: int) -> None:
            if info is None or row >= len(grid.rows):
                return
            # The panel's first line names the row: the inspector's title
            # and the line under it say so instead.
            lines = info(saga, tribunal, row).split("\n")
            name, under = (
                (cards[row].title, cards[row].meta)
                if row < len(cards)
                else (grid.rows[row][0], grid.rows[row][1])
            )
            self.codex.inspect(name, under, "\n".join(lines[1:]))

        if not cards:
            return self._grid(
                title,
                grid,
                entry.section_id,
                inspect if info is not None else None,
                more=self._package_more(entry),
                opens=opens,
            )
        chooser = Chooser()
        more, on_open = opening(self.run, opens, self._package_more(entry))
        body = ledger_rows(cards, p, chooser, inspect, on_open)
        buttons = verb_buttons(
            self.ops[entry.section_id], chooser, self.run, p, more=more
        )
        return section(title, p, body, buttons=buttons)

    def _package_more(self, entry: tribunal_packages.PackageList) -> list[RowVerb]:
        """A package list's More commands, as buttons on its chosen row."""
        saga, tribunal = self.saga, self.tribunal
        return [
            (
                verb.label,
                "edit",
                lambda row, build=verb.build: build(saga, tribunal, row),
                lambda _row: True,
            )
            for verb in entry.more
        ]

    def _grid(
        self,
        title: str,
        grid: Grid,
        section_id: str | None,
        on_choose: Callable[[int], None] | None = None,
        more: Sequence[RowVerb] = (),
        opens: Callable[[int], object | None] | None = None,
    ) -> QWidget:
        """`grid` as a table under `title`, with its section's Add, Edit
        and Delete (and `more`) acting on the row chosen. Given `opens`
        (the record a row names, None for none), Open follows them, on a
        list with no section too, and a double-click on a row opens it."""
        p = self.p
        chooser = Chooser()
        ops = self.ops[section_id] if section_id is not None else None
        more, on_open = opening(self.run, opens, more)
        if opens is not None and ops is None:
            ops = SectionOps(rows=grid.names_by_key)

        def choose(row: int) -> None:
            chooser.choose(row)
            if on_choose is not None:
                on_choose(row)
            elif text := grid.row_text(row):
                # A list with no inspector of its own shows its row in full,
                # a gild with its symbol.
                name = grid.rows[grid.keys.index(row)][0]
                tree = gild_tree(name) if grid.columns[0] == "Gild" else None
                symbol = marks.gild_pixmap(tree, p["heading"], 96) if tree else None
                self.codex.inspect(name, title, text, symbol)

        if grid.rows:
            body = table_view(grid.table(), p, choose, on_open)
        elif section_id is not None:
            body = empty_line(self.ops[section_id], p, otherwise=grid.empty)
        else:
            body = _none(grid.empty, p)
        buttons = (
            verb_buttons(ops, chooser, self.run, p, more=more)
            if ops is not None
            else []
        )
        return section(title, p, body, buttons=buttons)

    def _show_covenant(self, row: int) -> None:
        members = tribunals.covenants_of(self.saga, self.tribunal)
        if row >= len(members):
            return
        covenant = members[row]
        summary = covenant.summary.strip() or "Nothing written about it yet."
        self.codex.inspect(
            covenant.name,
            f"{covenant.detail} · {world.votes_text(self.saga, covenant)} votes",
            markdown_text(summary),
        )

    def _show_magus(self, row: int) -> None:
        magus = tribunal_sheet.magi_of_note(self.saga, self.tribunal)[row]
        self.codex.inspect(
            magus.name, magus.detail, cs.statblock_text(self.saga, magus)
        )

    def _show_case(self, cases: Callable[[], list[Case]]) -> Callable[[int], None]:
        def show(row: int) -> None:
            case = cases()[row]
            self.codex.inspect(
                case.title,
                case.kind.title(),
                tribunal_sheet.case_text(self.saga, self.tribunal, case),
            )

        return show

    def _show_ruling(self, row: int) -> None:
        rulings = self.tribunal.rulings
        if row >= len(rulings):
            return
        ruling = rulings[row]
        self.codex.inspect(
            ruling.title,
            "Peripheral Code",
            tribunal_sheet.ruling_text(self.tribunal, ruling),
        )

    def _show_diary_entry(self, row: int) -> None:
        diary = self.tribunal.diary
        if row >= len(diary):
            return
        entry = diary[row]
        self.codex.inspect(
            entry.title,
            world.when_text(entry.year, entry.season),
            tribunal_sheet.diary_text(entry),
        )

    def _header(self) -> RecordHeader:
        p, t = self.p, self.tribunal
        box = self.header = record_header(
            tribunals.title(t),
            f"Next meeting: {tribunal_sheet.next_meeting(t)}",
            p,
            HeaderSymbol(artwork.icon("tribunal"), p["heading"], 56),
        )
        row = box.row
        # When and where it meets is the line under the name.
        facts = [
            f
            for f in tribunal_sheet.facts(self.saga, t)
            if f.label not in ("Next meeting", "Meeting place")
        ]
        row.addWidget(fact_grid(facts, p, 2))
        # The record's own Edit, as on a character's or covenant's page.
        self.edit_tribunal = changing_button("Edit", p, self._edit)
        self.edit_tribunal.setToolTip("Edit Tribunal")
        row.addWidget(self.edit_tribunal, 0, Qt.AlignmentFlag.AlignTop)
        return box

    def _roster(self) -> QWidget:
        p, saga, t = self.p, self.saga, self.tribunal
        lede, rest = tribunal_sheet.summary_parts(t)
        said = (
            [prose(lede, p)]
            if lede
            else [_none("Not written yet: edit the Tribunal to say.", p)]
        )
        if rest:
            said.append(_none(tribunal_sheet.MORE_UNDER_HISTORY, p))
        return scrolling_page(
            p,
            section("In the Saga", p, *said),
            self._grid(
                tribunal_sheet.roster_title(saga, t),
                tribunal_sheet.roster_grid(saga, t),
                ROSTER_SECTION,
                self._show_covenant,
                opens=record_at(lambda: tribunals.covenants_of(saga, t)),
            ),
            self._grid(
                tribunal_sheet.magi_title(saga, t),
                tribunal_sheet.magi_grid(saga, t),
                None,
                self._show_magus,
                opens=record_at(lambda: tribunal_sheet.magi_of_note(saga, t)),
            ),
        )

    def _history(self) -> QWidget:
        p, history = self.p, self.tribunal.history.strip()
        _lede, rest = tribunal_sheet.summary_parts(self.tribunal)
        continued = (
            [section("In the Saga, continued", p, prose(rest, p, initial=False))]
            if rest
            else []
        )
        return scrolling_page(
            p,
            *continued,
            section(
                "History",
                p,
                prose(history, p)
                if history
                else _none("Not written yet: edit the Tribunal to tell it.", p),
            ),
        )

    def _docket(self) -> QWidget:
        saga, t = self.saga, self.tribunal
        withdraw: RowVerb = (
            "Withdraw",
            "delete",
            lambda row: tribunal_forms.withdraw_case(t, row),
            lambda _row: True,
        )
        war_end: RowVerb = (
            wizards_war.TITLE,
            "combat",
            lambda row: wizards_war.end_form(saga, t, row),
            lambda row: wizards_war.is_war(t, row),
        )
        return scrolling_page(
            self.p,
            self._grid(
                tribunal_sheet.cases_title(t),
                tribunal_sheet.cases_grid(saga, t),
                CASES_SECTION,
                self._show_case(lambda: tribunal_sheet.open_cases(t)),
                more=[withdraw, war_end],
            ),
            self._grid(
                tribunal_sheet.past_title(t),
                tribunal_sheet.past_grid(t),
                PAST_CASES_SECTION,
                self._show_case(lambda: tribunal_sheet.closed_cases(t)),
            ),
        )

    def _show_step(self, row: int) -> None:
        self.codex.inspect(
            meeting.title(self.saga, self.tribunal),
            "",
            meeting.step_text(self.saga, self.tribunal, row),
        )

    def _show_in_hall(self, bench: hall.Bench | None, chosen: hall.Seat | None) -> None:
        """A seat or a covenant's wedge chosen in the Hall; with nothing
        chosen, what is in hand. While the roll is called a covenant's
        wedge has its proxies, the Quaesitor's ruling on them and (where
        the customs ask one) its credential to set."""
        if bench is None:
            self._show_in_hand()
            return
        card = (
            hall.seat_card(bench, chosen)
            if chosen is not None
            else hall.bench_card(bench)
        )
        facts = aligned([(label, escape(value)) for label, value in card.facts])
        covenant = bench.covenant
        controls = (
            roll_controls(self.saga, self.tribunal, covenant, self.p, self.run)
            if chosen is None
            and isinstance(covenant, Covenant)
            and meeting.at_roll_call(self.tribunal)
            and not seat.read_only()
            else self._betrayal(chosen)
            if chosen is not None
            else self._set_votes(bench)
        )
        # With the roll call's controls under the words, the covenant's
        # account is left out so they stay in sight.
        summary = (
            f"\n\n{markdown_text(card.summary)}"
            if card.summary and controls is None
            else ""
        )
        self.codex.inspect(card.title, card.subtitle, facts + summary, extra=controls)

    def _betrayal(self, chosen: hall.Seat | None) -> QWidget | None:
        """For the storyguide, on a seat held by proxy under its owner's
        direction: whether its holder betrays that direction."""
        saga, t = self.saga, self.tribunal
        cast = chosen.cast if chosen is not None else None
        if cast is None or not vote_fixes.may_betray(saga, t, cast):
            return None
        owner = cast.owner_id
        on = vote_fixes.betrays(t, owner)
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, S, 0, 0)
        row.setSpacing(S)
        switch = ToggleSwitch(
            on,
            self.p,
            lambda: self.run(vote_fixes.set_betrayal(saga, t, owner, not on)),
        )
        switch.setObjectName("betrays")
        row.addWidget(switch)
        row.addWidget(text("Betrays the direction", self.p["label"], serif(LABEL)))
        row.addStretch(1)
        return box

    def _set_votes(self, bench: hall.Bench) -> QWidget | None:
        """For the storyguide, on a wedge with the vote in hand: Set votes,
        the menu of sides for its every seat (the wedge clicked again asks
        it too, and it drops from here)."""
        saga, t = self.saga, self.tribunal
        if not vote_fixes.may_fix(saga, t):
            return None
        button = edit_button(
            "Set votes", self.p, lambda: self._again(bench, None), "edit"
        )
        return set_anchor(button, vote_fixes.WEDGE_ANCHOR)

    def _show_in_hand(self) -> None:
        """The case being heard or voted on, else the step in hand."""
        saga, t = self.saga, self.tribunal
        case = meeting.case_in_hand(t)
        if case is not None:
            asks = "".join(f"\n{line}" for line in vote_fixes.asks_lines(saga, t))
            # One line; the case in full under What happens.
            self.codex.inspect(
                case.title,
                f"{case.kind.title()}, in hand",
                escape(meeting.in_hand_line(t)) + asks,
                extra=what_happens(tribunal_sheet.case_text(saga, t, case), self.p),
            )
            return
        self.codex.inspect(
            meeting.title(saga, t),
            "",
            meeting.step_text(saga, t, meeting.in_hand_row(t)),
        )

    def _mark(self, bench: hall.Bench, chosen: hall.Seat) -> None:
        """A seat clicked at the roll call: its magus marked absent, or
        present again."""
        saga, t, covenant = self.saga, self.tribunal, bench.covenant
        assert isinstance(covenant, Covenant)
        away, place = hall.marking(bench, chosen)
        if place is not None:
            # The seat that changes is the one shown.
            gui_hall.CHOSEN[(saga.id, t.id)] = (covenant.id, place)
        self.run(
            meeting.at_the_roll(
                t,
                lambda: meeting.mark_absent(
                    saga, t, covenant, chosen.magus_id, absent=away
                ),
            )
        )

    def _again(self, bench: hall.Bench, chosen: hall.Seat | None) -> None:
        """A seat or wedge clicked again once the roll is called: the seat
        turns the other way (and stays chosen where its side moves it to),
        the wedge drops a menu of sides for every seat."""
        saga, t = self.saga, self.tribunal
        if chosen is None:
            casts = [s.cast for s in bench.seats if s.cast is not None]
            self.run(vote_fixes.wedge_menu(saga, t, bench.covenant, casts))
            return
        cast = chosen.cast
        if cast is None:
            return

        def keep_chosen() -> None:
            # Seats are sorted by side, so the flipped one moves.
            for found in hall.benches(
                saga, t, meeting.record(saga, t), meeting.case_in_hand(t)
            ):
                if found.covenant.id != bench.covenant.id:
                    continue
                for place, s in enumerate(found.seats):
                    if s.cast is not None and s.cast.key == cast.key:
                        gui_hall.CHOSEN[(saga.id, t.id)] = (bench.covenant.id, place)

        self.run(vote_fixes.flip(saga, t, cast, keep_chosen))

    def _mark_officer(self, speaker: hall.Speaker) -> None:
        """The Praeco's or Presiding Quaesitor's disc clicked at the roll
        call: they answer with their covenant, so are marked absent or
        present again there."""
        saga, t = self.saga, self.tribunal
        home = meeting.home_in_roll(saga, t, speaker.magus_id)
        if home is None:
            return
        self.run(
            meeting.at_the_roll(
                t,
                lambda: meeting.mark_absent(
                    saga, t, home, speaker.magus_id, absent=not speaker.out
                ),
            )
        )

    def _step_bar(self) -> QWidget:
        """Over the meeting, where the page doesn't scroll it away: the step in
        hand, Abandon, Hold unattended, Quick hold and Hold (the main button, at the
        end), which holds the step in hand (with no meeting open, the roll call).
        While Hold unattended runs, the step it is holding."""
        p, saga, t = self.p, self.saga, self.tribunal
        bar = meeting.step_bar(saga, t)
        running = UNATTENDED.get((saga.id, t.id))
        words = running.now() if running is not None else bar.words
        self.now_line = TextBlock(aligned([("Now", escape(words))]), p)
        ops = self.ops[BUSINESS_SECTION]
        buttons = []
        if bar.opened and ops.remove is not None:
            remove = ops.remove
            buttons.append(
                edit_button("Abandon", p, lambda: self.run(remove(0)), "delete")
            )
        if ops.edit is not None:
            edit = ops.edit

            def hold() -> None:
                # A case is held with no form: its hearing's debate rolled,
                # its vote held as it stands. Any other step opens its form.
                if meeting.case_in_hand(t) is not None:
                    self.run(meeting.hold_the_case(saga, t))
                else:
                    self.run(edit(meeting.in_hand_row(t)))

            def quick() -> None:
                # At the roll call, or in a debate, it is Hold: the roll
                # call opens the meeting, with its card.
                if meeting_run.quick_hold_is_hold(t):
                    hold()
                else:
                    self.run(meeting_run.quick_hold(saga, t))

            def unattended() -> None:
                self.run(
                    meeting_run.hold_unattended(
                        saga, t, start=lambda: hold_unattended(self)
                    )
                )

            alone = edit_button(meeting_run.HOLD_UNATTENDED, p, unattended)
            alone.setToolTip(
                "Hold the whole meeting with no forms, for a meeting no "
                "player magus attends."
            )
            fast = edit_button(meeting_run.QUICK_HOLD, p, quick)
            fast.setToolTip(meeting_run.quick_hold_tip(t))
            button = edit_button("Hold", p, hold, main=True)
            button.setToolTip(meeting.hold_tip(t))
            buttons += [alone, fast, button]
        return section(meeting.title(saga, t), p, self.now_line, buttons=buttons)

    def _meeting(self) -> QWidget:
        """The meeting being held (or the next): the step bar over where
        it is held, its order of business by day, and who is in the hall
        and how they vote."""
        p, saga, t = self.p, self.saga, self.tribunal
        facts = aligned([(f.label, escape(f.value)) for f in meeting.facts(saga, t)])
        chooser = Chooser()

        def choose(row: int) -> None:
            chooser.choose(row)
            self._show_step(row)

        # Hold and Abandon are on the step bar: the section's own verb holds
        # the step chosen in it (again, if it was held).
        business = section(
            meeting.business_title(saga, t),
            p,
            table_view(meeting.business_grid(saga, t).table(), p, choose),
            buttons=verb_buttons(
                replace(self.ops[BUSINESS_SECTION], remove=None, unchosen=None),
                chooser,
                self.run,
                p,
                nouns=("Add", "Hold step", "Delete"),
            ),
        )
        # At the roll call no case is in hand: the hall fills as the roll
        # is called.
        rolling = meeting.at_roll_call(t)
        case = None if rolling else meeting.vote_case(saga, t)
        grand = GrandHall(saga, t, case, p, rolling=rolling)
        grand.on_choose = self._show_in_hall
        if not seat.read_only():
            grand.on_mark = self._mark
            grand.on_mark_officer = self._mark_officer
        # A secret ballot's Hall shows no side to set by clicking.
        if vote_fixes.may_fix(saga, t) and not tribunal_packages.secret_ballot(t):
            grand.on_again = self._again
        # The inspector shows what was last chosen in the Hall, else what is
        # in hand, never nothing.
        self._show_in_hall(*(grand.chosen() or (None, None)))
        the_hall = section(
            "The Hall",
            p,
            grand,
            edits={"Call the Vote": grand.call_the_vote} if case is not None else None,
        )
        # The case in hand is one panel under the Hall, its vote with it;
        # with none, the Vote under the business shows the last case voted
        # on.
        panel = self._case_panel(grand)
        the_vote = (
            [
                self._grid(
                    meeting.vote_title(saga, t),
                    meeting.vote_grid(saga, t, tally_row=True),
                    VOTE_SECTION,
                )
            ]
            if panel is None
            else []
        )
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        bar = QWidget()
        bar_column = QVBoxLayout(bar)
        # In line with the chapter's parts under it (scrolling_page).
        bar_column.setContentsMargins(PAGE_MARGIN, XS, PAGE_MARGIN, 0)
        bar_column.setSpacing(0)
        bar_column.addWidget(self._step_bar())
        column.addWidget(bar)
        column.addWidget(
            scrolling_page(
                p,
                TextBlock(facts, p),
                the_hall,
                *([panel] if panel is not None else []),
                business,
                *the_vote,
            ),
            1,
        )
        return page

    def _case_panel(self, grand: GrandHall) -> QWidget | None:
        """The case in hand as one panel (None with no case in hand): who
        brings it, its debate a row a line, how it came out, and how the
        hall votes. Its buttons follow the step: a hearing is edited or
        its debate rolled; a debate under way plays its next round, is
        rolled to its end, or is ended; a vote is edited (the step bar's
        Hold holds it)."""
        p, saga, t = self.p, self.saga, self.tribunal
        case = meeting.case_in_hand(t)
        if case is None or t.meeting is None:
            return None
        voting = isinstance(meeting.current(t, t.meeting), meeting.Vote)
        parts: list[QWidget] = [TextBlock(escape(meeting.in_hand_line(t)), p)]
        if so_far := meeting.debate_so_far(saga, t):
            parts.append(TextBlock(so_far, p))
        if rows := meeting.debate_rows(saga, t.meeting, case):
            parts.append(self._debate_rows(case, rows, grand))
        outcome = meeting.debate_outcome(t.meeting, case) if voting else ""
        if outcome:
            parts.append(TextBlock(outcome, p))
        if asks := vote_fixes.asks_lines(saga, t):
            parts.append(TextBlock("\n".join(asks), p))
        votes = meeting.vote_grid(saga, t, tally_row=True)
        title = meeting.vote_title(saga, t)
        picked: list[int] = []

        def inspect_vote(row: int) -> None:
            # A covenant chosen shows its row in full, as the Vote does.
            picked[:] = [row]
            if text := votes.row_text(row):
                self.codex.inspect(votes.rows[votes.keys.index(row)][0], title, text)

        parts.append(table_view(votes.table(), p, inspect_vote))
        run, edit = self.run, self.ops[BUSINESS_SECTION].edit
        buttons: list[QWidget] = []
        if meeting.debate_under_way(t) is not None:
            buttons += [
                edit_button(
                    "Next round", p, lambda: run(meeting.next_round(saga, t)), "season"
                ),
                edit_button(
                    "End debate", p, lambda: run(meeting.end_debate(saga, t)), "delete"
                ),
            ]
        elif edit is not None:
            buttons.append(
                edit_button("Edit", p, lambda: run(edit(meeting.in_hand_row(t))))
            )
        if vote_fixes.may_fix(saga, t):
            if asks:
                buttons.append(
                    edit_button(
                        "Blocs", p, lambda: run(vote_fixes.blocs_form(saga, t)), "edit"
                    )
                )
            buttons.append(
                edit_button(
                    "Set counts",
                    p,
                    lambda: run(
                        vote_fixes.counts_form(saga, t, picked[0] if picked else None)
                    ),
                    "edit",
                )
            )
        # The vote is held by the step bar's Hold.
        if not voting:
            buttons.append(
                edit_button(
                    "Roll the debate",
                    p,
                    lambda: run(meeting.roll_the_debate(saga, t)),
                    main=True,
                )
            )
        return section(f"The Case: {case.title}", p, *parts, buttons=buttons)

    def _debate_rows(
        self, case: Case, rows: list[meeting.DebateRow], grand: GrandHall
    ) -> QWidget:
        """The debate as a table, a row a line. A row not shown before
        comes in after the one above it, a hit swelling its speaker's
        disc in the Hall, and the Hall's seats turn over once the last is
        in; with no motion, all show at once."""
        view = table_view(meeting.debate_grid(rows).table(), self.p, lambda _row: None)
        # Keyed on the first line too: a debate played again starts afresh.
        key = (self.saga.id, self.tribunal.id, case.id, rows[0].text)
        start = min(SHOWN.get(key, 0), len(rows))
        for index in range(start, len(rows)):
            view.setRowHidden(index, True)

        def show(index: int) -> None:
            if index >= len(rows):
                grand.let_flips_go()
                return
            if motion.moving() and not view.isVisible():
                # Out of sight (another chapter, or a page being redrawn):
                # the rest show at once, and stay to come in on the page
                # that shows them next.
                for rest in range(index, len(rows)):
                    view.setRowHidden(rest, False)
                grand.let_flips_go()
                return
            view.setRowHidden(index, False)
            SHOWN[key] = index + 1
            row = rows[index]
            if row.scored and row.side is not None:
                grand.pulse_speaker((meeting.FOR, meeting.AGAINST)[row.side])
            motion.hold(view, ROW_MS, lambda: show(index + 1))

        if start < len(rows):
            grand.hold_flips()
            motion.hold(view, ROW_MS, lambda: show(start))
        return view

    def _with_opening_card(self, ops: SectionOps) -> SectionOps:
        """Hold, when it opens the meeting, plays the opening card over the
        window once the roll call is saved; the next step opens when the
        card is closed."""
        hold, saga, t, p, run = ops.edit, self.saga, self.tribunal, self.p, self.run
        if hold is None:
            return ops

        def play(window: QWidget, following: Command | None) -> None:
            if not meeting.at_roll_call(t):
                then = (lambda: run(following)) if following is not None else None
                OpeningCard(window, hall.opening_card(saga, t), p, then).play()

        def edit(row: int) -> Command:
            step = hold(row)
            # The meeting opens as its roll call is held (it may already
            # be kept, a seat marked absent in the Hall).
            if not meeting.at_roll_call(t) or not isinstance(step, Form):
                return step
            window = self.window()

            def opened(ended: Any) -> Any:
                # A later step held with the roll call still in hand opens
                # no card: what follows it opens as it would.
                if meeting.at_roll_call(t):
                    return ended
                # The step that follows the roll call opens once the card
                # is closed, not under it.
                following = ended.step if isinstance(ended, Then) else None
                QTimer.singleShot(0, lambda: play(window, following))
                return None if following is not None else ended

            return followed(step, opened)

        return replace(ops, edit=edit)

    def _code(self) -> QWidget:
        p, t = self.p, self.tribunal
        note = tribunal_sheet.customs_note(t)
        customs = [section("Customs", p, TextBlock(escape(note), p))] if note else []
        return scrolling_page(
            p,
            *customs,
            self._grid(
                tribunal_sheet.code_title(t),
                tribunal_sheet.code_grid(t),
                CODE_SECTION,
                self._show_ruling,
            ),
        )

    def _treasury(self) -> QWidget:
        p, t = self.p, self.tribunal
        balance = aligned(
            [(label, escape(words)) for label, words in tribunal_sheet.balance_lines(t)]
        )
        return scrolling_page(
            p,
            section("Balance", p, TextBlock(balance, p)),
            self._grid(
                tribunal_sheet.treasury_title(t),
                tribunal_sheet.treasury_grid(t),
                TREASURY_SECTION,
            ),
        )

    def _diary(self) -> QWidget:
        t = self.tribunal

        def entry(row: int) -> TribunalDiaryEntry | None:
            # The table gives the chosen row's key: its place in the Diary.
            return t.diary[row] if row < len(t.diary) else None

        def print_acta(row: int) -> Command:
            found = entry(row)
            if found is None:
                return Refuse("Print", "Choose an Acta to print.")
            return acta.print_entry(
                t,
                tribunals.title(t),
                found,
                lambda doc, path: print_sheet.print_document(doc, path),
            )

        def is_acta(row: int) -> bool:
            found = entry(row)
            return found is not None and acta.is_acta(found.title)

        def disown(row: int) -> Command:
            found = entry(row)
            if found is None:
                return Refuse("Disown the vote", "Choose the minutes of a vote.")
            return proxy_forms.disown(self.saga, found)

        def disownable(row: int) -> bool:
            found = entry(row)
            return found is not None and bool(
                tribunal_proxies.disownable(self.saga, viewing.current(), found)
            )

        printing: RowVerb = ("Print", "export", print_acta, is_acta)
        disowning: RowVerb = ("Disown", "delete", disown, disownable)
        p = self.p
        chooser = Chooser()
        ops = self.ops[TRIB_DIARY_SECTION]

        def choose(row: int) -> None:
            chooser.choose(row)
            self._show_diary_entry(row)

        def draw(rows: list[int]) -> QWidget:
            kept = chooser.index
            chooser.choose(None)
            view = table_view(tribunal_sheet.diary_grid(t, rows).table(), p, choose)
            if kept in rows:
                view.selectRow(rows.index(kept))
            elif kept is not None:
                self.codex.inspect("Diary", "", tribunal_sheet.diary_text(None))
            return view

        bar, box = diary_list(
            pls.TRIBUNAL_DIARY,
            pls.tribunal_diary_entries(t),
            p,
            draw,
            lambda: empty_line(ops, p, otherwise=tribunal_sheet.DIARY_EMPTY),
        )
        self.tribunal_diary_bar = bar
        diary = section(
            tribunal_sheet.diary_title(t),
            p,
            bar,
            box,
            buttons=verb_buttons(ops, chooser, self.run, p, more=[printing, disowning]),
        )
        for button in diary.findChildren(QPushButton):
            if button.text().strip() == "Disown":
                set_anchor(button, proxy_forms.DISOWN_ANCHOR)
        return scrolling_page(p, diary)
