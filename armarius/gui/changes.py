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

from PySide6.QtWidgets import QFileDialog, QWidget

from ..catalog import Catalog
from ..commands import Applied, Command, NeedsConfirmation, Refused
from ..port import (
    OUT_OF_DATE,
    Act,
    ActForm,
    Edit,
    FormRequest,
    Picked,
    PortraitEdits,
    SheetView,
    Told,
    Typed,
    WorksheetView,
    XpRows,
    bring_in,
    read_picture,
    xp_row_command,
    xp_table_add,
    xp_table_rows,
)
from ..seats import DESKTOP, Viewer
from ..store import SagaReads, StoreError
from . import medallions, motion
from .eval_seam import sync_eval
from .form_window import FormWindow
from .pictures import why_not_drawn
from .step_abilities import SaveResult, TableActions
from .widgets.reading import close_readings
from .worksheet import WorksheetPage

if TYPE_CHECKING:
    from .window import MainWindow


class Changes:
    """What `window`'s pages have changed in its open saga."""

    def __init__(self, window: MainWindow) -> None:
        self.window = window

    def let_go(self) -> None:
        """Close what is open to read from the saga."""
        close_readings(self.window)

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
                return request(saga, DESKTOP, self.window.loaded_catalog())

        return make

    def ask_new(self, act: Act) -> None:
        """Ask what an act that makes someone asks, then show their sheet."""
        opened, done = self.window.saga, self.ask_act(act)
        if done is not None and done.created_id and self.window.saga is opened:
            self.window.open_character(done.created_id)

    def bring_in(self) -> None:
        """Ask which folder a Content pack is in, and copy it into the saga."""
        title = "Choose the Content Pack's Folder"
        chosen = QFileDialog.getExistingDirectory(self.window, title)
        if not chosen or self.window.saga is None:
            return
        saga, played_by = self.window.saga.reader, self.window.loaded_catalog
        found = self.window.reading(
            lambda: bring_in(Path(chosen), saga, DESKTOP, played_by)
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
        self, make: Callable[[], FormRequest | FormRequest[ActForm] | None]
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
        )
        self.window.ask(box)
        if isinstance(box.outcome, Applied):
            self._tell(box.request.done(box.answers, box.outcome))
            return box.outcome
        return self._ask(box.outcome) if box.outcome else None

    def _tell(self, told: Told | None) -> None:
        if told is not None:
            self.window.tell(told.title, told.words)

    def _make_now(self, request: FormRequest | FormRequest[ActForm]) -> Applied | None:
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

    def worksheet_page(
        self,
        made: WorksheetView,
        tables: Mapping[str, XpRows],
        before: QWidget | None,
    ) -> WorksheetPage:
        ask = partial(self.ask_making, made)
        actions = self.table_actions(made.id, tables)
        return WorksheetPage(made, self.window.palette_, ask, actions, before)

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
            )

    def evaluate_tables(
        self,
        made: WorksheetView,
        saga: SagaReads,
        catalog: Catalog,
        transient: Mapping[str, Typed] | QWidget | None,
    ) -> dict[str, XpRows]:
        """Evaluate the active step's transient edits for `made` inside the
        caller's snapshot, dropping closed steps and stale edits."""
        if isinstance(transient, WorksheetPage) and transient.sheet.id == made.id:
            held: Mapping[str, Typed] = transient.transient_state()
        elif isinstance(transient, Mapping):
            held = transient
        else:
            held = {}
        tables = {s.table.stage_id: s.table for s in made.steps if s.table is not None}
        initial: dict[str, XpRows] = {}
        for sid, t in tables.items():
            draft = held.get(sid)
            ev = (
                xp_table_rows(saga, DESKTOP, made.id, sid, catalog, draft)
                if draft
                else None
            )
            initial[sid] = ev if ev is not None else t.initial_rows()
        return initial

    def _eval_rows(
        self, character_id: str, stage_id: str, typed: Typed
    ) -> XpRows | None:
        """Evaluate without closing the saga on a read error."""
        try:
            return self._reads(
                lambda s, v, c: xp_table_rows(s, v, character_id, stage_id, c, typed)
            )()
        except StoreError:
            return None

    def table_actions(
        self, character_id: str, initial: Mapping[str, XpRows] | None = None
    ) -> TableActions:
        """What their Worksheet's Abilities tables ask of the window."""
        win = self.window

        def evaluate(
            stage_id: str, typed: Typed, deliver: Callable[[XpRows | None], None]
        ) -> None:
            sync_eval(partial(self._eval_rows, character_id, stage_id))(typed, deliver)

        def add(
            stage_id: str, typed: Typed, deliver: Callable[[Picked | None], None]
        ) -> None:
            reader = self._reads(
                lambda s, v, c: xp_table_add(s, v, character_id, stage_id, c, typed)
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
        ) -> SaveResult:
            for attempt in range(2):
                reader = self._reads(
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
                    )
                )
                if (prepared := win.reading(reader)) is None:
                    return "refused"
                if prepared.refused is not None:
                    win.tell("These Changes Weren't Saved", prepared.refused.words)
                    return "refused"
                if prepared.command is None:
                    return "unchanged"
                result = self._submit(prepared.command)
                if isinstance(result, Applied):
                    return "saved"
                if (
                    attempt == 0
                    and isinstance(result, Refused)
                    and result.reason == "stale"
                ):
                    continue
                win.tell("These Changes Weren't Saved", result.words)
                return "refused"
            return "refused"

        return TableActions(
            evaluate=evaluate,
            add=add,
            on_added=on_added,
            save_row=save_row,
            redraw=win.redraw_in_place,
            initial={} if initial is None else initial,
        )
