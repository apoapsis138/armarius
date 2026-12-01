"""The desktop's filter bar over a picker, drawn from the core's
declaration: search with the count at its right, the filters on one row
under it (chips for a few values, a drop-down for more, a level range, a
tick), and Clear filters. Add a spell is the first catalog picker on it."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QPushButton,
    QSpinBox,
)
from screen_helpers import _saga_with_people, _sample_saga_with_covenant

from ars_magica_manager import arts, commands, sourcebooks
from ars_magica_manager import catalog_filters as cf
from ars_magica_manager.commands import Choice, Choose, PickerKind
from ars_magica_manager.forms import ability as ability_forms
from ars_magica_manager.forms import activity as activity_forms
from ars_magica_manager.forms import covenant as covenant_forms
from ars_magica_manager.forms import device as device_forms
from ars_magica_manager.forms import spell as spell_forms
from ars_magica_manager.forms import spell_guideline as guideline_forms
from ars_magica_manager.forms import travel
from ars_magica_manager.forms import virtue as virtue_forms
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import ChooseDialog, step_dialog
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.rules import activity_groups as groups


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _add_a_spell(*, core_only: bool = False) -> ChooseDialog:
    saga = _sample_saga_with_covenant()
    if core_only:
        saga.books_in_play = [sourcebooks.CORE]
    magus = next(c for c in saga.characters if c.type == "magus")
    ops = spell_forms.known_spell_ops(saga, magus)
    assert ops.add is not None
    step = ops.add()
    assert isinstance(step, Choose)
    dialog = step_dialog(step, SCRIPTORUM, None)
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
    form.setCurrentIndex(form.findData("Ignem"))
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
    assert category.currentText() == "Any Category"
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
    assert category.currentText() == "Any Category"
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


@pytest.mark.usefixtures("app")
def test_nothing_matching_says_what_to_do() -> None:
    dialog = _add_a_spell()
    dialog.search.setText("no spell is called this")
    assert dialog.shown() == []
    assert dialog.empty.text() == cf.NOTHING_MATCHES
    assert _count(dialog)[0] == 0
    dialog.close()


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


@pytest.mark.usefixtures("app")
def test_the_guidelines_technique_filter_narrows_them_under_their_forms() -> None:
    saga = _sample_saga_with_covenant()
    dialog = step_dialog(guideline_forms.choose_guideline(saga), SCRIPTORUM, None)
    assert isinstance(dialog, ChooseDialog)
    total = _count(dialog)[1]
    assert isinstance(dialog.bar.controls[cf.BOOK], QComboBox)
    # The guidelines in play are of four Techniques or fewer: chips.
    creo_chip = next(
        b for b in dialog.bar.findChildren(QPushButton) if b.text() == "Creo"
    )
    creo_chip.click()
    assert creo_chip.isChecked()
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
    assert isinstance(kind, QComboBox) and kind.itemText(0) == "Any Type"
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
    grog = next(b for b in dialog.bar.findChildren(QPushButton) if b.text() == "Grog")
    grog.click()
    assert _count(dialog) == (grogs, total)
    assert len(dialog.shown()) == grogs
    grog.click()
    assert _count(dialog) == (total, total)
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
