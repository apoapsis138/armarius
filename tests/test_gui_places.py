"""The Places chapter on the desktop and the form that makes and changes a Place,
offscreen: every control is clicked, and what it saved is read back.

The usual ratings are from *Ars Magica Fifth Edition: Definitive Edition*,
printed page 418."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import saga_snapshot
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    buttons_of,
    click_row,
    menu_of,
    open_chapter,
    pick,
    pick_in_menu,
    press,
    press_on,
    rows,
    sagas_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    typed,
    wait_until,
    window_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    words,
)
from joined_kit import joined
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QLineEdit,
    QPushButton,
    QTableView,
    QWidget,
)
from seat_kit import (
    host_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    identity_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    writer_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
)
from test_port_places import (
    DIVINE,
    FAERIE,
    FEAST,
    FEAST_DAY,
    FENGHELD,
    KEEP,
    MAGIC,
    MARKET,
    MOUND,
    WOOD,
)

from armarius.commands import Applied, Desk, EditPlace, RecordsRead, SingleWriter
from armarius.gui.form_window import FormWindow
from armarius.gui.style.tab_order import stops
from armarius.gui.widgets import codex_of
from armarius.gui.window import MainWindow
from armarius.port import OUT_OF_DATE
from armarius.records import Aura, DayRating, Place
from armarius.remote.host import RemoteHost
from armarius.remote.identity import HostIdentity
from armarius.store import SagaReader, SagaStore

KEPT = (WOOD, MOUND, KEEP, MARKET, FENGHELD, FEAST)
#: The mound's row, inside the wood's.
MOUND_ROW = "\u2003↳ The old mound (regio)"


@pytest.fixture(name="saga_path")
def saga_path_fixture(tmp_path: Path) -> Path:
    """The saga a host has open."""
    path = tmp_path / "Matrix.armarius"
    with SagaStore.create(path, FEAST_DAY) as store, store.write() as tx:
        for each in KEPT:
            tx.put(each)
    return path


@pytest.fixture(name="path")
def path_fixture(window: MainWindow, sagas: Path) -> Path:
    """A saga open on its Places."""
    path = sagas / "Matrix.armarius"
    with SagaStore.create(path, FEAST_DAY) as store, store.write() as tx:
        for each in KEPT:
            tx.put(each)
    window.open_saga(path)
    open_chapter(window, "Places")
    return path


def saved(path: Path) -> dict[str, Place]:
    with SagaReader.open(path) as reader:
        return {each.record.name: each.record for each in reader.find(Place)}


def edited(writer: SingleWriter, path: Path, place: Place, **changed: Any) -> None:
    """The storyguide's own edit of `place`, from another window."""
    with SagaReader.open(path) as reader:
        old = reader.get(Place, place.id)
    new = replace(old.record, **changed)
    edit = EditPlace(
        actor=Desk(),
        read=RecordsRead({place.id: old.version}),
        place_id=place.id,
        name=new.name,
        parent_id=new.parent_id,
        leaves=old.record.parent_id,
        relation=new.relation,
        known=new.known,
        mundane=new.mundane,
        auras=new.auras,
    )
    assert isinstance(writer.submit(edit).result(10), Applied)


def inspector(window: MainWindow) -> QWidget:
    codex = codex_of(window.page())
    assert codex is not None
    return codex.inspector


def _name(widget: QWidget) -> str:
    named = widget.accessibleName()
    if not named and isinstance(widget, QCheckBox | QPushButton):
        return widget.text().replace("&", "").strip()
    return named


def called(box: QWidget, name: str) -> QWidget:
    """The one field or button on show that a screen reader calls `name`."""
    [found] = [
        each
        for kind in (QComboBox, QLineEdit, QCheckBox, QPushButton)
        for each in box.findChildren(kind)
        if each.isVisibleTo(box) and _name(each) == name
    ]
    return found


def chosen(box: QWidget, name: str, words: str) -> None:
    field = called(box, name)
    assert isinstance(field, QComboBox)
    at = field.findText(words)
    assert at >= 0, [field.itemText(n) for n in range(field.count())]
    field.setCurrentIndex(at)


def rated(box: QWidget, name: str, rating: int) -> None:
    field = called(box, name)
    assert isinstance(field, QLineEdit)
    field.selectAll()
    QTest.keyClicks(field, str(rating))


def clicked(box: QWidget, name: str) -> None:
    button = called(box, name)
    assert isinstance(button, QPushButton | QCheckBox) and button.isEnabled()
    button.click()


def driving(drive: Callable[[FormWindow[Any, Any]], None]) -> Callable[[QDialog], None]:
    def driven(box: QDialog) -> None:
        assert isinstance(box, FormWindow), words(box)
        drive(cast("FormWindow[Any, Any]", box))

    return driven


@pytest.mark.shows("tab/saga/Places")
@pytest.mark.shows("tab/saga/Places | Places table")
@pytest.mark.shows("tab/saga/Places | A Place in the Inspector")
def test_the_places_are_listed_and_one_chosen_is_told_of(
    window: MainWindow, path: Path
) -> None:
    assert path.exists()
    codex = codex_of(window.page())
    assert codex is not None
    first = ["The Troupe", "The Covenants", "Seasons", "Calendarium", "Places"]
    assert codex.chapters()[:5] == first
    page = codex.pages.currentWidget()
    assert page is not None
    said = words(page)
    assert "Places (4)" in said
    table = said[said.index("Place") :]
    assert table[:3] == ["Place", "Usual aura", "Aura today"]
    listed = ["market", "Schwarzwald", MOUND_ROW, "\u2003\u2003↳ Keep"]
    assert table[3::3][:4] == listed
    # What is done to one Place waits in the Inspector and the row's menu.
    assert "Edit Place" not in buttons_of(page)

    click_row(page, MOUND_ROW)
    told = " ".join(words(inspector(window)))
    for each in ("Regio inside Schwarzwald", "Faerie 4", "Old Feast Day", "Fengheld"):
        assert each in told
    assert {"Edit Place", "Delete"} <= buttons_of(inspector(window)).keys()
    assert menu_of(page, "market") == ["Edit Place", "Delete", "---", "New Place"]


@pytest.mark.shows("tab/saga/Places | New Place")
@pytest.mark.shows("tab/saga/Places | Edit Place: Name, Parent, Inside or Regio")
@pytest.mark.shows("tab/saga/Places | Edit Place: Players know, Mundane")
@pytest.mark.shows("tab/saga/Places | Edit Place: Add Aura")
@pytest.mark.shows("tab/saga/Places | Edit Place: Realm, Usual, Players know")
@pytest.mark.shows("tab/saga/Places | Edit Place: Usual ratings")
@pytest.mark.shows("tab/saga/Places | Edit Place: On particular days")
def test_a_new_place_is_all_that_its_form_was_told(
    window: MainWindow, path: Path
) -> None:
    def fill(box: FormWindow) -> None:
        press(box, "Save")
        assert "name must not be empty" in " ".join(words(box))
        typed(box, "Name", "Freiburg")
        pick(box, "Parent", "inside:wood")
        chosen(box, "How it sits there", "Regio")
        clicked(box, "Players know")
        clicked(box, "Add Aura")
        assert box.focusWidget() is called(box, "New aura: Realm")
        chosen(box, "New aura: Realm", "Divine")
        ratings = called(box, "Divine: Usual ratings")
        assert isinstance(ratings, QComboBox)
        listed = ratings.view()
        assert listed is not None
        assert listed.minimumWidth() >= listed.sizeHintForColumn(0) > ratings.width()
        ratings.setCurrentIndex(ratings.findData("5"))
        usual = called(box, "Divine: Usual")
        assert isinstance(usual, QLineEdit) and usual.text() == "5"
        # Which one was picked isn't kept.
        assert ratings.currentText() == "Usual ratings…"
        clicked(box, "Divine: Players know")
        clicked(box, "Add Day: Divine")
        press(box, "Save")
        assert "Day: choose one." in words(box)
        chosen(box, "Divine, New day: Day", "Old Feast Day")
        rated(box, "Divine, Old Feast Day: Rating", 7)
        press(box, "Save")

    asked = answers(window, driving(fill))
    press_on(window.page(), "New Place", "places")
    assert asked == ["New Place"]
    made = saved(path)["Freiburg"]
    assert made == Place(
        id=made.id,
        name="Freiburg",
        known=True,
        parent_id="wood",
        relation="regio",
        auras=(
            Aura(
                realm="divine",
                rating=5,
                known=False,
                day_ratings=(DayRating(rating=7, entry_id="feast"),),
            ),
        ),
    )
    assert wait_until(lambda: "Places (5)" in words(window.page()))


@pytest.mark.shows("tab/saga/Places | Edit Place")
@pytest.mark.shows("tab/saga/Places | Edit Place: Up, Down, Remove")
def test_auras_are_put_in_order_and_taken_off_with_the_keyboard_kept_near(
    window: MainWindow, path: Path
) -> None:
    def reorder(box: FormWindow) -> None:
        assert not called(box, "Up: Divine").isEnabled()
        clicked(box, "Down: Divine")
        # At the end it can only go back, and the keyboard is there.
        assert not called(box, "Down: Divine").isEnabled()
        assert box.focusWidget() is called(box, "Up: Divine")
        clicked(box, "Add Aura")
        chosen(box, "New aura: Realm", "Magic")
        order = [each.accessibleName() for each in stops(box, [])]
        at = order.index("Faerie: Realm")
        assert order[at : at + 5] == [
            "Faerie: Realm",
            "Faerie: Usual",
            "Faerie: Players know",
            "Down: Faerie",
            "Remove: Faerie",
        ]
        day = order.index("Remove: Faerie, Old Feast Day")
        assert at < day < order.index("Divine: Realm") < order.index("Remove: Magic")
        press(box, "Save")

    answers(window, driving(reorder))
    click_row(window.page(), MOUND_ROW)
    press_on(inspector(window), "Edit Place")
    magic = Aura(realm="magic", rating=1)
    assert saved(path)["The old mound"].auras == (FAERIE, DIVINE, magic)

    def take_off(box: FormWindow) -> None:
        # What is typed in a pick is settled before anything is saved.
        QTest.keyClicks(called(box, "Divine: Realm"), "zzz")
        press(box, "Save")
        assert box.isVisible()
        assert saved(path)["The old mound"].auras == (FAERIE, DIVINE, magic)
        clicked(box, "Remove: Faerie, Old Feast Day")
        assert box.focusWidget() is called(box, "Add Day: Faerie")
        clicked(box, "Remove: Divine")
        assert box.focusWidget() is called(box, "Remove: Magic")
        clicked(box, "Remove: Magic")
        clicked(box, "Remove: Faerie")
        assert box.focusWidget() is called(box, "Add Aura")
        clicked(box, "Mundane")
        press(box, "Save")
        assert box.isVisible()  # a regio has an aura of its own
        chosen(box, "How it sits there", "Inside")
        press(box, "Save")

    answers(window, driving(take_off))
    pick_in_menu(window.page(), MOUND_ROW, "Edit Place")
    assert saved(path)["The old mound"] == replace(
        MOUND, relation="inside", auras=(), mundane=True
    )
    # What was chosen before is still, and is told of anew.
    assert wait_until(lambda: "Mundane" in " ".join(words(inspector(window))))


def test_a_form_left_or_out_of_date_saves_nothing_and_keeps_what_was_answered(
    window: MainWindow, path: Path
) -> None:
    before = saga_snapshot(path)

    def leave(box: FormWindow) -> None:
        clicked(box, "Remove: Magic")
        press(box, "Cancel")

    answers(window, driving(leave))
    pick_in_menu(window.page(), "Schwarzwald", "Edit Place")
    assert saga_snapshot(path) == before

    def too_late(box: FormWindow) -> None:
        rated(box, "Magic: Usual", 6)
        assert window.saga is not None
        edited(window.saga.writer, path, WOOD, name="Black Forest")
        press(box, "Save")
        assert OUT_OF_DATE in box.error.text()
        assert saved(path)["Black Forest"].auras == (MAGIC,)
        usual, name = called(box, "Magic: Usual"), rows(box)["Name"]
        assert isinstance(usual, QLineEdit) and usual.text() == "6"
        assert isinstance(name, QLineEdit) and name.text() == "Black Forest"
        press(box, "Save")

    answers(window, driving(too_late))
    pick_in_menu(window.page(), "Schwarzwald", "Edit Place")
    assert saved(path)["Black Forest"].auras == (replace(MAGIC, rating=6),)


@pytest.mark.shows("tab/saga/Places | Delete")
def test_a_place_is_deleted_once_agreed_and_not_while_something_stands_there(
    window: MainWindow, path: Path
) -> None:
    before = saga_snapshot(path)

    def held(box: FormWindow) -> None:
        assert "Fengheld" in " ".join(words(box))
        press(box, "Delete")
        assert box.isVisible()

    def leave(box: FormWindow) -> None:
        press(box, "Cancel")

    def agree(box: FormWindow) -> None:
        press(box, "Delete")

    asked = answers(window, driving(held), *[driving(leave)] * 2, driving(agree))
    click_row(window.page(), MOUND_ROW)
    press_on(inspector(window), "Delete")
    click_row(window.page(), "market")
    press_on(inspector(window), "Delete")
    assert saga_snapshot(path) == before

    pick_in_menu(window.page(), "market", "Delete")
    # The Delete key asks too.
    [table] = window.page().findChildren(QTableView)
    QTest.keyClick(table, Qt.Key.Key_Delete)
    assert asked == ["Delete The old mound?", *["Delete market?"] * 3]
    assert "market" not in saved(path)
    assert wait_until(lambda: "market" not in " ".join(words(inspector(window))))


@pytest.mark.shows("tab/saga/Places | The players' own view")
def test_a_players_places_leave_as_they_are_hidden(
    window: MainWindow,
    host: RemoteHost,
    writer: SingleWriter,
    saga_path: Path,
    identity: HostIdentity,
) -> None:
    unknown = Aura(realm="infernal", rating=5, known=False)
    edited(writer, saga_path, WOOD, auras=(MAGIC, unknown))
    joined(window, host, identity)

    open_chapter(window, "Places")
    page = window.page()
    said = words(page)
    assert "Places (3)" in said and any("Magic 3" in each for each in said)
    assert "Usual aura" not in said and not any("Infernal" in each for each in said)
    assert "New Place" not in buttons_of(page)
    assert menu_of(page, "Schwarzwald") == []
    click_row(page, "Schwarzwald")
    assert "Aura today" in " ".join(words(inspector(window)))
    assert "Edit Place" not in buttons_of(inspector(window))

    edited(writer, saga_path, WOOD, known=False)
    assert wait_until(lambda: "Places (2)" in words(window.page()))
    assert "Schwarzwald" not in " ".join(words(window.page()))
    # The Inspector is back to the saga itself.
    beside = words(inspector(window))
    assert "Aura today" not in " ".join(beside) and "Matrix" in beside
    edited(writer, saga_path, MOUND, known=False)
    edited(writer, saga_path, KEEP, known=False)

    def is_gone() -> bool:
        codex = codex_of(window.page())
        return codex is not None and "Places" not in codex.chapters()

    assert wait_until(is_gone)
    assert "Keep" not in " ".join(words(window.page()))


def test_a_storyguides_seat_changes_a_place_through_the_host(
    window: MainWindow, host: RemoteHost, saga_path: Path, identity: HostIdentity
) -> None:
    joined(window, host, identity, "storyguide")
    open_chapter(window, "Places")

    def change(box: FormWindow) -> None:
        # The second is answered before the host has said what became of the first.
        clicked(box, "Down: Divine")
        clicked(box, "Down: Divine")
        rated(box, "Divine: Usual", 4)
        assert wait_until(called(box, "Up: Divine").isEnabled)
        rated(box, "Faerie: Usual", 1)
        clicked(box, "Remove: Faerie, Old Feast Day")
        clicked(box, "Remove: Faerie, Old Feast Day")
        clicked(box, "Add Aura")
        clicked(box, "Add Aura")

        def is_added() -> bool:
            names = [each.accessibleName() for each in box.findChildren(QComboBox)]
            return "New aura: Realm" in names

        assert wait_until(is_added)
        chosen(box, "New aura: Realm", "Magic")
        assert wait_until(box.confirm.isEnabled)
        press(box, "Save")

    answers(window, driving(change))
    pick_in_menu(window.page(), MOUND_ROW, "Edit Place")
    assert saved(saga_path)["The old mound"].auras == (
        replace(FAERIE, rating=1, day_ratings=()),
        replace(DIVINE, rating=4),
        Aura(realm="magic", rating=1),
    )
