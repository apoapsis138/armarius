"""The themes' palettes, as plain data: Scriptorum's aged parchment and
iron gall ink and its candle in a stone scriptorium, and each House's;
each with its drafting vellum; every theme's light and dark palette
(LIGHT_AND_DARK); and the pigments that are the same in either.

No UI library is imported here. A palette is a dict of the names the
markup and the drawing code use ($label, $text-error...), and desktop/
draws with them.
"""

from __future__ import annotations

import colorsys
from dataclasses import dataclass
from typing import NamedTuple

from ..records import Season


@dataclass(frozen=True)
class Palette:
    name: str
    dark: bool
    colours: dict[str, str]
    #: Whether the paper is ruled, as a draft is (In Creation).
    ruled: bool = False

    def __post_init__(self) -> None:
        # The contrast tokens follow from the palette's own page and inks,
        # so every palette (a House's, a draft's) has them, worked out
        # afresh rather than copied from the palette it was made from. They
        # are always derived: a value passed in for one is replaced.
        colours = {**self.colours, **contrast_tokens(self.colours)}
        object.__setattr__(self, "colours", colours)

    def __getitem__(self, key: str) -> str:
        return self.colours[key]


# -- Colour arithmetic --------------------------------------------------------


#: Precomputed sRGB channel linearization (WCAG 2 relative luminance).
CHANNEL_LUMINANCE: tuple[float, ...] = tuple(
    (c / 255) / 12.92 if (c / 255) <= 0.03928 else ((c / 255 + 0.055) / 1.055) ** 2.4
    for c in range(256)
)


def luminance(colour: str) -> float:
    """`colour`'s relative luminance (WCAG 2), 0 for black to 1 for white."""
    red = CHANNEL_LUMINANCE[int(colour[1:3], 16)]
    green = CHANNEL_LUMINANCE[int(colour[3:5], 16)]
    blue = CHANNEL_LUMINANCE[int(colour[5:7], 16)]
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(a: str, b: str) -> float:
    """The contrast ratio of two colours (WCAG 2), 1 to 21."""
    light, dark = sorted((luminance(a), luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def hue(colour: str) -> float:
    """`colour`'s hue, 0 to 1 round the colour wheel."""
    rgb = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return colorsys.rgb_to_hls(*rgb)[0]


def _hls(colour: str) -> tuple[float, float, float]:
    rgb = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return colorsys.rgb_to_hls(*rgb)


def _from_hls(h: float, lightness: float, s: float) -> str:
    rgb = colorsys.hls_to_rgb(h, min(max(lightness, 0.0), 1.0), s)
    return "#" + "".join(f"{round(c * 255):02X}" for c in rgb)


def mixed(a: str, b: str, t: float) -> str:
    """The colour `t` of the way from `a` to `b` (as `b` laid over `a` at
    opacity `t`)."""
    channels = (
        round(int(a[i : i + 2], 16) * (1 - t) + int(b[i : i + 2], 16) * t)
        for i in (1, 3, 5)
    )
    return "#" + "".join(f"{c:02X}" for c in channels)


def retuned(colour: str, ground: str, ratio: float) -> str:
    """`colour` in its own hue, made lighter or darker only as far as it
    must be to stand `ratio` against `ground` (or as near as it can)."""
    if contrast(colour, ground) >= ratio:
        return colour
    h, lightness, s = _hls(colour)
    step = 0.01 if luminance(ground) < 0.18 else -0.01
    best = colour
    while 0.0 <= lightness <= 1.0:
        lightness += step
        best = _from_hls(h, lightness, s)
        if contrast(best, ground) >= ratio:
            return best
    return best


# -- Contrast tokens -----------------------------------------------------------

#: The contrast text keeps against its page (WCAG AA).
READABLE = 4.5
#: The contrast a dividing rule or a gauge's empty track keeps against its
#: page (WCAG 2's non-text contrast).
VISIBLE = 3.0
#: The contrast those are given against the plain page and surface: above
#: VISIBLE, as HEADROOM is above READABLE, so the paper's texture has room.
VISIBLE_HEADROOM = 3.8

#: The fill of each kind of season on the timeline.
SEASON_FILLS = (
    "season-lab",
    "season-study",
    "season-writing",
    "season-work",
    "season-adventure",
    "season-rest",
    "season-other",
)


def _standing(colour: str, grounds: tuple[str, ...], ratio: float) -> str:
    """`colour` retuned to stand `ratio` against each of `grounds`."""
    for ground in grounds:
        colour = retuned(colour, ground, ratio)
    return colour


def _stepped(
    colour: str, grounds: tuple[str, ...], ratio: float, *, lighter: bool
) -> str:
    """`colour` in its own hue, made lighter (or darker) only as far as it
    must be to stand `ratio` against every one of `grounds` (or as near as
    it can): one way only, so no ground can undo another's move."""
    h, lightness, s = _hls(colour)
    step = 0.01 if lighter else -0.01
    best = colour
    while any(contrast(best, ground) < ratio for ground in grounds):
        lightness += step
        if not 0.0 <= lightness <= 1.0:
            return best
        best = _from_hls(h, lightness, s)
    return best


def _greyed(colour: str) -> str:
    """`colour` with most of its colour taken out."""
    h, lightness, s = _hls(colour)
    return _from_hls(h, lightness, s * 0.25)


def _ink_on(fill: str, inks: tuple[str, ...], ratio: float) -> str:
    """Whichever of `inks` reads best on `fill`, retuned to read `ratio`."""
    best = max(inks, key=lambda ink: contrast(ink, fill))
    return retuned(best, fill, ratio)


#: The contrast a disabled button's words keep against the page: faint
#: beside an enabled label, still legible on the paper's darker patches.
FAINT = 2.6
#: The least it keeps on any ground a button sits on: page, card or panel.
FAINTEST = 2.0


def _faint_ink(ink: str, ground: str, ratio: float, others: tuple[str, ...]) -> str:
    """`ink` laid towards `ground` until it stands no more than `ratio`
    against it, or until one more step would leave it under `FAINTEST` on
    one of the `others`."""
    faded = ink
    for step in range(101):
        nearer = mixed(ink, ground, step / 100)
        if any(contrast(nearer, other) < FAINTEST for other in others):
            return faded
        faded = nearer
        if contrast(faded, ground) <= ratio:
            return faded
    return faded


def contrast_tokens(colours: dict[str, str]) -> dict[str, str]:
    """The colours drawn where contrast matters, from a palette's own:
    `rule-strong`, the rule that divides a page (the faint `rule` stays for
    flourishes); `track`, a gauge's empty track; `disabled`, a button's
    words while it can't be clicked; `on-season-*`, the words on each
    season's fill; and `vote-for`, `vote-against` and `vote-undecided`,
    the Hall's seats each way."""
    page = (colours["background"], colours["surface"])
    inks = (colours["foreground"], colours["background"])
    return {
        "rule-strong": _standing(colours["rule"], page, VISIBLE_HEADROOM),
        "disabled": _faint_ink(
            colours["label"],
            colours["background"],
            FAINT,
            (colours["surface"], colours["panel"]),
        ),
        # Greyed, so an empty track never passes for a gauge's own colour.
        "track": _standing(_greyed(colours["panel"]), page, VISIBLE_HEADROOM),
        **{
            f"on-{fill}": _ink_on(colours[fill], inks, READABLE)
            for fill in SEASON_FILLS
        },
        **_vote_colours(colours),
    }


#: The pigments a Tribunal's votes are filled with, in every theme: gold
#: For, crimson Against (they stand well apart in lightness, so they tell
#: apart without hue).
GOLD, CRIMSON = "#D4A63A", "#8B1A1A"
#: How far a seat's edge stands from its fill: deeper on a light page,
#: lighter on a dark one.
EDGE_APART = 1.5


def _vote_colours(colours: dict[str, str]) -> dict[str, str]:
    """`vote-for` (gold) and `vote-against` (crimson), the seats' fills as
    the picture has them; their edges, `vote-for-edge` (gold-brown on a
    light page) and `vote-against-edge`, each in its fill's hue, EDGE_APART
    from it and then as far as the mark's floor on the paper's worst patch
    and on a card needs; and `vote-undecided`, the dashed outline, the
    theme's rule moved in its own hue to the same floor. The edge, not the
    fill, carries a seat's contrast."""
    dark = luminance(colours["background"]) < 0.18
    page = colours["background"]
    paper = _stepped(page, (page,), PAPER_DEPTH[dark], lighter=dark)
    grounds = (paper, mixed(paper, colours["surface"], CARD_OPACITY / 255))
    floor = VISIBLE + FLOOR_MARGIN

    def edge(fill: str) -> str:
        apart = _stepped(fill, (fill,), EDGE_APART, lighter=dark)
        return _stepped(apart, grounds, floor, lighter=dark)

    return {
        "vote-for": GOLD,
        "vote-against": CRIMSON,
        "vote-for-edge": edge(GOLD),
        "vote-against-edge": edge(CRIMSON),
        "vote-undecided": _stepped(colours["rule"], grounds, floor, lighter=dark),
    }


#: The small margin every readable colour keeps over its floor (WCAG 2.2
#: AA: READABLE for text, Success Criterion 1.4.3), so the paper's grain
#: and specks can't take it under.
FLOOR_MARGIN = 0.25
#: How strongly a card's surface is laid over the page (0 to 255).
CARD_OPACITY = 215
#: How strongly a chosen row's gold wash starts, at its left (0 to 255); a
#: row under the pointer takes a fainter one.
WASH, HOVER_WASH = 70, 22
#: How far the darkest patch of any light theme's textured paper stands
#: from its plain page, and the lightest patch of any dark one's, as a
#: contrast ratio: the page a readable colour is measured on. Read off the
#: drawn paper (gui/style/vellum.worst_ground) and rounded up: at most
#: 1.252 on a light page, 1.191 on a dark one.
PAPER_DEPTH = {False: 1.26, True: 1.2}
#: The colours words and helper text are written in: rust-coloured words,
#: labels and grey hints.
WORDS = ("text-accent", "label", "dim")
#: The contrast each readable colour keeps on every ground: words at
#: READABLE, and `mark`, the colour of the marks that carry meaning
#: (Mastery stars, pips, wound boxes, gauge fills, map pins, focus and
#: hover borders), at VISIBLE (WCAG 2.2 AA, Success Criterion 1.4.11,
#: Non-text Contrast), each plus FLOOR_MARGIN.
FLOORS = {
    **{key: READABLE + FLOOR_MARGIN for key in WORDS},
    "mark": VISIBLE + FLOOR_MARGIN,
}


def _grounds(colours: dict[str, str], dark: bool) -> tuple[str, ...]:
    """Every ground words sit on in a palette of `colours`, as drawn over
    the page's darkest patch (lightest, on a `dark` page): the page, a card
    (over the page or a panel), a panel, a selected row's fill, and a
    chosen and a hovered row's wash at its strongest, over the page and
    over a card."""
    page, panel = colours["background"], colours["panel"]
    paper = _stepped(page, (page,), PAPER_DEPTH[dark], lighter=dark)
    card = mixed(paper, colours["surface"], CARD_OPACITY / 255)
    card_on_panel = mixed(panel, colours["surface"], CARD_OPACITY / 255)
    washes = (
        mixed(under, colours["accent"], alpha / 255)
        for alpha in (WASH, HOVER_WASH)
        for under in (paper, card)
    )
    return (paper, card, panel, card_on_panel, colours["selection"], *washes)


def _readable_colours(colours: dict[str, str], dark: bool) -> dict[str, str]:
    """`colours` with each of its WORDS, and its `mark` (which starts from
    its accent), that falls short of its floor (FLOORS) on any ground moved
    in lightness, in its own hue, just far enough to stand it on all of
    them: darker on a light page, lighter on a `dark` one. A colour that
    already reads is left as it was chosen, and the accent itself never
    moves."""
    grounds = _grounds(colours, dark)
    chosen = {**{key: colours[key] for key in WORDS}, "mark": colours["accent"]}
    moved = {
        key: _stepped(colour, grounds, FLOORS[key], lighter=dark)
        for key, colour in chosen.items()
    }
    return {**colours, **moved}


def readable(p: Palette) -> Palette:
    """`p` with its words and helper text made readable, and its mark
    visible, on every ground (_readable_colours)."""
    colours = _readable_colours(p.colours, p.dark)
    if colours == p.colours:
        return p
    return Palette(p.name, p.dark, colours, ruled=p.ruled)


def words_on(fill: str, p: Palette) -> str:
    """The colour words are written in on a solid `fill` (a badge, a
    Hall seat, an arts matrix cell): the
    page colour wherever it reads there (READABLE plus FLOOR_MARGIN), else
    whichever of the page colour and the foreground reads better, made
    deeper or lighter in its own hue only as far as it must be to read."""
    floor = READABLE + FLOOR_MARGIN
    if contrast(p["background"], fill) >= floor:
        return p["background"]
    return _ink_on(fill, (p["background"], p["foreground"]), floor)


SCRIPTORUM = Palette(
    "Scriptorum",
    dark=False,
    colours={
        "background": "#F4EBE1",
        "surface": "#EDE0CB",
        "panel": "#E0CBA0",
        "foreground": "#2C221E",
        "primary": "#8B0000",
        "accent": "#B8860B",
        "heading": "#8B0000",
        "label": "#56483E",
        "rule": "#C9B48A",
        "dim": "#56483D",
        "text-error": "#8B0000",
        "text-warning": "#7A4206",
        "text-success": "#4A6741",
        "text-accent": "#614705",
        # The gilt deepened to a mark that stands out on every ground.
        "mark": "#7E5C08",
        "selection": "#E3D2B1",
        # A season's kind on the timeline, in manuscript pigments.
        "season-lab": "#A23B2A",
        "season-study": "#2F5D8A",
        "season-writing": "#4A7A5C",
        "season-work": "#A87A22",
        "season-adventure": "#6E4A7E",
        "season-rest": "#8A7F72",
        "season-other": "#A39580",
        # An aura's realm.
        "realm-Magic": "#2F5D8A",
        "realm-Divine": "#B8860B",
        "realm-Faerie": "#4A7A5C",
        "realm-Infernal": "#8B0000",
        # Loyalty above and below zero: apart in lightness, so red-green
        # colour blindness still tells them apart, and unlike any realm's
        # colour.
        "loyalty-high": "#1F6F78",
        "loyalty-low": "#D77A93",
        # A book's binding: the brown its leather is tanned toward, the gilt
        # of its tooling, and the light and shade on its bands.
        "leather": "#4A3324",
        "gilt": "#E8D9A8",
        "binding-light": "#FFFFFF",
        "binding-ink": "#000000",
        # A bookcase's back wall and its planks.
        "shelf-back": "#644A20",
        "shelf-plank": "#705220",
        # The page's paper: its darker flecks and fibres, its lighter grain,
        # and the shade its edges and every shadow fall into.
        "paper-fleck": "#6E5032",
        "paper-sheen": "#FFFFFF",
        "shadow": "#1E0F00",
        # The soft line under and beside a button, a shadow it casts.
        "button-shadow": "#A39D97",
        # The bond's three Cords, in their metals.
        "cord-golden": "#B8860B",
        "cord-silver": "#8C939B",
        "cord-bronze": "#9C5B26",
    },
)

SCRIPTORUM_DARK = Palette(
    "Scriptorum Dark",
    dark=True,
    colours={
        "background": "#15171C",
        "surface": "#1D2027",
        "panel": "#262B35",
        "foreground": "#D9CBA3",
        "primary": "#FCD34D",
        "accent": "#D4AF37",
        "heading": "#FCD34D",
        "label": "#C8C3B6",
        "rule": "#3A4150",
        "dim": "#C7C3B8",
        "text-error": "#F87171",
        "text-warning": "#F0954A",
        "text-success": "#6FA287",
        "text-accent": "#DEC165",
        # The gilt already stands out on the dark page.
        "mark": "#D4AF37",
        "selection": "#2B2612",
        "season-lab": "#C8644F",
        "season-study": "#5F8CC4",
        "season-writing": "#62A07A",
        "season-work": "#C99A3E",
        "season-adventure": "#9A7AB6",
        "season-rest": "#7E7A70",
        "season-other": "#5F5B52",
        "realm-Magic": "#6E9BD1",
        "realm-Divine": "#E3C25A",
        "realm-Faerie": "#74B08A",
        "realm-Infernal": "#F87171",
        "loyalty-high": "#4FB3B8",
        "loyalty-low": "#F2A0B5",
        # A book's binding: the brown its leather is tanned toward, the gilt
        # of its tooling, and the light and shade on its bands.
        "leather": "#4A3324",
        "gilt": "#E8D9A8",
        "binding-light": "#FFFFFF",
        "binding-ink": "#000000",
        "shelf-back": "#2C220E",
        "shelf-plank": "#644D1F",
        # Vellum by candlelight: dark flecks, pale fibres, a black shade.
        "paper-fleck": "#000000",
        "paper-sheen": "#C8BEA0",
        "shadow": "#000000",
        "button-shadow": "#3A4150",
        "cord-golden": "#E3C25A",
        "cord-silver": "#C3CAD2",
        "cord-bronze": "#C9844A",
    },
)

PALETTES = (SCRIPTORUM, SCRIPTORUM_DARK)


def _drafting(base: Palette, colours: dict[str, str]) -> Palette:
    return Palette(
        f"{base.name} Drafting", base.dark, {**base.colours, **colours}, ruled=True
    )


#: A record In Creation is drawn on drafting vellum: the same inks on a
#: cooler, greyer skin, ruled.
DRAFTING = _drafting(
    SCRIPTORUM,
    {
        "background": "#ECEEE7",
        "surface": "#E1E5DC",
        "panel": "#CBD4CA",
        "rule": "#A9B5AD",
        "selection": "#D8DFD4",
        "label": "#424A46",
        "dim": "#454C48",
        "text-accent": "#5D4305",
        "paper-fleck": "#3C4E56",
        "shadow": "#0E1A20",
        "button-shadow": "#98A09C",
    },
)

DRAFTING_DARK = _drafting(
    SCRIPTORUM_DARK,
    {
        "background": "#0F1A1C",
        "surface": "#16252A",
        "panel": "#1E343A",
        "rule": "#2F4A50",
        "button-shadow": "#2F4A50",
        "selection": "#1A2D31",
        "label": "#C2C7C3",
        "dim": "#C9C5BB",
        "text-accent": "#DFC369",
        "paper-sheen": "#A8BAC2",
    },
)

#: Each palette's In Creation counterpart, by name.
IN_CREATION: dict[str, Palette] = {
    SCRIPTORUM.name: DRAFTING,
    SCRIPTORUM_DARK.name: DRAFTING_DARK,
}


def for_mode(p: Palette, in_creation: bool) -> Palette:
    """`p` as a record in that mode is drawn: drafting vellum while it is
    In Creation, `p` itself In Play."""
    return IN_CREATION.get(p.name, p) if in_creation else p


# -- House themes' colours ---------------------------------------------------


#: The colours that mean something (a season's kind, a realm, Loyalty, an
#: error or warning): every theme keeps their hues, retuned only for
#: contrast against its own page.
MEANINGFUL = (
    "text-error",
    "text-warning",
    "text-success",
    *SEASON_FILLS,
    "realm-Magic",
    "realm-Divine",
    "realm-Faerie",
    "realm-Infernal",
    "loyalty-high",
    "loyalty-low",
)

#: Text colours that must stand 4.5:1 against the page.
TEXT = ("foreground", "label", "heading", "text-error", "text-warning", "text-success")
#: The contrast a House theme's text colours are given against its plain
#: page: above READABLE, so a texture and a watermark have room under it.
HEADROOM = 5.5


def house(name: str, base: Palette, colours: dict[str, str]) -> Palette:
    """A House theme's palette: `base` (Scriptorum or Scriptorum Dark, for
    its mood) with `colours` laid over it, as a prototype is copied and
    changed. Its meaningful colours keep `base`'s hues, each retuned only
    as far as it needs to stand against the new page as well as it did on
    `base`'s (text at least HEADROOM); its words and helper text are made
    readable, and its mark (from its own accent) visible, on every
    ground."""
    merged = {**base.colours, **colours}
    ground = merged["background"]
    for key in MEANINGFUL:
        if key in colours:
            continue
        before = contrast(base[key], base["background"])
        wanted = max(min(before, 7.0), HEADROOM if key in TEXT else 0.0)
        merged[key] = retuned(base[key], ground, wanted)
    return Palette(name, base.dark, _readable_colours(merged, base.dark))


#: The colours a draft's page changes: its skin, rules and the inks of its
#: labels; the text, headings and meaningful colours stay.
_COOLED = (
    "background",
    "surface",
    "panel",
    "rule",
    "selection",
    "label",
    "dim",
    "paper-fleck",
    "shadow",
    "button-shadow",
)
#: The hue a draft cools toward: the grey-green of drafting vellum.
_COOL_HUE = 150 / 360


def cooled(p: Palette) -> Palette:
    """`p`'s In Creation twin, made from its own colours as DRAFTING is
    from SCRIPTORUM: its page turned toward cool grey-green and greyer,
    ruled; its inks, headings and meaningful colours as they were, its
    words and helper text made readable, and its mark visible, on the
    cooler grounds."""
    colours = dict(p.colours)
    for key in _COOLED:
        h, lightness, s = _hls(p[key])
        # Halfway round to the cool hue, the shorter way, and half as rich.
        turn = ((_COOL_HUE - h + 0.5) % 1.0) - 0.5
        colours[key] = _from_hls((h + turn * 0.6) % 1.0, lightness, s * 0.45)
    return Palette(
        f"{p.name} Drafting", p.dark, _readable_colours(colours, p.dark), ruled=True
    )


#: House Bonisagus: the theorists' and Trianoma's House, keepers of the
#: Order (DE p. 13; Houses of Hermes: True Lineages p. 4, two keys
#: crossed). A clean, cool vellum and lapis ink, gold for the keys, the
#: lapis far darker than the gold.
BONISAGUS = house(
    "Bonisagus",
    SCRIPTORUM,
    {
        "background": "#F1EEE5",
        "surface": "#E8E3D4",
        "panel": "#D9D2BC",
        "foreground": "#1D2230",
        "primary": "#1B3A7E",
        "accent": "#A88220",
        "heading": "#1B3A7E",
        "label": "#4A5062",
        "rule": "#C4BCA4",
        "dim": "#5A5F6E",
        "text-accent": "#6A5412",
        "selection": "#DCE1EA",
        "paper-fleck": "#465066",
        "paper-sheen": "#FFFFFF",
        "shadow": "#0A1428",
        "button-shadow": "#A3A29C",
    },
)

#: Bonisagus at night: Durenmar's library after dark (Houses of Hermes:
#: True Lineages p. 5; the best library in the Order, Fallen Fane p. 13).
#: A deep lapis-black page, pale lapis headings and the keys' gold
#: darker, the lapis now far lighter than the gold.
BONISAGUS_DARK = house(
    "Bonisagus Dark",
    SCRIPTORUM_DARK,
    {
        "background": "#0F1420",
        "surface": "#161C2A",
        "panel": "#1F2636",
        "foreground": "#DCDCD4",
        "primary": "#A9C1EC",
        "accent": "#84651C",
        "heading": "#A9C1EC",
        "label": "#9EA5B4",
        "rule": "#2E3648",
        "dim": "#8F96A4",
        "text-accent": "#D0B062",
        "selection": "#1F2840",
        "paper-fleck": "#000000",
        "paper-sheen": "#A9B4CC",
        "shadow": "#000000",
        "button-shadow": "#2E3648",
    },
)

#: House Criamon: seekers of the Enigma, who mark their skin with arcane
#: signs and hold that time is a circle (DE p. 13; Houses of Hermes:
#: Mystery Cults p. 44, the Loop of the Infinite in the Eye of Time; the
#: domus magna is the Cave of Twisting Shadows). A cave's violet dark,
#: bone-pale ink, lamp-amber headings and a darker bronze for frames and
#: rules, the amber far lighter than the bronze.
CRIAMON = house(
    "Criamon",
    SCRIPTORUM_DARK,
    {
        "background": "#15131C",
        "surface": "#1D1A26",
        "panel": "#272333",
        "foreground": "#DDD5C4",
        "primary": "#E3B07A",
        "accent": "#866335",
        "heading": "#E3B07A",
        "label": "#A99DB5",
        "rule": "#3B344D",
        "dim": "#9A90A7",
        "text-accent": "#CFA36C",
        "selection": "#2D2740",
        "paper-fleck": "#000000",
        "paper-sheen": "#B9AECB",
        "shadow": "#000000",
        "button-shadow": "#3B344D",
    },
)

#: Criamon by day: sunlight at the cave's mouth. A pale sandstone page,
#: dark umber-amber headings and a lighter lamp amber, the umber far
#: darker than the amber; the cave's violet kept in the labels, the
#: chosen row and the rock's marks.
CRIAMON_LIGHT = house(
    "Criamon Light",
    SCRIPTORUM,
    {
        "background": "#F2E6D8",
        "surface": "#E9DAC7",
        "panel": "#DBC7AC",
        "foreground": "#241C18",
        "primary": "#56341A",
        "accent": "#C68A48",
        "heading": "#56341A",
        "label": "#55495E",
        "rule": "#CDB89E",
        "dim": "#62566A",
        "text-accent": "#7A4E1C",
        "selection": "#CBB9D0",
        "paper-fleck": "#4E3A52",
        "paper-sheen": "#FFFFFF",
        "shadow": "#1C1018",
        "button-shadow": "#ACA090",
    },
)

#: House Tytalus: masters of conflict, growing through struggle (DE p. 17;
#: Houses of Hermes: Societates p. 71, "from conflict, growth", the spira
#: of four turns; Fudarus on its storm-beaten island in sea mist). The
#: sea-washed slate of Tytalus by day, darkened, its headings and seal in
#: Buliste's violet, a bright amethyst, and its frame and rules in Harpax's
#: green, a deep, dark verdigris: the two claimants' colours set against
#: each other in lightness as well as hue, so they read as opposed to an
#: eye that cannot tell the hues apart.
TYTALUS = house(
    "Tytalus",
    SCRIPTORUM_DARK,
    {
        "background": "#111A1B",
        "surface": "#172123",
        "panel": "#1F2B2D",
        "foreground": "#D8D6CC",
        "primary": "#D4B6FF",
        "accent": "#28654F",
        "heading": "#D4B6FF",
        "label": "#9EA7AD",
        "rule": "#2D3E40",
        "dim": "#8F989E",
        "text-accent": "#8CC79A",
        "selection": "#2A2437",
        "paper-fleck": "#000000",
        "paper-sheen": "#B8CCCB",
        "shadow": "#000000",
        "button-shadow": "#2D3E40",
    },
)

#: Tytalus by day: Fudarus after the storm. A pale sea-washed slate page,
#: deep amethyst headings and a lighter verdigris, the claimants still
#: opposed in lightness: the violet now far darker than the green.
TYTALUS_LIGHT = house(
    "Tytalus Light",
    SCRIPTORUM,
    {
        "background": "#E3E9E8",
        "surface": "#D8E0DF",
        "panel": "#C6D0D0",
        "foreground": "#1A2023",
        "primary": "#4B2C7A",
        "accent": "#5FA88A",
        "heading": "#4B2C7A",
        "label": "#4A5459",
        "rule": "#B2BEBE",
        "dim": "#56616A",
        "text-accent": "#245C47",
        "selection": "#C4C9D8",
        "paper-fleck": "#33404A",
        "paper-sheen": "#FFFFFF",
        "shadow": "#0C1216",
        "button-shadow": "#9CA6A8",
    },
)

#: House Guernicus: the Order's judges, a true lineage, "the law above the
#: will"; Guernicus an earth wizard, the House's roots in Rome (DE pp.
#: 14-15; Houses of Hermes: True Lineages pp. 35-36, the scales of justice
#: balanced on a sword). A Roman court by day: cool marble, iron-black
#: ink, indigo headings and the scales' bronze.
GUERNICUS = house(
    "Guernicus",
    SCRIPTORUM,
    {
        "background": "#ECEAE4",
        "surface": "#E2DFD6",
        "panel": "#D3CFC3",
        "foreground": "#1C1B1A",
        "primary": "#2E2A55",
        "accent": "#9C7A3C",
        "heading": "#2E2A55",
        "label": "#4C4A47",
        "rule": "#B9B4A8",
        "dim": "#5B5955",
        "text-accent": "#6B5222",
        "selection": "#DDDCE6",
        "paper-fleck": "#4A4A55",
        "paper-sheen": "#FFFFFF",
        "shadow": "#14121C",
        "button-shadow": "#A3A19B",
    },
)

#: Guernicus at night: the court by lamplight. A dark basalt page, pale
#: indigo headings and the scales' bronze, the indigo now far lighter than
#: the bronze.
GUERNICUS_DARK = house(
    "Guernicus Dark",
    SCRIPTORUM_DARK,
    {
        "background": "#141416",
        "surface": "#1B1B1E",
        "panel": "#25252A",
        "foreground": "#DAD8D2",
        "primary": "#C0BCEB",
        "accent": "#84642C",
        "heading": "#C0BCEB",
        "label": "#A3A19C",
        "rule": "#36363C",
        "dim": "#94928D",
        "text-accent": "#D2B27A",
        "selection": "#2C2B45",
        "paper-fleck": "#000000",
        "paper-sheen": "#B8B6C4",
        "shadow": "#000000",
        "button-shadow": "#36363C",
    },
)

#: House Mercere: the Redcaps, the Order's messengers, a true lineage (DE
#: p. 15; Houses of Hermes: True Lineages p. 78, a red cap with a yellow
#: circle inscribed with a blue triangle: duty, a coin for commerce, a
#: potsherd from a crossroads for travel). Road-dust parchment, the cap's
#: deep red for headings and the triangle's blue, a deep woad rather than
#: a bright sky, for frame and rules, the red far darker than the blue.
MERCERE = house(
    "Mercere",
    SCRIPTORUM,
    {
        "background": "#F2ECDD",
        "surface": "#E9E0CB",
        "panel": "#DCD0B4",
        "foreground": "#221C14",
        "primary": "#671313",
        "accent": "#557DBC",
        "heading": "#671313",
        "label": "#55493A",
        "rule": "#C9BB98",
        "dim": "#645849",
        "text-accent": "#2F5596",
        "selection": "#DFE4EE",
        "paper-fleck": "#5A4A30",
        "paper-sheen": "#FFFFFF",
        "shadow": "#1E1408",
        "button-shadow": "#ABA28F",
    },
)

#: Mercere at night: a waystation, a cloak-dark page, the cap's red lifted
#: to a light rose-red for headings and the triangle's woad deeper and
#: dusky for frame and rules (a bright royal blue sat apart from the warm
#: page), the red now far lighter than the blue.
MERCERE_DARK = house(
    "Mercere Dark",
    SCRIPTORUM_DARK,
    {
        "background": "#161311",
        "surface": "#1E1A17",
        "panel": "#28231F",
        "foreground": "#DED5C6",
        "primary": "#F0A6A0",
        "accent": "#3E5574",
        "heading": "#F0A6A0",
        "label": "#A99D8E",
        "rule": "#3A322B",
        "dim": "#9A8F80",
        "text-accent": "#8FB0E6",
        "selection": "#2A2E36",
        "paper-fleck": "#000000",
        "paper-sheen": "#6A5E50",
        "shadow": "#000000",
        "button-shadow": "#3A322B",
    },
)

#: House Tremere: judgment, strategy and dignity, soldiers who hold war
#: inevitable, a true lineage (DE p. 16; Houses of Hermes: True Lineages
#: p. 110, Mars incised with a square, the square a flagstone of a Roman
#: road). A war room by night: iron, pale steel headings and a dried-blood
#: rust, steel far lighter than rust; cold where its rival Tytalus storms.
TREMERE = house(
    "Tremere",
    SCRIPTORUM_DARK,
    {
        "background": "#15171B",
        "surface": "#1C1F24",
        "panel": "#262A31",
        "foreground": "#D9DCDF",
        "primary": "#C8D3E0",
        "accent": "#7A3328",
        "heading": "#C8D3E0",
        "label": "#9AA1AA",
        "rule": "#343A42",
        "dim": "#8C939C",
        "text-accent": "#D9907F",
        "selection": "#2A2E36",
        "paper-fleck": "#000000",
        "paper-sheen": "#AEB8C4",
        "shadow": "#000000",
        "button-shadow": "#343A42",
    },
)

#: Tremere by day: the war room in daylight. A grey limestone with a hint
#: of blue (cool, as the House's iron is, apart from Guernicus's warm
#: marble, and a step darker than a pale sheet), iron-blue headings and a
#: lighter rust, the iron far darker than the rust. The rust is deep enough
#: to read on the stone: as text on a panel or a chosen row, as a mark on a
#: card.
TREMERE_LIGHT = house(
    "Tremere Light",
    SCRIPTORUM,
    {
        "background": "#E1E3E6",
        "surface": "#D6D9DD",
        "panel": "#C2C7CE",
        "foreground": "#1A1D22",
        "primary": "#263142",
        "accent": "#B7644C",
        "heading": "#263142",
        "label": "#484F5B",
        "rule": "#ACB2BA",
        "dim": "#535A65",
        "text-accent": "#873929",
        "selection": "#BEC4CC",
        "paper-fleck": "#363D48",
        "paper-sheen": "#FFFFFF",
        "shadow": "#0E1218",
        "button-shadow": "#9A9FA6",
    },
)

#: House Bjornaer: the shapechangers, each with a heartbeast, a cult of
#: the ancestors whose spirits give the power to change shape (DE p. 13;
#: Houses of Hermes: Mystery Cults p. 7, the cone, which casts a
#: triangle's shadow or a circle's but never both; the Founder Birna, "she-
#: bear"). Daylight on a pale hide: pine headings and a bear-brown ochre,
#: the pine far darker than the ochre.
BJORNAER = house(
    "Bjornaer",
    SCRIPTORUM,
    {
        "background": "#EEEADF",
        "surface": "#E4DECF",
        "panel": "#D6CEBA",
        "foreground": "#25211B",
        "primary": "#213E2B",
        "accent": "#A9773C",
        "heading": "#213E2B",
        "label": "#504A3F",
        "rule": "#BFB59E",
        "dim": "#5F584C",
        "text-accent": "#6B4719",
        "selection": "#DCE2D6",
        "paper-fleck": "#4A3F2E",
        "paper-sheen": "#FFFFFF",
        "shadow": "#14100A",
        "button-shadow": "#A8A08E",
    },
)

#: Bjornaer at night: a bear's pelt by night (Birna, "she-bear", Houses of
#: Hermes: Mystery Cults p. 7). A dark umber fur-brown page, pale pine
#: headings and a deep ochre, the pine now far lighter than the ochre; the
#: page is fur, not leaf, so it never passes for Merinita's wood.
BJORNAER_DARK = house(
    "Bjornaer Dark",
    SCRIPTORUM_DARK,
    {
        "background": "#1B140F",
        "surface": "#231B15",
        "panel": "#2D241C",
        "foreground": "#DED5C8",
        "primary": "#AFCDB8",
        "accent": "#805628",
        "heading": "#AFCDB8",
        "label": "#A89B8C",
        "rule": "#3C3027",
        "dim": "#998C7D",
        "text-accent": "#DFB684",
        "selection": "#26342A",
        "paper-fleck": "#000000",
        "paper-sheen": "#C2B29C",
        "shadow": "#000000",
        "button-shadow": "#3C3027",
    },
)

#: House Merinita: the House of faeries, as strange as what it studies,
#: turned to Arcadia by Quendalon (DE p. 16; Houses of Hermes: Mystery
#: Cults p. 75, an oak within a circle; the Founder a white-haired woman
#: dressed in green). Twilight in a faerie wood: moss-dark page,
#: moonlit green-silver headings and a heather violet, the green-silver far
#: lighter than the violet.
MERINITA = house(
    "Merinita",
    SCRIPTORUM_DARK,
    {
        "background": "#111813",
        "surface": "#18211A",
        "panel": "#212C23",
        "foreground": "#D8DDD0",
        "primary": "#CDE3BE",
        "accent": "#7E5E9C",
        "heading": "#CDE3BE",
        "label": "#9EAA98",
        "rule": "#2C3A2E",
        "dim": "#8E9A88",
        "text-accent": "#BBA4D8",
        "selection": "#262430",
        "paper-fleck": "#000000",
        "paper-sheen": "#AFC4A4",
        "shadow": "#000000",
        "button-shadow": "#2C3A2E",
    },
)

#: Merinita by day: the faerie wood at midday. A pale birch page (warm,
#: so it never reads as a draft's grey-green vellum), deep oak-leaf green
#: headings (yellower than Bjornaer's pine) and a lighter heather, the
#: green far darker than the heather.
MERINITA_LIGHT = house(
    "Merinita Light",
    SCRIPTORUM,
    {
        "background": "#F2EDE0",
        "surface": "#E8E2D0",
        "panel": "#D9D1BA",
        "foreground": "#1E231B",
        "primary": "#2A4419",
        "accent": "#A68CC4",
        "heading": "#2A4419",
        "label": "#4A5243",
        "rule": "#C7C0A6",
        "dim": "#596052",
        "text-accent": "#64478A",
        "selection": "#D2CADB",
        "paper-fleck": "#3E4A30",
        "paper-sheen": "#FFFFFF",
        "shadow": "#10180C",
        "button-shadow": "#A8A390",
    },
)

#: House Verditius: unsurpassed makers of enchanted items, craftsmen
#: first (DE p. 17; Houses of Hermes: Mystery Cults p. 107, a hand with a
#: ring on each finger, the five rings Verditius made; Hephaestus's
#: forge). A forge at night: soot, the rings' own gold for headings and a
#: hot copper, the gold far lighter than the copper.
VERDITIUS = house(
    "Verditius",
    SCRIPTORUM_DARK,
    {
        "background": "#17130F",
        "surface": "#201A15",
        "panel": "#2A231C",
        "foreground": "#DCD3C6",
        "primary": "#E6B866",
        "accent": "#8E4A2A",
        "heading": "#E6B866",
        "label": "#A69A8A",
        "rule": "#3A3029",
        "dim": "#978B7B",
        "text-accent": "#E29C70",
        "selection": "#2E241C",
        "paper-fleck": "#000000",
        "paper-sheen": "#C9B49A",
        "shadow": "#000000",
        "button-shadow": "#3A3029",
    },
)

#: Verditius by day: the workshop in daylight. A pale page of wood ash
#: and clay, dark bronze-gold headings and a lighter copper, the bronze
#: far darker than the copper.
VERDITIUS_LIGHT = house(
    "Verditius Light",
    SCRIPTORUM,
    {
        "background": "#EDE6DE",
        "surface": "#E3D9CD",
        "panel": "#D4C6B5",
        "foreground": "#221D18",
        "primary": "#4D3C10",
        "accent": "#C2744C",
        "heading": "#4D3C10",
        "label": "#544A40",
        "rule": "#C4B6A4",
        "dim": "#62574C",
        "text-accent": "#8A4426",
        "selection": "#D9CAB8",
        "paper-fleck": "#4A3A2C",
        "paper-sheen": "#FFFFFF",
        "shadow": "#1A1008",
        "button-shadow": "#ABA191",
    },
)

#: House Ex Miscellanea: a large, diverse gathering of wizards of many
#: traditions, founded by Pralix (DE p. 14; Houses of Hermes: Societates
#: p. 101, the crooked staff; "the whole is composed of many parts"; Cad
#: Gadu an island in a mist-shrouded lake). Morning mist on the lake: a
#: warm linen page, the homespun the patchwork is sewn from (warm, so it
#: never reads as a draft's cool grey-green vellum), lake-slate headings
#: and a lichen ochre, the slate far darker than the ochre.
EX_MISCELLANEA = house(
    "Ex Miscellanea",
    SCRIPTORUM,
    {
        "background": "#EEE6DD",
        "surface": "#E4DACE",
        "panel": "#D6C9B9",
        "foreground": "#1F1D1B",
        "primary": "#24384E",
        "accent": "#A3884A",
        "heading": "#24384E",
        "label": "#504A42",
        "rule": "#C0B3A3",
        "dim": "#5F584F",
        "text-accent": "#6B5524",
        "selection": "#DCE1E8",
        "paper-fleck": "#4C4238",
        "paper-sheen": "#FFFFFF",
        "shadow": "#1A120A",
        "button-shadow": "#ABA290",
    },
)

#: Ex Miscellanea at night: the lake at dusk. A dark slate-water page,
#: pale mist headings and the lichen ochre darker, the mist now far lighter
#: than the ochre.
EX_MISCELLANEA_DARK = house(
    "Ex Miscellanea Dark",
    SCRIPTORUM_DARK,
    {
        "background": "#12181B",
        "surface": "#192125",
        "panel": "#222B30",
        "foreground": "#D8DBD6",
        "primary": "#BFCBD8",
        "accent": "#7A6431",
        "heading": "#BFCBD8",
        "label": "#9DA5A8",
        "rule": "#2F393E",
        "dim": "#8F979A",
        "text-accent": "#D2BC86",
        "selection": "#1E2833",
        "paper-fleck": "#000000",
        # Dim: the mist drifts over the whole page, and a bright one lifts
        # the page so far that a disabled button's words fade into it.
        "paper-sheen": "#303A40",
        "shadow": "#000000",
        "button-shadow": "#2F393E",
    },
)

#: The traditions gathered in Ex Miscellanea, one muted colour each, for
#: its pennants: moss, madder, woad, ochre, heather and stone, apart in
#: lightness as well as hue.
EX_MISCELLANEA_MOTLEY = (
    "#5E7A55",
    "#9C5F4A",
    "#46607E",
    "#B39A5C",
    "#76628E",
    "#8E8A7E",
)

#: House Flambeau: fire and destruction magic, the Order's knights, with a
#: tradition of honour and chivalry (DE p. 14; Houses of Hermes:
#: Societates p. 6, the hourglass; "Unto death, let us charge"). Embers
#: after a battle: an ember-black page, flame headings and a deep crimson,
#: the flame far lighter than the crimson.
FLAMBEAU = house(
    "Flambeau",
    SCRIPTORUM_DARK,
    {
        "background": "#1A1210",
        "surface": "#231916",
        "panel": "#2D211D",
        "foreground": "#E2D6CB",
        "primary": "#F2A65A",
        # Lifted from the deep crimson of blood (#6E1A12), which all but
        # vanishes on the ember-black, to a crimson a frame's rule shows in.
        "accent": "#8E2418",
        "heading": "#F2A65A",
        "label": "#AE9C90",
        "rule": "#3E2C26",
        "dim": "#A08E82",
        "text-accent": "#EE9A7A",
        "selection": "#33201A",
        "paper-fleck": "#000000",
        "paper-sheen": "#D9A27A",
        "shadow": "#000000",
        "button-shadow": "#3E2C26",
    },
)

#: Flambeau by day: a pale parchment that has been near the fire,
#: scorched at its edges and smudged with soot. Burnt-orange headings and
#: a lighter crimson, the burnt orange far darker than the crimson.
FLAMBEAU_LIGHT = house(
    "Flambeau Light",
    SCRIPTORUM,
    {
        "background": "#F3E7D4",
        "surface": "#EBDCC4",
        "panel": "#DFCAA8",
        "foreground": "#2A1C16",
        "primary": "#74340A",
        "accent": "#DE8070",
        "heading": "#74340A",
        "label": "#5E4A3E",
        "rule": "#D2BC9A",
        "dim": "#6A5546",
        "text-accent": "#962E20",
        "selection": "#D6BE9C",
        "paper-fleck": "#3A2418",
        "paper-sheen": "#FFFFFF",
        "shadow": "#1E0C04",
        "button-shadow": "#ACA08E",
    },
)

#: House Jerbiton: the arts and the mundane world, custodians of a magical
#: culture from the cities of the Eastern Empire (DE p. 15; Houses of
#: Hermes: Societates p. 39, a pennant flown from a tower, often marked
#: with mercury's sign; "Beauty is all that pleases"). A Byzantine
#: scriptorium by day: fine cream vellum, imperial purple headings and a
#: mosaic teal, the purple far darker than the teal.
JERBITON = house(
    "Jerbiton",
    SCRIPTORUM,
    {
        "background": "#F5F0E5",
        "surface": "#ECE4D2",
        "panel": "#DED3BA",
        "foreground": "#221C22",
        "primary": "#56204D",
        "accent": "#3E8C88",
        "heading": "#56204D",
        "label": "#544A52",
        "rule": "#CDBFA6",
        "dim": "#625860",
        "text-accent": "#2A6461",
        "selection": "#E8DDE6",
        "paper-fleck": "#4A3E48",
        "paper-sheen": "#FFFFFF",
        "shadow": "#160A14",
        "button-shadow": "#ADA493",
    },
)

#: Jerbiton at night: a Byzantine hall by candle. A dark porphyry page,
#: pale lilac headings and the mosaic teal deeper, the lilac now far
#: lighter than the teal.
JERBITON_DARK = house(
    "Jerbiton Dark",
    SCRIPTORUM_DARK,
    {
        "background": "#1A1218",
        "surface": "#22181F",
        "panel": "#2C2029",
        "foreground": "#E0D6DA",
        "primary": "#E0BCD9",
        "accent": "#2C6B66",
        "heading": "#E0BCD9",
        "label": "#ACA0A8",
        "rule": "#3C2D38",
        "dim": "#9D919A",
        "text-accent": "#8CCFC9",
        "selection": "#3A2836",
        "paper-fleck": "#000000",
        "paper-sheen": "#C8B4C0",
        "shadow": "#000000",
        "button-shadow": "#3C2D38",
    },
)

#: House Diedne: the pagan House, Renounced and destroyed in the Schism
#: War, its leaders perhaps waiting in a regio (DE p. 12); its symbol
#: struck from the records (Houses of Hermes, 3rd edition, p. 137) and
#: forbidden to show (Against the Dark p. 33). No colours survive, so
#: these are suggestions: a forbidden book by a covered lamp, scraped
#: dark vellum, bone ink, headings in a pale ash-grey like faded chalk and
#: an oak-gall brown for frame and rules, the ash far lighter than the
#: brown.
DIEDNE = house(
    "Diedne",
    SCRIPTORUM_DARK,
    {
        "background": "#17150F",
        "surface": "#1F1C15",
        "panel": "#29251C",
        "foreground": "#D6CFBF",
        "primary": "#BFC2BE",
        "accent": "#6B5232",
        "heading": "#BFC2BE",
        "label": "#9C9483",
        "rule": "#38332A",
        "dim": "#8E8676",
        "text-accent": "#C2A878",
        "selection": "#2A2924",
        "paper-fleck": "#000000",
        "paper-sheen": "#C8BFA8",
        "shadow": "#000000",
        "button-shadow": "#38332A",
    },
)

#: Diedne by day: the palimpsest in daylight. Scraped pale vellum, a
#: little greyer than Scriptorum's, charcoal-ash headings and a lighter
#: oak-gall brown, the charcoal far darker than the brown.
DIEDNE_LIGHT = house(
    "Diedne Light",
    SCRIPTORUM,
    {
        "background": "#EDE9DF",
        "surface": "#E3DED1",
        "panel": "#D4CEBE",
        "foreground": "#221F19",
        "primary": "#363A35",
        "accent": "#B89A70",
        "heading": "#363A35",
        "label": "#57524A",
        "rule": "#C8C1B0",
        "dim": "#645E54",
        "text-accent": "#6B5232",
        "selection": "#D9D2C2",
        "paper-fleck": "#3A342A",
        "paper-sheen": "#FFFFFF",
        "shadow": "#14100A",
        "button-shadow": "#A9A396",
    },
)

#: The stones set at Verditius's frame corners beside the family's rings:
#: a sapphire's light facet and its deep, apart from the copper and gold
#: in lightness.
VERDITIUS_GEM, VERDITIUS_GEM_DEEP = "#A9C4EC", "#24406E"

#: The colours of Mercere's mark in its seal, the book's own (Houses of
#: Hermes: True Lineages p. 78): the coin's yellow and the potsherd's
#: blue, on the cap's red (the theme's heading).
MERCERE_COIN, MERCERE_POTSHERD = "#E2B83C", "#2C5AA0"

#: The House themes' palettes, in the order the Settings window lists them.
HOUSES: tuple[Palette, ...] = (
    BONISAGUS,
    GUERNICUS,
    MERCERE,
    TREMERE,
    BJORNAER,
    CRIAMON,
    MERINITA,
    VERDITIUS,
    EX_MISCELLANEA,
    FLAMBEAU,
    JERBITON,
    TYTALUS,
    DIEDNE,
)

#: Each theme's light palette and its dark one, by the theme's name, in the
#: order the Settings window lists them: Scriptorum, then the Houses. A
#: House's own palette is the one its mood was designed in; the other is
#: the same House at the other time of day.
LIGHT_AND_DARK: dict[str, tuple[Palette, Palette]] = {
    SCRIPTORUM.name: (SCRIPTORUM, SCRIPTORUM_DARK),
    BONISAGUS.name: (BONISAGUS, BONISAGUS_DARK),
    GUERNICUS.name: (GUERNICUS, GUERNICUS_DARK),
    MERCERE.name: (MERCERE, MERCERE_DARK),
    TREMERE.name: (TREMERE_LIGHT, TREMERE),
    BJORNAER.name: (BJORNAER, BJORNAER_DARK),
    CRIAMON.name: (CRIAMON_LIGHT, CRIAMON),
    MERINITA.name: (MERINITA_LIGHT, MERINITA),
    VERDITIUS.name: (VERDITIUS_LIGHT, VERDITIUS),
    EX_MISCELLANEA.name: (EX_MISCELLANEA, EX_MISCELLANEA_DARK),
    FLAMBEAU.name: (FLAMBEAU_LIGHT, FLAMBEAU),
    JERBITON.name: (JERBITON, JERBITON_DARK),
    TYTALUS.name: (TYTALUS_LIGHT, TYTALUS),
    DIEDNE.name: (DIEDNE_LIGHT, DIEDNE),
}

#: Each House palette's In Creation twin, light or dark, made from its own
#: colours. Scriptorum, first, has its twins drawn by hand.
for _light_and_dark in list(LIGHT_AND_DARK.values())[1:]:
    for _house_palette in _light_and_dark:
        IN_CREATION[_house_palette.name] = cooled(_house_palette)

#: The theme each palette belongs to, by the palette's name (In Play).
_THEME_OF: dict[str, str] = {
    p.name: theme for theme, pair in LIGHT_AND_DARK.items() for p in pair
}
#: Each theme's palettes by name (In Play).
_NAMED: dict[str, Palette] = {
    p.name: p for pair in LIGHT_AND_DARK.values() for p in pair
}


class ThemeChoice(NamedTuple):
    """A theme, by name, and whether it is drawn dark."""

    name: str
    dark: bool


def theme_named(name: object) -> ThemeChoice | None:
    """The theme a saved name means and the brightness that name is drawn
    in: a theme's own name in its mood's ("Tremere" dark), or one of its
    palettes' (an old "Scriptorum Dark", Scriptorum dark); None for a name
    no theme has. A drafting twin's name is never saved, so means none."""
    found = _NAMED.get(name) if isinstance(name, str) else None
    if found is None:
        return None
    return ThemeChoice(_THEME_OF[found.name], found.dark)


def in_brightness(theme: str, dark: bool) -> Palette:
    """The theme called `theme` light or dark (In Play); Scriptorum's for
    a name no theme has."""
    light, night = LIGHT_AND_DARK.get(theme, LIGHT_AND_DARK[SCRIPTORUM.name])
    return night if dark else light


def theme_of(p: Palette) -> str:
    """The name of the theme palette `p` belongs to, In Play or In
    Creation (Scriptorum for Scriptorum Dark); its own name for a palette
    no theme has."""
    name = p.name.removesuffix(" Drafting")
    return _THEME_OF.get(name, name)


#: The pigments an illuminated initial takes in a House's theme, over
#: PIGMENTS: its ground's two colours (lapis and vermilion in Scriptorum).
HOUSE_PIGMENTS: dict[str, dict[str, str]] = {
    # Lapis and a deep sea-green, cool as the House's ink.
    BONISAGUS.name: {
        "vermilion": "#1F6A6E",
        "vermilion-deep": "#0F3E42",
    },
    # The violet of the cave and the verdigris of Kronos's serpent coils.
    CRIAMON.name: {
        "lapis": "#4A3478",
        "lapis-deep": "#271B45",
        "vermilion": "#2F7A68",
        "vermilion-deep": "#16443A",
        "knot-ground": "#140E22",
    },
    # The two claimants' colours, quartered against each other: a light
    # amethyst against a dark verdigris, apart in lightness as in hue.
    TYTALUS.name: {
        "lapis": "#8A62D0",
        "lapis-deep": "#5A3A96",
        "vermilion": "#1F5243",
        "vermilion-deep": "#0C2620",
        "knot-ground": "#0E1215",
    },
    # Ash over oak-gall.
    DIEDNE.name: {
        "lapis": "#8F928E",
        "lapis-deep": "#55574F",
        "vermilion": "#6B5232",
        "vermilion-deep": "#3E2E1A",
        "knot-ground": "#100E09",
    },
    # The judges' indigo and the scales' bronze.
    GUERNICUS.name: {
        "lapis": "#2E2A55",
        "lapis-deep": "#1A1733",
        "vermilion": "#9C7A3C",
        "vermilion-deep": "#5E4720",
        "knot-ground": "#14122A",
    },
    # The Redcap's red and the potsherd's blue.
    MERCERE.name: {
        "lapis": "#3F69B0",
        "lapis-deep": "#284880",
        "vermilion": "#6E1414",
        "vermilion-deep": "#4A0C0C",
    },
    # Pale steel over dried-blood rust, a light and a dark ground.
    TREMERE.name: {
        "lapis": "#5C6B7E",
        "lapis-deep": "#36404D",
        "vermilion": "#7A3328",
        "vermilion-deep": "#4A1C15",
        "knot-ground": "#101216",
    },
    # The pine and the bear-brown ochre.
    BJORNAER.name: {
        "lapis": "#22402C",
        "lapis-deep": "#12261A",
        "vermilion": "#A9773C",
        "vermilion-deep": "#6A4820",
        "knot-ground": "#13241A",
    },
    # Moonlit green-silver against heather violet, a light and a dark
    # ground.
    MERINITA.name: {
        "lapis": "#8FAE80",
        "lapis-deep": "#4F6B45",
        "vermilion": "#7E5E9C",
        "vermilion-deep": "#4A3460",
        "knot-ground": "#0C120D",
    },
    # Hot copper and a soot-blue steel.
    VERDITIUS.name: {
        "lapis": "#2E3A48",
        "lapis-deep": "#19212B",
        "vermilion": "#8E4A2A",
        "vermilion-deep": "#552A16",
        "knot-ground": "#100C09",
    },
    # The lake's slate and the lichen's ochre.
    EX_MISCELLANEA.name: {
        "lapis": "#24384E",
        "lapis-deep": "#142233",
        "vermilion": "#A3884A",
        "vermilion-deep": "#665429",
        "knot-ground": "#101A26",
    },
    # Crimson and flame, quartered as a knight's shield.
    FLAMBEAU.name: {
        "lapis": "#6E1A12",
        "lapis-deep": "#420D08",
        "vermilion": "#E08A3C",
        "vermilion-deep": "#A2561C",
        "knot-ground": "#120B09",
    },
    # Imperial purple and the mosaic's teal.
    JERBITON.name: {
        "lapis": "#56204D",
        "lapis-deep": "#36122F",
        "vermilion": "#3E8C88",
        "vermilion-deep": "#245654",
        "knot-ground": "#2A0F25",
    },
}


#: Where a House's initial is ground otherwise by night, over its
#: HOUSE_PIGMENTS: colours that stand off the dark page.
DARK_HOUSE_PIGMENTS: dict[str, dict[str, str]] = {
    # A lighter lake slate, and the lichen grey-green, its hue away from
    # the gold letter's.
    EX_MISCELLANEA.name: {
        "lapis": "#5A7A98",
        "lapis-deep": "#3A566F",
        "vermilion": "#8A9868",
        "vermilion-deep": "#56603E",
    },
}


def pigments(p: Palette) -> dict[str, str]:
    """An illuminated initial's pigments on palette `p`'s page."""
    own = HOUSE_PIGMENTS.get(theme_of(p), {})
    night = DARK_HOUSE_PIGMENTS.get(theme_of(p), {}) if p.dark else {}
    return {**PIGMENTS, **own, **night}


#: A House theme's metal for the frames, rods and rims the desktop gilds,
#: (stop, colour) as BURNISH: a House whose accent is not gold works them
#: in its own accent, so no Scriptorum gold strays onto its page.
HOUSE_METAL: dict[str, tuple[tuple[float, str], ...]] = {
    # Harpax's verdigris, burnished: dark, its accent, a pale glint, back.
    TYTALUS.name: (
        (0.00, "#0C2620"),
        (0.25, "#28654F"),
        (0.45, "#6FA894"),
        (0.60, "#28654F"),
        (1.00, "#0C2620"),
    ),
    # The scales' bronze, burnished.
    GUERNICUS.name: (
        (0.00, "#4E3712"),
        (0.25, "#9C7A3C"),
        (0.45, "#D9BE86"),
        (0.60, "#9C7A3C"),
        (1.00, "#4E3712"),
    ),
    # The yellow of the Redcap's coin, the House's only warm metal.
    MERCERE.name: (
        (0.00, "#7A5A10"),
        (0.25, "#D6AE34"),
        (0.45, "#F8E39A"),
        (0.60, "#D6AE34"),
        (1.00, "#7A5A10"),
    ),
    # Polished steel.
    TREMERE.name: (
        (0.00, "#2B3038"),
        (0.25, "#7E8894"),
        (0.45, "#DDE4EC"),
        (0.60, "#7E8894"),
        (1.00, "#2B3038"),
    ),
    # Bear-brown ochre, worn like an oiled hide.
    BJORNAER.name: (
        (0.00, "#5A3C16"),
        (0.25, "#A9773C"),
        (0.45, "#DDBB8A"),
        (0.60, "#A9773C"),
        (1.00, "#5A3C16"),
    ),
    # Moonlit green-silver.
    MERINITA.name: (
        (0.00, "#3A4A36"),
        (0.25, "#8FAE80"),
        (0.45, "#E4F0DA"),
        (0.60, "#8FAE80"),
        (1.00, "#3A4A36"),
    ),
    # The rings' own gold, warmer and deeper than Scriptorum's gilt.
    VERDITIUS.name: (
        (0.00, "#6A3E14"),
        (0.25, "#C68E3A"),
        (0.45, "#F0CB86"),
        (0.60, "#C68E3A"),
        (1.00, "#6A3E14"),
    ),
    # Lichen ochre.
    EX_MISCELLANEA.name: (
        (0.00, "#5A4820"),
        (0.25, "#A3884A"),
        (0.45, "#DCCB9C"),
        (0.60, "#A3884A"),
        (1.00, "#5A4820"),
    ),
    # Flame, from ember to white heat.
    FLAMBEAU.name: (
        (0.00, "#5A1E0C"),
        (0.25, "#D9772E"),
        (0.45, "#FFD9A0"),
        (0.60, "#D9772E"),
        (1.00, "#5A1E0C"),
    ),
    # Oak-gall, as the ink dries brown.
    DIEDNE.name: (
        (0.00, "#2E2214"),
        (0.25, "#6B5232"),
        (0.45, "#B89C70"),
        (0.60, "#6B5232"),
        (1.00, "#2E2214"),
    ),
    # Glazed teal tesserae.
    JERBITON.name: (
        (0.00, "#1C4442"),
        (0.25, "#3E8C88"),
        (0.45, "#A8DCD8"),
        (0.60, "#3E8C88"),
        (1.00, "#1C4442"),
    ),
}


def metal(p: Palette) -> tuple[tuple[float, str], ...]:
    """The metal palette `p`'s theme gilds with: BURNISH, or its House's
    own."""
    return HOUSE_METAL.get(theme_of(p), BURNISH)


#: An illuminated initial's pigments (illumination.py): Scriptorum's, the
#: same in either brightness, as a painted letter is the same colours on
#: any page. A House's theme may grind its own (HOUSE_PIGMENTS), and its
#: night its own again (DARK_HOUSE_PIGMENTS).
PIGMENTS = {
    "lapis": "#1E3F8A",
    "lapis-deep": "#132A5E",
    "vermilion": "#B3261E",
    "vermilion-deep": "#7E1712",
    "verdigris": "#2F7A55",
    "verdigris-light": "#A9D8B8",
    "ink": "#2A1A0C",
    "lead-white": "#FBF6E9",
    # The knotwork band's ground, darker than the lapis so the gold shows.
    "knot-ground": "#10203F",
    "gold": "#E3B341",
    "gold-light": "#FFE9A0",
    "gold-dark": "#7A5212",
    "garnet-light": "#F08A80",
    "glow": "#F2C94C",
}

#: The pigments of things drawn on a fight's and a siege's page and on the
#: season medallions (gui/conflicts.py, gui/medallions.py): stone, timber,
#: steel, water, wax and glass are their own colours in either theme.
DRAWN = {
    "lead": "#2A2420",
    "copper": "#5E4410",
    "glass-gold": "#F2C230",
    "turquoise": "#3FA7A0",
    "enamel-white": "#F4F1E8",
    "engraving": "#7A5A14",
    "timber": "#4A3324",
    "snow": "#FFFFFF",
    "stone": "#CDBFA6",
    "stone-dark": "#8C7B62",
    "stone-light": "#E6DAC2",
    "seal-ink": "#3B2414",
    "seal-gold-light": "#F2E3B6",
    "seal-gold": "#C9A55A",
    "seal-grey-light": "#E8DCCB",
    "seal-grey": "#8C7E6E",
    "medium-wound": "#A35A1A",
    "steel-light": "#E9E7E1",
    "steel": "#8C939B",
    "river": "#6E8FB0",
    "river-light": "#A9C1D6",
    # A written Handout's Stationery over the laid paper (gui/handout_page.py):
    # a vellum's warm skin, a letter's fresh paper, a proclamation's parchment.
    "vellum": "#E8D6A8",
    "letter-paper": "#FBF6E9",
    "proclamation": "#D9BF86",
}


#: Each set of medallions' pigments by season, shaped as that set draws.
GLASS_PIGMENTS: dict[Season, tuple[str, str, str, str]] = {
    "Spring": ("#8FC27A", "#5E9A4C", "#E2C04A", "#D9718C"),
    "Summer": ("#4F86C6", "#2E5E9E", "#C8352B", "#F2C230"),
    "Autumn": ("#D99A45", "#A8642A", "#7A2A22", "#6B3A86"),
    "Winter": ("#3E62A3", "#26437A", "#D9E3EE", "#EEF4FA"),
}
WAX_PIGMENTS: dict[Season, str] = {
    "Spring": "#3F7A3A",
    "Summer": "#B0281E",
    "Autumn": "#8A4A1C",
    "Winter": "#2B4C7E",
}
ENAMEL_PIGMENTS: dict[Season, str] = {
    "Spring": "#2E7D5B",
    "Summer": "#1F4E9C",
    "Autumn": "#7A2E1E",
    "Winter": "#1B2F66",
}
SKY_PIGMENTS: dict[Season, tuple[str, str, str]] = {
    "Spring": ("#9CC3E0", "#E8F0E0", "#7FA857"),
    "Summer": ("#3F7EC2", "#BFD8EE", "#C9A949"),
    "Autumn": ("#B9A27A", "#EAD9B6", "#8E6A2E"),
    "Winter": ("#7A8FA8", "#D9DFE6", "#F2F2F0"),
}
CROWNS_PIGMENTS: dict[Season, str] = {
    "Spring": "#9CCB6B",
    "Summer": "#3F7A3A",
    "Autumn": "#B5652A",
}
SCENE_PIGMENTS: dict[Season, str] = {
    "Spring": "#D9718C",
    "Summer": "#F2C230",
    "Autumn": "#6B3A86",
    "Winter": "#FFFFFF",
}
WASH_PIGMENTS: dict[Season, str] = {
    "Spring": "#7FA857",
    "Summer": "#D9A62E",
    "Autumn": "#B5652A",
    "Winter": "#6F8FB4",
}

#: The season dial's weather (gui/season_weather.py): autumn's maple
#: leaves in red, orange and yellow, each (fill, veins, stem); winter's
#: snowflake and its under-stroke on a light theme; the small round
#: flakes, white, edged blue-grey on a light theme; then spring's petals
#: and dandelion seed, and summer's haze, below.
MAPLE_LEAVES = (
    ("#D9432B", "#8C2318", "#7A1C1C"),
    ("#D9761F", "#8F4A12", "#7A3E10"),
    ("#E0B02A", "#9A7614", "#7D5F10"),
)
SNOWFLAKE = "#AEE2FF"
SNOWFLAKE_EDGE = "#5F7890"
SNOW = "#FFFFFF"
SNOW_EDGE = "#7D8FA3"
#: Spring's notched petals in pink, sky blue, buttercup yellow and lilac,
#: each (fill, edge); never white, which reads as snow. And the dandelion
#: seed: its pale tuft, its stalk, its brown seed, and the grey it is
#: outlined in on a light theme.
PETALS = (
    ("#F4A6B8", "#C9707F"),
    ("#7DB4E6", "#4A82B8"),
    ("#F2CF4A", "#B8932A"),
    ("#B9A2DE", "#8A6FB5"),
)
SEED_TUFT = "#F4F1EA"
SEED_STALK = "#D8CFAF"
SEED_BODY = "#8C6D46"
SEED_EDGE = "#8A8170"
#: Summer's faint warm haze over the foot of the leaf, under its shimmer.
HEAT_HAZE = "#F2B33D"

#: Burnished gold along a gradient, (stop, colour): dark ochre, bright
#: yellow, a white glint, and back, so the gold seems to catch the light.
BURNISH = (
    (0.00, "#7A5212"),
    (0.18, "#C9971F"),
    (0.32, "#F7DA6A"),
    (0.40, "#FFF6C8"),
    (0.48, "#F2C94C"),
    (0.66, "#B07D18"),
    (0.80, "#E8BF45"),
    (0.90, "#FFE89A"),
    (1.00, "#8A5D14"),
)


def wash_style(p: Palette, alpha: int = WASH) -> str:
    """A chosen row's background in a style sheet: the accent's gold at
    `alpha` at its left, fading to nothing at its right."""
    gilt = p["accent"].lstrip("#")
    return (
        "qlineargradient(x1:0, y1:0, x2:1, y2:0,"
        f" stop:0 #{alpha:02X}{gilt}, stop:1 #00{gilt})"
    )


#: Murex purple, the drop-downs' ink (choices.py): on parchment, and
#: lighter on the dark page.
MUREX = ("#6B3F9E", "#B993E6")


def murex(p: Palette) -> str:
    """The drop-downs' purple in palette `p`."""
    return MUREX[p.dark]


#: The colour each heraldic tincture (arms.TINCTURES) is painted in, the
#: same in every theme: arms are the bearer's, not the theme's.
TINCTURES: dict[str, str] = {
    "Or": "#d4a72c",
    "Argent": "#f1ede2",
    "Gules": "#b8282e",
    "Azure": "#2556a8",
    "Vert": "#2e8540",
    "Sable": "#262322",
    "Purpure": "#6b3f9e",
    # A fur is painted as its ground and spots (arms.FURS); this is the
    # ground, for anything that shows one colour for it.
    "Ermine": "#f1ede2",
}


#: The opening card's colours: gold and parchment on the dark of the hall,
#: whatever the theme, as a cover page would be.
OPENING_CARD: dict[str, str] = {
    "gold": "#e7c56a",
    "parchment": "#e9dcc0",
    "numbers": "#c9b98f",
    "button": "#d9b04a",
    "button-text": "#2a1d0a",
    "dark": "#1e1610",
    "darker": "#080604",
}

#: A House theme's opening card, over OPENING_CARD: the same cover page in
#: the House's own metal and night.
HOUSE_CARDS: dict[str, dict[str, str]] = {
    BONISAGUS.name: {
        "gold": "#E6CD7E",
        "parchment": "#E8E4D6",
        "numbers": "#B9BBAE",
        "button": "#D7B95C",
        "button-text": "#121A2C",
        "dark": "#0E1730",
        "darker": "#04070F",
    },
    CRIAMON.name: {
        "gold": "#E3B07A",
        "parchment": "#E2DACA",
        "numbers": "#B2A6BE",
        "button": "#C9955A",
        "button-text": "#1A1320",
        "dark": "#14101C",
        "darker": "#040306",
    },
    DIEDNE.name: {
        "gold": "#C9CBC6",
        "parchment": "#D6CFBF",
        "numbers": "#9C9483",
        "button": "#8A6C44",
        "button-text": "#100E09",
        "dark": "#17150F",
        "darker": "#050403",
    },
    TYTALUS.name: {
        "gold": "#D9C27E",
        "parchment": "#DCD8CC",
        "numbers": "#A9B3B9",
        "button": "#9C78C8",
        "button-text": "#0E1215",
        "dark": "#101519",
        "darker": "#030506",
    },
    GUERNICUS.name: {
        "gold": "#D9BE86",
        "parchment": "#E6E3DA",
        "numbers": "#B5B1A6",
        "button": "#B8975A",
        "button-text": "#14121C",
        "dark": "#16142A",
        "darker": "#05040B",
    },
    MERCERE.name: {
        "gold": "#E2B83C",
        "parchment": "#EDE5D2",
        "numbers": "#C2B596",
        "button": "#E2B83C",
        "button-text": "#221C14",
        "dark": "#2A0E0E",
        "darker": "#0A0303",
    },
    TREMERE.name: {
        "gold": "#C8D3E0",
        "parchment": "#D9DCDF",
        "numbers": "#9AA1AA",
        "button": "#8E9AA8",
        "button-text": "#101216",
        "dark": "#14161A",
        "darker": "#040506",
    },
    BJORNAER.name: {
        "gold": "#DDBB8A",
        "parchment": "#E9E3D5",
        "numbers": "#B8AF9C",
        "button": "#A9773C",
        "button-text": "#14100A",
        "dark": "#14261A",
        "darker": "#050A06",
    },
    MERINITA.name: {
        "gold": "#CDE3BE",
        "parchment": "#D8DDD0",
        "numbers": "#9EAA98",
        "button": "#9C82BA",
        "button-text": "#0C120D",
        "dark": "#111813",
        "darker": "#030504",
    },
    VERDITIUS.name: {
        "gold": "#E6B866",
        "parchment": "#DCD3C6",
        "numbers": "#A69A8A",
        "button": "#C68E3A",
        "button-text": "#17130F",
        "dark": "#1E1611",
        "darker": "#060403",
    },
    EX_MISCELLANEA.name: {
        "gold": "#DCCB9C",
        "parchment": "#E6E7E1",
        "numbers": "#B1B4AC",
        "button": "#A3884A",
        "button-text": "#0C1218",
        "dark": "#18222E",
        "darker": "#05080C",
    },
    FLAMBEAU.name: {
        "gold": "#F2A65A",
        "parchment": "#E2D6CB",
        "numbers": "#AE9C90",
        "button": "#D9772E",
        "button-text": "#1A1210",
        "dark": "#1E1210",
        "darker": "#070403",
    },
    JERBITON.name: {
        "gold": "#A8DCD8",
        "parchment": "#F0EADC",
        "numbers": "#C2B6A0",
        "button": "#3E8C88",
        "button-text": "#160A14",
        "dark": "#2A1026",
        "darker": "#0B040A",
    },
}


def opening_card(p: Palette) -> dict[str, str]:
    """The opening card's colours under palette `p`'s theme."""
    own = HOUSE_CARDS.get(theme_of(p), {})
    return {**OPENING_CARD, **own}
