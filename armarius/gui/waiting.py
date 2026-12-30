"""Waiting for an answer without leaving the call that asked for it: at once
from the saga this computer has open, a moment later from a host.

Nothing clicked or typed is taken while something waits, and what would replace
the page or close the saga is kept until nothing does.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QEventLoop, QObject, QTimer
from shiboken6 import isValid

#: Told the one answer to something asked.
type Deliver[Out] = Callable[[Out], None]

_waits: list[QEventLoop] = []
_kept: list[Callable[[], None]] = []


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
        try:
            while not got:
                loop.exec(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
        finally:
            _waits.remove(loop)
            _let_go_soon()
    return got[0]


def _take[Out](got: list[Out], wake: Callable[[], None], out: Out) -> None:
    got.append(out)
    wake()


def when_free(do: Callable[[], None]) -> None:
    """Do `do` now, or as soon as nothing waits."""
    if _waits or _kept:
        _kept.append(do)
        _let_go_soon()
    else:
        do()


def later(owner: QObject, do: Callable[[], None]) -> None:
    """Do `do` once what is being done now is over and nothing waits, unless
    `owner` is gone by then."""

    def unless_gone() -> None:
        # It may go while this is kept, which is after the timer looked.
        if isValid(owner):
            do()

    QTimer.singleShot(0, owner, lambda: when_free(unless_gone))


def _let_go_soon() -> None:
    if _kept and not _waits:
        # Not at once, as whoever waited has yet to use what it was given.
        QTimer.singleShot(0, _let_go)


def _let_go() -> None:
    while _kept and not _waits:
        _kept.pop(0)()
