"""Rendering performance, borderless House signs, livery caches, and widget
lifecycle guards for the PySide6 desktop."""

from __future__ import annotations

import pytest
from gui_kit import (
    app_fixture,  # noqa: F401
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
)
from PySide6.QtCore import QEvent, QObject, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QImage, QKeyEvent, QPainter, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QPushButton, QWidget

from armarius import artwork
from armarius.gui import cards as cards_mod
from armarius.gui import image_cache, motion
from armarius.gui.budget_view import BudgetView
from armarius.gui.cards import ClickableCard
from armarius.gui.image_cache import ImageCache
from armarius.gui.points_strip import MeterBar
from armarius.gui.score_bars import Band
from armarius.gui.score_field import click_at
from armarius.gui.style import cult_marks, liveries, signs
from armarius.gui.style import look as look_mod
from armarius.gui.style import pieces as pieces_mod
from armarius.gui.style.look import WATERMARK, WATERMARK_SIDE, Look, readable
from armarius.gui.style.ornaments import FleuronRule
from armarius.gui.style.pieces import Card
from armarius.gui.style.vellum import SPECKS, TILE, laid_paper, worst_ground
from armarius.gui.widgets.inspector import Inspector
from armarius.gui.widgets.switches import StateSwitch
from armarius.gui.window import MainWindow
from armarius.gui.xp_table import XpTable, table_item
from armarius.port import Budget, Fact, Meter, Summary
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
        # Corners of a borderless sign are transparent, while the interior renders.
        for cx, cy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
            assert drawn.pixelColor(cx, cy).alpha() == 0, theme.name
        raw_alpha = bytes(drawn.constBits())[3::4]
        assert sum(1 for a in raw_alpha if a > 128) > 100, theme.name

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


_EXPECTED_FADED: dict[tuple[str, str], float] = {
    ("Bjornaer", "Bjornaer Drafting"): 0.7**2,
    ("Ex Miscellanea", "Ex Miscellanea"): 0.7,
    ("Ex Miscellanea", "Ex Miscellanea Drafting"): 0.7,
    ("Flambeau", "Flambeau Light"): 0.7**3,
    ("Flambeau", "Flambeau Light Drafting"): 0.7**5,
    ("Tytalus", "Tytalus Light"): 0.7,
    ("Tytalus", "Tytalus Light Drafting"): 0.7**2,
}


def _check_builtin_contrast_and_strengths() -> None:
    for theme in liveries.THEMES:
        for p in theme.palettes:
            paper = theme.look.paper(p)
            assert readable(paper, p), p.name
            expected = laid_paper(p)
            if theme.look.textured():
                strength = _EXPECTED_FADED.get((theme.name, p.name), 1.0)
                painter = QPainter(expected)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                theme.look.texture(painter, p, strength)
                painter.end()
            assert paper == expected, p.name
            opacity = theme.look.watermark_opacity(p)
            assert opacity == WATERMARK, p.name
            ground = mixed(worst_ground(paper, p.dark), p["panel"], 70 / 255)
            under = mixed(ground, signs.watermark_ink(p), opacity)
            assert all(contrast(p[key], under) >= READABLE for key in TEXT), p.name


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

    _check_builtin_contrast_and_strengths()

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

    # A custom subclass reusing a built-in class name must not take the fast path.
    class Bonisagus(Look):
        def texture(self, painter: QPainter, p: Palette, strength: float) -> None:
            painter.fillRect(0, 0, TILE, TILE, QColor(p["foreground"]))

    before_impostor = calls
    impostor = Bonisagus()
    assert readable(impostor.paper(p), p)
    assert calls > before_impostor

    # Repeated custom palettes on a shared Look evict old watermark entries past 16.
    variants = [
        Palette(
            p.name,
            dark=False,
            colours={**p.colours, "background": f"#20{step:02x}20"},
        )
        for step in range(20)
    ]
    for variant in variants:
        bonisagus.look.watermark_opacity(variant)
    after_fill = calls
    for variant in variants[-16:]:
        bonisagus.look.watermark_opacity(variant)
    assert calls == after_fill
    bonisagus.look.watermark_opacity(variants[0])
    assert calls == after_fill + 1


def _check_flambeau_strips(
    flambeau: liveries.Theme, p_light: Palette, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = ImageCache()
    monkeypatch.setattr(image_cache, "IMAGES", cache)
    canvas = QPixmap(2800, 1800)
    canvas.setDevicePixelRatio(2.0)
    canvas.fill(QColor(p_light["background"]))
    painter = QPainter(canvas)
    flambeau.look.paint_edges(painter, QRectF(0, 0, 1400, 900), p_light)
    painter.end()
    assert 0 < cache.used < 2 * 1024 * 1024

    # Fractional DPI (1.25x): rightmost column and bottommost row stay charred.
    bg = QColor(p_light["background"])
    frac = QImage(378, 253, QImage.Format.Format_ARGB32)
    frac.setDevicePixelRatio(1.25)
    frac.fill(bg)
    fp = QPainter(frac)
    flambeau.look.paint_edges(fp, QRectF(0, 0, 302, 202), p_light)
    fp.end()
    assert frac.pixelColor(377, 126) != bg
    assert frac.pixelColor(188, 252) != bg

    # Existing painter clip is intersected, not replaced.
    clipped = QImage(200, 200, QImage.Format.Format_ARGB32)
    clipped.fill(bg)
    cp = QPainter(clipped)
    cp.setClipRect(QRectF(0, 0, 100, 200))
    flambeau.look.paint_edges(cp, QRectF(0, 0, 200, 200), p_light)
    cp.end()
    assert clipped.pixelColor(199, 100) == bg


def test_flambeau_edge_strips_bjornaer_fur_bound_and_xp_memory_cleanup(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Flambeau caches thin 9 px strips that respect clips and fractional DPI,
    Bjornaer evicts old fur sizes past its LRU cap, and Changes.let_go clears
    XpTable progress memory."""
    flambeau = liveries.named("Flambeau")
    assert flambeau is not None
    p_light = flambeau.palette_for(False)
    _check_flambeau_strips(flambeau, p_light, monkeypatch)

    bjornaer = liveries.named("Bjornaer")
    assert bjornaer is not None
    p_bj = bjornaer.palette_for(False)
    fur_calls = 0
    real_fur = cult_marks.fur

    def counted_fur(w: float, h: float):
        nonlocal fur_calls
        fur_calls += 1
        return real_fur(w, h)

    monkeypatch.setattr("armarius.gui.style.mystery_cults.fur", counted_fur)
    small = QPixmap(600, 400)
    painter = QPainter(small)
    widths = list(range(200, 300, 5))  # 20 distinct sizes (> 16-entry cap)
    for w in widths:
        bjornaer.look.frame(painter, QRectF(4, 4, w, 300), p_bj)
    after_fill = fur_calls
    # Last 16 sizes are still cached; first size was evicted.
    for w in widths[-16:]:
        bjornaer.look.frame(painter, QRectF(4, 4, w, 300), p_bj)
    assert fur_calls == after_fill
    bjornaer.look.frame(painter, QRectF(4, 4, widths[0], 300), p_bj)
    painter.end()
    assert fur_calls == after_fill + 1
    assert cult_marks.fur(44, 300)
    assert cult_marks.fur(300, 44)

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


def _assert_smooth_drift(
    app: QApplication,
    inspector: Inspector,
    rest_y: int,
    rest_margins: object,
    layout_counter: list[int],
) -> None:
    anim = inspector.ink.findChild(QVariantAnimation, "ink")
    assert anim is not None
    start_y = inspector.title.y()
    layout_counter[0] = 0
    # Paused at t=0, only the steps below move it, and running the event loop
    # must not snap the title back to rest.
    anim.pause()
    app.processEvents()
    assert inspector.title.y() == start_y == rest_y + Inspector.DRIFT
    seen_y: list[int] = [start_y]
    for fraction in (0.1, 0.25, 0.5, 0.75):
        anim.setCurrentTime(round(anim.duration() * fraction))
        app.processEvents()
        assert inspector.title.contentsMargins() == rest_margins
        seen_y.append(inspector.title.y())
    assert layout_counter[0] == 0
    anim.setCurrentTime(anim.duration())
    app.processEvents()
    seen_y.append(inspector.title.y())
    assert inspector.title.contentsMargins() == rest_margins
    assert seen_y == sorted(seen_y, reverse=True)
    assert seen_y[0] == rest_y + Inspector.DRIFT and seen_y[-1] == rest_y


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
    first_anim = inspector.ink.findChild(QVariantAnimation, "ink")
    if first_anim is not None:
        first_anim.setCurrentTime(first_anim.duration())
    app.processEvents()
    rest_y = inspector.title.y()

    layout_counter = [0]

    class Watch(QObject):
        def eventFilter(self, watched: QObject, event: QEvent) -> bool:
            if event.type() == QEvent.Type.LayoutRequest:
                layout_counter[0] += 1
            return False

    watch = Watch()
    inspector.installEventFilter(watch)
    inspector.title.installEventFilter(watch)

    # Showing a different title, an action button, or an abridged summary with a
    # More foot all drift monotonically with zero LayoutRequests during frames.
    inspector.show_item(
        "Wizard's Sidestep",
        "ReIm 10",
        "An illusory duplicate.",
        symbol=symbol,
        action=QPushButton("Pick"),
    )
    _assert_smooth_drift(app, inspector, rest_y, rest_margins, layout_counter)
    inspector.show_summary(
        Summary(
            title="Abridged Lore",
            subtitle="Book",
            description="Short text.",
            abridged=True,
            full_description="Full text.",
        )
    )
    _assert_smooth_drift(app, inspector, rest_y, rest_margins, layout_counter)
    inspector.close()


def test_card_single_pass_flourish_and_chosen_init(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ClickableCard initializes chosen=False, consolidates painting onto Card
    so flourished cards draw corner flourishes once, and custom widgets close
    every QPainter cleanly."""
    p = liveries.THEMES[0].palette_for(False)
    card = ClickableCard(p, flourished=True)
    assert card.chosen is False
    assert "paintEvent" not in ClickableCard.__dict__

    flourish_calls = 0
    real_flourish = pieces_mod.corner_flourishes

    def counted_flourish(
        painter: QPainter, rect: QRectF, palette: Palette, arm: float
    ) -> None:
        nonlocal flourish_calls
        flourish_calls += 1
        real_flourish(painter, rect, palette, arm)

    monkeypatch.setattr(pieces_mod, "corner_flourishes", counted_flourish)
    monkeypatch.setattr(cards_mod, "corner_flourishes", counted_flourish)
    card.resize(240, 120)
    card.set_chosen(True)
    card.grab()
    assert flourish_calls == 1

    # Exercise painting across the custom widgets.
    for widget in (
        Card(p),
        FleuronRule(p),
        Band("Brave", 0, p, lambda _i: None),
        StateSwitch(("off", "on"), "on", {"off": "dim", "on": "mark"}, p, None),
        StateSwitch(("off", "on"), "mixed", {"off": "dim", "on": "mark"}, p, None),
    ):
        if isinstance(widget, Band):
            widget.set_chosen(True)
        widget.resize(160, 40)
        widget.grab()


def test_widget_edge_cases_score_field_modal_budget_shrink_and_band_guards(
    app: QApplication,
) -> None:
    """click_at does not replay behind a modal dialog, BudgetView shrinks and
    regrows meters above its facts, and Band ignores right-clicks, auto-repeats,
    and modified keys."""
    p = liveries.THEMES[0].palette_for(False)

    # 1. ScoreField.click_at modal guard.
    host = QWidget()
    host.resize(200, 120)
    button = QPushButton("Target", host)
    button.setGeometry(20, 20, 100, 40)
    clicks: list[bool] = []
    button.clicked.connect(lambda: clicks.append(True))
    host.show()
    app.processEvents()
    spot = button.mapToGlobal(button.rect().center())

    modal = QDialog(host)
    modal.setModal(True)
    modal.resize(160, 100)
    modal_button = QPushButton("ModalTarget", modal)
    modal_button.setGeometry(20, 20, 100, 40)
    modal_clicks: list[bool] = []
    modal_button.clicked.connect(lambda: modal_clicks.append(True))
    modal.show()
    app.processEvents()
    assert QApplication.activeModalWidget() is modal
    click_at(host, spot, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert clicks == []
    # Replaying inside the active modal itself is allowed.
    click_at(
        modal,
        modal_button.mapToGlobal(modal_button.rect().center()),
        Qt.MouseButton.LeftButton,
    )
    app.processEvents()
    assert modal_clicks == [True]
    modal.close()
    app.processEvents()
    click_at(host, spot, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert clicks == [True]
    host.close()

    # 2. BudgetView shrink and regrow keeps MeterBars above facts/phrases.
    m1 = Meter(label="First", spent=5, total=10)
    m2 = Meter(label="Second", spent=2, total=10)
    facts = (Fact(label="Cap", value="5"),)
    view = BudgetView(p)
    view.show_budget(Budget(meters=(m1, m2), facts=facts))
    assert len(view.bars) == 2
    view.show_budget(Budget(meters=(m1,), facts=facts))
    assert len(view.bars) == 1
    view.show_budget(Budget(meters=(), facts=facts))
    assert len(view.bars) == 0
    view.show_budget(Budget(meters=(m1, m2), facts=facts))
    assert len(view.bars) == 2
    layout_widgets = [
        view.column.itemAt(i).widget() for i in range(view.column.count())
    ]
    assert isinstance(layout_widgets[0], MeterBar)
    assert isinstance(layout_widgets[1], MeterBar)

    _check_band_guards(app, p)


def _check_band_guards(app: QApplication, p: Palette) -> None:
    chosen: list[int] = []
    band = Band("Brave", 2, p, chosen.append)
    band.resize(200, 30)
    band.show()
    band.setFocus()
    app.processEvents()
    QTest.mouseClick(band, Qt.MouseButton.RightButton)
    QTest.mouseClick(band, Qt.MouseButton.MiddleButton)
    assert chosen == []
    QTest.mouseClick(band, Qt.MouseButton.LeftButton)
    assert chosen == [2]
    QApplication.sendEvent(
        band,
        QKeyEvent(
            QEvent.Type.KeyPress,
            Qt.Key.Key_Return,
            Qt.KeyboardModifier.NoModifier,
            autorep=True,
        ),
    )
    QApplication.sendEvent(
        band,
        QKeyEvent(
            QEvent.Type.KeyPress,
            Qt.Key.Key_Return,
            Qt.KeyboardModifier.ControlModifier,
        ),
    )
    assert chosen == [2]
    QTest.keyClick(band, Qt.Key.Key_Space)
    assert chosen == [2, 2]
    band.close()
