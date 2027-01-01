"""What the last move of the date worked out, in the Inspector of the page it
was made from until that shows anything else."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtWidgets import QWidget

from ..port import Act, Summary
from .acts import act_button
from .widgets import codex_of
from .widgets.inspector import Manner

_MANNER = Manner(listed="plain")


class MoveTold:
    def __init__(self, ask: Callable[[Act], object]) -> None:
        self._ask = ask
        self._said: Summary | None = None
        self._fresh = False

    def tell(self, said: Summary) -> None:
        """Have the page say `said` once it is drawn again."""
        self._said, self._fresh = said, True

    def forget(self) -> None:
        self._said = None

    def show_on(self, page: QWidget, undo: Act | None, *, turned: bool) -> None:
        """Say it on `page`, just drawn, with the button that does `undo`. It
        is over once the move is undone, or another page is `turned` to."""
        said, codex = self._said, codex_of(page)
        if said is None or undo is None or turned or codex is None:
            self.forget()
            return
        inspector = codex.inspector
        show = codex.inspect_summary if self._fresh else inspector.show_summary
        button = act_button(undo.label, codex.p, partial(self._ask, undo), "Inspector")
        show(said, action=button, manner=_MANNER)
        self._fresh = False
        inspector.shown.connect(self.forget)
