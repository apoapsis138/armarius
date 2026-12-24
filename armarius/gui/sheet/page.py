"""The page itself: a sheet's parts, in the order they are read."""

from __future__ import annotations

from PySide6.QtWidgets import QScrollArea

from ...artwork import Concept
from ...port import SheetView
from ..cards import page_header
from ..style.pieces import scrolling_page
from ..themes import Palette
from .acts import Ask
from .creation import creation_part
from .sections import section_part


def sheet_page(sheet: SheetView, p: Palette, concept: Concept, ask: Ask) -> QScrollArea:
    """The sheet's sections one under another, with how its creation stands
    above them; `concept` picks the icon beside the sheet's name. Each act the
    sheet holds is a button that has `ask` ask its form."""
    parts = [page_header(sheet.name, sheet.subtitle, p, concept)]
    if sheet.creation is not None:
        parts += creation_part(sheet.creation, p, ask)
    for section in sheet.sections:
        parts += section_part(section, p)
    return scrolling_page(p, *parts)
