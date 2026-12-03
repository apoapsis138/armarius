"""The desktop's themes, by name: Scriptorum, and a House theme for each
House that has one, each light or dark.

A theme is its light and its dark palette (shared data, the pairing in
`style.palettes.LIGHT_AND_DARK`), each with its drafting twin; the group
the Settings window lists it under (the House family, or Scriptorum's
own); and its look (families.py), which paints its pages in either
brightness and carries its House's mark. The registry is a plain tuple
read in order: the Settings window lists it, and a page asks which theme a
palette belongs to (`of_palette`), so a new House theme appears everywhere
once it is added here.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ...artwork import DRAWN, SIGIL, SYMBOLS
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
from . import families
from .families import Look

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
    #: How it paints a page (families.py): Scriptorum's own look, or a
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
        return found[1]

    def palette_for(self, dark: bool, in_creation: bool = False) -> Palette:
        """Its palette, light or `dark`, for a record In Play or (with
        `in_creation`) its drafting twin."""
        return for_mode(in_brightness(self.name, dark), in_creation)

    @property
    def palettes(self) -> tuple[Palette, ...]:
        """Every palette it can be drawn in, each once: light and dark, In
        Play and In Creation (a House not yet paired has two)."""
        drawn: list[Palette] = []
        for dark in (False, True):
            for drafting in (False, True):
                p = self.palette_for(dark, drafting)
                if all(p is not seen for seen in drawn):
                    drawn.append(p)
        return tuple(drawn)

    @property
    def palette(self) -> Palette:
        """Its palette In Play in its own mood's brightness."""
        return self.palette_for(self.own_dark)

    @property
    def drafting(self) -> Palette:
        """Its drafting twin in its own mood's brightness."""
        return self.palette_for(self.own_dark, in_creation=True)

    @property
    def mark(self) -> Path | None:
        """Its House's mark (an SVG in currentColor), or None."""
        return self.look.mark


def house_mark(house: str) -> Path:
    """The SVG of `house`'s symbol (Guernicus's is the Quaesitor's)."""
    name = "quaesitor" if house == "guernicus" else house
    return SYMBOLS / "houses" / f"{name}.svg"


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
        families.Bonisagus(house_mark("bonisagus")),
        "Clean vellum, lapis ink and the crossed keys",
    ),
    Theme(
        GUERNICUS.name,
        TRUE_LINEAGES,
        families.Guernicus(house_mark("guernicus")),
        "Veined marble, indigo and the bronze scales",
    ),
    Theme(
        MERCERE.name,
        TRUE_LINEAGES,
        families.Mercere(house_mark("mercere")),
        "Folded letters, the cap, coin and triangle",
    ),
    Theme(
        TREMERE.name,
        TRUE_LINEAGES,
        families.Tremere(house_mark("tremere")),
        "Iron and Roman flagstones, by night or by day",
    ),
    Theme(
        BJORNAER.name,
        MYSTERY_CULTS,
        families.Bjornaer(house_mark("bjornaer")),
        "A stitched hide, fur and feathers, pine and the cone",
    ),
    Theme(
        CRIAMON.name,
        MYSTERY_CULTS,
        families.Criamon(house_mark("criamon")),
        "A cave's dark or its sunlit mouth, and the Eye of Time",
    ),
    Theme(
        MERINITA.name,
        MYSTERY_CULTS,
        families.Merinita(house_mark("merinita")),
        "Oak leaves at twilight or midday, green and heather",
    ),
    Theme(
        VERDITIUS.name,
        MYSTERY_CULTS,
        families.Verditius(house_mark("verditius")),
        "A forge by night or day, the five rings, gems and tools",
    ),
    Theme(
        EX_MISCELLANEA.name,
        SOCIETATES,
        families.ExMiscellanea(house_mark("ex_miscellanea")),
        "Patchwork pages in mist, the crooked staff, motley pennants",
    ),
    Theme(
        FLAMBEAU.name,
        SOCIETATES,
        families.Flambeau(house_mark("flambeau")),
        "Embers by night, scorched parchment by day, the hourglass",
    ),
    Theme(
        JERBITON.name,
        SOCIETATES,
        families.Jerbiton(house_mark("jerbiton")),
        "Cream vellum and a tapestry's weave, purple and teal",
    ),
    Theme(
        TYTALUS.name,
        SOCIETATES,
        families.Tytalus(house_mark("tytalus")),
        "Storm or its clearing, the spira, violet set against green",
    ),
    Theme(
        DIEDNE.name,
        RENOUNCED,
        families.Diedne(DRAWN / "diedne.svg"),
        "A palimpsest by a covered lamp or daylight, ash and oak-gall",
    ),
)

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
