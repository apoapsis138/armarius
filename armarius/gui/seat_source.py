"""A joined saga's pages and changes, asked of the host that has it open.

Pattern: Remote Proxy. A form the host holds open is stood in for by one here,
which knows only what it asks and that its answers go back to the host. Nothing
is sent again, and nothing waits to be sent: what may have been lost is said.
"""

from __future__ import annotations

import logging
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING, Final, cast

from PySide6.QtCore import QObject, Qt, Signal, Slot

from ..commands import Applied, Refused
from ..port import Asked, FormRequest, Given, Picked, SheetView, Ticked, Told, XpRows
from ..port.identity import SetScoreForm
from ..port.pages import Page, PageAsk
from ..port.saga import SagaView
from ..port.table_asks import AddRow, ReadRows, SaveLabSeasons, SaveRow
from ..remote.client import HostUnreachableError, SeatClientError, new_request_id
from ..remote.page_asks import (
    AskForm,
    Asking,
    Chosen,
    CloseForm,
    LostRoll,
    Made,
    OpenedForm,
    OpenForm,
    SubmitForm,
    TickEntry,
    TurnedDown,
    Unchanged,
)
from ..remote.view_codec import HeldForm
from ..seats import Viewer
from .eval_seam import FormEvaluator, TickForm
from .seat_form import FORM_LOST, HostAnswer, SeatForm, held
from .source import TYPING_RESTS, Making, Opening, Sent
from .step_edits import SaveOutcome
from .waiting import Deliver, later, waited, when_free

if TYPE_CHECKING:
    from .joined_session import JoinedSession
    from .window import MainWindow

CONNECTION_LOST: Final = "Connection Lost"
_NOT_SENT: Final = "The connection is lost, so nothing was sent."
_MAY_HAVE_APPLIED: Final = (
    "The connection dropped while this was being sent. It may or may not have "
    "applied; nothing will be sent again. Look at the sheet once you are "
    "connected again."
)
_CLOSED: Final = "The saga was closed."
#: The most the Pictures kept may come to (bytes). A page's past that are drawn
#: as if they were gone.
MOST_PICTURES: Final = 64 * 1024 * 1024

log = logging.getLogger(__name__)


class SeatSource(QObject):
    """`session`'s, until `close`."""

    #: The number of something asked that has been answered.
    _came = Signal(int)

    def __init__(self, session: JoinedSession, window: MainWindow) -> None:
        super().__init__(session)
        self._session, self._window = session, window
        self._client = session.client
        #: Told what became of each thing asked: an error, or None if it came.
        self._out: dict[int, Callable[[SeatClientError | None], None]] = {}
        self._asked, self._closed = 0, False
        self._forms: dict[str, SeatForm] = {}
        self._pictures: OrderedDict[str, bytes] = OrderedDict()
        #: The newest page the host gave, shown while it is out of reach.
        self._held: Page | None = None
        #: One asked for ahead of its being drawn, and what was asked.
        self._ready: tuple[PageAsk, Page] | None = None
        self._refreshing = self._stale = False
        self._lost_roll: LostRoll | None = None
        self._telling = False
        #: Why the last page couldn't be had, if the connection was why.
        self.failed: SeatClientError | None = None
        self._came.connect(self._take, Qt.ConnectionType.QueuedConnection)

    @property
    def viewer(self) -> Viewer:
        return Viewer(self._session.seat_id, self._session.role)

    def close(self) -> None:
        """Tell whatever still waits that no answer will come."""
        self._closed = True
        waiting, self._out = self._out, {}
        for finish in waiting.values():
            finish(HostUnreachableError(_CLOSED))

    # Asking the host

    def _await[Out](
        self, future: Future[Out], deliver: Deliver[Out | SeatClientError]
    ) -> None:
        def finish(lost: SeatClientError | None) -> None:
            deliver(_outcome(future) if lost is None else lost)

        if self._closed:
            finish(HostUnreachableError(_CLOSED))
            return
        self._asked += 1
        number = self._asked
        self._out[number] = finish
        # Called on the client's thread, or on this one if it is here already.
        # The signal is queued either way, so whoever asks is never answered
        # while still asking.
        future.add_done_callback(lambda _: self._came.emit(number))

    @Slot(int)
    def _take(self, number: int) -> None:
        if (finish := self._out.pop(number, None)) is not None:
            finish(None)

    def _ask(
        self, asking: Asking, deliver: Deliver[HostAnswer], request_id: str = ""
    ) -> None:
        if self._closed:
            deliver(HostUnreachableError(_CLOSED))
            return
        name = request_id or new_request_id()
        self._await(self._client.ask_page(asking, name), deliver)

    # Pages

    def page(self, ask: PageAsk, deliver: Deliver[Page | None]) -> None:
        """The page as the host has it now, or the last it gave while no newer
        one can be had; None if it never gave one."""
        ready, self._ready = self._ready, None
        if ready is not None and ready[0] == ask:
            deliver(ready[1])
            return

        def came(page: Page | None) -> None:
            if page is None and self._held is not None:
                lost = any(typed.is_changed for typed in ask.typed.values())
                page = replace(self._held, superseded=lost)
            deliver(page)

        self._fetch(ask, came)

    def _fetch(self, ask: PageAsk, deliver: Deliver[Page | None]) -> None:
        def came(answer: HostAnswer) -> None:
            if isinstance(answer, Page):
                self._with_pictures(answer, deliver)
                return
            self.failed = answer if isinstance(answer, SeatClientError) else None
            deliver(None)

        self._ask(ask, came)

    def _with_pictures(self, page: Page, deliver: Deliver[Page | None]) -> None:
        """Deliver `page` once each Picture it names is here or can't be had."""
        named = _pictures_of(page)
        wanted = named - self._pictures.keys()

        def done() -> None:
            self._trim(named)
            self._held = page
            deliver(page)

        def came(name: str, picture: bytes | SeatClientError) -> None:
            wanted.discard(name)
            if isinstance(picture, bytes):
                kept = sum(len(self._pictures.get(each, b"")) for each in named)
                if kept + len(picture) <= MOST_PICTURES:
                    self._pictures[name] = picture
            if not wanted:
                done()

        if not wanted:
            done()
        for name in tuple(wanted):
            self._await(self._client.fetch_picture(name), partial(came, name))

    def _trim(self, named: set[str]) -> None:
        for name in named & self._pictures.keys():
            self._pictures.move_to_end(name)
        size = sum(map(len, self._pictures.values()))
        while size > MOST_PICTURES and next(iter(self._pictures)) not in named:
            _, dropped = self._pictures.popitem(last=False)
            size -= len(dropped)

    def picture(self, name: str) -> bytes | None:
        return self._pictures.get(name)

    def refresh(self) -> None:
        """Ask for the page on show again, and draw it once it is here."""
        if self._refreshing:
            self._stale = True
            return
        if not self._on_show():
            return
        self._refreshing, self._stale, self._ready = True, False, None
        ask = self._window.changes.page_ask(self._window.current_page())

        def came(page: Page | None) -> None:
            self._refreshing = False
            if page is not None:
                self._ready = ask, page
                when_free(self._draw)
            if self._stale:
                self.refresh()

        self._fetch(ask, came)

    def _draw(self) -> None:
        if self._on_show():
            self._window.changes.on_saga_changed()

    def _on_show(self) -> bool:
        window = self._window
        return not self._closed and window.in_joined and window.joined is self._session

    # Forms

    def send(self, made: Making, deliver: Deliver[Sent]) -> None:
        match made:
            case SubmitForm():
                self._submit(made, deliver)
            case HeldForm():
                opening = OpenForm(handle=made.handle)
                self._ask(opening, lambda answer: deliver(self._opened(answer)))
            case SetScoreForm():
                self._ask(made, lambda answer: deliver(self._opened(answer)))
            case _:
                raise ValueError(f"No seat sends a {type(made).__name__}.")

    def _opened(self, answer: HostAnswer) -> Sent:
        """The form that was opened, or why none was."""
        match answer:
            case OpenedForm():
                return self._changing(answer)
            case Made():
                return answer.told
            case TurnedDown():
                return answer.told or Refused(answer.reason, answer.words)
            case HostUnreachableError():
                return Told(title=CONNECTION_LOST, words=_NOT_SENT)
            case _:
                pass
        return None

    def _submit(self, made: SubmitForm, deliver: Deliver[Sent]) -> None:
        form, request_id = self._forms[made.form_id], new_request_id()

        def came(answer: HostAnswer) -> None:
            self._settle(form, answer)
            match answer:
                case Made():
                    deliver(Applied(event=None, created_id=answer.created_id))
                case TurnedDown():
                    deliver(Refused(answer.reason, answer.words))
                case HostUnreachableError(after_send=True):
                    self._lost(request_id)
                    deliver(None)
                case HostUnreachableError():
                    deliver(Refused("invalid", FORM_LOST))
                case _:
                    deliver(self._opened(answer))

        form.ask(made, came, request_id)

    def lose_forms(self) -> None:
        """The host let go of each form with the connection."""
        for form in self._forms.values():
            form.lost = True

    def _settle(self, form: SeatForm, answer: HostAnswer) -> None:
        form.settle(answer)
        if not form.open:
            self._forms.pop(form.name, None)

    def _changing(self, opened: OpenedForm) -> Opening:
        def build(_: SeatForm, given: Given) -> Making:
            return SubmitForm(form_id=opened.form_id, given=given)

        return self._opening(opened, build)

    def _choosing(
        self, opened: OpenedForm, kind: type
    ) -> Opening[Ticked | Picked | Refused]:
        """One whose answers come to a `kind`, kept by what it is opened over."""

        def build(form: SeatForm, given: Given) -> Ticked | Picked | Refused:
            asking = SubmitForm(form_id=opened.form_id, given=given)
            answer = waited(partial(form.ask, asking))
            self._settle(form, answer)
            match answer:
                case Chosen() if isinstance(answer.value, kind):
                    return answer.value
                case TurnedDown():
                    return Refused(answer.reason, answer.words)
                case _:
                    pass
            return Refused("invalid", form.why_over() or _NOT_SENT)

        return self._opening(opened, build)

    def _opening[Built](
        self, opened: OpenedForm, build: Callable[[SeatForm, Given], Built]
    ) -> Opening[Built]:
        form = self._forms[opened.form_id] = SeatForm(opened.form_id, self._ask)
        request = FormRequest[Built](
            title=opened.title,
            asks=lambda _: opened.asked,
            build=partial(build, form),
            confirm=opened.confirm,
            cancel=opened.cancel,
            caution=opened.caution,
            refused=lambda _: form.told,
            done=lambda _given, _applied: form.told,
            then=lambda _: form.then,
            left=held(opened.left),
        )
        return Opening(
            request=request,
            again=lambda: request if form.open else None,
            evaluator=FormEvaluator(
                ask=partial(self._check, form),
                initial=opened.asked,
                tick=partial(self._tick, form),
                delay_ms=TYPING_RESTS,
                is_open=lambda: form.open,
                why_over=form.why_over,
            ),
            close=partial(self._leave, form),
        )

    def _check(
        self, form: SeatForm, given: Given, deliver: Deliver[Asked | None]
    ) -> None:
        form.ask(
            AskForm(form_id=form.name, given=given),
            lambda answer: deliver(answer if isinstance(answer, Asked) else None),
        )

    def _tick(
        self,
        form: SeatForm,
        given: Given,
        key: str,
        value: str,
        ticked: tuple[Ticked, ...],
        deliver: Deliver[TickForm | None],
    ) -> None:
        asking = TickEntry(
            form_id=form.name, given=given, key=key, value=value, ticked=ticked
        )

        def came(answer: HostAnswer) -> None:
            if not isinstance(answer, OpenedForm):
                deliver(None)
                return
            opening = self._choosing(answer, Ticked)
            request = cast("FormRequest[Ticked | Refused]", opening.request)
            ticking = opening.evaluator
            deliver(TickForm(request=request, evaluator=ticking, close=opening.close))

        form.ask(asking, came)

    def _leave(self, form: SeatForm) -> None:
        if self._forms.pop(form.name, None) is not None:
            form.ask(CloseForm(form_id=form.name), lambda _: None)

    # A Worksheet's tables

    def rows(self, asked: ReadRows, deliver: Deliver[XpRows | None]) -> None:
        self._ask(
            asked,
            lambda answer: deliver(answer if isinstance(answer, XpRows) else None),
        )

    def add(
        self, asked: AddRow, deliver: Deliver[Opening[Picked | Refused] | Told | None]
    ) -> None:
        def came(answer: HostAnswer) -> None:
            if isinstance(answer, OpenedForm):
                opening = self._choosing(answer, tuple)
                deliver(cast("Opening[Picked | Refused]", opening))
            elif isinstance(answer, HostUnreachableError):
                deliver(Told(title=CONNECTION_LOST, words=_NOT_SENT))
            else:
                deliver(None)

        self._ask(asked, came)

    def save(
        self, typed: SaveRow | SaveLabSeasons, deliver: Deliver[SaveOutcome]
    ) -> None:
        def came(answer: HostAnswer) -> None:
            match answer:
                case Made():
                    deliver(SaveOutcome("saved"))
                case Unchanged():
                    deliver(SaveOutcome("unchanged"))
                case TurnedDown():
                    deliver(SaveOutcome("refused", answer.words))
                case HostUnreachableError(after_send=True):
                    self._lost()
                    deliver(SaveOutcome("lost"))
                case HostUnreachableError():
                    deliver(SaveOutcome("refused", _NOT_SENT))
                case _:
                    deliver(SaveOutcome("refused"))

        self._ask(typed, came)

    # What was lost on its way

    def _lost(self, request_id: str = "") -> None:
        """Say that what was sent may have applied, once its box is closed. If
        it was a roll, its answer is asked for by `request_id`."""
        if request_id:
            self._lost_roll = LostRoll(
                character_id=self._window.character_id, roll_request_id=request_id
            )
        self._telling = True
        later(self, self._tell_lost)

    def _tell_lost(self) -> None:
        if self._on_show():
            self._window.tell(CONNECTION_LOST, _MAY_HAVE_APPLIED)
        self._telling = False
        self.recover()

    def recover(self) -> None:
        """Show how a roll fell whose answer was lost, once connected again."""
        lost = self._lost_roll
        if lost is None or self._telling or not self._on_show():
            return
        if not self._client.signed_in:
            return
        self._lost_roll = None

        def keep() -> None:
            self._lost_roll = self._lost_roll or lost

        def show(found: Sent) -> None:
            if self._on_show():
                self._window.changes.show(found)
                return
            keep()
            if isinstance(found, Opening):
                found.close()

        def came(answer: HostAnswer) -> None:
            match answer:
                case OpenedForm() | Made():
                    when_free(partial(show, self._opened(answer)))
                case SeatClientError() | TurnedDown():
                    keep()
                case _:
                    pass  # It was no roll, or a newer one has been made.

        self._ask(lost, came)


def _outcome[Out](future: Future[Out]) -> Out | SeatClientError:
    if future.cancelled():
        return HostUnreachableError(_CLOSED)
    if (error := future.exception()) is None:
        return future.result()
    if isinstance(error, SeatClientError):
        return error
    # Delivered as an error too, so that a wait always ends.
    log.error("Asking the host failed.", exc_info=error)
    return SeatClientError("Armarius couldn't read the host's answer.")


def _pictures_of(page: Page) -> set[str]:
    match page.view:
        case SagaView() as front:
            return {who.portrait for who in front.people if who.portrait}
        case SheetView() as sheet if sheet.portrait:
            return {sheet.portrait}
        case _:
            pass
    return set()
