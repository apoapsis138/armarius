"""The pages and open forms the host keeps for one signed-in connection.

The host builds each page and each question from the saga as that seat may read
it, keeps the forms themselves, and turns a seat's answers into a Command. A
form answers from what the seat could read as it was opened, for as long as the
seat would still be given it; the writer judges the Command by the seat's role
as it is then.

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
    Advance,
    AdvanceSeason,
    Applied,
    Command,
    NeedsConfirmation,
    Refused,
    Result,
    RunDowntime,
    UndoAdvance,
    store_error_refusal,
)
from ..commands.permissions import HOST_ONLY_COMMANDS, PENDING_REMOTE_WIRE
from ..commands.rolling import LatestRoll, RollCommand
from ..commands.writer import Request
from ..port import (
    OUT_OF_DATE,
    ActForm,
    FormRequest,
    Picked,
    Ticked,
    Told,
    prepare_next,
)
from ..port.diary import DiaryAsk, diary_page
from ..port.forms import actor_for
from ..port.identity import SetScoreForm
from ..port.pages import PageAsk, read_page
from ..port.recovered_roll import RecoveredRoll
from ..port.table_asks import AddRow, ReadRows, SaveLabSeasons, SaveRow
from ..records import Character
from ..seats import Viewer, readable
from ..store import SagaReads, StoreError
from .page_asks import (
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

    command: Request
    then: Callable[[Result, Look], Answering | ToSend]


@dataclass(frozen=True, slots=True)
class _Open:
    make: Callable[[Look], _Request | None]
    request: _Request
    #: Whether a refusal closes it, as it names the version its page showed.
    once: bool = False
    #: Whether it opened on what is to be settled first, so is asked afresh.
    settles: bool = False
    #: Whether its seat has changed something since, as by a button on it, and is
    #: to be asked afresh once.
    behind: bool = False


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
            case DiaryAsk():
                return diary_page(look.saga, look.viewer, asking)
            case OpenForm():
                form = self._handles.get(asking.handle)
                return _CLOSED if form is None else self._prepare(look, form)
            case SetScoreForm():
                return self._open(look, partial(_request, asking), once=True)
            case AddRow():
                return self._open(look, partial(_adding, asking))
            case ReadRows():
                rows = asking.read(look.saga, look.viewer, look.catalog)
                return Nothing() if rows is None else rows
            case SaveRow() | SaveLabSeasons():
                return self._save(look, asking, again=True)
            case CloseForm():
                self._forms.pop(asking.form_id, None)
                return Nothing()
            case LostRoll():
                return self._look_for(look, asking, _rolled_for(look, asking))
            case AskForm() | TickEntry() | SubmitForm():
                pass
        return self._about_form(look, asking, request_id)

    def _about_form(
        self, look: Look, asking: AskForm | TickEntry | SubmitForm, request_id: str
    ) -> Answering | ToSend:
        held = self._forms.get(asking.form_id)
        afresh = held and _made(look, held.make)
        if held is None or afresh is None:
            self._forms.pop(asking.form_id, None)
            return _CLOSED
        self._forms.move_to_end(asking.form_id)
        match asking:
            case AskForm():
                if held.settles or held.behind:
                    held = replace(held, request=afresh, behind=False)
                    self._forms[asking.form_id] = held
                return held.request.asked(asking.given)
            case TickEntry():
                return self._tick(look, held, asking)
            case SubmitForm():
                pass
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
            caution=request.caution,
            left=self.keep(request.left) if request.left else "",
            takes_long=request.takes_long,
        )
        self._forms[opened.form_id] = _Open(
            make, request, once, settles=opened.asked.to_settle is not None
        )
        if len(self._forms) > MOST_FORMS:
            self._forms.popitem(last=False)
        return opened

    def _tick(self, look: Look, over: _Open, asking: TickEntry) -> Answering:
        request = over.request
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
        return self._open(look, lambda now: None if over.make(now) is None else ticking)

    def _submit(
        self, look: Look, held: _Open, asking: SubmitForm, request_id: str
    ) -> Answering | ToSend:
        try:
            made = held.request.command(asking.given)
        except StoreError as error:
            refused = store_error_refusal(error, look.viewer)
            return TurnedDown(reason="invalid", words=refused.words, again=True)
        except ValueError as error:
            return TurnedDown(reason="invalid", words=str(error), again=True)
        # Closed first, so that what comes next opens in its place and no
        # other's, and a change made is never asked for again.
        del self._forms[asking.form_id]
        if isinstance(made, Command | UndoAdvance):
            if isinstance(made, RollCommand | Advance | AdvanceSeason | RunDowntime):
                made = replace(made, request_id=request_id)
            return _sending(made, partial(self._sent, held, asking))
        if isinstance(made, Ticked | tuple):
            chosen: Ticked | Picked = cast("Ticked | Picked", made)
            return Chosen(value=chosen)
        answer = self._prepare(look, cast("ActForm", made))
        if not isinstance(answer, TurnedDown):
            return answer
        return self._remade(look, held, asking.form_id, answer)

    def _sent(
        self, held: _Open, asking: SubmitForm, result: Result, look: Look
    ) -> Answering:
        match result:
            case Applied():
                for form_id, each in self._forms.items():
                    self._forms[form_id] = replace(each, behind=True)
                told = held.request.done(asking.given, result)
                following = held.request.then(result)
                return Made(
                    created_id=result.created_id,
                    told=told,
                    then=self.keep(following) if following else "",
                )
            case NeedsConfirmation():
                down = TurnedDown(reason="invalid", words=result.words)
            case Refused():
                down = replace(_down(result), told=held.request.refused(result))
        return self._remade(look, held, asking.form_id, down)

    def _look_for(
        self, look: Look, asking: LostRoll, characters: tuple[str, ...]
    ) -> Answering | ToSend:
        """The roll that was lost, looked for on each of `characters` in turn."""
        if not characters:
            return Nothing()
        again = LatestRoll(
            actor=actor_for(look.viewer),
            character_id=characters[0],
            roll_request_id=asking.roll_request_id,
        )

        def then(result: Result, look: Look) -> Answering | ToSend:
            if isinstance(result, Applied):
                return self._found_again(characters[0], result, look)
            return self._look_for(look, asking, characters[1:])

        return _sending(again, then)

    def _found_again(self, character_id: str, result: Applied, look: Look) -> Answering:
        made = RecoveredRoll(
            character_id=character_id,
            rolls=tuple(zip(result.roll_ids, result.rolls, strict=True)),
        )
        opened = self._open(look, partial(_request, made))
        if not isinstance(opened, Nothing):
            return opened
        told = made.told(look.saga, look.viewer, look.catalog)
        return Nothing() if told is None else Made(told=told)

    def _remade(
        self, look: Look, held: _Open, form_id: str, down: TurnedDown
    ) -> TurnedDown:
        """`down`, with the form open again on the saga as it is now, if it may
        still be asked."""
        newer = None if held.once else _made(look, held.make)
        if newer is None:
            return down
        self._forms[form_id] = replace(held, request=newer)
        return replace(down, again=True)

    def _save(
        self, look: Look, asking: SaveRow | SaveLabSeasons, *, again: bool
    ) -> Answering | ToSend:
        saving = asking.read(look.saga, look.viewer, look.catalog)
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
                    pass
            return TurnedDown(reason="invalid", words=result.words)

        return _sending(saving.command, then)


def _rolled_for(look: Look, asking: LostRoll) -> tuple[str, ...]:
    """Whoever a lost roll may have been for, dead of it or not, the one the
    seat had on show first."""
    shown = (asking.character_id,) if asking.character_id else ()
    others = (
        each.id
        for each in readable(look.saga, Character, look.viewer)
        if look.viewer.runs(each)
    )
    return tuple(dict.fromkeys((*shown, *others)))


def _request(form: ActForm, look: Look) -> _Request | None:
    return cast("_Request | None", form.request(look.saga, look.viewer, look.catalog))


def _adding(asking: AddRow, look: Look) -> _Request | None:
    adding = asking.read(look.saga, look.viewer, look.catalog)
    return cast("_Request | None", adding)


def _made(look: Look, make: Callable[[Look], _Request | None]) -> _Request | None:
    with look.saga.snapshot():
        return make(look)


def _sending(
    command: Request, then: Callable[[Result, Look], Answering | ToSend]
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
