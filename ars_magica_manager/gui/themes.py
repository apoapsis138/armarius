"""The desktop's themes: the palettes are in `style`, the themes by name
in `style.liveries`, the style sheet in `style.sheet`; which theme was
chosen last is the app's.
"""

from __future__ import annotations

from .. import settings
from ..style.palettes import (
    BURNISH,
    DRAFTING,
    DRAFTING_DARK,
    DRAWN,
    HOVER_WASH,
    IN_CREATION,
    MUREX,
    OPENING_CARD,
    PALETTES,
    PIGMENTS,
    SCRIPTORUM,
    SCRIPTORUM_DARK,
    SEASON_PIGMENTS,
    TINCTURES,
    WASH,
    Palette,
    for_mode,
    murex,
    opening_card,
    theme_named,
    wash_style,
)
from .style import liveries
from .style.liveries import THEMES, Theme
from .style.sheet import style_sheet

#: What the app's other modules take from style through here.
__all__ = [
    "BURNISH",
    "DRAFTING",
    "DRAFTING_DARK",
    "DRAWN",
    "HOVER_WASH",
    "IN_CREATION",
    "MUREX",
    "OPENING_CARD",
    "PALETTES",
    "PIGMENTS",
    "SCRIPTORUM",
    "SCRIPTORUM_DARK",
    "SEASON_PIGMENTS",
    "THEMES",
    "TINCTURES",
    "WASH",
    "Palette",
    "Theme",
    "for_mode",
    "liveries",
    "murex",
    "opening_card",
    "style_sheet",
    "wash_style",
]

#: The settings key the desktop's theme is remembered under, by its name
#: (not "theme", which older versions kept for the terminal app).
THEME = "desktop_theme"
#: The settings key for whether the desktop is drawn dark (not "mode",
#: which is a record's In Creation or In Play).
DARK = "desktop_dark"


def _saved() -> tuple[str, bool] | None:
    """The theme saved last and its palette's brightness, reading an old
    "Scriptorum Dark" as Scriptorum, dark; None when none is."""
    return theme_named(settings.load_settings().get(THEME))


def saved_theme() -> Theme:
    """The theme chosen last on this computer (liveries.THEMES);
    Scriptorum when none was, or the one saved is no longer offered."""
    found = _saved()
    theme = liveries.named(found[0]) if found is not None else None
    return theme if theme is not None else THEMES[0]


def saved_dark() -> bool:
    """Whether the desktop was drawn dark last: as chosen, or for a
    settings file from before the choice, the brightness of the palette
    saved then (light on a fresh install)."""
    saved = settings.load_settings()
    dark = saved.get(DARK)
    if isinstance(dark, bool):
        return dark
    found = _saved()
    return found[1] if found is not None else False


def remember_theme(theme: Theme, dark: bool) -> None:
    """Keep `theme`, by its name, and the brightness `dark` as the ones
    the desktop opens in."""
    settings.update_settings(**{THEME: theme.name, DARK: dark})
