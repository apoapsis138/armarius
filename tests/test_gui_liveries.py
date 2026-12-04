"""The desktop's House themes (gui/style/liveries.py, families.py and the
colours in style/palettes.py): text stays readable on every theme's
texture, meaningful colours keep their hues, each House theme has its own
In Creation twin, and every family's form paints."""

from __future__ import annotations

import colorsys
import random
import statistics
from collections.abc import Callable

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QPoint, QPointF, QRectF
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QPainter,
    QPainterPath,
    QRegion,
)
from PySide6.QtWidgets import QApplication, QWidget

from ars_magica_manager import artwork
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.style import (
    families,
    gilding,
    liveries,
    pieces,
)
from ars_magica_manager.gui.style.families import DIALOG, PLAIN, WINDOW
from ars_magica_manager.gui.style.vellum import TILE, laid_paper, worst_ground
from ars_magica_manager.style import fonts
from ars_magica_manager.style import palettes as pal


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    pictures.register_fonts()
    return application


def _pages() -> list[tuple[liveries.Theme, pal.Palette]]:
    """Every palette of every theme: light and dark, In Play and In
    Creation."""
    return [(t, p) for t in liveries.THEMES for p in t.palettes]


#: The Houses whose heading and accent were drawn closer than LIGHTNESS_APART
#: before the rule, in their own mood's palette, which is kept as it is.
CLOSER_IN_OWN_MOOD = {"Bonisagus", "Mercere", "Bjornaer", "Criamon"}
#: How far apart in CIE L* a House's heading and accent stand, so the two
#: are told apart by lightness and never by hue alone.
LIGHTNESS_APART = 30


def _l_star(colour: str) -> float:
    """`colour`'s CIE L*, 0 for black to 100 for white."""
    y = pal.luminance(colour)
    return 116 * y ** (1 / 3) - 16 if y > 216 / 24389 else y * 24389 / 27


def test_every_theme_has_a_light_and_a_dark_palette_each_with_its_twin() -> None:
    for theme in liveries.THEMES:
        for dark in (False, True):
            p = theme.palette_for(dark)
            twin = theme.palette_for(dark, in_creation=True)
            assert twin.ruled and not p.ruled and twin.dark == p.dark, theme.name
            assert liveries.of_palette(p) is liveries.of_palette(twin) is theme
        assert not theme.palette_for(False).dark, theme.name
        assert theme.palette_for(True).dark, theme.name


def test_a_houses_heading_and_accent_stand_apart_in_lightness() -> None:
    close = []
    for theme in liveries.THEMES[1:]:
        for p in theme.palettes:
            if p.dark == theme.own_dark and theme.name in CLOSER_IN_OWN_MOOD:
                continue
            gap = abs(_l_star(p["heading"]) - _l_star(p["accent"]))
            if gap < LIGHTNESS_APART:
                close.append(f"{p.name}: {gap:.1f}")
    assert not close, close


def test_a_houses_other_half_swaps_which_of_its_colours_is_lighter() -> None:
    """The House at the other time of day: its heading and accent keep
    their hues, and whichever is lighter in one brightness is the darker in
    the other."""
    for theme in liveries.THEMES[1:]:
        light, dark = theme.palette_for(False), theme.palette_for(True)
        for key in ("heading", "accent"):
            assert _hue_gap(light[key], dark[key]) < 0.05, (theme.name, key)
        lighter = [_l_star(p["heading"]) > _l_star(p["accent"]) for p in (light, dark)]
        assert lighter[0] != lighter[1], theme.name


def _texture_shown(look: families.Look, p: pal.Palette) -> float:
    """How far `look`'s texture moves `p`'s paper from the bare laid paper:
    the mean change in CIE L* over the tile."""
    paper, bare = look.paper(p), laid_paper(p)
    moved = [
        abs(
            _l_star(QColor(paper.pixel(x, y)).name())
            - _l_star(QColor(bare.pixel(x, y)).name())
        )
        for y in range(0, paper.height(), 4)
        for x in range(0, paper.width(), 4)
    ]
    return sum(moved) / len(moved)


@pytest.mark.usefixtures("app")
def test_a_light_houses_texture_still_shows_by_night() -> None:
    """The texture is the same in both brightnesses: a light House's marks
    are drawn so that its dark half shows them at least half as plainly."""
    faint = []
    for theme in liveries.THEMES[1:]:
        if theme.own_dark:
            continue
        light, dark = theme.palette_for(False), theme.palette_for(True)
        by_day, by_night = (_texture_shown(theme.look, p) for p in (light, dark))
        if by_night < by_day * 0.5:
            faint.append(f"{theme.name}: {by_night:.2f} of {by_day:.2f}")
    assert not faint, faint


def test_a_houses_other_half_shows_its_selection_on_every_ground() -> None:
    """A chosen row or selected text stands apart from the page, a card and
    a panel in a House's new half, not only by hue."""
    close = []
    for theme in liveries.THEMES[1:]:
        other = theme.palette_for(not theme.own_dark)
        for ground in ("background", "surface", "panel"):
            ratio = pal.contrast(other["selection"], other[ground])
            if ratio < 1.03:
                close.append(f"{other.name} on {ground}: {ratio:.3f}")
    assert not close, close


def _hue_gap(a: str, b: str) -> float:
    gap = abs(pal.hue(a) - pal.hue(b))
    return min(gap, 1 - gap)


@pytest.mark.usefixtures("app")
def test_text_stands_out_on_every_themes_paper() -> None:
    """Every text colour stands 4.5:1 against the darkest of each theme's
    paper (lightest on a dark page), texture and all, In Play and In
    Creation."""
    failing = []
    for theme, p in _pages():
        ground = worst_ground(theme.look.paper(p), p.dark)
        for key in pal.TEXT:
            ratio = pal.contrast(p[key], ground)
            if ratio < pal.READABLE:
                failing.append(f"{p.name} {key} {ratio:.2f}")
    assert not failing, failing


#: The Houses whose light half is drawn from their dark mood.
DRAWN_BY_DAY = [theme.name for theme in liveries.THEMES if theme.own_dark]

#: Houses whose texture is dark on the dark page too: Flambeau's scorch,
#: with its glow under it.
DARK_BY_NIGHT = {"Flambeau"}


@pytest.mark.parametrize("house", DRAWN_BY_DAY)
def test_a_light_halfs_chosen_row_is_darker_than_its_card(house: str) -> None:
    """A chosen row's fill is told from a card's and the page's by
    lightness, not by its tint alone, In Play and In Creation."""
    theme = liveries.named(house)
    assert theme is not None
    for p in (theme.palette_for(False), theme.palette_for(False, in_creation=True)):
        assert pal.luminance(p["selection"]) < pal.luminance(p["surface"]), p.name
        assert pal.contrast(p["selection"], p["surface"]) >= 1.08, p.name
        assert pal.contrast(p["selection"], p["background"]) >= 1.15, p.name


@pytest.mark.parametrize("house", DRAWN_BY_DAY)
def test_a_light_half_gilds_paints_and_opens_as_its_house_does(house: str) -> None:
    """The House's metal, illumination pigments and opening card are one
    set for both brightnesses."""
    theme = liveries.named(house)
    assert theme is not None
    own = theme.palette_for(theme.own_dark)
    for p in theme.palettes:
        assert pal.metal(p) == pal.metal(own), p.name
        assert pal.pigments(p) == pal.pigments(own), p.name
        assert pal.opening_card(p) == pal.opening_card(own), p.name


def _marks(theme: liveries.Theme, p: pal.Palette) -> tuple[int, int]:
    """How many sampled pixels of `theme`'s texture on `p`'s plain page
    show darker and lighter than the page."""
    image = QImage(256, 256, QImage.Format.Format_RGB32)
    image.fill(QColor(p["background"]))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    theme.look.texture(painter, p, 1.0)
    painter.end()
    darker = lighter = 0
    for x in range(0, 256, 2):
        for y in range(0, 256, 2):
            colour = image.pixelColor(x, y).name()
            if pal.contrast(colour, p["background"]) > 1.04:
                if pal.luminance(colour) < pal.luminance(p["background"]):
                    darker += 1
                else:
                    lighter += 1
    return darker, lighter


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("house", DRAWN_BY_DAY)
def test_a_dark_houses_texture_shows_on_its_light_page_in_shade(house: str) -> None:
    """Flagstones, loops, leaves, dents, rain, scorch and scraped script are
    pale marks on the dark page and dark ones on the light page, so the
    texture shows in either. Flambeau's scorch is dark on both: by night
    it glows under it."""
    theme = liveries.named(house)
    assert theme is not None
    darker, lighter = _marks(theme, theme.palette_for(False))
    assert darker > 100 and lighter == 0, (darker, lighter)
    darker, lighter = _marks(theme, theme.palette_for(True))
    assert lighter > 100, (darker, lighter)
    assert darker == 0 or house in DARK_BY_NIGHT, (darker, lighter)


def _edges(
    look: families.Look, p: pal.Palette, width: int = 480, height: int = 320
) -> QImage:
    """`p`'s plain page painted with only `look`'s shade toward its edges."""
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor(p["background"]))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    look.paint_edges(painter, QRectF(0, 0, width, height), p)
    painter.end()
    return image


@pytest.mark.usefixtures("app")
def test_flambeau_by_day_is_charred_at_its_edges_and_clean_inside() -> None:
    """The pale parchment has been near the fire: along every edge it is
    charred dark, browning inward, while the middle, where text sits, is
    as any page's. By night the edges shade as any House's do."""
    flambeau = liveries.named("Flambeau")
    assert flambeau is not None
    light = flambeau.palette_for(False)
    image = _edges(flambeau.look, light)
    plain = _edges(families.Look(), light)
    middle = image.pixelColor(240, 160).name()
    assert pal.contrast(middle, plain.pixelColor(240, 160).name()) < 1.02
    for x, y in ((240, 1), (240, 318), (1, 160), (478, 160)):
        edge = image.pixelColor(x, y).name()
        assert pal.contrast(edge, light["background"]) >= 2.0, (x, y, edge)
        assert pal.luminance(edge) < pal.luminance(plain.pixelColor(x, y).name())
    # The char is gone 10 px in, above the top bar's crumbs and a dialog's
    # title, all the way round.
    w, h = image.width(), image.height()
    inside = [(x, y) for x in range(10, w - 10) for y in (10, h - 11)]
    inside += [(x, y) for y in range(10, h - 10) for x in (10, w - 11)]
    for x, y in inside:
        here, bare = image.pixelColor(x, y).name(), plain.pixelColor(x, y).name()
        assert pal.contrast(here, bare) < 1.03, (x, y)
    dark = flambeau.palette_for(True)
    assert _edges(flambeau.look, dark) == _edges(families.Look(), dark)


@pytest.mark.usefixtures("app")
def test_flambeau_by_days_charred_edges_stay_put_as_the_page_grows() -> None:
    """A burn is where it was when the window is made larger: the top and
    left edges keep their char, so a resize does not shuffle it."""
    flambeau = liveries.named("Flambeau")
    assert flambeau is not None
    light = flambeau.palette_for(False)

    def char(width: int, height: int) -> list[int]:
        """How much darker the char makes the top and left edges than a
        page with only the shade every House has (which grows with it)."""
        burnt = _edges(flambeau.look, light, width, height)
        plain = _edges(families.Look(), light, width, height)
        spots = [(x, 3) for x in range(0, 400, 3)] + [(3, y) for y in range(0, 240, 3)]
        return [
            plain.pixelColor(x, y).lightness() - burnt.pixelColor(x, y).lightness()
            for x, y in spots
        ]

    small, large = char(480, 320), char(640, 400)
    assert max(abs(a - b) for a, b in zip(small, large, strict=True)) <= 3


@pytest.mark.usefixtures("app")
def test_flambeau_by_day_draws_its_char_once_per_page_size(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The charred edges are drawn once for a page's size and palette, then
    reused on every repaint (as the paper's tile is)."""
    flambeau = liveries.named("Flambeau")
    assert flambeau is not None
    light = flambeau.palette_for(False)
    _edges(flambeau.look, light, 300, 200)
    made: list[object] = []
    real = families.QRadialGradient
    monkeypatch.setattr(
        families, "QRadialGradient", lambda *a: made.append(a) or real(*a)
    )
    _edges(flambeau.look, light, 300, 200)
    # Only the base shade toward the edges, made on every paint.
    assert len(made) == 1


@pytest.mark.usefixtures("app")
def test_flambeau_keeps_each_pages_char_as_pages_of_other_sizes_paint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The main window, Settings and a dialog are each their own size: one
    painting does not throw away another's char, and only a few are kept."""
    look = families.Flambeau(None)
    light = pal.in_brightness("Flambeau", False)
    _edges(look, light, 300, 200)
    _edges(look, light, 420, 260)
    made: list[object] = []
    real = families.QRadialGradient
    monkeypatch.setattr(
        families, "QRadialGradient", lambda *a: made.append(a) or real(*a)
    )
    _edges(look, light, 300, 200)
    _edges(look, light, 420, 260)
    assert len(made) == 2  # the base shade, once per paint
    monkeypatch.setattr(families, "QRadialGradient", real)
    for width in range(100, 100 + 4 * families.CHARS_KEPT, 4):
        _edges(look, light, width, 120)
    assert len(look._char) <= families.CHARS_KEPT


@pytest.mark.usefixtures("app")
def test_flambeau_chars_a_high_density_page_at_its_own_pixels() -> None:
    """On a screen at twice the density the char is drawn at twice the
    pixels, not drawn small and stretched."""
    look = families.Flambeau(None)
    light = pal.in_brightness("Flambeau", False)
    image = QImage(600, 400, QImage.Format.Format_RGB32)
    image.setDevicePixelRatio(2.0)
    image.fill(QColor(light["background"]))
    painter = QPainter(image)
    look.paint_edges(painter, QRectF(0, 0, 300, 200), light)
    painter.end()
    [drawn] = look._char.values()
    assert drawn.devicePixelRatio() == 2.0
    assert (drawn.width(), drawn.height()) == (600, 400)


class _Blots(families.Bonisagus):
    """A House whose texture would bury the text: ink blots everywhere."""

    def texture(self, painter: QPainter, p: pal.Palette, strength: float) -> None:
        painter.fillRect(QRectF(0, 0, 256, 512), QColor(0, 0, 0, round(230 * strength)))


@pytest.mark.usefixtures("app")
def test_a_texture_that_buries_the_text_is_drawn_fainter_behind_it() -> None:
    look = _Blots(None)
    p = pal.BONISAGUS
    full = QImage(512, 512, QImage.Format.Format_RGB32)
    full.fill(QColor(p["background"]))
    painter = QPainter(full)
    look.texture(painter, p, 1.0)
    painter.end()
    assert not families.readable(full, p)
    assert families.readable(look.paper(p), p)


def test_house_themes_keep_the_meaningful_colours_hues() -> None:
    """Light and dark, a House's meaningful colours are its base's hues."""
    for theme in liveries.THEMES[1:]:
        for p in (theme.palette_for(False), theme.palette_for(True)):
            base = pal.SCRIPTORUM_DARK if p.dark else pal.SCRIPTORUM
            for key in pal.MEANINGFUL:
                assert _hue_gap(p[key], base[key]) < 0.02, (p.name, key)
                # Retuned only for contrast: never less readable than before.
                before = pal.contrast(base[key], base["background"])
                assert pal.contrast(p[key], p["background"]) >= min(before, 4.5) - 0.05


#: How far in CIE L* Tremere's light page stands below Scriptorum's pale
#: drafting paper: a grey stone, not a pale sheet.
STONE_BELOW_PAPER = 3


def test_tremere_by_day_is_a_grey_stone_leaning_blue() -> None:
    """Tremere's light page is a grey stone with a slight blue lean, a step
    darker than Scriptorum's drafting paper, and its own In Creation twin
    leans away from the blue."""
    page = QColor(pal.TREMERE_LIGHT["background"])
    assert 0.55 < page.hslHueF() < 0.65 and page.hslSaturationF() < 0.15, page.name()
    gap = _l_star(pal.DRAFTING["background"]) - _l_star(page.name())
    assert gap >= STONE_BELOW_PAPER, page.name()
    twin = pal.for_mode(pal.TREMERE_LIGHT, True)
    assert _hue_gap(twin["background"], page.name()) > 0.05, twin["background"]


@pytest.mark.parametrize("in_creation", [False, True])
def test_tremere_by_days_rust_reads_on_its_stone(in_creation: bool) -> None:
    """Tremere's light rust stands on its grey stone: `text-accent` as text
    on the page, a card, a panel and a chosen row, and `accent` as a mark on
    the page and a card, In Play and In Creation."""
    p = pal.for_mode(pal.TREMERE_LIGHT, in_creation)
    failing = []
    for ground in ("background", "surface", "panel", "selection"):
        ratio = pal.contrast(p["text-accent"], p[ground])
        if ratio < pal.READABLE:
            failing.append(f"text-accent on {ground}: {ratio:.2f}")
    for ground in ("background", "surface"):
        ratio = pal.contrast(p["accent"], p[ground])
        if ratio < pal.VISIBLE:
            failing.append(f"accent on {ground}: {ratio:.2f}")
    assert not failing, failing


def test_each_house_theme_has_its_own_cooled_and_ruled_twin() -> None:
    for theme in liveries.THEMES:
        for dark in (False, True):
            p = theme.palette_for(dark)
            twin = theme.palette_for(dark, in_creation=True)
            assert twin.ruled and twin.dark == p.dark
            assert twin.name == f"{p.name} Drafting"
            assert pal.for_mode(p, True) is twin
            # The text, headings and meaningful colours are the theme's own.
            for key in ("foreground", "heading", "accent", *pal.MEANINGFUL):
                assert twin[key] == p[key], (twin.name, key)
            assert twin["background"] != p["background"]


def test_the_registry_lists_one_scriptorum_first_and_every_house_by_family() -> None:
    names = [theme.name for theme in liveries.THEMES]
    assert names[0] == "Scriptorum"
    assert len(names) == len(set(names)) == 14
    assert not liveries.THEMES[0].own_dark
    for theme in liveries.THEMES[1:]:
        assert theme.group in liveries.GROUPS[1:]
        assert theme.mark is not None and theme.mark.exists()
        # Its own palette, named as the theme, is the one its mood was
        # designed in.
        own = theme.palette_for(theme.own_dark)
        assert own in pal.HOUSES and own.name == theme.name
    bonisagus = liveries.named("Bonisagus")
    assert bonisagus is not None and bonisagus.group == liveries.TRUE_LINEAGES
    assert not bonisagus.own_dark
    assert liveries.named("Nobody") is None


def test_each_family_sets_headings_in_its_own_type() -> None:
    assert families.Look.heading_family == fonts.SERIF
    assert families.TrueLineage.heading_family == fonts.INSCRIPTION
    assert families.MysteryCult.heading_family == fonts.DISPLAY
    # A Societas keeps blackletter for big titles only; its section
    # headings are the book face's small capitals in the heading colour.
    assert families.Societas.title_family == fonts.TITLE
    assert families.Societas.heading_family == fonts.SERIF
    assert families.Societas.always_small_caps
    assert families.Societas.heading_ink == "heading"


@pytest.mark.usefixtures("app")
def test_a_societas_section_heading_is_small_caps_and_its_title_blackletter() -> None:
    p = pal.TYTALUS
    heading = pieces.heading(14, p)
    assert heading.family() == fonts.SERIF
    assert heading.capitalization() == heading.Capitalization.SmallCaps
    assert pieces.title(17, p).family() == fonts.TITLE
    assert pieces.heading_ink(p) == p["heading"]
    assert pieces.heading_ink(pal.SCRIPTORUM) == pal.SCRIPTORUM["foreground"]


def _simulated_luminance(colour: str, matrix: tuple[tuple[float, ...], ...]) -> float:
    """`colour`'s luminance as an eye with that red-green deficiency
    sees it (Machado, Oliveira and Fernandes 2009, severity 1)."""

    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    rgb = [lin(int(colour[i : i + 2], 16) / 255) for i in (1, 3, 5)]
    seen = [
        max(0.0, min(1.0, sum(m * c for m, c in zip(row, rgb, strict=True))))
        for row in matrix
    ]
    return 0.2126 * seen[0] + 0.7152 * seen[1] + 0.0722 * seen[2]


def test_tytalus_violet_and_green_part_by_lightness_for_red_green_blindness() -> None:
    """Buliste's amethyst (headings, seal) is far lighter than Harpax's
    verdigris (frame, rules) by night and far darker by day, so the
    rivalry reads by value alone."""
    deuteranopia = (
        (0.367322, 0.860646, -0.227968),
        (0.280085, 0.672501, 0.047413),
        (-0.011820, 0.042940, 0.968881),
    )
    protanopia = (
        (0.152286, 1.052583, -0.204868),
        (0.114503, 0.786281, 0.099216),
        (-0.003882, -0.048116, 1.051998),
    )
    for p in (pal.TYTALUS, pal.TYTALUS_LIGHT):
        for matrix in (deuteranopia, protanopia):
            darker, lighter = sorted(
                _simulated_luminance(p[key], matrix) for key in ("heading", "accent")
            )
            assert (lighter + 0.05) / (darker + 0.05) >= 3.0, p.name


def test_tytalus_by_night_is_the_same_sea_slate_as_by_day() -> None:
    """Tytalus's night page is the sea-washed slate of its day page,
    darkened: the same green-grey hue, not a separate blue-grey."""
    assert _hue_gap(pal.TYTALUS["background"], pal.TYTALUS_LIGHT["background"]) < 0.06


def _bank(p: pal.Palette, seed: int) -> QImage:
    """One of Tytalus's banks of sea mist, painted alone on a clear image."""
    image = QImage(800, 800, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    families._sea_mist(painter, QPointF(400, 400), random.Random(seed), p, 1.0)
    painter.end()
    return image


def _extent(image: QImage) -> tuple[int, int]:
    """The width and height of a mark painted at the centre of `image`,
    measured along its centre row and column."""
    side = image.width()
    xs = [x for x in range(side) if image.pixelColor(x, side // 2).alpha()]
    ys = [y for y in range(side) if image.pixelColor(side // 2, y).alpha()]
    return max(xs) - min(xs), max(ys) - min(ys)


@pytest.mark.usefixtures("app")
def test_tytalus_mist_drifts_in_long_pale_bands_by_night() -> None:
    """By night the sea mist drifts in long, flat, pale bands, as it reads
    by day, never the round dark and pale blobs that smudged the night page,
    and each stops well short of its own repeat a tile away, so the bands
    don't join into ruled stripes; by day its banks are as they were."""
    night = pal.TYTALUS
    for seed in range(8):
        image = _bank(night, seed)
        width, height = _extent(image)
        assert width >= 5 * height, seed
        assert width <= TILE - 100, seed
        # Pale, never a dark bank (read by lightness, since so faint a
        # pixel's channels round loosely).
        assert image.pixelColor(400, 400).lightnessF() > 0.5, seed
        width, height = _extent(_bank(pal.TYTALUS_LIGHT, seed))
        assert width < 4 * height, seed


#: Own-mood palettes the red-green check leaves out: Bonisagus's and
#: Criamon's were drawn closer before the rule (CLOSER_IN_OWN_MOOD), and
#: Tytalus's rivalry has its own test above.
_RED_GREEN_OWN_EXEMPT = {pal.BONISAGUS.name, pal.CRIAMON.name, pal.TYTALUS.name}


@pytest.mark.parametrize(
    "house",
    [
        p
        for theme, pair in pal.LIGHT_AND_DARK.items()
        if theme != pal.SCRIPTORUM.name
        for p in pair
        if p.name not in _RED_GREEN_OWN_EXEMPT
    ],
    ids=lambda p: p.name,
)
def test_a_houses_heading_and_accent_part_by_lightness_for_red_green_blindness(
    house: pal.Palette,
) -> None:
    """A House's two main colours (headings and seal; frame and rules) are
    apart in lightness as well as hue, for an eye that cannot tell red
    from green."""
    deuteranopia = (
        (0.367322, 0.860646, -0.227968),
        (0.280085, 0.672501, 0.047413),
        (-0.011820, 0.042940, 0.968881),
    )
    protanopia = (
        (0.152286, 1.052583, -0.204868),
        (0.114503, 0.786281, 0.099216),
        (-0.003882, -0.048116, 1.051998),
    )
    for matrix in (deuteranopia, protanopia):
        lights = sorted(
            _simulated_luminance(house[key], matrix) for key in ("heading", "accent")
        )
        assert (lights[1] + 0.05) / (lights[0] + 0.05) >= 2.0, house.name


def test_a_house_whose_accent_is_not_gold_gilds_in_its_own_metal() -> None:
    gold = {colour for _stop, colour in pal.BURNISH}
    for name in (
        "Tytalus",
        "Guernicus",
        "Mercere",
        "Tremere",
        "Bjornaer",
        "Merinita",
        "Verditius",
        "Ex Miscellanea",
        "Flambeau",
        "Jerbiton",
        "Diedne",
    ):
        theme = liveries.named(name)
        assert theme is not None
        for p in theme.palettes:
            assert not gold & {colour for _stop, colour in pal.metal(p)}, p.name
    assert pal.metal(pal.SCRIPTORUM) is pal.BURNISH
    assert pal.metal(pal.BONISAGUS) is pal.BURNISH


@pytest.mark.usefixtures("app")
def test_mercere_closes_a_chapter_on_its_mark_in_the_cap_coin_and_triangle() -> None:
    theme = liveries.named("Mercere")
    assert theme is not None
    # Drawn at twice the size, as on a high-density screen, so the coin's
    # few pixels are whole.
    image = QImage(240, 120, QImage.Format.Format_ARGB32)
    own = theme.palette_for(theme.own_dark)
    image.fill(QColor(own["background"]))
    painter = QPainter(image)
    painter.translate(-120, 0)
    painter.scale(2, 2)
    theme.look.tailpiece(painter, 240, own)
    painter.end()
    seen = {image.pixelColor(x, y).name() for x in range(240) for y in range(120)}
    assert any(_near(c, pal.MERCERE_COIN) for c in seen)
    assert any(_near(c, pal.MERCERE_POTSHERD) for c in seen)
    assert any(_near(c, own["heading"]) for c in seen)


def test_mercere_by_night_wears_a_dusky_woad_not_a_bright_blue() -> None:
    """Mercere's woad, by night, is a dusky slate blue that sits on the
    cloak-dark page, not a bright royal blue; still a blue."""
    accent = pal.MERCERE_DARK["accent"]
    red, green, blue = (int(accent[i : i + 2], 16) / 255 for i in (1, 3, 5))
    hue_, _l, saturation = colorsys.rgb_to_hls(red, green, blue)
    assert saturation < 0.35
    assert 0.55 < hue_ < 0.68


@pytest.mark.usefixtures("app")
def test_mercere_folds_by_night_are_faint_creases_not_a_grid() -> None:
    """By night the letter's folds are faint creases with no lit edge beside
    them, so they don't rule the dark page like a grid; by day each crease
    keeps its lit edge."""
    look = families.Mercere(None)

    def strongest_fold(p: pal.Palette) -> float:
        image = QImage(TILE, TILE, QImage.Format.Format_ARGB32)
        image.fill(0)
        painter = QPainter(image)
        look.texture(painter, p, 1.0)
        painter.end()
        fold = int(TILE / 6)
        # Each column on and beside the first vertical crease, at its
        # median down the tile (so a drop of wax or the road crossing it
        # doesn't count).
        return max(
            statistics.median(image.pixelColor(x, y).alpha() for y in range(TILE))
            for x in range(fold - 1, fold + 4)
        )

    by_night, by_day = strongest_fold(pal.MERCERE_DARK), strongest_fold(pal.MERCERE)
    assert 0 < by_night <= by_day / 3
    assert by_day > 60


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("house", [t.name for t in liveries.THEMES[1:]])
def test_a_house_closes_a_chapter_on_its_sign_not_a_seal_on_the_frame(
    house: str,
) -> None:
    """A House's sign is the centre of its tailpiece, in its heading ink;
    the foot of a dialog's frame carries no seal."""
    theme = liveries.named(house)
    assert theme is not None
    p = theme.palette_for(theme.own_dark)
    tail = QImage(300, 60, QImage.Format.Format_ARGB32)
    tail.fill(0)
    painter = QPainter(tail)
    theme.look.tailpiece(painter, 300, p)
    painter.end()
    centre = {
        tail.pixelColor(x, y).name()
        for x in range(150 - 12, 150 + 12)
        for y in range(families.TAIL_Y - 12, families.TAIL_Y + 12)
        if tail.pixelColor(x, y).alpha() > 200
    }
    if house == "Diedne":
        # What is left of Diedne's sign is in the watermark's dark, and
        # none of it in the heading's ink.
        assert not any(_near(c, p["heading"]) for c in centre), house
    else:
        assert any(_near(c, p["heading"]) for c in centre), house
    # The foot of a dialog: paper and frame only, no heading-inked sign.
    page = QImage(300, 120, QImage.Format.Format_ARGB32)
    painter = QPainter(page)
    theme.look.paint_page(painter, QRectF(0, 0, 300, 120), p, DIALOG)
    painter.end()
    foot = {
        page.pixelColor(x, y).name() for x in range(130, 170) for y in range(80, 116)
    }
    assert not any(_near(c, p["heading"]) for c in foot), house


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("house", [t.name for t in liveries.THEMES[1:]])
def test_the_watermark_is_the_sign_alone_without_its_stone(house: str) -> None:
    """The Inspector's watermark keeps the sign cut into a House's mark
    (or drawn on it, for a mark drawn in ink) but not the square stone it
    is cut from, nor the frame round it."""
    theme = liveries.named(house)
    assert theme is not None and theme.mark is not None
    ink = pal.TYTALUS["foreground"]
    cut = families._drawn_sign if theme.look.sign_drawn else families._sign
    sign = cut(theme.mark, ink, 120, 1.0).toImage()
    side = sign.width()

    def inked(x: int, y: int) -> bool:
        return sign.pixelColor(x, y).alpha() > 128

    band = [
        (x, y)
        for x in range(side)
        for y in range(side)
        if min(x, y, side - 1 - x, side - 1 - y) < side * 0.05
    ]
    assert not any(inked(x, y) for x, y in band), house
    assert sum(inked(x, y) for x in range(side) for y in range(side)) > side


def test_ex_miscellanea_dyes_each_pennant_for_a_tradition() -> None:
    """Ex Miscellanea's pennants run through one muted colour for each
    tradition, not the House's two; another Societas keeps its livery."""
    look = families.ExMiscellanea(None)
    p = pal.EX_MISCELLANEA
    dyes = [look.pennant(p, i) for i in range(len(pal.EX_MISCELLANEA_MOTLEY))]
    assert dyes == list(pal.EX_MISCELLANEA_MOTLEY)
    # By night each dye is lifted, in its own hue, as far as it must be to
    # show on the dark page.
    dark = pal.in_brightness("Ex Miscellanea", True)
    for i, dye in enumerate(pal.EX_MISCELLANEA_MOTLEY):
        lifted = look.pennant(dark, i)
        assert pal.contrast(lifted, dark["background"]) >= pal.VISIBLE, dye
        assert _hue_gap(lifted, dye) < 0.02, dye
    flambeau = families.Flambeau(None)
    assert [flambeau.pennant(pal.FLAMBEAU, i) for i in range(2)] == [
        pal.FLAMBEAU["heading"],
        pal.FLAMBEAU["accent"],
    ]


def test_ex_miscellanea_lifts_each_dye_once_not_on_every_paint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    look = families.ExMiscellanea(None)
    dark = pal.in_brightness("Ex Miscellanea", True)
    lifts: list[object] = []
    real = families.retuned
    monkeypatch.setattr(families, "retuned", lambda *a: lifts.append(a) or real(*a))
    count = len(pal.EX_MISCELLANEA_MOTLEY)
    for _paint in range(3):
        for i in range(count):
            look.pennant(dark, i)
    assert len(lifts) <= count


def _mist_extent(p: pal.Palette, seed: int) -> tuple[int, int]:
    """The width and height of one of Ex Miscellanea's mists, painted alone
    at the centre of a clear image, measured along its centre row and
    column."""
    image = QImage(800, 800, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    families._lake_mist(painter, QPointF(400, 400), random.Random(seed), p, 1.0)
    painter.end()
    xs = [x for x in range(800) if image.pixelColor(x, 400).alpha()]
    ys = [y for y in range(800) if image.pixelColor(400, y).alpha()]
    return max(xs) - min(xs), max(ys) - min(ys)


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("seed", range(8))
def test_ex_miscellanea_mist_lies_in_long_streaks_by_night(seed: int) -> None:
    """By night the lake's mist lies over the patchwork in long, low streaks,
    not the round glows that read as stray ovals on the dark page, and each
    stops well short of its own repeat a tile away, so the streaks don't join
    into ruled bands; by day it keeps its soft banks."""
    width, height = _mist_extent(pal.in_brightness("Ex Miscellanea", True), seed)
    assert width >= 8 * height
    assert width <= TILE - 100
    width, height = _mist_extent(pal.EX_MISCELLANEA, seed)
    assert width < 4 * height


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    "theme",
    [t for t in liveries.THEMES if t.group == liveries.SOCIETATES],
    ids=lambda t: t.name,
)
@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_every_societas_house_illuminates_its_initials(
    theme: liveries.Theme, dark: bool
) -> None:
    """The Societates' form gives every House in it the small illuminated
    initial, light and dark: a name's first letter in gold on a quartered
    ground of the House's pigments, wider than the plain letter, and a
    passage's opening letter painted the same way."""
    font = QFont(fonts.DISPLAY)
    font.setPointSizeF(24)
    p = theme.palette_for(dark)
    assert gilding.initial_advance("L", font, p) > QFontMetricsF(
        font
    ).horizontalAdvance("L")
    image = QImage(80, 80, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    gilding.gilt_letter(painter, "L", font, QPointF(4, 60), p)
    painter.end()
    seen = {image.pixelColor(x, y).name() for x in range(80) for y in range(80)}
    pigment = pal.pigments(p)
    assert any(_near(c, pigment["lapis"]) for c in seen)
    assert any(_near(c, pigment["vermilion"]) for c in seen)
    assert isinstance(pieces.initial_letter("L", p, 30), pieces.PaintedInitial)


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("letter", ["L", "M", "Q", "J"])
def test_a_passages_illuminated_initial_is_drawn_whole(letter: str) -> None:
    """A passage's illuminated initial is given room for its whole square
    ground, gold rim and ink line, however far the letter reaches above or
    below its line: nothing of it is cut at the widget's edges."""
    p = pal.JERBITON
    initial = pieces.initial_letter(letter, p, 30)
    assert isinstance(initial, pieces.PaintedInitial)
    width, height = initial.width(), initial.height()
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(0)
    # Its own painting only, not the window's background behind it.
    initial.render(image, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
    edges = [(x, y) for x in range(width) for y in (0, height - 1)] + [
        (x, y) for y in range(height) for x in (0, width - 1)
    ]
    cut = [xy for xy in edges if image.pixelColor(*xy).alpha() > 0]
    assert not cut, (letter, width, height, cut[:5])


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("name", ["Lucretia", "Quintus", "Julia"])
def test_a_names_illuminated_initial_is_drawn_whole(name: str) -> None:
    """A name whose initial is illuminated asks for room for the initial's
    whole square ground: at the size it asks for, nothing of it is cut at
    the top or bottom."""
    widget = pieces.display_name(name, pal.EX_MISCELLANEA)
    widget.resize(widget.sizeHint())
    width, height = widget.width(), widget.height()
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(0)
    widget.render(image, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
    cut = [
        (x, y)
        for x in range(width)
        for y in (0, height - 1)
        if image.pixelColor(x, y).alpha() > 0
    ]
    assert not cut, (name, width, height, cut[:5])


@pytest.mark.usefixtures("app")
def test_a_familys_houses_paint_their_initials_alike() -> None:
    """Within each House family every House paints a name's initial, and
    a passage's, the same way, so the family's headings match from House
    to House."""
    for group in (liveries.TRUE_LINEAGES, liveries.MYSTERY_CULTS, liveries.SOCIETATES):
        ways = {
            (
                type(t.look).paint_initial,
                type(t.look).initial_advance,
                type(t.look).initial_box,
                t.look.paints_passage_initials,
            )
            for t in liveries.THEMES
            if t.group == group
        }
        assert len(ways) == 1, group


def _gilt_pixels(
    draw: Callable[[QPainter, str, QFont, QPointF, pal.Palette], None],
    word: str,
    p: pal.Palette,
    size: float = 40,
) -> tuple[list[tuple[int, int]], QPainterPath]:
    """The pixels where gold shows on `word` drawn by `draw` in
    `p`: where it differs from the same letters filled plain in the
    heading's ink. With the letters' outline, set at (20, 80)."""
    font = QFont(fonts.DISPLAY)
    font.setPointSizeF(size)
    shape = QPainterPath()
    shape.addText(QPointF(20, 80), font, word)
    width = int(shape.boundingRect().right()) + 30

    def image() -> QImage:
        made = QImage(width, 110, QImage.Format.Format_ARGB32)
        made.fill(QColor(p["background"]))
        return made

    gilt, plain = image(), image()
    painter = QPainter(gilt)
    draw(painter, word, font, QPointF(20, 80), p)
    painter.end()
    painter = QPainter(plain)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.fillPath(shape, QColor(p["heading"]))
    painter.end()
    return [
        (x, y)
        for x in range(width)
        for y in range(110)
        if not _near(gilt.pixelColor(x, y).name(), plain.pixelColor(x, y).name())
    ], shape


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    "p",
    [pal.SCRIPTORUM, pal.SCRIPTORUM_DARK, pal.TREMERE],
    ids=["Scriptorum", "Scriptorum dark", "Tremere"],
)
def test_a_gilt_initials_gold_catches_the_light_from_its_left(p: pal.Palette) -> None:
    """A name's initial is the letter in the heading's ink with a gold
    hairline on its outline, bright on its left and fading out across it,
    as light catches raised gold: most of the gold lies left of the
    letter's middle, and none of it beyond the letter's own outline."""
    gold, shape = _gilt_pixels(gilding.gilt_letter, "H", p)
    box = shape.boundingRect()
    left = sum(x < box.center().x() for x, _y in gold)
    assert left and (len(gold) - left) / left < 0.5, (left, len(gold) - left)
    assert all(box.left() - 2 <= x <= box.right() + 2 for x, _y in gold)


@pytest.mark.usefixtures("app")
def test_a_gilt_word_burnishes_every_letter_from_its_own_left() -> None:
    """A gilt title's every letter has its own hairline: each letter's
    gold is brightest on that letter's left, not one sweep across the
    word."""
    gold, shape = _gilt_pixels(gilding.gilt_word, "HH", pal.SCRIPTORUM)
    box = shape.boundingRect()
    quarter = box.width() / 4
    quarters = [
        sum(
            box.left() + i * quarter <= x < box.left() + (i + 1) * quarter
            for x, _y in gold
        )
        for i in range(4)
    ]
    # Each H's left half outshines its right half.
    assert quarters[0] > quarters[1] and quarters[2] > quarters[3], quarters
    assert quarters[2] > 0


@pytest.mark.usefixtures("app")
def test_a_gilt_word_lays_no_letters_gold_over_its_neighbour() -> None:
    """However close two letters are set ("AV"), the V's bright left
    hairline never crosses the A: inside the A, the pair looks as the A
    does drawn alone."""
    p = pal.SCRIPTORUM
    font = QFont(fonts.DISPLAY)
    font.setPointSizeF(40)

    def drawn(word: str) -> QImage:
        image = QImage(160, 100, QImage.Format.Format_ARGB32)
        image.fill(QColor(p["background"]))
        painter = QPainter(image)
        gilding.gilt_word(painter, word, font, QPointF(10, 80), p)
        painter.end()
        return image

    pair, alone = drawn("AV"), drawn("A")
    a = QPainterPath()
    a.addText(QPointF(10, 80), font, "A")
    inside = [
        (x, y)
        for x in range(160)
        for y in range(100)
        if all(
            a.contains(QPointF(x + dx, y + dy))
            for dx in (-1.5, 0, 1.5)
            for dy in (-1.5, 0, 1.5)
        )
    ]
    assert inside
    crossed = [
        (x, y)
        for x, y in inside
        if not _near(pair.pixelColor(x, y).name(), alone.pixelColor(x, y).name())
    ]
    assert not crossed, crossed


@pytest.mark.usefixtures("app")
def test_a_gilt_initial_takes_no_more_room_than_its_letter() -> None:
    """The hairline lies on the letter's outline, so the rest of a name
    starts where the initial's own letter ends, gilt or plain (Diedne)."""
    font = QFont(fonts.DISPLAY)
    font.setPointSizeF(34)
    plain = QFontMetricsF(font).horizontalAdvance("L")
    assert gilding.initial_advance("L", font, pal.SCRIPTORUM) == plain
    assert gilding.initial_advance("L", font, pal.DIEDNE) == plain


@pytest.mark.usefixtures("app")
def test_a_diedne_initial_wears_no_gold() -> None:
    """Diedne's initial is the plain letter in the heading's ash."""
    gold, _shape = _gilt_pixels(gilding.gilt_letter, "H", pal.DIEDNE)
    assert not gold


def _near(a: str, b: str) -> bool:
    return all(
        abs(int(a[i : i + 2], 16) - int(b[i : i + 2], 16)) <= 24 for i in (1, 3, 5)
    )


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    "form",
    [
        families.Look,
        families.TrueLineage,
        families.MysteryCult,
        families.Societas,
        # The Houses that draw their own ornaments over their family's.
        families.Bjornaer,
        families.Merinita,
        families.Verditius,
        families.ExMiscellanea,
        families.Flambeau,
        families.Jerbiton,
        families.Diedne,
    ],
)
def test_every_family_form_paints_every_piece(form: type[families.Look]) -> None:
    """Each family paints a page of every kind and each ornament without
    error, and draws something for each."""
    look = form(liveries.house_mark("bonisagus"))
    p = pal.BONISAGUS
    for kind in (WINDOW, DIALOG, PLAIN):
        image = QImage(300, 200, QImage.Format.Format_ARGB32)
        painter = QPainter(image)
        look.paint_page(painter, QRectF(0, 0, 300, 200), p, kind)
        painter.end()
    for draw in (
        lambda painter: look.heading_rule(painter, 300, 9, p),
        lambda painter: look.short_rule(painter, 300, 13, p),
        lambda painter: look.headpiece_centre(painter, 300, 17, p),
        lambda painter: look.band(painter, 300, 17, 50, p),
        lambda painter: look.tailpiece(painter, 300, p),
        lambda painter: look.corners(painter, QRectF(10, 10, 200, 80), p, 18),
    ):
        image = QImage(300, 100, QImage.Format.Format_ARGB32)
        image.fill(0)
        painter = QPainter(image)
        draw(painter)
        painter.end()
        assert any(
            image.pixelColor(x, y).alpha() for x in range(0, 300, 2) for y in range(100)
        )


@pytest.mark.usefixtures("app")
def test_the_inspectors_watermark_keeps_text_readable() -> None:
    """A House's mark (Scriptorum's, the Order's sigil) is watermarked in
    the Inspector only as strongly as keeps every text colour readable
    over it."""
    for theme, p in _pages():
        opacity = theme.look.watermark_opacity(p)
        assert 0 < opacity <= families.WATERMARK, p.name
        ground = pal.mixed(
            worst_ground(theme.look.paper(p), p.dark), p["panel"], 70 / 255
        )
        under = pal.mixed(ground, families.watermark_ink(p), opacity)
        for key in pal.TEXT:
            assert pal.contrast(p[key], under) >= pal.READABLE, (p.name, key)


def test_house_pigments_and_opening_card_follow_the_theme() -> None:
    drafting = pal.IN_CREATION["Bonisagus"]
    for p in (pal.BONISAGUS, drafting):
        assert pal.pigments(p)["vermilion"] != pal.PIGMENTS["vermilion"]
        assert pal.pigments(p)["lapis"] == pal.PIGMENTS["lapis"]
        assert pal.opening_card(p)["dark"] != pal.OPENING_CARD["dark"]
    assert pal.pigments(pal.SCRIPTORUM) == pal.PIGMENTS
    assert pal.opening_card(pal.SCRIPTORUM_DARK) == pal.OPENING_CARD


#: How far round the colour wheel (a fraction of it) a quarter's hue keeps
#: from the gold letter's, so the letter isn't lost in a gold-like ground:
#: the lichen ochre it replaced was all but gold's own hue.
_AWAY_FROM_GOLD = 25 / 360


def test_ex_miscellaneas_initial_stands_off_the_dark_page() -> None:
    """By night, In Play and In Creation, Ex Miscellanea's initial is
    ground in a lighter lake slate, plain on the dark page, and a grey-green
    lichen, its hue well away from the gold letter's; by day it keeps its
    slate and ochre. (A quarter's deeper edge meets the gold rim, not the
    page, so its centre colour is what must show.)"""
    theme = liveries.named("Ex Miscellanea")
    assert theme is not None
    for p in theme.palettes:
        pigment = pal.pigments(p)
        if not p.dark:
            assert pigment == {**pal.PIGMENTS, **pal.HOUSE_PIGMENTS[theme.name]}, p.name
            continue
        for key in ("lapis", "vermilion"):
            assert pal.contrast(pigment[key], p["background"]) >= pal.VISIBLE, (
                p.name,
                key,
            )
        assert (
            _hue_gap(pigment["vermilion"], pal.PIGMENTS["gold"]) >= _AWAY_FROM_GOLD
        ), p.name


def test_diedne_is_renounced_of_no_family_on_scriptorums_form() -> None:
    """Diedne is listed on its own, after the families, under Renounced;
    its look is Scriptorum's form (no family's), with uncial headings and
    its invented sign, a scraped triskelion, drawn in the app."""
    theme = liveries.named("Diedne")
    assert theme is not None and theme.group == liveries.RENOUNCED
    assert liveries.GROUPS[-1] == liveries.RENOUNCED
    assert liveries.THEMES[-1] is theme
    look = theme.look
    assert type(look).__mro__[1] is families.Look
    assert look.heading_family == fonts.DISPLAY
    assert theme.mark is not None and theme.mark.parent.name == "drawn"


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_scriptorum_watermarks_the_orders_sigil_and_keeps_its_leaves(
    dark: bool,
) -> None:
    """With no House, Scriptorum watermarks the Order of Hermes's sigil at
    the Inspector's foot, faint in the watermark's ink, and still closes a
    chapter on its three leaves."""
    found = liveries.named("Scriptorum")
    assert found is not None and found.mark is None
    look, p = found.look, found.palette_for(dark)
    assert look.watermark == artwork.SIGIL
    image = QImage(320, 420, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    look.inspector_mark(painter, QRectF(0, 0, 320, 420), p)
    painter.end()
    inked = [
        image.pixelColor(x, y)
        for x in range(0, 320, 2)
        for y in range(0, 420, 2)
        if image.pixelColor(x, y).alpha() > 0
    ]
    assert len(inked) > 500
    ink = QColor(families.watermark_ink(p))
    assert all(abs(c.red() - ink.red()) <= 2 for c in inked[:50])
    # The tailpiece is the three leaves, unchanged: no House sign.
    tail = QImage(300, 60, QImage.Format.Format_ARGB32)
    tail.fill(0)
    painter = QPainter(tail)
    look.tailpiece(painter, 300, p)
    painter.end()
    assert any(tail.pixelColor(150, y).alpha() for y in range(60))


@pytest.mark.usefixtures("app")
def test_diedne_sets_its_initials_plain_in_the_headings_ash() -> None:
    """A Diedne name's initial is a plain uncial letter in the heading's
    ash, with no gilt edge; Scriptorum's keeps its gilt."""
    font = QFont(fonts.DISPLAY)
    font.setPointSizeF(40)

    def letter(p: pal.Palette) -> set[str]:
        image = QImage(80, 80, QImage.Format.Format_ARGB32)
        image.fill(QColor(p["background"]))
        painter = QPainter(image)
        gilding.gilt_letter(painter, "L", font, QPointF(8, 66), p)
        painter.end()
        return {image.pixelColor(x, y).name() for x in range(80) for y in range(80)}

    gilt = (pal.PIGMENTS["gold"], pal.PIGMENTS["gold-light"])
    seen = letter(pal.DIEDNE)
    assert any(_near(c, pal.DIEDNE["heading"]) for c in seen)
    assert not any(_near(c, g) for c in seen for g in gilt)
    assert any(_near(c, g) for c in letter(pal.SCRIPTORUM) for g in gilt)


@pytest.mark.usefixtures("app")
def test_diedne_wears_its_rules_and_frames_but_no_other_house_does() -> None:
    """Diedne's rules, band and frames are broken off in gaps along them
    (the Inspector's frame too, through Look.worn); another House's are
    whole."""
    diedne = liveries.named("Diedne")
    other = liveries.named("Bonisagus")
    assert diedne is not None and other is not None
    frame = QRectF(10, 10, 300, 400)
    worn = diedne.look.worn(frame)
    assert worn is not None and other.look.worn(frame) is None
    top = [worn.contains(QPoint(x, 10)) for x in range(10, 310)]
    assert not all(top) and sum(top) > len(top) * 0.7

    def rule(theme: liveries.Theme) -> list[bool]:
        image = QImage(600, 40, QImage.Format.Format_ARGB32)
        image.fill(0)
        painter = QPainter(image)
        theme.look.heading_rule(painter, 600, 20, theme.palette_for(theme.own_dark))
        painter.end()
        return [image.pixelColor(x, 20).alpha() > 0 for x in range(40, 300)]

    assert not all(rule(diedne)) and all(rule(other))
