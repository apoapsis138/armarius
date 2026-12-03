"""The look: each part of it loads and draws."""

import os
import subprocess
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_the_plain_modules_load_with_no_ui_library():
    code = (
        "import sys; import ars_magica_manager.style.palettes, ars_magica_manager.style.fonts;"
        "assert not {'PySide6', 'textual'} & set(sys.modules)"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_every_font_is_bundled_with_its_licence():
    from ars_magica_manager.style import fonts

    for paths in fonts.FONTS.values():
        assert all(path.is_file() for path in paths)
    assert (fonts.ASSETS / "fonts" / "EBGaramond-OFL.txt").is_file()
    assert (fonts.ASSETS / "fonts" / "UncialAntiqua-OFL.txt").is_file()


def test_each_drafting_palette_has_every_colour():
    from ars_magica_manager.style import palettes as pal

    for palette in pal.PALETTES:
        drafting = pal.for_mode(palette, True)
        assert drafting.ruled
        assert set(drafting.colours) == set(palette.colours)
        assert pal.for_mode(palette, False) is palette
    assert set(pal.SCRIPTORUM.colours) == set(pal.SCRIPTORUM_DARK.colours)


def _hue_gap(a: str, b: str) -> float:
    from ars_magica_manager.style import palettes as pal

    gap = abs(pal.hue(a) - pal.hue(b))
    return min(gap, 1 - gap)


def test_a_readable_colour_comes_back_as_chosen():
    """Helper text that already reads on every ground is left exactly as
    the palette chose it."""
    from ars_magica_manager.style import palettes as pal

    inked = pal.Palette(
        "Inked", dark=False, colours={**pal.SCRIPTORUM.colours, "dim": "#2C221E"}
    )
    assert pal.readable(inked)["dim"] == "#2C221E"


def test_a_faint_colour_on_a_light_page_is_darkened_in_its_own_hue():
    from ars_magica_manager.style import palettes as pal

    faint = "#A89A88"
    p = pal.Palette(
        "Faint", dark=False, colours={**pal.SCRIPTORUM.colours, "dim": faint}
    )
    dim = pal.readable(p)["dim"]
    floor = pal.READABLE + pal.FLOOR_MARGIN
    for ground in ("background", "surface", "panel"):
        assert pal.contrast(dim, p[ground]) >= floor, ground
    assert pal.luminance(dim) < pal.luminance(faint)
    assert _hue_gap(dim, faint) < 0.02


def test_a_faint_colour_on_a_dark_page_is_lightened_in_its_own_hue():
    from ars_magica_manager.style import palettes as pal

    faint = "#5E5848"
    p = pal.Palette(
        "Faint Dark", dark=True, colours={**pal.SCRIPTORUM_DARK.colours, "label": faint}
    )
    label = pal.readable(p)["label"]
    floor = pal.READABLE + pal.FLOOR_MARGIN
    for ground in ("background", "surface", "panel"):
        assert pal.contrast(label, p[ground]) >= floor, ground
    assert pal.luminance(label) > pal.luminance(faint)
    assert _hue_gap(label, faint) < 0.02


def test_scriptorum_drafting_hints_keep_their_grey_green():
    """The drafting desk's grey hints were darkened to read, but stay the
    grey-green they were drawn in (#5C6560)."""
    from ars_magica_manager.style import palettes as pal

    assert _hue_gap(pal.DRAFTING["dim"], "#5C6560") < 0.01


def test_a_dark_page_only_ever_lightens_its_words():
    """A ground no light colour can stand on (here a pale panel on a dark
    page) can't drag the words back down to the page's own darkness: on a
    dark page they only ever go lighter, on a light one only darker."""
    from ars_magica_manager.style import palettes as pal

    faint = "#5E5848"
    pale = {"label": faint, "panel": "#B0B0B0", "selection": "#B0B0B0"}
    p = pal.Palette(
        "Pale Panel", dark=True, colours={**pal.SCRIPTORUM_DARK.colours, **pale}
    )
    label = pal.readable(p)["label"]
    assert pal.luminance(label) > pal.luminance(faint)
    assert pal.contrast(label, p["background"]) >= pal.READABLE + pal.FLOOR_MARGIN


def test_a_mark_is_the_accent_itself_where_the_accent_stands_out():
    """A palette's mark colour starts from its own accent: one that already
    stands out on every ground is the mark, exactly."""
    from ars_magica_manager.style import palettes as pal

    deep = "#5A3E05"
    p = pal.Palette(
        "Deep Gilt", dark=False, colours={**pal.SCRIPTORUM.colours, "accent": deep}
    )
    assert pal.readable(p)["mark"] == deep


def test_a_houses_mark_comes_from_its_own_accent():
    """Not from the mark of the palette it was made from."""
    from ars_magica_manager.style import palettes as pal

    teal = "#1F4F4C"
    p = pal.house("Teal House", pal.SCRIPTORUM, {"accent": teal})
    assert p["mark"] == teal
    assert pal.cooled(p)["mark"] == teal


def test_a_faint_mark_on_a_dark_page_is_lightened_in_the_accents_hue():
    from ars_magica_manager.style import palettes as pal

    rust = "#7A3328"
    p = pal.Palette(
        "Rust", dark=True, colours={**pal.SCRIPTORUM_DARK.colours, "accent": rust}
    )
    mark = pal.readable(p)["mark"]
    floor = pal.VISIBLE + pal.FLOOR_MARGIN
    for ground in ("background", "surface", "panel"):
        assert pal.contrast(mark, p[ground]) >= floor, ground
    assert pal.luminance(mark) > pal.luminance(rust)
    assert _hue_gap(mark, rust) < 0.02
    assert pal.readable(p)["accent"] == rust


def test_scriptoriums_hand_set_marks_keep_their_accents_hue():
    """Scriptorum and its drafting twins set their mark by hand, not
    through the readable function: it is still their own accent's hue."""
    from ars_magica_manager.style import palettes as pal

    for p in (pal.SCRIPTORUM, pal.SCRIPTORUM_DARK, pal.DRAFTING, pal.DRAFTING_DARK):
        assert _hue_gap(p["mark"], p["accent"]) < 0.02, p.name


def test_every_theme_has_a_light_and_a_dark_palette_in_the_core():
    """The pairing printing reads, as the desktop does: one Scriptorum with
    both brightnesses, then each House, each palette and its drafting twin
    found under the theme's name."""
    from ars_magica_manager.style import palettes as pal

    assert list(pal.LIGHT_AND_DARK) == ["Scriptorum", *(h.name for h in pal.HOUSES)]
    assert pal.LIGHT_AND_DARK["Scriptorum"] == (pal.SCRIPTORUM, pal.SCRIPTORUM_DARK)
    assert pal.in_brightness("Scriptorum", dark=True) is pal.SCRIPTORUM_DARK
    assert pal.in_brightness("Scriptorum", dark=False) is pal.SCRIPTORUM
    for theme, pair in pal.LIGHT_AND_DARK.items():
        for p in pair:
            assert pal.theme_of(p) == theme
            assert pal.theme_of(pal.for_mode(p, True)) == theme
    assert pal.theme_of(pal.DRAFTING_DARK) == "Scriptorum"


def test_every_page_piece_paints():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

    from ars_magica_manager.gui.style import frame, gilding, ornaments, paper, pieces
    from ars_magica_manager.gui.style.fonts import register_fonts
    from ars_magica_manager.gui.style.illumination import IlluminatedInitial
    from ars_magica_manager.gui.style.sheet import style_sheet
    from ars_magica_manager.style import fonts, palettes

    app = QApplication.instance() or QApplication([])
    assert register_fonts() == []
    for palette in (*palettes.PALETTES, palettes.DRAFTING):
        app.setStyleSheet(style_sheet(palette, fonts.SERIF))  # pyright: ignore
        window = QWidget()
        column = QVBoxLayout(window)
        card = pieces.Card(palette, edge=palette["text-success"])
        card.column.addWidget(pieces.text("Fresh", palette["foreground"]))
        for piece in (
            frame.WindowButtons(window, palette),
            ornaments.Headpiece(palette),
            pieces.display_name("Valnastium", palette),
            IlluminatedInitial("V", palette),
            pieces.chapter_title("Vis Stocks", palette),
            ornaments.InspectorFrame("Gloss", palette),
            pieces.card_grid([card]),
            pieces.pill(pieces.STATUS, "Unhurt", palette["label"], palette),
            pieces.badge("Major", palette["heading"], palette),
            pieces.scrolling_page(palette, ornaments.ShortRule(palette)),
        ):
            column.addWidget(piece)
        window.resize(500, 900)
        assert not window.grab().isNull()
        assert not paper.paper(palette).isNull()
        assert gilding.wash(palette, 0, 100) is not None
        window.close()
