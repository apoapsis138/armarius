"""The changes tried so far, and keeping them on the app's screens.

Pattern: Command. Each change is a small frozen dataclass that puts itself on
the things it is for and says what it does; `ChangeList` holds them in order.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import ClassVar, override

import shiboken6
from PySide6.QtWidgets import QAbstractButton, QLabel, QWidget

from armarius.gui.themes import Palette

from . import puts
from .address import Address, built, hold_built, let_built_go, screen_of
from .address import of as address_of
from .alike import Likeness, alike, likeness
from .describe import ROLES, SPACING_STEPS, colour_name, face_of, spaced_by, title_of
from .puts import Put

type AnyPut = Put[str] | Put[tuple[int, int]]


@dataclass(frozen=True, slots=True)
class Target:
    """What a change is for: the thing chosen and, unless it is for that one
    alone, all built alike on any screen."""

    chosen: Address
    title: str
    words: str
    like: Likeness
    only: bool = False

    def find(self, top: QWidget, p: Palette) -> list[QWidget]:
        if not self.only:
            return alike(top, self.like, p)
        found = self.chosen.find(top)
        return [] if found is None else [found]


@dataclass(frozen=True, slots=True)
class Change(ABC):
    target: Target
    #: What the thing chosen had, as the panel says it.
    was: str
    #: What it is a change of, by the panel's name for it.
    what: ClassVar[str]

    @property
    @abstractmethod
    def now(self) -> str:
        """What it is given, as the panel says it."""

    @abstractmethod
    def takes(self, widget: QWidget) -> bool:
        """Whether `widget`, one of its target's, can be changed so."""

    @abstractmethod
    def put_on(self, widget: QWidget, p: Palette) -> AnyPut:
        """Change `widget`, which takes it."""

    def describe(self) -> str:
        what = self.what.lower()
        return f"{self.target.title}, {what} {self.was} → {self.now}"


@dataclass(frozen=True, slots=True)
class TypeChange(Change):
    role: str
    what = "Type size"

    @property
    @override
    def now(self) -> str:
        return role_words(self.role)

    @override
    def takes(self, widget: QWidget) -> bool:
        return puts.takes_type(widget)

    @override
    def put_on(self, widget: QWidget, p: Palette) -> AnyPut:
        family, size = face_of(self.role, p), ROLES[self.role].size
        return puts.put_rules(widget, f'font-family: "{family}"; font-size: {size}pt;')


@dataclass(frozen=True, slots=True)
class GapChange(Change):
    gap: int
    what = "Spacing"

    @property
    @override
    def now(self) -> str:
        return gap_words(self.gap)

    @override
    def takes(self, widget: QWidget) -> bool:
        return puts.takes_gap(widget)

    @override
    def put_on(self, widget: QWidget, p: Palette) -> AnyPut:
        layout = spaced_by(widget)
        assert layout is not None
        return puts.put_gap(layout, self.gap)


@dataclass(frozen=True, slots=True)
class ColourChange(Change):
    key: str
    what = "Colour"

    @property
    @override
    def now(self) -> str:
        return colour_name(self.key)

    @override
    def takes(self, widget: QWidget) -> bool:
        return puts.takes_ink(widget)

    @override
    def put_on(self, widget: QWidget, p: Palette) -> AnyPut:
        return puts.put_rules(widget, f"color: {p[self.key]};")


@dataclass(frozen=True, slots=True)
class WordsChange(Change):
    """Other words for the thing chosen and those alike that read the same."""

    words: str
    what = "Text"

    @property
    @override
    def now(self) -> str:
        return f"“{self.words}”"

    @override
    def takes(self, widget: QWidget) -> bool:
        return puts.takes_words(widget) and (
            self.target.only or built(widget).words == self.target.words
        )

    @override
    def put_on(self, widget: QWidget, p: Palette) -> AnyPut:
        assert isinstance(widget, QLabel | QAbstractButton)
        return puts.put_words(widget, self.words)


def role_words(role: str) -> str:
    return f"{role} · {ROLES[role].size:g}"


def gap_words(gap: int) -> str:
    return f"{SPACING_STEPS[gap]} · {gap}"


def target_of(widget: QWidget, p: Palette) -> Target:
    """`widget`, which is on screen, and all built alike."""
    made = built(widget)
    return Target(address_of(widget), title_of(widget), made.words, likeness(widget, p))


class ChangeList:
    """The changes in the order they were made, and what they stand on now.

    A redraw makes new widgets and the app may set a value of its own on one
    it keeps, so `refresh` puts back all that still stands and then puts every
    change on again. Each finds its things among the widgets as the app built
    them, so no change hides a thing from a later one."""

    def __init__(self, tops: Callable[[], Sequence[QWidget]]) -> None:
        #: The app's windows on screen now.
        self._tops = tops
        self.changes: list[Change] = []
        #: Which changes, by their turn, had nothing to go on when their
        #: screen was last on show.
        self._lost: set[int] = set()
        self._puts: list[AnyPut] = []
        self._held: list[QWidget] = []
        #: Show the screens without the changes, and keep them.
        self.original = False

    @property
    def lost(self) -> list[Change]:
        return [self.changes[turn] for turn in sorted(self._lost)]

    def add(self, change: Change) -> None:
        self.changes.append(change)

    def undo(self) -> None:
        self.changes.pop()
        self._lost.discard(len(self.changes))

    def reset(self) -> None:
        self.changes.clear()
        self._lost.clear()

    def refresh(self, p: Palette) -> None:
        """Make the screens show the changes in the theme `p`."""
        self._put_back()
        tops = self._tops()
        found = [self._find(turn, tops, p) for turn in range(len(self.changes))]
        if self.original:
            return
        for widgets in found:
            for widget in widgets:
                hold_built(widget)
                self._held.append(widget)
        for change, widgets in zip(self.changes, found, strict=True):
            self._puts.extend(change.put_on(widget, p) for widget in widgets)

    def _find(self, turn: int, tops: Sequence[QWidget], p: Palette) -> list[QWidget]:
        change = self.changes[turn]
        found = [
            widget
            for top in tops
            for widget in change.target.find(top, p)
            if change.takes(widget)
        ]
        if found:
            self._lost.discard(turn)
        elif change.target.chosen.screen in [screen_of(top) for top in tops]:
            self._lost.add(turn)
        return found

    def _put_back(self) -> None:
        for put in reversed(self._puts):
            put.back()
        for widget in self._held:
            if shiboken6.isValid(widget):
                let_built_go(widget)
        self._puts.clear()
        self._held.clear()

    def slipped(self) -> bool:
        """Whether the app has since given a changed thing a value of its own."""
        last = {(id(put.thing), put.what): put for put in self._puts}
        return any(
            shiboken6.isValid(put.thing) and not put.stands() for put in last.values()
        )
