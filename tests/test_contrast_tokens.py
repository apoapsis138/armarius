"""The contrast tokens (style/palettes.py) stand out in every theme the
desktop offers (gui/style/liveries.THEMES), In Play and In Creation: the
words on each season's fill, the ink of a setting's value, the rule that
divides a page and a gauge's empty track. A theme added to the registry is
checked here with no change to this file."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

import math
from pathlib import Path

from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.figures import Dial
from ars_magica_manager.gui.style import liveries
from ars_magica_manager.gui.style.pieces import heading_ink, status_tint
from ars_magica_manager.gui.style.vellum import worst_ground
from ars_magica_manager.sheets import character as cs
from ars_magica_manager.style import palettes as pal

#: The page a token stands on: its theme's paper, texture and all.
PAPER = "paper"

#: (ink, ground, the contrast it keeps there): text at READABLE, a rule,
#: an edge or a track at VISIBLE (WCAG 2's text and non-text contrast).
PAIRS: tuple[tuple[str, str, float], ...] = (
    *((f"on-{fill}", fill, pal.READABLE) for fill in pal.SEASON_FILLS),
    ("text-accent", PAPER, pal.READABLE),
    ("text-accent", "surface", pal.READABLE),
    ("rule-strong", PAPER, pal.VISIBLE),
    ("rule-strong", "surface", pal.VISIBLE),
    ("track", PAPER, pal.VISIBLE),
    ("track", "surface", pal.VISIBLE),
)


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    pictures.register_fonts()
    return application


@pytest.mark.usefixtures("app")
def test_every_contrast_token_stands_out_in_every_theme() -> None:
    failing = []
    for theme in liveries.THEMES:
        for p in (theme.palette, theme.drafting):
            paper = worst_ground(theme.look.paper(p), p.dark)
            for ink, ground, bar in PAIRS:
                under = paper if ground == PAPER else p[ground]
                ratio = pal.contrast(p[ink], under)
                if ratio < bar:
                    failing.append(f"{p.name}: {ink} on {ground} {ratio:.2f} < {bar}")
    assert not failing, "\n".join(failing)


@pytest.mark.usefixtures("app")
def test_disabled_ink_is_faint_but_legible_and_below_the_label_in_every_theme() -> None:
    """A disabled button's words sit about 2.5:1 on the page: readable on
    the paper's worst patch and on a card or panel, plainly fainter than an
    enabled one's label."""
    failing = []
    for theme in liveries.THEMES:
        for p in (theme.palette, theme.drafting):
            worst = worst_ground(theme.look.paper(p), p.dark)
            plain = pal.contrast(p["disabled"], p["background"])
            for name, ground in (
                ("worst paper", worst),
                ("surface", p["surface"]),
                ("panel", p["panel"]),
            ):
                if not 2.0 <= pal.contrast(p["disabled"], ground):
                    failing.append(f"{p.name}: disabled on {name} below 2.0")
            if not 2.2 <= plain <= 3.0:
                failing.append(f"{p.name}: disabled on page {plain:.2f}, not ~2.5")
            if plain >= pal.contrast(p["label"], p["background"]):
                failing.append(f"{p.name}: disabled no fainter than label")
    assert not failing, "\n".join(failing)


#: The colours a status pill is drawn in (a condition's tone, a book's state).
STATUS_TONES = (
    "text-success",
    "text-warning",
    "text-error",
    "text-accent",
    "label",
    "accent",
    "dim",
)


@pytest.mark.usefixtures("app")
def test_a_chosen_chip_and_a_status_pill_read_in_every_theme() -> None:
    """A chosen filter chip's words on its heading-ink fill, and a status
    pill's words on its soft tint, read at 4.5:1."""
    failing = []
    for theme in liveries.THEMES:
        for p in (theme.palette, theme.drafting):
            chosen = pal.contrast(p["background"], heading_ink(p))
            if chosen < pal.READABLE:
                failing.append(f"{p.name}: chosen chip {chosen:.2f}")
            for tone in STATUS_TONES:
                ground, ink = status_tint(p[tone], p)
                if pal.contrast(ink, ground) < pal.READABLE:
                    failing.append(f"{p.name}: {tone} status pill")
    assert not failing, "\n".join(failing)


def test_every_palette_has_the_contrast_tokens() -> None:
    tokens = {
        "rule-strong",
        "track",
        "disabled",
        *(f"on-{fill}" for fill in pal.SEASON_FILLS),
    }
    for theme in liveries.THEMES:
        for p in (theme.palette, theme.drafting):
            assert tokens <= set(p.colours), (p.name, tokens - set(p.colours))


def _band(image: QImage, angle: float) -> int:
    """How many pixels deep the dial's arc is at `angle` (degrees
    counter-clockwise from three o'clock), counting out from the centre."""
    centre, under = (52, 44), image.pixelColor(1, 1)
    deep = 0
    for r in range(20, 37):
        x = centre[0] + round(r * math.cos(math.radians(angle)))
        y = centre[1] - round(r * math.sin(math.radians(angle)))
        pixel = image.pixelColor(x, y)
        if pal.contrast(pixel.name(), under.name()) > 1.3:
            deep += 1
    return deep


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("theme", ["Scriptorum", "Scriptorum Dark"])
def test_a_dials_fill_stands_apart_from_its_track_by_width(theme: str) -> None:
    """The empty track and the gauge's own colour sit near one lightness
    on a light page, so the fill is a band and the track a thin line."""
    named = liveries.named(theme)
    assert named is not None
    p = named.palette
    dial = Dial(cs.Dial(1, 5, 10, 10), "Warping", p["text-warning"], p)
    dial.shown = 0.5
    image = QImage(dial.size(), QImage.Format.Format_ARGB32)
    image.fill(QColor(p["background"]))
    dial.render(image)
    fill, track = _band(image, 180), _band(image, 0)
    assert track >= 1, "the track is drawn"
    assert fill >= 2 * track, (fill, track)


#: Where each token is drawn: a file and the words that draw with it.
DRAWN_WITH = {
    "gui/timeline.py": ('p[f"on-{fill}"]', 'p["rule-strong"]'),
    "gui/saga_settings.py": ('p["text-accent"]',),
    "gui/figures.py": ('p["track"]',),
    "gui/style/sheet.py": ('p["rule-strong"]', 'p["disabled"]'),
}


def test_the_pages_draw_with_the_contrast_tokens() -> None:
    root = Path(pal.__file__).parents[1]
    missing = [
        f"{name}: {words}"
        for name, needed in DRAWN_WITH.items()
        for words in needed
        if words not in (root / name).read_text(encoding="utf-8")
    ]
    assert not missing, missing
