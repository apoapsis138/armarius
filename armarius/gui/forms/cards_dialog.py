"""A choice shown as cards."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...commands import FormCard
from ...form_spec import DialogField
from ..cards import ClickableCard
from ..style.paper import lift
from ..style.pieces import card_grid, serif, text
from ..style.tokens import HINT, LABEL, VALUE, XS, M, S
from ..themes import Palette
from ..widgets.buttons import ToggleSwitch
from ..widgets.inspector import Inspector
from .fields_dialog import TALLEST_WINDOW, WIDEST_WINDOW
from .window import Ask, FormWindow


class CardsDialog(FormWindow):
    """A form's check fields as `cards` (commands.FormCard) beside an
    inspector: each card's switch sets its field, and clicking a card shows
    it in the inspector, with a switch of its own. `values` holds what it
    saved, after exec() returns Accepted, as FieldsDialog's does."""

    def __init__(
        self,
        title: str,
        fields: list[DialogField],
        cards: list[FormCard],
        lead: str,
        p: Palette,
        parent: QWidget | None = None,
        *,
        save_label: str = "Save",
        cancel_label: str = "Cancel",
        ask: Ask | None = None,
    ) -> None:
        super().__init__(title, p, save_label, parent)
        self.cancel.setText(cancel_label)
        if ask is not None:
            self.ask = ask
        self.values: dict[str, Any] = {f.key: bool(f.value) for f in fields}
        self.opened_with = dict(self.values)
        #: The card in the inspector, by its title.
        self.chosen = ""
        self.switches: dict[str, ToggleSwitch] = {}
        self.cards = {card.title: self._card(card) for card in cards}
        self.column.addWidget(
            text(lead, p["label"], serif(LABEL, italic=True), wrap=True)
        )
        self.inspector = Inspector(p)
        self.inspector.setFixedWidth(400)
        # A character with many interests scrolls them, beside the inspector.
        listed = QWidget()
        grid = QVBoxLayout(listed)
        grid.setContentsMargins(0, 0, S, 0)
        grid.addWidget(card_grid(list(self.cards.values()), 2))
        grid.addStretch(1)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(listed)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # Tab goes to the cards, not the box round them.
        area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        body = QHBoxLayout()
        body.setSpacing(M)
        body.addWidget(area, 1)
        body.addWidget(self.inspector)
        self.column.addLayout(body, 1)
        self.save.clicked.connect(self.accept)
        self.finish()
        self.resize(WIDEST_WINDOW + 100, TALLEST_WINDOW)
        self.choose(cards[0])

    def unsaved(self) -> bool:
        return self.values != self.opened_with

    def _on(self, card: FormCard) -> bool:
        """Whether `card` shows as on: a card that isn't usable never does,
        though its field keeps its value."""
        return card.usable and self.values.get(card.key, True)

    def _switch(self, card: FormCard) -> QWidget:
        """`card`'s switch, or the words that stand for one on a card that
        can't change."""
        if card.fixed:
            return text(card.fixed, self.p["label"], serif(HINT, italic=True))
        switch = ToggleSwitch(self._on(card), self.p, lambda: self._toggle(card))
        switch.setEnabled(card.usable)
        return switch

    def _card(self, card: FormCard) -> ClickableCard:
        p = self.p
        drawn = ClickableCard(
            p, pad=8, edge=p["text-success"] if self._on(card) else p["dim"]
        )
        drawn.column.setSpacing(XS)
        top = QHBoxLayout()
        top.addWidget(text(card.title, p["foreground"], serif(VALUE, bold=True)), 1)
        switch = self._switch(card)
        if isinstance(switch, ToggleSwitch):
            self.switches[card.title] = switch
        top.addWidget(switch)
        drawn.column.addLayout(top)
        drawn.column.addWidget(
            text(card.summary, p["foreground"], serif(HINT), wrap=True)
        )
        drawn.column.addWidget(
            text(card.count, p["label"], serif(HINT, italic=True), wrap=True)
        )
        drawn.column.addStretch(1)
        # Tab stops at a card, a click doesn't: after a click Enter still
        # presses Save, not the card again.
        drawn.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        drawn.clicked = lambda: self._clicked(card, drawn)
        if not self._on(card):
            self._shade(drawn, False)
        return drawn

    def _clicked(self, card: FormCard, drawn: ClickableCard) -> None:
        """Choose `card`; a click on it also takes the focus off any other
        card Tab reached, so Enter presses Save rather than choosing that
        one again. Enter or Space on a card is pressed on the card that
        holds the focus, so it stays there."""
        held = QApplication.focusWidget()
        if held is not None and held is not drawn and held in self.cards.values():
            held.clearFocus()
        self.choose(card)

    def _shade(self, drawn: ClickableCard, on: bool) -> None:
        """A card off is faded in place of the lift's shadow: a card has
        one effect."""
        if on:
            lift(drawn, self.p)
            return
        faded = QGraphicsOpacityEffect(drawn)
        faded.setOpacity(0.5)
        drawn.setGraphicsEffect(faded)

    def _toggle(self, card: FormCard) -> None:
        """Flip `card`'s field, and both of its switches to match."""
        self.values[card.key] = not self.values[card.key]
        on = self._on(card)
        drawn = self.cards[card.title]
        drawn.set_edge(self.p["text-success" if on else "dim"])
        self._shade(drawn, on)
        self.switches[card.title].setChecked(on)
        action = self.inspector.action
        if self.chosen == card.title and isinstance(action, ToggleSwitch):
            action.setChecked(on)

    def choose(self, card: FormCard) -> None:
        """Show `card` in the inspector and outline it."""
        self.chosen = card.title
        for title, drawn in self.cards.items():
            drawn.set_chosen(title == card.title)
        self.inspector.show_item(
            card.title, card.count, card.detail, None, self._switch(card)
        )
