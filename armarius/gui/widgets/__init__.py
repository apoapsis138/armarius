"""The desktop sheet's building blocks. Many take their colours from the
palette they are made with, so a page is drawn again when the theme changes.
"""

from .codex import Codex
from .frame import (
    COMPACT_BELOW,
    chapter_of,
    codex_of,
    prepare_codex,
    scroll_area_of,
    set_page_compact,
)
from .inspector import (
    INSPECTOR_FOLDED,
    Inspect,
    Inspector,
    Symbol,
    printed_citation,
    summary_markup,
)
from .layouts import (
    FlowBlock,
    FlowLayout,
    WrapBeforeCut,
    button_row,
    chip_row,
    clear_layout,
    discard,
    relight_chips,
    rule,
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
    "RowChooser",
    "Symbol",
    "WrapBeforeCut",
    "button_row",
    "chapter_of",
    "chip_row",
    "clear_layout",
    "codex_of",
    "discard",
    "offer_rows",
    "prepare_codex",
    "printed_citation",
    "relight_chips",
    "row_chooser",
    "rule",
    "scroll_area_of",
    "set_page_compact",
    "summary_markup",
]
