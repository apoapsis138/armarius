"""Hosting the open saga for its players: the desk that does it, the Host for
Players window beside the page, and each thing asked in either.

Pattern: Mediator. The window and the Players list say what the storyguide
wants done; only this asks its form, has the desk do it, shows what came of it
and draws both again.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QWidget

from ..commands import Refused
from ..host_desk import DeskRefusal, IssuedInvite
from ..port import FormRequest, Told
from ..port.hosting import (
    HOSTING_TITLE,
    HostingView,
    hosting_view,
    invite_form,
    leave_form,
)
from ..port.players import (
    Adding,
    Step,
    add_player_form,
    delete_player_form,
    edit_player_form,
)
from ..remote.desk import SeatsDesk
from .add_player import AddPlayerWindow
from .form_window import FormWindow
from .hosting import HostingWindow, InviteDialog
from .notice import Notice
from .themes import Palette

if TYPE_CHECKING:
    from .open_saga import OpenSaga
    from .window import MainWindow

#: What a step may end with to be shown; None for nothing.
type Ended = Told | IssuedInvite | None


def host_session(window: MainWindow) -> HostSession:
    """The open saga's, made on first use."""
    saga = window.saga
    assert saga is not None
    if saga.hosting is None:
        saga.hosting = HostSession(window, saga)
    return saga.hosting


class HostSession:
    def __init__(self, window: MainWindow, saga: OpenSaga) -> None:
        self.window, self.saga = window, saga
        self.desk = SeatsDesk(saga.writer, saga.reader.path, saga.reader.saga_id)
        #: The Host for Players window, once opened.
        self.shown: HostingWindow | None = None
        self._closed = False
        saga.on_close(self.close)

    def close(self) -> None:
        """Stop hosting, as the saga closes."""
        self._closed = True
        if self.shown is not None:
            self.shown.hide()
            self.shown.deleteLater()
            self.shown = None
        self.desk.close()

    def may_close(self) -> bool:
        """Whether the app may close: asked first while it hosts, as closing
        ends every player's connection."""
        if not self.desk.hosting:
            return True
        prompt = leave_form()
        box = self._box(prompt, lambda: prompt, self.window)
        self.window.ask(box)
        return box.result() == box.DialogCode.Accepted

    # The window

    def view(self) -> HostingView:
        return hosting_view(self.saga.reader, self.desk)

    def open(self) -> None:
        """Open the Host for Players window beside the page, or bring it
        forward."""
        shown = self.shown
        if shown is None or not shown.isVisible():
            shown = self._draw_window()
            shown.show()
        shown.raise_()
        shown.activateWindow()

    def _palette(self) -> Palette:
        """The theme's own, whatever the page on show is drawn on."""
        return self.window.theme.palette_for(self.window.dark, False)

    def _draw_window(self) -> HostingWindow:
        before, self.shown = (
            self.shown,
            HostingWindow(self, self._palette(), self.window),
        )
        if before is not None:
            self.shown.setGeometry(before.geometry())
            self.shown.tabs.choose(before.tabs.chosen())
            before.hide()
            before.deleteLater()
        return self.shown

    def refresh(self) -> None:
        """Draw the window's rows again, or all of it in a newly chosen
        theme."""
        if self.shown is None or not self.shown.isVisible():
            return
        if self.shown.p != self._palette():
            self._draw_window().show()
        else:
            self.shown.refresh()

    # What is asked

    def run(
        self,
        make: Callable[[], FormRequest[Step] | Told | None],
        over: QWidget | None = None,
    ) -> None:
        """Ask the form `make` gives over the page, or `over` a window, and
        do what is agreed to. `make` is called again after a refusal."""
        parent = over or self.window

        def again() -> FormRequest[Step] | None:
            made = make()
            return made if isinstance(made, FormRequest) else None

        try:
            made = make()
        except DeskRefusal as refused:
            made = Told(title=HOSTING_TITLE, words=str(refused))
        if isinstance(made, FormRequest):
            box = self._box(made, again, parent)
            self.window.ask(box)
            self._finish(box.outcome, parent)
        else:
            self._finish(made, parent)

    def _box(
        self,
        request: FormRequest[Step],
        again: Callable[[], FormRequest[Step] | None],
        parent: QWidget,
    ) -> FormWindow[Step, Ended]:
        def send(step: Step) -> Ended | Refused:
            return self._do(step, box)

        ask = self.window.ask
        box = FormWindow[Step, Ended](
            request, again, send, self._palette(), parent, ask
        )
        return box

    def _do(self, step: Step, box: QWidget) -> Ended | Refused:
        """Take the step, asking first over `box` what it asks in turn."""
        try:
            end = step()
        except DeskRefusal as refused:
            return Refused("invalid", str(refused))
        if not isinstance(end, FormRequest):
            return end
        sure = self._box(end, lambda: end, box)
        self.window.ask(sure)
        if sure.result() != sure.DialogCode.Accepted:
            return Refused("invalid", "Nothing was changed.")
        return sure.outcome

    def _finish(self, end: Ended, parent: QWidget) -> None:
        """Show what a step ended with, over everything as it now is. The saga
        may have closed while it was asked."""
        if self._closed:
            return
        self.refresh()
        self.window.redraw_in_place()
        p = self._palette()
        if isinstance(end, Told):
            self.window.ask(Notice(end.title, end.words, p, parent))
        elif end is not None:
            self.window.ask(InviteDialog(end, p, parent))

    # The Players

    def add_player(self) -> None:
        reader, desk = self.saga.reader, self.desk
        suggested = desk.suggest_passcode()

        def make() -> FormRequest[Adding]:
            with reader.snapshot():
                return add_player_form(reader, desk, suggested)

        def send(adding: Adding, inviting: bool) -> Ended | Refused:
            return self._do(lambda: adding(inviting), box)

        try:
            made = make()
        except DeskRefusal as refused:
            self._finish(Told(title="Add Player", words=str(refused)), self.window)
            return
        box = AddPlayerWindow(
            made,
            make,
            send,
            self._palette(),
            self.window,
            self.window.ask,
            hosting=desk.hosting,
        )
        self.window.ask(box)
        self._finish(box.outcome, self.window)

    def edit_player(self, player_id: str, over: QWidget | None = None) -> None:
        reader = self.saga.reader

        def make() -> FormRequest[Step] | None:
            with reader.snapshot():
                return edit_player_form(reader, self.desk, player_id)

        self.run(make, over)

    def delete_player(self, player_id: str) -> None:
        self.run(lambda: delete_player_form(self.desk, player_id))

    def invite(self, player_id: str = "", over: QWidget | None = None) -> None:
        self.run(lambda: invite_form(self.desk, player_id), over)
