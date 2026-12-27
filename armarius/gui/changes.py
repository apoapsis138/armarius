"""Asking for a change to the open saga and having it made: the pop-up box of
its form, or none for one that asks nothing, and a notice of a refusal.

Pattern: Mediator (pages say what they want changed, and only this knows the
form's box, the saga's single writer and the page to turn to afterwards).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from PySide6.QtWidgets import QFileDialog

from ..catalog import Catalog
from ..commands import Applied, Command, NeedsConfirmation, Refused, RenameAbility
from ..port import (
    OUT_OF_DATE,
    Act,
    ActForm,
    FormRequest,
    Picked,
    PortraitEdits,
    SaveBeforePlayForm,
    SheetView,
    Told,
    Typed,
    WorksheetView,
    XpRows,
    bring_in,
    read_picture,
    renamed_rows,
    xp_table_add,
    xp_table_command,
    xp_table_rows,
)
from ..seats import DESKTOP, Viewer
from ..store import SagaReads
from . import medallions, motion
from .form_window import FormWindow
from .pictures import why_not_drawn
from .step_abilities import Drafts
from .widgets.reading import close_readings

if TYPE_CHECKING:
    from .window import MainWindow


class Changes:
    """What `window`'s pages have changed in its open saga."""

    def __init__(self, window: MainWindow) -> None:
        self.window = window
        #: What was typed on each character's Worksheet and not saved, by step.
        self.typed: dict[str, dict[str, Typed]] = {}

    def let_go(self) -> None:
        """Forget what was typed in the saga, and close what is open to read
        from it."""
        self.typed.clear()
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
        is said in plain words, as the writer's own name records by their ids.
        What was typed in an Ability's rows goes with its new name."""
        assert self.window.saga is not None  # a page of it asked
        result = self.window.saga.writer.submit(command).result()
        if isinstance(result, Refused) and result.reason == "stale":
            return replace(result, words=OUT_OF_DATE)
        if isinstance(command, RenameAbility) and isinstance(result, Applied):
            typed = self.typed.get(command.character_id, {})
            moved = partial(renamed_rows, command, typed)
            typed |= self.window.reading(self._reads(moved)) or {}
        return result

    def switch_mode(self, sheet: SheetView) -> None:
        """Move them between In Creation and In Play. Back in creation, the
        Worksheet opens, as that is where they are changed."""
        if sheet.move is None or not self._ask_move(sheet.id, sheet.move):
            return
        if sheet.play_state == "In Play":
            self.window.open_worksheet(sheet.id)

    def ask_making(self, made: WorksheetView, act: Act) -> None:
        """Make a change from their Worksheet. Moved to In Play, their sheet
        gets a wax seal with their initial."""
        if self._ask_move(made.id, act) and act.intent == "move_to_play":
            initial = made.name.strip()[:1].upper() or "A"
            motion.press_seal(
                self.window.body,
                lambda g, c, r: medallions.member_seal(g, c, r, None, initial),
            )

    def _ask_move(self, character_id: str, act: Act) -> Applied | None:
        """`ask_act`, and for one that moves them to In Play, first ask about
        what is typed on their Worksheet, which goes once they have moved."""
        if act.intent != "move_to_play":
            return self.ask_act(act)
        if not self._settle_typed(character_id):
            return None
        if (moved := self.ask_act(act)) is not None:
            self.typed.pop(character_id, None)
        return moved

    def _settle_typed(self, character_id: str) -> bool:
        """Ask whether to save what is typed on their Worksheet, and save it if
        so; whether to go on. Nothing is asked with nothing to save."""
        window, typed = self.window, self.typed.get(character_id, {})
        form = SaveBeforePlayForm(character_id=character_id, typed=typed)
        make = self._reads(form.request)
        request = window.reading(make)
        if request is None:
            return window.saga is not None  # closed, if it couldn't be read
        box = FormWindow[Command, Applied | Literal["unsaved"]](
            request,
            partial(window.reading, make),
            self._submit,
            window.palette_,
            window,
            window.ask,
        )
        box.offer(request.instead, "unsaved")
        window.ask(box)
        if isinstance(box.outcome, Applied):
            typed.clear()
        return box.outcome is not None

    def evaluate_drafts(
        self, made: WorksheetView, saga: SagaReads, catalog: Catalog
    ) -> dict[str, XpRows]:
        """Evaluate every open draft for `made` inside the caller's snapshot,
        dropping closed steps and stale edits so view and rows share one
        saga version."""
        open_tables = {
            step.table.stage_id: step.table
            for step in made.steps
            if step.table is not None
        }
        held = self.typed.get(made.id)
        if held is not None:
            for gone in [stage_id for stage_id in held if stage_id not in open_tables]:
                held.pop(gone, None)
        initial: dict[str, XpRows] = {}
        for stage_id, table in open_tables.items():
            if held is not None and stage_id in held:
                evaluated = xp_table_rows(
                    saga, DESKTOP, made.id, stage_id, catalog, held[stage_id]
                )
                if evaluated is not None:
                    held[stage_id] = evaluated.typed
                    initial[stage_id] = evaluated
                    continue
            initial[stage_id] = XpRows(
                rows=table.rows,
                budget=table.budget,
                version=table.version,
                columns=table.columns,
            )
        return initial

    def drafts(self, character_id: str) -> Drafts:
        """What was typed on their Worksheet, and what its tables ask."""

        def evaluate(stage_id: str, typed: Typed) -> XpRows | None:
            return self.window.reading(
                self._reads(
                    lambda saga, viewer, catalog: xp_table_rows(
                        saga, viewer, character_id, stage_id, catalog, typed
                    )
                )
            )

        def add(stage_id: str, typed: Typed) -> Picked | None:
            make = partial(
                self.window.reading,
                self._reads(
                    lambda saga, viewer, catalog: xp_table_add(
                        saga, viewer, character_id, stage_id, catalog, typed
                    )
                ),
            )
            if (request := make()) is None:
                return None
            box = FormWindow[Picked, Picked](
                request,
                make,
                lambda each: each,
                self.window.palette_,
                self.window,
                self.window.ask,
            )
            self.window.ask(box)
            return box.outcome

        def save(stage_id: str, version: int, typed: Typed) -> bool:
            prepared = self.window.reading(
                self._reads(
                    lambda saga, viewer, catalog: xp_table_command(
                        saga,
                        viewer,
                        character_id,
                        stage_id,
                        catalog,
                        typed,
                        version=version,
                    )
                )
            )
            if prepared is None:
                return False
            if prepared.refused is not None:
                self.window.tell("These Changes Weren't Saved", prepared.refused.words)
                return False
            if prepared.command is None:
                return False
            result = self._submit(prepared.command)
            if not isinstance(result, Applied):
                self.window.tell("These Changes Weren't Saved", result.words)
            return isinstance(result, Applied)

        return Drafts(
            typed=self.typed.setdefault(character_id, {}),
            evaluate=evaluate,
            add=add,
            save=save,
            redraw=self.window.redraw_in_place,
        )
