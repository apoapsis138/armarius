"""What the last move of the date worked out, in the Inspector of the page it
was made from until that shows anything else."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtWidgets import QWidget

from ..port import Act, DatePanel, Summary
from .acts import act_button
from .widgets import codex_of
from .widgets.inspector import Manner

_MANNER = Manner(listed="plain")


class MoveTold:
    def __init__(self, ask: Callable[[Act], object]) -> None:
        self._ask = ask
        self._said: Summary | None = None
        self._fresh = False
        #: The change the move was.
        self._at = 0

    def tell(self, said: Summary, moved_at: int | None) -> None:
        """Have the page say `said`, of the move that change was, once it is
        drawn again."""
        self._said, self._fresh, self._at = said, True, moved_at or 0

    def forget(self) -> None:
        self._said = None

    def show_on(self, page: QWidget, panel: DatePanel, *, turned: bool) -> None:
        """Say it on `page`, just drawn, with the button that undoes the move. It
        is over once that isn't the last move, or another page is `turned` to."""
        said, undo, codex = self._said, panel.undo, codex_of(page)
        last = panel.moved_at or 0
        if self._fresh and last < self._at and not turned:
            # A host's page may still be from before the move.
            return
        if said is None or undo is None or last != self._at or turned or codex is None:
            self.forget()
            return
        inspector = codex.inspector
        show = codex.inspect_summary if self._fresh else inspector.show_summary
        button = act_button(undo.label, codex.p, partial(self._ask, undo), "Inspector")
        show(said, action=button, manner=_MANNER)
        self._fresh = False
        inspector.shown.connect(self.forget)
