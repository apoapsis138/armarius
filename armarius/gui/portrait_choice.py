"""Choosing a picture to keep as a portrait, or taking away the one there is."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QFileDialog

from .. import port
from ..port import Act, Told
from .form_window import FormWindow
from .fresh_copies import to_send
from .pictures import why_not_drawn

if TYPE_CHECKING:
    from .window import MainWindow


def change_portrait(
    window: MainWindow,
    edits: port.PortraitEdits,
    ask_act: Callable[[Act], object],
    tell: Callable[[Told], None],
) -> None:
    """Ask for a picture and have it kept as a portrait. For one who has a
    portrait already, ask first, as they may want none."""
    if edits.another is not None:
        prompt = edits.another.yes_request()
        box = FormWindow[bool, bool](
            prompt,
            lambda: prompt,
            lambda agreed: agreed,
            window.palette_,
            window,
            window.ask,
        )
        box.offer("Remove", False)
        window.ask(box)
        if not box.outcome:
            if box.outcome is not None:
                ask_act(edits.act(None))
            return
    folder = Path.home() / "Pictures"
    start = folder if folder.is_dir() else folder.parent
    kinds = "PNG files (*.png *.jpg *.jpeg *.webp)"
    chosen = QFileDialog.getOpenFileName(window, edits.choosing, str(start), kinds)
    if not chosen[0]:
        return
    picture = port.read_picture(Path(chosen[0]), to_send=window.in_joined)
    if isinstance(picture, Told):
        tell(picture)
        return
    try:
        picture = to_send(picture) if window.in_joined else picture
        why = why_not_drawn(picture)
    except ValueError as error:
        why = str(error)
    if why:
        window.tell("Choose a portrait", f"{edits.keeps} {why}".strip())
    else:
        ask_act(edits.act(picture))
