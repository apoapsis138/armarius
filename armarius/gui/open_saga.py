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
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal

from ..catalog import Catalog
from ..commands import ChangeEvent
from ..commands.writer import SingleWriter
from ..rules.dice import SystemDice
from ..store import SagaReader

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
