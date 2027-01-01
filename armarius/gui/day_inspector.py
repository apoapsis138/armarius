"""A day of the Calendarium in the Inspector, and the menu of a day: what falls
on it, how far off it is, and what its viewer may do with it."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QHBoxLayout, QMenu, QVBoxLayout, QWidget

from ..markup import escape
from ..port import Act, DayEventView, DayView, Entry, Summary
from .acts import act_button, build_row_menu, wire_widget
from .markup_html import to_html
from .picks import Pick, Shown
from .plain_text import rich_label
from .style.pieces import serif
from .style.tokens import VALUE, M, S
from .themes import Palette

#: The chapter's name, and its section's among what may be chosen.
CALENDARIUM = "Calendarium"

type Ask = Callable[[Act], object]


def day_entries(days: Sequence[DayView]) -> dict[Pick, Entry]:
    return {
        Pick(CALENDARIUM, day.title): Entry(
            key=day.title,
            cells=(day.title,),
            details=Summary(title=day.title, subtitle=day.subtitle),
        )
        for day in days
    }


def day_shown(days: Sequence[DayView], p: Palette, ask: Ask) -> Shown:
    """How the Inspector shows a day."""
    by_title = {day.title: day for day in days}

    def advance(entry: Entry) -> QWidget | None:
        act = by_title[entry.key].advance
        return None if act is None else _button(act, p, ask)

    return Shown(
        action=advance, extra=lambda entry: _words(by_title[entry.key], p, ask)
    )


def day_menu(parent: QWidget, day: DayView, ask: Ask) -> QMenu | None:
    """What may be done on that day, each entry's under its name where there
    are several; None if nothing may."""
    held = [event for event in day.events if event.acts]
    first = [day.advance] if day.advance else []
    acts = [*first, *(act for each in held for act in each.acts)]
    menu = build_row_menu(parent, acts, _adds(day, ask), ask)
    if menu is not None and len(held) > 1:
        actions, at = menu.actions(), len(first)
        for event in held:
            name = QAction(event.name.replace("&", "&&"), menu)
            name.setEnabled(False)
            menu.insertAction(actions[at], name)
            at += len(event.acts)
    return menu


def deleted_by_key(day: DayView) -> tuple[Act, ...]:
    """What the Delete key may do on that day: nothing where it would have to
    be told which entry is meant."""
    held = [event for event in day.events if event.acts]
    return held[0].acts if len(held) == 1 else ()


def _adds(day: DayView, ask: Ask) -> list[tuple[str, Callable[[], object]]]:
    return [(day.add.label, partial(ask, day.add))] if day.add else []


def _words(day: DayView, p: Palette, ask: Ask) -> QWidget:
    """What falls on it, each with its own buttons where there are several,
    then how far off it is and what is on the way."""
    whole = QWidget()
    column = QVBoxLayout(whole)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(M)
    held = [event for event in day.events if event.acts]
    for event in day.events:
        box = QWidget()
        inside = QVBoxLayout(box)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.setSpacing(S)
        inside.addWidget(_said(_event_lines(event), p))
        if event.acts and len(held) > 1:
            inside.addWidget(_buttons(event, p, ask))
            wire_widget(box, event.acts, _adds(day, ask), ask)
        column.addWidget(box)
    if day.away:
        column.addWidget(_said([f"[$label]From today:[/] {escape(day.away)}"], p))
    if day.on_the_way:
        way = ["[$label]On the way:[/]", *map(escape, day.on_the_way)]
        column.addWidget(_said(way, p))
    if len(held) == 1:
        column.addWidget(_buttons(held[0], p, ask))
        wire_widget(whole, held[0].acts, _adds(day, ask), ask)
    return whole


def _event_lines(event: DayEventView) -> list[str]:
    facts = (f"[$label]{each.label}:[/] {escape(each.value)}" for each in event.facts)
    return [
        f"[b]{escape(event.name)}[/]",
        f"[dim]{escape(event.kind)}[/]",
        *facts,
        *([escape(event.note)] if event.note else []),
    ]


def _said(lines: Sequence[str], p: Palette) -> QWidget:
    label = rich_label(to_html("\n".join(lines), p))
    label.setFont(serif(VALUE))
    label.setWordWrap(True)
    return label


def _buttons(event: DayEventView, p: Palette, ask: Ask) -> QWidget:
    box = QWidget()
    along = QHBoxLayout(box)
    along.setContentsMargins(0, 0, 0, 0)
    along.setSpacing(S)
    for act in event.acts:
        along.addWidget(_button(act, p, ask))
    along.addStretch(1)
    return box


def _button(act: Act, p: Palette, ask: Ask) -> QWidget:
    return act_button(act.label, p, partial(ask, act), "Inspector", act.in_full)
