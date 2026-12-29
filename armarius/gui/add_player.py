"""Add Player: a form agreed to in one of two ways, with an Invite sent at once
or without."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtWidgets import QDialog, QPushButton, QWidget

from ..commands import NeedsConfirmation, Refused
from ..host_desk import IssuedInvite
from ..port import FormRequest, Told
from ..port.players import NOT_HOSTING, Adding
from .form_window import FormWindow
from .style.pieces import serif, text
from .style.tokens import VALUE
from .themes import Palette


class AddPlayerWindow(FormWindow[Adding, Told | IssuedInvite | None]):
    #: Whether it was agreed to with an Invite.
    _inviting = True
    _hosting = False

    def __init__(
        self,
        request: FormRequest[Adding],
        again: Callable[[], FormRequest[Adding] | None],
        send: Callable[
            [Adding, bool], Told | IssuedInvite | NeedsConfirmation | Refused | None
        ],
        p: Palette,
        parent: QWidget,
        ask: Callable[[QDialog], object],
        *,
        hosting: bool,
    ) -> None:
        super().__init__(
            request,
            again,
            lambda adding: send(adding, self._inviting),
            p,
            parent,
            ask,
        )
        self._hosting = hosting
        if not hosting:
            why = text(NOT_HOSTING, p["label"], serif(VALUE, italic=True), wrap=True)
            self.column.insertWidget(self.column.indexOf(self._buttons), why)
            self.confirm.setDefault(False)
        self._sync_confirm()

    def _add_buttons(self, *, confirming: bool) -> None:
        super()._add_buttons(confirming=confirming)
        self.only = QPushButton("Add only")
        self.only.setAutoDefault(False)
        self.only.clicked.connect(partial(self._agree_to, False))
        self._buttons.insertWidget(self._buttons.indexOf(self.confirm), self.only)

    def _agree_to(self, inviting: bool, _checked: bool = False) -> None:
        self._inviting = inviting
        try:
            self._agree()
        finally:
            self._inviting = True

    def _sync_confirm(self) -> None:
        super()._sync_confirm()
        self.only.setEnabled(self.confirm.isEnabled())
        if not self._hosting:
            self.confirm.setEnabled(False)
