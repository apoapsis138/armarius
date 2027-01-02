"""What Plan Season asks of whoever reads, writes or copies a book, and of a score
that stops, by mouse and by keyboard (DE pp. 83, 106-110 and 379-381)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    open_chapter,
    picks_in_a_list,
    press,
    press_on,
    rows,
    saga,
    sagas_fixture,  # noqa: F401
    typed,
    window_fixture,  # noqa: F401
    words,
)
from lesson_kit import HALL, HOME, LATIN, person, scores
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QTableView
from season_kit import plans

from armarius.gui.form_window import FormWindow
from armarius.gui.widgets import codex_of
from armarius.gui.window import MainWindow
from armarius.records import (
    AbilityXp,
    ArtXp,
    Book,
    Character,
    NewBook,
    PlanSubject,
    TakenEntry,
)

CREO = PlanSubject(art="creo")
LEANDRO = person(
    "leandro",
    "Leandro",
    type="magus",
    gifted=True,
    covenant_id="home",
    communication=-1,
    abilities=scores(dead_language=5, artes_liberales=1, magic_theory=1),
    arts=(ArtXp(art="creo", xp=55),),
)
SEEDS = Book(
    id="seeds",
    title="Seeds",
    kind="tractatus",
    subject=CREO,
    quality=9,
    language="Latin",
    covenant_id="home",
)
FLAME = replace(SEEDS, id="flame", title="On Flame", quality=10)
BEGUN = Book(
    id="begun",
    title="On Making",
    kind="summa",
    subject=CREO,
    quality=5,
    level=5,
    language="Latin",
    author="Leandro",
    author_id="leandro",
    character_id="leandro",
    points=4,
    maker_id="leandro",
)


def _ask(window: MainWindow, label: str, does: Callable[[FormWindow], None]) -> None:
    def asked(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        does(box)

    window.open_character("leandro")
    open_chapter(window, "Planning")
    answers(window, asked)
    codex = codex_of(window.page())
    assert codex is not None
    shown = codex.pages.currentWidget()
    assert shown is not None
    press_on(shown, label, "this_season")


def _list(box: FormWindow, label: str, nth: int) -> QComboBox:
    """The short list with that label, or the one that many after it."""
    fields = [each for each in box.grid.parentWidget().findChildren(QComboBox)]
    first = rows(box)[label]
    assert isinstance(first, QComboBox)
    return fields[fields.index(first) + nth]


def _chooses(
    box: FormWindow, label: str, name: str, *, by_key: bool, nth: int = 0
) -> None:
    """Choose what starts with `name` in that `_list`."""
    field = _list(box, label, nth)
    at = field.findText(name, Qt.MatchFlag.MatchStartsWith)
    assert at >= 0, name
    if by_key:
        field.setFocus(Qt.FocusReason.TabFocusReason)
        QTest.keyClick(field, Qt.Key.Key_Home)
        for _ in range(at):
            QTest.keyClick(_list(box, label, nth), Qt.Key.Key_Down)
    else:
        field.showPopup()
        view = field.view()
        where = view.visualRect(field.model().index(at, 0)).center()
        QTest.mouseClick(
            view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier(0), where
        )
    assert _list(box, label, nth).currentText().startswith(name)


def _ticks(box: FormWindow, label: str, *, by_key: bool) -> None:
    field = rows(box)[label]
    assert isinstance(field, QCheckBox) and not field.isChecked()
    if by_key:
        field.setFocus(Qt.FocusReason.TabFocusReason)
        QTest.keyClick(field, Qt.Key.Key_Space)
    else:
        box_at = QPoint(8, field.height() // 2)
        QTest.mouseClick(
            field, Qt.MouseButton.LeftButton, Qt.KeyboardModifier(0), box_at
        )
    again = rows(box)[label]
    assert isinstance(again, QCheckBox) and again.isChecked()


def _row(box: FormWindow, title: str) -> list[list[str]]:
    (view,) = [
        each for each in box.findChildren(QTableView) if each.accessibleName() == title
    ]
    model = view.model()
    return [
        [str(model.index(row, at).data()) for at in range(model.columnCount())]
        for row in range(model.rowCount())
    ]


@pytest.mark.parametrize("by_key", [False, True])
def test_a_summa_is_written_or_gone_on_with(
    window: MainWindow, sagas: Path, by_key: bool
):
    path = saga(sagas, records=(HALL, HOME, LEANDRO, BEGUN))
    window.open_saga(path)

    def goes_on(box: FormWindow) -> None:
        picks_in_a_list(window, box, "Activity", "Writing")
        assert "Write a" not in rows(box)
        assert _row(box, "The work") == [["5", "4", "5", "1"]]
        press(box, "Save")

    _ask(window, "Plan", goes_on)
    (plan,) = plans(path, "leandro")
    assert plan.making_id == "begun"

    def writes(box: FormWindow) -> None:
        _chooses(box, "Book", "(a new book)", by_key=by_key)
        _chooses(box, "Write a", "Tractatus", by_key=by_key)
        assert "Level" not in rows(box)
        _chooses(box, "Write a", "Summa", by_key=by_key)
        picks_in_a_list(window, box, "On", "Creo")
        typed(box, "Title", "On Flames")
        typed(box, "Level", "4")
        assert _row(box, "The work") == [["6", "0", "4", "1"]]
        assert "Up to half your score." in words(box)
        press(box, "Save")

    _ask(window, "Edit", writes)
    (plan,) = plans(path, "leandro")
    assert plan.work and plan.making_id is None
    assert plan.work.exposure == (LATIN,)
    assert plan.work.begins == NewBook(
        title="On Flames", kind="summa", subject=CREO, level=4, language="Latin"
    )


@pytest.mark.parametrize("by_key", [False, True])
def test_three_tractatus_are_picked_to_copy(
    window: MainWindow, sagas: Path, by_key: bool
):
    path = saga(sagas, records=(HALL, HOME, LEANDRO, SEEDS, FLAME))
    window.open_saga(path)

    def copies(box: FormWindow) -> None:
        picks_in_a_list(window, box, "Activity", "Copying")
        _chooses(box, "Book", "Seeds", by_key=by_key)
        assert _row(box, "The copy") == [["9", "1"]]
        _chooses(box, "Copy it", "Quickly", by_key=by_key)
        _chooses(box, "…and", "On Flame", by_key=by_key)
        assert _row(box, "The copies")[-1] == ["On Flame", "9", "1"]
        press(box, "Save")

    _ask(window, "Plan", copies)
    (plan,) = plans(path, "leandro")
    assert plan.work and plan.work.quickly
    assert plan.source_ids == ("seeds", "flame")


def _with(*held: str) -> Character:
    """Leandro with those as well."""
    more = tuple(TakenEntry(id=each, copy_id=each) for each in held)
    return replace(LEANDRO, virtues_and_flaws=(*LEANDRO.virtues_and_flaws, *more))


@pytest.mark.parametrize("by_key", [False, True])
def test_arts_are_picked_and_an_arts_presence_ticked_to_read(
    window: MainWindow, sagas: Path, by_key: bool
):
    who = _with("vf_secondary_insight", "vf_study_bonus")
    path = saga(sagas, records=(HALL, HOME, who, SEEDS))
    window.open_saga(path)

    def reads(box: FormWindow) -> None:
        picks_in_a_list(window, box, "Activity", "Reading")
        _chooses(box, "Book", "Seeds", by_key=by_key)
        for nth, each in enumerate(("Animal", "Aquam", "Auram", "Corpus")):
            _chooses(box, "Secondary Insight", each, by_key=by_key, nth=nth)
        given = _row(box, "This Season Would Give")
        assert [each[1] for each in given] == ["+9 xp", *["+1 xp"] * 4]
        _ticks(box, "In the presence of the Art", by_key=by_key)
        assert _row(box, "This Season Would Give")[0][1] == "+11 xp"
        press(box, "Save")

    _ask(window, "Plan", reads)
    (plan,) = plans(path, "leandro")
    assert plan.activity and plan.activity.in_presence_of_art
    assert plan.activity.secondary_insight_arts == (
        "animal",
        "aquam",
        "auram",
        "corpus",
    )


@pytest.mark.parametrize("by_key", [False, True])
def test_a_score_that_stops_is_allowed_to_rise(
    window: MainWindow, sagas: Path, by_key: bool
):
    wise = AbilityXp(id="ab_enigmatic_wisdom", xp=74)
    who = replace(_with("vf_gorgiastic"), abilities=(*LEANDRO.abilities, wise))
    path = saga(sagas, records=(HALL, HOME, who))
    window.open_saga(path)

    def watches(box: FormWindow) -> None:
        picks_in_a_list(window, box, "Activity", "Exposure")
        picks_in_a_list(window, box, "Experience in", "Enigmatic Wisdom")
        assert "Stopped at 4 by Gorgiastic." in words(box)
        _ticks(box, "Allow Enigmatic Wisdom above 4", by_key=by_key)
        assert "Stopped at 4 by Gorgiastic." not in words(box)
        assert _row(box, "This Season Would Give")[0][1] == "+2 xp"
        press(box, "Save")

    _ask(window, "Plan", watches)
    (plan,) = plans(path, "leandro")
    assert plan.limit_lifted
