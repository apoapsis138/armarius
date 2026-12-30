"""The pages and open forms the host keeps for one signed-in connection.

The host builds each page and each question from the saga as that seat may read
it, keeps the forms themselves, and turns a seat's answers into a Command. A
form answers from what the seat could read as it was opened; the writer judges
the Command by the seat's role as it is then.

Pattern: Memento, held by handle. What a page's act asks stays here, and the
seat holds only the handle it hands back.
"""

from __future__ import annotations

import secrets
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import partial
from typing import cast

from ..catalog import Catalog
from ..commands import (
    Applied,
    Command,
    NeedsConfirmation,
    Refused,
    Result,
    store_error_refusal,
)
from ..commands.permissions import HOST_ONLY_COMMANDS, PENDING_REMOTE_WIRE
from ..commands.rolling import LatestRoll, RollCommand
from ..port import (
    OUT_OF_DATE,
    ActForm,
    FormRequest,
    LabSeasonsSave,
    Picked,
    Ticked,
    Told,
    XpTableSave,
    lab_seasons_command,
    prepare_next,
    xp_row_command,
    xp_table_add,
    xp_table_rows,
)
from ..port.forms import actor_for
from ..port.identity import SetScoreForm
from ..port.pages import PageAsk, read_page
from ..port.recovered_roll import RecoveredRoll
from ..seats import Viewer
from ..store import SagaReads, StoreError
from .page_asks import (
    AddRow,
    Answering,
    AskForm,
    Asking,
    Chosen,
    CloseForm,
    LostRoll,
    Made,
    Nothing,
    OpenedForm,
    OpenForm,
    ReadRows,
    SaveLabSeasons,
    SaveRow,
    SubmitForm,
    TickEntry,
    TurnedDown,
    Unchanged,
)

#: The handles kept, the newest: several of the longest pages' worth.
MOST_HANDLES = 4096
#: The forms a seat may have open, each over another.
MOST_FORMS = 8

_HOST_ONLY = "Only the host can do that."
_CLOSED = TurnedDown(reason="stale", words=OUT_OF_DATE)

#: Whatever a form's answers become: a Command, the next form, or what the form
#: it opened over keeps.
type _Request = FormRequest[object]


@dataclass(frozen=True, slots=True)
class Look:
    """The saga as it is now, for the seat asking."""

    saga: SagaReads
    viewer: Viewer
    catalog: Catalog


@dataclass(frozen=True, slots=True)
class ToSend:
    """A Command for the writer, and what its result comes to."""

    command: Command
    then: Callable[[Result, Look], Answering | ToSend]


@dataclass(frozen=True, slots=True)
class _Open:
    make: Callable[[Look], _Request | None]
    request: _Request
    #: Whether a refusal closes it, as it names the version its page showed.
    once: bool = False


class SeatPages:
    """One connection's, while its seat has one role. The host's worker's
    alone, as the reader is."""

    def __init__(self, viewer: Viewer) -> None:
        self.viewer = viewer
        self._count = 0
        # So that no name is given twice on a connection whose role came back.
        self._mark = secrets.token_hex(4)
        self._handles: OrderedDict[str, ActForm] = OrderedDict()
        self._named: dict[ActForm, str] = {}
        self._forms: OrderedDict[str, _Open] = OrderedDict()

    def keep(self, form: ActForm) -> str:
        """The handle `form` is asked for by from here on: the one an equal form
        has, so a table read again for each key typed uses up none."""
        handle = self._named.setdefault(form, "") or self._name("h")
        self._named[form], self._handles[handle] = handle, form
        self._handles.move_to_end(handle)
        if len(self._handles) > MOST_HANDLES:
            _, oldest = self._handles.popitem(last=False)
            del self._named[oldest]
        return handle

    def _name(self, kind: str) -> str:
        self._count += 1
        return f"{kind}-{self._mark}-{self._count}"

    def answer(
        self, look: Look, asking: Asking, request_id: str = ""
    ) -> Answering | ToSend:
        """What `asking` comes to, or the Command it asks for."""
        match asking:
            case PageAsk():
                return read_page(look.saga, look.viewer, look.catalog, asking)
            case OpenForm():
                form = self._handles.get(asking.handle)
                return _CLOSED if form is None else self._prepare(look, form)
            case SetScoreForm():
                return self._open(look, partial(_request, asking), once=True)
            case AddRow():
                return self._open(look, partial(_adding, asking))
            case ReadRows():
                rows = xp_table_rows(
                    look.saga,
                    look.viewer,
                    asking.character_id,
                    asking.stage_id,
                    look.catalog,
                    asking.typed,
                    age=asking.age,
                )
                return Nothing() if rows is None else rows
            case SaveRow() | SaveLabSeasons():
                return self._save(look, asking, again=True)
            case CloseForm():
                self._forms.pop(asking.form_id, None)
                return Nothing()
            case LostRoll():
                again = LatestRoll(
                    actor=actor_for(look.viewer),
                    character_id=asking.character_id,
                    roll_request_id=asking.roll_request_id,
                )
                return _sending(again, partial(self._found_again, asking))
            case _:
                return self._about_form(look, asking, request_id)

    def _about_form(
        self, look: Look, asking: AskForm | TickEntry | SubmitForm, request_id: str
    ) -> Answering | ToSend:
        held = self._forms.get(asking.form_id)
        if held is None:
            return _CLOSED
        self._forms.move_to_end(asking.form_id)
        match asking:
            case AskForm():
                return held.request.asked(asking.given)
            case TickEntry():
                return self._tick(look, held.request, asking)
            case SubmitForm():
                return self._submit(look, held, asking, request_id)

    def _prepare(self, look: Look, form: ActForm) -> Answering:
        prepared = prepare_next(form, look.saga, look.viewer, look.catalog)
        if isinstance(prepared, Refused):
            title: str = getattr(form, "title", "Change")
            told = Told(title=title, words=prepared.words)
            return TurnedDown(reason=prepared.reason, words=prepared.words, told=told)
        request = cast("_Request | None", prepared.request)
        return self._open(look, partial(_request, form), request)

    def _open(
        self,
        look: Look,
        make: Callable[[Look], _Request | None],
        request: _Request | None = None,
        *,
        once: bool = False,
    ) -> Answering:
        request = request or _made(look, make)
        if request is None:
            return Nothing()
        opened = OpenedForm(
            form_id=self._name("f"),
            title=request.title,
            confirm=request.confirm,
            cancel=request.cancel,
            asked=request.asked(),
        )
        self._forms[opened.form_id] = _Open(make, request, once)
        if len(self._forms) > MOST_FORMS:
            self._forms.popitem(last=False)
        return opened

    def _tick(self, look: Look, request: _Request, asking: TickEntry) -> Answering:
        may_tick = {
            value
            for each in request.asked(asking.given).questions
            if each.key == asking.key and each.kind == "several"
            for value in each.values
        }
        ticked = {asking.value, *(each.value for each in asking.ticked)}
        if not ticked <= may_tick:
            return _CLOSED
        ticking = cast(
            "_Request",
            request.tick_request(asking.given, asking.key, asking.value, asking.ticked),
        )
        return self._open(look, lambda _: ticking)

    def _submit(
        self, look: Look, held: _Open, asking: SubmitForm, request_id: str
    ) -> Answering | ToSend:
        try:
            made = held.request.command(asking.given)
        except StoreError as error:
            refused = store_error_refusal(error)
            return TurnedDown(reason="invalid", words=refused.words, again=True)
        except ValueError as error:
            return TurnedDown(reason="invalid", words=str(error), again=True)
        if isinstance(made, Command):
            if isinstance(made, RollCommand):
                made = replace(made, request_id=request_id)
            sending = _sending(made, partial(self._sent, asking))
            if isinstance(sending, TurnedDown):
                del self._forms[asking.form_id]
            return sending
        if isinstance(made, Ticked | tuple):
            del self._forms[asking.form_id]
            return Chosen(value=cast("Ticked | Picked", made))
        # Closed first, so that the next opens in its place and no other's.
        del self._forms[asking.form_id]
        answer = self._prepare(look, cast("ActForm", made))
        if not isinstance(answer, TurnedDown):
            return answer
        self._forms[asking.form_id] = held
        return self._remade(look, asking.form_id, answer)

    def _sent(self, asking: SubmitForm, result: Result, look: Look) -> Answering:
        held = self._forms.get(asking.form_id)
        match result:
            case Applied():
                self._forms.pop(asking.form_id, None)
                told = held.request.done(asking.given, result) if held else None
                return Made(created_id=result.created_id, told=told)
            case NeedsConfirmation():
                down = TurnedDown(reason="invalid", words=result.words)
            case Refused():
                down = _down(result)
                if held is not None:
                    down = replace(down, told=held.request.refused(result))
        return self._remade(look, asking.form_id, down)

    def _found_again(self, asking: LostRoll, result: Result, look: Look) -> Answering:
        if not isinstance(result, Applied):
            return Nothing()
        made = RecoveredRoll(
            character_id=asking.character_id,
            roll_id=result.roll_ids[0],
            roll=result.rolls[0],
        )
        opened = self._open(look, partial(_request, made))
        if not isinstance(opened, Nothing):
            return opened
        told = made.told(look.saga, look.viewer, look.catalog)
        return Nothing() if told is None else Made(told=told)

    def _remade(self, look: Look, form_id: str, down: TurnedDown) -> TurnedDown:
        """`down`, with the form left open on the saga as it is now, if it may
        still be asked."""
        held = self._forms.get(form_id)
        newer = None if held is None or held.once else _made(look, held.make)
        if held is None or newer is None:
            self._forms.pop(form_id, None)
            return down
        self._forms[form_id] = replace(held, request=newer)
        return replace(down, again=True)

    def _save(
        self, look: Look, asking: SaveRow | SaveLabSeasons, *, again: bool
    ) -> Answering | ToSend:
        saving = _saving(look, asking)
        if saving.refused is not None:
            return _down(saving.refused)
        if saving.command is None:
            return Unchanged()

        def then(result: Result, look: Look) -> Answering | ToSend:
            match result:
                case Applied():
                    return Made()
                case Refused(reason="stale") if again:
                    # Only that value is compared, so it is read once more.
                    return self._save(look, asking, again=False)
                case Refused():
                    return _down(result)
                case NeedsConfirmation():
                    return TurnedDown(reason="invalid", words=result.words)

        return _sending(saving.command, then)


def _request(form: ActForm, look: Look) -> _Request | None:
    return cast("_Request | None", form.request(look.saga, look.viewer, look.catalog))


def _adding(asking: AddRow, look: Look) -> _Request | None:
    return cast(
        "_Request | None",
        xp_table_add(
            look.saga,
            look.viewer,
            asking.character_id,
            asking.stage_id,
            look.catalog,
            asking.typed,
            age=asking.age,
        ),
    )


def _made(look: Look, make: Callable[[Look], _Request | None]) -> _Request | None:
    with look.saga.snapshot():
        return make(look)


def _saving(
    look: Look, asking: SaveRow | SaveLabSeasons
) -> XpTableSave | LabSeasonsSave:
    if isinstance(asking, SaveLabSeasons):
        return lab_seasons_command(
            look.saga,
            look.viewer,
            asking.character_id,
            asking.stage_id,
            look.catalog,
            age=asking.age,
            seasons=asking.seasons,
        )
    return xp_row_command(
        look.saga,
        look.viewer,
        asking.character_id,
        asking.stage_id,
        look.catalog,
        key=asking.key,
        xp=asking.xp,
        specialty=asking.specialty,
        added=asking.added,
        age=asking.age,
    )


def _sending(
    command: Command, then: Callable[[Result, Look], Answering | ToSend]
) -> Answering | ToSend:
    """`command` for the writer, unless no seat may send its kind. A seat's
    pages offer none of those."""
    kind = type(command)
    if kind in HOST_ONLY_COMMANDS or kind in PENDING_REMOTE_WIRE:
        return TurnedDown(reason="not permitted", words=_HOST_ONLY)
    return ToSend(command, then)


def _down(refused: Refused) -> TurnedDown:
    # A seat told this is live, so what ended was another of its computers'.
    if refused.reason == "revoked":
        return _CLOSED
    stale = refused.reason == "stale"
    return TurnedDown(
        reason=refused.reason, words=OUT_OF_DATE if stale else refused.words
    )
