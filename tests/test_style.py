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
