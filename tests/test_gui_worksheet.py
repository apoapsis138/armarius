"""The Creation Worksheet on the desktop, clicked through offscreen: what each
step shows, its table typed in and saved, and the way to In Play and back.

Books cited:
- The experience a character starts with, and the highest Ability it buys:
  Ars Magica Fifth Edition: Definitive Edition, pp. 48 and 49
- The 50 points a Warrior has for Martial Abilities: Definitive Edition, p. 115
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from html import unescape
from pathlib import Path
from typing import Any

import pytest
from gui_kit import (
    WAIT,
    answers,
    app_fixture,  # noqa: F401
    click_rail,
    click_row,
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
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMenu,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from armarius.commands import (
    AbilitySpend,
    Applied,
    Command,
    Desk,
    FinishCreation,
    Put,
    RecordsRead,
    SetCreationXp,
    SwitchRule,
)
from armarius.gui.character_sheet import CharacterSheet
from armarius.gui.form_window import FormWindow
from armarius.gui.notice import Notice
from armarius.gui.settings_window import SettingsWindow
from armarius.gui.step_abilities import AbilitiesTable
from armarius.gui.themes import Palette
from armarius.gui.window import MainWindow
from armarius.gui.worksheet import WorksheetPage
from armarius.records import (
    AbilityXp,
    Character,
    Chosen,
    CreationSpend,
    Grant,
    PersonalityTrait,
    TakenEntry,
)
from armarius.store import SagaReader

LATER = "stage_later_life"

#: Twenty in 1220: 225 xp for Later Life, and no Ability above 5 (DE p. 49).
#: The Virtue is paid for by no Flaw, so one rule is broken.
NOVA = Character(
    id="ch-nova",
    name="Nova",
    type="companion",
    play_state="In Creation",
    year_of_birth=1200,
    intelligence=1,
    abilities=(
        AbilityXp(id="ab_living_language", detail="German", xp=75),
        AbilityXp(id="ab_awareness", xp=15),
    ),
    virtues_and_flaws=(TakenEntry(id="vf_tough"),),
    personality_traits=(PersonalityTrait(name="Brave", score=3),),
    creation_ledger=(
        CreationSpend(
            budget="stage_native_language",
            target="ab_living_language",
            detail="German",
            amount=75,
        ),
        CreationSpend(budget="stage_childhood", target="ab_awareness", amount=10),
        CreationSpend(budget=LATER, target="ab_awareness", amount=5),
    ),
)


def _sheet_of(window: MainWindow, sagas: Path, nova: Character = NOVA) -> Path:
    path = saga(sagas, records=(nova,))
    window.open_saga(path)
    window.open_character("ch-nova")
    return path


def _saved(path: Path) -> Character:
    with SagaReader.open(path) as reader:
        return reader.get(Character, "ch-nova").record


def _worksheet(window: MainWindow) -> WorksheetPage:
    page = window.page()
    assert isinstance(page, WorksheetPage)
    return page


def _step(window: MainWindow) -> QWidget:
    """The step on show."""
    step = _worksheet(window).codex.pages.currentWidget()
    assert step is not None
    return step


def _table(window: MainWindow) -> AbilitiesTable:
    table = _step(window).findChild(AbilitiesTable)
    assert table is not None
    return table


def _type_xp(window: MainWindow, row: str, xp: str) -> None:
    box = _table(window).boxes[row]
    box.setFocus()
    box.selectAll()
    QTest.keyClicks(box, xp)


def _enter_xp(window: MainWindow, row: str, xp: str) -> None:
    _type_xp(window, row, xp)
    QTest.keyClick(_table(window).boxes[row], Qt.Key.Key_Return)
    QApplication.processEvents()


def _elsewhere(window: MainWindow, command: Command) -> None:
    """Have another seat's change saved while the page is open."""
    assert window.saga is not None
    assert isinstance(window.saga.writer.submit(command).result(WAIT), Applied)


def _gives_way(window: MainWindow, path: Path, key: str) -> None:
    """A half-typed edit gives way when another seat changes that same value."""
    _type_xp(window, "ab_swim", "7")
    swim = AbilitySpend(target="ab_swim", amount=20, specialty="diving")
    with SagaReader.open(path) as reader:
        version = reader.get(Character, "ch-nova").version
    _elsewhere(
        window,
        SetCreationXp(
            actor=Desk(),
            read=RecordsRead({"ch-nova": version}),
            character_id="ch-nova",
            budget=key,
            spends=(swim,),
        ),
    )
    QApplication.processEvents()
    assert _table(window).boxes["ab_swim"].value() == 20
    held = {each.id: each for each in _saved(path).abilities}
    assert held["ab_swim"].xp == 20


@pytest.mark.shows("page/character | creation_worksheet (More action)")
@pytest.mark.shows("page/worksheet")
@pytest.mark.shows(
    "page/worksheet | Header: record name, mode, steps done and check tally"
)
@pytest.mark.shows("page/worksheet | Rules broken line with links to the steps")
@pytest.mark.shows("page/worksheet | Step rail with a status mark per step")
@pytest.mark.shows("page/worksheet | Creation Checks section on each step")
@pytest.mark.shows("page/worksheet | Inspector: Next step")
@pytest.mark.shows("tab/worksheet/Concept")
@pytest.mark.shows(
    "tab/worksheet/Concept | Concept facts (Type, House, House benefit, Age)"
)
@pytest.mark.shows("tab/worksheet/Virtues and Flaws")
@pytest.mark.shows(
    "tab/worksheet/Virtues and Flaws | "
    "Virtue and Flaw points, and what is free from the House or tradition"
)
@pytest.mark.shows("tab/worksheet/Virtues and Flaws | Virtues table")
@pytest.mark.shows("tab/worksheet/Virtues and Flaws | Flaws table")
@pytest.mark.shows("tab/worksheet/Characteristics")
@pytest.mark.shows(
    "tab/worksheet/Characteristics | "
    "Each Characteristic's score and cost, with points spent"
)
@pytest.mark.shows("tab/worksheet/Characteristics | Characteristic points meter")
@pytest.mark.shows("tab/worksheet/Characteristics | Edit Characteristics")
@pytest.mark.shows("tab/worksheet/Early Childhood")
@pytest.mark.shows(
    "tab/worksheet/Early Childhood | "
    "Native Language and childhood xp budget with meters"
)
@pytest.mark.shows("tab/worksheet/Early Childhood | Native Language")
@pytest.mark.shows("tab/worksheet/Early Childhood | Experience So Far")
@pytest.mark.shows(
    "tab/worksheet/Early Childhood | Abilities table (xp boxes, scores, Specialty)"
)
@pytest.mark.shows(
    "tab/worksheet/Virtues and Flaws | Inspector: Virtue and Flaw text on the worksheet"
)
def test_the_worksheet_opens_from_the_sheet_and_each_step_is_shown_and_changed(
    window: MainWindow, sagas: Path
):
    path = _sheet_of(window, sagas)
    press_on(window.page(), "Worksheet")
    assert window.crumb_names() == ["Sagas", "Durenmar", "Nova", "Creation Worksheet"]
    page = _worksheet(window)
    header = page.header.findChildren(QLabel)[-1].text()
    assert header.startswith("Creation Worksheet · In Creation · 1 of 6 steps done")
    assert not any(page.codex.rail.item(row).icon().isNull() for row in range(6))
    assert "Virtues and Flaws" in words(page.codex.inspector)[1]  # the next step

    # The broken rule's link leads to its step.
    (broken,) = [
        each for each in page.findChildren(QLabel) if "Rules br" in each.text()
    ]
    assert "Virtues and Flaws (2)" in broken.text()
    broken.linkActivated.emit("Virtues and Flaws")
    assert page.codex.chapters()[page.codex.rail.currentRow()] == "Virtues and Flaws"
    assert {"Virtue points", "1 (allowed 0)", "Flaw points", "Tough", "DE p. 63"} <= {
        *words(_step(window))
    }
    # A check with nothing amiss is its mark and its name.
    met = "</span> Major Personality Flaws"
    assert any(said.endswith(met) for said in words(_step(window)))
    click_row(_step(window), "Tough")
    assert page.codex.inspector.title.text() == "Tough"
    assert "bonus on your Soak score" in page.codex.inspector.body.text()

    click_rail(page.codex, "Concept")
    assert {"Type", "Companion", "Age", "20 (born 1200)"} <= {*words(_step(window))}

    click_rail(page.codex, "Characteristics")
    assert {"Intelligence", "+1 (bought +1, cost +1)", "1 of 7"} <= {
        *words(_step(window))
    }

    def strengthen(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        strength = rows(box)["Strength (Str)"]
        assert isinstance(strength, QLineEdit) and strength.text() == "0"
        typed(box, "Strength (Str)", "4")
        press(box, "Save")
        assert "from -3 to +3" in box.says.text() and box.isVisible()
        typed(box, "Strength (Str)", "2")
        press(box, "Save")

    def renamed(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Language", "Occitan")
        press(box, "Save")

    asked = answers(window, strengthen, renamed)
    press_on(_step(window), "Edit Characteristics")
    assert _saved(path).strength == 2
    # Drawn again, it is at the same step.
    assert "4 of 7" in words(_step(window))

    click_rail(_worksheet(window).codex, "Early Childhood")
    assert {"German (75 xp)", "10 of 45", "Awareness"} <= {*words(_step(window))}
    press_on(_step(window), "Native Language")
    assert "Occitan (75 xp)" in words(_step(window))
    assert asked == ["Edit Characteristics", "Native Language"]


@pytest.mark.shows("page/worksheet | Inspector: details of the row clicked")
@pytest.mark.shows("tab/worksheet/Later Life")
@pytest.mark.shows(
    "tab/worksheet/Later Life | Years, xp, Virtue pools and Ability cap, with meters"
)
@pytest.mark.shows(
    "tab/worksheet/Later Life | Abilities table (xp boxes, scores, Specialty)"
)
@pytest.mark.shows("tab/worksheet/Later Life | Add an Ability…")
@pytest.mark.shows("tab/worksheet/Later Life | Change its xp")
@pytest.mark.shows("tab/worksheet/Later Life | Take it back")
@pytest.mark.shows("tab/worksheet/Later Life | Experience So Far")
@pytest.mark.shows("tab/worksheet/Early Childhood | Add an Ability…")
@pytest.mark.shows("tab/worksheet/Early Childhood | Change its xp")
@pytest.mark.shows("tab/worksheet/Early Childhood | Take it back")
@pytest.mark.parametrize(
    ("title", "key"),
    [("Early Childhood", "stage_childhood"), ("Later Life", LATER)],
    ids=["childhood", "later"],
)
def test_a_steps_table_saves_each_row_as_you_go_and_reverts_on_escape(
    window: MainWindow, sagas: Path, title: str, key: str
):
    path = _sheet_of(window, sagas)
    window.open_worksheet("ch-nova")
    click_rail(_worksheet(window).codex, title)

    def add_swim(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Ability", "ab_swim")
        press(box, "Add")

    refusals: list[list[str]] = []
    asked = answers(window, add_swim, add_swim, lambda box: refusals.append(words(box)))

    # No manual Save or Undo changes buttons exist on the table.
    labels = {b.text().strip() for b in _step(window).findChildren(QPushButton)}
    assert "Save" not in labels and "Undo changes" not in labels

    # Live totals update while typing; Esc restores the saved value.
    click_row(_step(window), "Awareness")
    assert _worksheet(window).codex.inspector.title.text() == "Awareness"
    press_on(_step(window), "Add an Ability…")
    _type_xp(window, "ab_swim", "5")
    left = "215 left" if key == LATER else "30 left"
    assert left in _table(window).points.text()
    assert "0 → 1" in words(_step(window))
    QTest.keyClick(_table(window).boxes["ab_swim"], Qt.Key.Key_Escape)
    assert _table(window).boxes["ab_swim"].value() == 0
    assert _saved(path) == NOVA
    # Leaving the step drops a held 0-xp row without saving it.
    click_rail(_worksheet(window).codex, "Concept")
    click_rail(_worksheet(window).codex, title)
    assert "Swim" not in words(_step(window)) and _saved(path) == NOVA

    # Add Swim again: typing Specialty first holds it until xp > 0 is typed,
    # and survives saving another row (Awareness).
    press_on(_step(window), "Add an Ability…")
    spec = _table(window).specialties["ab_swim"]
    spec.setFocus()
    QTest.keyClicks(spec, "diving")
    QTest.keyClick(spec, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert not refusals and _saved(path) == NOVA

    # Another seat renames Nova (version 1 -> 2): saving Awareness reads
    # version 2 afresh and succeeds since Awareness's baseline still matches.
    renamed = replace(NOVA, name="Nova the Elder")
    read = RecordsRead({"ch-nova": 1})
    _elsewhere(window, Put(actor=Desk(), read=read, record=renamed, words="Renamed."))
    _enter_xp(window, "ab_awareness", "0")
    assert "ab_swim" in _table(window).boxes
    assert _table(window).specialties["ab_swim"].text() == "diving"

    # More than the step has is marked while typing, and may be saved all the same.
    _type_xp(window, "ab_swim", "999")
    assert "✘" in unescape(_table(window).points.text())
    _enter_xp(window, "ab_swim", "5")
    held = {each.id: each for each in _saved(path).abilities}
    assert (held["ab_swim"].xp, held["ab_swim"].specialty) == (5, "diving")
    assert held["ab_awareness"].xp == (10 if key == LATER else 5)
    assert not any("→" in said for said in words(_step(window)))
    with SagaReader.open(path) as reader:
        assert [entry.words for entry in reader.diary()] == ["Renamed."]

    # Concurrent edit to the same value before redraw arrives refuses as stale,
    # explains why, and restores the saved value.
    _check_stale_row_refusal(window, path, key, refusals)
    assert asked == [
        "Add an Ability",
        "Add an Ability",
        "These Changes Weren't Saved",
    ]
    _gives_way(window, path, key)


def _check_stale_row_refusal(
    window: MainWindow, path: Path, key: str, refusals: list[list[str]]
) -> None:
    _type_xp(window, "ab_swim", "12")
    with SagaReader.open(path) as reader:
        version = reader.get(Character, "ch-nova").version
    _elsewhere(
        window,
        SetCreationXp(
            actor=Desk(),
            read=RecordsRead({"ch-nova": version}),
            character_id="ch-nova",
            budget=key,
            spends=(AbilitySpend(target="ab_swim", amount=15, specialty="diving"),),
        ),
    )
    QTest.keyClick(_table(window).boxes["ab_swim"], Qt.Key.Key_Return)
    QApplication.processEvents()
    assert refusals and _table(window).boxes["ab_swim"].value() == 15


@pytest.mark.shows("tab/worksheet/Later Life | Spend (Virtue) xp")
@pytest.mark.shows(
    "tab/worksheet/Later Life | Spends listed under Virtue and free-score headings"
)
def test_what_a_virtue_gives_is_spent_on_a_step_of_its_own(
    window: MainWindow, sagas: Path
):
    virtues = *NOVA.virtues_and_flaws, TakenEntry(id="vf_warrior")
    path = _sheet_of(window, sagas, replace(NOVA, virtues_and_flaws=virtues))
    window.open_worksheet("ch-nova")
    click_rail(_worksheet(window).codex, "Warrior")

    def add_sword(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Ability", "ab_single_weapon")
        press(box, "Add")

    answers(window, add_sword)
    press_on(_step(window), "Add an Ability…")
    _enter_xp(window, "ab_single_weapon", "15")

    spent = _saved(path).creation_ledger[-1]
    assert (spent.budget, spent.target, spent.amount) == (
        "vf_warrior",
        "ab_single_weapon",
        15,
    )
    assert "35 left" in _table(window).points.text()
    assert _table(window).boxes["ab_single_weapon"].text() == "15"


@pytest.mark.shows("tab/worksheet/Virtues and Flaws | Add Virtues…")
def test_virtues_are_ticked_together_and_added_at_once(window: MainWindow, sagas: Path):
    path = _sheet_of(window, sagas)
    window.open_worksheet("ch-nova")
    click_rail(_worksheet(window).codex, "Virtues and Flaws")

    def tick(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        # One they have, and may have only once, isn't offered.
        assert "Tough" not in listed_in(box)
        assert not box.confirm.isEnabled() and box.confirm.text() == "Add 0"
        search = box.findChild(QLineEdit)
        assert search is not None and search.placeholderText() == "Search Virtues…"
        QTest.keyClicks(search, "puissant ability")
        assert [*listed_in(box)] == ["Puissant Ability"]
        # Cancelled, what it asks leaves it unticked.
        for ticked in (Qt.CheckState.Unchecked, Qt.CheckState.Checked):
            listed_in(box)["Puissant Ability"].setCheckState(Qt.CheckState.Checked)
            assert listed_in(box)["Puissant Ability"].checkState() == ticked
        search.clear()
        listed_in(box)["Large"].setCheckState(Qt.CheckState.Checked)
        assert box.confirm.text() == "Add 2"
        said = unescape(box.says.text())
        assert "Puissant Awareness, Large" in said and "3 in Virtues" in said
        assert "✘" in said
        assert _saved(path) == NOVA
        press(box, "Add 2")

    def which(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        press(box, "Tick it")
        assert box.isVisible()
        pick(box, "Ability", "ab_awareness")
        press(box, "Tick it")

    asked = answers(window, tick, lambda box: box.reject(), which)
    press_on(_step(window), "Add Virtues…")
    assert asked == ["Add Virtues", "Puissant Ability", "Puissant Ability"]
    assert [held.id for held in _saved(path).virtues_and_flaws] == [
        "vf_tough",
        "vf_puissant_ability",
        "vf_large",
    ]
    with SagaReader.open(path) as reader:
        assert len(reader.diary()) == 1


def _edits(window: MainWindow) -> list[QPushButton]:
    """Edit…, over the Virtues and then over the Flaws."""
    every = _step(window).findChildren(QPushButton)
    return [each for each in every if each.text().strip() == "Edit…"]


def _deletes(window: MainWindow) -> list[QPushButton]:
    """Delete buttons on the step's headings."""
    every = _step(window).findChildren(QPushButton)
    return [each for each in every if each.text().strip() == "Delete"]


def _menu_items(menu: QMenu) -> list[str]:
    return ["---" if a.isSeparator() else a.text() for a in menu.actions()]


def _has_row_x(window: MainWindow) -> bool:
    return any(b.text() == "×" for b in _step(window).findChildren(QPushButton))


@pytest.mark.shows("tab/worksheet/Virtues and Flaws | Add Flaws…")
@pytest.mark.shows("tab/worksheet/Virtues and Flaws | Edit…")
def test_a_virtue_is_chosen_differently_and_one_taken_off(
    window: MainWindow, sagas: Path
):
    ability = Chosen(blank="ability", value="ab_awareness")
    given = Grant(
        by="vf_sufi",
        by_copy="c",
        choice="story_flaw",
        reason="given by Sufi",
        book="Ars Magica Fifth Edition: Definitive Edition",
        page=111,
    )
    taken = (
        TakenEntry(id="vf_tough", copy_id="a"),
        TakenEntry(id="vf_puissant_ability", copy_id="b", choices=(ability,)),
        TakenEntry(
            id="vf_sufi",
            copy_id="c",
            choices=(Chosen(blank="type", value="social_status"),),
        ),
        TakenEntry(id="vf_primogeniture_lineage", copy_id="d", grant=given),
        # Free, but theirs to take off.
        TakenEntry(id="vf_paid_rights", copy_id="e"),
    )
    path = _sheet_of(window, sagas, replace(NOVA, virtues_and_flaws=taken))
    window.open_worksheet("ch-nova")
    click_rail(_worksheet(window).codex, "Virtues and Flaws")
    assert not _has_row_x(window)

    def another(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Ability", "ab_swim")
        press(box, "OK")

    def supernatural(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Type", "supernatural")
        press(box, "OK")

    def flaw(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        listed_in(box)["Visions"].setCheckState(Qt.CheckState.Checked)
        press(box, "Add 1")

    def of_its_realm(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "Associated with" in rows(box)
        press(box, "Tick it")

    def delete(box: QDialog) -> None:
        press(box, "Delete")

    asked = answers(window, another, supernatural, delete, flaw, of_its_realm)
    _check_virtue_buttons_and_menus(window)

    click_row(_step(window), "Puissant Awareness")
    _edits(window)[0].click()
    QApplication.processEvents()
    click_row(_step(window), "Sufi")
    _edits(window)[0].click()
    QApplication.processEvents()
    click_row(_step(window), "Paid Rights")
    assert _deletes(window)[0].isEnabled()
    click_row(_step(window), "Primogeniture Lineage")
    assert not _deletes(window)[1].isEnabled()
    click_row(_step(window), "Tough")
    _deletes(window)[0].click()
    QApplication.processEvents()
    press_on(_step(window), "Add Flaws…")
    assert asked == [
        "Change Puissant Awareness",
        "Change Sufi",
        "Delete Tough?",
        "Add Flaws",
        "Visions",
    ]
    held = _saved(path).virtues_and_flaws
    assert [(each.id, each.copy_id) for each in held[:4]] == [
        (each.id, each.copy_id) for each in taken[1:]
    ]
    assert [each.id for each in held[4:]] == ["vf_visions"]
    assert held[1].choices == (Chosen(blank="type", value="supernatural"),)
    assert {"Puissant Swim", "Visions"} <= {*words(_step(window))}


def _check_virtue_buttons_and_menus(window: MainWindow) -> None:
    edit, flaws = _edits(window)
    delete_v, delete_f = _deletes(window)
    assert not flaws.isEnabled() and not delete_f.isEnabled()
    assert not edit.isEnabled() and edit.toolTip() == "Choose a row first."
    assert not delete_v.isEnabled() and delete_v.toolTip() == "Choose a row first."
    click_row(_step(window), "Tough")
    assert not edit.isEnabled() and edit.toolTip() == "Not for Tough."
    assert delete_v.isEnabled()
    virtues_view, flaws_view = _step(window).findChildren(QTableView)

    def open_row_menu(view: QTableView, text: str) -> list[str]:
        idx = view.model().match(
            view.model().index(0, 0), Qt.ItemDataRole.DisplayRole, text, 1
        )[0]
        view.customContextMenuRequested.emit(view.visualRect(idx).center())
        menu = QApplication.activePopupWidget()
        assert isinstance(menu, QMenu)
        items = _menu_items(menu)
        menu.close()
        return items

    assert open_row_menu(virtues_view, "Tough") == ["Delete", "---", "Add Virtues…"]
    assert open_row_menu(virtues_view, "Puissant Awareness") == [
        "Edit…",
        "Delete",
        "---",
        "Add Virtues…",
    ]
    # A granted Flaw with no own acts shows only Add Flaws… with no separator.
    assert open_row_menu(flaws_view, "Primogeniture Lineage") == ["Add Flaws…"]


@pytest.mark.shows("tab/worksheet/Early Childhood | Edit…")
@pytest.mark.shows("tab/worksheet/Later Life | Edit…")
def test_an_ability_is_edited_and_deleted_from_its_row(window: MainWindow, sagas: Path):
    def spend(budget: str, target: str, amount: int, detail: str = "") -> CreationSpend:
        return CreationSpend(budget=budget, target=target, detail=detail, amount=amount)

    childhood, lore = "stage_childhood", "ab_area_lore"
    nova = replace(
        NOVA,
        abilities=(*NOVA.abilities, AbilityXp(id=lore, detail="Rhine", xp=20)),
        creation_ledger=(
            *NOVA.creation_ledger,
            spend(childhood, lore, 15, "Rhine"),
            spend(LATER, lore, 5, "Rhine"),
        ),
    )
    path = _sheet_of(window, sagas, nova)
    window.open_worksheet("ch-nova")
    click_rail(_worksheet(window).codex, "Later Life")
    assert not _has_row_x(window)
    (rhine,) = [key for key in _table(window).boxes if "rhine" in key.casefold()]
    _type_xp(window, rhine, "9")

    def rename(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Region", "Danube")
        press(box, "Save")

    def no(box: QDialog) -> None:
        QTest.keyClick(box, Qt.Key.Key_Return)

    def yes(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "Later Life's 9 xp stays." in unescape(box.says.text())
        press(box, "Delete")

    asked = answers(window, rename, no, yes, no)
    click_rail(_worksheet(window).codex, "Early Childhood")
    QApplication.processEvents()
    assert not _has_row_x(window)
    (edit,) = _edits(window)
    (delete,) = _deletes(window)
    assert not edit.isEnabled() and not delete.isEnabled()
    click_row(_step(window), "Awareness")
    assert not edit.isEnabled() and edit.toolTip() == "Not for Awareness."
    assert delete.isEnabled()
    # Native Language can be renamed via Edit… but not deleted from Early Childhood.
    click_row(_step(window), "Living Language: German")
    assert edit.isEnabled() and not delete.isEnabled()
    click_row(_step(window), "Area Lore: Rhine")
    edit.click()
    QApplication.processEvents()
    assert "Area Lore: Danube" in words(_step(window))
    click_rail(_worksheet(window).codex, "Later Life")
    assert "Area Lore: Danube" in words(_step(window))
    assert "9" in [box.text() for box in _table(window).boxes.values()]
    paid = {each.detail for each in _saved(path).creation_ledger}
    assert paid == {"", "German", "Danube"}

    click_rail(_worksheet(window).codex, "Early Childhood")
    _check_ability_menus_and_keys(window, path, lore)
    assert asked == [
        "Edit Area Lore (Rhine)",
        "Delete Area Lore: Danube?",
        "Delete Area Lore: Danube?",
        "Delete Awareness?",
    ]
    held = {each.id: each.xp for each in _saved(path).abilities}
    assert held[lore] == 9


def _check_ability_menus_and_keys(window: MainWindow, path: Path, lore: str) -> None:
    table = _table(window)
    (danube,) = [k for k in table.boxes if "danube" in k.casefold()]
    # Right-clicking the xp spinbox opens the row menu; Specialty keeps Qt's
    # default Cut/Copy/Paste context menu policy.
    spin = table.boxes[danube]
    spin.customContextMenuRequested.emit(spin.rect().center())
    menu = QApplication.activePopupWidget()
    assert isinstance(menu, QMenu)
    assert _menu_items(menu) == ["Edit…", "Delete", "---", "Add an Ability…"]
    menu.close()
    spec = table.specialties[danube]
    assert spec.contextMenuPolicy() == Qt.ContextMenuPolicy.DefaultContextMenu

    # Delete key inside a Specialty box edits text and never deletes the row.
    spec.setFocus()
    QTest.keyClicks(spec, "ab")
    spec.setCursorPosition(0)
    QTest.keyClick(spec, Qt.Key.Key_Delete)
    assert spec.text() == "b"
    QTest.keyClick(spec, Qt.Key.Key_Escape)

    # Real mousePress + processEvents + mouseRelease on heading Delete while a
    # box is dirty saves the edit first and still delivers the Delete click.
    _type_xp(window, danube, "20")
    delete_btn = _deletes(window)[0]
    QTest.mousePress(delete_btn, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    QTest.mouseRelease(delete_btn, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    # First Delete was cancelled by Enter; edited 20 xp is saved on disk.
    assert {a.id: a.xp for a in _saved(path).abilities}[lore] == 29

    # Second Delete via Delete key on the table confirms and refunds Childhood.
    click_row(_step(window), "Area Lore: Danube")
    _table(window).view.setFocus()
    QTest.keyClick(_table(window).view, Qt.Key.Key_Delete)
    QApplication.processEvents()

    # Delete via row context menu action on Awareness (cancelled by Enter).
    click_row(_step(window), "Awareness")
    _table(window).view.setFocus()
    QTest.keyClick(
        _table(window).view, Qt.Key.Key_F10, Qt.KeyboardModifier.ShiftModifier
    )
    menu = QApplication.activePopupWidget()
    assert isinstance(menu, QMenu)
    assert _menu_items(menu) == ["Delete", "---", "Add an Ability…"]
    menu.actions()[0].trigger()
    QApplication.processEvents()


def test_a_tick_let_go_of_after_a_refusal_never_comes_back(
    window: MainWindow, sagas: Path
):
    path = _sheet_of(window, sagas)
    window.open_worksheet("ch-nova")
    click_rail(_worksheet(window).codex, "Virtues and Flaws")
    awareness = Chosen(blank="ability", value="ab_awareness")
    theirs = TakenEntry(id="vf_puissant_ability", choices=(awareness,))

    def save(version: int, **changed: Any) -> None:
        _elsewhere(
            window,
            Put(
                actor=Desk(),
                read=RecordsRead({"ch-nova": version}),
                record=replace(_saved(path), **changed),
                words="Changed.",
            ),
        )

    def which(box: QDialog) -> None:
        pick(box, "Ability", "ab_awareness")
        press(box, "Tick it")

    def tick(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        for name in ("Puissant Ability", "Large"):
            listed_in(box)[name].setCheckState(Qt.CheckState.Checked)
        before = _saved(path).virtues_and_flaws
        save(1, virtues_and_flaws=(*before, theirs))
        press(box, "Add 2")
        assert "Part of your answer for Virtues can't be kept." in box.error.text()
        ticked = Qt.CheckState.Checked
        for version in (2, 3):
            listed = listed_in(box)
            assert box.isVisible() and box.confirm.text() == "Add 1"
            assert listed["Puissant Ability"].checkState() != ticked
            assert listed["Large"].checkState() == ticked
            if version == 2:
                save(version, virtues_and_flaws=before)
                press(box, "Add 1")
        # What is taken from here on would count as gained in the saga.
        finish = FinishCreation(
            actor=Desk(), read=RecordsRead({"ch-nova": 3}), character_id="ch-nova"
        )
        _elsewhere(window, finish)
        press(box, "Add 1")
        listed = box.findChild(QListWidget, "chooseList")
        assert listed is not None and not listed.isEnabled()
        assert not box.confirm.isEnabled()

    answers(window, tick, which)
    press_on(_step(window), "Add Virtues…")
    assert [held.id for held in _saved(path).virtues_and_flaws] == ["vf_tough"]


@pytest.mark.shows("page/character | toggle_mode (More action)")
@pytest.mark.shows("tab/worksheet/Finishing Touches")
@pytest.mark.shows(
    "tab/worksheet/Finishing Touches | Confidence and the review of open checks"
)
@pytest.mark.shows(
    "tab/worksheet/Finishing Touches | Personality Traits and Reputations list"
)
@pytest.mark.shows("tab/worksheet/Finishing Touches | Move to In Play")
def test_they_move_to_in_play_unless_the_saga_holds_them_and_back_when_agreed(
    window: MainWindow, sagas: Path
):
    path = _sheet_of(window, sagas)
    assert window.saga is not None
    writer = window.saga.writer

    def hold(on: bool) -> None:
        rule = SwitchRule(actor=Desk(), key="strict_creation", on=on)
        assert isinstance(writer.submit(rule).result(WAIT), Applied)
        QApplication.processEvents()

    def refused(box: QDialog) -> None:
        assert isinstance(box, Notice)
        assert any("Nova stays In Creation." in said for said in words(box))
        press_ok = [b for b in box.findChildren(QPushButton) if b.text() == "OK"]
        QTest.mouseClick(press_ok[0], Qt.MouseButton.LeftButton)

    def stray(box: QDialog) -> None:
        QTest.keyClick(box, Qt.Key.Key_Return)
        assert not box.isVisible()

    def agree(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        # All its words show.
        assert box.says.height() >= box.says.heightForWidth(box.says.width())
        press(box, "Yes")

    asked = answers(window, refused, stray, _move_anyway, stray, agree)
    window.open_worksheet("ch-nova")
    click_rail(_worksheet(window).codex, "Finishing Touches")
    said = unescape(" ".join(words(_step(window))))
    assert "1, 3 points" in said and "Brave" in said and "+3" in said
    assert "Virtues and Flaws: 2 rules broken" in said

    # Held by a saga that enforces the rules, and told why.
    hold(True)
    press_on(_step(window), "Move to In Play")
    assert asked == ["Nova can't move to In Play yet"]
    assert _saved(path).play_state == "In Creation"

    # Otherwise what is unspent is asked about, a stray Enter leaving them be;
    # then it is done, and their sheet is shown.
    hold(False)
    press_on(_step(window), "Move to In Play")
    assert _saved(path).play_state == "In Creation"
    press_on(_step(window), "Move to In Play")
    assert asked[1:] == ["Move Nova to In Play?"] * 2
    assert _saved(path).play_state == "In Play"
    assert window.crumb_names() == ["Sagas", "Durenmar", "Nova"]

    # Back is asked first: a stray Enter leaves them be.
    press_on(window.page(), "In Play")
    assert _saved(path).play_state == "In Play"
    press_on(window.page(), "In Play")
    assert asked[3] == asked[4] and _saved(path).play_state == "In Creation"
    assert window.crumb_names()[-1] == "Creation Worksheet"


def _ten_abilities_nova() -> tuple[tuple[str, ...], Character]:
    ten = (
        "ab_athletics",
        "ab_awareness",
        "ab_brawl",
        "ab_charm",
        "ab_folk_ken",
        "ab_guile",
        "ab_hunt",
        "ab_ride",
        "ab_stealth",
        "ab_swim",
    )
    nova = replace(
        NOVA,
        abilities=(NOVA.abilities[0], *(AbilityXp(id=ab, xp=5) for ab in ten)),
        creation_ledger=(
            NOVA.creation_ledger[0],
            *(CreationSpend(budget=LATER, target=ab, amount=5) for ab in ten),
        ),
    )
    return ten, nova


def test_tabbing_arrows_and_blank_boxes_save_as_you_go(window: MainWindow, sagas: Path):
    """Leaving unchanged sends nothing; tabbing through ten boxes, adjusting
    with arrows, and clearing a box to blank all save cleanly."""
    ten, nova = _ten_abilities_nova()
    path = _sheet_of(window, sagas, nova)
    window.open_worksheet("ch-nova")
    click_rail(_worksheet(window).codex, "Later Life")

    with SagaReader.open(path) as reader:
        before_counter = reader.change_counter
    box = _table(window).boxes["ab_athletics"]
    box.setFocus()
    QTest.keyClick(box, Qt.Key.Key_Tab)
    QApplication.processEvents()
    with SagaReader.open(path) as reader:
        assert reader.change_counter == before_counter

    for index, ab in enumerate(ten, start=1):
        spin = _table(window).boxes[ab]
        spin.setFocus()
        spin.selectAll()
        QTest.keyClicks(spin, str(5 + index))
        QTest.keyClick(spin, Qt.Key.Key_Tab)
        QApplication.processEvents()
    saved_xp = {a.id: a.xp for a in _saved(path).abilities}
    for index, ab in enumerate(ten, start=1):
        assert saved_xp[ab] == 5 + index

    spin = _table(window).boxes["ab_swim"]
    spin.setFocus()
    QTest.keyClick(spin, Qt.Key.Key_Up)
    assert spin.value() == 16
    QTest.keyClick(spin, Qt.Key.Key_Tab)
    QApplication.processEvents()
    assert {a.id: a.xp for a in _saved(path).abilities}["ab_swim"] == 16

    spin = _table(window).boxes["ab_swim"]
    spin.setFocus()
    spin.selectAll()
    QTest.keyClick(spin, Qt.Key.Key_Backspace)
    assert spin.lineEdit().text() == ""
    QTest.keyClick(spin, Qt.Key.Key_Escape)
    assert spin.value() == 16 and spin.lineEdit().text() == "16"

    spin.selectAll()
    QTest.keyClick(spin, Qt.Key.Key_Backspace)
    QTest.keyClick(spin, Qt.Key.Key_Tab)
    QApplication.processEvents()
    assert "ab_swim" not in {a.id for a in _saved(path).abilities}


def test_redraw_while_typing_help_click_play_and_close_preserve_edits(
    window: MainWindow, sagas: Path
):
    """Another seat's redraw keeps focus, selection, scroll and half-typed
    text; Help, mid-click button press, Move to In Play, and closing the
    window all flush dirty edits cleanly."""
    _, nova = _ten_abilities_nova()
    path = _sheet_of(window, sagas, nova)
    window.open_worksheet("ch-nova")
    click_rail(_worksheet(window).codex, "Later Life")

    window.resize(1100, 560)
    QApplication.processEvents()
    area = _step(window)
    assert isinstance(area, QScrollArea) and area.verticalScrollBar().maximum()
    area.verticalScrollBar().setValue(40)
    typing = _table(window).boxes["ab_awareness"]
    typing.setFocus()
    typing.selectAll()
    QTest.keyClicks(typing, "25")
    typing.lineEdit().setSelection(0, 1)
    with SagaReader.open(path) as reader:
        version = reader.get(Character, "ch-nova").version
    _elsewhere(
        window,
        Put(
            actor=Desk(),
            read=RecordsRead({"ch-nova": version}),
            record=replace(_saved(path), name="Nova Redrawn"),
            words="Renamed.",
        ),
    )
    QApplication.processEvents()
    again = _table(window).boxes["ab_awareness"]
    assert again.value() == 25 and again.hasFocus()
    assert (again.lineEdit().cursorPosition(), again.lineEdit().selectedText()) == (
        1,
        "2",
    )
    assert isinstance(_step(window), QScrollArea)
    assert _step(window).verticalScrollBar().value() == 40

    window.help.open()
    QApplication.processEvents()
    assert _awareness(path) == 25
    window.help.close()
    QApplication.processEvents()

    window.resize(1100, 900)
    QApplication.processEvents()
    _type_xp(window, "ab_awareness", "30")
    asked = answers(window, lambda box: box.reject())
    add_btn = next(
        b
        for b in _step(window).findChildren(QPushButton)
        if b.text() == "Add an Ability…"
    )
    QTest.mousePress(add_btn, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    QTest.mouseRelease(add_btn, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    assert asked == ["Add an Ability"] and _awareness(path) == 30

    _type_xp(window, "ab_awareness", "20")
    titles = _moved(window, _move_anyway)
    assert titles == ["Move Nova Redrawn to In Play?"]
    assert _saved(path).play_state == "In Play" and _awareness(path) == 20

    answers(window, lambda box: press(box, "Yes"))
    press_on(window.page(), "In Play")
    click_rail(_worksheet(window).codex, "Later Life")
    _type_xp(window, "ab_awareness", "35")
    window.close()
    assert _awareness(path) == 35


def _awareness(path: Path) -> int:
    return {each.id: each.xp for each in _saved(path).abilities}["ab_awareness"]


def _moved(window: MainWindow, *drives: Callable[[QDialog], Any]) -> list[str]:
    """Press Move to In Play on the Worksheet: what each box it asks in is
    titled."""
    titles = answers(window, *drives)
    click_rail(_worksheet(window).codex, "Finishing Touches")
    press_on(_step(window), "Move to In Play")
    return titles


def _move_anyway(box: QDialog) -> None:
    assert isinstance(box, FormWindow)
    said = box.says.text()
    assert "Later Life:" in said and "leaves them unspent" in said
    press(box, "Move Anyway")


@pytest.mark.parametrize("dark", [False, True])
def test_a_record_in_creation_is_drawn_on_drafting_vellum(
    window: MainWindow, sagas: Path, dark: bool
):
    window.choose_theme("Flambeau", dark)
    usual, vellum = (window.theme.palette_for(dark, made) for made in (False, True))

    assert usual["background"] != vellum["background"]

    def drawn_on() -> Palette:
        assert window.body.p == window.headpiece.p == window.palette_
        page = window.page()
        if isinstance(page, CharacterSheet | WorksheetPage):
            assert page.p == window.palette_
        return window.body.p

    def agree(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        press(box, "Yes")

    def settings_on_show() -> SettingsWindow:
        [shown] = [s for s in window.findChildren(SettingsWindow) if s.isVisible()]
        return shown

    def pill(of: SettingsWindow) -> QWidget:
        return of.brightness.dark_button if dark else of.brightness.light_button

    answers(window, _move_anyway, agree)
    window.open_saga(saga(sagas, records=(NOVA,)))
    assert drawn_on() == usual
    window.open_character("ch-nova")
    assert drawn_on() == vellum
    window.back()
    assert drawn_on() == usual

    # An open Settings window follows the page. One in use keeps the keyboard
    # where it was.
    window.open_settings()
    assert QTest.qWaitForWindowActive(settings_on_show())
    pill(settings_on_show()).setFocus()
    window.open_character("ch-nova")
    settings = settings_on_show()
    assert settings.p == vellum and QTest.qWaitForWindowActive(settings)
    assert settings.focusWidget() is pill(settings)

    # One that isn't in use is shown without taking the keyboard (which the
    # offscreen platform gives it all the same).
    window.activateWindow()
    assert QTest.qWaitForWindowActive(window)
    window.back()
    settings = settings_on_show()
    assert settings.p == usual
    assert settings.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    settings.close()
    window.open_worksheet("ch-nova")
    assert drawn_on() == vellum

    click_rail(_worksheet(window).codex, "Finishing Touches")
    press_on(_step(window), "Move to In Play")
    assert window.crumb_names()[-1] == "Nova" and drawn_on() == usual
    press_on(window.page(), "In Play")
    assert window.crumb_names()[-1] == "Creation Worksheet" and drawn_on() == vellum


def _wheel(widget: QWidget) -> None:
    """Turn the wheel one notch down over `widget`, as the mouse does."""
    window = widget.window()
    place = widget.mapTo(window, widget.rect().center())
    QTest.wheelEvent(window.windowHandle(), QPointF(place), QPoint(0, -120))
    QApplication.processEvents()


def _caret_stays(window: MainWindow) -> None:
    """Drawn again while a number is typed, the caret and what is selected stay
    as they were."""
    _type_xp(window, "ab_awareness", "15")
    for start, length, caret, selected in (
        (1, 0, 1, ""),
        (0, 1, 1, "1"),
        (2, -1, 1, "5"),
    ):
        typing = _table(window).boxes["ab_awareness"]
        typing.setFocus()
        typing.lineEdit().setSelection(start, length)
        window.redraw_in_place()
        again = _table(window).boxes["ab_awareness"]
        assert again is not typing and again.hasFocus()
        line = again.lineEdit()
        assert (line.cursorPosition(), line.selectedText()) == (caret, selected)
    QTest.keyClick(_table(window).boxes["ab_awareness"], Qt.Key.Key_Escape)


def test_the_wheel_over_a_box_scrolls_the_page_and_changes_nothing(
    window: MainWindow, sagas: Path
):
    _sheet_of(window, sagas)
    window.open_worksheet("ch-nova")
    click_rail(_worksheet(window).codex, "Later Life")
    _caret_stays(window)
    # Any box of the app, not only the table's.
    area, inside = QScrollArea(), QWidget()
    column = QVBoxLayout(inside)
    number, choice, written = QSpinBox(), QComboBox(), QComboBox()
    written.setEditable(True)
    for each in (choice, written):
        each.addItems(["Creo", "Intellego", "Muto"])
    number.setValue(5)
    for each in (number, choice, written):
        column.addWidget(each)
    column.addStretch(1)
    inside.setFixedHeight(2000)
    area.setWidget(inside)
    area.resize(300, 300)
    area.show()
    area.setFocus()
    for box in (number, choice, written):
        area.verticalScrollBar().setValue(0)
        _wheel(box)
        assert area.verticalScrollBar().value() > 0, box
        assert not box.hasFocus()
    assert (number.value(), choice.currentIndex(), written.currentIndex()) == (5, 0, 0)
    # One being typed in is no different, and its keys still change it.
    area.activateWindow()
    for box in (number, choice):
        box.setFocus()
        assert box.hasFocus()
        area.verticalScrollBar().setValue(0)
        _wheel(box)
        assert area.verticalScrollBar().value() > 0, box
    assert (number.value(), choice.currentIndex()) == (5, 0)
    QTest.keyClick(number, Qt.Key.Key_Up)
    QTest.keyClick(choice, Qt.Key.Key_Down)
    assert (number.value(), choice.currentIndex()) == (6, 1)
    area.close()

    window.resize(1100, 560)
    QApplication.processEvents()
    page = _step(window)
    assert isinstance(page, QScrollArea) and page.verticalScrollBar().maximum()
    page.verticalScrollBar().setValue(0)
    box = _table(window).boxes["ab_awareness"]
    _wheel(box)
    assert page.verticalScrollBar().value() > 0
    assert box.value() == 5 and not box.hasFocus()
