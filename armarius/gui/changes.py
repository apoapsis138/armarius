"""Asking for a change to the open saga and having it made: the pop-up box of
its form, or none for one that asks nothing, and a notice of a refusal.

Pattern: Mediator (pages say what they want changed, and only this knows the
form's box, the saga's single writer and the page to turn to afterwards).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QWidget

from ..catalog import Catalog
from ..commands import Applied, Command, NeedsConfirmation, Refused
from ..port import (
    OUT_OF_DATE,
    Act,
    ActForm,
    Edit,
    FormRequest,
    LabSeasonsSave,
    Picked,
    PortraitEdits,
    SheetView,
    Told,
    Typed,
    WorksheetView,
    XpRows,
    XpTableSave,
    bring_in,
    lab_seasons_command,
    read_picture,
    xp_row_command,
    xp_table_add,
    xp_table_rows,
)
from ..seats import Viewer
from ..store import SagaReads, StoreError
from . import medallions, motion
from .eval_seam import sync_eval
from .form_window import FormWindow
from .open_saga import open_new
from .pictures import why_not_drawn
from .places import Place
from .step_edits import SaveOutcome, TableActions, dropped_live_edit
from .step_lab_years import reconcile_lab_drafts, remember_shown_years
from .widgets.reading import close_readings
from .worksheet import WorksheetPage
from .xp_table import clear_xp_memory

if TYPE_CHECKING:
    from .window import MainWindow


class Changes:
    """What `window`'s pages have changed in its open saga."""

    def __init__(self, window: MainWindow) -> None:
        self.window = window
        self._redraw_after_menu = False
        self._chosen_years: dict[str, dict[str, int | None]] = {}

    def chosen_years_for(self, character_id: str) -> Mapping[str, int | None]:
        """Selected year per yearly stage for `character_id` in this sitting."""
        return self._chosen_years.get(character_id, {})

    def let_go(self) -> None:
        """Close what is open to read from the saga."""
        self._redraw_after_menu = False
        self._chosen_years.clear()
        clear_xp_memory()
        close_readings(self.window)

    def on_saga_changed(self) -> None:
        """Redraw the page, deferring while a context menu is open so it isn't
        destroyed mid-interaction."""
        popup = QApplication.activePopupWidget()
        if isinstance(popup, QMenu) and popup.isVisible():
            if not self._redraw_after_menu:
                self._redraw_after_menu = True
                popup.aboutToHide.connect(self._after_menu_hide)
            return
        self.window.redraw_in_place()

    def _after_menu_hide(self) -> None:
        if self._redraw_after_menu:
            self._redraw_after_menu = False
            QTimer.singleShot(0, self.window, self.window.redraw_in_place)

    def ask_act(self, act: Act) -> Applied | None:
        """Make the change an act a page was handed is for, asking what it
        needs in a pop-up box: what came of it, or None if it wasn't made."""
        return self._ask(act.form)

    def _ask(self, form: ActForm) -> Applied | None:
        return self.ask_form(self._reads(form.request))

    def _reads[Asks](
        self, request: Callable[[SagaReads, Viewer, Catalog], Asks | None]
    ) -> Callable[[], Asks | None]:
        """What asks a form from the open saga as it then is; None with none
        open."""
        if self.window.saga is None:
            return lambda: None
        saga = self.window.saga.reader

        def make() -> Asks | None:
            with saga.snapshot():
                return request(saga, self.window.viewer, self.window.loaded_catalog())

        return make

    def ask_new(self, act: Act) -> None:
        """Ask what an act that makes someone asks, then show them."""
        opened, done = self.window.saga, self.ask_act(act)
        if done and done.created_id and opened and self.window.saga is opened:
            open_new(self.window, opened, done.created_id)

    def bring_in(self) -> None:
        """Ask which folder a Content pack is in, and copy it into the saga."""
        title = "Choose the Content Pack's Folder"
        chosen = QFileDialog.getExistingDirectory(self.window, title)
        if not chosen or self.window.saga is None:
            return
        saga, played_by = self.window.saga.reader, self.window.loaded_catalog
        viewer = self.window.viewer
        found = self.window.reading(
            lambda: bring_in(Path(chosen), saga, viewer, played_by)
        )
        if isinstance(found, Act):
            self.ask_act(found)
        else:
            self._tell(found)

    def change_portrait(self, edits: PortraitEdits) -> None:
        """Ask for a picture and have it kept as a portrait. For one who has a
        portrait already, ask first, as they may want none."""
        window, another = self.window, edits.another
        if another is not None:
            prompt = another.yes_request()
            box = FormWindow[bool, bool](
                prompt,
                lambda: prompt,
                lambda agreed: agreed,
                window.palette_,
                window,
                window.ask,
            )
            box.offer("Remove", False)
            window.ask(box)
            if not box.outcome:
                if box.outcome is not None:
                    self.ask_act(edits.act(None))
                return
        folder = Path.home() / "Pictures"
        start = folder if folder.is_dir() else folder.parent
        kinds = "PNG files (*.png *.jpg *.jpeg *.webp)"
        chosen = QFileDialog.getOpenFileName(window, edits.choosing, str(start), kinds)
        if not chosen[0]:
            return
        picture = read_picture(Path(chosen[0]))
        if isinstance(picture, Told):
            self._tell(picture)
        elif why := why_not_drawn(picture):
            window.tell("Choose a portrait", f"{edits.keeps} {why}".strip())
        else:
            self.ask_act(edits.act(picture))

    def ask_form(
        self,
        make: Callable[
            [],
            FormRequest | FormRequest[ActForm] | FormRequest[Command | ActForm] | None,
        ],
    ) -> Applied | None:
        """Show the pop-up box for a change to the open saga: what came of it,
        or None if none was made. `make` asks the form from the saga as it is,
        and None shows nothing. A form with nothing to ask or say is made at
        once, and one that leads on to another has that asked in its turn."""
        if self.window.saga is None or (request := self.window.reading(make)) is None:
            return None
        asked = request.asked()
        if not (asked.questions or asked.says or asked.problem or asked.passages):
            return self._make_now(request)
        again = partial(self.window.reading, make)
        box = FormWindow[Any, Applied | ActForm](
            request,
            again,
            lambda made: self._submit(made) if isinstance(made, Command) else made,
            self.window.palette_,
            self.window,
            self.window.ask,
            run_aside=self.ask_act,
            initial=asked,
        )
        self.window.ask(box)
        if isinstance(box.outcome, Applied):
            self._tell(box.request.done(box.answers, box.outcome))
            return box.outcome
        return self._ask(box.outcome) if box.outcome else None

    def _tell(self, told: Told | None) -> None:
        if told is not None:
            self.window.tell(told.title, told.words)

    def _make_now(
        self,
        request: FormRequest | FormRequest[ActForm] | FormRequest[Command | ActForm],
    ) -> Applied | None:
        """Make the change of a form that asks nothing, or tell why not."""
        made = request.command({})
        if not isinstance(made, Command):
            return self._ask(made)
        result = self._submit(made)
        if isinstance(result, Applied):
            self._tell(request.done({}, result))
            return result
        told = request.refused(result) if isinstance(result, Refused) else None
        if told is not None:
            self.window.tell(told.title, told.words)
        else:
            self.window.tell(request.title, result.words)
        return None

    def _submit(self, command: Command) -> Applied | NeedsConfirmation | Refused:
        """Have a Command applied to the open saga. One refused as out of date
        is said in plain words, as the writer's own name records by their ids."""
        assert self.window.saga is not None  # a page of it asked
        result = self.window.saga.writer.submit(command).result()
        if isinstance(result, Refused) and result.reason == "stale":
            return replace(result, words=OUT_OF_DATE)
        return result

    def switch_mode(self, sheet: SheetView) -> None:
        """Move them between In Creation and In Play. Back in creation, the
        Worksheet opens, as that is where they are changed."""
        if sheet.move is None or not self.ask_act(sheet.move):
            return
        if sheet.play_state == "In Play":
            self.window.open_worksheet(sheet.id)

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
        QTimer.singleShot(
            0,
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

    def evaluate_tables(
        self,
        made: WorksheetView | None,
        saga: SagaReads,
        catalog: Catalog,
        transient: Mapping[str, Typed] | QWidget | None,
    ) -> dict[str, XpRows]:
        """Evaluate the active step's transient edits for `made` inside the
        caller's snapshot, dropping closed steps and stale edits."""
        if made is None:
            if isinstance(transient, WorksheetPage) and (
                any(t.xp or t.specialties for t in transient.transient_state().values())
                or bool(transient.transient_lab_state())
            ):
                self._tell_unsaved()
            return {}
        held_ages: Mapping[str, int | None] = {}
        if isinstance(transient, WorksheetPage) and transient.sheet.id == made.id:
            held: Mapping[str, Typed] = transient.transient_state()
            held_ages = transient.transient_ages()
        elif isinstance(transient, Mapping):
            held = transient
        else:
            held = {}
        tables = {s.table.stage_id: s.table for s in made.steps if s.table is not None}
        initial: dict[str, XpRows] = {}
        superseded = False
        for sid, t in tables.items():
            raw_draft = held.get(sid)
            same_year = sid not in held_ages or held_ages[sid] == t.age
            if (
                raw_draft is not None
                and not same_year
                and (raw_draft.xp or raw_draft.specialties)
            ):
                superseded = True
            draft = raw_draft if same_year else None
            ev = (
                xp_table_rows(
                    saga, self.window.viewer, made.id, sid, catalog, draft, age=t.age
                )
                if draft
                else None
            )
            if draft and ev and dropped_live_edit(draft, ev.typed):
                superseded = True
            initial[sid] = ev if ev is not None else t.initial_rows()
        if superseded and isinstance(transient, WorksheetPage):
            self._tell_unsaved()
        return initial

    def _eval_rows(
        self, character_id: str, stage_id: str, age: int | None, typed: Typed
    ) -> XpRows | None:
        """Evaluate without closing the saga on a read error."""
        try:
            return self._reads(
                lambda s, v, c: xp_table_rows(
                    s, v, character_id, stage_id, c, typed, age=age
                )
            )()
        except StoreError:
            return None

    def _run_prepared(
        self,
        prepare: Callable[[SagaReads, Viewer, Catalog], XpTableSave | LabSeasonsSave],
    ) -> SaveOutcome:
        for attempt in range(2):
            if (prepared := self.window.reading(self._reads(prepare))) is None:
                return SaveOutcome("refused")
            if prepared.refused is not None:
                return SaveOutcome("refused", prepared.refused.words)
            if prepared.command is None:
                return SaveOutcome("unchanged")
            result = self._submit(prepared.command)
            if isinstance(result, Applied):
                return SaveOutcome("saved")
            if (
                attempt == 0
                and isinstance(result, Refused)
                and result.reason == "stale"
            ):
                continue
            return SaveOutcome("refused", result.words)
        return SaveOutcome("refused")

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
            stage_id: str, typed: Typed, deliver: Callable[[XpRows | None], None]
        ) -> None:
            sync_eval(
                partial(self._eval_rows, character_id, stage_id, by_stage.get(stage_id))
            )(typed, deliver)

        def add(
            stage_id: str, typed: Typed, deliver: Callable[[Picked | None], None]
        ) -> None:
            age = by_stage.get(stage_id)
            reader = self._reads(
                lambda s, v, c: xp_table_add(
                    s, v, character_id, stage_id, c, typed, age=age
                )
            )
            make = partial(win.reading, reader)
            if (request := make()) is None:
                deliver(None)
                return
            box = FormWindow[Picked, Picked](
                request, make, lambda x: x, win.palette_, win, win.ask
            )
            win.ask(box)
            deliver(box.outcome)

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
            age = by_stage.get(stage_id)
            return self._run_prepared(
                lambda s, v, c: xp_row_command(
                    s,
                    v,
                    character_id,
                    stage_id,
                    c,
                    key=key,
                    xp=xp,
                    specialty=specialty,
                    added=added,
                    age=age,
                )
            )

        def choose_year(stage_id: str, age: int | None) -> bool:
            if not self.flush_page():
                return False
            self._chosen_years.setdefault(character_id, {})[stage_id] = age
            win.redraw_in_place()
            return True

        def save_lab(stage_id: str, age: int, seasons: Edit[int]) -> SaveOutcome:
            return self._run_prepared(
                lambda s, v, c: lab_seasons_command(
                    s, v, character_id, stage_id, c, age=age, seasons=seasons
                )
            )

        def on_refused(words: str) -> None:
            def show() -> None:
                if win.saga is not None:
                    win.redraw_in_place()
                if words:
                    win.tell("These Changes Weren't Saved", words)

            QTimer.singleShot(0, win, show)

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
        )
