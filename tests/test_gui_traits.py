"""Personality Traits and Reputations on the desktop: written on the Creation
Worksheet, then changed and rolled with on the Character sheet.

Books cited:
- Personality rolls, Reputations and their rolls: Ars Magica Fifth Edition:
  Definitive Edition, pp. 28-29 and 386
- The Trait that Berserk gives: the same, p. 72
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from html import escape
from pathlib import Path

import pytest
from gui_kit import (
    WAIT,
    answers,
    app_fixture,  # noqa: F401
    button_of,
    buttons_of,
    click_rail,
    click_row,
    pick,
    press,
    press_on,
    rows,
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
    QCheckBox,
    QComboBox,
    QDialog,
    QMenu,
    QTableView,
    QWidget,
)

from armarius.commands import Applied, Desk, Put, RecordsRead
from armarius.gui import pictures
from armarius.gui.form_window import FormWindow
from armarius.gui.score_bars import Band
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import Character, PersonalityTrait, Reputation, TakenEntry
from armarius.seats import Viewer
from armarius.store import SagaReader

#: Words that would be bold if they were taken for markup.
SLY = "<b>Sly</b> [b]one[/b]"
PIA = Character(
    id="ch-pia",
    name="Pia",
    type="magus",
    owner="ana",
    known=True,
    play_state="In Creation",
    personality_traits=(PersonalityTrait(name=SLY, score=-1),),
    virtues_and_flaws=(
        TakenEntry(id="vf_hermetic_prestige", copy_id="p"),
        TakenEntry(id="vf_berserk"),
    ),
)
LOCAL, CHURCH = "table_reputation_local", "table_reputation_ecclesiastical"
TRAITS, REPUTATIONS = "personality_traits", "reputations"
type Drive = Callable[[QDialog], None]


class Faces:
    """Dice that fall on what they are told to; a 10 is the 0."""

    entered = False

    def __init__(self) -> None:
        self.next: list[int] = []

    def asking(self, need: object) -> None:
        pass

    def face(self, sides: int) -> int:
        return self.next.pop(0)


def _codex(window: MainWindow) -> Codex:
    codex = window.page().findChild(Codex)
    assert codex is not None
    return codex


def _shown(window: MainWindow) -> QWidget:
    shown = _codex(window).pages.currentWidget()
    assert shown is not None
    return shown


def _press(window: MainWindow, label: str, section: str, *drives: Drive) -> list[str]:
    """Press a section's button; what each box it opens is titled."""
    titles = answers(window, *drives)
    press_on(_shown(window), label, section)
    assert len(titles) == len(drives)
    return titles


def _choose(window: MainWindow, name: str, of: int = 1) -> None:
    """Choose the first of the `of` bars with that name."""
    band, *others = [
        band
        for band in _shown(window).findChildren(Band)
        if band.accessibleName() == name
    ]
    assert len(others) == of - 1
    QTest.mouseClick(band, Qt.MouseButton.LeftButton)
    assert band.chosen


def _write(confirm: str = "Save", bad: bool = False, **said: str) -> Drive:
    """Type `said` in the lines so named, then press `confirm`."""

    def drive(box: QDialog) -> None:
        for label, words_ in said.items():
            typed(box, label, words_)
        if bad:
            tick = rows(box).get("Bad Reputation?") or box.findChild(QCheckBox)
            assert isinstance(tick, QCheckBox)
            tick.click()
        press(box, confirm)

    return drive


def _reads(*expected: str) -> Drive:
    """A result box that says so."""

    def drive(box: QDialog) -> None:
        said = "\n".join(words(box))
        assert all(each in said for each in expected), said
        press(box, "OK")

    return drive


def _saved(path: Path) -> Character:
    with SagaReader.open(path) as reader:
        return reader.get(Character, PIA.id).record


def _as_their_player(
    window: MainWindow, path: Path, dice: Faces, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A player changes the Traits, and rolls, but not their Reputations."""
    assert window.saga is not None
    writer = window.saga.writer
    writer.admit("ana", "player")
    monkeypatch.setattr(window, "viewer", Viewer("ana", "player"))
    window.open_character(PIA.id)
    assert list(buttons_of(_shown(window), REPUTATIONS)) == ["Roll"]
    die = pictures.icon("d10", window.palette_["label"], 14).pixmap(14, 14).toImage()
    across, down = range(die.width()), range(die.height())
    assert any(die.pixelColor(x, y).alpha() for x in across for y in down)
    for section in (TRAITS, REPUTATIONS):
        roll = button_of(_shown(window), "Roll", section)
        assert roll.icon().pixmap(14, 14).toImage() == die
    _choose(window, "Brave")
    _press(window, "Edit", TRAITS, _write(Score="2"))
    brave = PersonalityTrait(name="Brave", score=2)
    assert _saved(path).personality_traits == (brave,)
    dice.next = [4]
    _press(window, "Roll", TRAITS, _write("Roll"), _reads("Brave +2 = 6 vs 6"))

    # Another of that name, written meanwhile, isn't the one they agreed to lose.
    timid = replace(brave, score=-2)

    def changed_meanwhile(box: QDialog) -> None:
        with SagaReader.open(path) as reader:
            stored = reader.get(Character, PIA.id)
        put = Put(
            actor=Desk(),
            read=RecordsRead({PIA.id: stored.version}),
            record=replace(stored.record, personality_traits=(timid,)),
            words="Pia is Brave no more.",
        )
        assert isinstance(writer.submit(put).result(WAIT), Applied)
        press(box, "Delete")
        assert box.isVisible() and not box.confirm.isEnabled()

    _choose(window, "Brave")
    _press(window, "Delete", TRAITS, changed_meanwhile)
    assert _saved(path).personality_traits == (timid,)


def _given_by_a_virtue(window: MainWindow, dice: Faces) -> None:
    """What a Virtue gives can be rolled with, and isn't theirs to change."""
    _choose(window, "Angry")
    assert "Given by: Berserk (DE p. 72)" in " ".join(words(_codex(window).inspector))
    dice.next = [4]
    _press(window, "Roll", TRAITS, _write("Roll"), _reads("Angry +2 = 6 vs 6"))
    for name, section in (("Angry", TRAITS), ("Hermetic Prestige", REPUTATIONS)):
        _choose(window, name)
        for change in ("Edit", "Delete"):
            assert not button_of(_shown(window), change, section).isEnabled()


def _two_of_one_name(window: MainWindow, path: Path) -> None:
    """Two bad ones of a name are told apart by type, and only one is meant."""

    def another(box: QDialog) -> None:
        pick(box, "Type", CHURCH)
        _write(Name="Reckless", bad=True)(box)

    def told_apart(box: QDialog) -> None:
        field = rows(box)["Replaces"]
        assert isinstance(field, QComboBox)
        said = [field.itemText(at) for at in range(field.count())]
        assert said[1:] == ["Reckless (Local)", "Reckless (Ecclesiastical)"]
        assert field.currentIndex() == 1
        typed(box, "Name", "Reckless")
        pick(box, "Type", LOCAL)
        assert "another name or type" in box.says.text()
        press(box, "Cancel")

    _press(window, "Add", REPUTATIONS, another)
    _choose(window, "Steady")
    assert "Reckless (Local)" in " ".join(words(_codex(window).inspector))
    _press(window, "Edit", REPUTATIONS, told_apart)
    _choose(window, "Reckless (bad)", of=2)
    _press(window, "Delete", REPUTATIONS, lambda box: press(box, "Delete"))
    steady, church = _saved(path).reputations
    assert (steady.replaces, church.type) == ("", CHURCH)


@pytest.mark.shows("tab/worksheet/Finishing Touches | Add a Personality Trait")
@pytest.mark.shows("tab/worksheet/Finishing Touches | Add a Reputation")
@pytest.mark.shows("tab/worksheet/Finishing Touches | Edit")
@pytest.mark.shows("tab/worksheet/Finishing Touches | Delete")
@pytest.mark.shows(
    "tab/character/Description | Personality Traits: Add, Edit and Remove"
)
@pytest.mark.shows("tab/character/Description | Reputations: Add, Edit and Remove")
@pytest.mark.shows(
    "tab/character/Description | "
    "Description > Personality Traits: trait_roll (More action)"
)
@pytest.mark.shows("dialog/trait-roll")
@pytest.mark.shows("dialog/trait-roll | Personality Trait roll")
@pytest.mark.shows("dialog/reputation-roll")
@pytest.mark.shows("page/character | reputation_roll (More action)")
@pytest.mark.shows(
    "page/character | Inspector: Reputation reach and the name it replaces"
)
def test_traits_and_reputations_are_written_on_the_worksheet_and_rolled_on_the_sheet(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    dice = Faces()
    monkeypatch.setattr("armarius.gui.open_saga.SystemDice", lambda: dice)
    path = saga(sagas, records=(PIA,))
    window.open_saga(path)
    window.open_worksheet(PIA.id)
    click_rail(_codex(window), "Finishing Touches")

    _press(window, "Add a Personality Trait", TRAITS, _write(Name="Brave"))
    _press(window, "Add a Reputation", REPUTATIONS, _write(Name="Rash", bad=True))
    click_row(_shown(window), "Brave")
    _press(window, "Edit", TRAITS, _write(Score="3"))
    click_row(_shown(window), SLY)

    def as_written(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert f"Delete {escape(SLY)}?" in box.says.text()
        press(box, "Delete")

    assert _press(window, "Delete", TRAITS, as_written) == ["Are you sure?"]
    click_row(_shown(window), "Angry")
    for change in ("Edit", "Delete"):
        assert not button_of(_shown(window), change, TRAITS).isEnabled()
    # Row context menu on Personality Traits: Brave has Edit, Delete, separator,
    # Add; Angry (given by Berserk) has only Add with no leading separator.
    traits_view, reps_view = _shown(window).findChildren(QTableView)
    _check_finishing_menus_and_keys(window, traits_view, reps_view)
    pia = _saved(path)
    assert pia.personality_traits == (PersonalityTrait(name="Brave", score=3),)
    rash = Reputation(content="Rash", type=LOCAL, bad=True, xp=5)
    assert pia.reputations == (rash,)

    window.open_character(PIA.id)

    def mended(box: QDialog) -> None:
        pick(box, "Type", "table_reputation_hermetic")
        pick(box, "Replaces", f"{LOCAL} rash")
        _write(Name="Steady", Score="2", Reaches="the Rhine Tribunal")(box)

    _press(window, "Add", REPUTATIONS, mended)
    _choose(window, "Steady")
    told = " ".join(words(_codex(window).inspector))
    assert "the Rhine Tribunal" in told and "Rash" in told
    _choose(window, "Rash (bad)")
    _press(window, "Edit", REPUTATIONS, _write(Name="Reckless"))
    assert [held.replaces for held in _saved(path).reputations] == ["", "Reckless"]

    _two_of_one_name(window, path)

    dice.next = [1, 4]
    line = "Stress die 1, 4 → 4 × 2 = 8, Brave +3 = 11 vs 9: succeeds by 2."
    rolled = _write("Roll", **{"Ease Factor": "9"})
    _press(window, "Roll", TRAITS, rolled, _reads(line, "It holds."))
    _given_by_a_virtue(window, dice)
    dice.next = [10, 5]

    def far(box: QDialog) -> None:
        pick(box, "Where the listener is", "9")
        press(box, "Roll")

    _press(window, "Roll", REPUTATIONS, far, _reads("vs 9", "They haven't heard of"))

    _as_their_player(window, path, dice, monkeypatch)


def _menu_items(menu: QMenu) -> list[str]:
    return ["---" if a.isSeparator() else a.text() for a in menu.actions()]


def _check_finishing_menus_and_keys(
    window: MainWindow, traits_view: QTableView, reps_view: QTableView
) -> None:
    click_row(_shown(window), "Brave")
    traits_view.setFocus()
    QTest.keyClick(traits_view, Qt.Key.Key_F10, Qt.KeyboardModifier.ShiftModifier)
    menu = QApplication.activePopupWidget()
    assert isinstance(menu, QMenu)
    assert _menu_items(menu) == ["Edit", "Delete", "---", "Add a Personality Trait"]
    menu.close()

    click_row(_shown(window), "Angry")
    QTest.keyClick(traits_view, Qt.Key.Key_Menu)
    menu = QApplication.activePopupWidget()
    assert isinstance(menu, QMenu)
    assert _menu_items(menu) == ["Add a Personality Trait"]
    menu.close()
    # Delete key on a Virtue-given trait does nothing.
    QTest.keyClick(traits_view, Qt.Key.Key_Delete)

    # Right-clicking Rash (bad) selects it and shows Reputation acts; Delete key
    # opens the confirmation dialog (cancelled here).
    rash_index = reps_view.model().match(
        reps_view.model().index(0, 0), Qt.ItemDataRole.DisplayRole, "Rash (bad)", 1
    )[0]
    pos = reps_view.visualRect(rash_index).center()
    reps_view.customContextMenuRequested.emit(QPoint(pos))
    menu = QApplication.activePopupWidget()
    assert isinstance(menu, QMenu)
    assert _menu_items(menu) == ["Edit", "Delete", "---", "Add a Reputation"]
    menu.close()
    reps_view.setFocus()
    asked = answers(window, lambda box: box.reject())
    QTest.keyClick(reps_view, Qt.Key.Key_Delete)
    assert asked == ["Are you sure?"]


def test_player_on_finishing_touches_sees_no_reputation_edit_controls(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    path = saga(sagas, records=(PIA,))
    window.open_saga(path)
    assert window.saga is not None
    window.saga.writer.admit("ana", "player")
    monkeypatch.setattr(window, "viewer", Viewer("ana", "player"))
    window.open_worksheet(PIA.id)
    click_rail(_codex(window), "Finishing Touches")
    assert list(buttons_of(_shown(window), TRAITS)) == [
        "Add a Personality Trait",
        "Edit",
        "Delete",
    ]
    assert list(buttons_of(_shown(window), REPUTATIONS)) == []
    # Right-clicking Hermetic Prestige as player opens no empty menu.
    _, reps_view = _shown(window).findChildren(QTableView)
    idx = reps_view.model().index(0, 0)
    reps_view.customContextMenuRequested.emit(reps_view.visualRect(idx).center())
    assert QApplication.activePopupWidget() is None
