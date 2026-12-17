"""The contrast tokens (style/palettes.py) stand out in every theme the
desktop offers (gui/style/liveries.THEMES), In Play and In Creation: the
words on each season's fill, the ink of a setting's value, the rule that
divides a page and a gauge's empty track; and words, helper text and the
marks that carry meaning read on every ground. A theme added to the registry is
checked here with no change to this file."""

from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path

import pytest
from PySide6.QtGui import QColor, QImage, QStandardItemModel
from PySide6.QtWidgets import QApplication

from ars_magica_manager.arts import FORMS, TECHNIQUES
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.figures import Dial
from ars_magica_manager.gui.style import liveries
from ars_magica_manager.gui.style.pieces import heading_ink, status_tint
from ars_magica_manager.gui.style.vellum import worst_ground
from ars_magica_manager.gui.widgets import arts_heat_grid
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
        for p in theme.palettes:
            paper = worst_ground(theme.look.paper(p), p.dark)
            for ink, ground, bar in PAIRS:
                under = paper if ground == PAPER else p[ground]
                ratio = pal.contrast(p[ink], under)
                if ratio < bar:
                    failing.append(f"{p.name}: {ink} on {ground} {ratio:.2f} < {bar}")
    assert not failing, "\n".join(failing)


def _grounds(p: pal.Palette, paper: str) -> dict[str, str]:
    """Every ground words sit on, as drawn over `paper` (the page's worst
    patch), measured here apart from the core's own reckoning: the page, a
    card (over the page or a panel), a panel, a selected row's fill, and a
    chosen and a hovered row's wash at its strongest, over the page and
    over a card."""
    card = pal.mixed(paper, p["surface"], pal.CARD_OPACITY / 255)
    grounds = {
        "page": paper,
        "card": card,
        "panel": p["panel"],
        "card on a panel": pal.mixed(p["panel"], p["surface"], pal.CARD_OPACITY / 255),
        "selected row": p["selection"],
    }
    for row, alpha in (("chosen row", pal.WASH), ("hover row", pal.HOVER_WASH)):
        grounds[row] = pal.mixed(paper, p["accent"], alpha / 255)
        grounds[f"{row} on a card"] = pal.mixed(card, p["accent"], alpha / 255)
    return grounds


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("theme", liveries.THEMES, ids=lambda t: t.name)
def test_words_helper_text_and_marks_read_on_every_ground(
    theme: liveries.Theme,
) -> None:
    """Rust-coloured words, labels and grey hints reach the text floor of
    WCAG 2.2 AA (Success Criterion 1.4.3, Contrast (Minimum): 4.5:1), and
    the marks that carry meaning (`mark`) the non-text floor (Success
    Criterion 1.4.11, Non-text Contrast: 3:1), each plus a small margin
    (FLOOR_MARGIN) for the paper's grain, on every ground, measured on the
    paper's darkest patch (lightest, on a dark page) with cards and washes
    at the opacity they are drawn at: light and dark, In Play and In
    Creation."""
    # Written out from the standard (4.5:1 for words, 3:1 for marks), not
    # read from palettes.FLOORS, so a lowered floor there fails here.
    floors = {
        **{key: pal.READABLE + pal.FLOOR_MARGIN for key in pal.WORDS},
        "mark": pal.VISIBLE + pal.FLOOR_MARGIN,
    }
    failing = []
    for p in theme.palettes:
        paper = worst_ground(theme.look.paper(p), p.dark)
        for name, ground in _grounds(p, paper).items():
            for key, floor in floors.items():
                ratio = pal.contrast(p[key], ground)
                if ratio < floor:
                    failing.append(f"{p.name}: {key} on {name} {ratio:.2f}")
    assert not failing, "\n".join(failing)


#: The solid fills a badge's words are written on: the mark (a familiar
#: power's Level, a research goal, the current Fatigue step), the grey of
#: a Free tier, and the tones of a status badge or a tier.
BADGE_FILLS = (
    "mark",
    "dim",
    "text-success",
    "text-warning",
    "text-error",
    "text-accent",
    "label",
    "heading",
)

#: Fills from black to white, in greys and in a few hues.
SWEEP = tuple(
    f"#{red:02X}{green:02X}{blue:02X}"
    for level in range(0, 256, 5)
    for red, green, blue in (
        (level, level, level),
        (level, level // 2, level // 3),
        (level // 3, level // 2, level),
    )
)


def _best_black_or_white(fill: str) -> float:
    return max(pal.contrast("#000000", fill), pal.contrast("#FFFFFF", fill))


@pytest.mark.parametrize(
    "p", [pal.SCRIPTORUM, pal.SCRIPTORUM_DARK], ids=["light", "dark"]
)
def test_badge_words_read_on_any_fill_as_well_as_black_or_white_could(
    p: pal.Palette,
) -> None:
    """On any fill, a badge's words reach the text floor plus its margin,
    or, on a fill where neither black nor white reaches it, read as well
    as the better of them."""
    floor = 4.5 + pal.FLOOR_MARGIN
    failing = []
    for fill in SWEEP:
        ratio = pal.contrast(pal.words_on(fill, p), fill)
        if ratio < min(floor, _best_black_or_white(fill)) - 0.01:
            failing.append(f"{fill}: {ratio:.2f}")
    assert not failing, "\n".join(failing)


@pytest.mark.usefixtures("app")
def test_badge_words_read_on_their_fill_in_every_theme() -> None:
    """A badge's words reach the text floor (WCAG 2.2 AA, Success Criterion
    1.4.3: 4.5:1) plus FLOOR_MARGIN on the solid fill they are written on:
    light and dark, In Play and In Creation."""
    # Written out from the standard, not read from palettes.FLOORS.
    floor = 4.5 + pal.FLOOR_MARGIN
    failing = []
    for theme in liveries.THEMES:
        for p in theme.palettes:
            for fill in BADGE_FILLS:
                ratio = pal.contrast(pal.words_on(p[fill], p), p[fill])
                if ratio < floor:
                    failing.append(f"{p.name}: words on {fill} {ratio:.2f}")
    assert not failing, "\n".join(failing)


def _arts_totals(total: Callable[[int], int]) -> dict[tuple[str, str], int]:
    return {
        (technique, form): total(row * len(FORMS) + column)
        for row, technique in enumerate(TECHNIQUES)
        for column, form in enumerate(FORMS)
    }


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    "total",
    [lambda n: n, lambda n: 12, lambda n: 900 if n == 0 else n % 3],
    ids=["every heat", "all the same", "one far ahead"],
)
def test_the_arts_matrix_numbers_read_on_every_heat_in_every_theme(
    total: Callable[[int], int],
) -> None:
    """A cell is a solid fill with no paper grain under it, so its number
    needs the text floor (WCAG 2.2 AA, 1.4.3: 4.5:1) without FLOOR_MARGIN,
    the paper's allowance."""
    totals = _arts_totals(total)
    failing = []
    for theme in liveries.THEMES:
        for p in theme.palettes:
            model = arts_heat_grid(totals, p, lambda technique, form: None).model()
            assert isinstance(model, QStandardItemModel)
            for row in range(model.rowCount()):
                for column in range(model.columnCount()):
                    cell = model.item(row, column)
                    fill = cell.background().color().name()
                    ink = cell.foreground().color().name()
                    ratio = pal.contrast(ink, fill)
                    if ratio < 4.5:
                        failing.append(f"{p.name}: {cell.text()} on {fill} {ratio:.2f}")
    assert not failing, "\n".join(failing)


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("theme", liveries.THEMES, ids=lambda t: t.name)
def test_the_core_reckons_the_paper_at_least_as_deep_as_it_is_drawn(
    theme: liveries.Theme,
) -> None:
    """PAPER_DEPTH, the core's stand-in for the drawn texture, is no
    shallower than the darkest patch (lightest, on a dark page) of any
    theme's paper, so readable() moves a colour far enough on its own."""
    for p in theme.palettes:
        paper = worst_ground(theme.look.paper(p), p.dark)
        depth = pal.contrast(paper, p["background"])
        assert depth <= pal.PAPER_DEPTH[p.dark], f"{p.name}: {depth:.3f}"


@pytest.mark.usefixtures("app")
def test_disabled_ink_is_faint_but_legible_and_below_the_label_in_every_theme() -> None:
    """A disabled button's words sit about 2.5:1 on the page: readable on
    the paper's worst patch and on a card or panel, plainly fainter than an
    enabled one's label."""
    failing = []
    for theme in liveries.THEMES:
        for p in theme.palettes:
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
        for p in theme.palettes:
            chosen = pal.contrast(p["background"], heading_ink(p))
            if chosen < pal.READABLE:
                failing.append(f"{p.name}: chosen chip {chosen:.2f}")
            for tone in STATUS_TONES:
                ground, ink = status_tint(p[tone], p)
                if pal.contrast(ink, ground) < pal.READABLE:
                    failing.append(f"{p.name}: {tone} status pill")
    assert not failing, "\n".join(failing)


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize("theme", liveries.THEMES, ids=lambda t: t.name)
def test_the_halls_seat_edges_read_in_every_theme(
    theme: liveries.Theme,
) -> None:
    """A Hall seat's edge, For (gold-brown), Against (deep crimson) and
    undecided (a dashed outline), stands the non-text floor (WCAG 2.2 AA,
    Success Criterion 1.4.11: 3:1) plus FLOOR_MARGIN on the paper's worst
    patch and on a card, light and dark: the edge carries the contrast, so
    the fill can stay the picture's bright gold and crimson. For and
    Against fills stand apart in lightness, so they tell apart without
    hue, and each edge stands apart from its fill."""
    floor = 3.0 + pal.FLOOR_MARGIN
    failing = []
    for p in theme.palettes:
        paper = worst_ground(theme.look.paper(p), p.dark)
        card = pal.mixed(paper, p["surface"], pal.CARD_OPACITY / 255)
        for key in ("vote-for-edge", "vote-against-edge", "vote-undecided"):
            for name, ground in (("page", paper), ("card", card)):
                ratio = pal.contrast(p[key], ground)
                if ratio < floor:
                    failing.append(f"{p.name}: {key} on {name} {ratio:.2f}")
        apart = pal.contrast(p["vote-for"], p["vote-against"])
        if apart < 2.5:
            failing.append(f"{p.name}: For against Against {apart:.2f}")
        for side in ("for", "against"):
            edged = pal.contrast(p[f"vote-{side}"], p[f"vote-{side}-edge"])
            if edged < 1.4:
                failing.append(f"{p.name}: {side} edge on its fill {edged:.2f}")
    assert not failing, "\n".join(failing)


def _reddish(colour: str) -> bool:
    return pal.hue(colour) < 0.03 or pal.hue(colour) > 0.97


def test_the_hall_is_gold_for_and_crimson_against() -> None:
    """For is the picture's bright gold and Against its crimson in every
    palette, each edge in its fill's hue; an undecided seat is outlined in
    the theme's own rule colour, in its hue (not greyed)."""
    for theme in liveries.THEMES:
        for p in theme.palettes:
            assert p["vote-for"] == pal.GOLD, p.name
            assert p["vote-against"] == pal.CRIMSON, p.name
            assert 0.09 <= pal.hue(p["vote-for-edge"]) <= 0.15, (
                p.name,
                p["vote-for-edge"],
            )
            assert _reddish(p["vote-against-edge"]), (p.name, p["vote-against-edge"])
            rule = p.colours["rule"]
            if QColor(rule).hsvSaturationF() > 0.15:
                assert abs(pal.hue(p["vote-undecided"]) - pal.hue(rule)) < 0.03, (
                    p.name,
                    p["vote-undecided"],
                    rule,
                )


def test_every_palette_has_the_contrast_tokens() -> None:
    tokens = {
        "rule-strong",
        "track",
        "disabled",
        "vote-for",
        "vote-against",
        "vote-for-edge",
        "vote-against-edge",
        "vote-undecided",
        *(f"on-{fill}" for fill in pal.SEASON_FILLS),
    }
    for theme in liveries.THEMES:
        for p in theme.palettes:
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
@pytest.mark.parametrize(
    "p", [pal.SCRIPTORUM, pal.SCRIPTORUM_DARK], ids=["light", "dark"]
)
def test_a_dials_fill_stands_apart_from_its_track_by_width(p: pal.Palette) -> None:
    """The empty track and the gauge's own colour sit near one lightness
    on a light page, so the fill is a band and the track a thin line."""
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
    "gui/timeline.py": (
        'return f"on-{self.colour}"',
        "p[look.ink]",
        'p["rule-strong"]',
    ),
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
