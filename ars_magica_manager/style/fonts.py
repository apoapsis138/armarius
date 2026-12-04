"""The bundled typefaces (SIL Open Font License, NOTICE.md): EB Garamond
for headings, in small caps, and prose; Uncial Antiqua for one decorative
flourish; Manufacturing Consent for a title page's name and illuminated
initials (and the Societates' headings); Cinzel for the True Lineages'
headings; Noto Sans Runic for runes, which the serif falls back to. Labels,
numbers and tables use the system's own UI font.
"""

from __future__ import annotations

from pathlib import Path

ASSETS = Path(__file__).resolve().parent / "assets"

#: The families the style sheets name, once registered.
SERIF = "EB Garamond"
DISPLAY = "Uncial Antiqua"
TITLE = "Manufacturing Consent"
#: The True Lineages' headings: Roman inscriptional capitals.
INSCRIPTION = "Cinzel"
#: Labels, numbers and tables: Windows's own UI face, else the system's.
UI = "Segoe UI"
#: Runes (Verditius Elder Runes' table), which the serif falls back to.
RUNIC = "Noto Sans Runic"
#: Marks the serif hasn't (a creation check's ✔ ✘ ☞ ○): Windows's plain
#: symbol face, so a mark takes its colour, where the fallback is a
#: coloured emoji or nothing at all.
SYMBOL = "Segoe UI Symbol"

#: The bundled typefaces' files, by family name. A variable font comes with
#: a static Bold made from it at weight 700: Qt's PDF writer can't embed a
#: variable font's bold, so without one a printed bold drops to the plain
#: weight (Windows) or is faked by printing each line twice, which copies
#: as doubled letters. Heavier weights (800, 900) have no static file: the
#: app sets none.
FONTS: dict[str, tuple[Path, ...]] = {
    SERIF: (
        ASSETS / "fonts" / "EBGaramond-wght.ttf",
        ASSETS / "fonts" / "EBGaramond-Italic-wght.ttf",
        ASSETS / "fonts" / "EBGaramond-Bold.ttf",
        ASSETS / "fonts" / "EBGaramond-BoldItalic.ttf",
    ),
    DISPLAY: (ASSETS / "fonts" / "UncialAntiqua-Regular.ttf",),
    TITLE: (ASSETS / "fonts" / "ManufacturingConsent-Regular.ttf",),
    INSCRIPTION: (
        ASSETS / "fonts" / "Cinzel-wght.ttf",
        ASSETS / "fonts" / "Cinzel-Bold.ttf",
    ),
    RUNIC: (ASSETS / "fonts" / "NotoSansRunic-Regular.ttf",),
}
