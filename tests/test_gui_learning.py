"""Learning Hermetic magic In Play from the Character sheet: adding spells,
editing Arts, and what is said beneath the Casting Scores."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import saga_snapshot
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    buttons_of,
    click_row,
    listed_in,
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
from PySide6.QtGui import QTextDocumentFragment
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QListWidget,
    QPushButton,
    QSpinBox,
    QWidget,
)
from test_port_apprenticeship import ANA, BALL, CATALOG, LIGHTNING, PALM, PILUM
from test_port_learned import (
    BENEATH,
    DEFICIENT,
    FOCUS,
    PILUM_OF_FIRE,
    PLAYED,
    with_held,
)

from armarius.catalog import Catalog
from armarius.gui.filter_bar import FilterBar
from armarius.gui.form_window import FormWindow
from armarius.gui.listed_field import Asks, ListedField
from armarius.gui.themes import liveries
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.port.forms import Question
from armarius.port.sheet import Entry, SectionView
from armarius.records import Character, TakenEntry
from armarius.store import SagaReader

FLAME = "Pilum of Fire"
OVER = "✘ The Incantation of Lightning"
RITE = replace(PILUM_OF_FIRE, id="spell_made_rite", name="Rite of Fire", ritual=True)


def _magic(window: MainWindow) -> QWidget:
    codex = window.page().findChild(Codex)
    assert codex is not None and codex.open_chapter("Hermetic Magic")
    page = codex.pages.currentWidget()
    assert page is not None
    return page


def _open(window: MainWindow, sagas: Path, who: Character) -> Path:
    path = saga(sagas, records=(who,))
    window.catalog = Catalog({**CATALOG.entries, RITE.id: RITE})
    window.open_saga(path)
    window.open_character(who.id)
    return path


def _tab_stops(after: QWidget, count: int) -> list[QCheckBox | QPushButton]:
    """The next of a window's fields and buttons that Tab reaches."""
    found: list[QCheckBox | QPushButton] = []
    each = after.nextInFocusChain()
    while len(found) < count and each is not after:
        if each.isVisible() and isinstance(each, (QCheckBox, QPushButton)):
            found.append(each)
        each = each.nextInFocusChain()
    return found


def _saved(path: Path) -> Character:
    with SagaReader.open(path) as reader:
        return reader.get(Character, PLAYED.id).record


@pytest.mark.shows("tab/character/Hermetic Magic | Known Spells: Add")
@pytest.mark.shows("tab/character/Hermetic Magic | Add Spell picker")
def test_spells_are_ticked_and_added_to_someone_in_play(
    window: MainWindow, sagas: Path
) -> None:
    path = _open(window, sagas, PLAYED)

    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow) and not box.confirm.isEnabled()
        field, listed = box.findChild(ListedField), box.findChild(QListWidget)
        assert field is not None and listed is not None
        bar = field.bar
        assert not bar.findChildren(QSpinBox)
        assert {each.accessibleName() for each in bar.findChildren(QComboBox)} == {
            "Technique",
            "Form",
            "Book",
        }
        assert OVER not in listed_in(box)
        rows_ = (listed.item(row) for row in range(listed.count()))
        assert all(row.flags() & Qt.ItemFlag.ItemIsSelectable for row in rows_)
        press_on(bar, "Ritual")
        assert list(listed_in(box)) == [RITE.name]
        bar.clear_filters()
        listed_in(box)[FLAME].setCheckState(Qt.CheckState.Checked)
        listed.setCurrentItem(listed_in(box)[FLAME])
        shown = QTextDocumentFragment.fromHtml(" ".join(words(box))).toPlainText()
        assert "CrIg 20\nRange: Voice Duration: Momentary Target: Individual\n" in shown
        assert "Level: 20 (magnitude 4)\nYour limit: 23\nFrom " in shown
        bar.show_all.click()
        listed_in(box)[OVER].setCheckState(Qt.CheckState.Checked)
        press(box, "Add 2" if agrees else "Cancel")

    before = saga_snapshot(path)
    asked = answers(window, drive, drive)
    agrees = False
    press_on(_magic(window), "Add", "spells")
    assert saga_snapshot(path) == before
    agrees = True
    press_on(_magic(window), "Add", "spells")
    assert asked == ["Add Spells: Marcus"] * 2
    assert [each.id for each in _saved(path).spells] == [PALM, BALL, PILUM, LIGHTNING]
    page = _magic(window)
    assert "Known Spells (4)" in words(page)
    click_row(page, FLAME)


@pytest.mark.shows(
    "tab/character/Hermetic Magic | Known Spells: spell filter bar and search"
)
def test_known_spells_narrow_by_words_type_and_book(
    window: MainWindow, sagas: Path
) -> None:
    rite = TakenEntry(id=RITE.id)
    _open(window, sagas, replace(PLAYED, spells=(*PLAYED.spells, rite)))
    page = _magic(window)
    bar = page.findChild(FilterBar)
    assert bar is not None
    both, ritual = ["Ball of Abysmal Flame", "Palm of Flame"], [RITE.name]

    def known() -> list[str]:
        said = words(page)
        return [name for name in (*both, *ritual) if name in said]

    assert known() == [*both, *ritual]
    press_on(bar, "Ritual")
    assert known() == ritual
    press_on(bar, "Formulaic")
    assert known() == both
    bar.search.setText("abysmal")
    bar.flush_search()
    assert known() == both[:1]
    bar.search.clear()
    bar.clear_filters()
    (book,) = (b for b in bar.findChildren(QComboBox) if b.accessibleName() == "Book")
    book.setCurrentText("DE")
    assert bar.asked.chosen == {"Book": "DE"} and known() == [*both, *ritual]


@pytest.mark.shows("tab/character/Hermetic Magic | Known Spells: Edit")
def test_a_spell_is_marked_within_the_focus_as_it_is_added_and_later(
    window: MainWindow, sagas: Path
) -> None:
    path = _open(window, sagas, with_held(FOCUS))
    arc = "Arc of Fiery Ribbons"

    def add(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        field = box.findChild(ListedField)
        assert field is not None
        field.bar.search.setText("fi")
        field.bar.flush_search()
        assert field.also.isHidden() and not field.also.boxes
        for name in (FLAME, f"✘ {arc}"):
            listed_in(box)[name].setCheckState(Qt.CheckState.Checked)
        field.list.setCurrentItem(listed_in(box)[f"✘ {arc}"])
        assert field.also.isVisible() and "Within Magical Focus: fire" in words(box)
        flame, ribbons = field.also.boxes.values()
        assert (flame.text(), ribbons.text()) == (FLAME, arc)
        assert [each.text() for each in _tab_stops(field.list, 3)] == [
            FLAME,
            arc,
            "Cancel",
        ]
        ribbons.click()
        assert listed_in(box)[arc].text().endswith("DE  · Focus")
        assert field.list.currentItem() is listed_in(box)[arc]
        assert "32 within my Focus" in field.facts.text()
        assert field.bar.search.text() == "fi"
        assert list(field.also.boxes.values()) == [flame, ribbons]
        field.setDisabled(True)
        assert not ribbons.isEnabled()
        field.setDisabled(False)
        listed_in(box)[FLAME].setCheckState(Qt.CheckState.Unchecked)
        assert list(field.also.boxes.values()) == [ribbons] and ribbons.isChecked()
        press(box, "Add 1")

    def edit(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "Casting Score 27 within my Focus, 18 outside it." in box.says.text()
        tick = rows(box)["Within my Focus"]
        assert isinstance(tick, QCheckBox) and tick.isChecked()
        tick.click()
        press(box, "Save")

    asked = answers(window, add, edit)
    press_on(_magic(window), "Add", "spells")
    page = _magic(window)
    assert "27 †" in words(page) and BENEATH in words(page)
    click_row(page, arc)
    press_on(page, "Edit", "spells")
    assert asked == ["Add Spells: Marcus", f"Edit {arc}"]
    page = _magic(window)
    assert "27 †" not in words(page) and BENEATH not in words(page)
    assert _saved(path).spells[-1] == TakenEntry(id="spell_arc_of_fiery_ribbons")


def test_a_list_to_pick_one_from_says_a_new_row_without_a_tick_box(
    app: QApplication,
) -> None:
    def listing(name: str) -> SectionView:
        entry = Entry(key="flame", cells=(name,))
        return SectionView(
            key="Spells", title="Spells", columns=("Name",), entries=(entry,)
        )

    def asked(name: str) -> Question:
        return Question(
            key="spell", label="Spell", kind="pick", now="", listing=listing(name)
        )

    def ignored(*_: object) -> None:
        pass

    asks = Asks(said=ignored, refused=ignored, tick=ignored, agree=ignored)
    palette = liveries.THEMES[0].palette_for(False)
    field = ListedField(asked("Flame"), listing("Flame"), asks, palette)
    field.show_question(asked("Flame of Old"))
    row = field.list.item(0)
    assert row.text() == "Flame of Old"
    assert row.data(Qt.ItemDataRole.CheckStateRole) is None


@pytest.mark.shows("tab/character/Hermetic Magic | Magical Arts: Edit")
def test_arts_are_edited_from_their_heading_and_not_by_a_player(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _open(window, sagas, PLAYED)

    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Creo (Cr) XP", "55")
        assert "Cr 10 (next at 66)" in box.says.text()
        press(box, "Save" if agrees else "Cancel")

    asked = answers(window, drive, drive)
    agrees = False
    press_on(_magic(window), "Edit", "arts")
    assert _saved(path).arts == PLAYED.arts
    agrees = True
    press_on(_magic(window), "Edit", "arts")
    assert asked == ["Edit Arts"] * 2
    kept = {held.art: held.xp for held in _saved(path).arts}
    assert kept == {"creo": 55, "ignem": 36}

    assert window.saga is not None
    window.saga.writer.admit("ana", "player")
    monkeypatch.setattr(window, "viewer", ANA)
    window.redraw()
    page = _magic(window)
    assert "Edit" not in buttons_of(page, "arts")
    assert "Add" in buttons_of(page, "spells")


@pytest.mark.shows(
    "tab/character/Hermetic Magic | "
    "Casting Scores: halved, Virtue and hybrid magic notes"
)
def test_halved_casting_scores_are_marked_and_said_beneath(
    window: MainWindow, sagas: Path
) -> None:
    _open(window, sagas, with_held(DEFICIENT))
    said = words(_magic(window))
    assert (
        "Ignem: Casting Totals are halved after the die, marked ½ "
        "(Deficient Form, DE p. 125)." in said
    )
    assert "18 ½" in said and "9" in said
