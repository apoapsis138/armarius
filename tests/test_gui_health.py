"""A character's Health on their sheet: what it shows, and every control of it
clicked; and their Death once they have died.

Book cited: Ars Magica Fifth Edition: Definitive Edition, pp. 403-408
"""

from __future__ import annotations

import re
from dataclasses import replace
from html import unescape
from pathlib import Path

import pytest
from conftest import INFO, Falls, KeepAsIs, saga_snapshot
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    button_of,
    buttons_of,
    click_row,
    menu_of,
    pick,
    pick_in_menu,
    press,
    press_on,
    rows,
    saga,
    sagas_fixture,  # noqa: F401
    typed,
    wait_until,
    window_fixture,  # noqa: F401
    words,
)
from joined_kit import joined
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QDialog,
    QLabel,
    QWidget,
)
from rules_kit import wound
from seat_kit import (
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    saga_path_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
)

from armarius import settings
from armarius.commands import Applied, SingleWriter
from armarius.gui.characteristic_cards import StateLabels
from armarius.gui.date_field import DateField
from armarius.gui.form_window import FormWindow
from armarius.gui.health_figures import WoundBox
from armarius.gui.pictures import in_greys
from armarius.gui.portrait_frame import Frame
from armarius.gui.quick_toggles import QuickTick, tick_chosen
from armarius.gui.season_panel import SeasonPanel
from armarius.gui.widgets import Codex
from armarius.gui.widgets.switches import StateSwitch
from armarius.gui.window import MainWindow
from armarius.records import Character, Condition, Medic, TakenEntry
from armarius.remote.host import RemoteHost
from armarius.remote.identity import HostIdentity
from armarius.store import SagaReader

GUNNAR = Character(
    id="ch-gunnar",
    name="Gunnar",
    play_state="In Play",
    type="grog",
    known=True,
    stamina=2,
    short_term_fatigue=1,
    long_term_fatigue=1,
    wounds=(wound("Light"), wound("Medium", "w-2")),
    travelling_hard=True,
    virtues_and_flaws=(TakenEntry(id="vf_berserk", copy_id="c0"),),
    conditions=(
        Condition(id="blind", name="Blinded", note="A spell."),
        Condition(id="vow", name="Vow of Silence"),
    ),
)
DEAD = replace(
    GUNNAR,
    wounds=(wound("Heavy"),),
    dead_on=replace(INFO.date, month=4, day=25),
    death_cause="injury",
    death_past_soak=23,
    epitaph="Held the bridge.",
)
LEFT = Qt.MouseButton.LeftButton


def _opened(window: MainWindow, sagas: Path, who: Character = GUNNAR) -> Path:
    path = saga(sagas, records=(who,))
    window.open_saga(path)
    window.open_character(who.id)
    return path


def _saved(path: Path) -> Character:
    with SagaReader.open(path) as reader:
        return reader.get(Character, GUNNAR.id).record


def _shown(window: MainWindow) -> QWidget:
    codex = window.page().findChild(Codex)
    assert codex is not None
    return codex.pages.currentWidget()


def _inspected(window: MainWindow) -> str:
    codex = window.page().findChild(Codex)
    assert codex is not None
    said = "\n".join(words(codex.inspector))
    return unescape(re.sub(r"<[^>]+>", "", said))


def _labels(window: MainWindow) -> list[str]:
    labels = window.page().findChild(StateLabels)
    return [] if labels is None else words(labels)


def _click(window: MainWindow, name: str) -> None:
    """Click the box or chip called `name`."""
    (found,) = [
        each
        for each in _shown(window).findChildren(QAbstractButton)
        if each.accessibleName() == name
    ]
    QTest.mouseClick(found, LEFT)
    QApplication.processEvents()  # the page is drawn again once it is saved


def _follow(window: MainWindow, key: str) -> None:
    """Follow the link that chooses `key`."""
    (link,) = [
        each
        for each in _shown(window).findChildren(QLabel)
        if f'href="{key}"' in each.text()
    ]
    link.linkActivated.emit(key)


def _hurt(box: QDialog) -> None:
    assert isinstance(box, FormWindow)
    typed(box, "Damage Total", "12")
    press(box, "Record")


@pytest.mark.shows("dialog/take-harm")
@pytest.mark.shows("tab/character/Description | Description > Health")
@pytest.mark.shows("tab/character/Description | Description > Health: wound track")
@pytest.mark.shows(
    "tab/character/Description | Description > Health: take_harm (More action)"
)
def test_a_wound_is_recorded_by_its_button_or_its_box(
    window: MainWindow, sagas: Path
) -> None:
    path = _opened(window, sagas)
    boxes = _shown(window).findChildren(WoundBox)
    assert [each.count for each in boxes] == [1, 1, 0, 0, 0]
    said = words(_shown(window))
    for each in ("Health", "1–5 · -1", "21+", "Next Roll", "Medium", "Injury"):
        assert each in said, each

    titles = answers(window, _hurt, lambda box: press(box, "Record"))
    press_on(_shown(window), "Record a Wound", "wounds")
    _click(window, "Record a Heavy Wound")
    assert titles == ["Record a Wound: Gunnar"] * 2
    levels = [each.level for each in _saved(path).wounds]
    assert levels == ["Light", "Medium", "Medium", "Heavy"]

    answers(window, lambda box: box.reject())
    _click(window, "Record a Light Wound")
    assert len(_saved(path).wounds) == 4


def test_a_wound_is_taken_off_from_the_heading_or_its_row(
    window: MainWindow, sagas: Path
) -> None:
    path = _opened(window, sagas)
    assert not button_of(_shown(window), "Delete", "wounds").isEnabled()
    click_row(_shown(window), "Medium")
    assert "Stamina" in _inspected(window)
    assert menu_of(_shown(window), "Light") == [
        "Delete",
        "---",
        "Record a Wound",
        "Overdid It",
    ]
    click_row(_shown(window), "Medium")
    answers(window, lambda box: press(box, "Delete"))
    press_on(_shown(window), "Delete", "wounds")
    assert [each.level for each in _saved(path).wounds] == ["Light"]


@pytest.mark.shows(
    "tab/character/Description | Description > Health: edit_fatigue (More action)"
)
def test_fatigue_is_set_rested_and_rolled_for(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("armarius.gui.open_saga.SystemDice", lambda: Falls(2))
    path = _opened(window, sagas)
    lit = [
        each.text()
        for each in _shown(window).findChildren(QLabel)
        if each.property("step") == "lit"
    ]
    assert lit == ["Weary -1"]
    assert "1 Long-Term" in words(_shown(window))

    _click(window, "Set Fatigue to Dazed")
    assert (_saved(path).short_term_fatigue, _saved(path).long_term_fatigue) == (3, 1)
    press_on(_shown(window), "Rest", "fatigue")
    assert (_saved(path).short_term_fatigue, _saved(path).long_term_fatigue) == (0, 1)
    rest = button_of(_shown(window), "Rest", "fatigue")
    assert (rest.isEnabled(), rest.toolTip()) == (False, "No Short-Term Fatigue")

    told: list[str] = []

    def read(box: QDialog) -> None:
        told.extend(words(box))
        box.accept()

    answers(window, lambda box: press(box, "Roll"), read)
    press_on(_shown(window), "Fatigue Roll", "fatigue")
    assert any("One Fatigue level is lost." in each for each in told)
    assert _saved(path).short_term_fatigue == 1


@pytest.mark.shows("page/character | Header: condition label for wounds and Fatigue")
@pytest.mark.shows("page/character | Inspector: saved conditions")
def test_what_weighs_on_them_is_in_the_header_and_explained(
    window: MainWindow, sagas: Path
) -> None:
    path = _opened(window, sagas)
    assert _labels(window) == ["-5 to rolls", "Travelling Hard", "Blinded +1 more"]
    _follow(window, "Total Penalty")
    said = _inspected(window)
    for each in ("Total Penalty", "-5", "Medium Wound: -3", "p. 403"):
        assert each in said, each
    _follow(window, "travelling_hard")
    assert "Costs one Long-Term Fatigue level each day." in _inspected(window)
    _follow(window, "own blind")
    assert "A spell." in _inspected(window)

    def tend(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Chirurgeon", "other")
        QApplication.processEvents()
        typed(box, "Chirurgeon's Name", "Otto")
        typed(box, "Chirurgy", "4")
        typed(box, "Magical Aid", "Balm")
        press(box, "Save")

    answers(window, tend)
    press_on(_shown(window), "Edit Care", "care")
    who = _saved(path)
    assert who.chirurgeon == Medic(name="Otto", score=4)
    assert who.magical_aid is not None and who.magical_aid.name == "Balm"
    assert {"Otto (Chirurgy 4)", "Balm +1"} & {*words(_shown(window))}


def test_overdoing_it_rolls_at_once_and_a_death_prophecy_is_said_to_be_met(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DE pp. 75, 405."""
    monkeypatch.setattr("armarius.gui.open_saga.SystemDice", lambda: Falls(2))
    fated = TakenEntry(id="vf_death_prophecy", copy_id="c1")
    path = _opened(window, sagas, replace(GUNNAR, virtues_and_flaws=(fated,)))
    titles = answers(window, lambda box: press(box, "Roll"), lambda box: box.accept())
    pick_in_menu(_shown(window), "Light", "Overdid It")
    assert titles == ["Overdid It: Gunnar"] * 2
    assert [each.level for each in _saved(path).wounds] == ["Light", "Heavy"]
    press_on(_shown(window), "Death Prophecy Met", "conditions")
    assert _saved(path).death_prophecy_met
    press_on(_shown(window), "Death Prophecy Not Met", "conditions")
    assert not _saved(path).death_prophecy_met


def test_a_move_asks_for_the_dice_of_each_roll_due_one_after_the_other(
    window: MainWindow, sagas: Path
) -> None:
    """DE p. 405: a Light Wound is rolled for every week."""
    who = replace(
        GUNNAR, wounds=(wound("Light"), wound("Light", "w-2")), short_term_fatigue=0
    )
    path = saga(sagas, replace(INFO, who_rolls="allowed"), (who,))
    window.open_saga(path)

    def enters(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Dice", "enter")
        press(box, "Advance Season")

    def throw(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Stress die", "4")
        press(box, "Enter")

    def read(box: QDialog) -> None:
        box.accept()

    titles = answers(window, enters, throw, read, throw, read)
    panel = window.page().findChild(SeasonPanel)
    assert panel is not None
    panel.card.setFocus()
    QTest.keyClick(panel.card, Qt.Key.Key_Return)
    assert titles == ["Advance Season", *["Recovery: Gunnar, Light Wound"] * 4]
    assert [each.bonus for each in _saved(path).wounds] == [3, 3]
    with SagaReader.open(path) as reader:
        assert reader.info().date == replace(INFO.date, day=8)


def test_a_roll_used_up_for_tonight_keeps_its_place_and_says_so(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("armarius.gui.open_saga.SystemDice", lambda: Falls(5))
    sleeps_ill = TakenEntry(id="vf_sleep_disorder", copy_id="c1")
    _opened(window, sagas, replace(GUNNAR, virtues_and_flaws=(sleeps_ill,)))
    answers(window, lambda box: press(box, "Roll"), lambda box: box.accept())
    press_on(_shown(window), "Roll Tonight's Sleep", "fatigue")
    assert not button_of(_shown(window), "Roll Tonight's Sleep").isEnabled()
    assert "Rolled for tonight" in words(_shown(window))


def test_nothing_of_it_shows_while_they_are_still_being_made(
    window: MainWindow, sagas: Path
) -> None:
    making = replace(GUNNAR, play_state="In Creation")
    _opened(window, sagas, making)
    assert _labels(window) == []
    assert "Health" not in words(_shown(window))


def test_the_dead_are_shown_as_dead_and_the_death_taken_back(
    window: MainWindow, sagas: Path
) -> None:
    path = _opened(window, sagas, DEAD)
    shown, said = _shown(window), words(_shown(window))
    assert _labels(window) == ["Dead"]
    assert any("Died 25 April 1220" in each for each in words(window.page()))
    for each in ("Death", "“Held the bridge.”", "Injury, 23 past Soak"):
        assert each in said, each
    assert "Health" not in said
    assert [each.count for each in shown.findChildren(WoundBox)] == [0, 0, 1, 0, 1]
    frame = window.page().findChild(Frame)
    assert frame is not None
    assert all(QColor(each).saturation() == 0 for each in frame.inks)
    clear = QPixmap(1, 1)
    clear.fill(QColor(0, 0, 0, 0))
    assert in_greys(clear).toImage().pixelColor(0, 0).alpha() == 0
    offered = {*buttons_of(shown, "death"), *buttons_of(shown, "wound_track")}
    assert offered == {"Edit Epitaph", "Take Back the Death"}

    titles = answers(
        window, lambda box: press(box, "Save"), lambda box: press(box, "Take Back")
    )
    press_on(_shown(window), "Edit Epitaph", "death")
    press_on(_shown(window), "Take Back the Death", "death")
    assert titles == ["Epitaph: Gunnar", "Take back the death?"]
    assert _saved(path).dead_on is None
    assert "Health" in words(_shown(window))


def _switch(within: QWidget, name: str) -> StateSwitch:
    """The switch of that Condition, and what it stands at."""
    (found,) = [
        each
        for each in within.findChildren(StateSwitch)
        if each.accessibleName().startswith(f"{name}:")
    ]
    return found


def _called(box: QWidget, name: str) -> QAbstractButton:
    (found,) = [
        each
        for each in box.findChildren(QAbstractButton)
        if each.isVisible() and each.accessibleName() == name
    ]
    return found


@pytest.mark.shows("tab/character/Description | Description > Conditions")
@pytest.mark.shows(
    "tab/character/Description | Description > Health: virtue_state (More action)"
)
def test_conditions_are_changed_together_and_a_few_switched_on_the_sheet(
    window: MainWindow, sagas: Path
) -> None:
    path = _opened(window, sagas)
    assert not _shown(window).findChildren(StateSwitch)
    before = saga_snapshot(path)

    def name_one(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "Empty for no end." in words(box)
        typed(box, "Condition", "Deaf")
        day = rows(box)["Last Day"]
        assert isinstance(day, DateField)
        QTest.keyClicks(day.line, "28 April 1220")
        press(box, "OK")

    def change(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        said = words(box)
        for each in ("Rest and Travel", "Virtues and Flaws", "Your Own", "Quick"):
            assert said.count(each) == 1, each
        for each in ("Travelling Hard", "Berserk"):
            _called(box, f"Quick: {each}").click()
        QTest.mouseClick(_switch(box, "Berserk"), LEFT)
        QTest.mouseClick(_switch(box, "Travelling Hard"), LEFT)
        QTest.mouseClick(button_of(box, "Add"), LEFT)
        QApplication.processEvents()
        assert {"Deaf", "until 28 April 1220"} <= {*words(box)}
        QTest.mouseClick(_called(box, "Delete: Blinded"), LEFT)
        QTest.mouseClick(_called(box, "Edit: Vow of Silence"), LEFT)
        QApplication.processEvents()

    def leave(box: QDialog) -> None:
        change(box)
        box.reject()

    def save(box: QDialog) -> None:
        change(box)
        button_of(box, "Save").click()

    def rename(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Condition", "Vow of Peace")
        press(box, "OK")

    answers(window, leave, name_one, lambda box: box.reject())
    press_on(_shown(window), "Edit Conditions", "conditions")
    assert saga_snapshot(path) == before and not settings.quick_toggles()

    titles = answers(window, save, name_one, rename)
    press_on(_shown(window), "Edit Conditions", "conditions")
    assert titles == ["Conditions: Gunnar", "Add a Condition", "Vow of Silence"]
    who = _saved(path)
    assert (who.travelling_hard, who.states) == (False, ("berserk",))
    assert [each.name for each in who.conditions] == ["Vow of Peace", "Deaf"]

    on_sheet = [
        each.accessibleName() for each in _shown(window).findChildren(StateSwitch)
    ]
    assert on_sheet == ["Travelling Hard: Off", "Berserk: On"]
    QTest.mouseClick(_switch(_shown(window), "Berserk"), LEFT)
    QApplication.processEvents()
    assert _saved(path).states == ()
    assert _switch(_shown(window), "Berserk").state == "Off"


def test_a_sheet_has_room_for_three_switches(window: MainWindow, sagas: Path) -> None:
    sick = TakenEntry(id="vf_motion_sickness", copy_id="c1")
    who = replace(GUNNAR, virtues_and_flaws=(*GUNNAR.virtues_and_flaws, sick))
    settings.keep_quick_toggles(["elsewhere", "travelling_on_foot"])
    _opened(window, sagas, who)
    assert len(_shown(window).findChildren(StateSwitch)) == 1

    def choose(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        ticks = {each.names: each for each in box.findChildren(QuickTick)}
        assert [n for n, each in ticks.items() if each.isChecked()] == [
            "travelling_on_foot"
        ]
        ticks["not_resting"].click()
        ticks["travelling_hard"].click()
        assert not ticks["state berserk"].isEnabled()
        ticks["travelling_on_foot"].click()
        assert ticks["state berserk"].isEnabled()
        # Laid out again, they stand as they were left.
        tick_chosen([*ticks.values()])
        assert not ticks["travelling_on_foot"].isChecked()
        assert ticks["travelling_hard"].isChecked()
        press(box, "Save")

    answers(window, choose)
    press_on(_shown(window), "Edit Conditions", "conditions")
    assert settings.quick_toggles() == ("elsewhere", "not_resting", "travelling_hard")
    assert len(_shown(window).findChildren(StateSwitch)) == 2


def test_reserves_switched_off_cost_two_rolls_and_are_used_up_for_the_day(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DE p. 106."""
    monkeypatch.setattr("armarius.gui.open_saga.SystemDice", lambda: Falls(8, 8))
    strong = TakenEntry(id="vf_reserves_of_strength", copy_id="c1")
    settings.keep_quick_toggles(["reserves"])
    path = _opened(window, sagas, replace(GUNNAR, virtues_and_flaws=(strong,)))
    name = "Reserves of Strength"
    QTest.mouseClick(_switch(_shown(window), name), LEFT)
    QApplication.processEvents()
    assert _saved(path).reserves_on

    def leave(box: QDialog) -> None:
        assert any("makes two Fatigue rolls" in each for each in words(box))
        box.reject()

    def end_it(box: QDialog) -> None:
        _called(box, "Quick: Travelling Hard").click()
        QTest.mouseClick(_switch(box, name), LEFT)
        QApplication.processEvents()
        button_of(box, "Save").click()

    answers(window, end_it, leave)
    press_on(_shown(window), "Edit Conditions", "conditions")
    assert settings.quick_toggles() == ("reserves",) and _saved(path).reserves_on

    forms: list[QDialog] = []

    def save(box: QDialog) -> None:
        forms.append(box)
        end_it(box)

    def roll(box: QDialog) -> None:
        # Qt may delete a closed window while the one after it is open.
        forms[0].deleteLater()
        QApplication.sendPostedEvents(forms[0], QEvent.Type.DeferredDelete)
        press(box, "Roll")

    titles = answers(window, leave, save, roll, lambda box: box.accept())
    QTest.mouseClick(_switch(_shown(window), name), LEFT)
    QApplication.processEvents()
    press_on(_shown(window), "Edit Conditions", "conditions")
    ending = f"{name}: Gunnar"
    assert titles == [ending, "Conditions: Gunnar", ending, ending]
    assert not _saved(path).reserves_on
    assert settings.quick_toggles() == ("reserves", "travelling_hard")
    used = _switch(_shown(window), name)
    assert (used.state, used.isEnabled()) == ("Off", False)
    assert "Used today" in words(_shown(window))


def test_the_storyguide_rests_everyone_from_the_troupe(
    window: MainWindow, sagas: Path
) -> None:
    path = saga(sagas, records=(GUNNAR,))
    window.open_saga(path)
    button = button_of(window.page(), "Rest Everyone")
    QTest.mouseClick(button, LEFT)
    QApplication.processEvents()
    who = _saved(path)
    assert (who.short_term_fatigue, who.long_term_fatigue) == (0, 1)
    assert not button_of(window.page(), "Rest Everyone").isEnabled()


@pytest.mark.shows("dialog/recovery-roll")
@pytest.mark.shows(
    "tab/character/Description | Description > Health: recovery_roll (More action)"
)
def test_a_recovery_is_rolled_with_their_own_dice_and_a_death_written_up(
    window: MainWindow, sagas: Path
) -> None:
    """DE pp. 404-405."""
    last_month = replace(INFO.date, month=2)
    due = replace(wound("Medium"), day_taken=last_month, interval_from=last_month)
    who = replace(GUNNAR, wounds=(due,), short_term_fatigue=0)
    path = saga(sagas, replace(INFO, who_rolls="every"), (who,))
    window.open_saga(path)
    window.open_character(who.id)
    assert "1 March 1220" in words(_shown(window))

    def throw(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert any("it becomes a Light Wound" in each for each in words(box))
        typed(box, "Stress die", "7")
        press(box, "Enter")

    titles = answers(window, throw, lambda box: box.accept())
    click_row(_shown(window), "Medium")
    press_on(_shown(window), "Recovery Roll", "wounds")
    assert titles[0] == "Recovery: Gunnar, Medium Wound"
    assert _saved(path).wounds[0].bonus == 3

    def deadly(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Damage Total", "40")
        press(box, "Record")

    def write_up(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "Take Back the Death" in buttons_of(box)
        assert "Cancel" not in buttons_of(box)
        typed(box, "Epitaph", "Held the bridge.")
        press(box, "Save")

    titles = answers(window, deadly, write_up)
    press_on(_shown(window), "Record a Wound", "wounds")
    assert titles == ["Record a Wound: Gunnar", "Gunnar Has Died"]
    assert _saved(path).epitaph == "Held the bridge."
    assert "“Held the bridge.”" in words(_shown(window))


def test_a_player_reads_how_another_fares_and_changes_their_own(
    window: MainWindow,
    host: RemoteHost,
    writer: SingleWriter,
    saga_path: Path,
    identity: HostIdentity,
) -> None:
    settings.keep_quick_toggles(["travelling_hard"])
    for who in (GUNNAR, replace(GUNNAR, id="ch-own", name="Una", owner="ana")):
        assert isinstance(writer.submit(KeepAsIs(record=who)).result(5), Applied)
    joined(window, host, identity)
    assert "Rest Everyone" not in buttons_of(window.page())

    window.open_character(GUNNAR.id)
    assert wait_until(lambda: "-5 to rolls" in words(window.page()))
    for part in ("wounds", "fatigue", "conditions", "care"):
        assert not buttons_of(_shown(window), part), part
    hard = _switch(_shown(window), "Travelling Hard")
    assert hard.read_only and not hard.toolTip()
    boxes = _shown(window).findChildren(WoundBox)
    assert len(boxes) == 5 and not any(
        each.accessibleName().startswith("Record") for each in boxes
    )

    window.open_character("ch-own")
    assert wait_until(lambda: "Una" in " ".join(words(window.page())))
    offered = buttons_of(_shown(window), "wounds")
    assert "Record a Wound" in offered and "Delete" not in offered

    def add(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        QTest.mouseClick(button_of(box, "Add"), LEFT)
        assert wait_until(lambda: "Deaf" in words(box))
        assert wait_until(box.confirm.isEnabled)
        press(box, "Save")

    def name_one(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "Name the Condition." in words(box)
        press(box, "OK")
        assert box.outcome is None
        typed(box, "Condition", "Deaf")
        assert wait_until(box.confirm.isEnabled)
        press(box, "OK")

    answers(window, add, name_one)
    press_on(_shown(window), "Edit Conditions", "conditions")

    def names() -> list[str]:
        with SagaReader.open(saga_path) as reader:
            who = reader.get(Character, "ch-own").record
        return [each.name for each in who.conditions]

    assert wait_until(lambda: names() == ["Blinded", "Vow of Silence", "Deaf"])
