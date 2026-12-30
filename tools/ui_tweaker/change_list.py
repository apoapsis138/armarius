"""The changes tried so far, and keeping them on the app's screens.

Pattern: Command. Each change is a small frozen dataclass that puts itself on
the things it is for and says what it does; `ChangeList` holds them in order.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import ClassVar, override

import shiboken6
from PySide6.QtWidgets import QAbstractButton, QLabel, QWidget

from armarius.gui.themes import Palette

from . import puts
from .address import Address, built, hold_built, let_built_go, screen_of, text_of
from .address import of as address_of
from .alike import Likeness, alike, likeness
from .describe import (
    ROLES,
    STEPS,
    colour_name,
    face_of,
    role_words,
    spaced_by,
    step_words,
    title_of,
)
from .puts import Put

type AnyPut = Put[str] | Put[int]


@dataclass(frozen=True, slots=True)
class Target:
    """What a change is for: the thing chosen and, unless it is for that one
    alone, all built alike on any screen."""

    chosen: Address
    title: str
    words: str
    like: Likeness
    only: bool = False

    def find(self, top: QWidget) -> list[QWidget]:
        if not self.only:
            return alike(top, self.like)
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
    def put_on(self, widget: QWidget, p: Palette) -> tuple[AnyPut, ...]:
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
    def put_on(self, widget: QWidget, p: Palette) -> tuple[AnyPut, ...]:
        family, size = face_of(self.role, p), ROLES[self.role].size
        rules = f'font-family: "{family}"; font-size: {size}pt;'
        return (puts.put_rules(widget, rules),)


@dataclass(frozen=True, slots=True)
class GapChange(Change):
    step: str
    what = "Spacing"

    @property
    @override
    def now(self) -> str:
        return step_words(self.step)

    @override
    def takes(self, widget: QWidget) -> bool:
        return puts.takes_gap(widget)

    @override
    def put_on(self, widget: QWidget, p: Palette) -> tuple[AnyPut, ...]:
        layout = spaced_by(widget)
        assert layout is not None
        return puts.put_gap(layout, STEPS[self.step])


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
    def put_on(self, widget: QWidget, p: Palette) -> tuple[AnyPut, ...]:
        return (puts.put_rules(widget, f"color: {p[self.key]};"),)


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
    def put_on(self, widget: QWidget, p: Palette) -> tuple[AnyPut, ...]:
        assert isinstance(widget, QLabel | QAbstractButton)
        return (puts.put_words(widget, self.words),)


def target_of(widget: QWidget) -> Target:
    """`widget`, which is on screen, and all built alike."""
    made = built(widget)
    return Target(
        address_of(widget), title_of(widget, made.words), made.words, likeness(widget)
    )


class ChangeList:
    """The changes in the order they were made, and what they stand on now.

    A redraw makes new widgets and the app may set a value of its own on one
    it keeps, so `refresh` puts back all that still stands and then puts every
    change on again. Each finds its things among the widgets as the app built
    them, so no change hides a thing from a later one."""

    def __init__(self, tops: Callable[[], Sequence[QWidget]]) -> None:
        #: The app's windows on screen now.
        self._tops = tops
        self._changes: list[Change] = []
        #: Which changes, by their turn, had nothing to go on when their
        #: screen was last on show.
        self._lost: set[int] = set()
        self._puts: list[AnyPut] = []
        self._held: list[QWidget] = []
        self._on: dict[tuple[int, type[Change]], Change] = {}
        #: Show the screens without the changes, and keep them.
        self.original = False
        self._palette: Palette | None = None

    @property
    def changes(self) -> tuple[Change, ...]:
        return tuple(self._changes)

    @property
    def lost(self) -> list[Change]:
        return [self._changes[turn] for turn in sorted(self._lost)]

    def add(self, change: Change) -> None:
        self._changes.append(change)

    def _made_to(self, widget: QWidget) -> list[int]:
        """The turns of the changes `widget` was chosen for. It is looked for
        anew: what is around it, or its style, may not be as it was."""
        top = widget.window()
        return [
            turn
            for turn, change in enumerate(self._changes)
            if change.target.chosen.find(top) is widget
        ]

    def rewrite(self, widget: QWidget, change: WordsChange) -> None:
        """Add `change` to `widget`, or have it stand for the last one if that
        rewrote the same thing: typing is one change, and none once it reads
        as it did before."""
        turn = len(self._changes) - 1
        last = self._changes[turn] if self._changes else None
        if isinstance(last, WordsChange) and turn in self._made_to(widget):
            change = replace(change, was=last.was)
            self.undo()
        if change.now != change.was:
            self.add(change)

    def aim(self, widget: QWidget, *, only: bool) -> None:
        """Have every change made to `widget` be for it alone, or for all that
        are like it now."""
        like = likeness(widget)
        for turn in self._made_to(widget):
            change = self._changes[turn]
            target = replace(change.target, like=like, only=only)
            self._changes[turn] = replace(change, target=target)

    def only(self, widget: QWidget) -> bool:
        """False too where no change was made to `widget`."""
        return any(self._changes[turn].target.only for turn in self._made_to(widget))

    def on[C: Change](self, widget: QWidget, kind: type[C]) -> C | None:
        """The last change of `kind` that `widget` shows."""
        put = self._on.get((id(widget), kind))
        return put if isinstance(put, kind) else None

    def undo(self) -> None:
        self._changes.pop()
        self._lost.discard(len(self._changes))

    def reset(self) -> None:
        self._changes.clear()
        self._lost.clear()

    def refresh(self, p: Palette) -> None:
        """Make the screens show the changes in the theme `p`."""
        self._put_back()
        self._palette = p
        tops = self._tops()
        found = [self._find(turn, tops) for turn in range(len(self._changes))]
        if self.original:
            return
        for widgets in found:
            for widget in widgets:
                hold_built(widget)
                self._held.append(widget)
        for change, widgets in zip(self._changes, found, strict=True):
            for widget in widgets:
                self._puts.extend(change.put_on(widget, p))
                self._on[id(widget), type(change)] = change

    def _find(self, turn: int, tops: Sequence[QWidget]) -> list[QWidget]:
        change = self._changes[turn]
        found = [
            widget
            for top in tops
            for widget in change.target.find(top)
            if change.takes(widget)
        ]
        own = [top for top in tops if screen_of(top) == change.target.chosen.screen]
        if own and not any(widget.window() in own for widget in found):
            self._lost.add(turn)
        elif found:
            self._lost.discard(turn)
        return found

    def _put_back(self) -> None:
        # Once the app has set a value of its own, none under it goes back.
        ours = {key for key, put in self._latest().items() if put.stands()}
        for put in reversed(self._puts):
            if (id(put.thing), put.what) in ours:
                put.back()
        for widget in self._held:
            if shiboken6.isValid(widget):
                let_built_go(widget)
        self._puts.clear()
        self._held.clear()
        self._on.clear()

    def _latest(self) -> dict[tuple[int, puts.Kind], AnyPut]:
        """The last put of each kind on each thing."""
        return {(id(put.thing), put.what): put for put in self._puts}

    def slipped(self, p: Palette) -> bool:
        """Whether the theme `p` is another, or the app has since given a
        changed thing a value or words of its own."""
        if not self._changes:
            return False
        ours = self._latest()
        return (
            p != self._palette
            or any(
                shiboken6.isValid(put.thing) and not put.stands()
                for put in ours.values()
            )
            or any(
                shiboken6.isValid(widget)
                and (id(widget), "words") not in ours
                and text_of(widget) != built(widget).text
                for widget in self._held
            )
        )
