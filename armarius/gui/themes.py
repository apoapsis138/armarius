"""The desktop's themes: the palettes are in `style`, the themes by name
in `style.liveries`, the style sheet in `style.sheet`; which theme was
chosen last is the app's.
"""

from __future__ import annotations

from .. import settings
from ..style.palettes import (
    BURNISH,
    CROWNS_PIGMENTS,
    DRAFTING,
    DRAFTING_DARK,
    DRAWN,
    ENAMEL_PIGMENTS,
    GLASS_PIGMENTS,
    HOVER_WASH,
    IN_CREATION,
    MUREX,
    OPENING_CARD,
    PALETTES,
    PIGMENTS,
    SCENE_PIGMENTS,
    SCRIPTORUM,
    SCRIPTORUM_DARK,
    SKY_PIGMENTS,
    TINCTURES,
    WASH,
    WASH_PIGMENTS,
    WAX_PIGMENTS,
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
    "CROWNS_PIGMENTS",
    "DRAFTING",
    "DRAFTING_DARK",
    "DRAWN",
    "ENAMEL_PIGMENTS",
    "GLASS_PIGMENTS",
    "HOVER_WASH",
    "IN_CREATION",
    "MUREX",
    "OPENING_CARD",
    "PALETTES",
    "PIGMENTS",
    "SCENE_PIGMENTS",
    "SCRIPTORUM",
    "SCRIPTORUM_DARK",
    "SKY_PIGMENTS",
    "THEMES",
    "TINCTURES",
    "WASH",
    "WASH_PIGMENTS",
    "WAX_PIGMENTS",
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
#: (not "theme", the key of a second app that older versions had, which
#: older settings files may still hold).
THEME = "desktop_theme"
#: The settings key for whether the desktop is drawn dark (not "mode",
#: which is a record's In Creation or In Play).
DARK = "desktop_dark"


def saved_choice() -> tuple[Theme, bool]:
    """The theme chosen last on this computer (liveries.THEMES) and
    whether it was drawn dark, from one read of the settings.

    The theme is Scriptorum when none was saved, or the one saved is no
    longer offered; an old "Scriptorum Dark" is Scriptorum, dark. The
    brightness is as chosen, or for a settings file from before the
    choice, the brightness of the palette saved then (light on a fresh
    install)."""
    saved = settings.load_settings()
    found = theme_named(saved.get(THEME))
    theme = liveries.named(found.name) if found is not None else None
    dark = saved.get(DARK)
    if not isinstance(dark, bool):
        dark = found.dark if found is not None else False
    return (theme if theme is not None else THEMES[0]), dark


def remember_theme(theme: Theme, dark: bool) -> None:
    """Keep `theme`, by its name, and the brightness `dark` as the ones
    the desktop opens in."""
    settings.update_settings(**{THEME: theme.name, DARK: dark})
