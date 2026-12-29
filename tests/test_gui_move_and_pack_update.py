"""Desktop flows for Move to Source and three-way Content pack conflict
resolution on the Saga Content page."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import writer_on
from gui_kit import (
    answers,
    app_fixture,
    buttons_of,
    click_rail,
    listed_in,
    pick,
    press,
    press_on,
    rows,
    sagas_fixture,
    window_fixture,
)
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QListWidget,
    QPushButton,
    QScrollArea,
)
from sources_kit import (
    FEN_LORE,
    MARSH_BORN,
    NIGHT_LORE,
    answer,
    pack,
    played,
    practice,
)
from test_gui_saga_content import (
    ALYS,
    GUNNAR,
    OFTEN,
    content,
    from_folder_fixture,
    house_rules,
    made,
    naming,
    page,
    plain,
    sources,
    told,
)

from armarius.catalog import VirtueOrFlaw
from armarius.commands import (
    Applied,
    DeleteHouseRule,
    Desk,
    SaveHouseRule,
    SeenEntry,
    draft_of,
)
from armarius.gui.content_page import SagaContentPage
from armarius.gui.form_window import TALLEST, FormWindow
from armarius.gui.listed_field import ListedField
from armarius.gui.window import MainWindow
from armarius.port import saga_content_view
from armarius.seats import Viewer
from armarius.store import SagaReader

__all__ = [
    "app_fixture",
    "from_folder_fixture",
    "sagas_fixture",
    "window_fixture",
]


def _tick_house_rules(box: FormWindow, drive: Callable[[FormWindow], object]) -> None:
    """Open the Move to Source House rules chooser and apply `drive`."""

    def choose(chooser: QDialog) -> None:
        assert isinstance(chooser, FormWindow)
        assert chooser.windowTitle() == "Choose House Rules"
        chooser.show()
        drive(chooser)
        press(chooser, "Choose")

    box.ask = choose
    field = rows(box)["House rules"]
    assert isinstance(field, QPushButton)
    field.click()


def _drive_move_dialog(box: QDialog) -> None:
    assert isinstance(box, FormWindow)
    dest = rows(box)["Move to"]
    assert isinstance(dest, QComboBox) and dest.currentText() == "House Rules (HR)"
    press(box, "Move")
    assert box.isVisible()
    assert "Choose at least one House rule to move." in "\n".join(plain(box))

    def pick_with_held(chooser: FormWindow) -> None:
        listed = chooser.findChild(QListWidget)
        field = chooser.findChild(ListedField)
        assert listed is not None and field is not None
        listed.setCurrentItem(listed_in(chooser)["Marsh-Born"])
        assert "Alys" in field.facts.text() and "Gunnar" not in field.facts.text()
        listed_in(chooser)["Marsh-Born"].setCheckState(Qt.CheckState.Checked)
        listed_in(chooser)["Fen Lore"].setCheckState(Qt.CheckState.Checked)

    _tick_house_rules(box, pick_with_held)
    picker_btn = rows(box)["House rules"]
    assert isinstance(picker_btn, QPushButton)
    assert picker_btn.text() == "Marsh-Born, Fen Lore"
    press(box, "Move")
    assert box.isVisible()
    err = box.error.text()
    assert "Alys" in err and "another storyguide" in err and "Gunnar" not in err

    def pick_unheld(chooser: FormWindow) -> None:
        listed_in(chooser)["Marsh-Born"].setCheckState(Qt.CheckState.Unchecked)
        listed_in(chooser)["Restless"].setCheckState(Qt.CheckState.Checked)

    _tick_house_rules(box, pick_unheld)
    press(box, "Move")


@pytest.mark.shows("tab/content/House Rules | House Rules > Move to Source")
@pytest.mark.shows("page/character | move_to_source (More action)")
def test_a_storyguide_moves_house_rules_between_sources(
    window: MainWindow, sagas: Path
):
    hidden = replace(GUNNAR, known=False, storyguide_id="sg1")
    path = made(sagas, ALYS, hidden)
    practice(path, sagas, MARSH_BORN, FEN_LORE, OFTEN)
    house_rules(window, path)
    assert "Move to Source" not in buttons_of(page(window), "house_rules")

    click_rail(page(window).codex, "Books")
    answers(window, naming("Create", ("HR", "House Rules")))
    press_on(page(window), "New Source")
    click_rail(page(window).codex, "House Rules")
    assert [*buttons_of(page(window), "house_rules")] == [
        "Add",
        "Edit",
        "Delete",
        "Move to Source",
    ]

    titles = answers(window, _drive_move_dialog)
    press_on(page(window), "Move to Source", "house_rules")
    assert titles == ["Move to Source"]
    after = sources(path)
    assert [e.id for e in after["Practice Pack"].entries] == ["practice:marsh_born"]
    assert set(after["Practice Pack"].deleted_ids) == {
        "practice:fen_lore",
        "practice:restless",
    }
    moved = after["House Rules"].entries
    assert {e.id for e in moved} == {"house_rules:fen_lore", "house_rules:restless"}
    assert all(e.delivered is None for e in moved)

    with SagaReader.open(path) as saga:
        view = saga_content_view(saga, Viewer("ana", "player"), window.loaded_catalog())
    shown = SagaContentPage(view, window.palette_, lambda _: None, lambda: None)
    assert shown.codex.open_chapter("House Rules")
    assert not buttons_of(shown, "house_rules")


def _resolve_pack_conflicts(box: QDialog) -> None:
    assert isinstance(box, FormWindow)
    assert box.height() <= TALLEST
    scroll = box.findChild(QScrollArea)
    inner = None if scroll is None else scroll.widget()
    assert scroll is not None and inner is not None and inner.isAncestorOf(box.says)
    assert not inner.isAncestorOf(box.error)
    QApplication.processEvents()
    vbar = scroll.verticalScrollBar()
    assert vbar.maximum() > 0
    vbar.setValue(vbar.maximum())
    QApplication.processEvents()
    bottom = box.says.mapTo(scroll.viewport(), box.says.rect().bottomLeft()).y()
    assert bottom <= scroll.viewport().height()
    shown = "\n".join(plain(box))
    assert "Stayed deleted" in shown and "Ability: Fen Lore" in shown
    assert "Conflicts" in shown
    for label in (
        "Virtue: Marsh-Born",
        "Flaw: Restless",
        "Virtue: Peat Walker",
        "Virtue: Reed Singer",
    ):
        combo = rows(box)[label]
        assert isinstance(combo, QComboBox) and combo.currentData() == "saga"
    pick(box, "Flaw: Restless", "pack")
    pick(box, "Virtue: Peat Walker", "pack")
    press(box, "Replace")
    assert box.isVisible()
    assert "practice:fen_lore" in box.error.text()
    pick(box, "Flaw: Restless", "saga")
    press(box, "Replace")


def test_a_pack_conflict_dialog_scrolls_and_resolves_keep_or_take(
    window: MainWindow, sagas: Path, from_folder: Callable[[Path], None]
):
    peat = {
        **MARSH_BORN,
        "id": "practice:peat_walker",
        "name": "Peat Walker",
        "text": "Steadfast across wet bog.",
    }
    reed = {
        **MARSH_BORN,
        "id": "practice:reed_singer",
        "name": "Reed Singer",
        "text": "Pipes in the reeds.",
    }
    path = made(sagas)
    practice(path, sagas, MARSH_BORN, FEN_LORE, OFTEN, peat, reed)

    with writer_on(path) as writer:
        src = sources(path)["Practice Pack"]
        by_id = {e.id: e for e in src.entries}
        catalog = played(writer, path)
        for eid, local_text in (
            ("practice:marsh_born", "Saga text for Marsh-Born."),
            ("practice:restless", "Saga text for Restless."),
            ("practice:peat_walker", "Saga text for Peat Walker."),
            ("practice:reed_singer", "Saga text for Reed Singer."),
        ):
            kept = by_id[eid]
            parsed = catalog.entries[eid]
            assert isinstance(parsed, VirtueOrFlaw)
            draft = replace(
                draft_of(parsed),
                text=local_text,
                summary=f"Saga summary for {parsed.name} on the fen.",
            )
            assert isinstance(
                answer(
                    writer,
                    SaveHouseRule(
                        actor=Desk(),
                        source_id=src.id,
                        draft=draft,
                        entry_id=eid,
                        instead_of=kept.entry,
                    ),
                ),
                Applied,
            )
        assert isinstance(
            answer(
                writer,
                DeleteHouseRule(
                    actor=Desk(),
                    source_id=src.id,
                    entry_id="practice:fen_lore",
                    instead_of=SeenEntry.of(by_id["practice:fen_lore"]),
                ),
            ),
            Applied,
        )
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(actor=Desk(), source_id=src.id, draft=NIGHT_LORE),
            ),
            Applied,
        )

    content(window, path)
    newer = pack(
        sagas / "conflicts",
        {
            **MARSH_BORN,
            "text": "Pack v2 Marsh-Born with a longer description.",
            "summary": "Pack v2 Marsh-Born summary.",
        },
        {
            **OFTEN,
            "text": "Pack v2 Restless with a longer description.",
            "summary": "Pack v2 Restless summary.",
            "grants": {"abilities": [{"id": "practice:fen_lore"}]},
        },
        {
            **peat,
            "text": "Pack v2 Peat Walker.",
            "summary": "Pack v2 Peat Walker summary.",
        },
        {
            **reed,
            "text": "Pack v2 Reed Singer with a longer description.",
            "summary": "Pack v2 Reed Singer summary.",
        },
        FEN_LORE,
    )

    titles = answers(window, _resolve_pack_conflicts)
    from_folder(newer)
    assert titles == ["Replace Practice Pack?"]

    after = {e.id: json.loads(e.entry) for e in sources(path)["Practice Pack"].entries}
    assert after["practice:marsh_born"]["text"] == "Saga text for Marsh-Born."
    assert after["practice:restless"]["text"] == "Saga text for Restless."
    assert after["practice:peat_walker"]["text"] == "Pack v2 Peat Walker."
    assert "practice:fen_lore" not in after
    assert "practice:ab_night_lore" in after

    clash = pack(
        sagas / "clash",
        {**MARSH_BORN, "text": "Pack v2 Marsh-Born."},
        {**FEN_LORE, "id": "practice:ab_night_lore", "name": "Night Lore"},
    )
    notice_titles = answers(
        window,
        told("Night Lore", "Move or delete the saga's copy first"),
    )
    from_folder(clash)
    assert notice_titles == ["Pack not imported"]
