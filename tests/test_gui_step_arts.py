"""The desktop worksheet's Arts grid on a magus's xp steps: each Art's xp
typed in a box in three groups, its Score moving as you type, on Years
past Gauntlet what it had before, all saved with the Abilities at once."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QPushButton
from sagas import _sample_saga_with_covenant

from ars_magica_manager import creation, storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.step_abilities import AbilitiesTable
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.gui.worksheet import MeterBar, WorksheetPage
from ars_magica_manager.models import Character, CreationXp, Saga


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _open(
    step: str, saga_and_character: tuple[Saga, Character] | None = None
) -> tuple[MainWindow, Character]:
    if saga_and_character is None:
        saga = _sample_saga_with_covenant()
        magus = saga.characters[0]
        magus.in_creation = True
        magus.abilities = []
        magus.arts = {}
        magus.creation_xp = []
        for at, target, xp in (
            ("apprenticeship", "Magic Theory", 30),
            ("apprenticeship", "Mentem", 3),
            ("apprenticeship", "Perdo", 1),
        ):
            creation.spend_creation_xp(magus, CreationXp(at, target, xp))
    else:
        saga, magus = saga_and_character
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_worksheet(magus.id)
    page = window.page()
    assert isinstance(page, WorksheetPage)
    page.open_step(step)
    return window, magus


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


def _saved(window: MainWindow, magus: Character, step: str) -> list[tuple]:
    saga = window.saga
    assert saga is not None
    found = storage.load_saga(saga.id).character(magus.id)
    assert found is not None
    return sorted((x.target, x.xp, x.note) for x in found.creation_xp if x.step == step)


def test_apprenticeship_draws_the_arts_in_three_groups(app: QApplication):
    window, _magus = _open("apprenticeship")
    table = _table(window)
    assert table.grid_columns() == [
        "Technique",
        "Xp",
        "Score",
        "Form",
        "Xp",
        "Score",
        "Form",
        "Xp",
        "Score",
    ]
    assert table.art_box("Mentem").value() == 3
    assert table.art_score_text("Mentem") == "2"


def test_typing_an_art_moves_its_score_and_the_xp_bar(app: QApplication):
    window, _magus = _open("apprenticeship")
    table = _table(window)
    table.art_box("Ignem").setValue(15)
    assert table.art_score_text("Ignem") == "0 → 5"
    # 30 + 3 + 1 saved, and Ignem's 15.
    assert _meter(window, "Arts and Abilities").meter.spent == 49


def test_arts_and_abilities_save_at_once(app: QApplication):
    window, magus = _open("apprenticeship")
    table = _table(window)
    table.art_box("Ignem").setValue(10)
    table.box("Magic Theory").setValue(35)
    _press(table, "Save")
    assert _saved(window, magus, "apprenticeship") == [
        ("Ignem", 10, ""),
        ("Magic Theory", 35, ""),
        ("Mentem", 3, ""),
        ("Perdo", 1, ""),
    ]


def test_undo_changes_puts_the_arts_back(app: QApplication):
    window, _magus = _open("apprenticeship")
    table = _table(window)
    table.art_box("Mentem").setValue(20)
    _press(table, "Undo changes")
    table = _table(window)
    assert table.art_box("Mentem").value() == 3


def test_over_budget_on_the_arts_is_marked_and_saved(app: QApplication):
    window, magus = _open("apprenticeship")
    table = _table(window)
    table.art_box("Vim").setValue(400)
    assert _meter(window, "Arts and Abilities").meter.over
    _press(table, "Save")
    assert ("Vim", 400, "") in _saved(window, magus, "apprenticeship")


def test_years_past_gauntlet_shows_before_add_and_score(app: QApplication):
    window, _magus = _open("gauntlet")
    table = _table(window)
    assert table.grid_columns()[:4] == ["Technique", "Before", "Add", "Score"]
    # Before is text, not a box: changed on its own step.
    assert table.art_before_text("Mentem") == "3"
    assert table.art_before_text("Creo") == ""
    assert table.art_box("Mentem").value() == 0


def test_a_top_up_leaves_one_row_per_art(app: QApplication):
    window, magus = _open("gauntlet")
    table = _table(window)
    table.art_box("Mentem").setValue(9)
    _press(table, "Save")
    table = _table(window)
    table.art_box("Mentem").setValue(12)
    _press(table, "Save")
    assert _saved(window, magus, "gauntlet") == [("Mentem", 12, "")]
    table = _table(window)
    assert table.art_before_text("Mentem") == "3"
    assert table.art_box("Mentem").value() == 12


def test_the_grid_takes_the_place_of_the_arts_ledger(app: QApplication):
    window, _magus = _open("gauntlet")
    page = window.page()
    assert isinstance(page, WorksheetPage)
    chapter = page.codex.pages.currentWidget()
    assert chapter is not None
    words = [label.text().lower() for label in chapter.findChildren(QLabel)]
    assert "experience so far" not in words
    assert "arts" in words


def test_a_character_with_no_arts_has_no_grid(app: QApplication):
    saga = _sample_saga_with_covenant()
    companion = creation.add_character(saga, "Brother Anselm", "companion", "cov1")
    window, _ = _open("later_life", (saga, companion))
    assert _table(window).grid is None


def test_a_clicked_art_shows_in_the_inspector(app: QApplication):
    window, _magus = _open("apprenticeship")
    table = _table(window)
    assert table.grid is not None
    model = table.grid.model()
    # Mentem: the third group's third row.
    table.grid.setCurrentIndex(model.index(2, 6))
    page = window.page()
    assert isinstance(page, WorksheetPage)
    assert "Mentem" in page.codex.inspector.title.text()


def test_the_grid_fits_a_1366_by_768_window(app: QApplication):
    window, _magus = _open("gauntlet")
    window.resize(1366, 768)
    window.show()
    app.processEvents()
    table = _table(window)
    assert table.grid is not None
    # Two-figure Befores and a changing Score, the widest the cells get.
    table.art_box("Creo").setValue(60)
    table.art_box("Ignem").setValue(60)
    table.art_box("Vim").setValue(60)
    app.processEvents()
    assert table.grid.horizontalScrollBar().maximum() == 0
    window.close()


def _mentem_from(before: int, add: int, width: int) -> AbilitiesTable:
    """Years past Gauntlet in a window `width` wide, Mentem with `before`
    xp and `add` typed."""
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    magus.in_creation = True
    magus.abilities = []
    magus.arts = {}
    magus.creation_xp = []
    creation.spend_creation_xp(magus, CreationXp("apprenticeship", "Mentem", before))
    window, _ = _open("gauntlet", (saga, magus))
    window.resize(width, 768)
    window.show()
    QApplication.processEvents()
    table = _table(window)
    table.art_box("Mentem").setValue(add)
    QApplication.processEvents()
    return table


def test_a_change_too_wide_for_its_column_shows_the_new_score(app: QApplication):
    # 66 xp is 11, 105 is 14: two figures each side.
    table = _mentem_from(66, 39, 1366)
    assert table.art_score_text("Mentem") == "11 → 14"
    assert table.art_score_shown("Mentem") == ("14", True)
    table.window().close()


def _has_room_for(table: AbilitiesTable, words: str) -> bool:
    """Whether the grid's last Score column is wider than `words` in bold,
    in this platform's fonts."""
    grid = table.grid
    assert grid is not None
    bold = QFont(grid.font())
    bold.setBold(True)
    column = grid.model().columnCount() - 1
    return QFontMetrics(bold).horizontalAdvance(words) + 8 < grid.columnWidth(column)


def test_a_wide_window_shows_the_whole_change(app: QApplication):
    # A window wide enough for the whole change in any platform's fonts.
    table = _mentem_from(66, 39, 1920)
    assert _has_room_for(table, "11 → 14")
    assert table.art_score_shown("Mentem") == ("11 → 14", True)
    table.window().close()


def test_narrowing_the_window_shortens_the_change(app: QApplication):
    table = _mentem_from(66, 39, 1920)
    assert table.art_score_shown("Mentem") == ("11 → 14", True)
    table.window().resize(1366, 768)
    QApplication.processEvents()
    assert table.art_score_shown("Mentem") == ("14", True)
    table.window().close()


def test_a_change_to_three_figures_shows_the_new_score(app: QApplication):
    # 4950 xp is 99, 5050 is 100.
    table = _mentem_from(4950, 100, 1366)
    assert table.art_score_shown("Mentem") == ("100", True)
    table.window().close()


def test_an_art_box_shows_three_figures(app: QApplication):
    window, _magus = _open("gauntlet")
    window.resize(1366, 768)
    window.show()
    app.processEvents()
    box = _table(window).art_box("Creo")
    box.setValue(120)
    app.processEvents()
    line = box.lineEdit()
    # The widest three figures fit beside the arrows.
    assert line.fontMetrics().horizontalAdvance("999") < line.width()
    window.close()


def test_add_and_remove_a_spell_before_saving_the_step(app: QApplication):
    from gui_steps import answering

    window, magus = _open("apprenticeship")
    table = _table(window)
    answering(
        window,
        lambda dialog: dialog.choose(
            next(
                label for label in dialog.shown() if "Wind of Mundane Silence" in label
            )
        ),
        {"level": "10"},
    )
    _press(table, "Add a spell…")
    assert table.spell_view is not None
    table.spell_view.selectRow(0)
    table.art_box("Perdo").setValue(6)
    assert table.spell_view.currentIndex().row() == 0
    assert _meter(window, "Spell levels").meter.left == 110
    assert _saved(window, magus, "apprenticeship_spells") == []
    _press(table, "×")
    assert _meter(window, "Spell levels").meter.left == 120
    window.close()


def _meter(window: MainWindow, label: str) -> MeterBar:
    page = window.page()
    assert isinstance(page, WorksheetPage)
    chapter = page.codex.pages.currentWidget()
    assert chapter is not None
    return next(
        bar for bar in chapter.findChildren(MeterBar) if bar.meter.label == label
    )


@pytest.mark.parametrize("gild", [False, True])
def test_spell_meter_sits_above_spells_and_gild_controls_follow_the_virtue(
    app: QApplication, gild: bool
):
    from ars_magica_manager.models import VirtueFlawInstance

    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    magus.in_creation = True
    if gild:
        magus.virtues_flaws.append(VirtueFlawInstance("vf_gild_trained"))
        creation.spend_creation_xp(
            magus, CreationXp("virtue", "Creo", 7, note="vf_gild_trained:gild")
        )
    creation.learn_creation_spell(
        saga, magus, "apprenticeship_spells", "spell_lamp_without_flame", 10
    )
    window, _ = _open("apprenticeship", (saga, magus))
    table = _table(window)
    bar = _meter(window, "Spell levels")
    assert bar.parentWidget() is table
    layout = table.layout()
    assert layout is not None
    assert layout.indexOf(bar) < layout.indexOf(
        next(w for w in table.findChildren(QLabel) if w.text() == "Spells")
    )
    assert _meter(window, "Arts and Abilities").parentWidget() is not table
    ticks = [box for box in table.findChildren(QCheckBox) if box.text() == "Use gild"]
    assert bool(ticks) == gild
    if gild:
        gild_bar = _meter(window, "(Gild) Trained")
        assert (
            gild_bar.parentWidget()
            is _meter(window, "Arts and Abilities").parentWidget()
        )
        ticks[0].click()
        assert gild_bar.meter.left == 43
        assert bar.meter.left == 120
    window.close()
