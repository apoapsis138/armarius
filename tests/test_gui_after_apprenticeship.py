"""The After Apprenticeship step on the desktop: year picker, carry-over bar,
lab seasons, vis allowance, per-year Before/Score snapshots, Lump-sum years
mode, out-of-range years, and making a magus end to end from New Character to
In Play."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import saga_snapshot
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    button_of,
    buttons_of,
    click_rail,
    click_row,
    listed_in,
    pick,
    press,
    press_on,
    saga,
    sagas_fixture,  # noqa: F401
    typed,
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QListWidget,
    QMenu,
    QSpinBox,
    QTableView,
    QWidget,
)
from test_port_after_apprenticeship import (
    AFTER,
    SEVEN_YEARS,
    VINE,
    _magus,
)

from armarius.commands import (
    Applied,
    DeclareLabSeasons,
    Desk,
    Put,
    RecordsRead,
    SwitchRule,
)
from armarius.gui.character_sheet import CharacterSheet
from armarius.gui.form_window import FormWindow
from armarius.gui.points_strip import PointsBar
from armarius.gui.saga_page import NewCard
from armarius.gui.step_abilities import AbilitiesTable
from armarius.gui.step_lab_years import LabYearsSection, lab_section_key
from armarius.gui.step_years import YearStrip
from armarius.gui.window import MainWindow
from armarius.gui.worksheet import WorksheetPage
from armarius.records import (
    Character,
    CreationSpend,
    LabSeasons,
    RuleChoice,
    SagaInfo,
    TakenEntry,
)
from armarius.store import SagaReader


def _open_after(
    window: MainWindow,
    sagas: Path,
    who: Character,
    *,
    lump_sum: bool = False,
) -> Path:
    info = SagaInfo(
        name="Rabenstein",
        year=1220,
        season="Spring",
        rule_choices=(RuleChoice(key="lump_sum_years", on=True),) if lump_sum else (),
    )
    path = saga(sagas, info=info, records=(who,))
    window.open_saga(path)
    window.open_worksheet(who.id)
    page = window.page()
    assert isinstance(page, WorksheetPage)
    click_rail(page.codex, "After Apprenticeship")
    QApplication.processEvents()
    return path


def _step(window: MainWindow) -> QWidget:
    page = window.page()
    assert isinstance(page, WorksheetPage)
    step = page.codex.pages.currentWidget()
    assert step is not None
    return step


def _table(window: MainWindow) -> AbilitiesTable:
    table = _step(window).findChild(AbilitiesTable)
    assert table is not None
    return table


def _strip(window: MainWindow) -> YearStrip:
    strip = _step(window).findChild(YearStrip)
    assert strip is not None
    return strip


def _view(window: MainWindow, name: str) -> QTableView:
    views = _step(window).findChildren(QTableView)
    (view,) = (each for each in views if each.accessibleName() == name)
    return view


def _art_cell(window: MainWindow, art: str, offset: int) -> str:
    """Cell at `offset` (1=Before, 3=Score) for `art` in the 4-column Arts grid."""
    model = _view(window, "Arts").model()
    stride = 4 if model.columnCount() == 12 else 3
    (cell,) = (
        model.index(row, col + offset)
        for row in range(model.rowCount())
        for col in range(0, model.columnCount(), stride)
        if model.index(row, col).data() == art
    )
    return str(cell.data())


def _type_xp(window: MainWindow, key: str, xp: str) -> None:
    box = _table(window).boxes[key]
    box.setFocus()
    box.selectAll()
    QTest.keyClicks(box, xp)


def _enter_xp(window: MainWindow, key: str, xp: str) -> None:
    _type_xp(window, key, xp)
    QTest.keyClick(_table(window).boxes[key], Qt.Key.Key_Return)
    QApplication.processEvents()


def _enter_spin(spin: QSpinBox, value: str) -> None:
    spin.setFocus()
    spin.selectAll()
    QTest.keyClicks(spin, value)
    QTest.keyClick(spin, Qt.Key.Key_Return)
    QApplication.processEvents()


def _turn_to(window: MainWindow, chapter: str) -> None:
    page = window.page()
    assert isinstance(page, WorksheetPage)
    click_rail(page.codex, chapter)
    QApplication.processEvents()


def _pick_year_row(strip: YearStrip, index: int) -> None:
    """Open the Year drop-down popup and click row `index`."""
    strip.combo.showPopup()
    QApplication.processEvents()
    popup = strip.combo.view()
    cell = popup.model().index(index, 0)
    popup.scrollTo(cell)
    pos = popup.visualRect(cell).center()
    QTest.mouseClick(popup.viewport(), Qt.MouseButton.LeftButton, pos=pos)
    QApplication.processEvents()


def _bars(window: MainWindow) -> list[str]:
    return [bar.said for bar in _step(window).findChildren(PointsBar)]


def _saved(path: Path, cid: str = "ch-tillitus") -> Character:
    with SagaReader.open(path) as reader:
        return reader.get(Character, cid).record


def _diary_count(path: Path) -> int:
    with SagaReader.open(path) as reader:
        return len(reader.diary())


def test_no_years_empty_state_transitions_to_year_mode_when_ages_set(
    window: MainWindow, sagas: Path
) -> None:
    who = _magus(year_of_birth=1195, apprenticed_at=10)  # age 25, just out
    _open_after(window, sagas, who)
    step = _step(window)
    assert step.findChild(YearStrip) is None
    assert step.findChild(AbilitiesTable) is None
    assert _bars(window) == []
    said = " ".join(words(step))
    assert "Concept" in said and "Age" in said

    # Set Age to 28 on Concept -> After Apprenticeship now enters InAYear (3 years).
    page = window.page()
    assert isinstance(page, WorksheetPage)
    click_rail(page.codex, "Concept")
    QApplication.processEvents()

    def set_age(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Age", "28")
        press(box, "Save")

    answers(window, set_age)
    press_on(_step(window), "Edit Age")
    page = window.page()
    assert isinstance(page, WorksheetPage)
    click_rail(page.codex, "After Apprenticeship")
    QApplication.processEvents()
    strip = _strip(window)
    assert len(strip.view.choices) == 3
    assert strip.view.selected_age == 26
    assert _bars(window) == ["30 points left"]

    # Completing the opening year without touching the picker keeps age 26 selected.
    _enter_xp(window, "creo", "30")
    assert _strip(window).view.selected_age == 26
    assert _bars(window) == ["0 points left"]


def _exercise_year3_spells(window: MainWindow, path: Path) -> None:
    spells_key = f"spells:{AFTER}"
    edit_btn = button_of(_step(window), "Edit…", spells_key)
    del_btn = button_of(_step(window), "Delete", spells_key)
    assert not edit_btn.isEnabled() and not del_btn.isEnabled()
    spells_view = _view(window, "Spells")
    click_row(_step(window), "Conjure the Sturdy Vine")
    assert del_btn.isEnabled() and not edit_btn.isEnabled()

    before_spell_del = saga_snapshot(path)
    asked = answers(
        window,
        lambda box: press(box, "Cancel"),
        lambda box: press(box, "Delete"),
    )
    spells_view.setFocus()
    QTest.keyClick(spells_view, Qt.Key.Key_Delete)
    QApplication.processEvents()
    assert saga_snapshot(path) == before_spell_del
    spells_view.setFocus()
    QTest.keyClick(spells_view, Qt.Key.Key_Delete)
    QApplication.processEvents()
    assert asked == ["Delete Conjure the Sturdy Vine?"] * 2
    assert not any(sp.id == VINE for sp in _saved(path).spells)
    assert "No spells taken in this year." in " ".join(words(_step(window)))

    confirm_add = False

    def add_portal(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        listed_in(box)["Pass the Unyielding Portal"].setCheckState(
            Qt.CheckState.Checked
        )
        press(box, "Add 1" if confirm_add else "Cancel")

    before_snap = saga_snapshot(path)
    answers(window, add_portal, add_portal)
    press_on(_step(window), "Add Spells…")
    assert saga_snapshot(path) == before_snap
    confirm_add = True
    press_on(_step(window), "Add Spells…")
    assert _strip(window).view.selected_age == 28
    assert any(
        isinstance(line, CreationSpend)
        and line.budget == AFTER
        and line.target == "spell_pass_the_unyielding_portal"
        and line.age == 28
        for line in _saved(path).creation_ledger
    )


def _exercise_year3_ability_and_spells(window: MainWindow, path: Path) -> None:
    def pick_swim(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Ability", "ab_swim")
        press(box, "Add")

    answers(window, pick_swim)
    press_on(_step(window), "Add an Ability…")
    _enter_xp(window, "ab_swim", "5")
    assert _strip(window).view.selected_age == 28
    assert any(
        isinstance(line, CreationSpend)
        and line.budget == AFTER
        and line.target == "ab_swim"
        and line.age == 28
        for line in _saved(path).creation_ledger
    )

    click_row(_step(window), "Swim")

    def confirm_delete(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "age 28" in box.says.text()
        press(box, "Delete" if confirm_del else "Cancel")

    before_del = saga_snapshot(path)
    confirm_del = False
    answers(window, confirm_delete, confirm_delete)
    button_of(_step(window), "Delete", AFTER).click()
    QApplication.processEvents()
    assert saga_snapshot(path) == before_del
    confirm_del = True
    button_of(_step(window), "Delete", AFTER).click()
    QApplication.processEvents()
    assert not any(
        isinstance(line, CreationSpend) and line.target == "ab_swim"
        for line in _saved(path).creation_ledger
    )
    _exercise_year3_spells(window, path)


@pytest.mark.shows("tab/worksheet/Years past Gauntlet")
@pytest.mark.shows("tab/worksheet/Years past Gauntlet | Arts grid with Before and Add")
@pytest.mark.shows(
    "tab/worksheet/Years past Gauntlet | Experience From These Years (Abilities table)"
)
@pytest.mark.shows("tab/worksheet/Years past Gauntlet | Add an Ability…")
@pytest.mark.shows("tab/worksheet/Years past Gauntlet | Spells table")
@pytest.mark.shows("tab/worksheet/Years past Gauntlet | Add a spell…")
@pytest.mark.shows("tab/worksheet/Years past Gauntlet | Change its xp")
@pytest.mark.shows("tab/worksheet/Years past Gauntlet | Take it back")
def test_year_picker_carry_over_arts_abilities_and_spells(
    window: MainWindow, sagas: Path
) -> None:
    path = _open_after(window, sagas, _magus(after_ledger=SEVEN_YEARS))
    diary_before = _diary_count(path)

    assert _strip(window).view.selected_age == 27
    assert _view(window, "Arts").model().columnCount() == 12
    assert _art_cell(window, "Creo", 1) == "65"
    assert _art_cell(window, "Creo", 3) == "10"

    _strip(window).next_button.click()
    QApplication.processEvents()
    assert _strip(window).view.selected_age == 28
    assert _bars(window) == ["21 points left (12 carried in)"]
    assert _art_cell(window, "Creo", 3) == "10 → 11"

    _type_xp(window, "creo", "35")
    assert _bars(window) == ["✘ 3 points over (12 carried in)"]
    QTest.keyClick(_table(window).boxes["creo"], Qt.Key.Key_Escape)
    assert _bars(window) == ["21 points left (12 carried in)"]

    _enter_xp(window, "creo", "12")
    assert _strip(window).view.selected_age == 28
    assert _bars(window) == ["20 points left (12 carried in)"]
    assert _diary_count(path) == diary_before

    _exercise_year3_ability_and_spells(window, path)
    _strip(window).prev_button.click()
    QApplication.processEvents()
    assert _strip(window).view.selected_age == 27


def _check_lab_redraw_survival(window: MainWindow, path: Path) -> None:
    strip = _strip(window)
    assert strip.lab_spin is not None
    strip.lab_spin.selectAll()
    QTest.keyClicks(strip.lab_spin, "3")
    assert window.saga is not None
    with SagaReader.open(path) as reader:
        stored = reader.get(Character, "ch-tillitus")
    assert isinstance(
        window.saga.writer.submit(
            Put(
                actor=Desk(),
                read=RecordsRead({"ch-tillitus": stored.version}),
                record=replace(stored.record, name="Tillitus the Bold"),
                words="Renamed.",
            )
        ).result(5),
        Applied,
    )
    QApplication.processEvents()
    strip = _strip(window)
    assert strip.lab_spin is not None and strip.lab_spin.value() == 3

    # Raising lab seasons above a newly tightened lab_max is superseded with notice.
    strip.lab_spin.selectAll()
    QTest.keyClicks(strip.lab_spin, "4")
    shrink_notices = answers(window, lambda box: press(box, "OK"))
    with SagaReader.open(path) as reader:
        renamed = reader.get(Character, "ch-tillitus")
    assert isinstance(
        window.saga.writer.submit(
            Put(
                actor=Desk(),
                read=RecordsRead({"ch-tillitus": renamed.version}),
                record=replace(renamed.record, year_of_birth=1192),
                words="Shrank age.",
            )
        ).result(5),
        Applied,
    )
    QApplication.processEvents()
    QApplication.processEvents()
    assert shrink_notices == ["These Changes Weren't Saved"]
    strip = _strip(window)
    assert strip.lab_spin is not None and strip.lab_spin.value() == 2
    assert strip.lab_spin.maximum() == 2
    assert "(−" not in " ".join(words(strip))

    # Restore age 32, type 3, and have another seat save 1 season concurrently.
    with SagaReader.open(path) as reader:
        shrunk = reader.get(Character, "ch-tillitus")
    assert isinstance(
        window.saga.writer.submit(
            Put(
                actor=Desk(),
                read=RecordsRead({"ch-tillitus": shrunk.version}),
                record=replace(shrunk.record, year_of_birth=1188),
                words="Restored age.",
            )
        ).result(5),
        Applied,
    )
    QApplication.processEvents()
    strip = _strip(window)
    assert strip.lab_spin is not None
    strip.lab_spin.selectAll()
    QTest.keyClicks(strip.lab_spin, "3")

    notices = answers(window, lambda box: press(box, "OK"))
    with SagaReader.open(path) as reader:
        after_restore = reader.get(Character, "ch-tillitus").version
    assert isinstance(
        window.saga.writer.submit(
            DeclareLabSeasons(
                actor=Desk(),
                read=RecordsRead({"ch-tillitus": after_restore}),
                character_id="ch-tillitus",
                budget=AFTER,
                age=29,
                seasons=1,
            )
        ).result(5),
        Applied,
    )
    QApplication.processEvents()
    QApplication.processEvents()
    assert notices == ["These Changes Weren't Saved"]
    strip = _strip(window)
    assert strip.lab_spin is not None and strip.lab_spin.value() == 1


@pytest.mark.shows(
    "tab/worksheet/Years past Gauntlet | Years, lab seasons, points and working conditions, with meter"
)
def test_lab_seasons_vis_overspend_and_short_window(
    window: MainWindow, sagas: Path
) -> None:
    path = _open_after(window, sagas, _magus(after_ledger=SEVEN_YEARS))

    _pick_year_row(_strip(window), 3)
    strip = _strip(window)
    assert strip.view.selected_age == 29
    assert strip.lab_spin is not None and strip.lab_spin.value() == 2
    assert strip.vis_label is not None and "15 pawns" in strip.vis_label.text()
    assert "(−20 pts)" in " ".join(words(strip))
    assert _bars(window) == ["31 points left (21 carried in)"]

    # Live typing updates deduction and carry-over bar before save; blanking and
    # retyping the saved value restores both, and Esc reverts a live change.
    strip.lab_spin.setFocus()
    strip.lab_spin.selectAll()
    QTest.keyClick(strip.lab_spin, Qt.Key.Key_Backspace)
    assert "(−20 pts)" not in " ".join(words(strip))
    assert _bars(window) == ["51 points left (21 carried in)"]
    QTest.keyClicks(strip.lab_spin, "2")
    assert "(−20 pts)" in " ".join(words(strip))
    assert _bars(window) == ["31 points left (21 carried in)"]

    strip.lab_spin.selectAll()
    QTest.keyClicks(strip.lab_spin, "3")
    assert "(−30 pts)" in " ".join(words(strip))
    assert _bars(window) == ["21 points left (21 carried in)"]
    QTest.keyClick(strip.lab_spin, Qt.Key.Key_Escape)
    assert strip.lab_spin.value() == 2
    assert "(−20 pts)" in " ".join(words(strip))
    assert _bars(window) == ["31 points left (21 carried in)"]

    _check_lab_redraw_survival(window, path)

    # Changing year flushes the dirty lab box with no Diary entry, then opens Year 5.
    diary_before = _diary_count(path)
    strip = _strip(window)
    assert strip.lab_spin is not None
    strip.lab_spin.setFocus()
    strip.lab_spin.selectAll()
    QTest.keyClicks(strip.lab_spin, "3")
    strip.next_button.click()
    QApplication.processEvents()
    assert _diary_count(path) == diary_before
    assert any(
        isinstance(line, LabSeasons) and line.age == 29 and line.seasons == 3
        for line in _saved(path).creation_ledger
    )
    strip = _strip(window)
    assert strip.view.selected_age == 30
    assert strip.vis_label is not None and "20 pawns" in strip.vis_label.text()
    assert _bars(window)[0].startswith("✘ ")

    window.resize(1366, 620)
    QApplication.processEvents()
    strip = _strip(window)
    assert strip.vis_label is not None
    assert strip.vis_label.text() == "Vis: up to 20 pawns"
    assert "Magic Theory" in strip.vis_label.toolTip()
    assert not strip.points.bars[0].isVisible()


def test_lump_sum_years_and_lab_years_section(window: MainWindow, sagas: Path) -> None:
    _open_after(window, sagas, _magus(after_ledger=SEVEN_YEARS), lump_sum=True)
    assert _step(window).findChild(YearStrip) is None
    assert _bars(window) == ["52 points left"]
    labs = _step(window).findChild(LabYearsSection)
    assert labs is not None and sorted(labs.spinboxes) == [29, 30]
    assert "20 pawns a year" in " ".join(words(labs))

    del_btn = button_of(_step(window), "Delete", lab_section_key(AFTER))
    assert not del_btn.isEnabled()

    # Tab out of the inline lab spinbox saves the change.
    spin_29 = labs.spinboxes[29]
    spin_29.setFocus()
    spin_29.selectAll()
    QTest.keyClicks(spin_29, "1")
    QTest.keyClick(spin_29, Qt.Key.Key_Tab)
    QApplication.processEvents()
    assert _bars(window) == ["62 points left"]

    def add_age_26(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Year", "26")
        typed(box, "Lab seasons", "2")
        press(box, "Add")

    answers(window, add_age_26)
    press_on(_step(window), "Add lab year…")
    labs = _step(window).findChild(LabYearsSection)
    assert labs is not None and sorted(labs.spinboxes) == [26, 29, 30]

    del_btn = button_of(_step(window), "Delete", lab_section_key(AFTER))
    click_row(labs, "Year 5 of 7")
    assert del_btn.isEnabled()
    lab_view = _view(window, "Lab years")
    spot = lab_view.visualRect(lab_view.model().index(2, 0)).center()
    lab_view.customContextMenuRequested.emit(QPoint(spot))
    menu = QApplication.activePopupWidget()
    assert isinstance(menu, QMenu)
    assert [a.text() for a in menu.actions()] == ["Delete", "", "Add lab year…"]
    menu.close()

    answers(window, lambda box: press(box, "Delete"))
    del_btn.click()
    QApplication.processEvents()
    labs = _step(window).findChild(LabYearsSection)
    assert labs is not None and 30 not in labs.spinboxes

    _enter_spin(labs.spinboxes[29], "0")
    labs = _step(window).findChild(LabYearsSection)
    assert labs is not None and sorted(labs.spinboxes) == [26]

    assert window.saga is not None
    assert isinstance(
        window.saga.writer.submit(
            SwitchRule(actor=Desk(), key="lump_sum_years", on=False)
        ).result(5),
        Applied,
    )
    QApplication.processEvents()
    assert _step(window).findChild(YearStrip) is not None


def test_out_of_range_years_and_redcap_apprentice_unaffected(
    window: MainWindow, sagas: Path
) -> None:
    ledger = (
        CreationSpend(budget=AFTER, buys="arts", target="creo", amount=10, age=33),
        CreationSpend(budget=AFTER, buys="arts", target="ignem", amount=5, age=None),
    )
    path = _open_after(
        window, sagas, _magus(year_of_birth=1193, after_ledger=ledger)
    )  # ages 26-27
    strip = _strip(window)
    out_idx = next(i for i, c in enumerate(strip.view.choices) if c.age == 33)
    _pick_year_row(strip, out_idx)

    # Out-of-range year hides Add buttons, disables 0-xp Arts, allows taking Creo back to 0.
    assert "Add an Ability…" not in buttons_of(_step(window))
    assert "Add Spells…" not in buttons_of(_step(window))
    assert not _table(window).boxes["vim"].isEnabled()
    assert _table(window).boxes["creo"].isEnabled()
    _type_xp(window, "creo", "0")
    QTest.keyClick(_table(window).boxes["creo"], Qt.Key.Key_Return)
    QApplication.processEvents()
    assert not any(
        isinstance(line, CreationSpend) and line.age == 33
        for line in _saved(path).creation_ledger
    )

    # Redcap and Apprentice do not get an After Apprenticeship step.
    for cid, vf in (("ch-redcap", "vf_redcap"), ("ch-appr", "vf_apprentice")):
        other = Character(
            id=cid,
            name=cid,
            type="companion",
            play_state="In Creation",
            year_of_birth=1190,
            virtues_and_flaws=(
                TakenEntry(id=vf),
                *((TakenEntry(id="vf_the_gift"),) if vf == "vf_apprentice" else ()),
            ),
        )
        other_dir = sagas / cid
        other_dir.mkdir()
        other_path = saga(other_dir, records=(other,))
        window.open_saga(other_path)
        window.open_worksheet(cid)
        page = window.page()
        assert isinstance(page, WorksheetPage)
        assert "After Apprenticeship" not in page.codex.chapters()


def _add_ability(window: MainWindow, ability_id: str, xp: str) -> None:
    def pick_ab(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Ability", ability_id)
        press(box, "Add")

    answers(window, pick_ab)
    press_on(_step(window), "Add an Ability…")
    _enter_xp(window, ability_id, xp)


def _fill_concept_through_later_life(window: MainWindow) -> None:
    def pick_merinita(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        listed = box.findChild(QListWidget, "chooseList")
        assert listed is not None
        listed.setCurrentItem(listed_in(box)["Merinita"])
        press(box, "Save")

    answers(window, pick_merinita)
    press_on(_step(window), "Edit House")

    def set_appr_age(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Age of Apprenticeship", "10")
        press(box, "Save")

    answers(window, set_appr_age)
    press_on(_step(window), "Edit Age of Apprenticeship")

    _turn_to(window, "Virtues and Flaws")
    for label, name in (("Add Virtues…", "Tough"), ("Add Flaws…", "Small Frame")):

        def tick_one(box: QDialog, item: str = name) -> None:
            assert isinstance(box, FormWindow)
            listed_in(box)[item].setCheckState(Qt.CheckState.Checked)
            press(box, "Add 1")

        answers(window, tick_one)
        press_on(_step(window), label)

    _turn_to(window, "Characteristics")

    def set_chars(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        for name, val in (
            ("Intelligence (Int)", "2"),
            ("Stamina (Sta)", "1"),
            ("Presence (Pre)", "-1"),
        ):
            typed(box, name, val)
        press(box, "Save")

    answers(window, set_chars)
    press_on(_step(window), "Edit Characteristics")

    _turn_to(window, "Early Childhood")

    def set_native(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Language", "German")
        typed(box, "Specialty", "Swabian")
        press(box, "Save")

    answers(window, set_native)
    press_on(_step(window), "Native Language")
    _add_ability(window, "ab_awareness", "45")

    _turn_to(window, "Later Life")
    _add_ability(window, "ab_athletics", "75")


def _fill_apprenticeship_and_after(window: MainWindow) -> None:
    _turn_to(window, "Apprenticeship")
    _enter_xp(window, "creo", "55")
    _enter_xp(window, "ignem", "55")

    def add_latin(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Ability", "ab_dead_language")
        typed(box, "Which one", "Latin")
        press(box, "Add")

    answers(window, add_latin)
    press_on(_step(window), "Add an Ability…")
    _enter_xp(window, "ab_dead_language latin", "50")
    for ab, xp in (
        ("ab_magic_theory", "30"),
        ("ab_parma_magica", "5"),
        ("ab_artes_liberales", "5"),
    ):
        _add_ability(window, ab, xp)

    def add_appr_spells(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        found = listed_in(box)
        found["Palm of Flame"].setCheckState(Qt.CheckState.Checked)
        found["Pilum of Fire"].setCheckState(Qt.CheckState.Checked)
        press(box, "Add 2")

    answers(window, add_appr_spells)
    press_on(_step(window), "Add Spells…")

    _turn_to(window, "After Apprenticeship")
    assert _strip(window).view.selected_age == 26
    assert len(_strip(window).view.choices) == 3
    _enter_xp(window, "creo", "15")

    _strip(window).next_button.click()
    QApplication.processEvents()
    assert _strip(window).view.selected_age == 27
    spin = _strip(window).lab_spin
    assert spin is not None
    _enter_spin(spin, "2")
    _enter_xp(window, "ignem", "10")

    _strip(window).next_button.click()
    QApplication.processEvents()
    assert _strip(window).view.selected_age == 28

    def add_y3_spell(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        listed_in(box)["Arc of Fiery Ribbons"].setCheckState(Qt.CheckState.Checked)
        press(box, "Add 1")

    answers(window, add_y3_spell)
    press_on(_step(window), "Add Spells…")


def test_make_a_magus_from_new_character_to_in_play(
    window: MainWindow, sagas: Path
) -> None:
    """Whole-magus end-to-end GUI walkthrough from New Character to In Play."""
    path = saga(sagas, records=())
    window.open_saga(path)

    def make_new(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Name", "Aldric")
        pick(box, "Type", "magus")
        typed(box, "Age", "28")
        press(box, "Create")

    answers(window, make_new)
    new_card = window.page().findChild(NewCard)
    assert new_card is not None
    new_card.setFocus()
    QTest.keyClick(new_card, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert isinstance(window.page(), CharacterSheet)
    press_on(window.page(), "Worksheet")
    assert isinstance(window.page(), WorksheetPage)

    _fill_concept_through_later_life(window)
    _fill_apprenticeship_and_after(window)

    _turn_to(window, "Finishing Touches")
    answers(window, lambda box: press(box, "Move Anyway"))
    press_on(_step(window), "Move to In Play")
    assert isinstance(window.page(), CharacterSheet)

    with SagaReader.open(path) as reader:
        (stored,) = reader.find(Character)
    aldric = stored.record
    assert aldric.name == "Aldric"
    assert aldric.play_state == "In Play"
    assert aldric.house == "house_merinita"
    assert {a.art: a.xp for a in aldric.arts} == {"creo": 70, "ignem": 65}
    assert {sp.id for sp in aldric.spells} == {
        "spell_palm_of_flame",
        "spell_pilum_of_fire",
        "spell_arc_of_fiery_ribbons",
    }
    assert any(
        isinstance(line, LabSeasons) and line.age == 27 and line.seasons == 2
        for line in aldric.creation_ledger
    )
