"""The desktop sheet's building blocks. Many take their colours from the
palette they are made with, so a page is drawn again when the theme changes.

Heavy record-page widgets (`Codex`, `Inspector`, `rows`) load lazily on first
attribute access so opening the Saga shelf does not import them.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..places import Place, focused, has_focus, refocus, typing_in_a_field
from .frame import (
    COMPACT_BELOW,
    chapter_of,
    codex_of,
    focus_rail,
    prepare_codex,
    scroll_area_of,
    scroll_to,
    scrolled,
    set_page_compact,
)
from .layouts import (
    FlowBlock,
    FlowLayout,
    WrapBeforeCut,
    button_row,
    chip_row,
    choice_chips,
    clear_layout,
    discard,
    relight_chips,
    rule,
)

if TYPE_CHECKING:
    from .codex import Codex
    from .inspector import (
        INSPECTOR_FOLDED,
        Inspect,
        Inspector,
        Symbol,
        summary_markup,
    )
    from .rows import RowChooser, offer_rows, row_chooser

__all__ = [
    "COMPACT_BELOW",
    "INSPECTOR_FOLDED",
    "Codex",
    "FlowBlock",
    "FlowLayout",
    "Inspect",
    "Inspector",
    "Place",
    "RowChooser",
    "Symbol",
    "WrapBeforeCut",
    "button_row",
    "chapter_of",
    "chip_row",
    "choice_chips",
    "clear_layout",
    "codex_of",
    "discard",
    "focus_rail",
    "focused",
    "has_focus",
    "offer_rows",
    "prepare_codex",
    "refocus",
    "relight_chips",
    "row_chooser",
    "rule",
    "scroll_area_of",
    "scroll_to",
    "scrolled",
    "set_page_compact",
    "summary_markup",
    "typing_in_a_field",
]

_CODEX_NAMES = frozenset({"Codex"})
_INSPECTOR_NAMES = frozenset(
    {"INSPECTOR_FOLDED", "Inspect", "Inspector", "Symbol", "summary_markup"}
)
_ROW_NAMES = frozenset({"RowChooser", "offer_rows", "row_chooser"})


def __getattr__(name: str) -> object:
    if name in _CODEX_NAMES:
        # start-up: load Codex only when a record page needs it.
        from . import codex

        return getattr(codex, name)
    if name in _INSPECTOR_NAMES:
        # start-up: load Inspector only when a record page needs it.
        from . import inspector

        return getattr(inspector, name)
    if name in _ROW_NAMES:
        # start-up: load row chooser helpers only when a record page needs them.
        from . import rows

        return getattr(rows, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
