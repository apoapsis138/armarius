"""The desktop's themes, by name: Scriptorum, and a House theme for each
House that has one, each light or dark.

A theme is its light and its dark palette (shared data, the pairing in
`style.palettes.LIGHT_AND_DARK`), each with its drafting twin; the group
the Settings window lists it under (the House family, or Scriptorum's
own); and its look (look.py), which paints its pages in either
brightness and carries its House's mark. The registry is a plain tuple
read in order: the Settings window lists it, and a page asks which theme a
palette belongs to (`of_palette`), so a new House theme appears everywhere
once it is added here. House family look modules load lazily on first use
so starting up in one theme imports no other House family.
"""

from __future__ import annotations

from collections.abc import Callable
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


def house_mark(house: str) -> Path:
    """The SVG of `house`'s symbol."""
    return HOUSE_SYMBOLS[f"house_{house}"]


def house_sign(house: str) -> Path:
    """The borderless SVG of `house`'s sign."""
    return HOUSE_SIGNS[f"house_{house}"]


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


#: Scriptorum's look, shared by its two themes and a printed page: no
#: House, so the Order of Hermes's sigil is its Inspector's watermark.
SCRIPTORUM_LOOK = Look(watermark=SIGIL)
SCRIPTORUM_LOOK.register_builtin(SCRIPTORUM.name)


def _family_module(family: str) -> object:
    if family == TRUE_LINEAGES:
        # start-up: load True Lineages liveries only when one is used.
        from . import true_lineages

        return true_lineages
    if family == MYSTERY_CULTS:
        # start-up: load Mystery Cults liveries only when one is used.
        from . import mystery_cults

        return mystery_cults
    # start-up: load Societates liveries only when one is used.
    from . import societates

    return societates


def _house_loader(family: str, house: str, cls_name: str) -> Callable[[], Look]:
    def load() -> Look:
        cls: type[Look] = getattr(_family_module(family), cls_name)
        return cls(house_mark(house), sign_mark=house_sign(house))

    return load


def _diedne() -> Look:
    # start-up: load Diedne livery only when used.
    from . import diedne

    return diedne.Diedne(DRAWN / "diedne.svg")


def _house_entry(
    name: str, group: str, slug: str, cls_name: str, blurb: str
) -> tuple[Theme, Callable[[], Look]]:
    return (
        Theme(name, group, blurb, house_mark(slug)),
        _house_loader(group, slug, cls_name),
    )


#: Instantiated Look objects, cached by theme name once loaded.
_LOOKS: dict[str, Look] = {SCRIPTORUM.name: SCRIPTORUM_LOOK}


def _load_look(name: str) -> Look:
    found = _LOOKS.get(name)
    if found is not None:
        return found
    built = _LOOK_LOADERS[name]()
    built.register_builtin(name, _FADED_STRENGTHS.get(name))
    _LOOKS[name] = built
    return built


@dataclass(frozen=True)
class Theme:
    """One theme the desktop can be drawn in, light or dark."""

    #: Its name, as the Settings window lists it ("Scriptorum", "Tremere").
    name: str
    #: The group it is listed under (GROUPS).
    group: str
    #: A few words on its look, for the Settings window.
    blurb: str = ""
    #: Its House's mark (an SVG in currentColor), or None.
    mark: Path | None = None

    @property
    def look(self) -> Look:
        """How it paints a page (look.py): Scriptorum's own look, or a
        House family's form with the House's texture and mark. Loaded on
        first use and identical in either brightness."""
        return _load_look(self.name)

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


#: Single declaration of every built-in theme and its lazy Look loader.
_ENTRIES: tuple[tuple[Theme, Callable[[], Look]], ...] = (
    (
        Theme(
            SCRIPTORUM.name,
            SCRIPTORUM_GROUP,
            "Aged parchment and iron gall ink, or vellum by candlelight",
        ),
        lambda: SCRIPTORUM_LOOK,
    ),
    _house_entry(
        BONISAGUS.name,
        TRUE_LINEAGES,
        "bonisagus",
        "Bonisagus",
        "Clean vellum or Durenmar's library by night, the crossed keys",
    ),
    _house_entry(
        GUERNICUS.name,
        TRUE_LINEAGES,
        "guernicus",
        "Guernicus",
        "Veined marble or a court by lamplight, indigo and bronze scales",
    ),
    _house_entry(
        MERCERE.name,
        TRUE_LINEAGES,
        "mercere",
        "Mercere",
        "Folded letters by day or a waystation by night, cap and coin",
    ),
    _house_entry(
        TREMERE.name,
        TRUE_LINEAGES,
        "tremere",
        "Tremere",
        "Iron and Roman flagstones, by night or by day",
    ),
    _house_entry(
        BJORNAER.name,
        MYSTERY_CULTS,
        "bjornaer",
        "Bjornaer",
        "A stitched hide or a bear's pelt by night, pine and the cone",
    ),
    _house_entry(
        CRIAMON.name,
        MYSTERY_CULTS,
        "criamon",
        "Criamon",
        "A cave's dark or its sunlit mouth, and the Eye of Time",
    ),
    _house_entry(
        MERINITA.name,
        MYSTERY_CULTS,
        "merinita",
        "Merinita",
        "Oak leaves at twilight or midday, green and heather",
    ),
    _house_entry(
        VERDITIUS.name,
        MYSTERY_CULTS,
        "verditius",
        "Verditius",
        "A forge by night or day, the five rings, gems and tools",
    ),
    _house_entry(
        EX_MISCELLANEA.name,
        SOCIETATES,
        "ex_miscellanea",
        "ExMiscellanea",
        "Patchwork pages in the lake's mist or its dusk, the crooked staff",
    ),
    _house_entry(
        FLAMBEAU.name,
        SOCIETATES,
        "flambeau",
        "Flambeau",
        "Embers by night, scorched parchment by day, the hourglass",
    ),
    _house_entry(
        JERBITON.name,
        SOCIETATES,
        "jerbiton",
        "Jerbiton",
        "Cream vellum or porphyry by candle, a tapestry, purple and teal",
    ),
    _house_entry(
        TYTALUS.name,
        SOCIETATES,
        "tytalus",
        "Tytalus",
        "Storm or its clearing, the spira, violet set against green",
    ),
    (
        Theme(
            DIEDNE.name,
            RENOUNCED,
            "A palimpsest by a covered lamp or daylight, ash and oak-gall",
            DRAWN / "diedne.svg",
        ),
        _diedne,
    ),
)

THEMES: tuple[Theme, ...] = tuple(theme for theme, _ in _ENTRIES)

#: Lazy builders for each built-in theme's Look, keyed by theme name.
_LOOK_LOADERS: dict[str, Callable[[], Look]] = {
    theme.name: loader for theme, loader in _ENTRIES
}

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
