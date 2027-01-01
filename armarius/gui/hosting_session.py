"""Hosting the open saga for its players: the desk that does it, the Host for
Players window beside the page, and each thing asked in either.

Pattern: Mediator. The window and the Players list say what the storyguide
wants done; only this asks its form, has the desk do it, shows what came of it
and draws both again.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Final

from PySide6.QtWidgets import QDialog, QWidget

from ..commands import Refused
from ..host_desk import DeskRefusal, IssuedInvite
from ..port import FormRequest, Told
from ..port.hosting import (
    HOSTING_TITLE,
    HostingView,
    hosting_view,
    invite_form,
    leave_form,
    new_passcode_form,
)
from ..port.players import (
    Adding,
    Step,
    add_player_form,
    delete_player_form,
    edit_player_form,
)
from ..remote.desk import SeatsDesk
from ..store import StoreError
from .add_player import AddPlayerWindow
from .form_window import FormWindow
from .fresh_copies import fresh_copy
from .hosting import HostingWindow, InviteDialog
from .notice import Notice
from .themes import Palette

if TYPE_CHECKING:
    from .open_saga import OpenSaga
    from .window import MainWindow

#: What a step may end with to be shown; None for nothing.
type Ended = Told | IssuedInvite | None

_UNCHANGED: Final = "Nothing was changed."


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
        self.desk = SeatsDesk(
            saga.writer,
            saga.reader.path,
            saga.reader.saga_id,
            fresh_copy=fresh_copy,
        )
        #: The Host for Players window, once opened.
        self.shown: HostingWindow | None = None
        self._closed = False
        #: What is asked now, each box over the one before it.
        self._asking: list[QDialog] = []
        saga.on_close(self.close)

    def close(self) -> None:
        """Stop hosting and take back what is asked, as the saga closes."""
        self._closed = True
        for box in reversed(self._asking):
            box.reject()
        if self.shown is not None:
            self.shown.hide()
            self.shown.deleteLater()
            self.shown = None
        self.desk.close()

    def _ask(self, box: QDialog) -> None:
        self._asking.append(box)
        try:
            self.window.ask(box)
        finally:
            self._asking.remove(box)

    def may_end(self, what: str) -> bool:
        """Whether hosting may end, as closing `what` does: asked first while
        the saga is hosted."""
        if not self.desk.hosting:
            return True
        prompt = leave_form(what)
        box = self._box(prompt, lambda: prompt, self.window)
        self._ask(box)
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

    def put_away(self) -> None:
        """Close the window; the saga stays hosted."""
        if self.shown is not None:
            self.shown.hide()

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
        theme once nothing is asked over it."""
        if self.shown is None or not self.shown.isVisible():
            return
        asking = any(each.isVisible() for each in self.shown.findChildren(QDialog))
        if self.shown.p != self._palette() and not asking:
            self._draw_window().show()
        else:
            self.shown.refresh()

    # What is asked

    def run(
        self,
        make: Callable[[], FormRequest[Step] | Told | None],
        *,
        beside: bool = False,
    ) -> None:
        """Ask the form `make` gives over the page, or over the window `beside`
        it, and do what is agreed to. `make` is called again after a refusal."""
        try:
            made = make()
        except (DeskRefusal, StoreError) as refused:
            made = Told(title=HOSTING_TITLE, words=str(refused))
        if isinstance(made, FormRequest):
            box = self._box(made, lambda: self._again(make), self._under(beside))
            self._ask(box)
            self._finish(box.outcome, beside)
        else:
            self._finish(made, beside)

    def _under(self, beside: bool) -> QWidget:
        """What a box is drawn over. Asked for each: a theme change makes the
        window anew."""
        return self.shown if beside and self.shown is not None else self.window

    def _again[Plan](
        self, make: Callable[[], FormRequest[Plan] | Told | None]
    ) -> FormRequest[Plan] | None:
        """The form as it is now, after a refusal; None if there is none, as
        when the saga closed meanwhile."""
        if self._closed:
            return None
        try:
            made = make()
        except DeskRefusal, StoreError:
            return None
        return made if isinstance(made, FormRequest) else None

    def _box(
        self,
        request: FormRequest[Step],
        again: Callable[[], FormRequest[Step] | None],
        parent: QWidget,
        does: Callable[[Step], None] | None = None,
    ) -> FormWindow[Step, Ended]:
        """What is agreed to is done before the box closes, or given to `does`."""

        def send(step: Step) -> Ended | Refused:
            return does(step) if does else self._do(step, box)

        box = FormWindow[Step, Ended](
            request, again, send, self._palette(), parent, self._ask
        )
        return box

    def _do(self, step: Step, box: QWidget) -> Ended | Refused:
        """Take the step, asking first over `box` what it asks in turn."""
        if self._closed:
            return Refused("invalid", _UNCHANGED)
        try:
            end = step()
        except DeskRefusal as refused:
            return Refused("invalid", str(refused))
        if not isinstance(end, FormRequest):
            return end
        agreed: list[Step] = []
        self._ask(self._box(end, lambda: end, box, agreed.append))
        if not agreed:
            return Refused("invalid", _UNCHANGED)
        return self._do(agreed[0], box)

    def _finish(self, end: Ended, beside: bool = False) -> None:
        """Show what a step ended with, over everything as it now is. The saga
        may have closed while it was asked."""
        if self._closed:
            return
        self.refresh()
        self.window.redraw_in_place()
        if self._closed:
            return
        p, parent = self._palette(), self._under(beside)
        if isinstance(end, Told):
            self._ask(Notice(end.title, end.words, p, parent))
        elif end is not None:
            self._ask(InviteDialog(end, p, parent))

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
        except (DeskRefusal, StoreError) as refused:
            self._finish(Told(title="Add Player", words=str(refused)))
            return
        box = AddPlayerWindow(
            made,
            lambda: self._again(make),
            send,
            self._palette(),
            self.window,
            self._ask,
            hosting=desk.hosting,
        )
        self._ask(box)
        self._finish(box.outcome)

    def edit_player(self, player_id: str) -> None:
        reader = self.saga.reader

        def make() -> FormRequest[Step] | None:
            with reader.snapshot():
                return edit_player_form(reader, self.desk, player_id)

        self.run(make)

    def new_passcode(self, key: str) -> None:
        """Answer the ask for one in the row `key`."""
        reader = self.saga.reader

        def make() -> FormRequest[Step] | Told | None:
            with reader.snapshot():
                return new_passcode_form(reader, self.desk, key)

        self.run(make, beside=True)

    def delete_player(self, player_id: str) -> None:
        self.run(lambda: delete_player_form(self.desk, player_id))

    def invite(self, player_id: str = "", *, beside: bool = False) -> None:
        self.run(lambda: invite_form(self.desk, player_id), beside=beside)
