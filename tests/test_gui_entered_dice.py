"""Entered dice on the desktop: Who Rolls the Dice on Saga Settings, Roll for
me / I'll roll it, the growing Entered dice window, concurrent saga changes,
and the `entered-dice` Help topic.

Book cited: Ars Magica Fifth Edition: Definitive Edition, p. 7 (Simple Die,
Stress Die, Botch Dice) and p. 524 (Stress dice switched off).
"""

from __future__ import annotations

import html
import re
import sqlite3
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import INFO
from gui_kit import (
    RECORDS,
    WAIT,
    answers,
    app_fixture,  # noqa: F401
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
from PySide6.QtCore import Qt, QUrl
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QWidget
from test_vis_study_seasons import BEGUN, MARCUS, ignem, now
from test_vis_study_seasons import saga as studying

from armarius import paths
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Applied,
    Desk,
    Put,
    RecordsRead,
    RollPersonality,
    SetWhoRolls,
    SwitchRule,
)
from armarius.gui.cards import ClickableCard
from armarius.gui.form_window import FormWindow
from armarius.gui.help import HelpPage
from armarius.gui.saga_page import SagaPage
from armarius.gui.season_panel import SeasonPanel
from armarius.gui.style.pills import SettingValue
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.port import (
    WHO_ROLLS_HOST_ONLY,
    Act,
    EnteredDiceForm,
    RollOutcome,
    saga_view,
)
from armarius.records import (
    Character,
    PersonalityTrait,
    Reputation,
    RuleChoice,
)
from armarius.seats import DESKTOP, Viewer
from armarius.settings import saved_saga_settings
from armarius.store import SagaReader

LED = replace(INFO, storyguide="Alex", description="A young covenant.")
PIA = Character(
    id="ch-pia",
    name="Pia",
    type="magus",
    owner="ana",
    known=True,
    personality_traits=(PersonalityTrait(name="Brave", score=2),),
    reputations=(
        Reputation(content="Bold", type="table_reputation_local", bad=False, xp=15),
    ),
)
TRAITS, REPUTATIONS = "personality_traits", "reputations"
type Drive = Callable[[QDialog], None]


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data = tmp_path / "app-data"
    monkeypatch.setenv(paths.ENV_VAR, str(data))
    return data


def _codex(page: QWidget) -> Codex:
    found = page.findChild(Codex)
    assert found is not None
    return found


def _shown(window: MainWindow) -> QWidget:
    shown = _codex(window.page()).pages.currentWidget()
    assert shown is not None
    return shown


def _plain(within: QWidget) -> list[str]:
    return [html.unescape(re.sub(r"<[^>]*>", "", each)) for each in words(within)]


def _inspector_text(window: MainWindow) -> str:
    return "\n".join(_plain(_codex(window.page()).inspector))


def _card(within: QWidget, prefix: str) -> ClickableCard:
    [found] = [
        each
        for each in within.findChildren(ClickableCard)
        if each.accessibleName().startswith(prefix)
    ]
    return found


def _open_settings(window: MainWindow, path: Path) -> QWidget:
    window.open_saga(path)
    click_rail(_codex(window.page()), "Saga Settings")
    QApplication.processEvents()
    return _shown(window)


def _press_section(
    window: MainWindow, label: str, section: str, *drives: Drive
) -> list[str]:
    titles = answers(window, *drives)
    press_on(_shown(window), label, section)
    assert len(titles) == len(drives)
    return titles


def _form(box: QDialog) -> FormWindow[Any, Any]:
    assert isinstance(box, FormWindow)
    return cast("FormWindow[Any, Any]", box)


def _press_button(label: str) -> Drive:
    def drive(box: QDialog) -> None:
        press(_form(box), label)

    return drive


def _reads(*expected: str) -> Drive:
    def drive(box: QDialog) -> None:
        said = "\n".join(_plain(box))
        assert all(each in said for each in expected), said
        press(cast("FormWindow[Any, Any]", box), "OK")

    return drive


def _choose_who(choice: str, confirm: str = "Save") -> Drive:
    def drive(box: QDialog) -> None:
        form = _form(box)
        assert form.windowTitle() == "Who Rolls the Dice"
        assert list(rows(form)) == ["Who rolls"]
        pick(form, "Who rolls", choice)
        press(form, confirm)

    return drive


def _pick_dice(choice: str) -> Drive:
    def drive(box: QDialog) -> None:
        form = _form(box)
        assert "Dice" in rows(form)
        pick(form, "Dice", choice)
        press(form, "Roll")

    return drive


def _check_saved_preset(window: MainWindow, second: Path) -> None:
    press_on(_shown(window), "Save Current Settings")
    QApplication.processEvents()
    preset = saved_saga_settings()
    assert preset is not None and preset.who_rolls == "every"
    QTest.mouseClick(
        _card(_shown(window), "Saved Saga Settings"), Qt.MouseButton.LeftButton
    )
    assert "• Who Rolls the Dice: Every die entered" in _inspector_text(window)

    _open_settings(window, second)
    answers(window, lambda box: press(cast("FormWindow[Any, Any]", box), "Load"))
    press_on(_shown(window), "Load Saved Settings")
    QApplication.processEvents()
    with SagaReader.open(second) as reader:
        assert reader.info().who_rolls == "every"

    window.back()

    def start_new(box: QDialog) -> None:
        form = _form(box)
        typed(form, "Name", "Preset Who Rolls")
        press(form, "Start")

    answers(window, start_new)
    window.new_saga()
    assert window.saga is not None
    with SagaReader.open(window.saga.reader.path) as reader:
        assert reader.info().who_rolls == "every"


def _check_remote_sg_who_rolls(window: MainWindow, saga_path: Path) -> None:
    catalog = load_definitive_edition()
    with SagaReader.open(saga_path) as reader:
        remote_sg = SagaPage(
            saga_view(reader, Viewer("sg2", "storyguide"), catalog),
            window.palette_,
            lambda _id: None,
            lambda _act: None,
            lambda _name: None,
            lambda: None,
        )
    codex = _codex(remote_sg)
    assert codex.open_chapter("Saga Settings")
    current = codex.pages.currentWidget()
    assert current is not None
    remote_card = _card(current, "Who Rolls the Dice")
    [remote_drop] = remote_card.findChildren(SettingValue)
    assert not remote_drop.isEnabled()
    assert remote_drop.toolTip() == WHO_ROLLS_HOST_ONLY


def _check_multi_botch_entered(window: MainWindow) -> None:
    def enter_three_botch_dice(box: QDialog) -> None:
        form = _form(box)
        typed(form, "Stress die", "0")
        assert list(rows(form)) == [
            "Stress die",
            "A 0: botch die 1 of 3",
            "A 0: botch die 2 of 3",
            "A 0: botch die 3 of 3",
        ]
        typed(form, "A 0: botch die 1 of 3", "4")
        typed(form, "A 0: botch die 2 of 3", "0")
        typed(form, "A 0: botch die 3 of 3", "7")
        press(form, "Enter")

    answers(
        window,
        enter_three_botch_dice,
        _reads("botch, 1 zero (entered by the storyguide).", "A botch."),
    )
    window.changes.ask_act(
        Act(
            label="Enter",
            form=EnteredDiceForm(
                title="Brave: Pia",
                command=RollPersonality(
                    actor=Desk(),
                    read=RecordsRead({PIA.id: 1}),
                    character_id=PIA.id,
                    trait="Brave",
                    ease_factor=6,
                    botch_adjustment=2,
                ),
                outcome=RollOutcome(
                    title="Brave: Pia",
                    added="Brave +2",
                    held="It holds.",
                    failed="It fails.",
                    botched="A botch.",
                ),
            ),
        )
    )


def _check_every_simple_entered(window: MainWindow) -> None:
    assert window.saga is not None
    assert isinstance(
        window.saga.writer.submit(
            SetWhoRolls(actor=Desk(), instead_of="allowed", who_rolls="every")
        ).result(WAIT),
        Applied,
    )
    assert isinstance(
        window.saga.writer.submit(
            SwitchRule(actor=Desk(), key="stress_dice", on=False)
        ).result(WAIT),
        Applied,
    )
    QApplication.processEvents()

    def roll_without_dice_choice(box: QDialog) -> None:
        form = _form(box)
        assert "Dice" not in rows(form)
        press(form, "Roll")

    def enter_simple_zero(box: QDialog) -> None:
        form = _form(box)
        assert list(rows(form)) == ["Simple die"]
        typed(form, "Simple die", "0")
        assert list(rows(form)) == ["Simple die"]
        press(form, "Enter")

    _press_section(
        window,
        "Roll",
        TRAITS,
        roll_without_dice_choice,
        enter_simple_zero,
        _reads(
            "Simple die 10, Brave +2 = 12 vs 6: succeeds by 6 "
            "(entered by the storyguide).",
            "It holds.",
        ),
    )


class _Faces:
    entered = False

    def __init__(self, *faces: int) -> None:
        self.next = list(faces)

    def asking(self, need: object) -> None:
        pass

    def face(self, sides: int) -> int:
        return self.next.pop(0)


def _check_cancel_after_zero(window: MainWindow, path: Path, dice: _Faces) -> None:
    assert window.saga is not None
    rolls_seen: list[object] = []
    window.saga.writer.on_roll(rolls_seen.append)
    with SagaReader.open(path) as reader:
        before_counter = reader.change_counter
    before_dice = list(dice.next)

    def cancel_after_zero(box: QDialog) -> None:
        form = _form(box)
        typed(form, "Stress die", "0")
        assert list(rows(form)) == ["Stress die", "A 0: the botch die"]
        press(form, "Cancel")

    _press_section(window, "Roll", TRAITS, _pick_dice("enter"), cancel_after_zero)
    assert rolls_seen == []
    assert dice.next == before_dice
    with SagaReader.open(path) as reader:
        assert reader.change_counter == before_counter


def _check_player_seat_roll(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.saga is not None
    writer = window.saga.writer
    assert isinstance(
        writer.submit(
            SetWhoRolls(actor=Desk(), instead_of="app", who_rolls="allowed")
        ).result(WAIT),
        Applied,
    )
    writer.admit("ana", "player")
    monkeypatch.setattr(window, "viewer", Viewer("ana", "player"))
    window.open_character(PIA.id)

    def seat_roll(box: QDialog) -> None:
        form = _form(box)
        assert "Dice" not in rows(form)
        press(form, "Roll")

    _press_section(
        window,
        "Roll",
        TRAITS,
        seat_roll,
        _reads("Stress die 5, Brave +3 = 8 vs 6: succeeds by 2."),
    )


def _check_broken_saga_closes_cleanly(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(window, "viewer", DESKTOP)
    broken = saga(sagas, replace(LED, name="Broken", who_rolls="allowed"), (PIA,))
    window.open_saga(broken)
    window.open_character(PIA.id)

    def break_saga_and_roll(box: QDialog) -> None:
        form = _form(box)
        pick(form, "Dice", "enter")
        with sqlite3.connect(broken) as conn:
            conn.execute("DROP TABLE saga")
        press(form, "Roll")

    _press_section(
        window,
        "Roll",
        TRAITS,
        break_saga_and_roll,
        _reads("This Saga Can't Be Opened"),
    )


def _check_refusal_between_roll_and_entered(window: MainWindow, path: Path) -> None:
    """A stale character or switched who_rolls between Roll form and Entered
    dice form shows its refusal in the Roll window instead of vanishing."""
    assert window.saga is not None
    writer = window.saga.writer
    assert isinstance(
        writer.submit(
            SetWhoRolls(actor=Desk(), instead_of="every", who_rolls="allowed")
        ).result(WAIT),
        Applied,
    )
    QApplication.processEvents()

    def stale_between_windows(box: QDialog) -> None:
        form = _form(box)
        pick(form, "Dice", "enter")
        with SagaReader.open(path) as reader:
            stored = reader.get(Character, PIA.id)
        assert isinstance(
            writer.submit(
                Put(
                    actor=Desk(),
                    read=RecordsRead({PIA.id: stored.version}),
                    record=replace(
                        stored.record,
                        personality_traits=(PersonalityTrait(name="Brave", score=1),),
                    ),
                    words="Calmer.",
                )
            ).result(WAIT),
            Applied,
        )
        press(form, "Roll")
        assert form.isVisible() and form.error.text()
        press(form, "Cancel")

    _press_section(window, "Roll", TRAITS, stale_between_windows)

    def app_between_windows(box: QDialog) -> None:
        form = _form(box)
        pick(form, "Dice", "enter")
        assert isinstance(
            writer.submit(
                SetWhoRolls(actor=Desk(), instead_of="allowed", who_rolls="app")
            ).result(WAIT),
            Applied,
        )
        press(form, "Roll")
        assert form.isVisible() and "doesn't allow entered dice" in form.error.text()
        assert "Dice" not in rows(form)
        press(form, "Cancel")

    _press_section(window, "Roll", TRAITS, app_between_windows)
    assert isinstance(
        writer.submit(
            SetWhoRolls(actor=Desk(), instead_of="app", who_rolls="every")
        ).result(WAIT),
        Applied,
    )
    QApplication.processEvents()


@pytest.mark.shows("tab/saga/Saga Settings | Who Rolls the Dice")
@pytest.mark.shows("tab/saga/Saga Settings | Inspector: who-rolls-the-dice setting")
def test_who_rolls_setting_card_inspector_dialog_and_saved_preset(
    window: MainWindow, sagas: Path
) -> None:
    first = saga(sagas, replace(LED, name="Source Saga"), RECORDS)
    second = saga(sagas, replace(LED, name="Target Saga"), RECORDS)
    shown = _open_settings(window, first)

    # Who Rolls the Dice sits in Dice and Combat, and 3 on. counts only optional rules.
    assert "3 on." in words(shown)
    who_card = _card(shown, "Who Rolls the Dice")
    QTest.mouseClick(who_card, Qt.MouseButton.LeftButton)
    insp = _inspector_text(window)
    for expected in (
        "Who Rolls the Dice",
        "Dice",
        "The app rolls: every die is the app's.",
        "Entered dice allowed: each roll asks Roll for me or I'll roll it",
        "Every die entered: the app never rolls; every roll asks for the faces.",
        "p. 7",
    ):
        assert expected in insp

    # Cancel changes nothing.
    answers(window, _choose_who("allowed", confirm="Cancel"))
    [card_drop] = who_card.findChildren(SettingValue)
    QTest.mouseClick(card_drop, Qt.MouseButton.LeftButton)
    with SagaReader.open(first) as reader:
        assert reader.info().who_rolls == "app"

    # Card dropdown saves "allowed".
    answers(window, _choose_who("allowed"))
    QTest.mouseClick(card_drop, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    with SagaReader.open(first) as reader:
        assert reader.info().who_rolls == "allowed"
    [updated_drop] = _card(_shown(window), "Who Rolls the Dice").findChildren(
        SettingValue
    )
    assert updated_drop.text() == "Entered dice allowed"

    # Inspector dropdown saves "every".
    answers(window, _choose_who("every"))
    [insp_drop] = _codex(window.page()).inspector.findChildren(SettingValue)
    QTest.mouseClick(insp_drop, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    with SagaReader.open(first) as reader:
        assert reader.info().who_rolls == "every"
    [every_drop] = _card(_shown(window), "Who Rolls the Dice").findChildren(
        SettingValue
    )
    assert every_drop.text() == "Every die entered"

    _check_saved_preset(window, second)
    _check_remote_sg_who_rolls(window, first)


@pytest.mark.shows("dialog/entered-dice")
def test_entered_dice_window_grows_boxes_validates_cancels_and_marks_result(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dice = _Faces(4, 9)
    monkeypatch.setattr("armarius.gui.open_saga.SystemDice", lambda: dice)
    path = saga(sagas, replace(LED, who_rolls="allowed"), (PIA,))
    window.open_saga(path)
    window.open_character(PIA.id)

    # 1. Under "allowed", Roll for me uses app dice with no Entered dice window.
    _press_section(
        window,
        "Roll",
        TRAITS,
        _pick_dice("roll"),
        _reads("Stress die 4, Brave +2 = 6 vs 6: succeeds by 0.", "It holds."),
    )

    # 2. Under "allowed", I'll roll it opens Entered dice window: validation,
    #    growing/collapsing exploding boxes, and marked result.
    def explode_and_validate(box: QDialog) -> None:
        form = _form(box)
        assert form.windowTitle() == "Brave: Pia"
        assert list(rows(form)) == ["Stress die"]
        press(form, "Enter")
        assert form.isVisible() and "0 to 9" in form.says.text()
        for bad in ("10", "-1", "x"):
            typed(form, "Stress die", bad)
            press(form, "Enter")
            assert form.isVisible() and "0 to 9" in form.says.text()
        typed(form, "Stress die", "1")
        assert list(rows(form)) == ["Stress die", "A 1: roll again and double"]
        typed(form, "Stress die", "5")
        assert list(rows(form)) == ["Stress die"]
        typed(form, "Stress die", "1")
        typed(form, "A 1: roll again and double", "4")
        press(form, "Enter")

    _press_section(
        window,
        "Roll",
        TRAITS,
        _pick_dice("enter"),
        explode_and_validate,
        _reads(
            "Stress die 1, 4 → 4 × 2 = 8, Brave +2 = 10 vs 6: succeeds by 4 "
            "(entered by the storyguide).",
            "It holds.",
        ),
    )

    _check_cancel_after_zero(window, path, dice)

    _check_multi_botch_entered(window)

    # 4. Entering a botch die on Reputation Roll reports botch + mark.
    def enter_botch(box: QDialog) -> None:
        form = _form(box)
        typed(form, "Stress die", "0")
        assert list(rows(form)) == ["Stress die", "A 0: the botch die"]
        typed(form, "A 0: the botch die", "0")
        press(form, "Enter")

    _press_section(
        window,
        "Roll",
        REPUTATIONS,
        _pick_dice("enter"),
        enter_botch,
        _reads("botch, 1 zero (entered by the storyguide).", "they've heard nothing"),
    )

    _check_every_simple_entered(window)


def test_entered_dice_window_handles_concurrent_saga_change_and_remote_seat(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dice = _Faces(5)
    monkeypatch.setattr("armarius.gui.open_saga.SystemDice", lambda: dice)
    path = saga(sagas, replace(LED, who_rolls="every"), (PIA,))
    window.open_saga(path)
    window.open_character(PIA.id)
    assert window.saga is not None
    writer = window.saga.writer

    # 1. Switching stress_dice off after entering stress 0 + botch die refuses
    #    as stale and clears the old stress face so Simple die must be entered fresh.
    def flip_stress_while_open(box: QDialog) -> None:
        form = _form(box)
        assert list(rows(form)) == ["Stress die"]
        typed(form, "Stress die", "0")
        typed(form, "A 0: the botch die", "5")
        assert isinstance(
            writer.submit(SwitchRule(actor=Desk(), key="stress_dice", on=False)).result(
                WAIT
            ),
            Applied,
        )
        press(form, "Enter")
        assert form.isVisible() and form.error.text()
        assert list(rows(form)) == ["Simple die"]
        simple_field = rows(form)["Simple die"]
        assert isinstance(simple_field, QLineEdit) and simple_field.text() == ""
        press(form, "Enter")
        assert form.isVisible() and "0 to 9" in form.says.text()
        typed(form, "Simple die", "6")
        press(form, "Enter")

    _press_section(
        window,
        "Roll",
        TRAITS,
        _press_button("Roll"),
        flip_stress_while_open,
        _reads(
            "Simple die 6, Brave +2 = 8 vs 6: succeeds by 2 "
            "(entered by the storyguide).",
            "It holds.",
        ),
    )

    assert isinstance(
        writer.submit(SwitchRule(actor=Desk(), key="stress_dice", on=True)).result(
            WAIT
        ),
        Applied,
    )

    _check_refusal_between_roll_and_entered(window, path)

    # 2. Editing the character while Entered dice window is open locks the window.
    def edit_character_while_open(box: QDialog) -> None:
        form = _form(box)
        typed(form, "Stress die", "5")
        with SagaReader.open(path) as reader:
            stored = reader.get(Character, PIA.id)
        assert isinstance(
            writer.submit(
                Put(
                    actor=Desk(),
                    read=RecordsRead({PIA.id: stored.version}),
                    record=replace(
                        stored.record,
                        personality_traits=(PersonalityTrait(name="Brave", score=3),),
                    ),
                    words="Braver.",
                )
            ).result(WAIT),
            Applied,
        )
        press(form, "Enter")
        assert form.isVisible() and not form.confirm.isEnabled()
        press(form, "Cancel")

    _press_section(
        window, "Roll", TRAITS, _press_button("Roll"), edit_character_while_open
    )

    # 3. Switching who_rolls back to "app" while Entered dice window is open locks it.
    def turn_off_entered_while_open(box: QDialog) -> None:
        form = _form(box)
        typed(form, "Stress die", "5")
        assert isinstance(
            writer.submit(
                SetWhoRolls(actor=Desk(), instead_of="every", who_rolls="app")
            ).result(WAIT),
            Applied,
        )
        press(form, "Enter")
        assert form.isVisible() and not form.confirm.isEnabled()
        assert "doesn't allow entered dice" in form.error.text()
        press(form, "Cancel")

    _press_section(
        window, "Roll", TRAITS, _press_button("Roll"), turn_off_entered_while_open
    )

    _check_player_seat_roll(window, monkeypatch)
    _check_broken_saga_closes_cleanly(window, sagas, monkeypatch)


def test_entered_dice_help_topic_opens_and_links_cleanly(
    window: MainWindow, sagas: Path
) -> None:
    path = saga(
        sagas,
        replace(LED, rule_choices=(RuleChoice(key="stress_dice", on=True),)),
        RECORDS,
    )
    _open_settings(window, path)
    window.help.open()
    page = window.page()
    assert isinstance(page, HelpPage)
    assert page.topic_id == "saga-settings"
    assert "help:entered-dice" in page.page.toHtml()
    listed = [page.topics.item(i).text().strip() for i in range(page.topics.count())]
    assert "Who rolls the dice" in listed
    page.page.anchorClicked.emit(QUrl("help:entered-dice"))
    assert page.topic_id == "entered-dice"
    assert "Who Rolls the Dice" in page.page.toPlainText()
    assert "entered by the storyguide" in page.page.toPlainText()


def test_the_dice_of_a_seasons_vis_study_are_typed_as_the_season_ends(
    window: MainWindow, sagas: Path
) -> None:
    """DE p. 378. Left, the window comes again with Advance Season."""
    path = studying(sagas, who_rolls="allowed", day=BEGUN)
    window.open_saga(path)

    def enters(box: QDialog) -> None:
        pick(_form(box), "Dice", "enter")
        press(_form(box), "Advance Season")

    def leaves(box: QDialog) -> None:
        press(_form(box), "Advance Season")
        assert box.isVisible()
        press(_form(box), "Cancel")

    def throws(box: QDialog) -> None:
        form = _form(box)
        assert "Marcus studies Ignem from 3 pawns of raw vis." in "\n".join(words(box))
        typed(form, "Stress die", "0")
        for at, face in enumerate("472", start=1):
            typed(form, f"A 0: botch die {at} of 3", face)
        press(form, "Advance Season")

    for drives in ((enters, leaves), (enters, throws)):
        titles = answers(window, *drives)
        panel = window.page().findChild(SeasonPanel)
        assert panel is not None
        QTest.mouseClick(panel.card, Qt.MouseButton.LeftButton)
        assert titles == ["Advance Season"] * 2
    date, marcus = now(path)
    assert (date.month, date.day) == (6, 1)
    assert ignem(marcus) - ignem(MARCUS) == 4
