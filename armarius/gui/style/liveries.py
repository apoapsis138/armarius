"""The desktop's themes, by name: Scriptorum, and a House theme for each
House that has one, each light or dark.

A theme is its light and its dark palette (shared data, the pairing in
`style.palettes.LIGHT_AND_DARK`), each with its drafting twin; the group
the Settings window lists it under (the House family, or Scriptorum's
own); and its look (look.py), which paints its pages in either
brightness and carries its House's mark. The registry is a plain tuple
read in order: the Settings window lists it, and a page asks which theme a
palette belongs to (`of_palette`), so a new House theme appears everywhere
once it is added here.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ...artwork import DRAWN, HOUSE_SIGNS, HOUSE_SYMBOLS, SIGIL
from ...style.palettes import (
    BJORNAER,
    BONISAGUS,
    CRIAMON,
    DIEDNE,
    EX_MISCELLANEA,
    FLAMBEAU,
    GUERNICUS,
    JERBITON,
    MERCERE,
    MERINITA,
    SCRIPTORUM,
    TREMERE,
    TYTALUS,
    VERDITIUS,
    Palette,
    for_mode,
    in_brightness,
    theme_named,
    theme_of,
)
from . import diedne, mystery_cults, societates, true_lineages
from .look import Look

#: The groups the themes are listed under, in order: Scriptorum's own,
#: then the three House families (DE p. 12), then the House the Order
#: Renounced, which belongs to none.
SCRIPTORUM_GROUP = "Scriptorum"
TRUE_LINEAGES = "True Lineages"
MYSTERY_CULTS = "Mystery Cults"
SOCIETATES = "Societates"
RENOUNCED = "Renounced"
GROUPS = (SCRIPTORUM_GROUP, TRUE_LINEAGES, MYSTERY_CULTS, SOCIETATES, RENOUNCED)


@dataclass(frozen=True)
class Theme:
    """One theme the desktop can be drawn in, light or dark."""

    #: Its name, as the Settings window lists it ("Scriptorum", "Tremere").
    name: str
    #: The group it is listed under (GROUPS).
    group: str
    #: How it paints a page (look.py): Scriptorum's own look, or a
    #: House family's form with the House's texture and mark. The same in
    #: either brightness.
    look: Look
    #: A few words on its look, for the Settings window.
    blurb: str = ""

    @property
    def own_dark(self) -> bool:
        """Whether its mood was designed dark: the brightness of its own
        palette, the one named as the theme (Scriptorum's is light)."""
        found = theme_named(self.name)
        assert found is not None, f"{self.name} has no palette of its name"
        return found.dark

    def palette_for(self, dark: bool, in_creation: bool = False) -> Palette:
        """Its palette, light or `dark`, for a record In Play or (with
        `in_creation`) its drafting twin."""
        return for_mode(in_brightness(self.name, dark), in_creation)

    @property
    def palettes(self) -> tuple[Palette, ...]:
        """Every palette it can be drawn in: light and dark, each In Play
        and In Creation."""
        return tuple(
            self.palette_for(dark, drafting)
            for dark in (False, True)
            for drafting in (False, True)
        )

    @property
    def mark(self) -> Path | None:
        """Its House's mark (an SVG in currentColor), or None."""
        return self.look.mark


def house_mark(house: str) -> Path:
    """The SVG of `house`'s symbol."""
    return HOUSE_SYMBOLS[f"house_{house}"]


def house_sign(house: str) -> Path:
    """The borderless SVG of `house`'s sign."""
    return HOUSE_SIGNS[f"house_{house}"]


#: Scriptorum's look, shared by its two themes and a printed page: no
#: House, so the Order of Hermes's sigil is its Inspector's watermark.
SCRIPTORUM_LOOK = Look(watermark=SIGIL)

THEMES: tuple[Theme, ...] = (
    Theme(
        SCRIPTORUM.name,
        SCRIPTORUM_GROUP,
        SCRIPTORUM_LOOK,
        "Aged parchment and iron gall ink, or vellum by candlelight",
    ),
    Theme(
        BONISAGUS.name,
        TRUE_LINEAGES,
        true_lineages.Bonisagus(
            house_mark("bonisagus"), sign_mark=house_sign("bonisagus")
        ),
        "Clean vellum or Durenmar's library by night, the crossed keys",
    ),
    Theme(
        GUERNICUS.name,
        TRUE_LINEAGES,
        true_lineages.Guernicus(
            house_mark("guernicus"), sign_mark=house_sign("guernicus")
        ),
        "Veined marble or a court by lamplight, indigo and bronze scales",
    ),
    Theme(
        MERCERE.name,
        TRUE_LINEAGES,
        true_lineages.Mercere(house_mark("mercere"), sign_mark=house_sign("mercere")),
        "Folded letters by day or a waystation by night, cap and coin",
    ),
    Theme(
        TREMERE.name,
        TRUE_LINEAGES,
        true_lineages.Tremere(house_mark("tremere"), sign_mark=house_sign("tremere")),
        "Iron and Roman flagstones, by night or by day",
    ),
    Theme(
        BJORNAER.name,
        MYSTERY_CULTS,
        mystery_cults.Bjornaer(
            house_mark("bjornaer"), sign_mark=house_sign("bjornaer")
        ),
        "A stitched hide or a bear's pelt by night, pine and the cone",
    ),
    Theme(
        CRIAMON.name,
        MYSTERY_CULTS,
        mystery_cults.Criamon(house_mark("criamon"), sign_mark=house_sign("criamon")),
        "A cave's dark or its sunlit mouth, and the Eye of Time",
    ),
    Theme(
        MERINITA.name,
        MYSTERY_CULTS,
        mystery_cults.Merinita(
            house_mark("merinita"), sign_mark=house_sign("merinita")
        ),
        "Oak leaves at twilight or midday, green and heather",
    ),
    Theme(
        VERDITIUS.name,
        MYSTERY_CULTS,
        mystery_cults.Verditius(
            house_mark("verditius"), sign_mark=house_sign("verditius")
        ),
        "A forge by night or day, the five rings, gems and tools",
    ),
    Theme(
        EX_MISCELLANEA.name,
        SOCIETATES,
        societates.ExMiscellanea(
            house_mark("ex_miscellanea"), sign_mark=house_sign("ex_miscellanea")
        ),
        "Patchwork pages in the lake's mist or its dusk, the crooked staff",
    ),
    Theme(
        FLAMBEAU.name,
        SOCIETATES,
        societates.Flambeau(house_mark("flambeau"), sign_mark=house_sign("flambeau")),
        "Embers by night, scorched parchment by day, the hourglass",
    ),
    Theme(
        JERBITON.name,
        SOCIETATES,
        societates.Jerbiton(house_mark("jerbiton"), sign_mark=house_sign("jerbiton")),
        "Cream vellum or porphyry by candle, a tapestry, purple and teal",
    ),
    Theme(
        TYTALUS.name,
        SOCIETATES,
        societates.Tytalus(house_mark("tytalus"), sign_mark=house_sign("tytalus")),
        "Storm or its clearing, the spira, violet set against green",
    ),
    Theme(
        DIEDNE.name,
        RENOUNCED,
        diedne.Diedne(DRAWN / "diedne.svg"),
        "A palimpsest by a covered lamp or daylight, ash and oak-gall",
    ),
)

#: Built-in House palettes whose texture fades below 1.0 to keep TEXT READABLE.
_FADED_STRENGTHS: dict[str, dict[str, float]] = {
    BJORNAER.name: {"Bjornaer Drafting": 0.7**2},
    EX_MISCELLANEA.name: {
        "Ex Miscellanea": 0.7,
        "Ex Miscellanea Drafting": 0.7,
    },
    FLAMBEAU.name: {
        "Flambeau Light": 0.7**3,
        "Flambeau Light Drafting": 0.7**5,
    },
    TYTALUS.name: {
        "Tytalus Light": 0.7,
        "Tytalus Light Drafting": 0.7**2,
    },
}

for _theme in THEMES:
    _theme.look.register_builtin(_theme.name, _FADED_STRENGTHS.get(_theme.name))

#: Each theme by its name.
_BY_NAME: dict[str, Theme] = {theme.name: theme for theme in THEMES}


def named(name: str | None) -> Theme | None:
    """The theme called `name`, or None when there is none."""
    return _BY_NAME.get(name or "")


def of_palette(p: Palette) -> Theme:
    """The theme palette `p` is drawn from (light or dark, In Play or In
    Creation); Scriptorum's for a palette no theme has (a printed page's)."""
    return _BY_NAME.get(theme_of(p), THEMES[0])


def look(p: Palette) -> Look:
    """How a page in palette `p` is painted: its theme's look."""
    return of_palette(p).look
