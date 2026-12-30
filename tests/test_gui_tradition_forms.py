"""GUI click tests for full magical tradition authoring, editing, deleting,
quick-to-full 'Write it in full' handoff, and light/dark rendering."""

from __future__ import annotations

import html
import re
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from conftest import new_saga
from gui_kit import (
    NO_PACKS,
    answers,
    app_fixture,
    button_of,
    buttons_of,
    click_rail,
    listed_in,
    pick,
    picks_in_a_list,
    press,
    press_on,
    rows,
    sagas_fixture,
    typed,
    window_fixture,
    words,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QWidget,
)
from sources_kit import CITED, practice

from armarius.gui.cards import ClickableCard
from armarius.gui.content_page import SAGA_CONTENT, SagaContentPage
from armarius.gui.form_window import FormWindow
from armarius.gui.notice import Notice
from armarius.gui.window import MainWindow
from armarius.port import saga_content_view
from armarius.records import Character, SagaDate, SagaInfo
from armarius.seats import Viewer
from armarius.store import SagaReader

__all__ = ["app_fixture", "sagas_fixture", "window_fixture"]

INFO = SagaInfo(name="Matrix", date=SagaDate(year=1220, month=3, day=1))
ANA = Viewer("ana", "player")
ALYS = Character(
    id="alys",
    name="Alys",
    owner="ana",
    type="magus",
    play_state="In Creation",
    known=True,
    year_of_birth=1195,
)
HIDDEN = Character(
    id="hidden",
    name="Secret Magus",
    type="magus",
    play_state="In Creation",
    known=False,
    storyguide_id="other_sg",
    year_of_birth=1195,
)
PACK_FEN = {
    **CITED,
    "id": "practice:fen_trad",
    "kind": "magical_tradition",
    "name": "Fen-Wardens",
    "text": "Keepers of the marshland.",
    "founder": "Aldric",
    "house_gifts": [
        {"slot": "minor_virtue", "entry": {"id": "vf_subtle_magic"}},
        {"slot": "major_virtue", "entry": {"id": "vf_summon_animals"}},
        {"slot": "major_flaw", "entry": {"id": "vf_study_requirement"}},
    ],
}


def _page(window: MainWindow) -> SagaContentPage:
    shown = window.page()
    assert isinstance(shown, SagaContentPage)
    return shown


def _open_traditions(window: MainWindow, path: Path) -> SagaContentPage:
    window.open_saga(path)
    window.open_page(SAGA_CONTENT)
    click_rail(_page(window).codex, "Traditions")
    QApplication.processEvents()
    return _page(window)


def _card(within: QWidget, title: str) -> ClickableCard:
    found = within.findChildren(ClickableCard)
    [one] = [each for each in found if each.accessibleName().startswith(title)]
    return one


def _choose(window: MainWindow, title: str) -> str:
    QTest.mouseClick(_card(_page(window), title), Qt.MouseButton.LeftButton)
    return "\n".join(words(_page(window).codex.inspector))


def _plain(within: QWidget) -> str:
    return "\n".join(
        html.unescape(re.sub(r"<[^>]*>", "", each)) for each in words(within)
    )


def _asked(go: str, *said: str) -> Callable[[QDialog], None]:
    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        whole = _plain(box)
        assert all(each in whole for each in said), whole
        press(box, go)

    return drive


def _told(*said: str) -> Callable[[QDialog], None]:
    def drive(box: QDialog) -> None:
        assert isinstance(box, Notice)
        whole = "\n".join(words(box))
        assert all(each in whole for each in said), whole

    return drive


def _tick_in_list(box: FormWindow, label: str, name: str) -> None:
    field = rows(box)[label]
    assert isinstance(field, QPushButton)
    before = box.ask

    def choose(chooser: QDialog) -> int:
        assert isinstance(chooser, FormWindow)
        chooser.show()
        listed_in(chooser)[name].setCheckState(Qt.CheckState.Checked)
        QApplication.processEvents()
        press(chooser, "Choose")
        chooser.close()
        return chooser.result()

    box.ask = choose
    try:
        field.click()
        QApplication.processEvents()
    finally:
        box.ask = before


def test_gui_traditions_page_add_edit_delete_and_player_hiding(
    window: MainWindow, sagas: Path
) -> None:
    """Saga Content › Traditions exposes Add/Edit/Delete for storyguides
    (Edit/Delete disabled on book traditions, enabled on saga traditions),
    warns on held-member rule edits and refuses held deletes disclosure-safely,
    and omits all three buttons for a player view."""
    alys_in = replace(
        ALYS, house="house_ex_miscellanea", tradition_id="practice:fen_trad"
    )
    hidden_in = replace(
        HIDDEN, house="house_ex_miscellanea", tradition_id="practice:fen_trad"
    )
    path = new_saga(sagas, alys_in, hidden_in, info=INFO)
    practice(path, sagas, PACK_FEN)

    window.open_saga(path)
    with SagaReader.open(path) as saga:
        player_view = saga_content_view(saga, ANA, window.loaded_catalog())
    player_page = SagaContentPage(
        player_view, window.palette_, lambda _act: None, NO_PACKS
    )
    assert player_page.codex.open_chapter("Traditions")
    assert not buttons_of(player_page, "traditions")

    _open_traditions(window, path)
    _choose(window, "Beast Masters")
    assert button_of(_page(window), "Add", "traditions").isEnabled()
    assert not button_of(_page(window), "Edit", "traditions").isEnabled()
    assert not button_of(_page(window), "Delete", "traditions").isEnabled()

    _choose(window, "Fen-Wardens")
    assert button_of(_page(window), "Edit", "traditions").isEnabled()
    assert button_of(_page(window), "Delete", "traditions").isEnabled()

    titles = answers(window, _told("Alys", "A character another storyguide runs"))
    press_on(_page(window), "Delete", "traditions")
    assert titles == ["Delete Fen-Wardens"]

    def edit_prose(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        body = _plain(box)
        assert "Alys" in body and "another storyguide" in body
        assert "Secret Magus" not in body
        typed(box, "Founder", "Aldric the Elder")
        press(box, "Save")

    titles = answers(window, edit_prose)
    press_on(_page(window), "Edit", "traditions")
    assert titles == ["Edit Fen-Wardens"]
    assert "Aldric the Elder" in _choose(window, "Fen-Wardens")

    def edit_house(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        picks_in_a_list(window, box, "Minor Hermetic Virtue", "Quiet Magic")
        press(box, "Save")

    titles = answers(
        window,
        edit_house,
        _asked("Save anyway", "Alys", "A character another storyguide runs"),
    )
    press_on(_page(window), "Edit", "traditions")
    assert titles == ["Edit Fen-Wardens", "Save changes to Fen-Wardens?"]
    assert "Quiet Magic" in _choose(window, "Fen-Wardens")


def test_gui_full_tradition_form_add_section_and_house_entries(
    window: MainWindow, sagas: Path
) -> None:
    """Clicking Add on Traditions opens the short full form; Add a section…
    reveals Year founded, Culture, and Favored Tribunals and disappears once
    all three are added; Required and Suggested entry pickers work; saving
    creates HR and the new tradition, then Delete removes the unheld tradition."""
    path = new_saga(sagas, ALYS, info=INFO)
    _open_traditions(window, path)

    def add_full(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "Every player can read" not in _plain(box)
        typed(box, "Name", "Mist-Walkers")
        desc = rows(box)["Description"]
        assert isinstance(desc, QPlainTextEdit)
        desc.setPlainText("Walkers of the fen mist.")
        typed(box, "Founder", "Rowan")
        picks_in_a_list(window, box, "Minor Hermetic Virtue", "Subtle Magic")
        picks_in_a_list(window, box, "Major non-Hermetic Virtue", "Summon Animals")
        assert "May swap for similar" in rows(box)
        typed(box, "May swap for similar", "a mist Virtue")
        picks_in_a_list(window, box, "Major Hermetic Flaw", "Study Requirement")
        _tick_in_list(box, "Required entries", "Animal Ken")
        _tick_in_list(box, "Suggested entries", "Second Sight")
        pick(box, "Add a section…", "year_founded")
        assert "Year founded" in rows(box)
        typed(box, "Year founded", "1050")
        pick(box, "Add a section…", "culture")
        typed(box, "Culture", "Fenland")
        pick(box, "Add a section…", "favored_tribunals")
        typed(box, "Favored Tribunals", "Stonehenge")
        assert "Add a section…" not in rows(box)
        press(box, "Save")

    titles = answers(window, add_full)
    press_on(_page(window), "Add", "traditions")
    assert titles == ["Add a Magical Tradition"]
    details = _choose(window, "Mist-Walkers")
    assert all(
        each in details
        for each in ("1050", "Fenland", "Stonehenge", "Animal Ken", "Second Sight")
    )

    titles = answers(window, _asked("Delete", "No character belongs to it."))
    press_on(_page(window), "Delete", "traditions")
    assert titles == ["Delete Mist-Walkers?"]
    with SagaReader.open(path) as saga:
        assert saga.saga_sources()[0].entries == ()


def _pick_house(name: str) -> Callable[[QDialog], None]:
    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        listed = box.findChild(QListWidget, "chooseList")
        assert listed is not None
        listed.setCurrentItem(listed_in(box)[name])
        press(box, "Save")

    return drive


def _finish_full(
    expected_name: str,
    *,
    button: str,
    founder: str = "",
    house_labels: tuple[str, str, str] | None = None,
) -> Callable[[QDialog], None]:
    def drive(full: QDialog) -> None:
        assert isinstance(full, FormWindow)
        name_field = rows(full)["Name"]
        assert isinstance(name_field, QLineEdit) and name_field.text() == expected_name
        if house_labels is not None:
            for key, expected in zip(
                (
                    "Minor Hermetic Virtue",
                    "Major non-Hermetic Virtue",
                    "Major Hermetic Flaw",
                ),
                house_labels,
                strict=True,
            ):
                btn = rows(full)[key]
                assert isinstance(btn, QPushButton) and btn.text() == expected
        if founder:
            typed(full, "Founder", founder)
        press(full, button)

    return drive


def _snap_form(out: list[bool]) -> Callable[[QDialog], None]:
    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        box.show()
        QApplication.processEvents()
        img = box.grab().toImage()
        out.append(not img.isNull() and img.width() > 200 and img.height() > 200)
        press(box, "Cancel")

    return drive


def _drive_choose_tradition_quick(name: str) -> Callable[[QDialog], None]:
    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert not box.aside.isHidden() and box.aside.text() == "Write it in full"
        typed(box, "Name", name)
        QTest.mouseClick(box.aside, Qt.MouseButton.LeftButton)
        QApplication.processEvents()
        assert box.aside_done

    return drive


def test_gui_quick_to_full_write_it_in_full_save_and_cancel(
    window: MainWindow, sagas: Path
) -> None:
    """In Edit House and Choose Tradition's quick version, 'Write it in full'
    opens the prefilled full form (Name + House picks); Cancel returns untouched
    with no source created; Save creates HR + tradition and joins atomically."""
    outsider = replace(ALYS, id="giles", name="Giles", type="companion")
    path = new_saga(sagas, ALYS, outsider, info=INFO)
    window.open_saga(path)
    window.open_worksheet("alys")
    QApplication.processEvents()

    def drive_quick(sub: QDialog) -> None:
        assert isinstance(sub, FormWindow)
        assert sub.aside.isHidden()
        picks_in_a_list(window, sub, "Tradition", "A tradition of my own…")
        assert not sub.aside.isHidden() and sub.aside.text() == "Write it in full"
        typed(sub, "Name", "Bog-Seers")
        picks_in_a_list(window, sub, "Minor Hermetic Virtue", "Subtle Magic")
        picks_in_a_list(window, sub, "Major non-Hermetic Virtue", "Summon Animals")
        picks_in_a_list(window, sub, "Major Hermetic Flaw", "Study Requirement")

        QTest.mouseClick(sub.aside, Qt.MouseButton.LeftButton)
        QApplication.processEvents()
        assert not sub.aside_done
        name_field = rows(sub)["Name"]
        assert isinstance(name_field, QLineEdit) and name_field.text() == "Bog-Seers"
        with SagaReader.open(path) as saga:
            assert saga.saga_sources() == ()

        QTest.mouseClick(sub.aside, Qt.MouseButton.LeftButton)
        QApplication.processEvents()
        assert sub.aside_done

    expected_house = ("Subtle Magic", "Summon Animals", "Study Requirement")
    answers(
        window,
        _pick_house("Ex Miscellanea"),
        drive_quick,
        _finish_full("Bog-Seers", button="Cancel", house_labels=expected_house),
        _finish_full(
            "Bog-Seers", button="Save", founder="Eadric", house_labels=expected_house
        ),
    )
    press_on(window.page(), "Edit House")
    with SagaReader.open(path) as saga:
        [hr] = saga.saga_sources()
        alys = saga.get(Character, "alys").record
    assert (hr.abbreviation, hr.title) == ("HR", "House Rules")
    assert alys.house == "house_ex_miscellanea"
    assert alys.tradition_id == "house_rules:tradition_bog_seers"
    assert alys.tradition_name == ""

    window.open_character("giles")
    QApplication.processEvents()
    answers(
        window,
        _pick_house("A tradition of my own…"),
        _drive_choose_tradition_quick("Reed-Keepers"),
        _finish_full("Reed-Keepers", button="Save", founder="Wulf"),
    )
    press_on(window.page(), "Choose tradition")
    with SagaReader.open(path) as saga:
        giles = saga.get(Character, "giles").record
    assert (giles.tradition_id, giles.tradition_name) == (
        "house_rules:tradition_reed_keepers",
        "",
    )


def test_gui_traditions_and_full_form_light_and_dark_render(
    window: MainWindow, sagas: Path
) -> None:
    """Traditions page and Add a Magical Tradition render cleanly in both
    light and dark Scriptorum palettes with non-empty frames and no errors."""
    path = new_saga(sagas, ALYS, info=INFO)
    practice(path, sagas, PACK_FEN)
    for dark in (False, True):
        window.choose_theme("Scriptorum", dark)
        _open_traditions(window, path)
        _choose(window, "Fen-Wardens")
        shot = window.grab().toImage()
        assert not shot.isNull() and shot.format() != QImage.Format.Format_Invalid

        rendered: list[bool] = []
        answers(window, _snap_form(rendered))
        press_on(_page(window), "Add", "traditions")
        assert rendered == [True]


def _drive_add_with_required_abilities(box: QDialog) -> None:
    assert isinstance(box, FormWindow)
    typed(box, "Name", "Marsh-Keepers")
    field = rows(box)["Required Abilities"]
    assert isinstance(field, QPushButton) and field.text() == "None"
    before = box.ask

    def pick_abilities(chooser: QDialog) -> int:
        assert isinstance(chooser, FormWindow)
        assert chooser.windowTitle() == "Choose Required Abilities"
        chooser.show()
        details = iter(("the Fens", "Stonehenge"))

        def fill_detail(sub: QDialog) -> int:
            assert isinstance(sub, FormWindow)
            typed(sub, "Which one", next(details))
            press(sub, "Tick it")
            sub.close()
            return sub.result()

        chooser.ask = fill_detail
        listed_in(chooser)["Area Lore: (region)"].setCheckState(Qt.CheckState.Checked)
        QApplication.processEvents()
        listed_widget = chooser.findChild(QListWidget, "chooseList")
        assert listed_widget is not None
        listed_widget.setCurrentItem(listed_in(chooser)["Area Lore: (region)"])
        QApplication.processEvents()
        press_on(chooser, "Tick another copy")
        QApplication.processEvents()
        listed_in(chooser)["Animal Handling"].setCheckState(Qt.CheckState.Checked)
        QApplication.processEvents()
        press(chooser, "Choose")
        chooser.close()
        return chooser.result()

    box.ask = pick_abilities
    try:
        field.click()
        QApplication.processEvents()
    finally:
        box.ask = before
    assert field.text() == "Area Lore: the Fens, Area Lore: Stonehenge, Animal Handling"
    press(box, "Save")


def _drive_edit_pack_required_abilities(box: QDialog) -> None:
    assert isinstance(box, FormWindow)
    assert "more than this box shows" not in _plain(box)
    field = rows(box)["Required Abilities"]
    assert isinstance(field, QPushButton)
    assert field.text() == "Area Lore: the Fens, Animal Handling"
    before = box.ask

    def cancel_change(chooser: QDialog) -> int:
        assert isinstance(chooser, FormWindow)
        chooser.show()
        listed_in(chooser)["Animal Handling"].setCheckState(Qt.CheckState.Unchecked)
        QApplication.processEvents()
        press(chooser, "Cancel")
        chooser.close()
        return chooser.result()

    box.ask = cancel_change
    try:
        field.click()
        QApplication.processEvents()
    finally:
        box.ask = before
    assert field.text() == "Area Lore: the Fens, Animal Handling"

    def untick_handling(chooser: QDialog) -> int:
        assert isinstance(chooser, FormWindow)
        chooser.show()
        listed_in(chooser)["Animal Handling"].setCheckState(Qt.CheckState.Unchecked)
        QApplication.processEvents()
        press(chooser, "Choose")
        chooser.close()
        return chooser.result()

    box.ask = untick_handling
    try:
        field.click()
        QApplication.processEvents()
    finally:
        box.ask = before
    assert field.text() == "Area Lore: the Fens"
    press(box, "Save")


def test_gui_tradition_form_required_abilities_add_edit_and_held_warning(
    window: MainWindow, sagas: Path
) -> None:
    """Clicking Required Abilities on Add/Edit opens Choose Required Abilities,
    supports blanked Abilities (and Tick another copy) plus plain Abilities,
    keeps prior selection on Cancel, shows no unexposed note when only required
    Abilities are set, and warns disclosure-safely before applying Required
    Abilities edits on held traditions."""
    pack_with_ab = {
        **PACK_FEN,
        "required": {
            "entries": [{"id": "vf_second_sight"}],
            "abilities": [
                {"id": "ab_area_lore", "detail": "the Fens"},
                {"id": "ab_animal_handling"},
            ],
        },
    }
    alys_in = replace(
        ALYS, house="house_ex_miscellanea", tradition_id="practice:fen_trad"
    )
    hidden_in = replace(
        HIDDEN, house="house_ex_miscellanea", tradition_id="practice:fen_trad"
    )
    path = new_saga(sagas, alys_in, hidden_in, info=INFO)
    practice(path, sagas, pack_with_ab)
    _open_traditions(window, path)

    titles = answers(window, _drive_add_with_required_abilities)
    press_on(_page(window), "Add", "traditions")
    assert titles == ["Add a Magical Tradition"]
    details = _choose(window, "Marsh-Keepers")
    assert all(
        each in details
        for each in ("Area Lore: the Fens", "Area Lore: Stonehenge", "Animal Handling")
    )

    _choose(window, "Fen-Wardens")
    titles = answers(
        window,
        _drive_edit_pack_required_abilities,
        _asked("Save anyway", "Alys", "A character another storyguide runs"),
    )
    press_on(_page(window), "Edit", "traditions")
    assert titles == ["Edit Fen-Wardens", "Save changes to Fen-Wardens?"]
    updated_details = _choose(window, "Fen-Wardens")
    assert "Area Lore: the Fens" in updated_details
    assert "Animal Handling" not in updated_details
