"""The changes as a list to build from."""

from __future__ import annotations

from collections.abc import Sequence

from .address import screen_words
from .change_list import AnyChange, Look, SharedChange


def listing(told: Sequence[tuple[AnyChange, bool]], tried: str) -> str:
    """The changes, each with whether it was applied, under the screens they
    are on and in the order they were made; `tried` says how the app was shown."""
    shared: list[str] = []
    screens: dict[tuple[object, ...], list[str]] = {}
    for change, applied in told:
        if isinstance(change, SharedChange):
            shared.append(_line(change.describe(), applied=applied))
            continue
        target = change.target
        thing = f"{target.title}, in “{target.room}”" if target.room else target.title
        reach = ""
        if isinstance(change, Look):
            reach = "  (this one only)" if target.only else "  (all alike)"
        line = _line(f"{thing}: {change.done}{reach}", applied=applied)
        screens.setdefault(target.chosen.screen, []).append(line)
    groups = [("Whole app", shared)] if shared else []
    groups += [(screen_words(screen), lines) for screen, lines in screens.items()]
    many = "" if len(told) == 1 else "s"
    head = f"UI tweaker: {len(told)} change{many}\n{tried}\n"
    return "\n".join([head, *("\n".join([name, *each, ""]) for name, each in groups)])


def _line(words: str, *, applied: bool) -> str:
    # One change is one line, whatever the thing reads.
    words = " ".join(words.splitlines())
    return f"- {words}" if applied else f"- {words}  [not applied]"
