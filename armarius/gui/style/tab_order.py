"""Where Tab goes in a window: through the parts it names first, in that
order, then the rest of the window, then the parts it names last (its own
title bar's buttons), each part in the order Qt would visit it. A window
names its parts; this walks them (Window.tab_last, and the main window's
rail, chapter and Inspector: Template Method, the steps of one Tab order
every window shares).

Qt's own order is the order widgets were made in, so a window's title bar,
made before its contents, would otherwise come first."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton, QScrollArea, QWidget


def _takes_tab(widget: QWidget, window: QWidget) -> bool:
    """Whether Tab may stop at `widget`, as Qt's own Tab decides it: it
    takes Tab focus, is shown and enabled, belongs to `window` (not a
    window opened over it) and hands its focus to no other widget."""
    return (
        bool(widget.focusPolicy() & Qt.FocusPolicy.TabFocus)
        and widget.isVisible()
        and widget.isEnabled()
        and widget.window() is window
        and widget.focusProxy() is None
    )


def stops(
    window: QWidget, first: Sequence[QWidget], last: Sequence[QWidget] = ()
) -> list[QWidget]:
    """Every widget Tab stops at in `window`, in order: those inside each
    of `first`, then the rest, then those inside each of `last`."""
    found: list[QWidget] = []
    seen: set[QWidget] = set()
    step = window.nextInFocusChain()
    while step is not None and step is not window and step not in seen:
        widget: QWidget = step
        seen.add(widget)
        if _takes_tab(widget, window):
            found.append(widget)
        step = widget.nextInFocusChain()

    def inside(part: QWidget) -> list[QWidget]:
        return [w for w in found if w is part or part.isAncestorOf(w)]

    ahead = [w for part in first for w in inside(part)]
    behind = [w for part in last for w in inside(part)]
    # Sets for membership, so a window's stops are sorted in one pass, not
    # a pass over the list for each stop.
    placed = set(ahead) | set(behind)
    rest = [w for w in found if w not in placed]
    # A widget in two parts keeps its first place.
    return list(dict.fromkeys((*ahead, *rest, *behind)))


def _past(focus: QWidget, order: list[QWidget], forward: bool) -> QWidget:
    """The stop Tab goes to from `focus`, a widget it never stops at (a
    link clicked in a label): the first stop after it in Qt's own chain
    (before it, going back), as Qt would choose."""
    seen: set[QWidget] = {focus}
    stops = set(order)
    step = focus.nextInFocusChain() if forward else focus.previousInFocusChain()
    while step is not None and step not in seen:
        widget: QWidget = step
        if widget in stops:
            return widget
        seen.add(widget)
        step = widget.nextInFocusChain() if forward else widget.previousInFocusChain()
    return order[0] if forward else order[-1]


def move(
    window: QWidget,
    forward: bool,
    first: Sequence[QWidget],
    last: Sequence[QWidget] = (),
) -> bool:
    """Move the focus to the next stop (the previous, going back) in
    `window`'s order, coming round at the ends: what a window's
    focusNextPrevChild does with Tab and Shift+Tab. With no focus in the
    window, Tab starts at the first stop and Shift+Tab at the last."""
    order = stops(window, first, last)
    if not order:
        return False
    focus = window.focusWidget()  # None with no focus, whatever Qt's stubs say
    if focus in order:
        at = order.index(focus)
        step = order[(at + (1 if forward else -1)) % len(order)]
    elif focus is not None:  # pyright: ignore[reportUnnecessaryComparison]
        step = _past(focus, order, forward)
    else:
        step = order[0] if forward else order[-1]
    reason = (
        Qt.FocusReason.TabFocusReason if forward else Qt.FocusReason.BacktabFocusReason
    )
    step.setFocus(reason)
    into_view(step)
    return True


def into_view(widget: QWidget) -> None:
    """Scroll each box `widget` is in until it shows: a box scrolls by
    itself only to a stop Tab moves to from inside it, not to one Tab
    comes into it at."""
    inner, outer = widget, widget.parentWidget()
    while outer is not None:
        if isinstance(outer, QScrollArea) and outer.widget() is not None:
            outer.ensureWidgetVisible(inner)
            inner = outer
        outer = outer.parentWidget()


def presses_on_enter(widget: QWidget) -> bool:
    """Whether Enter on `widget` acts on it, not on its window's default
    button: a push button, or a control that says Enter presses it (a
    card's PRESS_KEYS)."""
    return isinstance(widget, QPushButton) or Qt.Key.Key_Return in getattr(
        widget, "PRESS_KEYS", ()
    )
