"""The Settings window the title bar's gear opens (gui/settings_window.py):
the themes by group, applied when chosen, and the sounds and Reduce
Motion."""

from __future__ import annotations

import re

import pytest

pytest.importorskip("PySide6")

import shiboken6
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox

from ars_magica_manager import help_text as ht
from ars_magica_manager import settings
from ars_magica_manager.gui import motion, pictures, sounds
from ars_magica_manager.gui.settings_window import SettingsWindow
from ars_magica_manager.gui.style.liveries import GROUPS, THEMES
from ars_magica_manager.gui.themes import SCRIPTORUM, SCRIPTORUM_DARK
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.style.palettes import TREMERE, TREMERE_LIGHT


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


@pytest.mark.usefixtures("app")
def test_the_gear_opens_the_settings_window_not_a_menu() -> None:
    window = MainWindow(saga_ids=[])
    assert window.settings.menu() is None
    window.settings.click()
    shown = window._settings
    assert isinstance(shown, SettingsWindow) and shown.isVisible()
    assert not shown.isModal()
    # A second click brings the same window forward.
    window.settings.click()
    assert window._settings is shown
    shown.close()
    window.close()


def _ignore(_name: str, _dark: bool) -> None:
    """A Settings window's choice, for a test that doesn't follow it."""


@pytest.mark.usefixtures("app")
def test_the_themes_are_offered_under_their_groups_scriptorum_first() -> None:
    window = SettingsWindow(SCRIPTORUM, THEMES[0], _ignore)
    assert isinstance(window.themes, QComboBox)
    model = window.themes.model()
    names = window.names()
    headings = [
        model.index(i, 0).data() for i, name in enumerate(names) if name is None
    ]
    assert headings[0] == GROUPS[0] == "Scriptorum"
    assert headings == [g for g in GROUPS if any(t.group == g for t in THEMES)]
    themed = [name for name in names if name]
    # One Scriptorum row, light or dark by the switch beside the box.
    assert len(themed) == 14 and themed[0] == SCRIPTORUM.name
    assert SCRIPTORUM_DARK.name not in themed
    assert sorted(themed) == sorted(theme.name for theme in THEMES)
    # Every theme's row has its sample and its few words; a heading can't
    # be chosen.
    for i, name in enumerate(names):
        index = model.index(i, 0)
        flags = index.flags()
        assert bool(name) == bool(flags & Qt.ItemFlag.ItemIsSelectable)
        if name:
            assert isinstance(index.data(Qt.ItemDataRole.DecorationRole), QPixmap)
            assert index.data(Qt.ItemDataRole.ToolTipRole)
    assert window.chosen() == SCRIPTORUM.name
    # No long list: the window is no taller than its few settings need
    # (a list of every theme would be twice this). It is 642 high.
    assert window.height() < 660
    window.close()


def _steps(guide: str) -> dict[int, str]:
    """A how-to's numbered steps, by their number."""
    step = r"^(\d+)\. (.*?)(?=^\d+\. |^\*\*See also|\Z)"
    found = re.findall(step, guide, re.MULTILINE | re.DOTALL)
    return {int(number): " ".join(text.split()) for number, text in found}


@pytest.mark.usefixtures("app")
def test_the_theme_guide_walks_the_settings_window_as_it_is() -> None:
    """How to choose a theme opens the drop-down on its headings as the
    window draws them, in order, and has a step for its Light | Dark
    switch."""
    window = SettingsWindow(SCRIPTORUM, THEMES[0], _ignore)
    model = window.themes.model()
    headings = [
        model.index(i, 0).data()
        for i, name in enumerate(window.names())
        if name is None
    ]
    switch = (
        window.brightness.light_button.text(),
        window.brightness.dark_button.text(),
    )
    window.close()
    steps = _steps(ht.load().topics["guide-themes"].text)
    opening = next(text for text in steps.values() if "Theme drop-down" in text)
    at = [opening.find(heading) for heading in headings]
    assert -1 not in at, dict(zip(headings, at, strict=True))
    assert at == sorted(at), "the headings out of the window's order"
    assert any(
        all(f"**{label}**" in text for label in switch) for text in steps.values()
    )


@pytest.mark.usefixtures("app")
def test_the_arrow_keys_step_through_the_themes_past_the_headings() -> None:
    """With the selector closed, Down applies the next theme and skips a
    group's heading; Up comes back."""
    chosen: list[tuple[str, bool]] = []
    window = SettingsWindow(
        SCRIPTORUM_DARK, THEMES[0], lambda *picked: chosen.append(picked), dark=True
    )
    window.show()
    window.themes.setFocus()
    QTest.keyClick(window.themes, Qt.Key.Key_Down)
    # The next theme after Scriptorum is the first True Lineage, past its
    # group's heading, in the brightness the switch shows.
    first_house = next(t for t in THEMES if t.group == GROUPS[1])
    assert chosen == [(first_house.name, True)]
    assert window.chosen() == first_house.name
    QTest.keyClick(window.themes, Qt.Key.Key_Up)
    assert chosen[-1] == (SCRIPTORUM.name, True)
    window.close()


@pytest.mark.usefixtures("app")
def test_the_light_or_dark_switch_is_one_tab_stop_the_arrows_flip() -> None:
    """Right of the theme box, Light | Dark: two pills in an exclusive
    group, reached by one Tab, Left and Right moving between them, each
    change passed on with the theme chosen."""
    chosen: list[tuple[str, bool]] = []
    window = SettingsWindow(SCRIPTORUM, THEMES[0], lambda *p: chosen.append(p))
    window.show()
    switch = window.brightness
    assert switch.accessibleName() == "Light or dark"
    # The container never takes the keyboard, so each pill names the
    # switch itself: read as "Light or dark: Light, checked".
    assert switch.light_button.accessibleName() == "Light or dark: Light"
    assert switch.dark_button.accessibleName() == "Light or dark: Dark"
    assert switch.light_button.isChecked() and not switch.dark_button.isChecked()
    assert switch.group.exclusive()
    # Right of the theme box, on its row.
    box = window.themes.geometry()
    place = switch.geometry()
    assert place.left() >= box.right() and place.top() < box.bottom()
    # One Tab stop: from the box, Tab lands on the chosen pill, and Tab
    # again leaves the switch. (The window's own focus, as another test's
    # window may be the active one.)
    window.themes.setFocus()
    QTest.keyClick(window.themes, Qt.Key.Key_Tab)
    assert window.focusWidget() is switch.light_button
    QTest.keyClick(switch.light_button, Qt.Key.Key_Right)
    assert chosen == [(SCRIPTORUM.name, True)]
    assert switch.dark_button.isChecked() and window.focusWidget() is switch.dark_button
    QTest.keyClick(switch.dark_button, Qt.Key.Key_Right)  # already Dark: nothing
    assert len(chosen) == 1
    QTest.keyClick(switch.dark_button, Qt.Key.Key_Tab)
    assert window.focusWidget() not in (switch.light_button, switch.dark_button)
    switch.dark_button.setFocus()
    QTest.keyClick(switch.dark_button, Qt.Key.Key_Left)
    assert chosen[-1] == (SCRIPTORUM.name, False)
    window.close()


def _scriptorum_sample_paper(window: SettingsWindow) -> str:
    """The paper colour of Scriptorum's sample in `window`'s list."""
    at = window.names().index(SCRIPTORUM.name)
    picture = window.themes.model().index(at, 0).data(Qt.ItemDataRole.DecorationRole)
    assert isinstance(picture, QPixmap)
    return picture.toImage().pixelColor(30, 60).name()


@pytest.mark.usefixtures("app")
def test_the_samples_are_drawn_in_the_brightness_shown() -> None:
    light = SettingsWindow(SCRIPTORUM, THEMES[0], _ignore)
    dark = SettingsWindow(SCRIPTORUM_DARK, THEMES[0], _ignore, dark=True)
    assert _scriptorum_sample_paper(light) == SCRIPTORUM["background"].lower()
    assert _scriptorum_sample_paper(dark) == SCRIPTORUM_DARK["background"].lower()
    assert dark.brightness.dark_button.isChecked()
    light.close()
    dark.close()


@pytest.mark.usefixtures("app")
def test_one_delegate_draws_a_themes_row_with_its_name_and_words() -> None:
    """The closed box draws the chosen theme's row as the list does: its
    sample and its name (Grab of the box, so nothing else is painted)."""
    window = SettingsWindow(SCRIPTORUM, THEMES[0], _ignore)
    window.show()
    assert window.themes.itemDelegate() is window.themes.row
    picture = window.themes.grab().toImage()
    inked = sum(
        1
        for x in range(0, picture.width(), 2)
        for y in range(0, picture.height(), 2)
        if picture.pixelColor(x, y).name() == SCRIPTORUM["background"].lower()
    )
    # The sample's paper shows inside the box.
    assert inked > 50
    window.close()


@pytest.mark.usefixtures("app")
def test_choosing_a_theme_applies_it_at_once_and_remembers_it() -> None:
    window = MainWindow(saga_ids=[])
    window.open_settings()
    first = window._settings
    assert first is not None
    first.pick(TREMERE.name)
    # The switch stays light, so Tremere comes in its light half.
    assert window.palette_ is TREMERE_LIGHT
    assert settings.load_settings()["desktop_theme"] == TREMERE.name
    # Still open, drawn again in the new theme with it chosen.
    shown = window._settings
    assert shown is not None and shown is not first and shown.isVisible()
    assert shown.p is TREMERE_LIGHT and shown.chosen() == TREMERE.name
    assert MainWindow(saga_ids=[]).palette_ is TREMERE_LIGHT
    shown.close()
    window.close()


@pytest.mark.usefixtures("app")
def test_clicking_light_and_dark_redraws_the_app_and_remembers_it() -> None:
    window = MainWindow(saga_ids=[])
    window.open_settings()
    first = window._settings
    assert first is not None and len([n for n in first.names() if n]) == 14
    first.brightness.dark_button.click()
    assert window.palette_ is SCRIPTORUM_DARK
    saved = settings.load_settings()
    assert saved["desktop_theme"] == SCRIPTORUM.name and saved["desktop_dark"] is True
    # Still open, drawn again dark, the keyboard on the switch.
    shown = window._settings
    assert shown is not None and shown is not first and shown.isVisible()
    assert shown.p is SCRIPTORUM_DARK and shown.brightness.dark_button.isChecked()
    assert shown.focusWidget() is shown.brightness.dark_button
    assert shown.chosen() == SCRIPTORUM.name
    assert _scriptorum_sample_paper(shown) == SCRIPTORUM_DARK["background"].lower()
    assert MainWindow(saga_ids=[]).palette_ is SCRIPTORUM_DARK
    shown.brightness.light_button.click()
    assert window.palette_ is SCRIPTORUM
    assert settings.load_settings()["desktop_dark"] is False
    again = window._settings
    assert again is not None and again.brightness.light_button.isChecked()
    again.close()
    window.close()


@pytest.mark.usefixtures("app")
def test_a_settings_window_drawn_again_lets_the_old_one_go() -> None:
    """Each flip or theme change draws the window again; the one it
    replaces is deleted, not kept hidden, so none pile up."""
    window = MainWindow(saga_ids=[])
    window.open_settings()
    first = window._settings
    assert first is not None
    first.brightness.dark_button.click()
    second = window._settings
    assert second is not None and second is not first
    second.pick(TREMERE.name)
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not shiboken6.isValid(first) and not shiboken6.isValid(second)
    shown = window._settings
    assert shown is not None and shiboken6.isValid(shown) and shown.isVisible()
    shown.close()
    window.close()


@pytest.mark.usefixtures("app")
def test_the_switch_leaves_a_modified_or_held_arrow_alone() -> None:
    chosen: list[tuple[str, bool]] = []
    window = SettingsWindow(SCRIPTORUM, THEMES[0], lambda *p: chosen.append(p))
    window.show()
    switch = window.brightness
    light = switch.light_button
    light.setFocus()
    QTest.keyClick(light, Qt.Key.Key_Right, Qt.KeyboardModifier.AltModifier)
    QTest.keyClick(light, Qt.Key.Key_Right, Qt.KeyboardModifier.ControlModifier)
    held = QKeyEvent(
        QEvent.Type.KeyPress,
        Qt.Key.Key_Right,
        Qt.KeyboardModifier.NoModifier,
        "",
        autorep=True,
    )
    QApplication.sendEvent(light, held)
    # Up and Down are not the switch's either (the button's own arrow
    # handling would move to the other pill and choose it).
    QTest.keyClick(light, Qt.Key.Key_Down)
    QTest.keyClick(light, Qt.Key.Key_Up)
    assert chosen == [] and light.isChecked() and not switch.dark_button.isChecked()
    assert not switch.chosen_dark()
    window.close()


@pytest.mark.usefixtures("app")
def test_an_unknown_theme_name_changes_nothing() -> None:
    window = MainWindow(saga_ids=[])
    window.choose_theme("No Such Theme", True)
    window.choose_theme(SCRIPTORUM.name + " Drafting", True)
    window.choose_theme(SCRIPTORUM_DARK.name, True)
    assert window.palette_ is SCRIPTORUM
    window.close()


@pytest.mark.usefixtures("app")
def test_the_settings_window_turns_the_sounds_on_and_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sounds, "play", lambda _name: None)
    monkeypatch.setattr(motion, "windows_animates", lambda: True)
    window = SettingsWindow(SCRIPTORUM, THEMES[0], _ignore)
    was = sounds.enabled()
    assert window.sounds.isChecked() == was
    window.sounds.click()
    assert sounds.enabled() != was
    window.sounds.click()
    assert sounds.enabled() == was
    window.close()
