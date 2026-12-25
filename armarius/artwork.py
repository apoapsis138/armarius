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
#: The Order of Hermes sigil as a picture.
SIGIL = ASSETS / "app" / "sigil.png"

#: What the app has an icon for.
Concept = Literal[
    "saga",
    "covenant",
    "character",
    "in_creation",
    "in_play",
    "worksheet",
    "abilities",
    "virtues_and_flaws",
    "spells",
    "manage",
    "edit",
]
#: Each app concept's Phosphor icon (assets/icons/<name>.svg).
ICON_NAMES: dict[Concept, str] = {
    "saga": "book-bookmark",
    "covenant": "castle-turret",
    "character": "person",
    "in_creation": "feather",
    "in_play": "seal-check",
    "worksheet": "clipboard-text",
    "abilities": "book-open",
    "virtues_and_flaws": "sparkle",
    "spells": "magic-wand",
    "manage": "archive",
    "edit": "pencil-simple",
}


def icon(concept: Concept) -> Path:
    """The file of the icon drawn beside a record of that kind."""
    return ASSETS / "icons" / f"{ICON_NAMES[concept]}.svg"


def art_symbol(art: str) -> Path:
    """The file of the symbol of the Technique or Form with that name."""
    return SYMBOLS / "arts" / f"{art}.svg"
