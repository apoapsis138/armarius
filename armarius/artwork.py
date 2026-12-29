"""The app's artwork by what it stands for, so no screen names an image file.

Every SVG is one colour, drawn in currentColor, for the desktop to tint to
its theme.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

ASSETS = Path(__file__).resolve().parent / "assets"
#: Atlas Games's Technique, Form and House symbols (NOTICE.md).
SYMBOLS = ASSETS / "symbols"
#: Icons the app draws itself, after a Phosphor one.
DRAWN = ASSETS / "drawn"
#: Each House's symbol, by the House's catalog id. Guernicus's is the
#: Quaesitor's.
HOUSE_SYMBOLS = {
    f"house_{'guernicus' if path.stem == 'quaesitor' else path.stem}": path
    for path in (SYMBOLS / "houses").glob("*.svg")
}
#: Each House's borderless sign (without its stone tile or frame), by the
#: House's catalog id, for watermarks and chapter tailpieces.
HOUSE_SIGNS = {
    f"house_{'guernicus' if path.stem == 'quaesitor' else path.stem}": path
    for path in (SYMBOLS / "signs").glob("*.svg")
}
#: The Order of Hermes sigil as a picture.
SIGIL = ASSETS / "app" / "sigil.png"

#: What the app has an icon for.
Concept = Literal[
    "saga",
    "troupe",
    "covenant",
    "character",
    "in_creation",
    "in_play",
    "worksheet",
    "read_in_full",
    "abilities",
    "virtues_and_flaws",
    "spells",
    "tradition",
    "secrets",
    "manage",
    "add",
    "join",
    "edit",
    "delete",
    "open",
    "export",
    "import",
    "help",
]
#: Each app concept's Phosphor icon (assets/icons/<name>.svg).
ICON_NAMES: dict[Concept, str] = {
    "saga": "book-bookmark",
    "troupe": "star",
    "covenant": "castle-turret",
    "character": "person",
    "in_creation": "feather",
    "in_play": "seal-check",
    "worksheet": "clipboard-text",
    "read_in_full": "scroll",
    "abilities": "book-open",
    "virtues_and_flaws": "sparkle",
    "spells": "magic-wand",
    "tradition": "moon-stars",
    "secrets": "keyhole",
    "manage": "archive",
    "add": "plus",
    "join": "door-open",
    "edit": "pencil-simple",
    "delete": "trash",
    "open": "book-open",
    "export": "export",
    "import": "file-arrow-down",
    "help": "question",
}


def icon(concept: Concept) -> Path:
    """The file of the icon drawn beside a record of that kind."""
    return ASSETS / "icons" / f"{ICON_NAMES[concept]}.svg"


def art_symbol(art: str) -> Path:
    """The file of the symbol of the Technique or Form with that name."""
    return SYMBOLS / "arts" / f"{art}.svg"
