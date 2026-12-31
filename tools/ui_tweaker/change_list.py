"""The changes tried so far, and keeping them on the app's screens.

Pattern: Command. Each change is a small frozen dataclass that puts itself on
the things it is for and says what it does; `ChangeList` holds them in order.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import ClassVar, Self, override

import shiboken6
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QAbstractButton, QLabel, QLayout, QWidget

from armarius.gui.themes import Palette
from armarius.gui.window import MainWindow

from . import puts, scale
from .address import (
    Address,
    BoxAddress,
    box_in,
    built,
    headline,
    hold_built,
    let_built_go,
    screen_of,
    text_of,
)
from .address import of as address_of
from .alike import Likeness, alike, likeness
from .arrange import RefusedError, is_placed, room_of
from .box import Box
from .describe import (
    colour_name,
    face_of,
    role_words,
    shortened,
    spaced_by,
    step_words,
    title_of,
)
from .fill import Filling, widgets_in
from .puts import AnyPut

#: More holders, one in another, than any window has.
_HOLDERS = 20
_GROWS = QLayout.SizeConstraint.SetDefaultConstraint
_STAYS = QLayout.SizeConstraint.SetNoConstraint


@dataclass(frozen=True, slots=True)
class Target:
    """What a change is for: the thing chosen and, unless it is for that one
    alone, all built alike on any screen."""

    chosen: Address | BoxAddress
    title: str
    words: str
    like: Likeness
    only: bool = False
    #: The first words of the card or section the thing is in, unless they are
    #: its own.
    room: str = ""

    def find(self, top: QWidget) -> list[QWidget]:
        if not self.only:
            return alike(top, self.like)
        found = self.chosen.find(top)
        return [] if found is None else [found]


@dataclass(frozen=True, slots=True)
class Change(ABC):
    target: Target

    @property
    @abstractmethod
    def done(self) -> str:
        """What is done to the thing, as the panel says it."""

    def describe(self) -> str:
        """What it is a change of, and to what, as the panel says it."""
        return f"{self.target.title}, {self.done}"

    @property
    def other(self) -> Target | None:
        """The thing its own is put beside or into, if any."""
        return None


@dataclass(frozen=True, slots=True)
class Look(Change):
    """A change to how the things it is for are drawn, or what they read."""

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

    @property
    @override
    def done(self) -> str:
        return f"{self.what.lower()} {self.was} → {self.now}"


@dataclass(frozen=True, slots=True)
class Arrangement(Change):
    """A change to where one thing is or whether it shows: its target is for
    that one alone."""

    def __post_init__(self) -> None:
        if not self.target.only:
            raise ValueError("an arrangement is for one thing alone")

    @abstractmethod
    def arrange(
        self, widget: QWidget, other: QWidget | None, p: Palette
    ) -> tuple[AnyPut, ...]:
        """Do it to `widget`, with `other` found on screen; RefusedError, and
        nothing done, where the screen can't take it."""


@dataclass(frozen=True, slots=True)
class Restated[T](Arrangement):
    """A new value for one thing about a placeholder. A run of them for the
    same is one change, from what it was at first."""

    was: T
    now: T

    @property
    @abstractmethod
    def what(self) -> str:
        """What it is a value for, which tells apart what is changed of one
        placeholder: only values for the same can be one change."""

    def after(self, last: AnyChange | None) -> Self | None:
        """This and `last`, the change before it, as one, if they are."""
        if (
            isinstance(last, type(self))
            and last.what == self.what
            and last.target.chosen == self.target.chosen
        ):
            return replace(self, target=last.target, was=last.was)
        return None


@dataclass(frozen=True, slots=True)
class SharedChange:
    """A new number for one of the app's shared values, wherever it is used. A
    run of them for the same is one change, from what it was at first."""

    name: str
    was: float
    now: float

    def describe(self) -> str:
        was, now = (scale.words(self.name, each) for each in (self.was, self.now))
        return f"Shared {self.name}, {was} → {now}"

    def after(self, last: AnyChange | None) -> Self | None:
        """This and `last`, the change before it, as one, if they are."""
        if isinstance(last, SharedChange) and last.name == self.name:
            return replace(self, was=last.was)
        return None


type AnyChange = Look | Arrangement | SharedChange


@dataclass(frozen=True, slots=True)
class TypeChange(Look):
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
        family, size = face_of(self.role, p), scale.role_named(self.role).size
        rules = f'font-family: "{family}"; font-size: {size}pt;'
        return (puts.put_rules(widget, rules),)


@dataclass(frozen=True, slots=True)
class GapChange(Look):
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
        return puts.put_gap(layout, scale.step_named(self.step))


@dataclass(frozen=True, slots=True)
class ColourChange(Look):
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
class WordsChange(Look):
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
    made, room = built(widget), room_of(widget)
    within = "" if room is None or room is widget else headline(room).strip()
    return Target(
        address_of(widget),
        title_of(widget, made.words),
        made.words,
        likeness(widget),
        room="" if within == made.words.strip() else shortened(within),
    )


def _is_box(target: Target) -> bool:
    return isinstance(target.chosen, BoxAddress)


def _first(target: Target | None, tops: Sequence[QWidget]) -> QWidget | None:
    """The thing `target` was made from, where it is on screen."""
    if target is None:
        return None
    found = (target.chosen.find(top) for top in tops)
    return next((widget for widget in found if widget is not None), None)


def _hold_size(tops: Sequence[QWidget]) -> None:
    """Have the app's own window keep its size, whatever the changes to what it
    holds: one that grew to fit would not be the size asked for, nor shrink
    again. A dialog is as large as what it holds."""
    for top in tops:
        if isinstance(top, MainWindow) and (layout := top.layout()) is not None:
            layout.setSizeConstraint(_STAYS)


def _lay_out() -> None:
    """Have every layout place what it holds now, so a thing just put on is
    where it will be drawn."""
    # Layouts tell one another by events, a holder at a time, how much room
    # they need.
    for _ in range(_HOLDERS):
        QCoreApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest.value)


def _let_size_go(tops: Sequence[QWidget]) -> None:
    for top in tops:
        layout = top.layout() if isinstance(top, MainWindow) else None
        if layout is None or layout.sizeConstraint() != _STAYS:
            continue
        _lay_out()
        layout.setSizeConstraint(_GROWS)


class ChangeList:
    """The changes in the order they were made, and what they stand on now.

    A redraw makes new widgets and the app may set a value of its own on one
    it keeps, so `refresh` puts back all that still stands and then puts every
    change on again. Each finds its things among the widgets as the app built
    and placed them, so no change hides a thing from a later one. The shared
    values come before the rest, whatever their turn: they change what the app
    builds."""

    def __init__(
        self,
        tops: Callable[[], Sequence[QWidget]],
        dress: Callable[[Mapping[str, float], Palette], None],
    ) -> None:
        #: The app's windows on screen now.
        self._tops = tops
        #: Draws the app to other shared values, and those not named to its own.
        self._dress = dress
        self._changes: list[AnyChange] = []
        #: Which changes, by their turn, had nothing to go on when their
        #: screen was last on show.
        self._lost: set[int] = set()
        #: Why each change that was last refused was, by its turn.
        self._refused: dict[int, str] = {}
        #: The thing each change was made to, by its turn, where on screen.
        self._made: dict[int, QWidget] = {}
        self._puts: list[AnyPut] = []
        self._held: list[QWidget] = []
        self._on: dict[tuple[int, type[Change]], Change] = {}
        #: Show the screens without the changes, and keep them.
        self.original = False
        self._palette: Palette | None = None

    @property
    def changes(self) -> tuple[AnyChange, ...]:
        return tuple(self._changes)

    @property
    def told(self) -> list[tuple[AnyChange, bool]]:
        """The changes in order, each with whether it was on anything when
        they were last put on a screen it is for."""
        missing = self._lost | set(self._refused)
        return [(each, turn not in missing) for turn, each in enumerate(self._changes)]

    @property
    def lost(self) -> list[AnyChange]:
        return [change for change, applied in self.told if not applied]

    @property
    def refusal(self) -> str | None:
        """Why the last change could not be made, if it was refused."""
        return self._refused.get(len(self._changes) - 1)

    def _aimed(self) -> list[tuple[int, Look | Arrangement]]:
        """The changes that are for a thing on a screen, by their turns."""
        return [
            (turn, change)
            for turn, change in enumerate(self._changes)
            if not isinstance(change, SharedChange)
        ]

    def _shared(self) -> dict[str, float]:
        """The shared values that were changed, as they are to be shown."""
        changes = [] if self.original else self._changes
        return {
            change.name: change.now
            for change in changes
            if isinstance(change, SharedChange)
        }

    def add(self, change: AnyChange) -> None:
        self._changes.append(change)

    def _made_to(self, widget: QWidget) -> list[tuple[int, Look]]:
        """The changes to the look of `widget` itself, by their turns."""
        looks = [
            (turn, change)
            for turn, change in enumerate(self._changes)
            if isinstance(change, Look)
        ]
        return [each for each in looks if self._made.get(each[0]) is widget]

    def rewrite(self, widget: QWidget, change: WordsChange) -> None:
        """Add `change` to `widget`, or have it stand for the last one if that
        rewrote the same thing: typing is one change, and none once it reads
        as it did before."""
        turn = len(self._changes) - 1
        last = self._changes[turn] if self._changes else None
        if isinstance(last, WordsChange) and self._made.get(turn) is widget:
            change = replace(change, was=last.was)
            self.undo()
        if change.now != change.was:
            self.add(change)

    def restate[T](self, change: Restated[T] | SharedChange) -> None:
        """Add `change`, or have it stand for the last one with it; neither
        stays once the value is what it was."""
        if both := change.after(self._changes[-1] if self._changes else None):
            change = both
            self.undo()
        if change.now != change.was:
            self.add(change)

    def box(self, number: int) -> Box | None:
        """Placeholder `number`, where it is on a screen."""
        found = (box_in(top, number) for top in self._tops())
        return next((box for box in found if box is not None), None)

    def aim(self, widget: QWidget, like: Likeness, *, only: bool) -> None:
        """Have every change to the look of `widget` be for it alone, or for
        all that are `like` it."""
        for turn, change in self._made_to(widget):
            target = replace(change.target, like=like, only=only)
            self._changes[turn] = replace(change, target=target)

    def only(self, widget: QWidget) -> bool:
        """False too where no change was made to `widget`."""
        return any(change.target.only for _, change in self._made_to(widget))

    def on[C: Change](self, widget: QWidget, kind: type[C]) -> C | None:
        """The last change of `kind` that `widget` shows."""
        put = self._on.get((id(widget), kind))
        return put if isinstance(put, kind) else None

    def hides(self, widget: QWidget) -> bool:
        """Whether a change keeps `widget` itself hidden."""
        put = self._latest().get((id(widget), "hidden"))
        return put is not None and put.after is True

    def hides_round(self, widget: QWidget) -> bool:
        """Whether a change hides `widget` or something it is in."""
        round_it: QWidget | None = widget
        while round_it is not None and not self.hides(round_it):
            round_it = round_it.parentWidget()
        return round_it is not None

    def undo(self) -> None:
        self._changes.pop()
        turn = len(self._changes)
        self._lost.discard(turn)
        self._refused.pop(turn, None)
        self._made.pop(turn, None)

    def reset(self) -> None:
        self._changes.clear()
        self._lost.clear()
        self._refused.clear()
        self._made.clear()

    def refresh(self, p: Palette, as_built: Callable[[], None]) -> None:
        """Make the screens show the changes in the theme `p`. `as_built` is
        called while they show none: only then is a thing where, and as, the
        app put it."""
        tops = self._tops()
        on = bool(self._changes) and not self.original
        if on:
            _hold_size(tops)
        self._put_back()
        self._palette = p
        self._dress(self._shared(), p)
        aimed = self._aimed()
        others = {
            (turn, top): _first(change.other, [top])
            for turn, change in aimed
            for top in tops
        }
        self._made = {
            turn: widget
            for turn, change in aimed
            if (widget := _first(change.target, tops)) is not None
        }
        as_built()
        if not on:
            _let_size_go(tops)
            return
        found = {
            turn: [] if _is_box(change.target) else self._find(turn, change, tops)
            for turn, change in aimed
        }
        for widgets in found.values():
            for widget in widgets:
                hold_built(widget)
                self._held.append(widget)
        for turn, change in aimed:
            # A placeholder is there only once the change that adds it is on.
            if _is_box(change.target):
                found[turn] = self._find(turn, change, tops)
            if found[turn]:
                self._refused.pop(turn, None)
            for widget in found[turn]:
                top = widget.window()
                if change.other and _is_box(change.other):
                    others[turn, top] = _first(change.other, [top])
                if isinstance(change, Look):
                    put = change.put_on(widget, p)
                elif change.other and others[turn, top] is None:
                    self._refused[turn] = f"{change.other.title} is not here."
                    continue
                else:
                    try:
                        put = change.arrange(widget, others[turn, top], p)
                    except RefusedError as refused:
                        self._refused[turn] = str(refused)
                        continue
                self._puts.extend(put)
                self._on[id(widget), type(change)] = change
        _lay_out()

    def _find(
        self, turn: int, change: Look | Arrangement, tops: Sequence[QWidget]
    ) -> list[QWidget]:
        found = [
            widget
            for top in tops
            for widget in change.target.find(top)
            if isinstance(change, Arrangement) or change.takes(widget)
        ]
        own = [top for top in tops if screen_of(top) == change.target.chosen.screen]
        if own and not any(widget.window() in own for widget in found):
            self._lost.add(turn)
        elif found:
            self._lost.discard(turn)
        return found

    def _put_back(self) -> None:
        # Once the app has set a value of its own, none under it goes back.
        ours = {key for key, put in self._latest().items() if put.can_go_back()}
        for put in reversed(self._puts):
            if (id(put.thing), put.what) in ours:
                put.back()
        self._drop_strays()
        for widget in self._held:
            if shiboken6.isValid(widget):
                let_built_go(widget)
        self._puts.clear()
        self._held.clear()
        self._on.clear()

    def _drop_strays(self) -> None:
        """Take off the screen what was moved out of a layout the app has since
        deleted: with nowhere to go back to, it is of the last drawing."""
        for put in self._puts:
            if not isinstance(put.before, Filling) or shiboken6.isValid(put.thing):
                continue
            for cell in put.before.cells:
                for widget in widgets_in(cell.holds):
                    if shiboken6.isValid(widget) and not is_placed(widget):
                        widget.hide()
                        widget.deleteLater()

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
