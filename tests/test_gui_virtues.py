"""The Virtues & Flaws chapter of the Character sheet, clicked through
offscreen: what is added, chosen differently and taken off, and what is gained
and lost during the saga.

Books cited:
- A Virtue or Flaw chosen wrongly, and a change of Social Status: Grogs, p. 61
- Ability Block: Definitive Edition, p. 119
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from html import unescape
from pathlib import Path

import pytest
from gui_kit import (
    WAIT,
    answers,
    app_fixture,  # noqa: F401
    click_rail,
    listed_in,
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
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QListWidget,
    QPushButton,
    QWidget,
)

from armarius.commands import Applied, Desk, DropVirtueOrFlaw, RecordsRead
from armarius.gui.cards import ClickableCard
from armarius.gui.form_window import FormWindow
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import Character, Chosen, Grant, TakenEntry
from armarius.seats import Viewer
from armarius.store import SagaReader

#: In Play, a Sufi by Social Status, which gave them a Story Flaw.
IDA = Character(
    id="ch-ida",
    name="Ida",
    type="companion",
    play_state="In Play",
    owner="ana",
    virtues_and_flaws=(
        TakenEntry(id="vf_tough", copy_id="a"),
        TakenEntry(
            id="vf_puissant_ability",
            copy_id="b",
            choices=(Chosen(blank="ability", value="ab_awareness"),),
        ),
        TakenEntry(
            id="vf_sufi",
            copy_id="c",
            choices=(Chosen(blank="type", value="social_status"),),
        ),
        TakenEntry(
            id="vf_primogeniture_lineage",
            copy_id="d",
            grant=Grant(
                by="vf_sufi",
                by_copy="c",
                choice="story_flaw",
                reason="given by Sufi",
                book="Ars Magica Fifth Edition: Definitive Edition",
                page=111,
            ),
        ),
    ),
)


def _chapter(window: MainWindow) -> QWidget:
    QApplication.processEvents()  # the page is drawn again once it is saved
    codex = window.page().findChild(Codex)
    assert codex is not None
    click_rail(codex, "Virtues & Flaws")
    shown = codex.pages.currentWidget()
    assert shown is not None
    return shown


def _open(window: MainWindow, sagas: Path) -> Path:
    path = saga(sagas, records=(IDA,))
    window.open_saga(path)
    window.open_character(IDA.id)
    return path


def _saved(path: Path) -> Character:
    with SagaReader.open(path) as reader:
        return reader.get(Character, IDA.id).record


def _choose(window: MainWindow, name: str) -> dict[str, QPushButton]:
    """Choose the card of that name: the buttons on show then, by their words,
    but the two Adds."""
    page = _chapter(window)
    cards = {c.accessibleName(): c for c in page.findChildren(ClickableCard)}
    cards[name].clicked()
    return {
        each.text().strip(): each
        for each in page.findChildren(QPushButton)
        if each.isVisibleTo(page) and each.text().strip() != "Add"
    }


def _add(window: MainWindow, name: str) -> QPushButton:
    adds = _chapter(window).findChildren(QPushButton)
    return next(each for each in adds if each.accessibleName() == name)


@pytest.mark.shows("tab/character/Virtues & Flaws | Virtues: Add, Edit and Remove")
@pytest.mark.shows("tab/character/Virtues & Flaws | Flaws: Add, Edit and Remove")
@pytest.mark.shows("tab/character/Virtues & Flaws | Add Virtue or Flaw picker")
@pytest.mark.shows(
    "tab/character/Virtues & Flaws | Tick another copy (a repeatable Virtue or Flaw)"
)
def test_a_side_of_the_sheet_is_added_to_changed_and_taken_from(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    path = _open(window, sagas)
    strip = "Gain or Lose in Play"
    page = _chapter(window)
    for hidden in page.findChildren(QPushButton):
        if hidden.text().strip() in ("Edit", "Delete"):
            assert not hidden.isVisibleTo(page)

    # One given free goes when its giver does, so only its giver is changed.
    shown = _choose(window, "Primogeniture Lineage")
    assert [*shown] == ["Edit", "Delete", strip]
    assert not shown["Edit"].isEnabled() and not shown["Delete"].isEnabled()
    assert "Given by Sufi (DE p. 111)" in " ".join(words(window.page()))
    shown = _choose(window, "Tough")
    assert not shown["Edit"].isEnabled() and shown["Delete"].isEnabled()

    def twice(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        listed_in(box)["Puissant Ability"].setCheckState(Qt.CheckState.Checked)
        listed = box.findChild(QListWidget)
        assert listed is not None
        listed.setCurrentItem(listed_in(box)["Puissant Ability"])
        press_on(box, "Tick another copy")
        press(box, "Add 2")

    def ability(value: str, agree: str):
        def drive(box: QDialog) -> None:
            assert isinstance(box, FormWindow)
            pick(box, "Ability", value)
            press(box, agree)

        return drive

    asked = answers(
        window,
        lambda box: press(box, "Delete"),
        ability("ab_swim", "OK"),
        twice,
        ability("ab_brawl", "Tick it"),
        ability("ab_awareness", "Tick it"),
    )
    shown["Delete"].click()
    _choose(window, "Puissant Awareness")["Edit"].click()
    _add(window, "Add Virtues").click()
    assert asked == [
        "Delete Tough?",
        "Change Puissant Awareness",
        "Add Virtues",
        "Puissant Ability",
        "Puissant Ability",
    ]
    assert [
        (held.id, held.choices[0].value if held.choices else "", bool(held.grant))
        for held in _saved(path).virtues_and_flaws
    ] == [
        ("vf_puissant_ability", "ab_swim", False),
        ("vf_sufi", "social_status", False),
        ("vf_primogeniture_lineage", "", True),
        ("vf_puissant_ability", "ab_brawl", True),
        ("vf_puissant_ability", "ab_awareness", True),
    ]
    _choose(window, "Puissant Brawl")
    assert "How it was gained" in " ".join(words(window.page()))

    # In Play it is for their storyguide alone.
    monkeypatch.setattr("armarius.gui.window.DESKTOP", Viewer("ana", "player"))
    window.redraw()
    assert not _chapter(window).findChildren(QPushButton)


def _picks_in_a_list(window: MainWindow, box: QDialog, label: str, name: str) -> str:
    """Pick `name` in the list the field `label` opens: what that is titled."""
    assert isinstance(box, FormWindow)
    before = window.ask
    field = rows(box)[label]
    assert isinstance(field, QPushButton)

    def choose(chooser: QDialog) -> None:
        assert isinstance(chooser, FormWindow)
        listed = chooser.findChild(QListWidget)
        assert listed is not None
        listed.setCurrentItem(listed_in(chooser)[name])
        press(chooser, "Choose")

    # A box asks through the window it was opened from.
    box.ask = lambda each: (
        each.show(),
        choose(each),
        titles.append(each.windowTitle()),
    )
    titles: list[str] = []
    field.click()
    assert field.text() == name and window.ask is before
    return titles[0]


def test_a_group_of_abilities_is_named_and_ticked_beside_its_other_questions(
    window: MainWindow, sagas: Path
):
    path = _open(window, sagas)
    flaw = "Ability Block"

    def tick(chooser: QDialog, name: str) -> None:
        listed_in(chooser)[name].setCheckState(Qt.CheckState.Checked)

    def craft(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Which one", "Weaving")
        press(box, "Tick it")

    def adds(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        tick(box, flaw)
        press(box, "Add 1")

    def takes(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Abilities", "martial")
        assert [*rows(box)] == ["Abilities"]
        shown = " ".join(words(box))
        assert "It covers Bows, Great Weapon, Single Weapon and Thrown Weapon." in shown
        pick(box, "Abilities", "named")
        assert "It covers" not in " ".join(words(box))
        typed(box, "Name of the group", "Street skills")
        press(box, "Tick it")
        assert "Choose the abilities in it." in box.says.text()
        _ticks_in_a_list(box, lambda it: (tick(it, "Guile"), tick(it, "Carouse")))
        assert _button(box).text() == "Carouse, Guile"
        press(box, "Tick it")

    def changes(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert _button(box).text() == "Carouse, Guile"

        def drive(chooser: FormWindow) -> None:
            chooser.ask = craft_box
            listed_in(chooser)["Guile"].setCheckState(Qt.CheckState.Unchecked)
            tick(chooser, "Craft: (type)")

        def craft_box(it: QDialog) -> None:
            it.show()
            craft(it)

        _ticks_in_a_list(box, drive)
        press(box, "OK")

    answers(window, adds, takes, changes)
    _add(window, "Add Flaws").click()
    _choose(window, "Ability Block (Street skills)")["Edit"].click()
    held = next(e for e in _saved(path).virtues_and_flaws if e.id == "vf_ability_block")
    assert {(c.value, c.detail) for c in held.choices} == {
        ("named", ""),
        ("Street skills", ""),
        ("ab_carouse", ""),
        ("ab_craft", "Weaving"),
    }


def _button(box: FormWindow) -> QPushButton:
    field = rows(box)["Abilities in it"]
    assert isinstance(field, QPushButton)
    return field


def _ticks_in_a_list(box: FormWindow, drive: Callable[[FormWindow], object]) -> None:
    """Have `drive` tick what it will in the list the group's field opens."""

    def choose(chooser: QDialog) -> None:
        assert isinstance(chooser, FormWindow)
        assert chooser.windowTitle() == "Choose the Abilities"
        chooser.show()
        drive(chooser)
        press(chooser, "Choose")

    box.ask = choose
    _button(box).click()


def _goes_meanwhile(window: MainWindow, path: Path, copy_id: str, box: QDialog):
    """The one they exchange is dropped before they save."""
    assert isinstance(box, FormWindow)
    pick(box, "What changes", "exchange")
    pick(box, "Chosen wrongly", copy_id)
    _picks_in_a_list(window, box, "Exchanged for", "Tough")
    assert window.saga is not None
    with SagaReader.open(path) as reader:
        version = reader.get(Character, IDA.id).version
    dropped = DropVirtueOrFlaw(
        actor=Desk(),
        read=RecordsRead({IDA.id: version}),
        character_id=IDA.id,
        copy_id=copy_id,
    )
    assert isinstance(window.saga.writer.submit(dropped).result(WAIT), Applied)
    press(box, "Save")
    assert box.isVisible() and "Exchanged for" not in rows(box)
    # What was asked of the one that went isn't answered for another.
    pick(box, "Chosen wrongly", "b")
    assert "Choose the Virtue it is exchanged for." in box.says.text()


@pytest.mark.shows("dialog/vf-change")
@pytest.mark.shows("tab/character/Virtues & Flaws | change_virtues_flaws (More action)")
def test_what_changes_during_the_saga_is_gained_lost_and_exchanged(
    window: MainWindow, sagas: Path
):
    path = _open(window, sagas)

    def gain(box: QDialog) -> None:
        pick(box, "What changes", "gain_virtue")
        _picks_in_a_list(window, box, "Virtue gained", "Knight")
        assert "choose A change of Social Status" in box.says.text()
        pick(box, "What changes", "gain_flaw")
        press(box, "Save")
        assert box.isVisible() and "Choose the Flaw gained." in box.says.text()
        assert _picks_in_a_list(window, box, "Flaw gained", "Visions") == (
            "Choose the Flaw"
        )

    def lose(box: QDialog) -> None:
        pick(box, "What changes", "lose_flaw")
        # The one Sufi gave them isn't theirs to lose.
        field = rows(box)["Flaw lost"]
        assert isinstance(field, QComboBox)
        said = [field.itemText(at) for at in range(field.count())]
        assert said == ["(choose one of their Flaws)", "Visions (Minor Flaw)"]
        field.setCurrentIndex(1)

    def status(box: QDialog) -> None:
        pick(box, "What changes", "social_status")
        pick(box, "Old Social Status", "c")
        _picks_in_a_list(window, box, "New Social Status", "Knight")
        assert "Knight (Minor Virtue) replaces Sufi." in box.says.text()

    def exchange(box: QDialog) -> None:
        pick(box, "What changes", "exchange")
        # There is room for the same one again once the wrong one has gone.
        pick(box, "Chosen wrongly", "b")
        _picks_in_a_list(window, box, "Exchanged for", "Puissant Ability")
        pick(box, "Ability", "ab_awareness")
        assert "Awareness touches the character's" in unescape(box.says.text())
        pick(box, "Chosen wrongly", "a")
        _picks_in_a_list(window, box, "Exchanged for", "Giant Blood")
        assert "only for another Minor one (Grogs p. 61)" in box.says.text()
        new = rows(box)["New to the saga (bigger changes)"]
        assert isinstance(new, QCheckBox)
        new.click()
        assert "change the character's Characteristics" in unescape(box.says.text())
        _picks_in_a_list(window, box, "Exchanged for", "Large")

    def change(drive: Callable[[QDialog], None]) -> tuple[TakenEntry, ...]:
        def then_save(box: QDialog) -> None:
            drive(box)
            press(box, "Save")

        assert answers(window, then_save) == []
        press_on(_chapter(window), "Gain or Lose in Play")
        return _saved(path).virtues_and_flaws

    gained = change(gain)
    assert gained[:-1] == IDA.virtues_and_flaws and gained[-1].id == "vf_visions"
    assert gained[-1].grant is not None and gained[-1].grant.gained
    assert change(lose) == IDA.virtues_and_flaws
    # What Sufi gave goes with it.
    assert [held.id for held in change(status)] == [
        "vf_tough",
        "vf_puissant_ability",
        "vf_knight",
    ]
    # Chosen wrongly, it was never theirs: the new one counts as it did.
    large = change(exchange)[0]
    assert (large.id, large.grant) == ("vf_large", None) and large.copy_id != "a"

    answers(window, partial(_goes_meanwhile, window, path, large.copy_id))
    press_on(_chapter(window), "Gain or Lose in Play")
