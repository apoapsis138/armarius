"""Drawing the app to another shared scale, and the panel to its own."""

from __future__ import annotations

from collections.abc import Mapping

from armarius.gui import pictures
from armarius.gui.style.tokens import DATA
from armarius.gui.themes import Palette, style_sheet
from armarius.gui.window import MainWindow

from . import scale
from .panel import TweakerPanel

#: What takes the app's own font, for want of a rule in its style sheet.
_TYPED = f"""
    QTabWidget, QLineEdit, QComboBox QAbstractItemView {{
        font-family: "{DATA.face}"; font-size: {DATA.size}pt;
    }}
"""


class Dresser:
    def __init__(self, window: MainWindow, panel: TweakerPanel) -> None:
        self._window, self._panel = window, panel
        self._values: Mapping[str, float] = {}
        #: The theme the panel has a style sheet of its own in, if it has one.
        self._own: Palette | None = None

    def dress(self, values: Mapping[str, float], p: Palette) -> None:
        """Draw the app, in the theme `p`, with `values` for the shared values
        they name and its own for the rest."""
        if values and p != self._own:
            self._keep_panel()
            self._own = p
        elif not values and self._own is not None:
            self._panel.setStyleSheet("")
            self._own = None
        if values != self._values:
            # Kept first, so that going back is asked for even if this fails.
            self._values = values
            scale.put(values)
            # A closed window has no saga left to draw.
            if self._window.isVisible():
                self._window.dress()
                self._window.help.redraw(anew=True)
                self._window.redraw_in_place()
                # Dressing the app sets the ink of the panel's words too.
                self._panel.redraw_words()

    def _keep_panel(self) -> None:
        """Have the panel stay as it is, whatever the app's style sheet."""
        scale.put({})
        window = self._window
        sheet = style_sheet(
            window.theme.palette_for(window.dark, False), pictures.SERIF
        )
        scale.put(self._values)
        self._panel.setStyleSheet(sheet + _TYPED)
