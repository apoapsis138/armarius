"""Count-based startup, rendering, and interactive performance guards for the
desktop shell."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from gui_kit import (
    app_fixture,  # noqa: F401
    saga,
)
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QEnterEvent, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from armarius import paths, settings
from armarius.gui import (
    fold,
    icon,
    image_cache,
    marks,
    medallions,
    motion,
    pictures,
    settings_window,
    worksheet,
)
from armarius.gui.characteristic_cards import CharacteristicCards
from armarius.gui.filter_bar import FilterBar
from armarius.gui.form_window import FormWindow
from armarius.gui.listed_field import ListedField
from armarius.gui.settings_window import SettingsWindow
from armarius.gui.source import Opening
from armarius.gui.step_abilities import AbilitiesTable
from armarius.gui.style import liveries
from armarius.gui.style.pills import FILTER, SETTING, pill
from armarius.gui.window import MainWindow
from armarius.gui.worksheet import WorksheetPage
from armarius.port import Asked, Entry, Fact, FormRequest, Question, SectionView
from armarius.records import AbilityXp, Character
from tools.render_app_icon import render_icon

_STARTUP_PROBE = """
import json, os, sys
from pathlib import Path
from PySide6.QtWidgets import QApplication
from armarius import paths

tmp = Path(sys.argv[1])
paths.sagas_dir = lambda: tmp / "sagas"
paths.settings_file = lambda: tmp / "app_settings.json"
(tmp / "sagas").mkdir(parents=True, exist_ok=True)
if len(sys.argv) > 2 and sys.argv[2]:
    (tmp / "app_settings.json").write_text(sys.argv[2], encoding="utf-8")

app = QApplication([])
from armarius.gui.window import MainWindow
win = MainWindow()
win.show()
app.processEvents()
gui_mods = sorted(
    m for m in sys.modules if m == "armarius.gui" or m.startswith("armarius.gui.")
)
win.close()
print(json.dumps(gui_mods))
"""


def _startup_gui_modules(tmp_path: Path, settings_json: str = "") -> list[str]:
    env = {
        **os.environ,
        "QT_QPA_PLATFORM": "offscreen",
        "ARMARIUS_MOTION": "off",
        "ARMARIUS_SOUNDS": "off",
    }
    raw = subprocess.check_output(
        [sys.executable, "-c", _STARTUP_PROBE, str(tmp_path), settings_json],
        env=env,
        text=True,
    )
    return json.loads(raw)


def test_main_window_startup_loads_under_35_gui_modules(tmp_path: Path) -> None:
    loaded = _startup_gui_modules(tmp_path)
    assert len(loaded) < 35, f"loaded {len(loaded)} gui modules:\n" + "\n".join(loaded)
    deferred = {
        "armarius.gui.character_sheet",
        "armarius.gui.worksheet",
        "armarius.gui.content_page",
        "armarius.gui.changes",
        "armarius.gui.help",
        "armarius.gui.help_over",
        "armarius.gui.settings_window",
        "armarius.gui.style.true_lineages",
        "armarius.gui.style.mystery_cults",
        "armarius.gui.style.societates",
        "armarius.gui.style.diedne",
        "armarius.gui.style.illumination",
        "armarius.gui.style.illumination_ornament",
        "armarius.gui.marks",
        "armarius.gui.mark_charges",
        "armarius.gui.gild_charges",
        "armarius.gui.medallion_crafts",
        "armarius.gui.medallion_seals",
    }
    present = sorted(deferred & set(loaded))
    assert not present, f"deferred modules loaded at startup: {present}"
    charges = [m for m in loaded if m.startswith("armarius.gui.charges")]
    assert not charges, f"charge modules loaded at startup: {charges}"


def test_lazy_liveries_load_only_active_house_family_and_on_demand_art_works(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    loaded = _startup_gui_modules(
        tmp_path, json.dumps({"desktop_theme": "Tremere", "desktop_dark": False})
    )
    assert "armarius.gui.style.true_lineages" in loaded
    for inactive in (
        "armarius.gui.style.mystery_cults",
        "armarius.gui.style.societates",
        "armarius.gui.style.diedne",
    ):
        assert inactive not in loaded

    # Pre-rendered app icon serves every size without null pixmaps, and a
    # missing asset raises instead of poisoning the cache with a null pixmap.
    fresh = image_cache.ImageCache()
    with monkeypatch.context() as patch:
        patch.setattr(image_cache, "IMAGES", fresh)
        with monkeypatch.context() as missing:
            missing.setitem(icon.APP_ICONS, 64, tmp_path / "missing-icon.png")
            with pytest.raises(OSError, match="could not load app icon asset"):
                icon.icon_pixmap(64)
        pm64 = icon.icon_pixmap(64)
        assert not pm64.isNull() and pm64.width() == 64 and pm64.height() == 64
    app_ico = icon.app_icon()
    assert not app_ico.isNull()
    for size in icon.SIZES:
        pm = icon.icon_pixmap(size)
        assert not pm.isNull() and pm.width() == size and pm.height() == size
        got = pm.toImage().convertToFormat(QImage.Format.Format_ARGB32)
        want = render_icon(size).toImage().convertToFormat(QImage.Format.Format_ARGB32)
        got_bytes, want_bytes = bytes(got.constBits()), bytes(want.constBits())
        mean_diff = sum(
            abs(a - b) for a, b in zip(got_bytes, want_bytes, strict=True)
        ) / len(got_bytes)
        assert mean_diff < 1.0, (
            f"icon-{size}.png drifted from paint_initial ({mean_diff:.2f})"
        )

    # On-demand ability marks, gild marks, and all medallion styles still draw.
    p = liveries.THEMES[0].palette_for(False)
    for pic in (
        marks.pixmap("Latin", "Academic", p["heading"], 24, 1.0),
        marks.gild_pixmap("Oak", p["heading"], 24, 1.0),
    ):
        assert not pic.isNull()
    for style_key in (
        "stained_glass",
        "illuminated",
        "wax_seal",
        "enamel",
        "book_of_hours",
        "pen_and_wash",
    ):
        canvas = QImage(80, 80, QImage.Format.Format_ARGB32_Premultiplied)
        canvas.fill(0)
        painter = QPainter(canvas)
        medallions.paint(painter, style_key, QPointF(40, 40), 20.0, "Spring", 1220, p)
        painter.end()
        assert any(bytes(canvas.constBits()))


def test_drafting_toggle_skips_app_stylesheet_reload(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "settings_file", lambda: tmp_path / "app_settings.json")
    monkeypatch.setattr(paths, "sagas_dir", lambda: tmp_path / "sagas")
    win = MainWindow()
    reloads: list[str] = []
    orig = app.setStyleSheet
    monkeypatch.setattr(
        app,
        "setStyleSheet",
        lambda css: (reloads.append(css), orig(css))[1],
    )
    win.set_drafting(True)
    win.set_drafting(False)
    win.set_drafting(True)
    assert reloads == []
    win.close()


def test_load_settings_cached_zero_file_reads_and_json_fidelity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = tmp_path / "one.json"
    second = tmp_path / "two.json"
    monkeypatch.setattr(paths, "settings_file", lambda: first)
    settings.update_settings(zoom=110, nested={"a": 1}, pair=(1, 2))

    # First read populates the cache from JSON on disk (tuples decode as lists).
    loaded = settings.load_settings()
    assert loaded["zoom"] == 110 and loaded["pair"] == [1, 2]
    assert isinstance(loaded["pair"], list)

    # Warm cached calls perform zero file opens/content reads and zero JSON
    # parses (only `stat()` runs to detect external edits).
    opens = 0
    parses = 0
    real_open = Path.open
    real_loads = json.loads

    def counted_open(self: Path, *args: object, **kwargs: object):
        nonlocal opens
        if self in (first, second):
            opens += 1
        return real_open(self, *args, **kwargs)  # type: ignore[arg-type]

    def counted_loads(*args: object, **kwargs: object):
        nonlocal parses
        parses += 1
        return real_loads(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "open", counted_open)
    monkeypatch.setattr(json, "loads", counted_loads)
    # Caller mutation must not corrupt the cached dict.
    loaded["zoom"] = 999
    nested = loaded["nested"]
    assert isinstance(nested, dict)
    nested["a"] = 42
    again = settings.load_settings()
    assert again["zoom"] == 110 and again["nested"] == {"a": 1}
    assert opens == 0 and parses == 0

    # Writing invalidates the cache; external edits and switching paths do too.
    settings.update_settings(zoom=125)
    opens = parses = 0
    assert settings.load_settings()["zoom"] == 125
    assert opens == 1 and parses == 1
    assert settings.load_settings()["zoom"] == 125
    assert opens == 1 and parses == 1
    first.write_text(json.dumps({"zoom": 140}), encoding="utf-8")
    assert settings.load_settings()["zoom"] == 140
    monkeypatch.setattr(paths, "settings_file", lambda: second)
    assert settings.load_settings() == {}


def test_specialty_edit_triggers_zero_sqlite_reads(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "settings_file", lambda: tmp_path / "app_settings.json")
    monkeypatch.setattr(paths, "sagas_dir", lambda: tmp_path / "sagas")
    novice = Character(
        id="ch-spec",
        name="Spec",
        type="grog",
        play_state="In Creation",
        abilities=(AbilityXp(id="ab_awareness", xp=5, specialty=""),),
    )
    path = saga(tmp_path, records=(novice,))
    win = MainWindow()
    win.open_saga(path)
    win.open_worksheet(novice.id)
    page = win.current_page()
    assert isinstance(page, WorksheetPage)
    page.codex.open_chapter("Early Childhood")
    step_w = page.codex.pages.currentWidget()
    assert step_w is not None
    table = step_w.findChild(AbilitiesTable)
    assert table is not None

    assert win.saga is not None
    snapshots = 0
    orig_snapshot = win.saga.reader.snapshot

    def count_snapshot(*args: object, **kwargs: object):
        nonlocal snapshots
        snapshots += 1
        return orig_snapshot(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(win.saga.reader, "snapshot", count_snapshot)
    spec_line = table.specialties["ab_awareness"]
    spec_line.setFocus()
    QTest.keyClicks(spec_line, "alertness")
    assert snapshots == 0
    assert table.editing.specialties["ab_awareness"].now == "alertness"

    # Positive control: proving the snapshot counter observes live XP edits.
    xp_box = table.boxes["ab_awareness"]
    xp_box.setValue(xp_box.value() + 1)
    assert snapshots >= 1
    win.close()


def test_form_window_open_calls_asked_once_skips_rebuilds_and_flushes_enter(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "settings_file", lambda: tmp_path / "app_settings.json")
    monkeypatch.setattr(paths, "sagas_dir", lambda: tmp_path / "sagas")
    path = saga(tmp_path)
    win = MainWindow()
    win.open_saga(path)

    asked_calls = 0

    def asks(given: dict[str, object]) -> Asked:
        nonlocal asked_calls
        asked_calls += 1
        return Asked(
            questions=(
                Question(
                    key="name",
                    label="Name",
                    kind="text",
                    now=str(given.get("name", "A")),
                ),
            ),
            says="Edit name",
        )

    request = FormRequest[object](
        title="Rename",
        asks=asks,
        build=lambda answers: answers,
        confirm="Save",
    )
    removed = 0

    def drive(box: QDialog) -> int:
        nonlocal removed
        assert isinstance(box, FormWindow)
        assert asked_calls == 1
        orig_remove = box.grid.removeWidget

        def count_remove(widget: QWidget) -> None:
            nonlocal removed
            removed += 1
            orig_remove(widget)

        monkeypatch.setattr(box.grid, "removeWidget", count_remove)
        line = box.findChild(QLineEdit)
        assert line is not None
        line.setFocus()
        QTest.keyClicks(line, "B")
        QTest.keyClicks(line, "C")
        assert removed == 0
        box.reject()
        return int(QDialog.DialogCode.Rejected)

    win.ask = drive
    win.changes.show(Opening(request=request, again=lambda: request))
    assert removed == 0

    # Typing in a debounced ListedField and pressing Return immediately must
    # flush the search before submitting so the filtered entry is chosen.
    monkeypatch.delenv(motion.ENV_VAR, raising=False)
    listing = SectionView(
        key="spells",
        title="Spells",
        columns=("Name",),
        entries=(
            Entry(key="a", cells=("Arc of Ribbons",)),
            Entry(key="b", cells=("Pilum of Fire",)),
            Entry(key="c", cells=("Wizard's Leap",)),
        ),
    )
    submitted: list[object] = []

    def spell_asks(given: dict[str, object]) -> Asked:
        return Asked(
            questions=(
                Question(
                    key="spell",
                    label="Spell",
                    kind="pick",
                    now=str(given.get("spell", "a")),
                    listing=listing,
                ),
            ),
            says="Pick a spell",
        )

    spell_req = FormRequest[object](
        title="Add Spell", asks=spell_asks, build=lambda ans: ans, confirm="Add"
    )
    p = liveries.THEMES[0].palette_for(False)
    picker = FormWindow(
        spell_req,
        lambda: spell_req,
        lambda ans: (submitted.append(ans), ans)[1],
        p,
        win,
        lambda d: d.exec(),
    )
    picker.show()
    app.processEvents()
    listed = picker.findChild(ListedField)
    assert listed is not None
    listed.bar.search.setFocus()
    QTest.keyClicks(listed.bar.search, "pilum")
    QTest.keyClick(listed.bar.search, Qt.Key.Key_Return)
    app.processEvents()
    assert submitted == [{"spell": "b"}]
    picker.close()
    win.close()


def _pixel_bytes(widget: QWidget) -> bytes:
    img = widget.grab().toImage().convertToFormat(QImage.Format.Format_ARGB32)
    return bytes(img.constBits())


def _inner_image(widget: QWidget, pad: int = 4) -> QImage:
    img = widget.grab().toImage()
    return img.copy(pad, pad, img.width() - 2 * pad, img.height() - 2 * pad)


def _green_text_pixels(widget: QWidget) -> int:
    """Count greenish pixels (`G > R + 4`) in the text area (excluding border
    and right-side caret), independent of platform font antialiasing."""
    img = widget.grab().toImage().convertToFormat(QImage.Format.Format_ARGB32)
    crop = img.copy(4, 4, max(1, img.width() - 28), max(1, img.height() - 8))
    return sum(
        1
        for y in range(crop.height())
        for x in range(crop.width())
        if crop.pixelColor(x, y).green() > crop.pixelColor(x, y).red() + 4
    )


def _darkest_red(widget: QWidget) -> int:
    """Lowest red channel in the widget interior (proves foreground vs label ink)."""
    crop = _inner_image(widget).convertToFormat(QImage.Format.Format_ARGB32)
    return min(
        crop.pixelColor(x, y).red()
        for y in range(crop.height())
        for x in range(crop.width())
    )


def _count_colour(img: QImage, hex_colour: str, tol: int = 4) -> int:
    target = QColor(hex_colour)
    rgb = img.convertToFormat(QImage.Format.Format_ARGB32)
    return sum(
        1
        for y in range(rgb.height())
        for x in range(rgb.width())
        if abs(rgb.pixelColor(x, y).red() - target.red()) <= tol
        and abs(rgb.pixelColor(x, y).green() - target.green()) <= tol
        and abs(rgb.pixelColor(x, y).blue() - target.blue()) <= tol
    )


def test_filter_bar_debounces_search_and_settings_writes(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "settings_file", lambda: tmp_path / "app_settings.json")
    monkeypatch.setattr(paths, "sagas_dir", lambda: tmp_path / "sagas")
    p = liveries.THEMES[0].palette_for(False)
    section = SectionView(
        key="spells",
        title="Spells",
        columns=("Name",),
        entries=(
            Entry(
                key="a",
                cells=("Pilum of Fire",),
                facets=(Fact(label="Form", value="Ignem"),),
            ),
            Entry(
                key="b",
                cells=("Arc of Fiery Ribbons",),
                facets=(Fact(label="Form", value="Ignem"),),
            ),
            Entry(
                key="c",
                cells=("Wizard's Leap",),
                facets=(Fact(label="Form", value="Corpus"),),
            ),
        ),
    )
    changed_count = 0
    writes = 0
    real_update = settings.update_settings

    def count_update(**kwargs: object) -> None:
        nonlocal writes
        writes += 1
        real_update(**kwargs)

    def on_changed() -> None:
        nonlocal changed_count
        changed_count += 1

    monkeypatch.setattr(settings, "update_settings", count_update)
    monkeypatch.delenv(motion.ENV_VAR, raising=False)
    bar = FilterBar(
        section,
        "perf_test_filters",
        p,
        on_changed,
        search_delay_ms=25,
        save_delay_ms=40,
    )
    # Rapid search typing coalesces into one callback when the timer fires.
    bar.search.setText("p")
    bar.search.setText("pi")
    bar.search.setText("pil")
    assert changed_count == 0
    QTest.qWait(80)
    assert changed_count == 1

    # Rapid facet clicks coalesce into zero disk writes until flushed once.
    chips = [b for b in bar.findChildren(QPushButton) if b.property("chip") is True]
    assert len(chips) >= 2
    chips[0].click()
    chips[1].click()
    chips[0].click()
    assert writes == 0
    bar.flush_kept()
    assert writes == 1
    bar.deleteLater()


def test_settings_window_updates_in_place_pixel_identically(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "settings_file", lambda: tmp_path / "app_settings.json")
    monkeypatch.setattr(paths, "sagas_dir", lambda: tmp_path / "sagas")
    win = MainWindow()
    win.open_settings()
    dialogs = [d for d in win.findChildren(SettingsWindow) if d.isVisible()]
    assert len(dialogs) == 1
    first_dialog = dialogs[0]
    win.choose_theme("Tremere", True)
    assert first_dialog.isVisible() and first_dialog.dark is True
    assert first_dialog.chosen() == "Tremere"
    first_dialog.themes.setFocus()
    app.processEvents()
    reused_size, reused_bits = first_dialog.size(), _pixel_bytes(first_dialog)
    fresh = SettingsWindow(win.palette_, win.theme, lambda _n, _d: None, win, dark=True)
    fresh.show()
    fresh.themes.setFocus()
    app.processEvents()
    assert reused_size == fresh.size() and reused_bits == _pixel_bytes(fresh)
    fresh.close()
    win.choose_theme("Scriptorum", False)
    assert first_dialog.dark is False
    win.close()


def test_flyweight_caches_reuse_images_across_calls(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    fresh = image_cache.ImageCache()
    monkeypatch.setattr(image_cache, "IMAGES", fresh)
    monkeypatch.setattr(pictures, "IMAGES", fresh)
    p = liveries.THEMES[0].palette_for(False)
    theme = liveries.THEMES[0]

    def check_miss_then_hit(fn) -> None:
        before = fresh.used
        fn()
        after_miss = fresh.used
        assert after_miss > before
        fn()
        assert fresh.used == after_miss

    base = pictures.pixmap(pictures.artwork.icon("help"), p["label"], 20, 2.0)
    check_miss_then_hit(lambda: pictures.faded(base))
    check_miss_then_hit(lambda: pictures.gear_icon(p["label"]))
    check_miss_then_hit(lambda: settings_window.sample(theme, False))
    check_miss_then_hit(lambda: worksheet.step_mark("✔", p))
    check_miss_then_hit(
        lambda: fold.FoldingPane(p, "Check", "check_folded").fold_button.icon()
    )
    med = medallions.Medallion("Spring", 1220, p, radius=18)
    check_miss_then_hit(med.grab)

    host = QWidget()
    host.resize(200, 200)
    draws = 0

    def draw_seal(painter: QPainter, centre: QPointF, radius: float) -> None:
        nonlocal draws
        draws += 1
        medallions.member_seal(painter, centre, radius, None, "M")

    seal = motion.PressedSeal(host, draw_seal, cache_key=("member_seal", "M"))
    seal.shown = 1.0
    seal.grab()
    seal.scale = 1.0
    seal.grab()
    assert draws == 1

    before_marks = fresh.used
    m1 = marks.pixmap("Area Lore (Normandy)", "General", p["heading"], 24, 1.0)
    after_first_mark = fresh.used
    m2 = marks.pixmap("Area Lore (Paris)", "General", p["heading"], 24, 1.0)
    assert after_first_mark > before_marks
    assert m1.cacheKey() == m2.cacheKey() and fresh.used == after_first_mark


def test_characteristic_captions_fit_on_open(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "settings_file", lambda: tmp_path / "app_settings.json")
    monkeypatch.setattr(paths, "sagas_dir", lambda: tmp_path / "sagas")
    ch = Character(id="ch-cap", name="Flamma", type="magus", play_state="In Creation")
    saga_path = saga(tmp_path, records=(ch,))

    for width, height, expected in (
        (1100, 700, ["Int", "Per", "Str"]),
        (1280, 860, ["Intelligence", "Perception", "Strength"]),
    ):
        win = MainWindow()
        win.resize(width, height)
        win.open_saga(saga_path)
        win.open_character(ch.id)
        win.show()
        app.processEvents()
        cards = win.findChild(CharacteristicCards)
        assert cards is not None
        got = [
            card.column.itemAt(1).widget().text()  # type: ignore[union-attr]
            for card in list(cards.cards.values())[:3]
        ]
        assert got == expected
        win.close()


def test_shared_stylesheet_control_parity(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "settings_file", lambda: tmp_path / "app_settings.json")
    monkeypatch.setattr(paths, "sagas_dir", lambda: tmp_path / "sagas")

    # Unselected filter chips stay transparent on hover inside a drafting window.
    win = MainWindow()
    win.set_drafting(True)
    p_draft = win.palette_
    chip = pill(FILTER, "Ignem", p_draft["label"], p_draft, on_click=lambda: None)
    host = QWidget(win)
    QVBoxLayout(host).addWidget(chip)
    win.setCentralWidget(host)
    win.resize(300, 120)
    win.show()
    app.processEvents()
    before = _pixel_bytes(chip)
    app.sendEvent(chip, QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
    app.processEvents()
    assert before == _pixel_bytes(chip)
    win.close()

    # Checked boxes and focused unselected chips inside a drafting dialog keep
    # their checked primary fill and label ink (excluding the outer focus ring).
    dlg = QDialog()
    dlg.setProperty("draft", True)
    check = QCheckBox("Enabled")
    check.setChecked(True)
    dchip = pill(FILTER, "Ignem", p_draft["label"], p_draft, on_click=lambda: None)
    for w in (check, dchip):
        (dlg.layout() or QVBoxLayout(dlg)).addWidget(w)
    dlg.resize(220, 120)
    dlg.show()
    dchip.setFocus()
    app.processEvents()
    assert _count_colour(check.grab().toImage(), p_draft["primary"]) > 40
    assert _count_colour(_inner_image(dchip), p_draft["heading"]) == 0
    dlg.close()

    # SettingValue honours its requested tone colour (including on hover) and a
    # plain #picker keeps foreground ink (darker than label ink across platforms).
    p_play = liveries.THEMES[0].palette_for(False)
    box = QWidget()
    sv = pill(SETTING, "MMMM", p_play["text-success"], p_play, on_click=lambda: None)
    picker = QPushButton("MMMM")
    picker.setObjectName("picker")
    for w in (sv, picker):
        (box.layout() or QVBoxLayout(box)).addWidget(w)
    box.resize(200, 120)
    box.show()
    app.processEvents()
    assert _green_text_pixels(sv) > 10
    app.sendEvent(sv, QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
    app.processEvents()
    assert _green_text_pixels(sv) > 10
    assert _count_colour(_inner_image(sv), p_play["heading"], tol=20) == 0
    assert _darkest_red(picker) < QColor(p_play["label"]).red() - 10
    box.close()
