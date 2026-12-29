"""Delete on a card of the Saga list: ask, then move the saga to the system's
Recycle Bin."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QFile

from ..commands import Refused
from ..port import delete_saga_form
from ..saga_list import ListedSaga, delete_saga

if TYPE_CHECKING:
    from .window import MainWindow


def to_recycle_bin(path: Path) -> bool:
    """Whether the system took the file or folder at `path` into its Recycle
    Bin. One it won't take stays where it is."""
    return QFile(str(path)).moveToTrash()


def ask_delete_saga(window: MainWindow, saga: ListedSaga) -> None:
    """Ask whether to delete `saga`, and draw the list again as it then is."""
    # start-up: load the form's window only when the user clicks Delete.
    from .form_window import FormWindow

    def send(path: Path) -> Refused | None:
        return delete_saga(path, to_recycle_bin)

    form = delete_saga_form(saga.name, saga.path)
    window.ask(
        FormWindow(form, lambda: form, send, window.palette_, window, window.ask)
    )
    window.redraw(keep_place=True)
