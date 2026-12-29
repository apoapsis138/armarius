"""Rendering performance, borderless House signs, livery caches, and widget
lifecycle guards for the PySide6 desktop."""

from __future__ import annotations

import pytest
from gui_kit import (
    app_fixture,  # noqa: F401
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
)
from PySide6.QtCore import QEvent, QObject, QRectF, QVariantAnimation
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from armarius import artwork
from armarius.gui import image_cache, motion
from armarius.gui.image_cache import ImageCache
from armarius.gui.style import liveries, mystery_cults, signs
from armarius.gui.style import look as look_mod
from armarius.gui.style.look import WATERMARK, WATERMARK_SIDE, readable
from armarius.gui.style.vellum import SPECKS, TILE, laid_paper, worst_ground
from armarius.gui.widgets.inspector import Inspector
from armarius.gui.window import MainWindow
from armarius.gui.xp_table import XpTable, table_item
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


def test_flambeau_edge_strips_bjornaer_fur_bound_and_xp_memory_cleanup(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Flambeau caches thin 9 px strips instead of a 20 MB full-window pixmap,
    Bjornaer bounds its fur cache across resizes, and Changes.let_go clears
    XpTable progress memory."""
    flambeau = liveries.named("Flambeau")
    assert flambeau is not None
    p_light = flambeau.palette_for(False)
    cache = ImageCache()
    monkeypatch.setattr(image_cache, "IMAGES", cache)
    canvas = QPixmap(2800, 1800)
    canvas.setDevicePixelRatio(2.0)
    canvas.fill(QColor(p_light["background"]))
    painter = QPainter(canvas)
    flambeau.look.paint_edges(painter, QRectF(0, 0, 1400, 900), p_light)
    painter.end()
    # Four 9 px strips at 1400x900@2x total ~662 KB, well under 2 MB (vs 20.16 MB).
    assert 0 < cache.used < 2 * 1024 * 1024

    bjornaer = liveries.named("Bjornaer")
    assert bjornaer is not None
    p_bj = bjornaer.palette_for(False)
    small = QPixmap(600, 400)
    painter = QPainter(small)
    for w in range(200, 400, 5):
        bjornaer.look.frame(painter, QRectF(4, 4, w, 300), p_bj)
    painter.end()
    assert isinstance(bjornaer.look, mystery_cults.Bjornaer)
    assert len(bjornaer.look._fur) <= 16

    # XpTable remembers bar growth while a saga is open; Changes.let_go clears it.
    t1 = XpTable(("Ability", "XP"), p_light, lambda _k: None, memory="saga-x:Abilities")
    t1.add(None, "ab_brawl", [table_item("Brawl")], (0.2, "1/5"))
    t1.finish()
    assert not t1.grows
    t2 = XpTable(("Ability", "XP"), p_light, lambda _k: None, memory="saga-x:Abilities")
    t2.add(None, "ab_brawl", [table_item("Brawl")], (0.6, "3/5"))
    t2.finish()
    assert t2.grows
    window.changes.let_go()
    t3 = XpTable(("Ability", "XP"), p_light, lambda _k: None, memory="saga-x:Abilities")
    t3.add(None, "ab_brawl", [table_item("Brawl")], (0.8, "4/5"))
    t3.finish()
    assert not t3.grows


def test_inspector_ink_in_animates_without_layout_mutations(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Inspector._ink_in animates title drift without calling setContentsMargins
    or triggering LayoutRequest passes on each animation frame."""
    monkeypatch.delenv(motion.ENV_VAR, raising=False)
    monkeypatch.setattr(motion, "_player", None)
    motion.set_reduced(False)

    p = liveries.THEMES[0].palette_for(False)
    inspector = Inspector(p)
    inspector.resize(340, 600)
    inspector.show()
    app.processEvents()

    rest_margins = inspector.title.contentsMargins()
    symbol = QPixmap(68, 68)
    symbol.setDevicePixelRatio(2.0)
    symbol.fill(QColor(p["heading"]))
    inspector.show_item("Pilum of Fire", "CrIg 20", "A bolt of flame.", symbol=symbol)
    app.processEvents()
    rest_y = inspector.title.y()

    layout_requests = 0

    class Watch(QObject):
        def eventFilter(self, watched: QObject, event: QEvent) -> bool:
            nonlocal layout_requests
            if event.type() == QEvent.Type.LayoutRequest:
                layout_requests += 1
            return False

    watch = Watch()
    inspector.installEventFilter(watch)
    inspector.title.installEventFilter(watch)

    # Trigger _ink_in via show_item with the same title/body so only the tween runs.
    inspector.show_item("Pilum of Fire", "CrIg 20", "A bolt of flame.", symbol=symbol)
    app.processEvents()
    layout_requests = 0
    anim = inspector.ink.findChild(QVariantAnimation, "ink")
    assert anim is not None
    seen_y: list[int] = []
    for fraction in (0.1, 0.25, 0.5, 0.75):
        anim.setCurrentTime(round(anim.duration() * fraction))
        app.processEvents()
        assert inspector.title.contentsMargins() == rest_margins
        seen_y.append(inspector.title.y())
    assert layout_requests == 0
    anim.setCurrentTime(anim.duration())
    app.processEvents()
    assert inspector.title.contentsMargins() == rest_margins
    assert seen_y[0] > inspector.title.y() == rest_y
    inspector.close()
