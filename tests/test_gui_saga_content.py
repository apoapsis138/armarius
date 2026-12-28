"""The Saga Content page: Content packs brought into a saga, switched in and out
of play, and removed."""

from __future__ import annotations

import html
import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from conftest import new_saga, writer_on
from gui_kit import (
    answers,
    app_fixture,
    button_of,
    buttons_of,
    click_rail,
    listed_in,
    pick,
    press,
    press_on,
    rows,
    sagas_fixture,
    typed,
    window_fixture,
    words,
)
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QImage, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QGraphicsOpacityEffect,
    QLabel,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QWidget,
)
from sources_kit import (
    CITED,
    FEN_LORE,
    MARSH_BORN,
    NIGHT_LORE,
    answer,
    damage,
    pack,
    played,
    practice,
    with_sources,
)

from armarius.catalog import VirtueOrFlaw
from armarius.commands import (
    Applied,
    DeleteHouseRule,
    Desk,
    SaveHouseRule,
    SwitchSource,
    draft_of,
)
from armarius.gui.cards import ClickableCard
from armarius.gui.content_page import SAGA_CONTENT, SagaContentPage
from armarius.gui.form_window import TALLEST, FormWindow
from armarius.gui.listed_field import ListedField
from armarius.gui.notice import Notice
from armarius.gui.saga_page import SagaPage
from armarius.gui.season_panel import SeasonPanel
from armarius.gui.widgets.switches import StateSwitch
from armarius.gui.window import MainWindow
from armarius.port import saga_content_view, saga_view
from armarius.port.saga_content import UNFIT
from armarius.records import Character, SagaInfo, SagaSource, TakenEntry
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader
from armarius.style.palettes import (
    LIGHT_AND_DARK,
    PAPER_DEPTH,
    READABLE,
    Palette,
    contrast,
    mixed,
)

__all__ = ["app_fixture", "sagas_fixture", "window_fixture"]

ANA = Viewer("ana", "player")
INFO = SagaInfo(name="Matrix", year=1220, season="Spring")
MARSH = TakenEntry(id="practice:marsh_born", copy_id="m")
ALYS = Character(id="alys", name="Alys", known=True, virtues_and_flaws=(MARSH,))
GUNNAR = Character(id="gunnar", name="Gunnar", virtues_and_flaws=(MARSH,))
HILD = Character(
    id="hild", name="Hild", known=True, tradition_id="tradition_beast_masters"
)
WULF = replace(HILD, id="wulf", name="Wulf", known=False)
FROST = {
    **CITED,
    "id": "winter:readers",
    "kind": "magical_tradition",
    "name": "Frost-Readers",
    "text": "Seers who read the coming year in the ice.",
}
OFTEN = {**MARSH_BORN, "id": "practice:restless", "name": "Restless", "kind": "flaw"}
WARDEN = {
    **MARSH_BORN,
    "id": "vale:warden",
    "name": "Warden",
    "grants": {"abilities": [{"id": "practice:fen_lore"}]},
}


def made(folder: Path, *people: Character) -> Path:
    return new_saga(folder, *people, info=INFO)


def sources(path: Path) -> dict[str, SagaSource]:
    with SagaReader.open(path) as saga:
        return {source.title: source for source in saga.saga_sources()}


def content(window: MainWindow, path: Path) -> SagaContentPage:
    window.open_saga(path)
    window.open_page(SAGA_CONTENT)
    return page(window)


def page(window: MainWindow) -> SagaContentPage:
    shown = window.page()
    assert isinstance(shown, SagaContentPage)
    return shown


def card(within: QWidget, title: str) -> ClickableCard:
    found = within.findChildren(ClickableCard)
    [one] = [each for each in found if each.accessibleName().startswith(title)]
    return one


def choose(window: MainWindow, title: str) -> str:
    """Click that source's card; what the Inspector says of it."""
    QTest.mouseClick(card(page(window), title), Qt.MouseButton.LeftButton)
    return inspected(window)


def inspected(window: MainWindow) -> str:
    return "\n".join(words(page(window).codex.inspector))


def flip(window: MainWindow, title: str) -> None:
    """Move that source's switch to its other stop."""
    [switch] = card(page(window), title).findChildren(StateSwitch)
    key = Qt.Key.Key_Left if switch.state == "In play" else Qt.Key.Key_Right
    QTest.keyClick(switch, key)
    QApplication.processEvents()


def told(*said: str) -> Callable[[QDialog], None]:
    """Reads a notice."""

    def drive(box: QDialog) -> None:
        assert isinstance(box, Notice)
        whole = "\n".join(words(box))
        assert all(each in whole for each in said), whole

    return drive


def plain(within: QWidget) -> list[str]:
    """What it says, without its markup."""
    return [html.unescape(re.sub(r"<[^>]*>", "", each)) for each in words(within)]


def asked(go: str, *said: str) -> Callable[[QDialog], None]:
    """Reads a yes or no and agrees with `go`, or cancels."""

    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        whole = re.sub(r"(<[^>]*>)+", "\n", "\n".join(words(box)))
        assert all(each in whole for each in said), whole
        press(box, go)

    return drive


@pytest.fixture(name="from_folder")
def from_folder_fixture(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> Callable[[Path], None]:
    """Presses Import Pack and chooses that folder."""

    def bring(folder: Path) -> None:
        def chosen(*_: object) -> str:
            return str(folder)

        monkeypatch.setattr(QFileDialog, "getExistingDirectory", chosen)
        press_on(page(window), "Import Pack")

    return bring


@pytest.mark.shows("page/content")
@pytest.mark.shows("tab/content/Books")
@pytest.mark.shows("tab/saga/Saga Settings")
@pytest.mark.shows("tab/saga/Saga Settings | Saga Content card")
def test_a_storyguide_brings_a_pack_in_from_the_sagas_page(
    window: MainWindow, sagas: Path, from_folder: Callable[[Path], None]
):
    path = made(sagas)
    window.open_saga(path)
    front = window.page()
    assert isinstance(front, SagaPage)
    assert "Compendium" not in front.codex.chapters()
    click_rail(front.codex, "Saga Settings")
    assert "0" in words(card(front, "Saga Content"))
    QTest.mouseClick(card(front, "Saga Content"), Qt.MouseButton.LeftButton)
    assert window.crumb_names() == ["Sagas", "Matrix", "Saga Content"]
    assert "Saga Sources (0)" in words(page(window))
    assert "No Saga sources yet." in words(page(window))
    assert [*buttons_of(page(window), "saga_sources")] == ["New Source", "Import Pack"]

    def fill(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "Adds 2 House rules" in "\n".join(words(box))
        assert list(rows(box)) == ["Abbreviation", "Title"]
        typed(box, "Abbreviation", "DE")
        press(box, "Import")
        assert box.isVisible()
        assert "✘ DE is already a book's abbreviation." in "\n".join(plain(box))
        typed(box, "Abbreviation", "PP")
        typed(box, "Title", "Practice Pack")
        press(box, "Import")

    titles = answers(window, fill)
    from_folder(pack(sagas, MARSH_BORN, FEN_LORE))
    assert titles == ["Import Pack"]
    assert "Saga Sources (1 of 1 in play)" in words(page(window))
    shown = words(card(page(window), "Practice Pack"))
    assert {"PP", "In play", "1 Virtue, 1 Ability"} <= {*shown}
    said = choose(window, "Practice Pack")
    assert "Virtue: Marsh-Born" in said and "Held by" not in said
    window.back()
    assert "1 of 1 in play" in words(window.page())


def naming(
    go: str, *tries: tuple[str, str], says: str = ""
) -> Callable[[QDialog], None]:
    """Types each abbreviation and title in turn, pressing `go` after each. All
    but the last are refused in the box, which says `says`."""

    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        for abbreviation, title in tries:
            typed(box, "Abbreviation", abbreviation)
            typed(box, "Title", title)
            if (abbreviation, title) != tries[-1]:
                press(box, go)
                assert box.isVisible()
                assert says in "\n".join(plain(box))
        press(box, go)

    return drive


@pytest.mark.shows("tab/content/Books | Books > Saga Sources: New Source")
def test_a_storyguide_makes_a_source_and_removes_it(window: MainWindow, sagas: Path):
    path = made(sagas)
    practice(path, sagas)
    content(window, path)
    titles = answers(
        window,
        asked("Cancel"),
        naming(
            "Create",
            ("PP", "House Rules"),
            ("HR", "House Rules"),
            says="✘ The saga already has a source called PP.",
        ),
        asked("Remove", "House Rules leaves this saga. It has no House rules."),
    )
    press_on(page(window), "New Source")
    assert [*sources(path)] == ["Practice Pack"]
    press_on(page(window), "New Source")
    assert {"HR", "In play", "No House rules"} <= {
        *words(card(page(window), "House Rules"))
    }
    said = choose(window, "House Rules")
    assert "No House rules." in said and "Holds" not in said
    press_on(page(window), "Remove")
    assert titles == ["New Source", "New Source", "Remove House Rules?"]
    assert [*sources(path)] == ["Practice Pack"]


@pytest.mark.shows("tab/content/Books | Books > Saga Sources: Edit")
def test_a_storyguide_edits_what_a_source_is_called(window: MainWindow, sagas: Path):
    path = made(sagas, ALYS)
    practice(path, sagas)
    with_sources(path, sagas, ("HV", "The Vale", pack(sagas, WARDEN, name="vale")))
    content(window, path)
    assert not button_of(page(window), "Edit").isEnabled()
    choose(window, "Practice Pack")
    titles = answers(
        window,
        asked("Cancel"),
        naming(
            "Save",
            ("HV", "Usk Rules"),
            ("PP", "Usk Rules"),
            says="✘ The saga already has a source called HV.",
        ),
    )
    before = sources(path)
    press_on(page(window), "Edit")
    assert sources(path) == before
    press_on(page(window), "Edit")
    assert titles == ["Edit Practice Pack"] * 2
    assert sources(path).keys() == {"Usk Rules", "The Vale"}
    said = inspected(window)
    assert "Usk Rules" in said and "Alys: Marsh-Born" in said


@pytest.mark.shows("page/saga | Switch a Saga source in or out of play")
def test_switching_a_source_off_warns_of_who_has_something_from_it(
    window: MainWindow, sagas: Path
):
    path = made(sagas, ALYS)
    practice(path, sagas)
    with_sources(path, sagas, ("HV", "The Vale", pack(sagas, WARDEN, name="vale")))
    content(window, path)
    assert "Alys: Marsh-Born" in choose(window, "Practice Pack")

    needed = "can't be disabled while The Vale is in play"
    titles = answers(
        window,
        told(needed),
        asked("Cancel", "Alys: Marsh-Born"),
        asked("Go ahead"),
        told("while Practice Pack is disabled"),
    )
    flip(window, "Practice Pack")
    flip(window, "The Vale")  # no one has anything of it, so it isn't asked
    flip(window, "Practice Pack")
    assert sources(path)["Practice Pack"].in_play
    flip(window, "Practice Pack")
    assert not sources(path)["Practice Pack"].in_play
    assert "Still held by 1 character" in words(card(page(window), "Practice Pack"))
    assert "Disabled." in inspected(window)
    flip(window, "The Vale")
    flip(window, "Practice Pack")
    assert sources(path)["Practice Pack"].in_play
    ask = "Disable Practice Pack"
    assert titles == [ask, f"{ask}?", f"{ask}?", "Put The Vale in play"]


def test_a_pack_brought_in_again_lists_what_changes(
    window: MainWindow, sagas: Path, from_folder: Callable[[Path], None]
):
    path = made(sagas, replace(ALYS, name="Alys: the elder"))
    practice(path, sagas, MARSH_BORN, OFTEN)
    content(window, path)
    newer = pack(sagas / "newer", {**MARSH_BORN, "text": "Changed."}, FEN_LORE)
    changes = (
        "Updated",
        "Virtue: Marsh-Born (held by Alys: the elder)",
        "New",
        "Ability: Fen Lore",
        "Gone from pack",
        "Flaw: Restless",
    )
    titles = answers(
        window,
        asked("Cancel", *changes),
        asked("Replace", *changes),
        told("The saga already has this copy of it."),
        told("another kind of entry now", "• Alys: the elder: Marsh-Born"),
        asked("Replace", "Gone from pack", "Virtue: Marsh-Born"),
        told("The saga already has this copy of it."),
    )
    before = sources(path)
    from_folder(newer)
    assert sources(path) == before
    from_folder(newer)
    after = {each.id: each for each in sources(path)["Practice Pack"].entries}
    assert after.keys() == {
        "practice:marsh_born",
        "practice:fen_lore",
        "practice:restless",
    }
    assert after["practice:restless"].delivered is None
    from_folder(newer)
    from_folder(pack(sagas / "wrong", {**MARSH_BORN, "kind": "flaw"}))
    fewer = pack(sagas / "fewer", FEN_LORE)
    from_folder(fewer)
    from_folder(fewer)
    ask, no = "Replace Practice Pack?", "Pack not imported"
    assert titles == [ask, ask, no, no, ask, no]


@pytest.mark.shows("tab/content/Books | Books > Saga Sources")
def test_a_source_is_removed_once_no_one_has_anything_from_it(
    window: MainWindow, sagas: Path
):
    path = made(sagas, ALYS)
    practice(path, sagas)
    with_sources(path, sagas, ("HV", "The Vale", pack(sagas, WARDEN, name="vale")))
    content(window, path)
    assert not button_of(page(window), "Remove").isEnabled()
    titles = answers(
        window, told("• Alys: Marsh-Born"), asked("Remove", "its one House rule")
    )
    for title in ("Practice Pack", "The Vale"):
        choose(window, title)
        press_on(page(window), "Remove")
    assert titles == ["Remove Practice Pack", "Remove The Vale?"]
    assert [*sources(path)] == ["Practice Pack"]


@pytest.mark.parametrize(
    ("entry", "why"),
    [
        ({"id": "ab_fen_lore"}, "ab_fen_lore"),
        ({"type": "no such type"}, "entries.0.ability.type"),
        (None, "holds no House rules"),
        ({}, "update Armarius"),
    ],
)
def test_a_pack_that_cannot_be_played_by_is_not_added(
    window: MainWindow,
    sagas: Path,
    from_folder: Callable[[Path], None],
    entry: dict[str, Any] | None,
    why: str,
):
    path = made(sagas)
    content(window, path)
    wrong = pack(sagas, *([] if entry is None else [{**FEN_LORE, **entry}]))
    if entry == {}:
        newer = {"name": "practice", "format_version": 2}
        (wrong / "pack.json").write_text(json.dumps(newer), encoding="utf-8")
    titles = answers(
        window, told("practice wasn't added, and nothing has changed.", why)
    )
    from_folder(wrong)
    assert titles == ["Pack not imported"] and not sources(path)


def test_a_source_that_does_not_pass_says_so_and_how_to_mend_it(
    window: MainWindow, sagas: Path
):
    path = made(sagas, ALYS)
    practice(path, sagas)
    damage(path, "practice:fen_lore", {**FEN_LORE, "type": "no such"})
    content(window, path)
    assert UNFIT in words(card(page(window), "Practice Pack"))
    said = choose(window, "Practice Pack")
    assert "so it is out of play" in said and "Ability: Fen Lore" in said
    assert "Import a mended copy" in said and "Alys: Marsh-Born" in said
    before = sources(path)
    titles = answers(window, told("can't be edited", "Ability: Fen Lore"))
    press_on(page(window), "Edit")
    assert titles == ["Edit Practice Pack"] and sources(path) == before


def as_ana(window: MainWindow, path: Path) -> tuple[SagaContentPage, list[object]]:
    """The page as a player has it, and what is tried on it. `window` has the
    saga open."""
    tried = list[object]()
    with SagaReader.open(path) as saga:
        view = saga_content_view(saga, ANA, window.loaded_catalog())
    bring_in = partial(tried.append, "Import Pack")
    return SagaContentPage(view, window.palette_, tried.append, bring_in), tried


def test_a_player_sees_the_sources_and_changes_none(window: MainWindow, sagas: Path):
    """Nor who has something from them, of whom they may not know."""
    path = made(sagas, ALYS, GUNNAR)
    practice(path, sagas)
    window.open_saga(path)
    shown, tried = as_ana(window, path)
    with SagaReader.open(path) as saga:
        front = saga_view(saga, ANA, window.loaded_catalog())
    assert (front.runs, front.saga_sources) == (False, "1 of 1 in play")
    assert shown.codex.open_chapter("Books")
    assert not buttons_of(shown, "saga_sources")
    one = card(shown, "Practice Pack")
    [switch] = one.findChildren(StateSwitch)
    assert switch.read_only
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)  # on to the card
    said = "\n".join(words(shown.codex.inspector))
    assert "Alys: Marsh-Born" in said and "1 character" in said
    assert "Gunnar" not in said and "another" not in said
    assert not tried


def traditions(window: MainWindow, sagas: Path, title: str = "The Winter Road") -> Path:
    """Open the chapter, on a saga with one tradition of its own."""
    path = made(sagas, HILD, WULF)
    winter = pack(sagas, FROST, name="winter")
    with_sources(path, sagas, ("WR", title, winter))
    click_rail(content(window, path).codex, "Traditions")
    return path


def unoffered(path: Path) -> tuple[str, ...]:
    with SagaReader.open(path) as saga:
        return saga.info().unoffered_traditions


def faded(widget: QWidget) -> bool:
    if isinstance(widget, ClickableCard):
        return widget.faded
    return isinstance(widget.graphicsEffect(), QGraphicsOpacityEffect)


@pytest.mark.shows("tab/content/Traditions")
@pytest.mark.shows("tab/content/Traditions | Traditions > Tradition cards and switches")
@pytest.mark.shows("tab/content/Traditions | Traditions > Switch in the Inspector")
@pytest.mark.shows(
    "tab/content/Traditions | "
    "Inspector: Beast Masters, Tempestaria and Nemthengacha cards"
)
def test_a_tradition_is_switched_off_on_its_card_and_on_in_the_inspector(
    window: MainWindow, sagas: Path
):
    path = traditions(window, sagas)
    shown = words(page(window))
    assert "Traditions (4 of 4 in play)" in shown
    assert {"Ars Magica Definitive Edition", "The Winter Road"} <= {*shown}
    for name in ("Tempestaria", "Nemthengacha", "Beast Masters"):
        said = choose(window, name)
        assert "In play." in said and "House Ex Miscellanea gives" in said
    assert "Members" in said and "Hild" in said and "Wulf" in said
    assert "Minor Magical Focus (" in said and "8 points of Flaws" not in said
    press_on(page(window).codex.inspector, "More")
    reading = page(window).codex.inspector.reading.window
    assert "8 points of Flaws" in "\n".join(words(reading))

    flip(window, "Beast Masters")
    assert unoffered(path) == ("tradition_beast_masters",)
    one = card(page(window), "Beast Masters")
    assert faded(one) and "Out of play" in words(one)
    assert "Traditions (3 of 4 in play)" in words(page(window))
    assert "Out of play. Its members keep it." in inspected(window)

    switch = page(window).codex.inspector.action
    assert isinstance(switch, StateSwitch) and not faded(switch)
    QTest.keyClick(switch, Qt.Key.Key_Right)
    QApplication.processEvents()
    assert not unoffered(path)
    assert not faded(card(page(window), "Beast Masters"))
    assert "In play." in inspected(window)


def test_a_tradition_of_a_source_out_of_play_has_a_switch_that_says_why(
    window: MainWindow, sagas: Path
):
    path = traditions(window, sagas)
    click_rail(page(window).codex, "Books")
    flip(window, "The Winter Road")
    click_rail(page(window).codex, "Traditions")
    one = card(page(window), "Frost-Readers")
    [switch] = one.findChildren(StateSwitch)
    assert faded(one) and switch.read_only
    assert "Put The Winter Road in play on Books first." in switch.toolTip()
    said = choose(window, "Frost-Readers")
    assert "Out of play, because The Winter Road is disabled." in said
    beside = page(window).codex.inspector.action
    assert isinstance(beside, StateSwitch) and beside.read_only and faded(beside)

    damage(path, "winter:readers", {**FROST, "founder": 7})
    click_rail(content(window, path).codex, "Traditions")
    one = card(page(window), "Frost-Readers")
    assert UNFIT in words(one) and not faded(one)


def test_a_long_source_title_leaves_the_tradition_cards_in_view(
    window: MainWindow, sagas: Path
):
    traditions(window, sagas, "The Long Winter Road " * 9)
    one = card(page(window), "Frost-Readers")
    assert (grid := one.parentWidget()) is not None
    assert grid.minimumSizeHint().width() <= page(window).codex.CHAPTER_LEAST


def worst_paper(p: Palette) -> str:
    """The patch of the page's paper that words stand out from least."""
    far, ground, step = "#FFFFFF" if p.dark else "#000000", p["background"], 0.0
    while contrast(ground, p["background"]) < PAPER_DEPTH[p.dark]:
        step += 0.01
        ground = mixed(p["background"], far, step)
    return ground


def drawn_contrast(label: QLabel, page: QImage, within: QWidget) -> float:
    """How far the words of `label` stand out from what they are drawn on."""
    at, ratio = label.mapTo(within, QPoint()), round(page.devicePixelRatio())
    part = page.copy(QRect(at * ratio, label.size() * ratio))
    drawn = Counter(memoryview(part.constBits()).cast("I"))
    [(ground, _)] = drawn.most_common(1)
    named = {pixel: f"#{pixel & 0xFFFFFF:06X}" for pixel in drawn}
    return max(contrast(ink, named[ground]) for ink in named.values())


def test_words_on_a_faded_card_can_be_read_in_every_theme(
    window: MainWindow, sagas: Path
):
    path = made(sagas)
    practice(path, sagas)
    winter = pack(sagas, FROST, name="winter")
    with_sources(path, sagas, ("WR", "The Winter Road", winter))
    for source in sources(path).values():
        with writer_on(path) as writer:
            off = SwitchSource(actor=Desk(), source_id=source.id, in_play=False)
            assert isinstance(writer.submit(off).result(10), Applied)
    window.open_saga(path)
    with SagaReader.open(path) as saga:
        view = saga_content_view(saga, DESKTOP, window.loaded_catalog())
    unread = list[str]()
    for p in {p.name: p for pair in LIGHT_AND_DARK.values() for p in pair}.values():
        shown = SagaContentPage(view, p, lambda _act: None, lambda: None)
        shown.resize(1100, 700)
        [season] = shown.findChildren(SeasonPanel)
        for gilt in (season, shown.codex.inspector):
            gilt.hide()  # slow to draw anew in every theme, and not read here
        shown.show()
        for chapter, name in (
            ("Books", "Practice Pack"),
            ("Traditions", "Frost-Readers"),
            ("House Rules", "Marsh-Born"),
        ):
            assert shown.codex.open_chapter(chapter)
            QApplication.processEvents()
            one = card(shown, name)
            assert faded(one)
            cards = one.parentWidget()
            assert cards
            image = QImage(cards.size() * 3, QImage.Format.Format_RGB32)
            image.setDevicePixelRatio(3)
            image.fill(worst_paper(p))
            drawn = QWidget.RenderFlag.DrawChildren
            cards.render(image, QPoint(), QRegion(), drawn)
            unread += [
                f"{p.name}, {chapter}: {label.text()} {ratio:.2f}"
                for label in one.findChildren(QLabel)
                if (ratio := drawn_contrast(label, image, cards)) < READABLE
            ]
        shown.close()
    assert not unread, "\n".join(unread)


def test_a_player_sees_the_traditions_and_switches_none(
    window: MainWindow, sagas: Path
):
    path = traditions(window, sagas)
    shown, tried = as_ana(window, path)
    assert shown.codex.open_chapter("Traditions")
    assert not buttons_of(shown, "traditions")
    one = card(shown, "Beast Masters")
    [switch] = one.findChildren(StateSwitch)
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)  # on to the card
    beside = shown.codex.inspector.action
    assert isinstance(beside, StateSwitch) and beside.read_only and switch.read_only
    said = "\n".join(words(shown.codex.inspector))
    assert "(1):" in said and "Hild" in said and "Wulf" not in said
    assert not tried


def house_rules(window: MainWindow, path: Path) -> SagaContentPage:
    shown = content(window, path)
    click_rail(shown.codex, "House Rules")
    return shown


def entry_ids(path: Path) -> list[str]:
    return [entry.id for each in sources(path).values() for entry in each.entries]


def is_whole(box: QDialog) -> bool:
    """Whether the box is as high as what it says needs, or as high as one is."""
    return box.height() >= min(box.heightForWidth(box.width()), TALLEST)


@pytest.mark.shows("tab/content/House Rules")
@pytest.mark.shows("tab/content/House Rules | House Rules > The house rules")
def test_a_storyguide_writes_changes_and_deletes_a_house_rule(
    window: MainWindow, sagas: Path
):
    path = made(sagas)
    assert "No House rules yet." in words(house_rules(window, path))
    assert [*buttons_of(page(window), "house_rules")] == ["Add"]

    def write(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Kind", "ability")
        typed(box, "Name", "Mist Sight")
        pick(box, "Type", "supernatural")
        also = rows(box)["Also add its Supernatural Virtue"]
        assert isinstance(also, QCheckBox) and also.isChecked()
        press(box, "Save")

    def rename(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert "Kind" not in rows(box)
        typed(box, "Name", "Mist Eyes")
        press(box, "Save")

    titles = answers(
        window,
        write,
        rename,
        told("can't be deleted while another entry uses it", "• Virtue: Mist Sight"),
        asked("Cancel"),
        asked("Delete", "No character has it."),
    )
    press_on(page(window), "Add")
    ability, virtue = "house_rules:ab_mist_sight", "house_rules:vf_mist_sight"
    assert entry_ids(path) == [ability, virtue]
    codex = page(window).codex
    assert codex.chapters()[codex.rail.currentRow()] == "House Rules"
    assert "House Rules (2)" in words(page(window))
    choose(window, "Mist Sight: Major Virtue")
    assert button_of(page(window), "Edit").isEnabled()
    choose(window, "Mist Sight: Supernatural Ability")
    press_on(page(window), "Edit")
    assert "Mist Eyes" in inspected(window)
    press_on(page(window), "Delete")
    choose(window, "Mist Sight: Major Virtue")
    press_on(page(window), "Delete")
    assert entry_ids(path) == [ability, virtue]
    press_on(page(window), "Delete")
    assert entry_ids(path) == [ability]
    ask = "Delete Mist Sight"
    assert titles[1:] == ["Edit Mist Sight", "Delete Mist Eyes", f"{ask}?", f"{ask}?"]


@pytest.mark.shows("tab/content/House Rules | Inspector: House Rules records")
def test_the_inspector_says_all_of_a_house_rule_even_one_it_cannot_read(
    window: MainWindow, sagas: Path
):
    path = made(sagas, ALYS)
    long = {**MARSH_BORN, "text": "Reeds and mud." * 60, "summary": "A fen child."}
    practice(path, sagas, long)
    with_sources(
        path,
        sagas,
        ("HV", "The Vale", pack(sagas, {**FEN_LORE, "id": "vale:lore"}, name="vale")),
    )
    damage(path, "vale:lore", {**FEN_LORE, "id": "vale:lore", "tidal": 3})
    house_rules(window, path)
    said = choose(window, "Marsh-Born")
    assert "A fen child." in said and "Alys" in said and "Reeds" not in said
    press_on(page(window).codex.inspector, "More")
    reading = page(window).codex.inspector.reading.window
    assert "Reeds and mud." in "\n".join(words(reading))

    torn = card(page(window), "Fen Lore: Ability. Out of play")
    assert "✘ This version can't read it" in words(torn)
    assert "Import a mended copy" in choose(window, "Fen Lore")
    titles = answers(window, told("Fen Lore can't be edited, because this version"))
    press_on(page(window), "Edit", "house_rules")
    assert titles == ["Edit Fen Lore"]


def test_a_player_reads_the_house_rules_and_changes_none(
    window: MainWindow, sagas: Path
):
    path = made(sagas, ALYS, GUNNAR)
    practice(path, sagas)
    tried = list[object]()
    window.open_saga(path)
    with SagaReader.open(path) as saga:
        view = saga_content_view(saga, ANA, window.loaded_catalog())
    shown = SagaContentPage(view, window.palette_, tried.append, lambda: None)
    assert shown.codex.open_chapter("House Rules")
    assert not buttons_of(shown, "house_rules")
    QTest.mouseClick(card(shown, "Marsh-Born"), Qt.MouseButton.LeftButton)
    said = "\n".join(words(shown.codex.inspector))
    assert "Alys" in said and "Gunnar" not in said and not tried


def test_a_long_box_and_a_long_notice_are_as_high_as_their_words(
    window: MainWindow, sagas: Path
):
    house_rules(window, made(sagas))

    def grow(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Kind", "spell")
        QApplication.processEvents()
        for field in ("Range", "Duration", "Target"):
            pick(box, field, "other")
        QApplication.processEvents()
        tall = box.height()
        assert is_whole(box) and tall <= TALLEST
        pick(box, "Kind", "ability")
        QApplication.processEvents()
        assert is_whole(box) and box.height() < tall

    answers(window, grow)
    press_on(page(window), "Add")
    said = "It has House rules written or changed in this saga. " * 8
    notice = Notice("Pack not imported", said, window.palette_, window)
    notice.show()
    QApplication.processEvents()
    assert is_whole(notice)
    notice.close()


def _set_description(box: FormWindow, text: str) -> None:
    desc = rows(box)["Description"]
    assert isinstance(desc, QPlainTextEdit)
    desc.setPlainText(text)
    press(box, "Save")


def test_a_storyguide_writes_edits_and_confirms_live_virtue_house_rules(
    window: MainWindow, sagas: Path
):
    hidden = replace(GUNNAR, known=False, storyguide_id="sg1")
    pack_virtue = {
        **MARSH_BORN,
        "id": "practice:warden",
        "name": "Warden of the Fen",
        "category": "social_status",
        "status_class": "rights_of_men",
        "not_applied": [{"effect": "Sworn to guard the fen.", "at_table": "story"}],
    }
    path = made(sagas, ALYS, hidden)
    practice(path, sagas, MARSH_BORN, FEN_LORE, pack_virtue)
    house_rules(window, path)

    def write_virtue(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Kind", "virtue")
        typed(box, "Name", "Gift of the {craft}")
        pick(box, "Category", "supernatural")
        assert "Realm" in rows(box)
        pick(box, "Realm", "magic")
        pick(box, "Choice 1", "ability")
        assert {"Choice 1 name", "Choice 2"} <= set(rows(box))
        typed(box, "Choice 1 name", "craft")
        pick(box, "Modifier 1", "ability")
        pick(box, "Modifier 1 target", "chosen:craft")
        typed(box, "Modifier 1 amount", "2")
        assert "Modifier 2" in rows(box)
        press(box, "Save")

    def edit_pack(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        body = "\n".join(plain(box))
        assert "Its Content pack gives this Virtue more than this box shows" in body
        assert "Social Status class" in body
        _set_description(box, "Guards the eastern fen.")

    def prose_edit(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        body = "\n".join(plain(box))
        assert "☞ Characters have Marsh-Born" in body and "Gunnar" not in body
        assert "Alys" in body and "another storyguide" in body
        _set_description(box, "Raised on the fen.")

    def rule_edit(box: QDialog) -> None:
        assert isinstance(box, FormWindow) and "Kind" in rows(box)
        pick(box, "Size", "major")
        press(box, "Save")

    titles = answers(
        window,
        write_virtue,
        edit_pack,
        prose_edit,
        rule_edit,
        asked("Cancel", "Alys", "A character another storyguide runs"),
        rule_edit,
        asked("Save anyway", "Alys", "A character another storyguide runs"),
    )
    press_on(page(window), "Add")
    assert "practice:vf_gift_of_the" in entry_ids(path)

    choose(window, "Warden of the Fen")
    press_on(page(window), "Edit")
    saved_warden = json.loads(
        next(
            entry.entry
            for entry in sources(path)["Practice Pack"].entries
            if entry.id == "practice:warden"
        )
    )
    assert (saved_warden["text"], saved_warden["status_class"]) == (
        "Guards the eastern fen.",
        "rights_of_men",
    )
    assert saved_warden["not_applied"] == pack_virtue["not_applied"]

    choose(window, "Marsh-Born")
    for expected in ("Raised on the fen.", "Minor Virtue", "Major Virtue"):
        press_on(page(window), "Edit")
        assert expected in inspected(window)
    assert titles == [
        "Add a House Rule",
        "Edit Warden of the Fen",
        "Edit Marsh-Born",
        "Edit Marsh-Born",
        "Save changes to Marsh-Born?",
        "Edit Marsh-Born",
        "Save changes to Marsh-Born?",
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
                    instead_of=by_id["practice:fen_lore"].entry,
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
