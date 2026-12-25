"""A sheet in its Codex, offscreen: the rail turns the chapters, the Inspector
shows what is chosen, and both keep their place when the page is drawn again."""

from __future__ import annotations

import gc
import os
import weakref
from dataclasses import replace
from pathlib import Path

import pytest
from gui_kit import (  # noqa: F401
    FLAMMA,
    RECORDS,
    WAIT,
    app_fixture,
    click_rail,
    saga,
    sagas_fixture,
    window_fixture,
    words,
)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QLabel,
    QPushButton,
    QScrollArea,
    QWidget,
)

from armarius.commands import (
    Applied,
    Desk,
    Put,
    RecordsRead,
)
from armarius.gui.markup_html import to_html
from armarius.gui.themes import liveries
from armarius.gui.widgets import Codex, offer_rows
from armarius.gui.window import MainWindow
from armarius.markup import markdown_text, plain
from armarius.port import (
    Fact,
    Summary,
)
from armarius.records import (
    AbilityXp,
    Character,
)


def _assert_codex_retries_and_cleans_rows(
    codex: Codex, attempts: dict[str, int], built: list[str]
) -> None:
    click_rail(codex, "Spells")
    assert attempts["Spells"] == 1 and built == ["Abilities"]
    click_rail(codex, "Spells")
    assert attempts["Spells"] == 2 and built == ["Abilities", "Spells"]

    _right_click_rail(codex, "Flaws")
    assert attempts["Flaws"] == 1
    click_rail(codex, "Flaws")
    assert attempts["Flaws"] == 2 and "Flaws" in built
    _press_and_drag_off(codex, "Notes")
    assert attempts["Notes"] == 1
    click_rail(codex, "Notes")
    assert attempts["Notes"] == 2 and "Notes" in built

    codex.open_chapter("Virtues")
    assert attempts["Virtues"] == 1 and "Virtues" not in built
    assert codex.open_chapter("Virtues")
    assert attempts["Virtues"] == 2 and "Virtues" in built
    assert codex.open_chapter("Missing") is False and codex.open_chapter("Abilities")

    codex.inspect_summary(
        Summary(
            title="Pilum of Fire",
            subtitle="CrIg",
            facts=(Fact(label="Level", value="20"),),
            description="Short",
            abridged=True,
            full_description="Full text for Pilum of Fire",
        ),
        extra=QLabel("Extra note"),
    )
    assert codex.inspector.title.text() == "Pilum of Fire"
    assert "Extra note" in words(codex.inspector)
    assert any(
        b.text() == "Read in full" for b in codex.inspector.findChildren(QPushButton)
    )
    holder = offer_rows(QLabel("rows"), "spells", lambda _id: None)
    offer_rows(holder, "spells", lambda _id, w=holder: w)
    ref = weakref.ref(holder)
    del holder
    gc.collect()
    assert ref() is None


def _press_and_drag_off(codex: Codex, name: str) -> None:
    row = codex.chapters().index(name)
    rect = codex.rail.visualItemRect(codex.rail.item(row))
    viewport = codex.rail.viewport()
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=rect.center())
    QTest.mouseRelease(
        viewport, Qt.MouseButton.LeftButton, pos=viewport.rect().bottomRight()
    )


def _right_click_rail(codex: Codex, name: str) -> None:
    row = codex.chapters().index(name)
    rect = codex.rail.visualItemRect(codex.rail.item(row))
    QTest.mouseClick(
        codex.rail.viewport(), Qt.MouseButton.RightButton, pos=rect.center()
    )


def test_codex_runs_on_port_summary_and_edge_grip_folds_inspector(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
):
    """The Codex opens on the port's Summary, retries a failed lazy chapter,
    folds the Inspector via its left-edge grip even when settings can't save,
    and keeps titles plain text."""
    p = liveries.THEMES[0].palette_for(False)
    assert "</span> after" in to_html(markdown_text("**foo\\\\** after"), p)
    assert (
        plain("[b]foo\\\\[/b] after"),
        markdown_text("*first **second***"),
        markdown_text("**first *second***"),
        markdown_text("~~(***both** italic*)~~"),
        markdown_text("***both***"),
    ) == (
        "foo\\ after",
        "[i]first [b]second[/b][/i]",
        "[b]first [i]second[/i][/b]",
        "[s]([i][b]both[/b] italic[/i])[/s]",
        "[b][i]both[/i][/b]",
    )

    summary = Summary(
        title="<b>Leandro</b><img src='x'>",
        subtitle="<i>Seeker</i>",
        facts=(Fact(label="Age", value="50"),),
    )
    codex = Codex(p, summary)
    built: list[str] = []
    attempts: dict[str, int] = {}
    fail_once = {
        "Abilities": True,
        "Spells": True,
        "Virtues": True,
        "Flaws": True,
        "Notes": True,
    }

    def lazy(name: str) -> QWidget:
        attempts[name] = attempts.get(name, 0) + 1
        if fail_once.pop(name, False):
            raise RuntimeError(f"{name} failed once")
        built.append(name)
        return QLabel(f"Chapter {name}")

    for title, icon in (
        ("Abilities", "abilities"),
        ("Spells", "spells"),
        ("Virtues", "virtues_and_flaws"),
        ("Flaws", "virtues_and_flaws"),
        ("Notes", "abilities"),
    ):
        codex.add(title, icon, lambda n=title: lazy(n))
    codex.resize(1200, 720)
    with pytest.raises(RuntimeError, match="Abilities failed once"):
        codex.settle()
    codex.show()
    app.processEvents()
    assert built == ["Abilities"]
    assert (
        codex.inspector.title.textFormat()
        == codex.inspector.subtitle.textFormat()
        == Qt.TextFormat.PlainText
    )
    assert codex.inspector.title.text() == "<b>Leandro</b><img src='x'>"
    assert "Age:" in codex.inspector.body.text() and "50" in codex.inspector.body.text()
    assert not hasattr(codex.inspector, "fold")
    assert codex.inspector_pane.fold_button.isVisible()

    def refuse_save(**_: object) -> None:
        raise PermissionError("read only")

    with monkeypatch.context() as patch:
        patch.setattr("armarius.settings.update_settings", refuse_save)
        QTest.mouseClick(codex.inspector_pane.fold_button, Qt.MouseButton.LeftButton)
        app.processEvents()
        assert (
            codex.inspector_pane.collapsed
            and codex.inspector_pane.strip.isVisible()
            and not codex.inspector_pane.fold_button.isVisible()
        )
        QTest.mouseClick(codex.inspector_pane.strip, Qt.MouseButton.LeftButton)
        app.processEvents()
        assert not codex.inspector_pane.collapsed

    _assert_codex_retries_and_cleans_rows(codex, attempts, built)
    codex.close()


def _assert_creation_scroll_resets(
    window: MainWindow, creating: Character, monkeypatch: pytest.MonkeyPatch
) -> None:
    window.resize(1280, 420)
    window.open_character(creating.id)
    creating_codex = window.page().findChild(Codex)
    assert creating_codex is not None and creating_codex.chapters()[0] == "Creation"
    step_row = creating_codex.pages.currentWidget().findChild(QFrame, "sheetRow")
    assert step_row is not None
    QTest.mouseClick(step_row, Qt.MouseButton.LeftButton)
    assert creating_codex.inspector.subtitle.text() == ""
    assert "Source:" in creating_codex.inspector.body.text()
    creating_area = creating_codex.pages.currentWidget()
    assert isinstance(creating_area, QScrollArea)
    bar = creating_area.verticalScrollBar()
    bar.setRange(0, 200)
    bar.setValue(120)
    with monkeypatch.context() as patch:
        patch.setattr("armarius.port.views.creation_view", lambda *_a: None)
        window.redraw(keep_place=True)
        QApplication.processEvents()
    after_codex = window.page().findChild(Codex)
    assert after_codex is not None and after_codex.chapters()[0] == "Abilities"
    after_area = after_codex.pages.currentWidget()
    assert isinstance(after_area, QScrollArea)
    assert after_area.verticalScrollBar().maximum() > 0
    assert after_area.verticalScrollBar().value() == 0
    window.resize(1280, 860)


def test_sheet_rail_clicks_compact_window_and_single_chapter(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    """Clicking rail chapters turns the sheet, resizing a short window draws
    compact rail rows, finishing Creation resets scroll on Abilities, and a
    single-chapter page renders without other tabs."""
    from armarius.gui import sheet_page as sheet_page_mod
    from armarius.port import SECTIONS

    assert set(SECTIONS) <= set(sheet_page_mod._SECTION_ICONS)
    creating = replace(
        FLAMMA,
        id="ch-creating",
        name="Novice",
        play_state="In Creation",
        year_of_birth=1200,
        abilities=tuple(
            AbilityXp(id=ab_id, xp=15)
            for ab_id in (
                "ab_awareness",
                "ab_artes_liberales",
                "ab_athletics",
                "ab_brawl",
                "ab_charm",
                "ab_concentration",
                "ab_folk_ken",
                "ab_guile",
                "ab_magic_theory",
                "ab_parma_magica",
            )
        ),
    )
    window.resize(1280, 860)
    window.open_saga(saga(sagas, records=(*RECORDS, FLAMMA, creating)))
    _assert_creation_scroll_resets(window, creating, monkeypatch)

    window.open_character("ch-flamma")
    codex = window.page().findChild(Codex)
    assert codex is not None and not codex.short_rows()
    assert codex.chapters() == ["Abilities", "Virtues and Flaws", "Spells"]
    assert "Spring 1220" in words(codex.side)

    click_rail(codex, "Spells")
    assert "Pilum of Fire" in words(codex.pages.currentWidget())
    codex.rail.setFocus()
    QTest.keyClick(codex.rail, Qt.Key.Key_Up)
    assert codex.rail.currentItem().text() == "Virtues and Flaws"
    assert "Tough" in words(codex.pages.currentWidget())

    window.resize(1100, 700)
    QApplication.processEvents()
    assert codex.short_rows()
    window.resize(1280, 860)
    QApplication.processEvents()
    assert not codex.short_rows()

    only_abilities = {"abilities": SECTIONS["abilities"]}
    monkeypatch.setattr("armarius.port.views.SECTIONS", only_abilities)
    window.redraw()
    single = window.page().findChild(Codex)
    assert single is not None and single.chapters() == ["Abilities"]


def _assert_read_in_full_survives_redraw_and_cleans_up(
    window: MainWindow, codex: Codex
) -> None:
    from shiboken6 import isValid

    read_button = next(
        b
        for b in codex.inspector.findChildren(QPushButton)
        if b.text() == "Read in full"
    )
    QTest.mouseClick(read_button, Qt.MouseButton.LeftButton)
    reading = codex.inspector._reading
    assert reading is not None and reading.isVisible()
    full_labels = " ".join(label.text() for label in reading.findChildren(QLabel))
    assert len(full_labels) > 750 and "Artes Liberales" in full_labels

    # An unrelated saga change redraws the sheet without destroying the open dialog.
    opened = window.saga
    assert opened is not None
    assert isinstance(
        opened.writer.submit(
            Put(
                actor=Desk(),
                read=RecordsRead({FLAMMA.id: 1}),
                record=replace(FLAMMA, name="Flamma Renamed"),
                words="Renamed Flamma.",
            )
        ).result(WAIT),
        Applied,
    )
    QApplication.processEvents()
    assert isValid(reading) and reading.isVisible()
    reading.close()
    QApplication.processEvents()
    assert not isValid(reading)

    # Opening and closing Read in full repeatedly leaves no hidden dialogs behind.
    redrawn = window.page().findChild(Codex)
    assert redrawn is not None
    row = redrawn.pages.currentWidget().findChild(QFrame, "sheetRow")
    assert row is not None
    QTest.mouseClick(row, Qt.MouseButton.LeftButton)
    again_button = next(
        b
        for b in redrawn.inspector.findChildren(QPushButton)
        if b.text() == "Read in full"
    )
    for _ in range(3):
        QTest.mouseClick(again_button, Qt.MouseButton.LeftButton)
        QApplication.processEvents()
        opened_dialog = redrawn.inspector._reading
        assert opened_dialog is not None
        opened_dialog.close()
        QApplication.processEvents()
    assert not window.findChildren(QDialog)


def test_sheet_inspector_rules_totals_fold_memory_and_themes(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    """Clicking sheet rows shows rules, Read in full, and worked totals in the
    Inspector; the left-edge grip folds it and remembers the fold across
    pages and House liveries."""
    from armarius.gui import motion

    leandro = replace(
        FLAMMA,
        id="ch-leandro",
        name="Leandro",
        year_of_birth=1170,
        abilities=(AbilityXp(id="ab_artes_liberales", xp=30, specialty="astronomy"),),
    )
    window.resize(1280, 860)
    window.open_saga(saga(sagas, records=(*RECORDS, FLAMMA, leandro)))
    window.open_character("ch-leandro")
    codex = window.page().findChild(Codex)
    assert codex is not None
    assert codex.inspector.title.text() == "Leandro"
    assert "Age:" in codex.inspector.body.text() and "50" in codex.inspector.body.text()

    row = codex.pages.currentWidget().findChild(QFrame, "sheetRow")
    assert row is not None
    QTest.mouseClick(row, Qt.MouseButton.LeftButton)
    assert codex.inspector.title.text() == "Artes Liberales"
    assert "Read in full" in codex.inspector.body.text()
    _assert_read_in_full_survives_redraw_and_cleans_up(window, codex)
    codex = window.page().findChild(Codex)
    assert codex is not None

    click_rail(codex, "Spells")
    spell_row = codex.pages.currentWidget().findChild(QFrame, "sheetRow")
    assert spell_row is not None
    QTest.mouseClick(spell_row, Qt.MouseButton.LeftButton)
    assert codex.inspector.title.text() == "Pilum of Fire"
    assert (
        "Creo:" in codex.inspector.body.text()
        and "DE p. 213" in codex.inspector.body.text()
    )

    QTest.mouseClick(codex.inspector_pane.fold_button, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    assert codex.inspector_pane.collapsed
    for theme_name, dark in (
        ("Flambeau", True),
        ("Bonisagus", False),
        ("Tytalus", True),
    ):
        window.choose_theme(theme_name, dark)
        reopened = window.page().findChild(Codex)
        assert reopened is not None and reopened.inspector_pane.collapsed
        assert reopened.rail.currentItem().text() == "Spells"

    # Reset motion's cached player afterwards so animation stays off for later tests.
    monkeypatch.setattr(motion, "_player", None)
    monkeypatch.delenv(motion.ENV_VAR, raising=False)
    motion.set_reduced(True)
    reopened.inspect_summary(Summary(title="Quiet"))
    assert reopened.inspector_pane.pulses == 0
    motion.set_reduced(False)
    reopened.inspect_summary(Summary(title="Pulsed"))
    assert reopened.inspector_pane.pulses == 1
    QTest.mouseClick(reopened.inspector_pane.strip, Qt.MouseButton.LeftButton)
    assert not reopened.inspector_pane.collapsed


def test_picture_script_saves_light_and_dark_pictures_of_fixture_pages(
    app: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """tools/page_pictures.py renders distinct light and dark pictures of
    fixture-saga pages offscreen, rejects unknown pages/themes, and maps
    renamed 5.4.0 chapters cleanly."""
    import subprocess

    import page_pictures

    out = tmp_path / "shots"
    assert page_pictures.main(["--out", str(out), "no_such_page"]) == 1
    assert (
        page_pictures.main(["--out", str(out), "--theme", "NoSuchTheme", "saga"]) == 1
    )
    assert (
        page_pictures.resolve_v5_chapter(
            "Virtues and Flaws", ["Abilities", "Virtues & Flaws"]
        )
        == "Virtues & Flaws"
    )
    assert (
        page_pictures.resolve_v5_chapter("Spells", ["Abilities", "Hermetic Magic"])
        == "Hermetic Magic"
    )
    with pytest.raises(ValueError, match="no chapter"):
        page_pictures.resolve_v5_chapter("Missing", ["Abilities"])

    def fail_before(*_args: object, **_kwargs: object) -> list[Path]:
        raise subprocess.CalledProcessError(
            1, ["python", "-c", "HIDDEN_RUNNER_SOURCE"], stderr="missing 5.4.0 tag\n"
        )

    with monkeypatch.context() as patch:
        patch.setattr(page_pictures, "shoot_current", lambda *_a, **_k: [])
        patch.setattr(page_pictures, "shoot_before", fail_before)
        assert page_pictures.main(["--out", str(out), "--before", "saga"]) == 1
        err = capsys.readouterr().err
        assert "missing 5.4.0 tag" in err and "HIDDEN_RUNNER_SOURCE" not in err

    assert (
        page_pictures.main(
            [
                "--out",
                str(out),
                "--size",
                "1280x720",
                "saga",
                "character:mag1",
                "character:creating",
            ]
        )
        == 0
    )
    expected = {
        "saga-light.webp",
        "saga-dark.webp",
        "character-mag1-light.webp",
        "character-mag1-dark.webp",
        "character-creating-light.webp",
        "character-creating-dark.webp",
    }
    written = {p.name for p in out.iterdir() if p.is_file() and p.stat().st_size > 0}
    assert expected <= written
    assert (out / "character-mag1-light.webp").read_bytes() != (
        out / "character-mag1-dark.webp"
    ).read_bytes()
    assert (out / "saga-light.webp").read_bytes() != (
        out / "character-mag1-light.webp"
    ).read_bytes()
