"""The desktop worksheet's Abilities table on an xp step: this step's xp
typed beside each Ability, the score and the points line moving as you
type, one Save, Undo changes, and Add an Ability."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from sagas import _sample_saga_with_covenant

from ars_magica_manager import creation, seat, storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import FieldsDialog
from ars_magica_manager.gui.step_abilities import AbilitiesTable
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.gui.worksheet import MeterBar, WorksheetPage
from ars_magica_manager.markup import PROBLEM_GLYPH
from ars_magica_manager.models import Ability, Character, CreationXp


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _open(step: str = "childhood") -> tuple[MainWindow, Character, AbilitiesTable]:
    saga = _sample_saga_with_covenant()
    character = creation.add_character(saga, "Brother Anselm", "companion", "cov1")
    character.background.year_born = saga.current_year - 25
    for at, target, xp, note in (
        ("childhood", "Living Language: German", 75, "native"),
        ("childhood", "Athletics", 15, ""),
    ):
        creation.spend_creation_xp(character, CreationXp(at, target, xp, note))
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_worksheet(character.id)
    page = window.page()
    assert isinstance(page, WorksheetPage)
    page.open_step(step)
    return window, character, _table(window)


def _table(window: MainWindow) -> AbilitiesTable:
    page = window.page()
    assert isinstance(page, WorksheetPage)
    chapter = page.codex.pages.currentWidget()
    assert chapter is not None
    table = chapter.findChild(AbilitiesTable)
    assert table is not None
    return table


def _press(table: AbilitiesTable, words: str) -> None:
    for button in table.findChildren(QPushButton):
        if button.text().strip() == words:
            button.click()
            return
    raise AssertionError(f"No button {words!r}")


def _saved(window: MainWindow, character: Character, step: str) -> list[tuple]:
    saga = window.saga
    assert saga is not None
    found = storage.load_saga(saga.id).character(character.id)
    assert found is not None
    return sorted((x.target, x.xp, x.note) for x in found.creation_xp if x.step == step)


def test_typing_moves_the_score_meters_and_points_line(app: QApplication):
    window, _character, table = _open()
    assert table.columns()[:2] == ["Ability", "Native Language"]
    assert table.box("Athletics").value() == 15
    table.box("Athletics").setValue(45)
    assert table.score_text("Athletics") == "2 → 3"
    assert "Other childhood xp 45 of 45 xp" in table.points.text()
    page = window.page()
    assert isinstance(page, WorksheetPage)
    chapter = page.codex.pages.currentWidget()
    assert chapter is not None
    meters = chapter.findChildren(MeterBar)
    assert any(m.meter.spent == 45 for m in meters)


def test_save_keeps_every_row_at_once(app: QApplication):
    window, character, table = _open()
    table.box("Athletics").setValue(20)
    table.box("Living Language: German").setValue(10)
    _press(table, "Save")
    assert _saved(window, character, "childhood") == [
        ("Athletics", 20, ""),
        ("Living Language: German", 10, ""),
        ("Living Language: German", 75, "native"),
    ]


def test_undo_changes_drops_what_was_typed(app: QApplication):
    window, character, table = _open()
    table.box("Athletics").setValue(30)
    _press(table, "Undo changes")
    table = _table(window)
    assert table.box("Athletics").value() == 15
    assert table.score_text("Athletics") == "2"
    assert _saved(window, character, "childhood")[0] == ("Athletics", 15, "")


def test_add_an_ability_adds_a_row_with_its_specialty(app: QApplication):
    window, character, table = _open()
    asked = answering(window, {"target": "Brawl"})
    _press(table, "Add an Ability…")
    assert isinstance(asked[0], FieldsDialog)
    table = _table(window)
    table.box("Brawl").setValue(15)
    table.specialty_box("Brawl").setText("fists")
    _press(table, "Save")
    assert ("Brawl", 15, "") in _saved(window, character, "childhood")
    saga = storage.load_saga(window.saga.id if window.saga else "")
    found = saga.character(character.id)
    assert found is not None
    brawl = next(a for a in found.abilities if a.name == "Brawl")
    assert brawl.specialty == "fists"


def test_over_budget_is_marked_and_still_saved(app: QApplication):
    window, character, table = _open()
    table.box("Athletics").setValue(60)
    assert PROBLEM_GLYPH in table.points.text()
    _press(table, "Save")
    assert ("Athletics", 60, "") in _saved(window, character, "childhood")


def test_the_table_fits_a_1366_by_768_window(app: QApplication):
    window, _character, _ = _open("later_life")
    window.resize(1366, 768)
    window.show()
    app.processEvents()
    table = _table(window)
    assert table.columns() == [
        "Ability",
        "Child.",
        "Later",
        "Total xp",
        "Score",
        "Specialty",
    ]
    # Every column shows without scrolling sideways, and the boxes are
    # wide enough for three figures.
    assert table.view.horizontalScrollBar().maximum() == 0
    assert table.box("Athletics").width() >= 60
    window.close()


def _magus_with_every_stage(step: str) -> tuple[MainWindow, AbilitiesTable]:
    """A magus with Ability xp from every stage up to Years past Gauntlet,
    on `step` in a 1366 x 768 window."""
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    magus.in_creation = True
    magus.abilities = []
    magus.creation_xp = []
    for at, target, xp, note in (
        ("childhood", "Living Language: German", 75, "native"),
        ("childhood", "Athletics", 5, ""),
        ("later_life", "Athletics", 10, ""),
        ("later_life", "Organization Lore: Order of Hermes", 15, ""),
        ("apprenticeship", "Artes Liberales", 5, ""),
        ("apprenticeship", "Magic Theory", 30, ""),
        ("gauntlet", "Magic Theory", 15, ""),
    ):
        creation.spend_creation_xp(magus, CreationXp(at, target, xp, note))
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_worksheet(magus.id)
    page = window.page()
    assert isinstance(page, WorksheetPage)
    page.open_step(step)
    window.resize(1366, 768)
    window.show()
    QApplication.processEvents()
    return window, _table(window)


@pytest.mark.parametrize("step", ["apprenticeship", "gauntlet"])
def test_every_stage_fits_a_1366_by_768_window(app: QApplication, step: str):
    window, table = _magus_with_every_stage(step)
    assert table.view.horizontalScrollBar().maximum() == 0
    # The Specialty box is wider than with whole stage headings (95 px),
    # and a Specialty shows whole in it.
    box = table.specialty_box("Athletics")
    assert box.width() >= 100
    box.setText("running")
    assert box.fontMetrics().horizontalAdvance("running") < box.width() - 10
    window.close()


def test_short_stage_headings_name_their_stage_in_full(app: QApplication):
    window, table = _magus_with_every_stage("gauntlet")
    assert table.columns()[:5] == ["Ability", "Child.", "Later", "Appr.", "Gauntlet"]
    assert table.column_tips()[1:5] == [
        "Early Childhood",
        "Later Life",
        "Apprenticeship",
        "Years past Gauntlet",
    ]
    window.close()


def test_save_with_nothing_changed_runs_nothing(app: QApplication):
    _window, _character, table = _open()
    ran: list[object] = []
    table.run = ran.append
    _press(table, "Save")
    assert ran == []


def test_an_emptied_specialty_is_cleared_on_save(app: QApplication):
    window, character, table = _open()
    table.specialty_box("Athletics").setText("running")
    _press(table, "Save")
    table = _table(window)
    table.specialty_box("Athletics").setText("")
    _press(table, "Save")
    saga = storage.load_saga(window.saga.id if window.saga else "")
    found = saga.character(character.id)
    assert found is not None
    athletics = next(a for a in found.abilities if a.name == "Athletics")
    assert athletics.specialty is None


def test_a_box_holds_more_than_the_most_typed_if_saved_so(app: QApplication):
    saga = _sample_saga_with_covenant()
    character = creation.add_character(saga, "Brother Anselm", "companion", "cov1")
    creation.spend_creation_xp(
        character, CreationXp("later_life", "Athletics", 1500, "")
    )
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_worksheet(character.id)
    page = window.page()
    assert isinstance(page, WorksheetPage)
    page.open_step("later_life")
    assert _table(window).box("Athletics").value() == 1500


def test_a_row_the_step_cannot_buy_has_its_box_shut(app: QApplication):
    saga = _sample_saga_with_covenant()
    character = creation.add_character(saga, "Brother Anselm", "companion", "cov1")
    character.abilities.append(Ability("Second Sight", "Supernatural", 5))
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_worksheet(character.id)
    page = window.page()
    assert isinstance(page, WorksheetPage)
    page.open_step("childhood")
    table = _table(window)
    assert not table.box("Second Sight").isEnabled()
    assert table.box("Second Sight").toolTip()


def test_a_read_only_seat_types_nothing(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(seat, "read_only", lambda _part="": True)
    _window, _character, table = _open()
    assert table.box("Athletics").isReadOnly()
    assert table.specialty_box("Athletics").isReadOnly()
    assert "Save" not in table.hint.text()


def test_what_was_typed_outlives_a_redraw(app: QApplication):
    window, _character, table = _open()
    table.box("Athletics").setValue(30)
    window.redraw()
    table = _table(window)
    assert table.box("Athletics").value() == 30
    assert table.score_text("Athletics") == "2 → 3"
    _press(table, "Undo changes")
    window.redraw()
    assert _table(window).box("Athletics").value() == 15


def test_the_steps_budget_moves_as_you_type(app: QApplication):
    window, _character, table = _open()
    table.box("Athletics").setValue(45)
    page = window.page()
    assert isinstance(page, WorksheetPage)
    chapter = page.codex.pages.currentWidget()
    assert chapter is not None
    # The budget's own "Other childhood xp" value, not the points line.
    assert "45 of 45" in [label.text() for label in chapter.findChildren(QLabel)]


def test_a_clicked_row_shows_in_the_inspector(app: QApplication):
    window, _character, table = _open()
    table.view.selectRow(0)
    page = window.page()
    assert isinstance(page, WorksheetPage)
    assert "Athletics" in page.codex.inspector.title.text()
