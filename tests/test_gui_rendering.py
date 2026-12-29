"""Rendering performance, borderless House signs, livery caches, and widget
lifecycle guards for the PySide6 desktop."""

from __future__ import annotations

import pytest
from gui_kit import app_fixture  # noqa: F401
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from armarius import artwork
from armarius.gui import image_cache
from armarius.gui.image_cache import ImageCache
from armarius.gui.style import liveries, signs
from armarius.gui.style import look as look_mod
from armarius.gui.style.look import WATERMARK, WATERMARK_SIDE, readable
from armarius.gui.style.vellum import SPECKS, TILE, laid_paper, worst_ground
from armarius.style.palettes import READABLE, TEXT, Palette, contrast, luminance, mixed


def test_borderless_house_signs_and_canonical_inspector_watermark(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every House ships a borderless sign SVG, and dragging the Inspector
    across widths caches only one canonical WATERMARK_SIDE pixmap."""
    assert set(artwork.HOUSE_SIGNS) == set(artwork.HOUSE_SYMBOLS)
    for path in artwork.HOUSE_SIGNS.values():
        assert path.is_file() and path.stat().st_size > 0

    for theme in liveries.THEMES:
        if theme.look.mark is None:
            continue
        drawn = theme.look.sign("#111111", 120).toImage()
        w, h = drawn.width(), drawn.height()
        # Corners of a borderless sign are transparent (no stone tile frame).
        for cx, cy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
            assert drawn.pixelColor(cx, cy).alpha() == 0, theme.name

    for theme_name in ("Bonisagus", "Verditius", "Scriptorum"):
        theme = liveries.named(theme_name)
        assert theme is not None
        p = theme.palette_for(False)
        cache = ImageCache()
        monkeypatch.setattr(image_cache, "IMAGES", cache)
        canvas = QPixmap(400, 400)
        canvas.fill(QColor(p["background"]))
        painter = QPainter(canvas)
        for width in range(200, 361, 16):
            theme.look.inspector_mark(painter, QRectF(0, 0, width, 360), p)
        painter.end()
        # One canonical WATERMARK_SIDE pixmap regardless of how many widths were drawn.
        expected_max_bytes = (WATERMARK_SIDE * 2) ** 2 * 4
        assert 0 < cache.used <= expected_max_bytes, theme_name


def _reference_worst_ground(image: QImage, dark: bool) -> str:
    seen: list[tuple[float, str]] = []
    for y in range(0, image.height(), 3):
        for x in range(0, image.width(), 3):
            colour = QColor(image.pixel(x, y)).name()
            seen.append((luminance(colour), colour))
    seen.sort(reverse=dark)
    return seen[int(len(seen) * SPECKS)][1]


def test_fast_laid_paper_worst_ground_and_static_theme_contrast(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    """worst_ground matches exact WCAG luminance quantiles; every built-in
    theme palette satisfies READABLE contrast without runtime worst_ground
    scans, while custom palettes still compute contrast dynamically."""
    sample = laid_paper(liveries.THEMES[0].palette_for(False))
    assert (sample.width(), sample.height()) == (TILE, TILE)
    for dark in (False, True):
        assert worst_ground(sample, dark) == _reference_worst_ground(sample, dark)

    # Every built-in theme palette (light/dark x play/draft) passes full contrast
    # checks and uses cached static strength/opacity (0 runtime worst_ground calls).
    for theme in liveries.THEMES:
        for p in theme.palettes:
            paper = theme.look.paper(p)
            assert readable(paper, p), p.name
            opacity = theme.look.watermark_opacity(p)
            assert 0.0 < opacity <= WATERMARK, p.name
            ground = mixed(worst_ground(paper, p.dark), p["panel"], 70 / 255)
            under = mixed(ground, signs.watermark_ink(p), opacity)
            assert all(contrast(p[key], under) >= READABLE for key in TEXT), p.name

    calls = 0
    real_worst = worst_ground

    def counted(image: QImage, dark: bool) -> str:
        nonlocal calls
        calls += 1
        return real_worst(image, dark)

    monkeypatch.setattr(look_mod, "worst_ground", counted)
    monkeypatch.setattr(image_cache, "IMAGES", ImageCache())
    bonisagus = liveries.named("Bonisagus")
    assert bonisagus is not None
    p = bonisagus.palette_for(False)
    bonisagus.look.tile(p)
    bonisagus.look.watermark_opacity(p)
    assert calls == 0

    # A custom palette reusing a built-in name with different colours must not
    # collide in Look.tile or watermark_opacity, and a mismatched (Look, Palette)
    # pair must also fall back to dynamic contrast search.
    colliding = Palette(
        p.name,
        dark=False,
        colours={**p.colours, "background": "#202020", "foreground": "#303030"},
    )
    assert bonisagus.look.watermark_opacity(colliding) == 0.0
    assert calls >= 1
    assert bonisagus.look.tile(colliding).toImage().pixelColor(0, 0) != (
        bonisagus.look.tile(p).toImage().pixelColor(0, 0)
    )

    before_mismatch = calls
    flambeau = liveries.named("Flambeau")
    assert flambeau is not None
    assert readable(flambeau.look.paper(p), p)
    assert calls > before_mismatch
