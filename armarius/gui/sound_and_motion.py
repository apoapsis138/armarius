"""The part of Settings that turns the sounds, the season's weather and the
movements on or off. They are kept with this computer's own settings, never in
a saga."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QCheckBox, QVBoxLayout, QWidget

from . import motion, season_weather, sounds
from .style.pieces import heading as heading_font
from .style.pieces import serif, set_ink, text
from .style.sheet import repolish
from .style.tokens import HEADING, HINT, VALUE, XL, XS
from .themes import Palette

REDUCES = "Skips the season dial and weather. Follows Windows until you change it."


def _turn_sounds(on: bool) -> None:
    sounds.set_enabled(on)
    sounds.play("page")


class SoundAndMotionPart(QWidget):
    """`failed` is told of a choice that can't be written, and its box goes back
    to what is kept."""

    def __init__(self, p: Palette, failed: Callable[[OSError], None]) -> None:
        super().__init__()
        self._failed = failed
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(XS)
        self._heading = text("Sound and motion", p["heading"], heading_font(HEADING, p))
        self._column.addWidget(self._heading)
        self.sounds = self._box("Sounds", sounds.enabled, _turn_sounds)
        self.motion = self._box("Reduce motion", motion.reduced, motion.set_reduced)
        self.motion.setAccessibleDescription(REDUCES)
        self._note = text(REDUCES, p["label"], serif(HINT, italic=True))
        self._note.setContentsMargins(XL, 0, 0, 0)
        self._column.addWidget(self._note)
        self.weather = self._box(
            "Season weather", season_weather.shown, season_weather.set_shown
        )

    def _box(
        self, label: str, kept: Callable[[], bool], keep: Callable[[bool], None]
    ) -> QCheckBox:
        box = QCheckBox(label)
        box.setFont(serif(VALUE))
        box.setChecked(kept())

        def turn(on: bool) -> None:
            try:
                keep(on)
            except OSError as error:
                with QSignalBlocker(box):
                    box.setChecked(kept())
                self._failed(error)

        box.toggled.connect(turn)
        self._column.addWidget(box)
        return box

    def set_palette(self, p: Palette) -> None:
        set_ink(self._heading, p["heading"])
        self._heading.setFont(heading_font(HEADING, p))
        set_ink(self._note, p["label"])
        for box in (self.sounds, self.motion, self.weather):
            repolish(box)
