"""The Seasons chapter of a saga's page: what waits for somebody at the table,
in groups that fold, over the seasons that were played."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

from .. import artwork, settings
from ..port import Act, SagaView
from ..port.needs_you import NeedsYouGroup
from .act_rows import act_rows
from .acts import act_button
from .cards import card_facts, record_card, symbol_label
from .downtime_stopped import downtime_stopped_part
from .fold import remembered
from .places import at
from .sections import section
from .style.ornaments import FleuronRule
from .style.pieces import card_grid, chapter_title, heading
from .style.sheet import styled
from .style.tokens import HEADING, S
from .themes import Palette

_PLAYED = "Seasons Played"


def seasons_parts(
    view: SagaView,
    p: Palette,
    open_character: Callable[[str], None],
    ask: Callable[[Act], object],
    open_seasons: Callable[[], None],
) -> list[QWidget]:
    stopped = view.downtime_stopped
    parts = [downtime_stopped_part(stopped, p, ask)] if stopped else list[QWidget]()
    if view.needs_you:
        parts.append(chapter_title("Needs You", p))
    parts += [_Group(each, p, open_character, ask) for each in view.needs_you]
    name, about = "The Seasons Played", "What everyone did each season"
    symbol = symbol_label(artwork.icon("calendar"), p)
    said = f"{about}, and what it gave them"
    card = at(record_card(name, said, p, symbol, open_seasons), _PLAYED, name)
    card_facts(card, [(each.label, each.value) for each in view.seasons_played], p)
    buttons = [
        act_button(act.label, p, partial(ask, act), _PLAYED)
        for act in (view.days_away, view.run_downtime)
        if act
    ]
    parts.append(section(_PLAYED, p, card_grid([card], 2), buttons=buttons))
    return parts


class _Group(QWidget):
    """One reason, whose heading folds the rows under it. This computer
    remembers which are folded; the saga doesn't."""

    def __init__(
        self,
        group: NeedsYouGroup,
        p: Palette,
        open_character: Callable[[str], None],
        ask: Callable[[Act], object],
    ) -> None:
        super().__init__()
        self._title = f"{group.title} ({len(group.rows)})"
        self._key = f"needs_you_{group.key}_folded"
        people = {each.entry.key: each.character_id for each in group.rows}
        self._rows = act_rows(
            group.listed,
            p,
            ask,
            [("Open Character", lambda row: open_character(people[row]))],
        )
        self._head = at(QPushButton(), group.key, "heading")
        styled(self._head, p, "fold-heading")
        self._head.setFont(heading(HEADING, p, caps=True))
        self._head.setCursor(Qt.CursorShape.PointingHandCursor)
        self._head.clicked.connect(self._turn)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        for each in (self._head, FleuronRule(p), self._rows):
            column.addWidget(each)
        self._fold(remembered(self._key))

    def _fold(self, folded: bool) -> None:
        self._folded = folded
        self._rows.setVisible(not folded)
        self._head.setText(f"{'▸' if folded else '▾'} {self._title}")
        state = "folded" if folded else "open"
        self._head.setAccessibleName(f"{self._title}, {state}")

    def _turn(self) -> None:
        self._fold(not self._folded)
        try:
            settings.update_settings(**{self._key: self._folded})
        except OSError:
            return
