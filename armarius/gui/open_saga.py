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
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QWidget

from ..catalog import Catalog
from ..commands import ChangeEvent
from ..commands.writer import SingleWriter
from ..port import (
    PageView,
    SheetView,
    WorksheetView,
    character_sheet,
    character_worksheet,
    made_to_change,
    saga_content_view,
    saga_view,
)
from ..rules.dice import SystemDice
from ..seats import DESKTOP
from ..settings import saved_saga_settings
from ..store import SagaReader

if TYPE_CHECKING:
    from .hosting_session import HostSession
    from .saga_page import SagaPage
    from .window import MainWindow

#: The Saga Content page's key (`MainWindow.open_page`).
SAGA_CONTENT: Final = "saga-content"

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


def _worksheet(window: MainWindow) -> WorksheetView | None:
    if window.saga is None or window.character_id is None or not window.making:
        return None
    chosen = window.changes.chosen_years_for(window.character_id)
    made = character_worksheet(
        window.saga.reader,
        window.viewer,
        window.character_id,
        window.loaded_catalog(),
        chosen_years=chosen,
    )
    window.making = made is not None
    return made


def _sheet(window: MainWindow) -> SheetView | None:
    if window.saga is None or window.character_id is None:
        return None
    sheet = character_sheet(
        window.saga.reader, window.viewer, window.character_id, window.loaded_catalog()
    )
    if sheet is None:
        window.character_id = None
    return sheet


def build_saga_page(window: MainWindow, before: QWidget | None) -> QWidget:
    """Build the active page of `window`'s open local saga, loading page
    classes only when their route is entered."""
    assert window.saga is not None
    reader = window.saga.reader
    with reader.snapshot():
        made = _worksheet(window)
        sheet = _sheet(window) if made is None else None
        mode = sheet.play_state if sheet else None
        window.set_drafting(made is not None or mode == "In Creation")
        if window.slot is not None:
            # start-up: load shell slot pages only when a slot route opens.
            from .slots import SHELL_PAGES

            if (added := SHELL_PAGES.get(window.slot)) is not None:
                view, page = added.build(window.saga, window.viewer, window.palette_)
                _head(window, view, added.title)
                return page
        p, changes, catalog = window.palette_, window.changes, window.loaded_catalog()
        portrait = window.saga.portrait
        if window.slot == SAGA_CONTENT:
            # start-up: load SagaContentPage only when opening Saga Content.
            from .content_page import SagaContentPage
            from .pack_files import pack_acts

            content = saga_content_view(reader, window.viewer, catalog)
            _head(window, content, "Saga Content")
            packs = pack_acts(window)
            return SagaContentPage(content, p, changes.ask_act, packs, before)
        window.slot = None
        if made is None and sheet is None:
            # start-up: load SagaPage only when opening a saga.
            from .print_record import print_troupe
            from .saga_page import SagaPage
            from .saga_settings import (
                clear_saved_settings,
                load_saved_settings,
                save_current_settings,
            )

            preset = saved_saga_settings() if window.viewer == DESKTOP else None
            front = saga_view(reader, window.viewer, catalog, saved_settings=preset)
            _head(window, front)
            acts = window.open_character, changes.ask_new, portrait
            to_content = partial(window.open_page, SAGA_CONTENT)
            page = SagaPage(
                front,
                p,
                *acts,
                to_content,
                before,
                ask_setting=changes.ask_act,
                save_settings=partial(save_current_settings, window),
                load_settings=partial(load_saved_settings, window),
                clear_settings=partial(clear_saved_settings, window),
                print_troupe=partial(print_troupe, window),
            )
            if window.viewer == DESKTOP:
                chapter = partial(_management, window, page, before)
                page.codex.add("Saga Management", "manage", chapter)
            return page
        tables = changes.evaluate_tables(made, reader, catalog, before)
    if made is not None:
        _head(window, made, made.name, "Creation Worksheet")
        return changes.worksheet_page(made, tables, before)
    assert sheet is not None
    # start-up: load CharacterSheet and print exports only when opening a sheet.
    from .character_sheet import CharacterSheet
    from .print_record import exports

    _head(window, sheet, sheet.name)
    asks = changes.switch_mode, changes.ask_act, changes.change_portrait
    writes = exports(window)
    return CharacterSheet(
        sheet, p, *asks, window.open_worksheet, portrait, writes, before
    )


def _management(window: MainWindow, page: SagaPage, before: QWidget | None) -> QWidget:
    # start-up: load the Remote seat host only when Saga Management is opened.
    from .hosting_session import host_session
    from .players_section import management_page

    return management_page(host_session(window), page, before)


def open_new(window: MainWindow, saga: OpenSaga, character_id: str) -> None:
    """Turn to the sheet of someone just made, or to their worksheet if that
    is where they are to be changed first."""
    changing = window.reading(lambda: made_to_change(saga.reader, character_id))
    if changing is None:
        return
    (window.open_worksheet if changing else window.open_character)(character_id)
