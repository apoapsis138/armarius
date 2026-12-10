"""The desktop's filter bar over a picker, drawn from the core's
declaration: search with the count at its right, the filters on one row
under it (chips for a few values, a drop-down for more, a level range, a
tick), and Clear filters. Add a spell is the first catalog picker on it."""

from __future__ import annotations

import os
from dataclasses import replace

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QFont, QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QLabel,
    QPushButton,
    QSpinBox,
    QWidget,
)
from sagas import _fray, _saga_with_people, _sample_saga_with_covenant

from ars_magica_manager import arts, commands, fights, sourcebooks
from ars_magica_manager import catalog_filters as cf
from ars_magica_manager.commands import Choice, Choose, PickerKind
from ars_magica_manager.filter_state import PickerMemory
from ars_magica_manager.forms import ability as ability_forms
from ars_magica_manager.forms import activity as activity_forms
from ars_magica_manager.forms import covenant as covenant_forms
from ars_magica_manager.forms import device as device_forms
from ars_magica_manager.forms import saga_content as saga_content_forms
from ars_magica_manager.forms import spell as spell_forms
from ars_magica_manager.forms import spell_guideline as guideline_forms
from ars_magica_manager.forms import travel
from ars_magica_manager.forms import virtue as virtue_forms
from ars_magica_manager.forms import worksheet as worksheet_forms
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.filter_bar import FilterBar
from ars_magica_manager.gui.forms import ChooseDialog, FieldsDialog, step_dialog
from ars_magica_manager.gui.style.tokens import PICKER_WIDTH
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.rules import activity_groups as groups


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _add_a_spell_step(*, core_only: bool = False) -> Choose:
    saga = _sample_saga_with_covenant()
    if core_only:
        saga.books_in_play = [sourcebooks.CORE]
    magus = next(c for c in saga.characters if c.type == "magus")
    ops = spell_forms.known_spell_ops(saga, magus)
    assert ops.add is not None
    step = ops.add()
    assert isinstance(step, Choose)
    return step


def _add_a_spell(
    *, core_only: bool = False, memory: PickerMemory | None = None
) -> ChooseDialog:
    step = _add_a_spell_step(core_only=core_only)
    dialog = step_dialog(step, SCRIPTORUM, None, memory=memory)
    assert isinstance(dialog, ChooseDialog)
    return dialog


def _count(dialog: ChooseDialog) -> tuple[int, int]:
    shown, total = dialog.bar.count.text().replace(",", "").split(" of ")
    return int(shown), int(total)


@pytest.mark.usefixtures("app")
def test_add_a_spells_filters_narrow_the_list_and_clear_filters_undoes_them() -> None:
    dialog = _add_a_spell()
    shown, total = _count(dialog)
    assert shown == total == len(dialog.shown()) > 1000

    form = dialog.bar.controls[cf.FORM]
    assert isinstance(form, QComboBox)
    assert form.currentText() == "Any Form"
    # The chosen value's words are the box's tooltip from the start.
    assert form.toolTip() == "Any Form"
    form.setCurrentIndex(form.findData("Ignem"))
    assert form.toolTip() == "Ignem"
    ignem = len(dialog.shown())
    assert _count(dialog) == (ignem, total)
    assert dialog.list.item(0).text() == "Ignem"

    # Ritual and Formulaic are two chips, so either can be shown alone.
    def chip(words: str) -> QPushButton:
        return next(
            b for b in dialog.bar.findChildren(QPushButton) if b.text() == words
        )

    chip("Ritual").click()
    rituals = len(dialog.shown())
    assert 0 < rituals < ignem
    assert _count(dialog)[0] == rituals
    chip("Formulaic").click()
    formulaic = len(dialog.shown())
    assert formulaic == ignem - rituals

    low, high = dialog.bar.controls[cf.LEVEL]
    assert isinstance(low, QSpinBox) and isinstance(high, QSpinBox)
    low.setValue(10)
    high.setValue(20)
    ranged = len(dialog.shown())
    assert 0 < ranged < formulaic
    assert _count(dialog)[0] == ranged

    dialog.bar.clear.click()
    assert _count(dialog) == (total, total)
    assert form.currentText() == "Any Form"
    dialog.close()


@pytest.mark.usefixtures("app")
def test_a_picker_reopens_with_its_filters_but_not_its_search() -> None:
    kept: PickerMemory = {}
    first = _add_a_spell(memory=kept)
    form = first.bar.controls[cf.FORM]
    assert isinstance(form, QComboBox)
    form.setCurrentIndex(form.findData("Ignem"))
    first.search.setText("flame")
    first.close()

    again = _add_a_spell(memory=kept)
    form = again.bar.controls[cf.FORM]
    assert isinstance(form, QComboBox)
    assert form.currentData() == "Ignem"
    assert again.search.text() == ""
    assert again.list.item(0).text() == "Ignem"
    assert _count(again)[0] < _count(again)[1]
    again.close()
    # Another window (another app) keeps its own: none chosen yet.
    elsewhere = _add_a_spell(memory={})
    assert not elsewhere.bar.narrowed()
    elsewhere.close()


@pytest.mark.usefixtures("app")
def test_a_form_hands_the_memory_on_to_the_pickers_its_fields_open() -> None:
    kept: PickerMemory = {}
    form = step_dialog(
        commands.Form("A form", list, dict), SCRIPTORUM, None, memory=kept
    )
    assert isinstance(form, FieldsDialog)
    opened: list[QDialog] = []

    def ask(dialog: QDialog) -> int:
        opened.append(dialog)
        return 0  # backed out of

    form.ask = ask
    # A field's steps (a picker field's chooser) run over the form.
    unused = _link_a_record("message_link")
    unused.close()
    form.run(unused.step)
    (picker,) = opened
    assert isinstance(picker, ChooseDialog)
    assert picker.memory is kept
    form.close()


@pytest.mark.usefixtures("app")
def test_the_main_window_hands_its_own_memory_to_the_pickers_it_opens() -> None:
    window = MainWindow(saga_ids=[])
    opened: list[QDialog] = []

    def ask(dialog: QDialog) -> int:
        opened.append(dialog)
        return 0  # backed out of

    window.ask = ask
    window._answer(_add_a_spell_step())
    (dialog,) = opened
    assert isinstance(dialog, ChooseDialog)
    assert dialog.memory is window.picker_filters
    dialog.close()
    window.close()


def _link_a_record(
    picker: str,
    kinds: tuple[str, ...] = ("Character", "Covenant", "Book"),
    *,
    memory: PickerMemory | None = None,
    parent: QWidget | None = None,
) -> ChooseDialog:
    """A record picker titled Link a record, declared as `picker`, over a
    record of each of `kinds`, remembering its filters in `memory`."""
    step = Choose(
        "Link a record",
        lambda: [Choice(f"{kind} 0", kind, facets=(("Kind", kind),)) for kind in kinds],
        commands.Picked,
        filters=("Kind",),
        kind=PickerKind.RECORD,
        picker=picker,
    )
    dialog = step_dialog(step, SCRIPTORUM, parent, memory=memory)
    assert isinstance(dialog, ChooseDialog)
    return dialog


@pytest.mark.usefixtures("app")
def test_a_filters_drop_down_starts_on_its_own_words() -> None:
    labels = ("Ruler", "Liege", "Place", "Claimant", "Links")
    step = Choose(
        "Go To",
        lambda: [
            Choice(f"{each} 0", each, facets=(("Named as", each),)) for each in labels
        ],
        commands.Picked,
        filters=(cf.Facet("Named as", any_words="Any name"),),
        kind=PickerKind.RECORD,
    )
    dialog = step_dialog(step, SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    combo = dialog.bar.controls["Named as"]
    assert isinstance(combo, QComboBox)
    assert combo.itemText(0) == "Any name"
    dialog.close()


@pytest.mark.usefixtures("app")
def test_two_pickers_of_one_title_each_remember_their_own_filters() -> None:
    kept: PickerMemory = {}
    first = _link_a_record("message_link", memory=kept)
    covenant = next(
        b for b in first.bar.findChildren(QPushButton) if b.text() == "Covenant"
    )
    covenant.click()
    first.close()

    other = _link_a_record("scene_link", memory=kept)
    assert not other.bar.narrowed()
    other.close()
    again = _link_a_record("message_link", memory=kept)
    assert again.shown() == ["Covenant 0"]
    again.close()


@pytest.mark.usefixtures("app")
def test_a_picker_outside_the_main_window_remembers_what_it_is_given() -> None:
    kept: PickerMemory = {}
    outside = QWidget()
    first = _link_a_record("message_link", memory=kept, parent=outside)
    next(
        b for b in first.bar.findChildren(QPushButton) if b.text() == "Covenant"
    ).click()
    first.close()

    again = _link_a_record("message_link", memory=kept, parent=outside)
    assert again.shown() == ["Covenant 0"]
    again.close()
    # Without the memory handed down, nothing is remembered.
    forgetful = _link_a_record("message_link", parent=outside)
    assert not forgetful.bar.narrowed()
    forgetful.close()


@pytest.mark.usefixtures("app")
def test_a_picker_whose_kept_filter_is_left_off_its_row_still_keeps_it() -> None:
    kept: PickerMemory = {}
    first = _link_a_record("message_link", memory=kept)
    next(
        b for b in first.bar.findChildren(QPushButton) if b.text() == "Covenant"
    ).click()
    first.close()
    # Over covenants alone, Kind narrows nothing and is left off the row.
    alone = _link_a_record("message_link", ("Covenant",), memory=kept)
    assert not alone.bar.controls["Kind"].isVisibleTo(alone)
    alone.close()

    again = _link_a_record("message_link", memory=kept)
    assert again.shown() == ["Covenant 0"]
    again.close()


@pytest.mark.usefixtures("app")
def test_a_picker_not_offering_a_kept_filter_leaves_it_kept() -> None:
    kept: PickerMemory = {}
    first = _add_a_spell(memory=kept)
    book = first.bar.controls[cf.BOOK]
    assert isinstance(book, QComboBox)
    book.setCurrentIndex(book.findData("Covenants"))
    first.close()
    # A picker of the same catalog without that book opens on any Book,
    # and opening it changes nothing kept.
    narrower = _add_a_spell(core_only=True, memory=kept)
    assert not narrower.bar.narrowed()
    narrower.close()

    again = _add_a_spell(memory=kept)
    book = again.bar.controls[cf.BOOK]
    assert isinstance(book, QComboBox)
    assert book.currentData() == "Covenants"
    again.close()


@pytest.mark.usefixtures("app")
def test_a_kept_value_only_show_everything_offers_comes_back_when_ticked() -> None:
    kept: PickerMemory = {"add_spell": {cf.BOOK: "Covenants"}}
    narrower = _add_a_spell(core_only=True, memory=kept)
    assert not narrower.bar.narrowed()
    # Another filter changed meanwhile: the kept book is not let go.
    form = narrower.bar.controls[cf.FORM]
    assert isinstance(form, QComboBox)
    form.setCurrentIndex(form.findData("Ignem"))
    assert kept["add_spell"][cf.BOOK] == "Covenants"
    narrower.everything.setChecked(True)
    book = narrower.bar.controls[cf.BOOK]
    assert isinstance(book, QComboBox)
    assert book.currentData() == "Covenants"
    assert narrower.shown()
    assert kept["add_spell"][cf.FORM] == "Ignem"
    assert kept["add_spell"][cf.BOOK] == "Covenants"
    narrower.close()


@pytest.mark.usefixtures("app")
def test_a_kept_value_waits_again_when_show_everything_is_cleared() -> None:
    kept: PickerMemory = {"add_spell": {cf.BOOK: "Covenants"}}
    narrower = _add_a_spell(core_only=True, memory=kept)
    narrower.everything.setChecked(True)
    assert narrower.bar.wanted()[cf.BOOK] == "Covenants"
    narrower.everything.setChecked(False)
    assert narrower.bar.wanted()[cf.BOOK] is None
    assert kept["add_spell"][cf.BOOK] == "Covenants"
    narrower.everything.setChecked(True)
    assert narrower.bar.wanted()[cf.BOOK] == "Covenants"
    narrower.close()


@pytest.mark.usefixtures("app")
def test_clear_filters_lets_go_of_a_value_waiting_for_show_everything() -> None:
    kept: PickerMemory = {"add_spell": {cf.BOOK: "Covenants"}}
    narrower = _add_a_spell(core_only=True, memory=kept)
    narrower.bar.clear.click()
    assert kept["add_spell"].get(cf.BOOK) is None
    narrower.everything.setChecked(True)
    assert narrower.bar.wanted()[cf.BOOK] is None
    narrower.close()


@pytest.mark.usefixtures("app")
def test_clearing_the_search_and_the_filters_lists_again_once() -> None:
    """What Find does before it shows a row the search or a filter hides
    (the character's Spells, the stores)."""
    form = cf.Facet(cf.FORM)
    choices = [
        Choice("Ball of Abysmal Flame", 0, facets=((cf.FORM, "Ignem"),)),
        Choice("Wizard's Sidestep", 1, facets=((cf.FORM, "Imaginem"),)),
    ]
    listed: list[int] = []
    bar = FilterBar((form,), choices, SCRIPTORUM, lambda: listed.append(1))
    bar.search.setText("ball")
    bar.choose({cf.FORM: "Ignem"})
    listed.clear()
    bar.clear_search_and_filters()
    assert len(listed) == 1
    assert bar.search.text() == ""
    assert bar.wanted()[cf.FORM] is None


@pytest.mark.usefixtures("app")
def test_add_a_virtues_type_and_tier_chips_and_category_drop_down() -> None:
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    ops = virtue_forms.virtue_flaw_ops(saga, magus)
    assert ops.add is not None
    step = ops.add()
    assert isinstance(step, Choose)
    dialog = step_dialog(step, SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    total = _count(dialog)[1]

    def chip(words: str) -> QPushButton:
        return next(
            b for b in dialog.bar.findChildren(QPushButton) if b.text() == words
        )

    chip("Flaw").click()
    flaws = _count(dialog)[0]
    assert 0 < flaws < total
    chip("Major").click()
    major_flaws = _count(dialog)[0]
    assert 0 < major_flaws < flaws
    assert all("[Major Flaw" in label for label in dialog.shown())

    category = dialog.bar.controls[cf.CATEGORY]
    assert isinstance(category, QComboBox)
    assert category.currentText() == "Any category"
    category.setCurrentIndex(category.findData("Hermetic"))
    shown = dialog.shown()
    assert 0 < _count(dialog)[0] == len(shown) < major_flaws
    # Hermetic first, or as a second category printed (in the core's tests).
    assert all("[Major Flaw" in label for label in shown)
    assert any("Major Flaw, Hermetic" in label for label in shown)

    dialog.bar.clear.click()
    assert _count(dialog) == (total, total)
    assert not chip("Flaw").isChecked() and not chip("Major").isChecked()
    dialog.close()


def _dialog(step: Choose | None) -> ChooseDialog:
    assert isinstance(step, Choose)
    dialog = step_dialog(step, SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    return dialog


@pytest.mark.usefixtures("app")
def test_add_an_abilitys_category_drop_down_narrows_the_list() -> None:
    magus = next(
        c for c in _sample_saga_with_covenant().characters if c.type == "magus"
    )
    add = ability_forms.ability_ops(magus.abilities).add
    assert add is not None
    dialog = _dialog(add())
    total = _count(dialog)[1]
    category = dialog.bar.controls[cf.CATEGORY]
    assert isinstance(category, QComboBox)
    assert category.currentText() == "Any category"
    category.setCurrentIndex(category.findData("Martial"))
    shown = dialog.shown()
    assert 0 < _count(dialog)[0] == len(shown) < total
    assert all("[Martial]" in label for label in shown)
    assert isinstance(dialog.bar.controls[cf.BOOK], QComboBox)
    dialog.close()


@pytest.mark.usefixtures("app")
def test_add_a_boons_tier_chip_narrows_the_list() -> None:
    saga = _sample_saga_with_covenant()
    dialog = _dialog(covenant_forms.add_boon_hook(saga, saga.covenants[0], "Boon"))
    total = _count(dialog)[1]
    major = next(b for b in dialog.bar.findChildren(QPushButton) if b.text() == "Major")
    major.click()
    shown = dialog.shown()
    assert 0 < _count(dialog)[0] == len(shown) < total
    assert all(", Major" in label for label in shown)
    assert isinstance(dialog.bar.controls[cf.CATEGORY], QComboBox)
    dialog.close()


@pytest.mark.usefixtures("app")
def test_book_is_a_drop_down_even_with_few_books_in_play() -> None:
    # A book's whole title is too long for a chip: two books in play
    # still make a drop-down.
    saga = _sample_saga_with_covenant()
    saga.books_in_play = [sourcebooks.CORE, "Covenants"]
    dialog = _dialog(covenant_forms.add_boon_hook(saga, saga.covenants[0], "Boon"))
    book = dialog.bar.controls[cf.BOOK]
    assert isinstance(book, QComboBox)
    assert book.count() == 3
    dialog.close()


@pytest.mark.usefixtures("app")
def test_shape_and_materials_book_drop_down_narrows_the_list() -> None:
    dialog = _dialog(device_forms.choose_shape_material())
    total = _count(dialog)[1]
    book = dialog.bar.controls[cf.BOOK]
    assert isinstance(book, QComboBox)
    book.setCurrentIndex(book.findData("Houses of Hermes: Mystery Cults"))
    assert 0 < _count(dialog)[0] == len(dialog.shown()) < total
    # A bonus's words find it; Hearth is the Definitive Edition's.
    dialog.bar.search.setText("heat")
    assert not any("Hearth" in label for label in dialog.shown())
    book.setCurrentIndex(book.findText("Any Book"))
    assert any("Hearth" in label for label in dialog.shown())
    dialog.close()


@pytest.mark.usefixtures("app")
def test_shape_and_materials_details_show_the_bonus_its_book_and_page() -> None:
    # Covenants p. 88: a Book, +6 to changing thoughts.
    dialog = _dialog(device_forms.choose_shape_material())
    dialog.bar.search.setText("changing thoughts")
    rows = dialog.shown()
    dialog.list.setCurrentRow(next(i for i, r in enumerate(rows) if "Book" in r))
    shown = QTextDocument()
    shown.setHtml(dialog.details.text())
    lines = [" ".join(line.split()) for line in shown.toPlainText().splitlines()]
    assert "+6 to changing thoughts" in lines
    assert lines.index("Source: Covenants, p. 88") > lines.index(
        "+6 to changing thoughts"
    )
    dialog.close()


@pytest.mark.usefixtures("app")
def test_add_a_virtues_chips_keep_their_whole_words() -> None:
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    add = virtue_forms.virtue_flaw_ops(saga, magus).add
    assert add is not None
    step = add()
    assert isinstance(step, Choose)
    dialog = step_dialog(step, SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    dialog.show()
    # As squeezed as the desktop's own larger type leaves it: the
    # drop-downs give up their width, the chips keep their words.
    dialog.bar.setFixedWidth(520)
    QApplication.processEvents()
    chips = [
        b
        for b in dialog.bar.findChildren(QPushButton)
        if b.text() in ("Virtue", "Flaw", "Minor", "Major", "Free")
    ]
    assert len(chips) == 5
    cut = [b.text() for b in chips if b.width() < b.sizeHint().width()]
    assert not cut, cut
    dialog.close()


def _controls(dialog: ChooseDialog) -> list[QWidget]:
    """Each filter's control on the bar (a level range's From and To)."""
    found: list[QWidget] = []
    for control in dialog.bar.controls.values():
        found += control if isinstance(control, tuple) else [control]
    return found


def test_the_filter_row_wraps_rather_than_squeeze_a_control(
    app: QApplication,
) -> None:
    # A large font: the spell picker's five filters no longer fit one line
    # of the picker's width.
    font = app.font()
    large = QFont(font)
    large.setPointSizeF(font.pointSizeF() * 1.6)
    app.setFont(large)
    try:
        dialog = _add_a_spell()
        dialog.show()
        QApplication.processEvents()
        controls = [c for c in _controls(dialog) if c.isVisible()]
        squeezed = [c for c in controls if c.width() < c.sizeHint().width()]
        assert not squeezed, [(type(c).__name__, c.width()) for c in squeezed]
        assert len({c.mapTo(dialog.bar, QPoint()).y() for c in controls}) > 1
        assert dialog.width() == PICKER_WIDTH
        dialog.close()
    finally:
        app.setFont(font)


@pytest.mark.usefixtures("app")
def test_a_filter_of_one_value_is_hidden_until_show_everything_adds_more() -> None:
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    add = virtue_forms.virtue_flaw_ops(saga, magus, "Virtue").add
    assert add is not None
    dialog = _dialog(add())
    dialog.show()
    # Every entry is a Virtue: Type would narrow nothing.
    assert not dialog.bar.controls[cf.TYPE].isVisibleTo(dialog)
    assert dialog.bar.controls[cf.TIER].isVisibleTo(dialog)
    dialog.close()

    # Only the core book in play: Book is hidden, until Show everything
    # lists the spells of the other books.
    spells = _add_a_spell(core_only=True)
    spells.show()
    book = spells.bar.controls[cf.BOOK]
    assert not book.isVisibleTo(spells)
    spells.everything.setChecked(True)
    assert book.isVisibleTo(spells)
    spells.everything.setChecked(False)
    assert not book.isVisibleTo(spells)
    spells.close()


@pytest.mark.usefixtures("app")
def test_a_filter_show_everything_brings_back_follows_the_chips_rule() -> None:
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    add = virtue_forms.virtue_flaw_ops(saga, magus, "Virtue").add
    assert add is not None
    dialog = _dialog(add())
    dialog.show()
    # Show everything adds the animal Qualities: Type has two values, so
    # it comes back as chips, as it would have been with them from the start.
    dialog.everything.setChecked(True)
    kind = dialog.bar.controls[cf.TYPE]
    assert not isinstance(kind, QComboBox)
    assert kind.isVisibleTo(dialog)
    everything = _count(dialog)[0]
    quality = next(b for b in kind.findChildren(QPushButton) if b.text() == "Quality")
    quality.click()
    assert 0 < _count(dialog)[0] < everything
    dialog.everything.setChecked(False)
    assert not dialog.bar.controls[cf.TYPE].isVisibleTo(dialog)
    dialog.close()


@pytest.mark.usefixtures("app")
def test_nothing_matching_says_what_to_do() -> None:
    # With books out of play, so Show everything has spells to show.
    dialog = _add_a_spell(core_only=True)
    dialog.search.setText("no spell is called this")
    assert dialog.shown() == []
    # Every filter at any: none to clear.
    assert dialog.empty.text() == cf.NOTHING_MATCHES_SHOW_MORE
    assert _count(dialog)[0] == 0
    form = dialog.bar.controls[cf.FORM]
    assert isinstance(form, QComboBox)
    form.setCurrentIndex(form.findData("Ignem"))
    assert dialog.empty.text() == cf.NOTHING_MATCHES
    dialog.close()


@pytest.mark.usefixtures("app")
def test_a_pickers_reversed_level_range_says_so_where_the_count_goes() -> None:
    # With books out of play: Show everything would mend nothing.
    dialog = _add_a_spell(core_only=True)
    low, high = dialog.bar.controls[cf.LEVEL]
    low.setValue(20)
    high.setValue(10)
    assert dialog.bar.count.text() == cf.REVERSED_RANGE
    assert dialog.shown() == []
    assert dialog.empty.text() == cf.REVERSED_RANGE
    low.setValue(5)
    assert _count(dialog)[0] > 0
    dialog.close()


@pytest.mark.usefixtures("app")
def test_hide_an_entry_offers_its_catalogs_filters_and_no_show_everything() -> None:
    # Every entry is listed whatever its book: nothing for Show everything.
    step = saga_content_forms.hide_entry_choose(_sample_saga_with_covenant(), "spells")
    dialog = _dialog(step)
    dialog.search.setText("no spell is called this")
    assert dialog.shown() == []
    assert dialog.empty.text() == cf.NOTHING_MATCHES_UNFILTERED
    assert not dialog.everything.isVisibleTo(dialog)
    form = dialog.bar.controls[cf.FORM]
    assert isinstance(form, QComboBox)
    form.setCurrentIndex(form.findData("Ignem"))
    assert dialog.empty.text() == "Nothing matches: clear the filters."
    dialog.close()


@pytest.mark.usefixtures("app")
def test_show_everything_is_left_off_a_picker_it_would_add_nothing_to() -> None:
    # Flambeau's Puissant Perdo or Ignem, both in play: nothing to add.
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    magus.hermetic.house = "house_flambeau"
    step = worksheet_forms.add_house_virtue(saga, magus)
    assert isinstance(step, Choose) and step.others is not None
    dialog = _dialog(step)
    assert not dialog.everything.isVisibleTo(dialog)
    dialog.search.setText("no virtue is called this")
    # Both Minor Virtues of one category: every filter is left off the
    # row, so there are none to clear either.
    assert dialog.empty.text() == cf.NOTHING_MATCHES_UNFILTERED
    dialog.close()
    # A picker with more to show keeps it: spells of books out of play.
    spells = _add_a_spell(core_only=True)
    assert spells.everything.isVisibleTo(spells)
    spells.close()


@pytest.mark.usefixtures("app")
def test_show_everything_joins_each_form_and_offers_the_books_out_of_play() -> None:
    dialog = _add_a_spell(core_only=True)
    book = dialog.bar.controls[cf.BOOK]
    assert isinstance(book, QComboBox)
    in_play = book.count()
    dialog.everything.setChecked(True)
    headings = [
        dialog.list.item(row).text()
        for row in range(dialog.list.count())
        if dialog.list.item(row).data(Qt.ItemDataRole.UserRole) is None
    ]
    assert headings[:10] == list(arts.FORMS)
    assert len(headings) == len(set(headings))
    assert book.count() > in_play
    # A book out of play narrows the list to its spells, all marked.
    book.setCurrentIndex(book.count() - 1)
    shown = dialog.shown()
    assert shown and all("(book not in play)" in label for label in shown)
    dialog.close()


def _add_a_virtue() -> ChooseDialog:
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    add = virtue_forms.virtue_flaw_ops(saga, magus, "Virtue").add
    assert add is not None
    return _dialog(add())


def _rows(dialog: ChooseDialog) -> list[tuple[str, bool]]:
    """Each row listed: its text, and whether it is a heading."""
    return [
        (item.text(), item.data(Qt.ItemDataRole.UserRole) is None)
        for item in (dialog.list.item(row) for row in range(dialog.list.count()))
    ]


@pytest.mark.usefixtures("app")
def test_show_everything_lists_its_extras_last_under_not_offered() -> None:
    dialog = _add_a_virtue()
    offered = len(dialog.shown())
    assert not any(head for _, head in _rows(dialog))
    dialog.everything.setChecked(True)
    rows = _rows(dialog)
    assert [text for text, head in rows if head] == [commands.NOT_OFFERED]
    assert rows[offered] == (commands.NOT_OFFERED, True)
    assert all("(" in text for text, _ in rows[offered + 1 :])
    dialog.close()


@pytest.mark.usefixtures("app")
def test_a_search_lists_what_it_names_first_and_an_extra_says_why() -> None:
    dialog = _add_a_virtue()
    dialog.search.setText("magic")
    named = ["magic" in label.split("  ")[0].lower() for label in dialog.shown()]
    # Those named Magic first, then those whose text says it.
    assert True in named and False in named
    assert named == sorted(named, reverse=True)

    dialog.search.clear()
    dialog.everything.setChecked(True)
    rows = _rows(dialog)
    dialog.list.setCurrentRow(rows.index((commands.NOT_OFFERED, True)) + 1)
    assert "Not offered: " in dialog.details.text()
    dialog.close()


@pytest.mark.usefixtures("app")
def test_the_guidelines_technique_filter_narrows_them_under_their_forms() -> None:
    saga = _sample_saga_with_covenant()
    dialog = step_dialog(guideline_forms.choose_guideline(saga), SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    total = _count(dialog)[1]
    assert isinstance(dialog.bar.controls[cf.BOOK], QComboBox)

    # The guidelines in play are of four Techniques or fewer: chips.
    def creo_chip() -> QPushButton:
        return next(
            b for b in dialog.bar.findChildren(QPushButton) if b.text() == "Creo"
        )

    creo_chip().click()
    # The row is drawn again with Creo chosen.
    assert creo_chip().isChecked()
    creo = dialog.shown()
    assert 0 < len(creo) == _count(dialog)[0] < total
    assert all(label.startswith("Cr") for label in creo)
    # Still headed by Form, in the Arts' order.
    rows = [dialog.list.item(i).text() for i in range(dialog.list.count())]
    forms = [row for row in rows if row in arts.FORMS]
    assert forms and forms == sorted(forms, key=arts.FORMS.index)
    assert rows[0] == forms[0]
    dialog.close()


@pytest.mark.usefixtures("app")
def test_the_activities_type_filter_narrows_them_to_one_heading() -> None:
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    step = activity_forms.choose_activity(saga, magus)
    dialog = step_dialog(step, SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    assert isinstance(dialog.bar.controls[cf.BOOK], QComboBox)
    kind = dialog.bar.controls[cf.TYPE]
    assert isinstance(kind, QComboBox) and kind.itemText(0) == "Any type"
    # Chosen as a player would: the drop-down clicked, then the arrow keys.
    QTest.mouseClick(kind, Qt.MouseButton.LeftButton)
    QTest.keyClick(kind, Qt.Key.Key_Escape)
    for _ in range(kind.count()):
        if kind.currentData() == groups.STUDY:
            break
        QTest.keyClick(kind, Qt.Key.Key_Down)
    assert kind.currentData() == groups.STUDY
    rows = [dialog.list.item(i).text() for i in range(dialog.list.count())]
    assert rows[0] == groups.STUDY
    assert not {*groups.GROUPS} - {groups.STUDY} & {*rows}
    assert len(rows) - 1 == len(dialog.shown()) == _count(dialog)[0] > 0
    dialog.close()


@pytest.mark.usefixtures("app")
def test_a_filter_of_a_few_values_is_chips_filled_when_chosen() -> None:
    kinds = ("Character", "Covenant", "Book")
    step = Choose(
        "Link a record",
        lambda: [
            Choice(f"{kind} {n}", (kind, n), facets=(("Kind", kind),))
            for kind in kinds
            for n in range(2)
        ],
        commands.Picked,
        filters=("Kind",),
        kind=PickerKind.RECORD,
    )
    dialog = step_dialog(step, SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    chips = {
        b.text(): b for b in dialog.bar.findChildren(QPushButton) if b.text() in kinds
    }
    assert set(chips) == set(kinds)
    assert not any(chip.isChecked() for chip in chips.values())

    chips["Covenant"].click()
    assert dialog.shown() == ["Covenant 0", "Covenant 1"]
    chosen = {
        b.text(): b.isChecked()
        for b in dialog.bar.findChildren(QPushButton)
        if b.text() in kinds
    }
    assert chosen == {"Character": False, "Covenant": True, "Book": False}
    dialog.close()


@pytest.mark.usefixtures("app")
def test_who_goes_filters_the_saga_by_kind_of_character() -> None:
    saga = _saga_with_people()
    grogs = sum(1 for c in saga.characters if c.type == "grog" and c.name)
    assert 0 < grogs < len(saga.characters)
    dialog = step_dialog(travel.choose_traveller(saga)(None), SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    total = _count(dialog)[1]
    grog = next(b for b in dialog.bar.findChildren(QPushButton) if b.text() == "Grogs")
    grog.click()
    assert _count(dialog) == (grogs, total)
    assert len(dialog.shown()) == grogs
    grog.click()
    assert _count(dialog) == (total, total)
    dialog.close()


@pytest.mark.usefixtures("app")
def test_a_combatant_picker_filters_the_fight_by_kind() -> None:
    saga = _saga_with_people()
    fight = _fray(saga)
    step = fights.edit_combatant(saga, fight)
    assert isinstance(step, Choose)
    dialog = step_dialog(step, SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    assert dialog.shown() == ["Bandit", "Black Dog", "Corvinus", "Old Thomae"]
    chips = {b.text(): b for b in dialog.bar.findChildren(QPushButton)}
    chips["Grogs"].click()
    assert dialog.shown() == ["Old Thomae"]
    chips["Grogs"].click()
    chips["Other figures"].click()
    assert dialog.shown() == ["Bandit"]
    assert _count(dialog) == (1, 4)
    dialog.close()


@pytest.mark.usefixtures("app")
def test_a_record_picker_of_one_kind_has_no_filter_row() -> None:
    saga = _saga_with_people()
    for character in saga.characters:
        character.type = "magus"
    dialog = step_dialog(travel.choose_traveller(saga)(None), SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    assert dialog.bar.controls == {}
    assert not dialog.bar.clear.isVisibleTo(dialog)
    dialog.close()


def _ruler_like() -> Choose:
    """A record picker of mixed kinds with an action entry, last."""
    return Choose(
        "Ruler or Leader",
        lambda: [
            Choice("Wulfric", 1, facets=((cf.KIND, "Grogs"),)),
            Choice("Aelfgifu", 2, facets=((cf.KIND, "Magi"),)),
            Choice("Matthias", 3, facets=((cf.KIND, "Magi"),)),
            Choice("Type a name...", None, action=True),
        ],
        commands.Picked,
        kind=PickerKind.RECORD,
    )


@pytest.mark.usefixtures("app")
def test_an_action_entry_stays_on_top_in_italic_and_uncounted() -> None:
    dialog = step_dialog(_ruler_like(), SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    assert dialog.shown() == ["Type a name...", "Aelfgifu", "Matthias", "Wulfric"]
    # It opens on the first record, not on the action above it.
    assert dialog.list.currentItem().text() == "Aelfgifu"
    action, record = dialog.list.item(0).font(), dialog.list.item(1).font()
    assert action.italic() and not record.italic()
    assert action.family() == dialog.list.font().family()
    assert action.pointSizeF() == dialog.list.font().pointSizeF()
    assert _count(dialog) == (3, 3)
    magi = next(b for b in dialog.bar.findChildren(QPushButton) if b.text() == "Magi")
    magi.click()
    assert dialog.shown() == ["Type a name...", "Aelfgifu", "Matthias"]
    assert _count(dialog) == (2, 3)
    QTest.keyClicks(dialog.search, "wulf")
    assert dialog.shown() == ["Type a name..."]
    # Only the action is left: the list still says nothing matches.
    assert not dialog.empty.isHidden()
    magi.click()
    assert dialog.empty.isHidden()
    # The highlight starts on the first record, so Enter takes it.
    assert dialog.shown() == ["Type a name...", "Wulfric"]
    assert dialog.list.currentItem().text() == "Wulfric"
    dialog.close()


@pytest.mark.usefixtures("app")
def test_an_empty_picker_says_what_the_terminal_says() -> None:
    """catalog_filters.nothing_listed decides it for both front-ends."""
    hidden = Choose(
        "Buy one of the saga's books",
        list,
        commands.Picked,
        empty="No books a new covenant may buy are in play.",
        others=lambda: [Choice("On Flame", 1)],
        kind=PickerKind.RECORD,
    )
    dialog = step_dialog(hidden, SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    assert not dialog.empty.isHidden()
    assert dialog.empty.text() == cf.NOTHING_MATCHES_SHOW_MORE
    dialog.close()
    only_an_action = replace(
        _ruler_like(),
        choices=lambda: [Choice("Type a name...", None, action=True)],
        empty="No one in the saga to name.",
    )
    dialog = step_dialog(only_an_action, SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    # An action alone still says why there are no records.
    assert not dialog.empty.isHidden()
    assert dialog.empty.text() == only_an_action.empty
    dialog.close()
    # With no sentence of its own, it says nothing over the action.
    dialog = step_dialog(replace(only_an_action, empty=""), SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    assert dialog.empty.isHidden()
    dialog.close()


@pytest.mark.usefixtures("app")
def test_recent_entries_sit_above_the_actions_with_a_rule_after_them() -> None:
    step = replace(
        _ruler_like(),
        recent=lambda: [Choice("Matthias", 3, facets=((cf.KIND, "Magi"),))],
    )
    dialog = step_dialog(step, SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    rows = [dialog.list.item(r) for r in range(dialog.list.count())]
    texts = [row.text() for row in rows]
    assert texts[:4] == [commands.RECENT, "Matthias", "", "Type a name..."]
    rule = rows[2]
    assert rule.flags() == Qt.ItemFlag.NoItemFlags
    holder = dialog.list.itemWidget(rule)
    assert holder is not None
    # The line is drawn inside the room the row gives it, not clipped away,
    # under the app style sheet's padding on every list row.
    dialog.list.setStyleSheet("QListWidget::item { padding: 3px 4px; }")
    dialog.show()
    QApplication.processEvents()
    line = holder.findChild(QLabel)
    assert line is not None
    assert holder.rect().contains(line.geometry())
    assert dialog.shown() == [
        "Matthias",
        "Type a name...",
        "Aelfgifu",
        "Matthias",
        "Wulfric",
    ]
    # Once the list is narrowed the recent block goes, and its rule with it.
    QTest.keyClicks(dialog.search, "a")
    assert commands.RECENT not in [
        dialog.list.item(r).text() for r in range(dialog.list.count())
    ]
    assert all(
        dialog.list.itemWidget(dialog.list.item(r)) is None
        for r in range(dialog.list.count())
    )
    dialog.close()


@pytest.mark.usefixtures("app")
def test_a_chip_show_everything_added_lets_go_when_it_goes() -> None:
    step = Choose(
        "Link a record",
        lambda: [
            Choice(f"{kind} 0", kind, facets=(("Kind", kind),))
            for kind in ("Character", "Covenant")
        ],
        commands.Picked,
        filters=("Kind",),
        others=lambda: [Choice("Book 0", "Book", facets=(("Kind", "Book"),))],
        kind=PickerKind.RECORD,
    )
    dialog = step_dialog(step, SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    dialog.everything.setChecked(True)
    book = next(b for b in dialog.bar.findChildren(QPushButton) if b.text() == "Book")
    book.click()
    assert dialog.shown() == ["Book 0"]
    dialog.everything.setChecked(False)
    assert dialog.shown() == ["Character 0", "Covenant 0"]
    dialog.close()
