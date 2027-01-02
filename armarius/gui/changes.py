"""Asking for a change to the saga on show and having it made: the pop-up box
of its form, or none for one that asks nothing, and a notice of a refusal.

Pattern: Mediator (pages say what they want changed, and only this knows the
form's box, the source its answers go to and the page to turn to afterwards).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QApplication, QMenu, QWidget
from shiboken6 import isValid

from .. import port
from ..commands import Applied, NeedsConfirmation, Refused
from ..port import (
    OUT_OF_DATE,
    Act,
    ActForm,
    Edit,
    Picked,
    SheetView,
    Told,
    WorksheetView,
    XpRows,
)
from ..port.pages import Page, PageAsk
from ..port.saga_content import SagaContentView
from ..port.seasons_page import SeasonsView
from ..port.table_asks import AddRow, ReadRows, SaveLabSeasons, SaveRow
from . import cautions, medallions, motion, quick_toggles
from .form_window import FormWindow
from .move_told import MoveTold
from .open_saga import SAGA_CONTENT, SEASONS, OpenSaga
from .places import Place
from .player_view import switch_view
from .portrait_choice import change_portrait
from .season_turn import SeasonShow
from .seasons_visit import SeasonsVisit
from .source import TYPING_RESTS, DeskSource, Making, Opening, Sent, Source
from .step_edits import SaveOutcome, TableActions
from .step_lab_years import reconcile_lab_drafts, remember_shown_years
from .waiting import Deliver, later, waited, when_free
from .widgets import codex_of
from .widgets.reading import close_readings
from .worksheet import WorksheetPage
from .xp_table import clear_xp_memory

if TYPE_CHECKING:
    from .window import MainWindow


class Changes:
    """What `window`'s pages have changed in the saga they are of."""

    def __init__(self, window: MainWindow) -> None:
        self.window = window
        self._redraw_after_menu = False
        #: The year chosen in each yearly stage in this sitting, by character.
        self._chosen_years: dict[str, dict[str, int | None]] = {}
        #: Someone just made, until a page of theirs is shown.
        self._just_made: str | None = None
        #: The month the Calendarium is turned to; None for the Saga date's.
        self._month: int | None = None
        self.seasons = SeasonsVisit(window)
        self.move_told = MoveTold(self.ask_act)
        self.season_show = SeasonShow(window)

    @property
    def source(self) -> Source | None:
        """What the page on show is read from; None on the Saga list."""
        window = self.window
        if window.saga is not None:
            return DeskSource(window, window.saga)
        return window.joined.source if window.in_joined and window.joined else None

    def _from_source[Out](
        self, ask: Callable[[Source, Deliver[Out]], None], otherwise: Out
    ) -> Out:
        """What `ask` is told; `otherwise` once there is nothing to read."""
        if (source := self.source) is None:
            return otherwise
        found = self.window.reading(lambda: (waited(partial(ask, source)),))
        return otherwise if found is None else found[0]

    def let_go(self) -> None:
        """Close what is open to read from the saga."""
        self._redraw_after_menu = False
        self._just_made = self._month = None
        self.seasons.forget()
        self.move_told.forget()
        self.season_show.stop()
        self._chosen_years.clear()
        clear_xp_memory()
        close_readings(self.window)

    def switch_view(self) -> None:
        switch_view(self.window)

    def follow(self, saga: OpenSaga) -> None:
        saga.changed.connect(self.on_saga_changed)
        saga.seasons.turned.connect(self.season_show.play)

    def on_saga_changed(self) -> None:
        """Redraw the page, deferring while a context menu is open so it isn't
        destroyed mid-interaction, and what an open form waits for."""
        for box in self.window.findChildren(FormWindow):
            later(box, partial(self._look_again, box))
        popup = QApplication.activePopupWidget()
        if isinstance(popup, QMenu) and popup.isVisible():
            if not self._redraw_after_menu:
                self._redraw_after_menu = True
                popup.aboutToHide.connect(self._after_menu_hide)
            return
        # What was clicked on the page may be what waits.
        when_free(self._draw_again)

    def _draw_again(self) -> None:
        if isValid(self.window):  # it may close while this is kept
            self.window.redraw_in_place()

    def _look_again(self, box: FormWindow) -> None:
        # One with a box over it looks again once that closes.
        if QApplication.activeModalWidget() in (None, box):
            box.look_again()

    def _after_menu_hide(self) -> None:
        if self._redraw_after_menu:
            self._redraw_after_menu = False
            later(self.window, self.window.redraw_in_place)

    # Which page

    def page_ask(self, before: QWidget | None) -> PageAsk:
        """The page the window is turned to, with what is typed on `before`, the
        one it is drawn again in place of."""
        win, who = self.window, self.window.character_id
        if win.slot == SAGA_CONTENT:
            return PageAsk(kind="content")
        if win.slot == SEASONS:
            return self.seasons.asks(before)
        if who is None:
            return PageAsk(month=self._month, downtime=self.seasons.downtime)
        if not win.making:
            return PageAsk(kind="sheet", character_id=who)
        typed_on = before if isinstance(before, WorksheetPage) else None
        if typed_on is not None and typed_on.sheet.id != who:
            typed_on = None
        return PageAsk(
            kind="made" if who == self._just_made else "worksheet",
            character_id=who,
            chosen_years=dict(self._chosen_years.get(who, {})),
            typed=typed_on.transient_state() if typed_on else {},
            ages=typed_on.transient_ages() if typed_on else {},
        )

    def turned_to(self, page: Page, before: QWidget | None) -> None:
        """Note which page was found, as one that is gone gives the one it is
        reached from and a host out of reach the last it gave, and say so if
        anything typed on `before` was let go."""
        win, view = self.window, page.view
        self._just_made = None
        win.making = isinstance(view, WorksheetView)
        of_one = isinstance(view, WorksheetView | SheetView)
        win.character_id = view.id if of_one else None
        win.slot = SAGA_CONTENT if isinstance(view, SagaContentView) else None
        if isinstance(view, SeasonsView):
            win.slot = SEASONS
        creating = isinstance(view, SheetView) and view.play_state == "In Creation"
        win.set_drafting(win.making or creating)
        if page.superseded or (
            not win.making
            and isinstance(before, WorksheetPage)
            and before.transient_lab_state()
        ):
            self._tell_unsaved()

    def open_new(self, character_id: str) -> None:
        """Turn to the sheet of someone just made, or to their worksheet if that
        is where they are to be changed first."""
        self._just_made = character_id
        self.window.open_worksheet(character_id)

    # Asking a form

    def ask_act(self, act: Act) -> Applied | None:
        title: str = getattr(act.form, "title", "Change")
        done = self.show(self._send(act.form), title)
        if done and self._month is not None and act.moves_date:
            self.turn_month(None)
        if done:
            self.seasons.show_after(act.form)
        return done

    def turn_month(self, month: int | None) -> None:
        """Turn the Calendarium to `month`, or to the Saga date's for None."""
        self._month = month
        self.window.redraw_in_place()

    def ask_new(self, act: Act) -> None:
        """Ask what an act that makes someone asks, then show them."""
        source, done = self.source, self.ask_act(act)
        if done and done.created_id and self.source == source:
            self.open_new(done.created_id)

    def show(self, sent: Sent, title: str = "Change") -> Applied | None:
        """Ask the form that was opened, or say under `title` why nothing was
        changed; what was made, if anything was."""
        match sent:
            case Opening():
                return self._ask_form(sent)
            case Applied():
                return sent
            case Told():
                self._tell(sent)
            case Refused() | NeedsConfirmation():
                self.window.tell(title, sent.words)
            case None:
                pass
        return None

    def change_portrait(self, edits: port.PortraitEdits) -> None:
        change_portrait(self.window, edits, self.ask_act, self._tell)

    def _ask_form(self, opening: Opening) -> Applied | None:
        request, answering = opening.request, opening.evaluator
        asked = answering.initial if answering else request.asked()
        if not (asked.questions or asked.says or asked.problem or asked.passages):
            return self._make_now(opening)
        if not (asked.questions or asked.problem) and cautions.is_off(request.caution):
            return self._make_now(opening)
        win = self.window
        box = FormWindow[Making, Applied | Opening | Told | None](
            request,
            partial(win.reading, opening.again),
            self._send,
            win.palette_,
            win,
            win.ask,
            evaluator=answering,
            run_aside=self.ask_act,
            initial=asked,
        )
        win.ask(box)
        # Read now, as Qt may delete the box while a window after it is open.
        ticks = quick_toggles.ticked(box)
        if box.outcome is None:
            opening.close()
        if isinstance(box.outcome, Applied):
            cautions.turn_off(request.caution, box.tick, win, win.tell)
            self._tell(box.request.done(box.answers, box.outcome))
            self._ask_next(box.request.then(box.outcome))
        elif box.outcome is None and not (answering and answering.why_over()):
            self._ask_next(request.left)
        made = self.show(box.outcome)
        if made is not None and quick_toggles.keep_ticked(ticks, win.tell):
            win.redraw_in_place()
        return made

    def _ask_next(self, form: ActForm | None) -> None:
        if form is None:
            return
        sent = self._send(form)
        # Nobody asked for it, so nobody is told that it can't be asked now.
        if not (isinstance(sent, Refused) and sent.reason == "stale"):
            self.show(sent)

    def _tell(self, told: Told | None) -> None:
        """Say it in a notice, or in the Inspector if it is for that."""
        if told is None:
            return
        if told.downtime is not None:
            self.seasons.downtime = told.downtime
            if told.shown is None:
                # The page it was asked from says it.
                self.window.redraw_in_place()
                return
        if told.shown is None or codex_of(self.window.current_page()) is None:
            self.window.tell(told.title, told.words)
            return
        self.move_told.tell(told.shown, told.moved_at)
        self.window.redraw_in_place()

    def _make_now(self, opening: Opening) -> Applied | None:
        request = opening.request
        result = self._send(request.command({}))
        if isinstance(result, Applied):
            self._tell(request.done({}, result))
            self._ask_next(request.then(result))
        else:
            opening.close()
        told = request.refused(result) if isinstance(result, Refused) else None
        return self.show(told or result, request.title)

    def _send(self, made: Making) -> Sent:
        def ask(source: Source, told: Deliver[Sent]) -> None:
            source.send(made, told)

        return self._from_source(ask, None)

    def switch_mode(self, sheet: SheetView) -> None:
        """Move them between In Creation and In Play. Back in creation, the
        Worksheet opens, as that is where they are changed."""
        if sheet.move is None or not self.ask_act(sheet.move):
            return
        if sheet.play_state == "In Play":
            self.window.open_worksheet(sheet.id)

    # The Creation Worksheet

    def flush_page(self) -> bool:
        """Commit any open in-place edit on the window's page; False if refused."""
        page = self.window.current_page()
        return page.flush_edit() if isinstance(page, WorksheetPage) else True

    def detach_page(self) -> None:
        """Disable teardown focus saves on the window's page before replacing it."""
        page = self.window.current_page()
        if isinstance(page, WorksheetPage):
            page.detach()

    def fallback_focus(self, place: Place) -> Place | None:
        """Neighbour box on the active Worksheet step when a focused row vanishes."""
        page = self.window.current_page()
        return page.fallback_focus(place) if isinstance(page, WorksheetPage) else None

    def worksheet_page(
        self,
        made: WorksheetView,
        tables: Mapping[str, XpRows],
        before: QWidget | None,
    ) -> WorksheetPage:
        remember_shown_years(self._chosen_years, made)
        held_lab = (
            before.transient_lab_state()
            if isinstance(before, WorksheetPage) and before.sheet.id == made.id
            else {}
        )
        lab_drafts, lab_superseded = reconcile_lab_drafts(made, held_lab)
        if lab_superseded:
            self._tell_unsaved()
        ages = {s.table.stage_id: s.table.age for s in made.steps if s.table}
        actions = self.table_actions(made.id, tables, ages, lab_drafts)
        win = self.window
        return WorksheetPage(
            made,
            win.palette_,
            partial(self.ask_making, made),
            actions,
            before,
            window_height=win.height(),
        )

    def _tell_unsaved(self) -> None:
        later(
            self.window,
            lambda: self.window.tell("These Changes Weren't Saved", OUT_OF_DATE),
        )

    def ask_making(self, made: WorksheetView, act: Act) -> None:
        """Make a change from their Worksheet, flushing any open table edit
        first. Moved to In Play, their sheet gets a wax seal with their
        initial."""
        if not self.flush_page():
            return
        if self.ask_act(act) and act.intent == "move_to_play":
            initial = made.name.strip()[:1].upper() or "A"
            motion.press_seal(
                self.window.body,
                lambda g, c, r: medallions.member_seal(g, c, r, None, initial),
                cache_key=("member_seal", initial),
            )

    def _add_row(self, asked: AddRow) -> Picked | None:
        """What was picked to add to a table; None if nothing was."""

        def ask(
            source: Source, told: Deliver[Opening[Picked | Refused] | Told | None]
        ) -> None:
            source.add(asked, told)

        opening = self._from_source(ask, None)
        if not isinstance(opening, Opening):
            self._tell(opening)
            return None
        win = self.window
        box = FormWindow[Picked | Refused, Picked](
            opening.request,
            partial(win.reading, opening.again),
            lambda picked: picked,
            win.palette_,
            win,
            win.ask,
            evaluator=opening.evaluator,
        )
        win.ask(box)
        if box.outcome is None:
            opening.close()
        return box.outcome

    def _save(self, typed: SaveRow | SaveLabSeasons) -> SaveOutcome:
        return self._from_source(
            lambda source, told: source.save(typed, told), SaveOutcome("refused")
        )

    def table_actions(
        self,
        character_id: str,
        initial: Mapping[str, XpRows] | None = None,
        ages: Mapping[str, int | None] | None = None,
        lab_drafts: Mapping[tuple[str, int], Edit[int]] | None = None,
    ) -> TableActions:
        """What their Worksheet's tables and year controls ask of the window."""
        win, by_stage = self.window, ages or {}

        def evaluate(
            stage_id: str, typed: port.Typed, deliver: Deliver[XpRows | None]
        ) -> None:
            if (source := self.source) is None:
                deliver(None)
                return
            age = by_stage.get(stage_id)
            asked = ReadRows(
                character_id=character_id, stage_id=stage_id, age=age, typed=typed
            )
            source.rows(asked, deliver)

        def add(
            stage_id: str, typed: port.Typed, deliver: Deliver[Picked | None]
        ) -> None:
            age = by_stage.get(stage_id)
            asked = AddRow(
                character_id=character_id, stage_id=stage_id, age=age, typed=typed
            )
            deliver(self._add_row(asked))

        def on_added(stage_id: str, picked: Picked) -> None:
            page = win.current_page()
            if (
                isinstance(page, WorksheetPage)
                and page.sheet.id == character_id
                and page.hold_added(stage_id, picked)
            ):
                win.redraw_in_place()

        def save_row(
            stage_id: str,
            key: str,
            xp: Edit[int] | None,
            specialty: Edit[str] | None,
            added: tuple[Picked, ...],
        ) -> SaveOutcome:
            return self._save(
                SaveRow(
                    character_id=character_id,
                    stage_id=stage_id,
                    age=by_stage.get(stage_id),
                    key=key,
                    xp=xp,
                    specialty=specialty,
                    added=added,
                )
            )

        def choose_year(stage_id: str, age: int | None) -> bool:
            if not self.flush_page():
                return False
            self._chosen_years.setdefault(character_id, {})[stage_id] = age
            win.redraw_in_place()
            return True

        def save_lab(stage_id: str, age: int, seasons: Edit[int]) -> SaveOutcome:
            return self._save(
                SaveLabSeasons(
                    character_id=character_id,
                    stage_id=stage_id,
                    age=age,
                    seasons=seasons,
                )
            )

        def on_refused(words: str) -> None:
            def show() -> None:
                if self.source is not None:
                    win.redraw_in_place()
                if words:
                    win.tell("These Changes Weren't Saved", words)

            later(win, show)

        return TableActions(
            evaluate=evaluate,
            add=add,
            on_added=on_added,
            save_row=save_row,
            on_refused=on_refused,
            choose_year=choose_year,
            save_lab=save_lab,
            lab_drafts={} if lab_drafts is None else lab_drafts,
            initial={} if initial is None else initial,
            delay_ms=TYPING_RESTS if win.in_joined else 0,
        )
