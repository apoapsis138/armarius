"""The saga the desktop has open: its single writer, a reader for the
pages, and `changed`, the one signal by which the desktop hears of a change.

Pattern: Observer. The single writer calls its listeners on its own thread,
where no widget may be touched; `changed` is emitted on Qt's thread, once for
each committed change, whoever asked for it. A page reads the saga again when
it hears it, and nothing polls the file.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from contextlib import suppress
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QWidget

from ..catalog import Catalog
from ..commands import ChangeEvent
from ..commands.writer import SingleWriter
from ..port import PageView, SagaView, SheetView, WorksheetView
from ..port.saga_content import SagaContentView
from ..port.seasons_page import SeasonsView
from ..rules.dice import SystemDice
from ..seats import DESKTOP
from ..store import SagaReader, StoreError
from .season_turn import SeasonWatch
from .waiting import Deliver, later, waited, when_free

if TYPE_CHECKING:
    from ..port.diary import DiaryAsk, DiaryPage
    from ..port.pages import Page
    from .character_sheet import ReadDiary
    from .hosting_session import HostSession
    from .saga_page import SagaPage
    from .source import Source
    from .window import MainWindow

#: The Saga Content page's key (`MainWindow.open_page`).
SAGA_CONTENT: Final = "saga-content"
#: The Seasons page's.
SEASONS: Final = "seasons"

log = logging.getLogger(__name__)


class OpenSaga(QObject):
    #: A change was committed; carries the writer's ChangeEvent. Never emitted
    #: after `close`.
    changed = Signal(ChangeEvent)
    #: The same, emitted on the writer's thread; queued to Qt's.
    _committed = Signal(ChangeEvent)

    def __init__(
        self,
        path: Path,
        parent: QObject | None = None,
        *,
        catalog: Catalog | None = None,
    ) -> None:
        """Open the saga at `path`, which stays open until `close`, with the
        books' entries `catalog` has, as `SingleWriter` does. Raises
        as `SagaStore.open` does if it can't be opened."""
        super().__init__(parent)
        path = path.resolve()  # the writer and the reader open the same file
        self.writer = SingleWriter(path, dice=SystemDice(), catalog=catalog)
        try:
            # After the writer, which brings an older saga up to date.
            self.reader = SagaReader.open(path)
            try:
                self.seasons = SeasonWatch(self.reader.info(), self)
            except BaseException:
                self.reader.close()
                raise
        except BaseException:
            self.writer.close()
            raise
        #: Hosting it for players, once Saga Management is opened.
        self.hosting: HostSession | None = None
        self._closed = False
        self._on_close: list[Callable[[], None]] = []
        self._committed.connect(self._pass_on, Qt.ConnectionType.QueuedConnection)
        self._emit_committed = self._committed.emit
        self.writer.on_change(self._emit_committed)

    def portrait(self, name: str) -> bytes | None:
        return self.reader.picture(name, "portraits")

    def on_close(self, callback: Callable[[], None]) -> None:
        """Register a cleanup callback (such as `RemoteHost.stop`) to run when
        this saga closes."""
        self._on_close.append(callback)

    def _pass_on(self, event: ChangeEvent) -> None:
        if not self._closed:
            self.changed.emit(event)
        if event.saga:
            when_free(self._see_season)

    def _see_season(self) -> None:
        # The pages hear first, and may close a saga they can no longer read.
        if not self._closed:
            with suppress(StoreError):  # the next page drawn says why
                self.seasons.see(self.reader.info())

    def close(self) -> None:
        """Stop attached listeners, finish queued changes, then let the file go."""
        self._closed = True
        for callback in tuple(self._on_close):
            try:
                callback()
            except Exception:  # closing must still release the saga
                log.exception("A close callback failed.")
        self._on_close.clear()
        self.writer.off_change(self._emit_committed)
        self.writer.close()
        self.reader.close()


def _head(window: MainWindow, view: PageView, *under: str) -> None:
    window.set_head(view.saga_name, (view.season, view.year), *under)
    window.headpiece.medallions = view.medallions


def _shell_page(window: MainWindow) -> QWidget | None:
    """The page a feature added, if the window is turned to one."""
    if window.slot is None or window.saga is None:
        return None
    # start-up: load shell slot pages only when a slot route opens.
    from .slots import SHELL_PAGES

    if (added := SHELL_PAGES.get(window.slot)) is None:
        return None
    window.set_drafting(False)
    with window.saga.reader.snapshot():
        view, page = added.build(window.saga, window.viewer, window.palette_)
    _head(window, view, added.title)
    return page


def build_saga_page(window: MainWindow, before: QWidget | None) -> QWidget | None:
    """Build the page `window` is turned to in the saga on show, loading page
    classes only when their route is entered. None if its host gave none."""
    if (added := _shell_page(window)) is not None:
        return added
    changes = window.changes
    source = changes.source
    assert source is not None
    page = waited(partial(source.page, changes.page_ask(before)))
    if page is None:
        return None
    changes.turned_to(page, before)
    drawn = _drawn(window, source, page, before)
    changes.move_told.show_on(drawn, page.view.panel, turned=before is None)
    return drawn


def _drawn(
    window: MainWindow, source: Source, page: Page, before: QWidget | None
) -> QWidget:
    changes, view = window.changes, page.view
    match view:
        case WorksheetView() as made:
            _head(window, made, made.name, "Creation Worksheet")
            return changes.worksheet_page(made, page.tables, before)
        case SheetView() as sheet:
            return _sheet(window, source, sheet, before)
        case SagaContentView() as content:
            # start-up: load SagaContentPage only when opening Saga Content.
            from .content_page import SagaContentPage
            from .pack_files import pack_acts

            _head(window, content, "Saga Content")
            p, packs = window.palette_, pack_acts(window)
            return SagaContentPage(content, p, changes.ask_act, packs, before)
        case SeasonsView() as played:
            # start-up: load SeasonsPage only when opening the Seasons page.
            from .seasons_page import SeasonsPage

            _head(window, played, "Seasons")
            p, turn = window.palette_, changes.seasons.turned_to
            opened = window.open_character
            return SeasonsPage(played, p, changes.ask_act, turn, opened, before)
        case SagaView():
            pass
    return _front(window, source, view, before)


def _sheet(
    window: MainWindow, source: Source, sheet: SheetView, before: QWidget | None
) -> QWidget:
    # start-up: load CharacterSheet and print exports only when opening a sheet.
    from .character_sheet import CharacterSheet
    from .print_record import exports

    _head(window, sheet, sheet.name)
    changes = window.changes
    return CharacterSheet(
        sheet,
        window.palette_,
        changes.switch_mode,
        changes.ask_act,
        changes.change_portrait,
        window.open_worksheet,
        source.picture,
        exports(window) if window.saga is not None else {},
        before,
        open=window.open_character,
        read_diary=_reads_diary(window),
    )


def _reads_diary(window: MainWindow) -> ReadDiary:
    """Reads it from where the page on show in `window` is read."""

    def read(ask: DiaryAsk, deliver: Deliver[DiaryPage | None]) -> None:
        source = window.changes.source
        if source is None:
            deliver(None)
            return

        def give_up(error: StoreError) -> None:
            def fail() -> None:
                raise error

            if window.changes.source == source:
                window.reading(fail)

        try:
            source.diary(ask, deliver)
        except StoreError as error:
            deliver(None)
            # Not at once: the page that asks may still be being drawn.
            later(window, partial(give_up, error))

    return read


def _front(
    window: MainWindow, source: Source, front: SagaView, before: QWidget | None
) -> QWidget:
    # start-up: load SagaPage only when opening a saga.
    from .print_record import print_troupe
    from .saga_page import SagaPage
    from .saved_settings import (
        clear_saved_settings,
        load_saved_settings,
        save_current_settings,
    )

    _head(window, front)
    changes = window.changes
    page = SagaPage(
        front,
        window.palette_,
        window.open_character,
        changes.ask_new,
        source.picture,
        partial(window.open_page, SAGA_CONTENT),
        before,
        ask_setting=changes.ask_act,
        save_settings=partial(save_current_settings, window),
        load_settings=partial(load_saved_settings, window),
        clear_settings=partial(clear_saved_settings, window),
        print_troupe=partial(print_troupe, window) if window.saga else None,
    )
    page.turn_month = changes.turn_month
    page.open_seasons = changes.seasons.open
    # Asked of the window, as a host may give a seat any id, its own included.
    if window.saga is not None and source.viewer == DESKTOP:
        chapter = partial(_management, window, page, before)
        page.codex.add("Saga Management", "manage", chapter)
    return page


def _management(window: MainWindow, page: SagaPage, before: QWidget | None) -> QWidget:
    # start-up: load the Remote seat host only when Saga Management is opened.
    from .hosting_session import host_session
    from .players_section import management_page

    return management_page(host_session(window), page, before)
