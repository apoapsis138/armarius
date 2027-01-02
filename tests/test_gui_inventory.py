"""Personal Gear on the desktop: the Inventory chapter and the Creation
Worksheet's Equipment step, each control clicked."""

from __future__ import annotations

import re
from dataclasses import replace
from html import unescape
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
    open_chapter,
    pick,
    picks_in_a_list,
    press,
    press_on,
    rows,
    saga,
    sagas_fixture,  # noqa: F401
    tables,
    typed,
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QLabel,
    QMenu,
    QSpinBox,
    QTableView,
    QWidget,
)
from test_gui_saga_content import choose, entry_ids, house_rules, made, page
from test_reading import LETTERED, SUMMA

from armarius.gui.form_window import FormWindow
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import Book, Character, GearItem, PlanSubject, TakenEntry
from armarius.seats import Viewer
from armarius.store import SagaReader

GUNNAR = Character(
    id="ch-gunnar",
    name="Gunnar",
    owner="ana",
    known=True,
    strength=1,
    gear=(
        GearItem(id="hammer", entry="weapon_warhammer"),
        GearItem(id="knife", entry="weapon_knife", place="in_hand"),
        GearItem(
            id="leather",
            entry="armor_metal_reinforced_leather",
            coverage="full",
            place="worn",
        ),
        GearItem(id="chain", entry="armor_chain_mail", coverage="partial"),
        GearItem(id="torches", name="Torches", quantity=6),
    ),
)
WREN = Character(id="ch-wren", name="Wren", known=True)
KNIGHT = replace(
    GUNNAR,
    id="ch-knight",
    name="Dietmar",
    play_state="In Creation",
    virtues_and_flaws=(TakenEntry(id="vf_knight", copy_id="k"),),
)
LEATHER = "Metal Reinforced Leather, full"
OWN_ACTS = ["Edit", "Delete", "Give to…"]
LEFT = Qt.MouseButton.LeftButton


def _codex(window: MainWindow) -> Codex:
    codex = window.page().findChild(Codex)
    assert codex is not None
    return codex


def _shown(window: MainWindow) -> QWidget:
    return _codex(window).pages.currentWidget()


def _inventory(window: MainWindow, path: Path) -> None:
    window.open_saga(path)
    window.open_character(GUNNAR.id)
    open_chapter(window, "Inventory")


def _gear(path: Path, who: str = GUNNAR.id) -> dict[str, GearItem]:
    with SagaReader.open(path) as reader:
        return {each.id: each for each in reader.get(Character, who).record.gear}


def _where(window: MainWindow, name: str) -> QComboBox:
    [box] = [
        each
        for each in _shown(window).findChildren(QComboBox)
        if each.accessibleName() == f"Where: {name}"
    ]
    return box


def _move(window: MainWindow, name: str, place: str) -> None:
    """Open its row's drop-down and click `place` in it."""
    box = _where(window, name)
    at = box.findText(place)
    assert at >= 0, place
    box.showPopup()
    offered = box.view()
    row = offered.visualRect(offered.model().index(at, 0))
    QTest.mouseClick(offered.viewport(), LEFT, pos=row.center())
    # Offscreen, no window is active once the list closes.
    window.activateWindow()
    QApplication.processEvents()


def _inspected(window: MainWindow) -> str:
    said = "\n".join(words(_codex(window).inspector))
    return unescape(re.sub(r"<[^>]+>", "", said))


def _menu_at(view: QTableView, name: str) -> QMenu:
    model = view.model()
    [cell] = model.match(
        model.index(0, 0),
        Qt.ItemDataRole.DisplayRole,
        name,
        1,
        Qt.MatchFlag.MatchStartsWith,
    )
    view.customContextMenuRequested.emit(QPoint(view.visualRect(cell).center()))
    menu = QApplication.activePopupWidget()
    assert isinstance(menu, QMenu)
    return menu


def _table_of(window: MainWindow, name: str) -> QTableView:
    [view] = [e for e in tables(_shown(window)) if e.accessibleName() == name]
    assert isinstance(view, QTableView)
    return view


def _items(menu: QMenu) -> list[str]:
    return ["---" if each.isSeparator() else each.text() for each in menu.actions()]


def _form(box: QDialog) -> FormWindow:
    assert isinstance(box, FormWindow)
    return box


def _number(box: FormWindow, label: str, value: int) -> None:
    field = rows(box)[label]
    if isinstance(field, QSpinBox):
        field.setValue(value)
    else:
        typed(box, label, str(value))


@pytest.mark.shows("tab/character/Inventory")
@pytest.mark.shows("tab/character/Inventory | Inspector: carried weapons and armor")
@pytest.mark.shows(
    "tab/character/Inventory | Inspector: item Cost, Quantity, description and name"
)
@pytest.mark.shows(
    "tab/character/Inventory | Inspector: items that are not weapons or armor"
)
def test_gear_is_listed_with_what_it_weighs_and_moved_in_its_row(
    window: MainWindow, sagas: Path
):
    path = saga(sagas, records=(GUNNAR, WREN))
    _inventory(window, path)
    said = words(_shown(window))
    assert "Personal Gear (5)" in said
    assert [view.accessibleName() for view in tables(_shown(window))] == [
        "Weapons",
        "Armor",
        "Other Items",
    ]
    assert "Warhammer ✘" in said and LEATHER in said and "Torches" in said
    for label in OWN_ACTS:
        assert not button_of(_shown(window), label, "personal_gear").isEnabled()

    click_row(_shown(window), "Warhammer ✘")
    assert "Needs Strength +2 and Gunnar has +1, so it can't be used." in _inspected(
        window
    )
    for label in OWN_ACTS:
        assert button_of(_shown(window), label, "personal_gear").isEnabled()

    _move(window, "Chain Mail, partial", "Worn")
    gear = _gear(path)
    assert (gear["chain"].place, gear["leather"].place) == ("worn", "carried")
    assert _where(window, LEATHER).currentText() == "Carried"
    # The keyboard comes to a row's drop-down, and that chooses the row.
    _where(window, "Torches").setFocus()
    QApplication.processEvents()
    assert "Torches" in _inspected(window)
    _move(window, "Torches", "Left behind")
    assert _gear(path)["torches"].place == "left_behind"

    [link] = [
        label
        for label in _shown(window).findChildren(QLabel)
        if 'href="Encumbrance"' in label.text()
    ]
    QTest.mouseClick(link, LEFT, pos=QPoint(5, link.height() // 2))
    QApplication.processEvents()
    worked = _inspected(window)
    for part in ("Load carried:", "Not counted:", "Burden of Load", "Torches (6)"):
        assert part in worked, part
    assert not button_of(_shown(window), "Edit", "personal_gear").isEnabled()


@pytest.mark.shows("tab/character/Inventory | Inventory > Personal Gear")
@pytest.mark.shows("tab/character/Inventory | Inventory: Give (gear)")
def test_gear_is_added_changed_given_and_deleted(window: MainWindow, sagas: Path):
    path = saga(sagas, records=(GUNNAR, WREN))
    _inventory(window, path)

    def add(box: QDialog) -> None:
        form = _form(box)
        pick(form, "Kind", "item")
        typed(form, "Name", "Rope")
        _number(form, "Load", 1)
        press(form, "Save")

    def cancel(box: QDialog) -> None:
        press(_form(box), "Cancel")

    def rename(box: QDialog) -> None:
        typed(_form(box), "Name", "Bonebreaker")
        press(_form(box), "Save")

    def give(box: QDialog) -> None:
        form = _form(box)
        _number(form, "How many", 2)
        pick(form, "To", WREN.id)
        press(form, "Give")

    titles = answers(
        window,
        add,
        cancel,
        rename,
        give,
        cancel,
        lambda box: press(_form(box), "Delete"),
    )
    press_on(_shown(window), "Add", "personal_gear")
    assert [each.name for each in _gear(path).values()][-1] == "Rope"
    before = saga_snapshot(path)
    press_on(_shown(window), "Add", "personal_gear")
    assert saga_snapshot(path) == before

    click_row(_shown(window), "Warhammer ✘")
    press_on(_shown(window), "Edit", "personal_gear")
    assert _gear(path)["hammer"].name == "Bonebreaker"
    assert "Bonebreaker ✘" in words(_shown(window))

    click_row(_shown(window), "Torches")
    press_on(_shown(window), "Give to…", "personal_gear")
    assert _gear(path)["torches"].quantity == 4
    assert [(e.name, e.quantity) for e in _gear(path, WREN.id).values()] == [
        ("Torches", 2)
    ]

    view = _table_of(window, "Armor")
    menu = _menu_at(view, "Chain Mail")
    assert _items(menu) == [*OWN_ACTS, "---", "Add"]
    before = saga_snapshot(path)
    menu.actions()[1].trigger()
    menu.close()
    assert saga_snapshot(path) == before
    # The Delete key asks from the row's own drop-down too.
    box = _where(window, "Chain Mail, partial")
    box.setFocus()
    QTest.keyClick(box, Qt.Key.Key_Delete)
    QApplication.processEvents()
    assert "chain" not in _gear(path)
    assert titles[:4] == [
        "Add to Personal Gear",
        "Add to Personal Gear",
        "Edit Warhammer",
        "Give Torches",
    ]


def test_a_player_changes_only_their_own_gear(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    flaw = TakenEntry(id="vf_primitive_equipment", copy_id="p")
    other = replace(GUNNAR, id="ch-other", owner="ben", virtues_and_flaws=(flaw,))
    path = saga(sagas, records=(GUNNAR, other))
    window.open_saga(path)
    assert window.saga is not None
    window.saga.writer.admit("ana", "player")
    monkeypatch.setattr(window, "viewer", Viewer("ana", "player"))
    window.open_character(GUNNAR.id)
    open_chapter(window, "Inventory")
    assert list(buttons_of(_shown(window), "personal_gear")) == ["Add", *OWN_ACTS]
    note = "* Includes -1 from Primitive Equipment"
    assert note not in words(_shown(window))
    window.open_character("ch-other")
    open_chapter(window, "Inventory")
    assert note in words(_shown(window))
    assert "Warhammer ✘" in words(_shown(window))
    assert not buttons_of(_shown(window))
    assert not _shown(window).findChildren(QComboBox)


@pytest.mark.shows("tab/character/Inventory | Inventory > Books")
@pytest.mark.shows(
    "tab/character/Inventory | Inspector: books held and reading preview"
)
def test_books_are_listed_added_changed_and_deleted(window: MainWindow, sagas: Path):
    codex = Book(
        id="codex",
        title="The Burnt Codex",
        kind="summa",
        subject=PlanSubject(art="perdo"),
        quality=11,
        level=6,
        language="Latin",
        character_id=GUNNAR.id,
        corrupted=True,
    )
    path = saga(sagas, records=(GUNNAR, WREN, codex))
    _inventory(window, path)

    def books() -> dict[str, Book]:
        with SagaReader.open(path) as reader:
            return {each.record.title: each.record for each in reader.find(Book)}

    def add(box: QDialog) -> None:
        form = _form(box)
        typed(form, "Title", "Of Fire")
        assert picks_in_a_list(window, form, "Subject", "Ignem")
        assert rows(form)["Held by"].property("currentText") == GUNNAR.name
        _number(form, "Level", 12)
        _number(form, "Quality", 9)
        typed(form, "Author", "Bonisagus")
        press(form, "Add")

    def mend(box: QDialog) -> None:
        form = _form(box)
        pick(form, "Kind", "tractatus")
        assert "Level" not in rows(form)
        tick = rows(form)["Corrupted"]
        assert isinstance(tick, QCheckBox) and tick.isChecked()
        tick.click()
        press(form, "Save")

    titles = answers(window, add, mend, lambda box: press(_form(box), "Delete"))
    said = words(_shown(window))
    assert "Books (1)" in said and "✘ Corrupted" in said and "Unknown" in said
    for label in OWN_ACTS:
        assert not button_of(_shown(window), label, "books").isEnabled()
    press_on(_shown(window), "Add Book", "books")
    assert "Books (2)" in words(_shown(window))
    made = books()["Of Fire"]
    assert (made.level, made.quality, made.author) == (12, 9, "Bonisagus")
    click_row(_shown(window), "Of Fire")
    assert "Would give" in _inspected(window)

    click_row(_shown(window), "The Burnt Codex")
    assert "✘ Corrupted, so nobody can learn from it." in _inspected(window)
    menu = _menu_at(_table_of(window, "Books"), "The Burnt Codex")
    assert _items(menu) == [*OWN_ACTS, "---", "Add Book"]
    chosen = menu.actions()[0]
    menu.close()
    chosen.trigger()
    QApplication.processEvents()
    mended = books()["The Burnt Codex"]
    assert (mended.kind, mended.level, mended.corrupted) == ("tractatus", None, False)
    assert "✘ Corrupted" not in words(_shown(window))

    click_row(_shown(window), "Of Fire")
    press_on(_shown(window), "Delete", "books")
    assert list(books()) == ["The Burnt Codex"]
    assert titles == ["Add a Book", "Edit The Burnt Codex", "Are you sure?"]


@pytest.mark.shows("tab/character/Inventory | Inventory: Give (books)")
@pytest.mark.shows(
    "tab/character/Inventory | Inspector: books held and reading preview"
)
def test_a_book_says_how_what_it_gives_is_made_up_and_is_given(
    window: MainWindow, sagas: Path
):
    learned = replace(GUNNAR, abilities=LETTERED)
    book = replace(SUMMA, covenant_id=None, character_id=GUNNAR.id)
    path = saga(sagas, records=(learned, WREN, book))
    _inventory(window, path)

    def cancel(box: QDialog) -> None:
        _form(box).reject()

    def give(box: QDialog) -> None:
        form = _form(box)
        pick(form, "To", WREN.id)
        press(form, "Give")

    titles = answers(window, cancel, give)
    click_row(_shown(window), SUMMA.title)
    assert "Book's Quality: +7 (DE p. 378)" in _inspected(window)

    def by_menu() -> None:
        menu = _menu_at(_table_of(window, "Books"), SUMMA.title)
        menu.actions()[_items(menu).index("Give to…")].trigger()
        menu.close()

    def by_button() -> None:
        press_on(_shown(window), "Give to…", "books")

    for holder, ask in ((GUNNAR, by_menu), (WREN, by_button)):
        ask()
        QApplication.processEvents()
        with SagaReader.open(path) as reader:
            (book,) = (each.record for each in reader.find(Book))
        assert book.character_id == holder.id
    assert titles == [f"Give {SUMMA.title}"] * 2
    assert SUMMA.title not in words(_shown(window))


@pytest.mark.shows("tab/worksheet/Equipment")
@pytest.mark.shows(
    "tab/worksheet/Equipment | What the character starts with (item list)"
)
@pytest.mark.shows("tab/worksheet/Equipment | Add an item")
@pytest.mark.shows("tab/worksheet/Equipment | Edit")
@pytest.mark.shows("tab/worksheet/Equipment | Delete")
@pytest.mark.shows("tab/worksheet/Equipment | Inspector: saved equipment items")
@pytest.mark.shows("tab/worksheet/Equipment | Inspector: Equipment step")
def test_the_equipment_step_lists_what_someone_starts_with(
    window: MainWindow, sagas: Path
):
    path = saga(sagas, records=(KNIGHT,))
    window.open_saga(path)
    window.open_worksheet(KNIGHT.id)
    click_rail(_codex(window), "Equipment")
    said = words(_shown(window))
    assert "Gear (5)" in said and any("Knight: " in each for each in said)
    assert list(buttons_of(_shown(window), "gear")) == ["Add", "Edit", "Delete"]

    def add(box: QDialog) -> None:
        form = _form(box)
        pick(form, "Kind", "item")
        typed(form, "Name", "Warhorse")
        press(form, "Save")

    def twice(box: QDialog) -> None:
        _number(_form(box), "Quantity", 2)
        press(_form(box), "Save")

    titles = answers(window, add, twice, lambda box: press(_form(box), "Delete"))
    press_on(_shown(window), "Add", "gear")
    _move(window, "Warhorse", "Left behind")
    [horse] = [e for e in _gear(path, KNIGHT.id).values() if e.name == "Warhorse"]
    assert horse.place == "left_behind"

    click_row(_shown(window), "Knife")
    assert "Where: In hand" in _inspected(window)
    press_on(_shown(window), "Edit", "gear")
    assert _gear(path, KNIGHT.id)["knife"].quantity == 2
    menu = _menu_at(_table_of(window, "Gear (6)"), "Knife")
    assert _items(menu) == ["Edit", "Delete", "---", "Add"]
    menu.close()
    press_on(_shown(window), "Delete", "gear")
    assert "knife" not in _gear(path, KNIGHT.id)
    assert titles[:2] == ["Add to Personal Gear", "Edit Knife"]


def test_a_storyguide_writes_and_changes_a_weapon_and_armor(
    window: MainWindow, sagas: Path
):
    path = made(sagas)
    house_rules(window, path)

    def weapon(box: QDialog) -> None:
        form = _form(box)
        kind = rows(form)["Kind"]
        assert isinstance(kind, QComboBox)
        said = {kind.itemText(at) for at in range(kind.count())}
        assert {"Weapon or Shield", "Armor"} <= said
        pick(form, "Kind", "weapon")
        typed(form, "Name", "War Scythe")
        pick(form, "Ability", "ab_great_weapon")
        press(form, "Save")

    def armor(box: QDialog) -> None:
        pick(_form(box), "Kind", "armor")
        typed(_form(box), "Name", "Boiled Hide")
        press(_form(box), "Save")

    def missile(box: QDialog) -> None:
        pick(_form(box), "Type", "missile")
        press(_form(box), "Save")

    def dear(box: QDialog) -> None:
        pick(_form(box), "Cost", "expensive")
        press(_form(box), "Save")

    titles = answers(window, weapon, armor, missile, dear)
    press_on(page(window), "Add")
    press_on(page(window), "Add")
    assert len(entry_ids(path)) == 2
    choose(window, "War Scythe: Melee weapon")
    press_on(page(window), "Edit")
    choose(window, "War Scythe: Missile weapon")
    choose(window, "Boiled Hide: Armor")
    press_on(page(window), "Edit")
    assert "Expensive" in _inspected(window)
    assert titles[2:] == ["Edit War Scythe", "Edit Boiled Hide"]
