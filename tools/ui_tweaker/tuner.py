"""What the panel's "Shared" tab asks for: another number for a value the
whole app shares."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Protocol

from . import scale
from .change_list import SharedChange
from .panel import Shared, TweakerPanel

#: How many of the files that use a value are named.
_NAMED = 3
_FOLLOWS = "Picker follows Wide until it is changed itself."


class Holder(Protocol):
    """Who has the changes."""

    def retune(self, change: SharedChange) -> None: ...


class Tuner:
    def __init__(self, panel: TweakerPanel, holder: Holder) -> None:
        self._panel, self._holder = panel, holder
        self._group = next(iter(scale.GROUPS))
        #: The value each group's lines are about: the last one changed.
        self._told = {name: group.told for name, group in scale.GROUPS.items()}
        for name, button in panel.groups.items():
            button.clicked.connect(self._group_chooser(name))
        for group, values in scale.GROUPS.items():
            for name in values.members:
                less, _, more = panel.shared[name]
                less.clicked.connect(self._presser(group, name, -values.by))
                more.clicked.connect(self._presser(group, name, values.by))

    def show(self) -> None:
        values = {
            name: Shared(
                f"{scale.words(name, scale.value(name))}"
                f" · used by {len(scale.users(name))}",
                scale.value(name) <= group.least,
            )
            for group in scale.GROUPS.values()
            for name in group.members
        }
        self._panel.show_shared(self._group, values, list(self._notes()))

    def _notes(self) -> Iterator[str]:
        told = self._told[self._group]
        users = scale.users(told)
        more = len(users) - _NAMED
        rest = f" and {more} more" if more > 0 else ""
        yield f"{told}: {', '.join(users[:_NAMED])}{rest}."
        if self._group == "Widths":
            yield _FOLLOWS
        left = scale.left_behind(told)
        where = f": {', '.join(left)}" if left else ""
        yield f"Numbers written in the code don't follow{where}."

    def _group_chooser(self, name: str) -> Callable[[], None]:
        def choose() -> None:
            self._group = name
            self.show()

        return choose

    def _presser(self, group: str, name: str, by: float) -> Callable[[], None]:
        def press() -> None:
            self._told[group] = name
            was = scale.value(name)
            now = max(was + by, scale.GROUPS[group].least)
            self._holder.retune(SharedChange(name, was, now))

        return press
