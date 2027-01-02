"""Waiting for an answer without leaving the call that asked for it: at once
from the saga this computer has open, a moment later from a host.

Nothing clicked or typed is taken while something waits, and what would replace
the page or close the saga is kept until nothing does.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, wait
from functools import partial
from typing import Final

from PySide6.QtCore import QEventLoop, QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

#: Told the one answer to something asked.
type Deliver[Out] = Callable[[Out], None]

#: How long the window may stand still for a change (s).
AT_ONCE: Final = 0.1
#: How long before the pointer says that something is waited for (ms).
_SLOW: Final = 500
_BUSY: Final = Qt.CursorShape.WaitCursor
#: How often the window checks whether a slow change is made (ms).
_LOOKS: Final = 20

_waits: list[QEventLoop] = []
_kept: list[Callable[[], object]] = []


def waited[Out](start: Callable[[Deliver[Out]], None]) -> Out:
    """What `start` delivers, waited for if it isn't delivered at once. `start`
    must deliver in the end, whatever happens."""
    got: list[Out] = []
    loop: QEventLoop | None = None

    def wake() -> None:
        if loop is not None:
            loop.quit()

    start(partial(_take, got, wake))
    if not got:
        loop = QEventLoop()
        _waits.append(loop)
        busy = QTimer(singleShot=True, interval=_SLOW)
        busy.timeout.connect(partial(QApplication.setOverrideCursor, _BUSY))
        busy.start()
        try:
            while not got:
                loop.exec(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
        finally:
            if not busy.isActive():
                QApplication.restoreOverrideCursor()
            busy.stop()
            _waits.remove(loop)
            _let_go_soon()
    return got[0]


def settled[Out](future: Future[Out]) -> Out:
    """What `future` comes to. Nothing is drawn while a quick one is waited for,
    and the window goes on being drawn while a slow one is."""
    wait((future,), timeout=AT_ONCE)
    if not future.done():
        looks = QTimer(interval=_LOOKS)

        def start(deliver: Deliver[None]) -> None:
            looks.timeout.connect(lambda: deliver(None) if future.done() else None)
            looks.start()

        waited(start)
        looks.stop()
    return future.result()


def _take[Out](got: list[Out], wake: Callable[[], None], out: Out) -> None:
    got.append(out)
    wake()


def when_free(do: Callable[[], object], owner: QObject | None = None) -> None:
    """Do `do` now, or as soon as nothing waits, unless `owner` is gone by
    then."""

    def unless_gone() -> None:
        if owner is None or isValid(owner):
            do()

    if _waits or _kept:
        _kept.append(unless_gone)
        _let_go_soon()
    else:
        unless_gone()


def later(owner: QObject, do: Callable[[], object]) -> None:
    """Do `do` once what is being done now is over and nothing waits, unless
    `owner` is gone by then."""
    # It may go while this is kept, which is after the timer looked.
    QTimer.singleShot(0, owner, lambda: when_free(do, owner))


def _let_go_soon() -> None:
    if _kept and not _waits:
        # Not at once, as whoever waited has yet to use what it was given.
        QTimer.singleShot(0, _let_go)


def _let_go() -> None:
    while _kept and not _waits:
        _kept.pop(0)()
