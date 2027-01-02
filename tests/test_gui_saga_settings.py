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
from conftest import INFO, assert_refused_unchanged
from gui_kit import (
    RECORDS,
    answers,
    app_fixture,  # noqa: F401
    button_of,
    buttons_of,
    click_rail,
    listed_in,
    pick,
    picks_in_a_list,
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
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QWidget,
)

from armarius import paths
from armarius.catalog import load_definitive_edition
from armarius.commands import Applied, Desk, FinishCreation, RecordsRead
from armarius.gui import saved_settings as gui_saga_settings
from armarius.gui.cards import ClickableCard
from armarius.gui.form_window import FormWindow
from armarius.gui.medallions import Medallion
from armarius.gui.notice import Notice
from armarius.gui.saga_page import SagaPage
from armarius.gui.season_panel import SeasonPanel
from armarius.gui.style.pills import SettingValue
from armarius.gui.widgets import Codex
from armarius.gui.widgets.switches import StateSwitch
from armarius.gui.window import MainWindow
from armarius.port import saga_view
from armarius.port.saga_defaults import DEFAULT_PLANS_SAID
from armarius.records import MEDALLION_SETS, MEDALLION_STYLES, AuraChange, Character
from armarius.rules import OPTIONS, is_on
from armarius.seats import Viewer
from armarius.settings import (
    clear_saga_settings,
    save_saga_settings,
    saved_saga_settings,
)
from armarius.store import SagaReader, StoreError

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
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
    QApplication.processEvents()


def _asked(go: str, *said: str) -> Callable[[QDialog], None]:
    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        whole = "\n".join(_plain(box))
        assert all(each in whole for each in said), whole
        press(box, go)

    return drive


def _noticed(*said: str) -> Callable[[QDialog], None]:
    def drive(box: QDialog) -> None:
        assert isinstance(box, Notice)
        whole = "\n".join(_plain(box))
        assert all(each in whole for each in said), whole
        box.accept()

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
@pytest.mark.shows("tab/saga/Saga Settings | Inspector: medallion style")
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
    assert {
        "Optional Rules",
        "3 on.",
        "Dice and Combat",
        "Magi and Characters",
        "Realms and Auras",
    } <= set(words(shown))

    # Every rule switch applies immediately by mouse click without opening a dialog.
    window.ask = lambda box: pytest.fail(f"unexpected dialog: {box.windowTitle()}")

    # Click every rule card, verify Inspector text and citation, flip on card then back in Inspector.
    for key, option in OPTIONS.items():
        card = _card(_chapter(window), option.name)
        QTest.mouseClick(card, Qt.MouseButton.LeftButton)
        insp = _inspector_text(window)
        assert option.name in insp and "Optional rule" in insp
        if option.citation is not None:
            assert f"p. {option.citation.page}" in insp
        else:
            assert "Source:" not in insp

        before_on = option.on_by_default
        _click_switch(card.findChildren(StateSwitch)[0])
        with SagaReader.open(path) as reader:
            assert is_on(reader.info(), key) is (not before_on)
        [insp_switch] = _codex(window.page()).inspector.findChildren(StateSwitch)
        assert insp_switch.state == ("Off" if before_on else "On")

        if key == "strict_creation":
            assert window.saga is not None
            broken_read = RecordsRead({broken.id: 1})
            assert_refused_unchanged(
                window.saga.writer,
                path,
                FinishCreation(actor=Desk(), read=broken_read, character_id=broken.id),
                reason="invalid",
            )

        _click_switch(insp_switch)
        with SagaReader.open(path) as reader:
            assert is_on(reader.info(), key) is before_on

    # With strict_creation back off, FinishCreation succeeds.
    assert window.saga is not None
    assert isinstance(
        window.saga.writer.submit(
            FinishCreation(
                actor=Desk(), read=RecordsRead({broken.id: 1}), character_id=broken.id
            )
        ).result(10),
        Applied,
    )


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

    saved_card = _card(shown, "Saved Saga Settings")
    assert not button_of(saved_card, "Load Saved Settings").isEnabled()
    assert not button_of(saved_card, "Clear Saved Settings").isEnabled()
    assert "Nothing saved yet." in " ".join(words(saved_card))

    window.ask = lambda box: pytest.fail(f"unexpected dialog: {box.windowTitle()}")
    for title in ("Stress dice", "Enforce creation rules strictly"):
        _click_switch(_card(_chapter(window), title).findChildren(StateSwitch)[0])
    press_on(_chapter(window), "Save Current Settings")
    QApplication.processEvents()

    before_cancel = saved_saga_settings()
    assert before_cancel is not None
    saved_card = _card(_chapter(window), "Saved Saga Settings")
    assert button_of(saved_card, "Load Saved Settings").isEnabled()
    assert button_of(saved_card, "Clear Saved Settings").isEnabled()
    assert {"Optional rules: 3 on", "See Inspector for details"} <= set(
        words(saved_card)
    )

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

    # Cancelling replace keeps the exact preset that was on disk.
    answers(window, _asked("Cancel", "Replace the settings saved on"))
    press_on(_chapter(window), "Save Current Settings")
    assert saved_saga_settings() == before_cancel

    _open_settings(window, second)
    answers(window, _asked("Load", "Replace this saga's settings with those saved on"))
    press_on(_chapter(window), "Load Saved Settings")
    QApplication.processEvents()
    assert window.headpiece.medallions == "book_of_hours"
    _assert_preset_applied(second)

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
    assert save_saga_settings(
        replace(LED, medallions="wax_seal"), date(2026, 12, 28), expected=None
    )
    preset = saved_saga_settings()
    path = saga(sagas, LED, RECORDS)
    catalog = load_definitive_edition()
    with SagaReader.open(path) as reader:
        player_page = SagaPage(
            saga_view(reader, Viewer("ana", "player"), catalog, saved_settings=preset),
            window.palette_,
            lambda _id: None,
            lambda _act: None,
            lambda _name: None,
            lambda: None,
        )
        remote_sg_page = SagaPage(
            saga_view(
                reader, Viewer("sg2", "storyguide"), catalog, saved_settings=preset
            ),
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
    assert "Edit Saga" not in buttons_of(shown)
    settings = remote_sg_page.view.settings
    assert settings is not None and settings.medallion.act is None


def _assert_unwritable_and_unreadable_paths(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept = saved_saga_settings()
    assert kept is not None and kept.medallions == "book_of_hours"

    def fail_write(*_args: object, **_kwargs: object) -> bool:
        raise PermissionError("settings file locked")

    def confirm_and_see_error(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        press(box, "Replace")
        assert box.isVisible() and "locked" in box.error.text().lower()
        press(box, "Cancel")

    monkeypatch.setattr(gui_saga_settings, "save_saga_settings", fail_write)
    answers(window, confirm_and_see_error)
    press_on(_chapter(window), "Save Current Settings")
    assert clear_saga_settings(expected=kept)
    window.redraw_in_place()
    answers(window, _noticed("locked"))
    press_on(_chapter(window), "Save Current Settings")

    assert window.saga is not None
    monkeypatch.setattr(
        window.saga.reader,
        "info",
        lambda: (_ for _ in ()).throw(StoreError("disk gone")),
    )
    seen_notices: list[str] = []

    def capture_notice(box: QDialog) -> int:
        assert isinstance(box, Notice)
        seen_notices.append(box.windowTitle())
        box.accept()
        return int(QDialog.DialogCode.Accepted)

    window.ask = capture_notice
    press_on(_chapter(window), "Save Current Settings")
    assert seen_notices == ["This Saga Can't Be Opened"] and window.saga is None


def test_stale_and_unwritable_local_saved_settings_paths_refuse_safely(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert save_saga_settings(
        replace(LED, medallions="wax_seal"), date(2026, 12, 1), expected=None
    )
    initial = saved_saga_settings()
    assert initial is not None
    path = saga(sagas, LED, RECORDS)
    _open_settings(window, path)

    # Clear confirmation sees a newer preset saved while the dialog was open.
    def clear_after_newer_save(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "1 December 2026" in "\n".join(_plain(box))
        assert save_saga_settings(
            replace(LED, medallions="enamel"), date(2026, 12, 28), expected=initial
        )
        press(box, "Forget")
        assert box.isVisible() and box.error.text()
        assert "28 December 2026" in "\n".join(_plain(box))
        press(box, "Cancel")

    answers(window, clear_after_newer_save)
    press_on(_chapter(window), "Clear Saved Settings")
    newer = saved_saga_settings()
    assert newer is not None and newer.medallions == "enamel"

    # Load and Clear when the card is stale (another window cleared the preset) redraw and tell.
    window.redraw_in_place()
    assert clear_saga_settings(expected=newer)
    answers(window, _noticed("changed since it was opened"))
    press_on(_chapter(window), "Load Saved Settings")
    QApplication.processEvents()
    stale_clear_btn = button_of(
        _card(_chapter(window), "Saved Saga Settings"), "Clear Saved Settings"
    )
    assert isinstance(stale_clear_btn, QPushButton) and not stale_clear_btn.isEnabled()

    # Stale first Save (another window saved after make() saw None) opens Replace prompt.
    raced = {"done": False}
    real_save = gui_saga_settings.save_saga_settings

    def race_first_save(
        info: object,
        today: date,
        *,
        expected: object = None,
    ) -> bool:
        if not raced["done"]:
            raced["done"] = True
            real_save(
                replace(LED, medallions="book_of_hours"),
                date(2026, 12, 15),
                expected=None,
            )
            return False
        assert isinstance(info, type(LED))
        return real_save(info, today, expected=None)

    monkeypatch.setattr(gui_saga_settings, "save_saga_settings", race_first_save)
    answers(window, _asked("Cancel", "15 December 2026"))
    press_on(_chapter(window), "Save Current Settings")
    _assert_unwritable_and_unreadable_paths(window, monkeypatch)


def _cell(box: QDialog, name: str) -> QLineEdit:
    [found] = [x for x in box.findChildren(QLineEdit) if x.accessibleName() == name]
    return found


def _enter(box: QDialog, name: str, number: str) -> None:
    cell = _cell(box, name)
    cell.selectAll()
    QTest.keyClicks(cell, number)


def _aura_changes(path: Path) -> dict[tuple[str, str], int]:
    with SagaReader.open(path) as reader:
        return {(c.realm, c.day_kind): c.amount for c in reader.info().aura_changes}


@pytest.mark.shows("tab/saga/Saga Settings | Auras by Day")
@pytest.mark.shows("tab/saga/Saga Settings | Inspector: Auras by Day")
def test_auras_by_day_are_set_in_a_grid_from_the_card_and_the_inspector(
    window: MainWindow, sagas: Path
) -> None:
    path = saga(sagas, LED, RECORDS)
    card = _card(_open_settings(window, path), "Auras by Day")
    assert "No changes set." in words(card)
    QTest.mouseClick(card, Qt.MouseButton.LeftButton)
    insp = _inspector_text(window)
    for said in ("Auras by Day", "Realms and Auras", "No changes set.", "p. 418"):
        assert said in insp
    assert insp.index("below 1 or above 10") < insp.index("No changes set.")

    def fill(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        said = _plain(box)
        assert "How much an aura changes on each kind of day, -9 to +9." in said
        for heading in ("Divine", "Magic", "Sunday", "Easter Saturday"):
            assert said.count(heading) == 1
        divine, magic = _cell(box, "Divine, Night"), _cell(box, "Magic, Night")
        assert divine.x() == magic.x() and divine.y() < magic.y()
        sunday = _cell(box, "Divine, Sunday")
        assert box.focusWidget() is sunday
        QTest.keyClick(sunday, Qt.Key.Key_Tab)
        assert box.focusWidget() is _cell(box, "Divine, Holy day")

        out_of_range = "Divine, Sunday: from -9 to +9."
        _enter(box, "Divine, Sunday", "12")
        press(box, "Save")
        assert out_of_range in _plain(box) and box.outcome is None
        _enter(box, "Divine, Sunday", "1")
        _enter(box, "Divine, Night", "-1")
        _enter(box, "Infernal, Night", "2")
        assert out_of_range not in _plain(box)
        press(box, "Save")

    titles = answers(window, fill)
    press_on(card, "Edit Auras by Day")
    assert titles == ["Auras by Day"]
    saved = {("divine", "sunday"): 1, ("divine", "night"): -1, ("infernal", "night"): 2}
    assert _aura_changes(path) == saved
    card = _card(_chapter(window), "Auras by Day")
    assert "Divine: Sunday\xa0+1, night\xa0-1. Infernal: night\xa0+2." in words(card)
    assert "Divine: Sunday\xa0+1, night\xa0-1." in _inspector_text(window)

    def cancelled(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert _cell(box, "Divine, Night").text() == "-1"
        _enter(box, "Divine, Night", "5")
        press(box, "Cancel")

    answers(window, cancelled)
    press_on(_codex(window.page()).inspector, "Edit Auras by Day")
    assert _aura_changes(path) == saved


def test_auras_by_day_are_kept_while_realm_interaction_is_off_and_in_saved_settings(
    window: MainWindow, sagas: Path
) -> None:
    night = AuraChange(realm="faerie", day_kind="night", amount=2)
    first = saga(
        sagas, replace(LED, name="Source Saga", aura_changes=(night,)), RECORDS
    )
    second = saga(sagas, replace(LED, name="Target Saga"), RECORDS)

    def realm_switch() -> StateSwitch:
        card = _card(_chapter(window), "Realm Interaction")
        return card.findChildren(StateSwitch)[0]

    _open_settings(window, first)
    assert "Auras by Day" in words(_chapter(window))
    _click_switch(realm_switch())
    assert "Auras by Day" not in words(_chapter(window))
    assert _aura_changes(first) == {("faerie", "night"): 2}
    _click_switch(realm_switch())
    assert "Faerie: night\xa0+2." in words(_card(_chapter(window), "Auras by Day"))

    press_on(_chapter(window), "Save Current Settings")
    QTest.mouseClick(
        _card(_chapter(window), "Saved Saga Settings"), Qt.MouseButton.LeftButton
    )
    assert "• Auras by Day: Faerie: night\xa0+2." in _inspector_text(window)
    _open_settings(window, second)
    answers(window, _asked("Load", "Replace this saga's settings"))
    press_on(_chapter(window), "Load Saved Settings")
    assert _aura_changes(second) == {("faerie", "night"): 2}


@pytest.mark.shows("tab/saga/Saga Settings | Idle Magi, Companions and Grogs defaults")
@pytest.mark.shows("tab/saga/Saga Settings | Inspector: season settings")
def test_a_default_plan_is_picked_from_its_card_and_set_back(
    window: MainWindow, sagas: Path
) -> None:
    path = saga(sagas, LED, RECORDS)
    shown = _open_settings(window, path)
    title, by_rule = "Default for Grogs", "As the rules suggest"
    QTest.mouseClick(_card(shown, title), Qt.MouseButton.LeftButton)
    inspected = _inspector_text(window)
    planned = "A season with nothing planned: Exposure."
    for said in (title, DEFAULT_PLANS_SAID, planned, "p. 376"):
        assert said in inspected

    def exposed(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        listed = box.findChild(QListWidget)
        assert listed is not None
        listed.setCurrentItem(listed_in(box)["Exposure"])
        press(box, "Save")

    def in_brawl(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        picks_in_a_list(window, box, "Experience in", "Brawl")
        assert "Passed over for a character who can't use it." in _plain(box)
        press(box, "Save")

    def dropdown() -> SettingValue:
        [drop] = _card(_chapter(window), title).findChildren(SettingValue)
        return drop

    assert dropdown().text() == by_rule

    def set_back(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        picks_in_a_list(window, box, "Activity", by_rule)
        press(box, "Save")

    for drives, said, note in (
        ((exposed, in_brawl), "Exposure: Brawl", "planned: Exposure to Brawl."),
        ((set_back,), by_rule, planned),
    ):
        answers(window, *drives)
        QTest.mouseClick(dropdown(), Qt.MouseButton.LeftButton)
        QApplication.processEvents()
        assert dropdown().text() == said
        assert note in _inspector_text(window)
