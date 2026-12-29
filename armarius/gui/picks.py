"""What is chosen on a sheet: one entry at a time, whichever list it is in,
shown in the Inspector and marked where it is listed.

Pattern: Mediator. The lists know nothing of each other or of the Inspector;
each says what was chosen in it and marks what it is told to.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from typing import NamedTuple, Protocol

from PySide6.QtWidgets import QWidget

from ..port import Entry, Summary
from .widgets import Codex, Symbol
from .widgets.inspector import PLAIN, Manner


class Pick(NamedTuple):
    """An entry by its section's key and its own."""

    section: str
    key: str


#: Marks the entry with that key in one list, or none of them if it has none.
type Mark = Callable[[str], None]


class Markable(Protocol):
    def set_chosen(self, chosen: bool) -> None: ...


def mark_among(listed: Mapping[str, Markable]) -> Mark:
    """The `Mark` of a list of cards or rows, by their entries' keys."""

    def mark(key: str) -> None:
        for name, each in listed.items():
            each.set_chosen(name == key)

    return mark


@dataclass(frozen=True, slots=True, kw_only=True)
class Shown:
    """How the Inspector shows a section's entries."""

    manner: Manner = PLAIN
    symbol: Callable[[Entry], Symbol] = lambda _entry: None
    #: What goes beside its name, such as a switch.
    action: Callable[[Entry], QWidget | None] = lambda _entry: None
    #: What goes under its words, such as sample medallions or saved lines.
    extra: Callable[[Entry], QWidget | None] = lambda _entry: None
    #: Whether it shows them at all, for entries written out on the page.
    shows: bool = True


class Picks:
    def __init__(
        self, codex: Codex, entries: Mapping[Pick, Entry], shown: Mapping[str, Shown]
    ) -> None:
        self.codex = codex
        self.entries, self.shown = entries, shown
        #: What is chosen; None while the Inspector shows anything else.
        self.chosen: Pick | None = None
        self._marks: dict[str, list[Mark]] = {}
        self._showing = False
        codex.inspector.shown.connect(self._else_shown)

    def add(self, entries: Mapping[Pick, Entry]) -> None:
        """More entries to choose among, of a chapter built once on show."""
        self.entries = {**self.entries, **entries}

    def listed(self, section: str, mark: Mark) -> None:
        """Have `mark` mark the entries of `section` listed there, now and as
        the choice changes. A section may be listed in parts."""
        self._marks.setdefault(section, []).append(mark)
        if self.chosen is not None and self.chosen.section == section:
            mark(self.chosen.key)

    def clear_listed(self, section: str) -> None:
        """Drop all mark callbacks registered for `section` before rebuilding it."""
        self._marks.pop(section, None)
        if self.chosen is not None and self.chosen.section == section:
            self.chosen = None

    def chooser(self, section: str) -> Callable[[str], None]:
        """What a list of `section` calls with the key chosen in it."""
        return partial(self.choose, section)

    def choose(self, section: str, key: str, *, quietly: bool = False) -> None:
        """Show an entry, unless it is shown already; `quietly` for one chosen
        before the page was drawn again."""
        pick, before = Pick(section, key), self.chosen
        if pick == before or pick not in self.entries:
            return
        shown = self.shown.get(section, Shown())
        if shown.shows:
            self._inspect(self.entries[pick], shown, quietly)
        self.chosen = pick
        if before is not None and before.section != section:
            self._mark(before.section, "")
        self._mark(section, key)

    def _inspect(self, entry: Entry, shown: Shown, quietly: bool) -> None:
        codex = self.codex
        inspect = codex.inspector.show_summary if quietly else codex.inspect_summary
        self._showing = True
        try:
            inspect(
                entry.details or Summary(title=entry.cells[0], note=entry.note),
                breakdown=entry.breakdown,
                citation=entry.citation,
                symbol=shown.symbol(entry),
                action=shown.action(entry),
                extra=shown.extra(entry),
                manner=shown.manner,
            )
        finally:
            self._showing = False

    def clear(self) -> None:
        """Choose nothing, and show the page's idle summary."""
        self.codex.show_idle()
        self.forget()

    def forget(self) -> None:
        """Nothing is chosen any more, nor marked so."""
        before, self.chosen = self.chosen, None
        if before is not None:
            self._mark(before.section, "")

    def _else_shown(self) -> None:
        if not self._showing:
            self.forget()

    def _mark(self, section: str, key: str) -> None:
        for mark in self._marks.get(section, []):
            mark(key)
