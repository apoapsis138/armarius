"""Export Pack and Import Pack on the Saga Content page: a Saga source as one
file, from one storyguide to another."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, new_saga, writer_on
from gui_kit import (
    WAIT,
    answers,
    app_fixture,
    button_of,
    buttons_of,
    pick,
    press,
    press_on,
    rows,
    sagas_fixture,
    typed,
    window_fixture,
    words,
)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QFileDialog
from sources_kit import FEN_LORE, MARSH_BORN, NIGHT_LORE, damage, pack, with_sources

from armarius.commands import (
    Applied,
    Command,
    DeleteHouseRule,
    Desk,
    RemoveSource,
    SaveHouseRule,
    SeenEntry,
    SwitchSource,
)
from armarius.gui.cards import ClickableCard
from armarius.gui.content_page import SAGA_CONTENT, SagaContentPage
from armarius.gui.form_window import FormWindow
from armarius.gui.notice import Notice
from armarius.gui.window import MainWindow
from armarius.records import SagaSource
from armarius.store import SagaReader

__all__ = ["app_fixture", "sagas_fixture", "window_fixture"]

type Files = Callable[[str, Path], None]
THEIRS = replace(INFO, name="Lotharingia")
WARDEN: dict[str, Any] = {
    **MARSH_BORN,
    "id": "vale:warden",
    "name": "Warden",
    "book": "Vale Pack",
    "grants": {"abilities": [{"id": "practice:fen_lore"}]},
}


@pytest.fixture(name="files")
def files_fixture(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> Files:
    """Presses that button and chooses that file."""

    def go(label: str, path: Path) -> None:
        def chosen(*_: object) -> tuple[str, str]:
            return str(path), ""

        monkeypatch.setattr(QFileDialog, "getOpenFileName", chosen)
        monkeypatch.setattr(QFileDialog, "getSaveFileName", chosen)
        press_on(page(window), label, "saga_sources")

    return go


def page(window: MainWindow) -> SagaContentPage:
    shown = window.page()
    assert isinstance(shown, SagaContentPage)
    return shown


def content(window: MainWindow, path: Path) -> None:
    window.open_saga(path)
    window.open_page(SAGA_CONTENT)


def choose(window: MainWindow, title: str) -> None:
    found = page(window).findChildren(ClickableCard)
    [card] = [each for each in found if each.accessibleName().startswith(title)]
    QTest.mouseClick(card, Qt.MouseButton.LeftButton)


def sources(path: Path) -> dict[str, SagaSource]:
    with SagaReader.open(path) as saga:
        return {source.title: source for source in saga.saga_sources()}


def submit(window: MainWindow, command: Command) -> None:
    assert window.saga is not None
    assert isinstance(window.saga.writer.submit(command).result(WAIT), Applied)


def said_of(source: SagaSource) -> dict[str, dict[str, Any]]:
    return {each.id: json.loads(each.entry) for each in source.entries}


def boxed(go: str, *said: str) -> Callable[[QDialog], None]:
    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        whole = "\n".join(words(box))
        assert all(each in whole for each in said), whole
        press(box, go)

    return drive


def notice(*said: str) -> Callable[[QDialog], None]:
    def drive(box: QDialog) -> None:
        assert isinstance(box, Notice)
        whole = "\n".join(words(box))
        assert all(each in whole for each in said), whole

    return drive


@pytest.mark.shows("tab/content/Books | Books > Saga Sources: Import Pack")
@pytest.mark.shows("tab/content/Books | Books > Saga Sources: Export Pack")
def test_a_source_goes_to_another_saga_as_one_file(
    window: MainWindow, sagas: Path, files: Files
):
    mine = new_saga(sagas, info=INFO)
    with_sources(
        mine, sagas, ("PP", "Practice Pack", pack(sagas, MARSH_BORN, FEN_LORE))
    )
    content(window, mine)
    offered = ["New Source", "Import Pack", "Import Folder"]
    offered += ["Import Events", "Suggest Events"]
    offered += ["Edit", "Export Pack", "Remove"]
    assert [*buttons_of(page(window), "saga_sources")] == offered
    assert not button_of(page(window), "Export Pack", "saga_sources").isEnabled()
    choose(window, "Practice Pack")
    sent = sagas / "Practice Pack.json"
    listed = (
        "One file for another storyguide, holding this Saga source and nothing "
        f"else of {INFO.name}.",
        "Practice Pack (PP)",
        "Marsh-Born (virtue)",
        "Fen Lore (ability)",
    )
    titles = answers(window, boxed("Cancel", *listed))
    files("Export Pack", sent)
    assert titles == ["Export Pack"] and not sent.exists()
    answers(window, boxed("Export", *listed), notice(f"saved to {sent}."))
    files("Export Pack", sent)
    assert INFO.name not in sent.read_text(encoding="utf-8")

    # Another source there has its name, its title and its abbreviation.
    theirs = new_saga(sagas, info=THEIRS)
    with_sources(theirs, sagas, ("PP", "Practice Pack", pack(sagas, MARSH_BORN)))
    content(window, theirs)

    def fill(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert list(rows(box)) == ["Abbreviation", "Title"]
        assert "already has a source called PP" in "\n".join(words(box))
        typed(box, "Abbreviation", "FP")
        typed(box, "Title", "Fen Pack")
        assert "Adds 2 House rules" in "\n".join(words(box))
        press(box, "Import")

    titles = answers(window, fill)
    files("Import Pack", sent)
    assert titles == ["Import Pack"]
    came, original = sources(theirs)["Fen Pack"], sources(mine)["Practice Pack"]
    assert (came.id, came.prefix) == (original.id, "practice_2")
    assert {each["book"] for each in said_of(came).values()} == {"Fen Pack"}
    assert len(sources(theirs)["Practice Pack"].entries) == 1
    titles = answers(window, notice("already has this copy"))
    files("Import Pack", sent)
    assert titles == ["Pack not imported"]


def test_a_newer_file_updates_the_source_it_is_a_copy_of(
    window: MainWindow, sagas: Path, files: Files
):
    """By its lasting id, whatever either is called."""
    path = new_saga(sagas, info=INFO)
    file = {
        "format": "armarius-pack",
        "format_version": 1,
        "id": "source-fen",
        "name": "practice",
        "title": "Practice Pack",
        "abbreviation": "PP",
        "needs": [],
        "entries": [MARSH_BORN, FEN_LORE],
    }
    sent = sagas / "fen.json"
    sent.write_text(json.dumps(file), encoding="utf-8")
    content(window, path)

    def renamed(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Title", "Our Fens")
        press(box, "Import")

    answers(window, renamed)
    files("Import Pack", sent)
    [came] = sources(path).values()
    ours = SaveHouseRule(
        actor=Desk(),
        source_id=came.id,
        entry_id="practice:fen_lore",
        instead_of=came.entries[1].entry,
        draft=NIGHT_LORE,
    )
    newer = file | {
        "name": "marsh",
        "title": "Marsh Pack",
        "entries": [
            {**MARSH_BORN, "id": "marsh:marsh_born", "book": "Marsh Pack"},
            {
                **FEN_LORE,
                "id": "marsh:fen_lore",
                "book": "Marsh Pack",
                "text": "Reeds and eels.",
            },
        ],
    }
    sent.write_text(json.dumps(newer), encoding="utf-8")
    titles = answers(window, boxed("Replace", "Fen Lore"))
    files("Import Pack", sent)
    assert titles == ["Replace Our Fens?"]
    [kept] = sources(path).values()
    said = said_of(kept)
    assert (kept.id, kept.prefix, kept.title) == ("source-fen", "practice", "Our Fens")
    assert said["practice:fen_lore"]["text"] == "Reeds and eels."
    assert {each["book"] for each in said.values()} == {"Our Fens"}

    # What was changed here meanwhile stays, unless the newer one is picked.
    [now] = sources(path).values()
    submit(window, replace(ours, instead_of=now.entries[1].entry))
    entries = [{**each, "summary": "Newer."} for each in newer["entries"]]
    sent.write_text(json.dumps(newer | {"entries": entries}), encoding="utf-8")
    answers(window, boxed("Replace", "Conflicts", "Night Lore"))
    files("Import Pack", sent)
    [kept] = sources(path).values()
    said = said_of(kept)
    assert said["practice:marsh_born"]["summary"] == "Newer."
    assert said["practice:fen_lore"]["name"] == "Night Lore"
    assert "summary" not in said["practice:fen_lore"]


def test_a_file_that_uses_another_source_finds_it_or_says_what_is_missing(
    window: MainWindow, sagas: Path, files: Files
):
    mine = new_saga(sagas, info=INFO)
    with_sources(
        mine,
        sagas,
        ("PP", "Practice Pack", pack(sagas, FEN_LORE)),
        ("VP", "Vale Pack", pack(sagas, WARDEN, name="vale")),
    )
    content(window, mine)
    sent = {title: sagas / f"{title}.json" for title in ("Practice Pack", "Vale Pack")}
    named = "The file also names: "

    def names_none(box: QDialog) -> None:
        assert named not in "\n".join(words(box))
        press(box, "Export")

    names_one = boxed("Export", f"{named}Practice Pack")
    for title, export in (("Practice Pack", names_none), ("Vale Pack", names_one)):
        choose(window, title)
        answers(window, export, notice("saved"))
        files("Export Pack", sent[title])
    theirs = new_saga(sagas, info=THEIRS)
    # Its own source of that name isn't the one that is meant.
    with_sources(theirs, sagas, ("OP", "Other Pack", pack(sagas, FEN_LORE)))
    content(window, theirs)
    titles = answers(window, notice("entries from Practice Pack", "Import that source"))
    files("Import Pack", sent["Vale Pack"])
    assert titles == ["Pack not imported"] and "Vale Pack" not in sources(theirs)
    unsaid = json.loads(sent["Vale Pack"].read_text(encoding="utf-8")) | {"needs": []}
    (sagas / "unsaid.json").write_text(json.dumps(unsaid), encoding="utf-8")
    titles = answers(window, notice("a source it doesn't name"))
    files("Import Pack", sagas / "unsaid.json")
    assert titles == ["Pack not imported"] and "Vale Pack" not in sources(theirs)
    for path in sent.values():
        answers(window, boxed("Import"))
        files("Import Pack", path)
    [came] = said_of(sources(theirs)["Vale Pack"]).values()
    assert came["grants"]["abilities"][0]["id"] == "practice_2:fen_lore"


def test_a_copy_sent_back_to_its_author_asks_of_each_rule_that_differs(
    window: MainWindow, sagas: Path, files: Files
):
    path = new_saga(sagas, info=INFO)
    with_sources(path, sagas, ("PP", "Practice Pack", pack(sagas, FEN_LORE)))
    with writer_on(path) as writer:
        [source] = sources(path).values()
        command = SaveHouseRule(actor=Desk(), source_id=source.id, draft=NIGHT_LORE)
        assert isinstance(writer.submit(command).result(WAIT), Applied)
    content(window, path)
    choose(window, "Practice Pack")
    sent = sagas / "fen.json"
    answers(window, boxed("Export"), notice("saved"))
    files("Export Pack", sent)
    titles = answers(window, notice("already has this copy"))
    files("Import Pack", sent)
    assert titles == ["Pack not imported"]
    back = json.loads(sent.read_text(encoding="utf-8"))
    [night] = [each for each in back["entries"] if each["name"] == "Night Lore"]
    night["text"] = "Stars, and what hunts under them."
    sent.write_text(json.dumps(back), encoding="utf-8")

    def take_theirs(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Ability: Night Lore", "pack")
        press(box, "Replace")

    titles = answers(window, take_theirs)
    files("Import Pack", sent)
    assert titles == ["Replace Practice Pack?"]
    [now] = sources(path).values()
    assert said_of(now)[night["id"]]["text"] == night["text"]
    [own] = [each for each in now.entries if each.id == night["id"]]
    assert own.delivered is None

    # Once it is deleted, a copy of it doesn't bring it back.
    gone = DeleteHouseRule(
        actor=Desk(),
        source_id=now.id,
        entry_id=own.id,
        instead_of=SeenEntry.of(own),
    )
    submit(window, gone)
    titles = answers(window, notice("Stayed deleted", "Night Lore"))
    files("Import Pack", sent)
    assert titles == ["Pack not imported"]


def test_a_source_that_cant_be_shared_says_why_and_writes_nothing(
    window: MainWindow, sagas: Path, files: Files, monkeypatch: pytest.MonkeyPatch
):
    path = new_saga(sagas, info=INFO)
    # What it only asks for may be missing, and it still passes every check.
    asks = {"kind": "holds", "entry": "practice:marsh_born", "least": 1}
    needs = [{"condition": asks, "words": "Only for the Marsh-Born."}]
    warden = {**WARDEN, "grants": {}, "requires": needs}
    with_sources(
        path,
        sagas,
        ("PP", "Practice Pack", pack(sagas, FEN_LORE, MARSH_BORN)),
        ("VP", "Vale Pack", pack(sagas, warden, name="vale")),
    )
    content(window, path)
    choose(window, "Practice Pack")
    sent = sagas / "fen.json"
    sent.write_text("an older one", encoding="utf-8")

    def full(*_: object) -> None:
        raise OSError("disk full")

    with monkeypatch.context() as stopped:
        stopped.setattr("armarius.settings.os.replace", full)
        titles = answers(window, boxed("Export"), notice("Couldn't write fen.json"))
        files("Export Pack", sent)
    assert titles == ["Export Pack", "Export Pack"]
    assert sent.read_text(encoding="utf-8") == "an older one"

    def changed_meanwhile(box: QDialog) -> None:
        damage(path, "practice:fen_lore", {**FEN_LORE, "colour": "red"})
        boxed("Export", "Fen Lore")(box)

    answers(window, changed_meanwhile, notice("saved"))
    files("Export Pack", sent)
    listed = json.loads(sent.read_text(encoding="utf-8"))["entries"]
    assert listed == [FEN_LORE, MARSH_BORN]
    content(window, path)
    choose(window, "Practice Pack")
    titles = answers(window, notice("Practice Pack wasn't exported.", "Fen Lore has"))
    files("Export Pack", sagas / "marsh.json")
    assert titles == ["Pack not exported"] and not (sagas / "marsh.json").exists()

    # A disabled one that could no longer be put in play is no use to anyone.
    damage(path, "practice:fen_lore", FEN_LORE)
    content(window, path)
    held = sources(path)
    vale, practice = held["Vale Pack"].id, held["Practice Pack"].id
    submit(window, SwitchSource(actor=Desk(), source_id=vale, in_play=False))
    submit(window, RemoveSource(actor=Desk(), source_id=practice))
    content(window, path)
    choose(window, "Vale Pack")
    titles = answers(window, notice("a source this saga no longer has"))
    files("Export Pack", sagas / "vale.json")
    assert titles == ["Pack not exported"] and not (sagas / "vale.json").exists()
