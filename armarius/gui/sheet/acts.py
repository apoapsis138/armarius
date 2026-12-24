"""The buttons for what a viewer may do, one for each act they are handed."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from ...port import Act

#: Asks the form of the act whose button was pressed.
Ask = Callable[[Act], None]


def act_button(act: Act, ask: Ask, *, main: bool = False) -> QPushButton:
    button = QPushButton(act.label)
    button.setObjectName("edit")
    button.setProperty("main", main)
    if act.in_full:
        button.setAccessibleName(act.in_full)
    button.clicked.connect(lambda _checked=False: ask(act))
    return button


def beside(heading: QWidget, *buttons: QPushButton) -> QWidget:
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.addWidget(heading, 1)
    for button in buttons:
        row.addWidget(button, 0, Qt.AlignmentFlag.AlignBottom)
    return box


def in_a_row(*buttons: QPushButton) -> QWidget:
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    for button in buttons:
        row.addWidget(button)
    return box
