"""The Troupe row at the foot of every rail (Codex.pin): the Pin The
Troupe setting, on unless turned off. Off, the rails are as they were:
The Troupe the saga page's first chapter, and no row anywhere else."""

from __future__ import annotations

from .. import settings

#: The row's words, and the saga page's chapter it stands for there.
TROUPE = "The Troupe"
#: Its icon (artwork.ICON_NAMES), the chapter's own.
ICON = "troupe"


def pinned() -> bool:
    """Whether the Pin The Troupe setting is on (it is unless turned off)."""
    return settings.load_settings().get("pin_troupe", True) is not False


def set_pinned(on: bool) -> None:
    """Turn the Pin The Troupe setting on or off, and remember it."""
    settings.update_settings(pin_troupe=on)
