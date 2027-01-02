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


def _house_svgs(folder: Path) -> dict[str, Path]:
    return {
        f"house_{'guernicus' if path.stem == 'quaesitor' else path.stem}": path
        for path in folder.glob("*.svg")
    }


#: Each House's symbol, by the House's catalog id. Guernicus's is the
#: Quaesitor's.
HOUSE_SYMBOLS = _house_svgs(SYMBOLS / "houses")
#: Each House's borderless sign (without its stone tile or frame), by the
#: House's catalog id, for watermarks and chapter tailpieces.
HOUSE_SIGNS = _house_svgs(SYMBOLS / "signs")
#: The Order of Hermes sigil as a picture.
SIGIL = ASSETS / "app" / "sigil.png"
#: The desktop's sounds (credited in NOTICE.md), by cue.
SOUNDS: dict[str, Path] = {
    path.stem: path for path in (ASSETS / "sounds").glob("*.wav")
}
#: Pre-rendered illuminated "A" app icon sizes.
APP_ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)
APP_ICONS: dict[int, Path] = {
    size: ASSETS / "app" / f"icon-{size}.png" for size in APP_ICON_SIZES
}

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
    "inventory",
    "manage",
    "players",
    "new",
    "history",
    "update",
    "add",
    "join",
    "edit",
    "delete",
    "refuse",
    "give",
    "open",
    "export",
    "import",
    "help",
    "d10",
    "calendar",
    "hourglass",
    "sun",
    "moon",
    "before",
    "after",
    "laboratory",
    "study",
    "writing",
    "work",
    "adventure",
    "recovery",
    "other",
]
#: Each app concept's icon: a Phosphor one (assets/icons/<name>.svg), or one
#: of the app's own (DRAWN) for those in DRAWN_CONCEPTS.
DRAWN_CONCEPTS: frozenset[Concept] = frozenset({"d10"})
ICON_NAMES: dict[Concept, str] = {
    "d10": "d10",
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
    "inventory": "sword",
    "manage": "archive",
    "players": "users-three",
    "new": "file-plus",
    "history": "feather",
    "update": "file-arrow-down",
    "add": "plus",
    "join": "door-open",
    "edit": "pencil-simple",
    "delete": "trash",
    "refuse": "x",
    "give": "hand-arrow-up",
    "open": "book-open",
    "export": "export",
    "import": "file-arrow-down",
    "help": "question",
    "calendar": "calendar",
    "hourglass": "hourglass-medium",
    "sun": "sun-fill",
    "moon": "moon-fill",
    "before": "caret-left",
    "after": "caret-right",
    "laboratory": "flask",
    "study": "book-open",
    "writing": "feather",
    "work": "hand-coins",
    "adventure": "sword",
    "recovery": "moon-stars",
    "other": "dots-three",
}


def icon(concept: Concept) -> Path:
    """The file of the icon drawn beside a record of that kind."""
    folder = DRAWN if concept in DRAWN_CONCEPTS else ASSETS / "icons"
    return folder / f"{ICON_NAMES[concept]}.svg"


def art_symbol(art: str) -> Path:
    """The file of the symbol of the Technique or Form with that name."""
    return SYMBOLS / "arts" / f"{art}.svg"
