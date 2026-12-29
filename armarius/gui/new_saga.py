"""New Saga on the Saga list: ask for one, have its file made, and open it."""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

from .. import paths
from ..port import new_saga_form
from ..saga_list import make_saga
from ..settings import saved_saga_settings
from .form_window import FormWindow

if TYPE_CHECKING:
    from .window import MainWindow


def start_saga(window: MainWindow) -> None:
    """Ask what a new saga is, and open it on its page once it is made."""
    form = new_saga_form(saved_saga_settings())
    make = partial(make_saga, paths.sagas_dir())
    box = FormWindow(form, lambda: form, make, window.palette_, window, window.ask)
    window.ask(box)
    if box.outcome is not None:
        window.open_saga(box.outcome)
