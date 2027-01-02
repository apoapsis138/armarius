"""Where the window's pages come from and its changes go: the saga this computer
has open, or a host that has one open (`seat_source.py`).

Pattern: Remote Proxy. Both answer to `Source`, so a page is drawn and a form is
asked the same way whichever it is.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import partial
from typing import TYPE_CHECKING, Final, Protocol, cast

from .. import port
from ..catalog import Catalog
from ..commands import Applied, Command, NeedsConfirmation, Refused, UndoAdvance
from ..port import OUT_OF_DATE, ActForm, FormRequest, Picked, Told, XpRows
from ..port.diary import DiaryAsk, DiaryPage, diary_page
from ..port.pages import Page, PageAsk, read_page
from ..port.table_asks import AddRow, ReadRows, SaveLabSeasons, SaveRow
from ..seats import DESKTOP, Viewer
from ..settings import saved_saga_settings
from ..store import SagaReads, StoreError
from .eval_seam import FormEvaluator
from .step_edits import SaveOutcome
from .waiting import Deliver, settled, waited

if TYPE_CHECKING:
    from ..remote.page_asks import SubmitForm
    from .open_saga import OpenSaga
    from .window import MainWindow

#: How long typing rests before a host is asked about it (ms).
TYPING_RESTS: Final = 250

#: What a form's answers become: a change, or the form that asks what is next.
type Making = Command | UndoAdvance | ActForm | SubmitForm


def _nothing() -> None:
    return None


@dataclass(frozen=True, slots=True, kw_only=True)
class Opening[Built = Making]:
    """A form to ask."""

    request: FormRequest[Built]
    #: The form as the saga is now, for after a refusal; None if it is over.
    again: Callable[[], FormRequest[Built] | None]
    #: What answers it as it is filled in, if the form can't itself.
    evaluator: FormEvaluator | None = None
    #: It was left with nothing agreed to.
    close: Callable[[], None] = _nothing


#: What came of a change; None if there was nothing to ask.
type Sent = Applied | NeedsConfirmation | Refused | Opening | Told | None


class Source(Protocol):
    """Each `deliver` is told once, on Qt's thread."""

    @property
    def viewer(self) -> Viewer: ...

    def page(self, ask: PageAsk, deliver: Deliver[Page | None]) -> None: ...

    def send(self, made: Making, deliver: Deliver[Sent]) -> None: ...

    def rows(self, asked: ReadRows, deliver: Deliver[XpRows | None]) -> None: ...

    def add(
        self, asked: AddRow, deliver: Deliver[Opening[Picked | Refused] | Told | None]
    ) -> None: ...

    def save(
        self, typed: SaveRow | SaveLabSeasons, deliver: Deliver[SaveOutcome]
    ) -> None: ...

    def diary(self, ask: DiaryAsk, deliver: Deliver[DiaryPage | None]) -> None: ...

    def picture(self, name: str) -> bytes | None: ...


def page_if_readable(
    source: Source, ask: PageAsk, unread: Callable[[], None]
) -> Page | None:
    """The page asked for, for somewhere that can't show an error: once the saga
    can't be read, `unread` is called instead."""
    try:
        return waited(partial(source.page, ask))
    except StoreError:
        unread()
        return None


@dataclass(frozen=True, slots=True)
class DeskSource:
    """The saga open here. Raises StoreError if it can no longer be read."""

    window: MainWindow
    saga: OpenSaga

    @property
    def viewer(self) -> Viewer:
        return self.window.viewer

    def _read[Found](
        self, read: Callable[[SagaReads, Viewer, Catalog], Found]
    ) -> Found | None:
        """What `read` finds; None once the saga is closed."""
        window, saga = self.window, self.saga.reader
        if window.saga is not self.saga:
            return None
        with saga.snapshot():
            return read(saga, window.viewer, window.loaded_catalog())

    def page(self, ask: PageAsk, deliver: Deliver[Page | None]) -> None:
        kept = saved_saga_settings if self.viewer == DESKTOP else None
        deliver(self._read(partial(read_page, ask=ask, saved_settings=kept)))

    def send(self, made: Making, deliver: Deliver[Sent]) -> None:
        if not isinstance(made, Command | UndoAdvance):
            deliver(self._open(cast("ActForm", made)))
            return
        result = settled(self.saga.writer.submit(made))
        if isinstance(result, Refused) and result.reason == "stale":
            result = replace(result, words=OUT_OF_DATE)
        deliver(result)

    def _open(self, form: ActForm) -> Sent:
        def ready(
            saga: SagaReads, viewer: Viewer, catalog: Catalog
        ) -> port.ActRequest | Refused | None:
            found = port.prepare_next(form, saga, viewer, catalog)
            if isinstance(found, Refused):
                return found
            return found.request or form.request(saga, viewer, catalog)

        found = self._read(ready)
        if found is None or isinstance(found, Refused):
            return found
        # What a form builds is only ever read, so each kind is one of these.
        request = cast("FormRequest[Making]", found)
        again = partial(self._read, form.request)
        return Opening(
            request=request,
            again=cast("Callable[[], FormRequest[Making] | None]", again),
        )

    def rows(self, asked: ReadRows, deliver: Deliver[XpRows | None]) -> None:
        # Typing goes on if it can't be read: what is saved next says why.
        try:
            found = self._read(asked.read)
        except StoreError:
            found = None
        deliver(found)

    def add(
        self, asked: AddRow, deliver: Deliver[Opening[Picked | Refused] | Told | None]
    ) -> None:
        again = partial(self._read, asked.read)
        if (request := again()) is None:
            deliver(None)
            return
        opening = Opening(request=request, again=again)
        deliver(cast("Opening[Picked | Refused]", opening))

    def save(
        self, typed: SaveRow | SaveLabSeasons, deliver: Deliver[SaveOutcome]
    ) -> None:
        outcome = self._save(typed)
        # Only that value is compared, so it is read once more.
        deliver(outcome or self._save(typed) or SaveOutcome("refused", OUT_OF_DATE))

    def _save(self, typed: SaveRow | SaveLabSeasons) -> SaveOutcome | None:
        """What came of saving it; None if the saga changed meanwhile."""
        saving = self._read(typed.read)
        if saving is None:
            return SaveOutcome("refused")
        if saving.refused is not None:
            return SaveOutcome("refused", saving.refused.words)
        if saving.command is None:
            return SaveOutcome("unchanged")
        result = self.saga.writer.submit(saving.command).result()
        if isinstance(result, Applied):
            return SaveOutcome("saved")
        if isinstance(result, Refused) and result.reason == "stale":
            return None
        return SaveOutcome("refused", result.words)

    def diary(self, ask: DiaryAsk, deliver: Deliver[DiaryPage | None]) -> None:
        def read(saga: SagaReads, viewer: Viewer, _: Catalog) -> DiaryPage:
            return diary_page(saga, viewer, ask)

        deliver(self._read(read))

    def picture(self, name: str) -> bytes | None:
        return self.saga.portrait(name)
