"""The trail across the top of the window: a crumb for each page, the one on
show last."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QHBoxLayout, QPushButton

from . import widgets
from .style.pieces import text
from .themes import Palette


def draw_trail(
    crumbs: QHBoxLayout, names: list[str], p: Palette, up_to: Callable[[int], None]
) -> None:
    """Put `names` on `crumbs`; a click on a page above the one on show goes
    `up_to` it."""
    widgets.clear_layout(crumbs)
    for at, name in enumerate(names):
        if at:
            crumbs.addWidget(text("›", p["label"]))
        crumb = QPushButton(name)
        crumb.setObjectName("crumb")
        crumb.setFlat(True)
        crumb.setEnabled(at < len(names) - 1)
        crumb.clicked.connect(lambda _checked=False, at=at: up_to(at))
        crumbs.addWidget(crumb)
