"""The desktop Creation Worksheet: opened from the More menu while a record
is In Creation, a step's list spent on and taken back, a step's button,
buying with a covenant's Build Points, and Move to In Play, answered
without showing the dialogs (gui_steps.answering)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, click, section_buttons
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QTableView, QWidget
from sagas import _sample_saga_with_covenant
from support import offer_only

from ars_magica_manager import creation, storage
from ars_magica_manager.forms.worksheet import MARK_GLYPHS
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.editing import Section
from ars_magica_manager.gui.forms import (
    ChooseDialog,
    ConfirmDialog,
    FieldsDialog,
    MenuDrop,
)
from ars_magica_manager.gui.manage import ModeToggle
from ars_magica_manager.gui.pages import RecordHeader
from ars_magica_manager.gui.step_abilities import AbilitiesTable
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.gui.worksheet import (
    MeterBar,
    WorksheetPage,
    budget_view,
    step_mark,
)
from ars_magica_manager.markup import aligned
from ars_magica_manager.models import (
    Character,
    CreationXp,
    Saga,
    ScoredTrait,
    VirtueFlawInstance,
)
from ars_magica_manager.style import fonts
from ars_magica_manager.worksheet_feedback import Meter


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _window(saga) -> MainWindow:
    storage.save_saga(saga)
    return MainWindow(saga_ids=[saga.id])


def _open_worksheet(window: MainWindow) -> None:
    """Click Worksheet beside the record's mode in its header."""
    toggle = window.findChild(ModeToggle)
    assert toggle is not None and toggle.worksheet is not None
    toggle.worksheet.click()


def _worksheet(window: MainWindow) -> WorksheetPage:
    page = window.page()
    assert isinstance(page, WorksheetPage)
    return page


def _choose_row(page: WorksheetPage, title: str, row: int) -> None:
    """Click row `row` of the table in the step titled `title`."""
    buttons = section_buttons(page, title)
    holder = next(iter(buttons.values())).parentWidget()
    section = holder.parentWidget() if holder is not None else None
    assert section is not None
    view = section.findChild(QTableView)
    assert view is not None
    view.selectRow(row)


def _press(page: WorksheetPage, words: str) -> None:
    """Click the button `words` on the step on show."""
    chapter = page.codex.pages.currentWidget()
    assert chapter is not None
    for button in chapter.findChildren(QPushButton):
        if button.text().strip() == words:
            button.click()
            return
    raise AssertionError(f"No button {words!r} on this step")


def _abilities(window: MainWindow) -> AbilitiesTable:
    """The Abilities table on the step on show."""
    chapter = _worksheet(window).codex.pages.currentWidget()
    assert chapter is not None
    table = chapter.findChild(AbilitiesTable)
    assert table is not None
    return table


def _press_in(table: AbilitiesTable, words: str) -> None:
    """Click the table's button `words`."""
    for button in table.findChildren(QPushButton):
        if button.text().strip() == words:
            button.click()
            return
    raise AssertionError(f"No button {words!r} under the table")


def _new_companion(saga):
    character = creation.add_character(saga, "Brother Anselm", "companion", "cov1")
    character.background.year_born = saga.current_year - 25
    return character


def test_the_worksheet_spends_childhood_xp_and_takes_it_back(app):
    saga = _sample_saga_with_covenant()
    character = _new_companion(saga)
    window = _window(saga)
    window.show_character(character.id)
    _open_worksheet(window)
    page = _worksheet(window)
    assert window.crumb_names()[-2:] == ["Brother Anselm", "Creation Worksheet"]
    assert page.chapters() == [
        "Concept",
        "Virtues and Flaws",
        "Characteristics",
        "Early Childhood",
        "Later Life",
        "Equipment",
        "Review Interests",
        "Finishing Touches",
    ]
    page.open_step("childhood")
    asked = answering(window, {"language": "German"})
    _press(page, "Native Language")
    assert isinstance(asked[0], FieldsDialog)
    # The step's Abilities are typed in its table, and saved together.
    answering(window, {"target": "Brawl"})
    _press_in(_abilities(window), "Add an Ability…")
    _abilities(window).box("Brawl").setValue(15)
    _press_in(_abilities(window), "Save")
    saved = storage.load_saga(saga.id).character(character.id)
    assert saved is not None
    assert [(x.step, x.target, x.xp) for x in saved.creation_xp] == [
        ("childhood", "Living Language: German", 75),
        ("childhood", "Brawl", 15),
    ]
    page = _worksheet(window)
    # The window stays on the step it was on.
    assert page.codex.rail.currentRow() == 3
    _abilities(window).box("Brawl").setValue(0)
    _press_in(_abilities(window), "Save")
    saved = storage.load_saga(saga.id).character(character.id)
    assert saved is not None
    assert [x.target for x in saved.creation_xp] == ["Living Language: German"]


def test_finishing_touches_deletes_the_chosen_reputation(app):
    saga = _sample_saga_with_covenant()
    character = _new_companion(saga)
    character.personality_traits += [ScoredTrait("Brave", 2), ScoredTrait("Loyal", 1)]
    character.reputations += [ScoredTrait("Honest Merchant", 1, type="Local")]
    window = _window(saga)
    window.open_worksheet(character.id)
    page = _worksheet(window)
    page.open_step("finish")
    # Rows: Personality Traits, Brave, Loyal, Reputations, Honest Merchant.
    _choose_row(page, "Finishing Touches", 4)
    assert page.codex.inspector.title.text() == "Honest Merchant: +1"
    asked = answering(window, True)
    section_buttons(page, "Finishing Touches")["Delete"].click()
    assert isinstance(asked[0], ConfirmDialog)
    saved = storage.load_saga(saga.id).character(character.id)
    assert saved is not None
    assert saved.reputations == []
    assert [t.name for t in saved.personality_traits] == ["Brave", "Loyal"]


def test_finishing_touches_edits_the_chosen_trait(app):
    saga = _sample_saga_with_covenant()
    character = _new_companion(saga)
    character.personality_traits += [ScoredTrait("Brave", 2), ScoredTrait("Loyal", 1)]
    window = _window(saga)
    window.open_worksheet(character.id)
    page = _worksheet(window)
    page.open_step("finish")
    _choose_row(page, "Finishing Touches", 2)
    asked = answering(window, {"score": "3"})
    section_buttons(page, "Finishing Touches")["Edit"].click()
    assert isinstance(asked[0], FieldsDialog)
    saved = storage.load_saga(saga.id).character(character.id)
    assert saved is not None
    assert [(t.name, t.score) for t in saved.personality_traits] == [
        ("Brave", 2),
        ("Loyal", 3),
    ]


def _titled(widget: QWidget, words: str) -> bool:
    return any(label.text() == words for label in widget.findChildren(QLabel))


def test_each_step_is_drawn_with_the_sheets_own_pieces(app):
    saga = _sample_saga_with_covenant()
    character = _new_companion(saga)
    window = _window(saga)
    window.resize(1366, 768)
    window.show()
    window.open_worksheet(character.id)
    page = _worksheet(window)
    steps = [step.title for step in page.steps]
    rail = page.codex.rail
    for row, title in enumerate(steps):
        item = rail.item(row)
        # One marker, the step's state as the row's icon; the label is the
        # step's whole title, never cut short at 1366x768.
        assert item.text() == title
        assert not item.icon().isNull()
        assert item.toolTip() == ""
        chapter = page.codex.chapter(row)
        sections = chapter.findChildren(Section)
        assert any(_titled(box, title) for box in sections), title
        assert any(_titled(box, "Creation Checks") for box in sections), title
        assert not _titled(chapter, "This Step")
    # A step's own buttons sit beside its heading, as a sheet section's do.
    assert "Edit Year Born" in section_buttons(page, "Concept")
    assert "Move to In Play" in section_buttons(page, "Finishing Touches")
    # Its budget is the sheet's field rows: small-caps labels in the book
    # face, not "Age:" in the UI face.
    concept = page.codex.chapter(0)
    labels = [label for label in concept.findChildren(QLabel) if label.text() == "Age"]
    assert labels
    font = labels[0].font()
    assert font.family() == fonts.SERIF
    assert font.capitalization() == QFont.Capitalization.SmallCaps
    assert not [
        label for label in concept.findChildren(QLabel) if label.text() == "Age:"
    ]
    # The page's header goes compact on a short window, as a record's does.
    assert isinstance(page.header, RecordHeader)
    assert page.header.compact


@pytest.mark.parametrize("status", list(MARK_GLYPHS))
def test_a_steps_rail_mark_is_drawn_in_its_states_colour(app, status):
    p = SCRIPTORUM
    # Drawn at twice the rail's 20 px; its most solid pixel is the ink.
    image = step_mark(status, p).pixmap(40, 40).toImage()
    ink = max(
        (
            image.pixelColor(x, y)
            for x in range(image.width())
            for y in range(image.height())
        ),
        key=QColor.alpha,
    )
    want = QColor(p[MARK_GLYPHS[status][1]])
    assert ink.alpha() > 128
    assert abs(ink.red() - want.red()) <= 8
    assert abs(ink.green() - want.green()) <= 8
    assert abs(ink.blue() - want.blue()) <= 8


def test_a_steps_meters_are_labelled_as_its_fields_are(app):
    meter = MeterBar(Meter("Native Language", 0, 75), SCRIPTORUM)
    font = meter.label_font()
    assert font.family() == fonts.SERIF
    assert font.capitalization() == QFont.Capitalization.SmallCaps


def test_a_meters_empty_track_is_drawn_in_the_track_colour(app):
    meter = MeterBar(Meter("Native Language", 0, 75), SCRIPTORUM)
    meter.resize(600, MeterBar.HEIGHT)
    image = meter.grab().toImage()
    # The track starts after the label's 180 pixels (30% of 600).
    ink = image.pixelColor(300, MeterBar.HEIGHT // 2)
    want = QColor(SCRIPTORUM["track"])
    assert abs(ink.red() - want.red()) <= 4
    assert abs(ink.green() - want.green()) <= 4
    assert abs(ink.blue() - want.blue()) <= 4


def test_a_budgets_field_values_keep_their_bold(app):
    view = budget_view(
        aligned([("Points", "[b]3 spent, 4 left[/]"), ("Age", "25")]), SCRIPTORUM
    )
    total = next(
        label for label in view.findChildren(QLabel) if "3 spent" in label.text()
    )
    assert "font-weight:700" in total.text() or total.font().bold()
    age = next(label for label in view.findChildren(QLabel) if label.text() == "25")
    assert not age.font().bold()


def test_a_rows_verbs_are_greyed_out_where_they_cant_act(app):
    saga = _sample_saga_with_covenant()
    character = _new_companion(saga)
    character.virtues_flaws = []
    window = _window(saga)
    window.open_worksheet(character.id)
    page = _worksheet(window)
    page.open_step("childhood")
    answering(window, {"language": "German"})
    _press(page, "Native Language")
    page = _worksheet(window)
    # The only row there is is the one they act on.
    assert section_buttons(page, "Early Childhood")["Change its xp"].isEnabled()
    # The Virtues step has no Edit: its rows are only removed.
    page.open_step("virtues_flaws")
    for title in ("Virtues", "Flaws"):
        assert "Edit" not in section_buttons(page, title)


def test_worksheet_chooser_ticks_two_virtues_and_keeps_their_choices(app):
    saga = _sample_saga_with_covenant()
    character = _new_companion(saga)
    character.virtues_flaws = []
    window = _window(saga)
    window.open_worksheet(character.id)
    page = _worksheet(window)
    page.open_step("virtues_flaws")

    def tick_two(dialog: ChooseDialog) -> None:
        for word in ("Educated", "Tough"):
            dialog.search.setText(word)
            dialog.choose(
                next(label for label in dialog.shown() if label.startswith(word))
            )
            dialog.list.currentItem().setCheckState(Qt.CheckState.Checked)
        assert dialog.save.text() == "Add 2"
        assert any(
            "Virtue points balance Flaw points" in label.text()
            for label in dialog.findChildren(QLabel)
        )
        dialog.save.click()

    asked = answering(window, tick_two, {"school": "cathedral school"})
    _press(page, "Add Virtues…")
    assert isinstance(asked[1], FieldsDialog)
    saved = storage.load_saga(saga.id).character(character.id)
    assert saved is not None
    assert [vf.vf_id for vf in saved.virtues_flaws] == ["vf_educated", "vf_tough"]
    assert saved.virtues_flaws[0].params == {"school": "cathedral school"}


def test_worksheet_has_two_tables_and_warns_about_xp_on_removal(app):
    saga = _sample_saga_with_covenant()
    character = _new_companion(saga)
    character.virtues_flaws = [VirtueFlawInstance("vf_second_sight")]
    creation.spend_creation_xp(character, CreationXp("later_life", "Second Sight", 10))
    window = _window(saga)
    window.open_worksheet(character.id)
    page = _worksheet(window)
    page.open_step("virtues_flaws")
    assert "Add Virtues…" in section_buttons(page, "Virtues")
    assert "Add Flaws…" in section_buttons(page, "Flaws")
    asked = answering(window, True)
    remove = next(
        button
        for button in page.findChildren(QPushButton)
        if button.accessibleName() == "Remove Second Sight"
    )
    remove.click()
    assert isinstance(asked[0], ConfirmDialog)
    assert any("10 xp" in label.text() for label in asked[0].findChildren(QLabel))
    saved = storage.load_saga(saga.id).character(character.id)
    assert saved is not None and not saved.virtues_flaws
    assert creation.target_xp(saved, "Second Sight") == 10


def _vf_table(page: WorksheetPage, title: str) -> QTableView:
    return next(
        view for view in page.findChildren(QTableView) if view.accessibleName() == title
    )


def test_worksheet_edits_a_virtues_detail_from_its_title_line(app):
    saga = _sample_saga_with_covenant()
    character = _new_companion(saga)
    character.virtues_flaws = [
        VirtueFlawInstance("vf_tough"),
        VirtueFlawInstance("vf_educated", {"school": "cathedral school"}),
    ]
    window = _window(saga)
    window.open_worksheet(character.id)
    page = _worksheet(window)
    page.open_step("virtues_flaws")
    edit = section_buttons(page, "Virtues")["Edit…"]
    assert not edit.isEnabled()
    _vf_table(page, "Virtues").selectRow(0)
    assert not edit.isEnabled()
    _vf_table(page, "Virtues").selectRow(1)
    assert edit.isEnabled()
    asked = answering(window, None)
    click(edit)
    assert isinstance(asked[0], FieldsDialog)
    unchanged = storage.load_saga(saga.id).character(character.id)
    assert unchanged is not None
    assert unchanged.virtues_flaws[1].params == {"school": "cathedral school"}
    answering(window, {"school": "monastic school"})
    click(section_buttons(_worksheet(window), "Virtues")["Edit…"])
    saved = storage.load_saga(saga.id).character(character.id)
    assert saved is not None
    assert saved.virtues_flaws[1].params == {"school": "monastic school"}


def test_double_clicking_a_flaw_row_edits_it_and_not_the_virtues_row(app):
    saga = _sample_saga_with_covenant()
    character = _new_companion(saga)
    character.virtues_flaws = [
        VirtueFlawInstance("vf_educated", {"school": "cathedral school"}),
        VirtueFlawInstance("vf_ambitious", {"detail": "a bishopric"}),
    ]
    window = _window(saga)
    window.open_worksheet(character.id)
    page = _worksheet(window)
    page.open_step("virtues_flaws")
    _vf_table(page, "Virtues").selectRow(0)
    flaws = _vf_table(page, "Flaws")
    asked = answering(window, {"detail": "a seat on the council"})
    flaws.doubleClicked.emit(flaws.model().index(0, 0))
    assert isinstance(asked[0], FieldsDialog)
    saved = storage.load_saga(saga.id).character(character.id)
    assert saved is not None
    assert saved.virtues_flaws[0].params == {"school": "cathedral school"}
    assert saved.virtues_flaws[1].params == {"detail": "a seat on the council"}


def test_choosing_a_virtue_takes_the_choice_from_the_flaws_table(app):
    saga = _sample_saga_with_covenant()
    character = _new_companion(saga)
    character.virtues_flaws = [
        VirtueFlawInstance("vf_tough"),
        VirtueFlawInstance("vf_educated", {"school": "cathedral school"}),
        VirtueFlawInstance("vf_ambitious", {"detail": "a bishopric"}),
        VirtueFlawInstance("vf_ambitious", {"detail": "a crown"}),
    ]
    window = _window(saga)
    window.open_worksheet(character.id)
    page = _worksheet(window)
    page.open_step("virtues_flaws")
    edit_flaw = section_buttons(page, "Flaws")["Edit…"]
    _vf_table(page, "Flaws").selectRow(1)
    assert edit_flaw.isEnabled()
    _vf_table(page, "Virtues").selectRow(0)
    assert not edit_flaw.isEnabled()
    _vf_table(page, "Flaws").selectRow(1)
    assert edit_flaw.isEnabled()


def test_batch_keeps_the_chooser_open_when_a_required_pick_is_unticked(app):
    saga = _sample_saga_with_covenant()
    character = _new_companion(saga)
    character.characteristics.strength = 2
    character.characteristics.stamina = 3
    window = _window(saga)
    window.open_worksheet(character.id)
    page = _worksheet(window)
    page.open_step("virtues_flaws")

    def tick(dialog: ChooseDialog, words: str, state: Qt.CheckState) -> None:
        dialog.search.setText(words)
        dialog.choose(
            next(label for label in dialog.shown() if label.startswith(words))
        )
        dialog.list.currentItem().setCheckState(state)

    def try_batch(dialog: ChooseDialog) -> None:
        tick(dialog, "Giant Blood", Qt.CheckState.Checked)
        tick(dialog, "Great (Characteristic)", Qt.CheckState.Checked)
        assert dialog.save.text() == "Add 2" and dialog.save.isEnabled()
        dialog.repeat.click()
        assert dialog.save.text() == "Add 3" and dialog.save.isEnabled()
        tick(dialog, "Giant Blood", Qt.CheckState.Unchecked)
        assert dialog.save.text() == "Add 2" and not dialog.save.isEnabled()
        assert any(
            "needs Strength at +3" in label.text()
            for label in dialog.findChildren(QLabel)
        )
        dialog.reject()

    asked = answering(
        window, try_batch, {"characteristic": "strength"}, {"characteristic": "stamina"}
    )
    _press(page, "Add Virtues…")
    assert len(asked) == 3
    saved = storage.load_saga(saga.id).character(character.id)
    assert saved is not None and saved.virtues_flaws == character.virtues_flaws


def test_worksheet_can_add_a_grogs_flaws_with_advice_and_a_broken_limit(app):
    saga = _sample_saga_with_covenant()
    grog = _new_companion(saga)
    grog.type = "grog"
    grog.virtues_flaws = []
    window = _window(saga)
    window.open_worksheet(grog.id)
    page = _worksheet(window)
    page.open_step("virtues_flaws")

    def tick_flaws(dialog: ChooseDialog) -> None:
        for word in ("Mentor", "Clumsy", "Overconfident", "Weak Characteristics"):
            dialog.search.setText(word)
            dialog.choose(
                next(label for label in dialog.shown() if label.startswith(word))
            )
            dialog.list.currentItem().setCheckState(Qt.CheckState.Checked)
        assert dialog.save.text() == "Add 4"
        footer = next(
            label.text()
            for label in dialog.findChildren(QLabel)
            if "A grog should have no Story Flaws" in label.text()
        )
        assert "☞" in footer and "✘" in footer and "At most 3 Flaw points" in footer

    answering(window, tick_flaws, {})
    _press(page, "Add Flaws…")
    saved = storage.load_saga(saga.id).character(grog.id)
    assert saved is not None
    assert len(saved.virtues_flaws) == 4


def test_free_house_virtue_fits_the_worksheet_with_no_remove_button(app):
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    magus.in_creation = True
    magus.hermetic.house = "house_flambeau"
    magus.virtues_flaws = [VirtueFlawInstance("vf_puissant_art", {"art": "ignem"})]
    window = _window(saga)
    window.resize(1366, 768)
    window.show()
    window.open_worksheet(magus.id)
    page = _worksheet(window)
    page.open_step("virtues_flaws")
    QApplication.processEvents()
    table = next(
        v for v in page.findChildren(QTableView) if v.accessibleName() == "Virtues"
    )
    model = table.model()
    assert model.index(0, 0).data() == "Puissant Ignem"
    assert model.index(0, 3).data() == "free"
    assert table.indexWidget(model.index(0, 4)) is None
    assert table.horizontalScrollBar().maximum() == 0


def test_a_new_covenant_buys_a_vis_source_with_its_build_points(app):
    saga = _sample_saga_with_covenant()
    covenant = saga.covenants[0]
    covenant.in_creation = True
    window = _window(saga)
    window.open_worksheet(covenant.id)
    page = _worksheet(window)
    page.open_step("build_points")
    asked = answering(
        window,
        "A vis source",
        {
            "name": "The Singing Spring",
            "art": "Aquam",
            "season": "Spring",
            "pawns": "4",
        },
    )
    buy = section_buttons(page, "Resources")["Buy something"]
    click(buy)
    # A menu, dropped from the button.
    assert isinstance(asked[0], MenuDrop) and asked[0].anchor is buy
    saved = storage.load_saga(saga.id).covenant(covenant.id)
    assert saved is not None
    assert "The Singing Spring" in [p.name for p in saved.possessions]


def test_move_to_in_play_leaves_the_worksheet_for_the_record(app):
    saga = _sample_saga_with_covenant()
    character = _new_companion(saga)
    window = _window(saga)
    window.open_worksheet(character.id)
    page = _worksheet(window)
    page.open_step("finish")
    asked = answering(window, True)
    _press(page, "Move to In Play")
    # The question is titled with the record's name, lists what isn't
    # done yet apart from any rule broken, and the move is its emphasised
    # answer.
    question = asked[0]
    assert isinstance(question, ConfirmDialog)
    assert question.windowTitle() == f"Move {character.name} to In Play?"
    assert "Not yet done (fine)" in question.question
    assert question.save.isDefault() and not question.cancel.isDefault()
    saved = storage.load_saga(saga.id).character(character.id)
    assert saved is not None and not saved.in_creation
    assert isinstance(window.page(), CharacterSheet)


def test_a_companion_joins_a_tradition_and_gains_its_training_step(app):
    saga = _sample_saga_with_covenant()
    offer_only(saga, "trad_vitkir")
    character = _new_companion(saga)
    character.virtues_flaws.append(VirtueFlawInstance("vf_the_gift"))
    window = _window(saga)
    window.show_character(character.id)
    _open_worksheet(window)
    page = _worksheet(window)
    asked = answering(window, "Vitkir")
    _press(page, "Choose tradition")
    assert isinstance(asked[0], ChooseDialog)
    page = _worksheet(window)
    assert "Tradition Training" in page.chapters()
    page.open_step("training")
    _press(page, "Open the Arts")
    saved = storage.load_saga(saga.id).character(character.id)
    assert saved is not None
    assert saved.traditions == ["trad_vitkir"]
    assert "Fehu" in {a.name for a in saved.abilities}


def test_an_ex_miscellanea_magus_adds_the_house_virtues_in_one_form(app):
    saga = _sample_saga_with_covenant()
    magus = creation.add_character(saga, "Ailith", "magus", "cov1")
    magus.background.year_born = saga.current_year - 25
    magus.hermetic.house = "house_ex_miscellanea"
    magus.virtues_flaws += [
        VirtueFlawInstance("vf_the_gift"),
        VirtueFlawInstance("vf_hermetic_magus"),
    ]
    window = _window(saga)
    window.show_character(magus.id)
    _open_worksheet(window)
    picks = {
        "minor_virtue": VirtueFlawInstance("vf_hermetic_prestige"),
        "major_virtue": VirtueFlawInstance("vf_entrancement"),
        "major_flaw": VirtueFlawInstance("vf_necessary_condition"),
    }
    asked = answering(window, picks)
    _press(_worksheet(window), "Add the House Virtues")
    (form,) = asked
    assert isinstance(form, FieldsDialog)
    assert form.windowTitle() == "Add the House Virtues"
    saved = storage.load_saga(saga.id).character(magus.id)
    assert saved is not None
    assert {vf.vf_id for vf in saved.virtues_flaws} >= {
        "vf_hermetic_prestige",
        "vf_entrancement",
        "vf_necessary_condition",
    }


def test_the_tradition_picker_shows_what_joining_adds_and_suggests(app):
    saga = _sample_saga_with_covenant()
    offer_only(saga, "trad_bouda")
    character = _new_companion(saga)
    window = _window(saga)
    window.show_character(character.id)
    _open_worksheet(window)
    shown: list[str] = []

    def look(picker: ChooseDialog) -> None:
        picker.choose("Bouda (folk witches)")
        shown.append(picker.details.text())

    answering(window, look)
    _press(_worksheet(window), "Choose tradition")
    (details,) = shown
    assert "Joining adds" in details and "Folk Witch" in details
    assert "Suggested" in details and "Skinchanger" in details


def test_a_companions_tradition_pickers_leave_out_house_criamon(app):
    saga = _sample_saga_with_covenant()
    offer_only(saga, "trad_vitkir", "trad_criamon_mysteries")
    character = _new_companion(saga)
    window = _window(saga)
    window.show_character(character.id)
    sheet = window.page()
    assert isinstance(sheet, CharacterSheet)
    sheet.codex.open_chapter("Abilities")
    asked = answering(window, None)
    section_buttons(sheet, "Abilities")["Traditions"].click()
    (form,) = asked
    assert isinstance(form, FieldsDialog)
    assert "tradition-trad_vitkir" in form.inputs
    assert "tradition-trad_criamon_mysteries" not in form.inputs

    _open_worksheet(window)
    asked = answering(window, "Vitkir")
    _press(_worksheet(window), "Choose tradition")
    (picker,) = asked
    assert isinstance(picker, ChooseDialog)
    assert [choice.label for choice in picker.choices] == ["Vitkir"]


def _faerie_doctor(saga: Saga) -> Character:
    character = _new_companion(saga)
    character.traditions = ["trad_faerie_doctors"]
    character.virtues_flaws += [
        VirtueFlawInstance("vf_wise_one"),
        VirtueFlawInstance("vf_dutybound"),
    ]
    storage.save_saga(saga)
    return character


def test_a_companion_leaves_a_tradition_through_no_tradition(app):
    saga = _sample_saga_with_covenant()
    offer_only(saga, "trad_vitkir")
    character = _faerie_doctor(saga)
    window = _window(saga)
    window.show_character(character.id)
    _open_worksheet(window)
    asked = answering(window, "(no tradition)", {"leave-vf_dutybound": False})
    _press(_worksheet(window), "Choose tradition")
    picker, leave = asked
    assert isinstance(picker, ChooseDialog) and isinstance(leave, FieldsDialog)
    assert leave.windowTitle() == "Leave Faerie Doctors"
    saved = storage.load_saga(saga.id).character(character.id)
    assert saved is not None
    assert saved.traditions == []
    held = {vf.vf_id for vf in saved.virtues_flaws}
    assert "vf_dutybound" in held and "vf_wise_one" not in held


def test_a_companion_unticks_a_tradition_and_answers_the_leave_list(app):
    saga = _sample_saga_with_covenant()
    offer_only(saga, "trad_faerie_doctors")
    character = _faerie_doctor(saga)
    window = _window(saga)
    window.show_character(character.id)
    sheet = window.page()
    assert isinstance(sheet, CharacterSheet)
    sheet.codex.open_chapter("Abilities")
    asked = answering(window, {"tradition-trad_faerie_doctors": False}, {})
    section_buttons(sheet, "Abilities")["Traditions"].click()
    form, leave = asked
    assert isinstance(form, FieldsDialog) and isinstance(leave, FieldsDialog)
    saved = storage.load_saga(saga.id).character(character.id)
    assert saved is not None
    assert saved.traditions == []
    held = {vf.vf_id for vf in saved.virtues_flaws}
    assert not held & {"vf_wise_one", "vf_dutybound"}


def test_a_companion_with_no_joinable_traditions_has_no_traditions_button(app):
    saga = _sample_saga_with_covenant()
    offer_only(saga, "trad_criamon_mysteries")
    character = _new_companion(saga)
    window = _window(saga)
    window.show_character(character.id)
    sheet = window.page()
    assert isinstance(sheet, CharacterSheet)
    sheet.codex.open_chapter("Abilities")
    assert "Traditions" not in section_buttons(sheet, "Abilities")
