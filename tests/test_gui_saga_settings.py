"""The Saga Settings chapter on the desktop, offscreen: Edit Saga, Medallion
Style, Optional Rules, Saved Saga Settings, and their Inspector details."""

from __future__ import annotations

import html
import re
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
from conftest import INFO
from gui_kit import (
    RECORDS,
    answers,
    app_fixture,  # noqa: F401
    button_of,
    click_rail,
    pick,
    press,
    press_on,
    rows,
    saga,
    sagas_fixture,  # noqa: F401
    typed,
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QPlainTextEdit,
    QPushButton,
    QWidget,
)

from armarius import paths
from armarius.catalog import load_definitive_edition
from armarius.commands import Applied, Desk, FinishCreation, RecordsRead, Refused
from armarius.gui.cards import ClickableCard
from armarius.gui.form_window import FormWindow
from armarius.gui.medallions import Medallion
from armarius.gui.saga_page import SagaPage
from armarius.gui.season_panel import SeasonPanel
from armarius.gui.style.pills import SettingValue
from armarius.gui.widgets import Codex
from armarius.gui.widgets.switches import StateSwitch
from armarius.gui.window import MainWindow
from armarius.port import saga_view
from armarius.records import MEDALLION_SETS, MEDALLION_STYLES, Character
from armarius.rules import is_on
from armarius.seats import Viewer
from armarius.settings import save_saga_settings, saved_saga_settings
from armarius.store import SagaReader

LED = replace(INFO, storyguide="Alex", description="A young covenant.")


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data = tmp_path / "app-data"
    monkeypatch.setenv(paths.ENV_VAR, str(data))
    return data


def _codex(page: QWidget) -> Codex:
    found = page.findChild(Codex)
    assert found is not None
    return found


def _chapter(window: MainWindow) -> QWidget:
    shown = _codex(window.page()).pages.currentWidget()
    assert shown is not None
    return shown


def _open_settings(window: MainWindow, path: Path) -> QWidget:
    window.open_saga(path)
    click_rail(_codex(window.page()), "Saga Settings")
    QApplication.processEvents()
    return _chapter(window)


def _card(within: QWidget, prefix: str) -> ClickableCard:
    [found] = [
        each
        for each in within.findChildren(ClickableCard)
        if each.accessibleName().startswith(prefix)
    ]
    return found


def _plain(within: QWidget) -> list[str]:
    return [html.unescape(re.sub(r"<[^>]*>", "", each)) for each in words(within)]


def _inspector_text(window: MainWindow) -> str:
    return "\n".join(_plain(_codex(window.page()).inspector))


def _click_switch(switch: StateSwitch) -> None:
    key = Qt.Key.Key_Left if switch.state == "On" else Qt.Key.Key_Right
    QTest.keyClick(switch, key)
    QApplication.processEvents()


def _asked(go: str, *said: str) -> Callable[[QDialog], None]:
    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        whole = "\n".join(_plain(box))
        assert all(each in whole for each in said), whole
        press(box, go)

    return drive


@pytest.mark.shows("tab/saga/Saga Settings | Edit Saga")
def test_edit_saga_updates_details_header_and_handles_validation_and_cancel(
    window: MainWindow, sagas: Path
) -> None:
    path = saga(sagas, LED, RECORDS)
    shown = _open_settings(window, path)
    listed = words(shown)
    assert {"Saga Details", "Durenmar", "Alex", "A young covenant."} <= set(listed)

    def reject_blank_then_cancel(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert list(rows(box)) == ["Name", "Storyguide", "Description"]
        typed(box, "Name", "   ")
        press(box, "Save")
        assert box.isVisible() and "Name: give the saga one." in box.says.text()
        press(box, "Cancel")

    answers(window, reject_blank_then_cancel)
    press_on(shown, "Edit Saga")
    with SagaReader.open(path) as reader:
        assert reader.info().name == "Durenmar"

    def save_new_details(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Name", "Matrix")
        typed(box, "Storyguide", "Rowan")
        desc = rows(box)["Description"]
        assert isinstance(desc, QPlainTextEdit)
        desc.setPlainText("A covenant in the Black Forest.")
        press(box, "Save")

    answers(window, save_new_details)
    press_on(_chapter(window), "Edit Saga")
    QApplication.processEvents()

    assert window.crumb_names() == ["Sagas", "Matrix"]
    assert "Storyguide Rowan  ·  Spring 1220" in words(window.page())
    assert {
        "Matrix",
        "Rowan",
        "A covenant in the Black Forest.",
    } <= set(words(_chapter(window)))
    with SagaReader.open(path) as reader:
        info = reader.info()
        assert (info.name, info.storyguide, info.description) == (
            "Matrix",
            "Rowan",
            "A covenant in the Black Forest.",
        )


@pytest.mark.shows("tab/saga/Saga Settings | Medallion Style")
@pytest.mark.shows(
    "tab/saga/Saga Settings | Inspector: season settings, Story Flaw years and medallion style"
)
def test_medallion_style_inspects_all_sets_and_updates_headpiece_and_season_panel(
    window: MainWindow, sagas: Path
) -> None:
    path = saga(sagas, LED, RECORDS)
    shown = _open_settings(window, path)
    medallion_card = _card(shown, "Medallion Style")
    QTest.mouseClick(medallion_card, Qt.MouseButton.LeftButton)

    inspector = _codex(window.page()).inspector
    text_shown = _inspector_text(window)
    assert "Medallion Style" in text_shown
    assert "How every medallion is drawn" in text_shown
    assert "Stained glass (in use)" in text_shown
    for key in MEDALLION_SETS:
        assert MEDALLION_STYLES[key].name in text_shown
    samples = inspector.findChildren(Medallion)
    assert [m.drawn_as for m in samples] == list(MEDALLION_SETS)

    def pick_style(choice: str) -> Callable[[QDialog], None]:
        def drive(box: QDialog) -> None:
            assert isinstance(box, FormWindow)
            pick(box, "Medallion Style", choice)
            press(box, "Save")

        return drive

    # Change style from the card's dropdown pill.
    answers(window, pick_style("wax_seal"))
    [dropdown] = medallion_card.findChildren(SettingValue)
    QTest.mouseClick(dropdown, Qt.MouseButton.LeftButton)
    QApplication.processEvents()

    assert window.headpiece.medallions == "wax_seal"
    panel = window.page().findChild(SeasonPanel)
    assert panel is not None and panel.medallion.drawn_as == "wax_seal"
    assert "A wax seal (in use)" in _inspector_text(window)
    with SagaReader.open(path) as reader:
        assert reader.info().medallions == "wax_seal"

    # Change style again from the Inspector's own dropdown pill.
    answers(window, pick_style("enamel"))
    [inspector_drop] = _codex(window.page()).inspector.findChildren(SettingValue)
    QTest.mouseClick(inspector_drop, Qt.MouseButton.LeftButton)
    QApplication.processEvents()

    assert window.headpiece.medallions == "enamel"
    assert f"{MEDALLION_STYLES['enamel'].name} (in use)" in _inspector_text(window)
    with SagaReader.open(path) as reader:
        assert reader.info().medallions == "enamel"


@pytest.mark.shows(
    "tab/saga/Saga Settings | Optional Rules from the Definitive Edition"
)
@pytest.mark.shows("tab/saga/Saga Settings | Inspector: rule switch text")
@pytest.mark.shows(
    "tab/saga/Saga Settings | Inspector: five Definitive Edition rule switches"
)
def test_optional_rules_toggle_immediately_on_cards_and_in_inspector_with_sources(
    window: MainWindow, sagas: Path
) -> None:
    broken = Character(
        id="ch-broken", name="Unfinished", type="magus", play_state="In Creation"
    )
    path = saga(sagas, LED, (*RECORDS, broken))
    shown = _open_settings(window, path)
    listed = set(words(shown))
    assert {
        "Optional Rules",
        "3 on.",
        "Dice and Combat",
        "Magi and Characters",
        "Realms and Auras",
    } <= listed

    # Clicking a cited rule shows its description, switch and book page in the Inspector.
    QTest.mouseClick(_card(shown, "Stress dice"), Qt.MouseButton.LeftButton)
    stress_text = _inspector_text(window)
    assert "Stress dice" in stress_text
    assert "Optional rule" in stress_text
    assert "p. 524" in stress_text
    [insp_switch] = _codex(window.page()).inspector.findChildren(StateSwitch)
    assert insp_switch.state == "On"

    # Clicking Enforce creation rules strictly shows its text with no book citation.
    strict_card = _card(shown, "Enforce creation rules strictly")
    QTest.mouseClick(strict_card, Qt.MouseButton.LeftButton)
    strict_text = _inspector_text(window)
    assert "Enforce creation rules strictly" in strict_text
    assert "Source:" not in strict_text

    # Flipping the card's switch applies immediately without any confirmation dialog.
    window.ask = lambda box: pytest.fail(f"unexpected dialog: {box.windowTitle()}")
    [card_switch] = strict_card.findChildren(StateSwitch)
    _click_switch(card_switch)

    assert "4 on." in words(_chapter(window))
    [insp_strict] = _codex(window.page()).inspector.findChildren(StateSwitch)
    assert insp_strict.state == "On"
    assert window.saga is not None
    broken_read = RecordsRead({broken.id: 1})
    assert isinstance(
        window.saga.writer.submit(
            FinishCreation(actor=Desk(), read=broken_read, character_id=broken.id)
        ).result(10),
        Refused,
    )

    # Flipping from the Inspector's own switch turns it back off, letting FinishCreation pass.
    _click_switch(insp_strict)
    assert "3 on." in words(_chapter(window))
    assert isinstance(
        window.saga.writer.submit(
            FinishCreation(actor=Desk(), read=broken_read, character_id=broken.id)
        ).result(10),
        Applied,
    )

    # Flipping Lump-sum years after apprenticeship persists on the saga.
    lump_card = _card(_chapter(window), "Lump-sum years after apprenticeship")
    [lump_switch] = lump_card.findChildren(StateSwitch)
    _click_switch(lump_switch)
    with SagaReader.open(path) as reader:
        assert is_on(reader.info(), "lump_sum_years")


def _assert_preset_applied(path: Path) -> None:
    with SagaReader.open(path) as reader:
        info = reader.info()
        assert info.medallions == "book_of_hours"
        assert not is_on(info, "stress_dice")
        assert is_on(info, "strict_creation")


@pytest.mark.shows("tab/saga/Saga Settings | Saved settings: Save, Load, Clear")
@pytest.mark.shows("tab/saga/Saga Settings | Inspector: saved new-saga settings")
def test_saved_saga_settings_save_inspect_load_new_saga_and_clear(
    window: MainWindow, sagas: Path
) -> None:
    first = saga(
        sagas, replace(LED, name="Source Saga", medallions="book_of_hours"), RECORDS
    )
    second = saga(sagas, replace(LED, name="Target Saga"), RECORDS)
    shown = _open_settings(window, first)

    # Nothing saved yet: Load and Clear are disabled.
    saved_card = _card(shown, "Saved Saga Settings")
    assert not button_of(saved_card, "Load Saved Settings").isEnabled()
    assert not button_of(saved_card, "Clear Saved Settings").isEnabled()
    assert "Nothing saved yet." in " ".join(words(saved_card))

    # Turn Stress dice off and Enforce creation rules strictly on, then save.
    window.ask = lambda box: pytest.fail(f"unexpected dialog: {box.windowTitle()}")
    for title in ("Stress dice", "Enforce creation rules strictly"):
        _click_switch(_card(_chapter(window), title).findChildren(StateSwitch)[0])
    press_on(_chapter(window), "Save Current Settings")
    QApplication.processEvents()

    saved_card = _card(_chapter(window), "Saved Saga Settings")
    assert button_of(saved_card, "Load Saved Settings").isEnabled()
    assert button_of(saved_card, "Clear Saved Settings").isEnabled()
    assert {"Optional rules: 3 on", "See Inspector for details"} <= set(
        words(saved_card)
    )

    # Clicking Saved Saga Settings shows all saved choices in the Inspector.
    QTest.mouseClick(saved_card, Qt.MouseButton.LeftButton)
    insp = _inspector_text(window)
    for expected in (
        "on this computer",
        "General settings",
        f"• Medallion Style: {MEDALLION_STYLES['book_of_hours'].name}",
        "• Stress dice: off",
        "• Enforce creation rules strictly: on",
    ):
        assert expected in insp

    # Saving again asks to replace; cancelling keeps the existing preset.
    answers(window, _asked("Cancel", "Replace the settings saved on"))
    press_on(_chapter(window), "Save Current Settings")
    assert saved_saga_settings() is not None

    # Loading into a second saga asks first, then applies style and rules atomically.
    _open_settings(window, second)
    answers(window, _asked("Load", "Replace this saga's settings with those saved on"))
    press_on(_chapter(window), "Load Saved Settings")
    QApplication.processEvents()
    assert window.headpiece.medallions == "book_of_hours"
    _assert_preset_applied(second)

    # A New Saga started from the Sagas shelf picks up the saved settings.
    window.back()

    def make_fresh(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Name", "Fresh From Preset")
        press(box, "Start")

    answers(window, make_fresh)
    window.new_saga()
    assert window.headpiece.medallions == "book_of_hours"
    assert window.saga is not None
    _assert_preset_applied(window.saga.reader.path)

    # Clear Saved Settings asks first, forgets the preset, and resets the card.
    click_rail(_codex(window.page()), "Saga Settings")
    QApplication.processEvents()
    answers(window, _asked("Forget", "Forget the settings saved on"))
    press_on(_chapter(window), "Clear Saved Settings")
    QApplication.processEvents()
    assert saved_saga_settings() is None
    cleared_card = _card(_chapter(window), "Saved Saga Settings")
    assert not button_of(cleared_card, "Load Saved Settings").isEnabled()
    assert not button_of(cleared_card, "Clear Saved Settings").isEnabled()


def test_player_hides_saga_settings_and_remote_storyguide_hides_local_saved_settings(
    window: MainWindow, sagas: Path
) -> None:
    save_saga_settings(replace(LED, medallions="wax_seal"), date(2026, 12, 28))
    path = saga(sagas, LED, RECORDS)
    catalog = load_definitive_edition()
    with SagaReader.open(path) as reader:
        player_page = SagaPage(
            saga_view(reader, Viewer("ana", "player"), catalog),
            window.palette_,
            lambda _id: None,
            lambda _act: None,
            lambda _name: None,
            lambda: None,
        )
        remote_sg_page = SagaPage(
            saga_view(reader, Viewer("sg2", "storyguide"), catalog),
            window.palette_,
            lambda _id: None,
            lambda _act: None,
            lambda _name: None,
            lambda: None,
        )
    assert "Saga Settings" not in _codex(player_page).chapters()
    assert "Compendium" in _codex(player_page).chapters()

    remote_codex = _codex(remote_sg_page)
    assert remote_codex.open_chapter("Saga Settings")
    shown = remote_codex.pages.currentWidget()
    assert shown is not None
    assert "Medallion Style" in words(shown)
    assert "Saved Saga Settings" not in words(shown)


def test_stale_local_saved_settings_dialog_refuses_to_overwrite_newer_preset(
    window: MainWindow, sagas: Path
) -> None:
    save_saga_settings(replace(LED, medallions="wax_seal"), date(2026, 12, 1))
    path = saga(sagas, LED, RECORDS)
    _open_settings(window, path)

    def clear_after_newer_save(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "1 December 2026" in "\n".join(_plain(box))
        # Another window saves a newer preset before this dialog is confirmed.
        save_saga_settings(replace(LED, medallions="enamel"), date(2026, 12, 28))
        press(box, "Forget")
        assert box.isVisible()
        assert box.error.text()
        assert "28 December 2026" in "\n".join(_plain(box))
        press(box, "Cancel")

    answers(window, clear_after_newer_save)
    press_on(_chapter(window), "Clear Saved Settings")
    kept = saved_saga_settings()
    assert kept is not None and kept.medallions == "enamel"
    assert kept.saved_on == "2026-12-28"
    # Verify the remaining button is still enabled.
    btn = button_of(
        _card(_chapter(window), "Saved Saga Settings"), "Clear Saved Settings"
    )
    assert isinstance(btn, QPushButton) and btn.isEnabled()
