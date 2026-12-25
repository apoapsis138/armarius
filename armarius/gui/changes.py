"""Asking for a change to the open saga and having it made: the pop-up box of
its form, or none for one that asks nothing, and a notice of a refusal.

Pattern: Mediator (pages say what they want changed, and only this knows the
form's box, the saga's single writer and the page to turn to afterwards).
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING

from ..commands import Applied, Command, NeedsConfirmation, Refused
from ..port import (
    Act,
    FormRequest,
    MoveToPlayForm,
    Picked,
    SheetView,
    Typed,
    WorksheetView,
)
from ..seats import DESKTOP
from . import medallions, motion
from .form_window import FormWindow
from .step_abilities import Drafts

if TYPE_CHECKING:
    from .window import MainWindow


class Changes:
    """What `window`'s pages have changed in its open saga."""

    def __init__(self, window: MainWindow) -> None:
        self.window = window
        #: What was typed on each character's Worksheet and not saved, by step.
        self.typed: dict[str, dict[str, Typed]] = {}

    def ask_act(self, act: Act) -> bool:
        """Make the change an act a page was handed is for, asking what it
        needs in a pop-up box; whether it was made."""
        if self.window.saga is None:
            return False
        saga, catalog = self.window.saga.reader, self.window.loaded_catalog()
        return self.ask_form(lambda: act.form.request(saga, DESKTOP, catalog))

    def ask_form(self, make: Callable[[], FormRequest | None]) -> bool:
        """Show the pop-up box for a change to the open saga, and say whether
        it was made. `make` asks the form from the saga as it is, and None
        shows nothing. A form with nothing to ask or say is made at once."""
        if self.window.saga is None or (request := self.window.reading(make)) is None:
            return False
        asked = request.asked()
        if not (asked.questions or asked.says or asked.problem):
            return self._make_now(request)

        def send(command: Command) -> str:
            stopped = self._submit(command)
            return stopped.words if stopped else ""

        again = partial(self.window.reading, make)
        return bool(
            self.window.ask(
                FormWindow(request, again, send, self.window.palette_, self.window)
            )
        )

    def _make_now(self, request: FormRequest) -> bool:
        """Make the change of a form that asks nothing, or tell why not."""
        stopped = self._submit(request.command({}))
        if stopped is None:
            return True
        told = request.refused(stopped) if isinstance(stopped, Refused) else None
        if told is not None:
            self.window.tell(told.title, told.words)
        else:
            self.window.tell(request.title, stopped.words)
        return False

    def _submit(self, command: Command) -> Refused | NeedsConfirmation | None:
        """Have a Command applied to the open saga; None once it was."""
        assert self.window.saga is not None  # a page of it asked
        result = self.window.saga.writer.submit(command).result()
        return None if isinstance(result, Applied) else result

    def switch_mode(self, sheet: SheetView) -> None:
        """Move them between In Creation and In Play. Back in creation, the
        Worksheet opens, as that is where they are changed."""
        if sheet.move is None or not self.ask_act(sheet.move):
            return
        if sheet.play_state == "In Play":
            self.window.open_worksheet(sheet.id)

    def ask_making(self, made: WorksheetView, act: Act) -> None:
        """Make a change from their Worksheet. Moved to In Play, their sheet
        gets a wax seal with their initial."""
        if self.ask_act(act) and isinstance(act.form, MoveToPlayForm):
            initial = made.name.strip()[:1].upper() or "A"
            motion.press_seal(
                self.window.body,
                lambda g, c, r: medallions.member_seal(g, c, r, None, initial),
            )

    def drafts(self, character_id: str) -> Drafts:
        """What was typed on their Worksheet, and what its tables ask."""

        def pick(make: Callable[[], FormRequest[Picked]]) -> Picked | None:
            picked: list[Picked] = []

            def take(chosen: Picked) -> str:
                picked.append(chosen)
                return ""

            self.window.ask(
                FormWindow(make(), make, take, self.window.palette_, self.window)
            )
            return picked[-1] if picked else None

        def save(command: Command) -> bool:
            stopped = self._submit(command)
            if stopped is not None:
                self.window.tell("These Changes Weren't Saved", stopped.words)
            return stopped is None

        return Drafts(
            typed=self.typed.setdefault(character_id, {}),
            pick=pick,
            save=save,
            redraw=self.window.redraw_in_place,
        )
