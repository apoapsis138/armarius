"""The desktop shell, offscreen: it starts on the Saga list, opens a saga,
and draws a page again when the saga's single writer says it changed."""

from __future__ import annotations

import gc
import os
import sqlite3
import weakref
from collections.abc import Callable, Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import fixture_saga
import pytest
from conftest import INFO, new_saga

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, Qt, QThread, QTimer
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from armarius.catalog import (
    Catalog,
    Citation,
    Spell,
    VirtueOrFlaw,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    BuyCharacteristic,
    Command,
    Desk,
    FinishCreation,
    Put,
    RecordsRead,
    Seat,
)
from armarius.commands.writer import SingleWriter
from armarius.gui import pictures
from armarius.gui.cards import ClickableCard
from armarius.gui.form_window import FormWindow
from armarius.gui.markup_html import to_html
from armarius.gui.open_saga import OpenSaga
from armarius.gui.settings_window import SettingsWindow
from armarius.gui.slots import SHELL_PAGES, ShellPage
from armarius.gui.style.frame import CLOSE, MAXIMISE, MINIMISE
from armarius.gui.style.sheet import style_sheet, styled
from armarius.gui.style.tokens import RAIL_ROW, SHORT_RAIL_ROW
from armarius.gui.themes import Palette, for_mode, liveries, saved_choice
from armarius.gui.widgets import Codex, offer_rows
from armarius.gui.window import MainWindow
from armarius.markup import markdown_text, plain
from armarius.paths import settings_file
from armarius.port import (
    Act,
    Answer,
    Asked,
    Choice,
    Fact,
    FormRequest,
    Question,
    SpendCreationForm,
    Summary,
)
from armarius.records import (
    CHARACTERISTICS,
    AbilityXp,
    ArtXp,
    Character,
    Covenant,
    Record,
    SagaInfo,
    TakenEntry,
)
from armarius.rules.dice import SeededDice
from armarius.seats import DESKTOP, Viewer, readable, seen
from armarius.settings import load_settings, update_settings
from armarius.store import SagaReader, export_saga

RECORDS = (
    Covenant(id="cov-1", name="Durenmar"),
    Character(id="char-1", name="Aodhan", concept="Theorist"),
    Character(id="char-2", name="Brigit"),
)
#: How long a test waits for the single writer (s).
WAIT = 5
RENAME = Put(
    actor=Desk(),
    read=RecordsRead({"char-2": 1}),
    record=Character(id="char-2", name="Brigit the Bold"),
    words="Brigit became Brigit the Bold.",
)

#: A troupe's own spell and Virtue, added to the catalog as data alone.
PACK = Citation(book="The Troupe's Pack", page=7, verified=False)
TROUPE = Catalog(
    {
        **load_definitive_edition().entries,
        "spell_ember": Spell(
            id="spell_ember",
            name="Ember of the Troupe",
            citation=PACK,
            technique="creo",
            form="ignem",
            level=10,
        ),
        "vf_ash_born": VirtueOrFlaw(
            id="vf_ash_born",
            name="Ash-Born",
            citation=PACK,
            kind="virtue",
            size="minor",
            category="general",
        ),
    }
)
#: Creo 5, Ignem 10 and Stamina 1: a Casting Score of 16 (DE p. 213).
FLAMMA = Character(
    id="ch-flamma",
    name="Flamma",
    concept="Fire maga",
    stamina=1,
    arts=(ArtXp(art="creo", xp=15), ArtXp(art="ignem", xp=55)),
    abilities=(AbilityXp(id="ab_awareness", xp=30, specialty="searching"),),
    spells=(TakenEntry(id="spell_pilum_of_fire"), TakenEntry(id="spell_ember")),
    virtues_and_flaws=(TakenEntry(id="vf_tough"), TakenEntry(id="vf_ash_born")),
)


@pytest.fixture(scope="session")
def app() -> QApplication:
    found = QApplication.instance()
    made = found if isinstance(found, QApplication) else QApplication([])
    pictures.register_fonts()
    return made


@pytest.fixture
def sagas(tmp_path: Path) -> Path:
    """The save folder, in the test's own data folder."""
    folder = tmp_path / "sagas"
    folder.mkdir()
    return folder


@pytest.fixture
def window(app: QApplication, sagas: Path) -> Iterator[MainWindow]:
    made = MainWindow()
    made.show()
    made.activateWindow()
    assert QTest.qWaitForWindowActive(made)  # or its keys do nothing
    yield made
    made.close()


def saga(
    folder: Path, info: SagaInfo = INFO, records: tuple[Record, ...] = RECORDS
) -> Path:
    return new_saga(folder, *records, info=info)


def words(widget: QWidget | None) -> list[str]:
    """What `widget` says, label by label."""
    assert widget is not None
    return [label.text() for label in widget.findChildren(QLabel) if label.text()]


@pytest.mark.shows("page/shelf | Saga cards: name and season")
@pytest.mark.shows("page/shelf")
def test_the_desktop_starts_on_the_saga_list(app: QApplication, sagas: Path):
    saga(sagas)
    window = MainWindow()
    window.show()

    assert window.crumb_names() == ["Sagas"]
    shown = words(window.page())
    assert "Durenmar" in shown
    assert "Spring 1220" in shown


def damage(path: Path, sql: str) -> None:
    raw = sqlite3.connect(path)
    with raw:
        raw.execute("PRAGMA ignore_check_constraints = ON")
        raw.execute(sql)
    raw.close()


@pytest.mark.shows("page/shelf | A Saga Can't Be Opened notice")
@pytest.mark.parametrize(
    ("harm", "reason"),
    [
        ("PRAGMA user_version = 999", "newer Armarius"),
        ("UPDATE saga SET body = '{broken'", "is damaged"),
        ("DROP TABLE character", "can't be read"),
    ],
)
def test_a_saga_that_cannot_be_opened_says_why_and_stays_closed(
    window: MainWindow, sagas: Path, harm: str, reason: str
):
    path = saga(sagas)
    damage(path, harm)
    (sagas / "Not a file.armarius").mkdir()
    window.redraw()
    cards = window.page().findChildren(ClickableCard)
    assert [words(card)[0] for card in cards] == ["Durenmar"]
    told: list[tuple[list[str], list[str]]] = []

    def answer(notice: QDialog) -> int:
        buttons = [b.text() for b in notice.findChildren(QPushButton) if b.text()]
        told.append((words(notice), buttons))
        return 0

    window.ask = answer
    before = path.read_bytes()
    QTest.mouseClick(cards[0], Qt.MouseButton.LeftButton)

    [(said, buttons)] = told
    assert said[0] == "This Saga Can't Be Opened"
    assert reason in said[-1]
    assert buttons == ["OK"]
    assert window.crumb_names() == ["Sagas"]
    assert window.saga is None
    assert path.read_bytes() == before
    path.unlink()  # nothing still holds it


@pytest.mark.parametrize("drawn_by", ["a change", "a theme", "a card"])
def test_a_saga_that_can_no_longer_be_read_is_closed_and_said(
    window: MainWindow, sagas: Path, drawn_by: str
):
    path = saga(sagas)
    window.open_saga(path)
    opened = window.saga
    assert opened is not None
    damage(path, "UPDATE character SET body = '{broken' WHERE id = 'char-1'")
    told: list[list[str]] = []
    held: list[bool] = []

    def close_app() -> None:
        """Close the app with the notice up, which closes that too."""
        told.append(words(QApplication.activeModalWidget()))
        window.close()

    def cancelled() -> None:
        held.append(window.saga is not None)
        QApplication.processEvents()  # the second change is still on its way
        QTimer.singleShot(0, close_app)

    if drawn_by == "a theme":
        window.ask = lambda notice: told.append(words(notice)) or 0
        window.choose_theme("Flambeau", True)
        assert (saved_choice()[0].name, saved_choice()[1]) == ("Flambeau", True)
    elif drawn_by == "a card":
        window.ask = lambda notice: told.append(words(notice)) or 0
        window.open_character("char-1")
    else:
        opened.writer.submit(RENAME).result(WAIT)
        again = replace(RENAME, read=RecordsRead({"char-2": 2}))
        opened.writer.submit(again).result(WAIT)
        step = QDialog(window)
        step.rejected.connect(cancelled)
        QTimer.singleShot(1000, step.accept)  # or a step left open hangs here
        # The step was about the saga, so it goes when the saga does, once.
        assert window.ask(step) == QDialog.DialogCode.Rejected
        assert held == [False]

    [said] = told
    assert said[0] == "This Saga Can't Be Opened"
    assert "is damaged" in said[-1]
    assert window.saga is None
    assert window.crumb_names() == ["Sagas"]
    path.unlink()  # nothing still holds it


def test_a_saga_saved_elsewhere_opens_from_its_file(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    elsewhere = str(saga(tmp_path))
    chosen = iter([("", ""), (elsewhere, "")])
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: next(chosen))

    def press() -> list[str]:
        for button in window.page().findChildren(QPushButton):
            if button.text().strip() == "Open a Saga File":
                button.click()
        return window.crumb_names()

    assert press() == ["Sagas"]
    assert press() == ["Sagas", "Durenmar"]


@pytest.mark.shows("page/shelf | Esc: back or cancel")
@pytest.mark.shows("tab/saga/The Covenants | Covenant cards (listed only)")
def test_a_saga_opens_from_its_card_and_escape_closes_it(
    window: MainWindow, sagas: Path
):
    saga(sagas)
    window.redraw()

    card = window.page().findChild(ClickableCard)
    assert card is not None
    QTest.mouseClick(card, Qt.MouseButton.LeftButton)
    assert window.crumb_names() == ["Sagas", "Durenmar"]
    shown = words(window.page())
    assert [n for n in shown if n in ("Aodhan", "Brigit", "Theorist")] == [
        *("Aodhan", "Theorist", "Brigit")
    ]
    assert {"Covenants (1)", "Characters (2)"} <= set(shown)

    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert window.crumb_names() == ["Sagas"]
    # Its writer has let the file go, so another may open it.
    SingleWriter(sagas / "Durenmar.armarius", dice=SeededDice(1)).close()


@pytest.mark.shows("page/shelf | Saga cards: Covenants and Characters counts")
def test_the_host_is_shown_no_sign_of_what_another_storyguide_hides(
    window: MainWindow, sagas: Path
):
    """ADR 0015: the host is no exception."""
    beta = "seat-beta"
    others = (
        Covenant(id="cov-2", name="Hidden House", known=False, storyguide_id=beta),
        Character(id="char-3", name="Villain", known=False, storyguide_id=beta),
        Character(id="char-4", name="Shown", known=True, storyguide_id=beta),
        Character(id="char-5", name="Mine", known=False, storyguide_id="host"),
    )
    path = saga(sagas, records=(*RECORDS, *others))
    window.redraw()
    listed = words(window.page())
    assert [n for n in listed if n.isdigit()] == ["1", "4"]

    window.open_saga(path)
    shown = words(window.page())
    assert {"Covenants (1)", "Characters (4)", "Shown", "Mine"} <= set(shown)
    assert not {"Hidden House", "Villain"} & set(shown)


def test_a_change_draws_the_page_again_on_qts_thread(window: MainWindow, sagas: Path):
    more = (Character(id=f"more-{n}", name=f"Grog {n}") for n in range(60))
    window.open_saga(saga(sagas, records=(*RECORDS, *more)))
    opened = window.saga
    assert opened is not None
    threads: list[QThread] = []
    opened.changed.connect(lambda _event: threads.append(QThread.currentThread()))
    QApplication.processEvents()
    window.page().verticalScrollBar().setValue(40)

    opened.writer.submit(RENAME).result(WAIT)
    # Committed, but the page waits for Qt's thread to draw it.
    assert "Brigit" in words(window.page())
    QApplication.processEvents()
    assert "Brigit the Bold" in words(window.page())

    assert threads == [window.thread()]
    assert window.page().verticalScrollBar().value() == 40
    # A change that was still on its way when the saga closed is dropped.
    opened.writer.submit(replace(RENAME, read=RecordsRead({"char-2": 2}))).result(WAIT)
    window.back()
    QApplication.processEvents()
    assert len(threads) == 1
    assert window.crumb_names() == ["Sagas"]


@pytest.mark.shows("page/shelf | Settings window: Theme and House livery")
@pytest.mark.shows("page/shelf | Settings window: Light and Dark switch")
def test_a_theme_chosen_over_an_open_saga_is_kept(window: MainWindow, sagas: Path):
    window.open_saga(saga(sagas))
    for _ in range(2):  # opened and closed, no Settings window is left behind
        window.open_settings()
        [settings] = window.findChildren(SettingsWindow)
        settings.close_button.click()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert window.findChildren(SettingsWindow) == []

    window.open_settings()
    window.findChildren(SettingsWindow)[0].pick("Flambeau")
    [settings] = [s for s in window.findChildren(SettingsWindow) if s.isVisible()]
    QTest.mouseClick(settings.brightness.dark_button, Qt.MouseButton.LeftButton)
    assert window.palette_ == liveries.named("Flambeau").palette_for(True)
    assert window.crumb_names() == ["Sagas", "Durenmar"]
    again = MainWindow()
    assert (again.theme.name, again.dark) == ("Flambeau", True)


def test_a_theme_that_cannot_be_saved_is_drawn_said_and_tried_again(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
):
    window.choose_theme("Flambeau", True)
    window.open_settings()

    # Settings that can't be read just now aren't written over with this one,
    # and the theme is still drawn.
    update_settings(zoom=110)
    saved, read_text = settings_file().read_bytes(), Path.read_text

    def held(path: Path, encoding: str | None = None) -> str:
        if path == settings_file():
            raise PermissionError(13, "Permission denied", str(path))
        return read_text(path, encoding=encoding)

    told: list[list[str]] = []

    def answer() -> None:
        """Press OK on the notice, once it is up over the Settings window."""
        notice = QApplication.activeModalWidget()
        told.append(words(notice))
        assert isinstance(notice, QDialog)
        notice.reject()

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_text", held)
        QTimer.singleShot(0, answer)
        [settings] = [s for s in window.findChildren(SettingsWindow) if s.isVisible()]
        settings.brightness.light_button.click()
        QTimer.singleShot(0, answer)
        [settings] = [s for s in window.findChildren(SettingsWindow) if s.isVisible()]
        settings.pick("Tremere")
    assert [(said[0], said[-1]) for said in told] == 2 * [
        ("This Theme Wasn't Saved", f"Permission denied: {settings_file()}")
    ]
    assert settings_file().read_bytes() == saved
    assert window.body.p == window.palette_
    assert window.theme.name == "Tremere"

    # Choosing it again saves it, now that they can be.
    [settings] = [s for s in window.findChildren(SettingsWindow) if s.isVisible()]
    settings.pick("Tremere")
    assert (saved_choice()[0].name, load_settings()["zoom"]) == ("Tremere", 110)

    # So does pressing Dark again, when only the save's last step was refused:
    # the notice names the settings, not the temporary file they were in.
    def refused(source: str, target: Path) -> None:
        raise PermissionError(13, "Access is denied", source, None, str(target))

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", refused)
        QTimer.singleShot(0, answer)
        window.choose_theme("Tremere", True)
    assert told[-1][-1] == f"Access is denied: {settings_file()}"
    assert not saved_choice()[1]
    [settings] = [s for s in window.findChildren(SettingsWindow) if s.isVisible()]
    QTest.mouseClick(settings.brightness.dark_button, Qt.MouseButton.LeftButton)
    assert saved_choice()[1]


@pytest.mark.parametrize("damaged", [b'{"zoom": 11', b"[1, 2]", b"\xff\xfe\x00"])
def test_a_damaged_settings_file_is_set_aside_not_written_over(damaged: bytes):
    settings_file().write_bytes(damaged)
    assert load_settings() == {}

    for zoom in (110, 125):
        update_settings(zoom=zoom)
        assert load_settings() == {"zoom": zoom}
        aside = settings_file().with_name("app_settings.damaged.json")
        assert aside.read_bytes() == damaged


def test_a_step_open_keeps_its_words_while_a_seat_changes_the_saga(
    window: MainWindow, sagas: Path
):
    window.open_saga(saga(sagas))
    opened = window.saga
    assert opened is not None
    opened.writer.admit("seat-1", "storyguide")
    step = QDialog(window.page())
    field = QLineEdit(step)
    seen: list[object] = []

    def meanwhile() -> None:
        field.setText("half a na")
        asked = opened.writer.submit(replace(RENAME, actor=Seat("seat-1")))
        seen.append(type(asked.result(WAIT)))
        QApplication.processEvents()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        seen.append("Brigit the Bold" in words(window.page()))
        seen.append((step.isVisible(), field.text()))
        step.accept()

    QTimer.singleShot(0, meanwhile)
    assert window.ask(step) == QDialog.DialogCode.Accepted
    assert seen == [Applied, True, (True, "half a na")]

    # Closing the app cancels every step before it lets the saga go.
    answers: list[tuple[int, bool]] = []

    def picker() -> None:
        QTimer.singleShot(0, window.close)
        answers.append((window.ask(QDialog(window)), under.isVisible()))

    under = QDialog(window)
    QTimer.singleShot(0, picker)
    # Still up after this, it would hold the app open with no window.
    QTimer.singleShot(1000, under.accept)
    assert window.ask(under) == QDialog.DialogCode.Rejected
    assert answers == [(QDialog.DialogCode.Rejected, False)]
    assert window.saga is None


def crumb(window: MainWindow, name: str) -> QPushButton:
    QApplication.processEvents()  # a trail just drawn is shown by its layout
    [found] = [
        button
        for button in window.findChildren(QPushButton)
        if button.objectName() == "crumb"
        and button.text() == name
        and button.isVisible()  # the trail drawn before is on its way out
    ]
    return found


@pytest.mark.shows("page/shelf | Trail (click a name to go back up)")
@pytest.mark.shows("tab/saga/The Troupe | Character cards (open the sheet)")
def test_a_characters_card_opens_their_sheet_and_the_trail_leads_back(
    window: MainWindow, sagas: Path
):
    window.catalog = TROUPE
    window.open_saga(saga(sagas, records=(*RECORDS, FLAMMA)))

    def open_sheet() -> None:
        cards = window.page().findChildren(ClickableCard)
        assert [card.accessibleName() for card in cards] == [
            "Aodhan",
            "Brigit",
            "Flamma",
        ]
        QTest.mouseClick(cards[-1], Qt.MouseButton.LeftButton)
        assert window.crumb_names() == ["Sagas", "Durenmar", "Flamma"]

    open_sheet()
    codex = window.page().findChild(Codex)
    assert codex is not None
    assert codex.chapters() == ["Abilities", "Virtues and Flaws", "Spells"]
    # Each entry with its page, and a spell with its total worked out. The
    # troupe's own are drawn as the book's are, by no code of their own.
    shown = words(window.page())
    for said in (
        *("Abilities (1)", "Ability", "Specialty", "Score", "Experience", "Page"),
        *("Awareness", "searching", "3", "30 / 50 xp", "DE p. 161"),
    ):
        assert said in shown
    # Flamma is in play, so nothing of their creation is shown.
    assert "Creation" not in codex.chapters()
    codex.open_chapter("Virtues and Flaws")
    shown = words(window.page())
    for said in ("Virtues and Flaws (2)", "Kind", "Size", "Tough", "Ash-Born", "Minor"):
        assert said in shown
    codex.open_chapter("Spells")
    shown = words(window.page())
    for said in (
        *("Spells (2)", "Arts", "Level", "Casting Score"),
        *("Pilum of Fire", "CrIg", "20", "16"),
        "Creo 5 (p. 213) + Ignem 10 (p. 213) + Stamina 1 (p. 213)",
        *("Ember of the Troupe", "10", "The Troupe's Pack, p. 7"),
    ):
        assert said in shown

    crumb(window, "Durenmar").click()
    assert window.crumb_names() == ["Sagas", "Durenmar"]
    open_sheet()
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert window.crumb_names() == ["Sagas", "Durenmar"]
    assert window.saga is not None
    open_sheet()
    crumb(window, "Sagas").click()
    assert window.crumb_names() == ["Sagas"]
    assert window.saga is None


def test_a_sheet_is_drawn_again_when_its_character_changes(
    window: MainWindow, sagas: Path
):
    window.open_saga(saga(sagas, records=(*RECORDS, FLAMMA)))
    opened = window.saga
    assert opened is not None
    window.open_character("ch-flamma")
    codex = window.page().findChild(Codex)
    assert codex is not None
    codex.open_chapter("Virtues and Flaws")
    assert "Tough" in words(window.page())
    codex.open_chapter("Spells")
    assert "Pilum of Fire" in words(window.page())

    learnt = replace(
        FLAMMA, name="Flamma the Bold", spells=(TakenEntry(id="spell_palm_of_flame"),)
    )
    change = Put(
        actor=Desk(),
        read=RecordsRead({"ch-flamma": 1}),
        record=learnt,
        words="Flamma learnt a spell.",
    )
    assert isinstance(opened.writer.submit(change).result(WAIT), Applied)
    QApplication.processEvents()
    assert window.crumb_names() == ["Sagas", "Durenmar", "Flamma the Bold"]
    redrawn = window.page().findChild(Codex)
    assert redrawn is not None and redrawn.rail.currentItem().text() == "Spells"
    assert {"Spells (1)", "Palm of Flame"} <= set(words(window.page()))

    # Once another storyguide hides them, the host is back on the saga's page.
    opened.writer.admit("seat-beta", "storyguide")
    hidden = replace(learnt, known=False, storyguide_id="seat-beta")
    change = replace(
        change,
        actor=Seat("seat-beta"),
        read=RecordsRead({"ch-flamma": 2}),
        record=hidden,
    )
    assert isinstance(opened.writer.submit(change).result(WAIT), Applied)
    QApplication.processEvents()
    assert window.crumb_names() == ["Sagas", "Durenmar"]
    assert "Flamma the Bold" not in words(window.page())


def test_a_features_page_opens_in_the_shell_and_is_drawn_again_on_a_change(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    def build(open_saga: OpenSaga, viewer: Viewer, p: Palette) -> QScrollArea:
        page = QScrollArea()
        found = seen(viewer, open_saga.reader, "ch-flamma")
        assert found is not None
        assert isinstance(found.record, Character)
        page.setWidget(QLabel(f"{viewer.id} reads {found.record.name}"))
        return page

    monkeypatch.setitem(SHELL_PAGES, "chronicle", ShellPage("Chronicle", build))
    # Under any key, a feature's page is never what a saga opens on.
    monkeypatch.setitem(SHELL_PAGES, "", ShellPage("Unnamed", build))
    window.open_saga(saga(sagas, records=(*RECORDS, FLAMMA)))
    assert window.crumb_names() == ["Sagas", "Durenmar"]
    window.open_page("chronicle")
    assert window.crumb_names() == ["Sagas", "Durenmar", "Chronicle"]
    assert words(window.page()) == ["host reads Flamma"]

    # A change draws the feature's page again, as it does any other.
    assert window.saga is not None
    change = Put(
        actor=Desk(),
        read=RecordsRead({"ch-flamma": 1}),
        record=replace(FLAMMA, name="Flamma the Bold"),
        words="Flamma is renamed.",
    )
    assert isinstance(window.saga.writer.submit(change).result(WAIT), Applied)
    QApplication.processEvents()
    assert words(window.page()) == ["host reads Flamma the Bold"]
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert window.crumb_names() == ["Sagas", "Durenmar"]
    # A page no feature has added shows the saga's own.
    window.open_page("virtual_tabletop")
    assert window.crumb_names() == ["Sagas", "Durenmar"]


#: Still being made, at 20 in 1220.
NOVA = Character(
    id="ch-nova", name="Nova", play_state="In Creation", year_of_birth=1200
)


def answer_spend(window: MainWindow, path: Path, drive: Callable[[FormWindow], None]):
    """Ask what Nova spends creation experience on in the saga at `path`,
    let `drive` use the box, and close it: whether it was agreed to, and Nova
    as then saved."""
    window.open_saga(path)
    open_saga = window.saga
    assert open_saga is not None
    agreed: list[int] = []

    def answer(box: QDialog) -> int:
        assert isinstance(box, FormWindow)
        box.show()
        drive(box)
        agreed.append(box.result())
        box.close()
        return box.result()

    window.ask = answer
    window.ask_form(
        lambda: SpendCreationForm(character_id="ch-nova").request(
            open_saga.reader, DESKTOP, load_definitive_edition()
        )
    )
    with SagaReader.open(path) as reader:
        nova = reader.get(Character, "ch-nova").record
    return agreed == [QDialog.DialogCode.Accepted], nova


def rows(box: FormWindow) -> dict[str, QWidget]:
    """The box's fields, by what their labels say."""
    found: dict[str, QWidget] = {}
    for at in range(box.grid.rowCount()):
        item = box.grid.itemAtPosition(at, 0)
        label = None if item is None else item.widget()
        if isinstance(label, QLabel):
            found[label.text().replace("&", "")] = label.buddy()
    return found


def pick(box: FormWindow, label: str, value: str) -> None:
    field = rows(box)[label]
    assert isinstance(field, QComboBox)
    at = field.findData(value)
    assert at >= 0, value
    field.setCurrentIndex(at)


def typed(box: FormWindow, label: str, words: str) -> None:
    field = rows(box)[label]
    assert isinstance(field, QLineEdit)
    field.selectAll()
    QTest.keyClicks(field, words)


def press(box: FormWindow, button: str) -> None:
    found = [b for b in box.findChildren(QPushButton) if b.text() == button]
    QTest.mouseClick(found[0], Qt.MouseButton.LeftButton)


def spend_on_area_lore(box: FormWindow) -> None:
    pick(box, "From", "stage_later_life")
    pick(box, "Ability", "ab_area_lore")
    typed(box, "Which one", "Rhine")
    typed(box, "Pool xp", "15")
    typed(box, "Specialty", "towns")


def test_the_box_asks_as_it_is_answered_and_spends_on_confirm(
    window: MainWindow, sagas: Path
):
    def drive(box: FormWindow) -> None:
        assert list(rows(box)) == ["From", "Ability", "Pool xp"]
        assert "Choose an Ability." in words(box)
        spend_on_area_lore(box)
        asked = ["From", "Ability", "Which one", "Pool xp", "Specialty"]
        assert list(rows(box)) == asked
        assert any("Area Lore: Rhine: gains 15 xp" in line for line in words(box))
        press(box, "Spend")

    agreed, nova = answer_spend(window, saga(sagas, records=(NOVA,)), drive)

    assert agreed
    assert nova.abilities == (
        AbilityXp(id="ab_area_lore", detail="Rhine", xp=15, specialty="towns"),
    )


@pytest.mark.parametrize("asked", ["before its box", "under its box"])
def test_a_saga_that_cannot_be_read_when_an_act_is_asked_is_closed_and_said(
    window: MainWindow, sagas: Path, asked: str
):
    path = saga(sagas, records=(NOVA,))
    window.open_saga(path)
    told: list[list[str]] = []
    present = window.ask

    def harm() -> None:
        damage(path, "UPDATE character SET body = '{broken' WHERE id = 'ch-nova'")

    def answer(box: QDialog) -> int:
        if not isinstance(box, FormWindow):
            told.append(words(box))
            return box.result()

        def spend() -> None:
            spend_on_area_lore(box)
            harm()
            press(box, "Spend")
            assert not box.isVisible()

        QTimer.singleShot(0, spend)
        QTimer.singleShot(1000, box.accept)  # or a box left open hangs here
        agreed = present(box)
        assert agreed == QDialog.DialogCode.Rejected
        return agreed

    window.ask = answer
    if asked == "before its box":
        harm()
    form = SpendCreationForm(character_id="ch-nova")
    window.ask_act(Act(label="Spend Experience", form=form))

    [said] = told
    assert said[0] == "This Saga Can't Be Opened"
    assert "is damaged" in said[-1]
    assert window.crumb_names() == ["Sagas"]


def test_cancelling_the_box_changes_nothing(window: MainWindow, sagas: Path):
    def drive(box: FormWindow) -> None:
        spend_on_area_lore(box)
        press(box, "Cancel")

    agreed, nova = answer_spend(window, saga(sagas, records=(NOVA,)), drive)

    assert not agreed and nova == NOVA


def test_a_refusal_is_shown_and_the_box_keeps_what_was_typed(
    window: MainWindow, sagas: Path
):
    def drive(box: FormWindow) -> None:
        pick(box, "Ability", "ab_living_language")
        typed(box, "Which one", "Latin")
        press(box, "Spend")
        assert box.isVisible() and box.result() == QDialog.DialogCode.Rejected
        assert box.error.isVisible() and "Native Language" in box.error.text()
        language = rows(box)["Which one"]
        assert isinstance(language, QLineEdit) and language.text() == "Latin"

    path = saga(sagas, records=(NOVA,))
    agreed, nova = answer_spend(window, path, drive)

    assert not agreed and nova == NOVA
    with SagaReader.open(path) as reader:
        assert reader.change_counter == 1 and not reader.diary()


def test_a_box_gone_stale_asks_again_and_then_spends(window: MainWindow, sagas: Path):
    def drive(box: FormWindow) -> None:
        spend_on_area_lore(box)
        assert window.saga is not None
        renamed = Put(
            actor=Desk(),
            read=RecordsRead({"ch-nova": 1}),
            record=replace(NOVA, name="Nova the Elder"),
            words="Nova was renamed.",
        )
        assert isinstance(window.saga.writer.submit(renamed).result(WAIT), Applied)
        press(box, "Spend")
        assert box.isVisible() and box.error.isVisible()
        press(box, "Spend")
        assert box.result() == QDialog.DialogCode.Accepted

    agreed, nova = answer_spend(window, saga(sagas, records=(NOVA,)), drive)

    assert agreed and nova.name == "Nova the Elder"
    assert [held.xp for held in nova.abilities] == [15]

    def now_in_play(box: FormWindow) -> None:
        """With nothing left to ask, the box stays refused."""
        spend_on_area_lore(box)
        assert window.saga is not None
        done = FinishCreation(
            actor=Desk(),
            read=RecordsRead({"ch-nova": 1}),
            character_id="ch-nova",
        )
        assert isinstance(window.saga.writer.submit(done).result(WAIT), Applied)
        press(box, "Spend")
        typed(box, "Pool xp", "5")
        assert box.error.isVisible() and not box.confirm.isEnabled()

    other = saga(sagas, replace(INFO, name="Semita"), records=(NOVA,))
    agreed, nova = answer_spend(window, other, now_in_play)

    assert not agreed and nova.abilities == ()


def test_typing_in_a_drop_down_narrows_it(window: MainWindow, sagas: Path):
    def drive(box: FormWindow) -> None:
        pick(box, "From", "stage_later_life")
        field = rows(box)["Ability"]
        assert isinstance(field, QComboBox) and not field.isEditable()
        field.setFocus()
        QTest.keyClicks(field, "wim")
        assert field.isEditable()
        completer = field.completer()
        assert completer.completionCount() == 1
        QTest.keyClick(field.lineEdit(), Qt.Key.Key_Return)
        QApplication.processEvents()
        assert not field.isEditable() and field.currentData() == "ab_swim"
        assert box.isVisible() and "Specialty" in rows(box)

    agreed, nova = answer_spend(window, saga(sagas, records=(NOVA,)), drive)

    assert not agreed and nova == NOVA


def test_experience_is_spent_and_taken_back_on_the_characters_page(
    window: MainWindow, sagas: Path
):
    path = saga(sagas, records=(NOVA,))
    # A troupe's own step cites the troupe's book, not the core one.
    step = TROUPE.entries["stage_later_life"]
    window.catalog = Catalog({**TROUPE.entries, step.id: replace(step, citation=PACK)})
    window.open_saga(path)
    window.open_character("ch-nova")
    asked: list[list[str]] = []

    def overspend(box: FormWindow) -> None:
        spend_on_area_lore(box)
        typed(box, "Pool xp", "500")  # more than Later Life gives
        press(box, "Spend")

    def stray_enter(box: FormWindow) -> None:
        QTest.keyClick(box, Qt.Key.Key_Return)
        assert not box.isVisible()

    def too_late(box: FormWindow) -> None:
        """The character changes under the box, which can then only be left."""
        assert window.saga is not None
        renamed = Put(
            actor=Desk(),
            read=RecordsRead({"ch-nova": 2}),
            record=replace(
                seen(DESKTOP, window.saga.reader, "ch-nova").record, name="Nova II"
            ),
            words="Nova was renamed.",
        )
        assert isinstance(window.saga.writer.submit(renamed).result(WAIT), Applied)
        before = export_saga(window.saga.reader)
        press(box, "Take back")
        assert export_saga(window.saga.reader) == before
        assert box.error.isVisible() and not box.confirm.isEnabled()
        press(box, "Cancel")

    drives = [
        overspend,
        stray_enter,
        too_late,
        lambda box: press(box, "Take back"),
    ]

    def answer(box: QDialog) -> int:
        assert isinstance(box, FormWindow)
        box.show()
        asked.append(words(box))
        drives.pop(0)(box)
        return box.result()

    window.ask = answer

    def click(button: str) -> list[str]:
        found = window.page().findChildren(QPushButton)
        next(b for b in found if b.text() == button).click()
        QApplication.processEvents()  # the change is heard on Qt's thread
        return words(window.page())

    spent = click("Spend Experience")
    assert "Creation Ledger (1)" in spent and "Area Lore: Rhine" in spent
    # It is saved, and its step is marked and says why.
    assert "✘ 275 experience points too many spent." in spent
    assert "The Troupe's Pack, p. 7" in spent and "DE p. 49" not in spent
    for _ in range(2):
        assert "Creation Ledger (1)" in click("Take Back")
    undone = click("Take Back")

    assert "Take back the 500 xp spent on Area Lore: Rhine?" in asked[-1]
    assert "Creation Ledger (0)" in undone
    codex = window.page().findChild(Codex)
    assert codex is not None
    codex.open_chapter("Abilities")
    assert "0 / 5 xp" in words(codex.pages.currentWidget())


def test_every_ported_page_of_the_fixture_saga_opens_and_its_act_is_asked(
    window: MainWindow, sagas: Path
):
    path = sagas / "Matrix.armarius"
    assert fixture_saga.main([str(sagas / "nowhere" / path.name)]) == 1
    assert fixture_saga.main([str(path)]) == 0
    written = path.read_bytes()
    assert fixture_saga.main([str(path)]) == 1 and path.read_bytes() == written
    window.redraw()
    assert "Matrix" in words(window.page())
    window.open_saga(path)
    names = [c.accessibleName() for c in window.page().findChildren(ClickableCard)]
    assert window.saga is not None
    people = readable(window.saga.reader, Character, DESKTOP)
    assert sorted(names) == sorted(person.name for person in people)
    asked: list[tuple[str, str]] = []

    def answer(box: QDialog) -> int:
        asked.append((window.crumb_names()[-1], box.windowTitle()))
        return box.result()

    window.ask = answer
    for person in people:
        window.open_character(person.id)
        assert window.crumb_names() == ["Sagas", "Matrix", person.name]
        codex = window.page().findChild(Codex)
        assert codex is not None
        for chapter in codex.chapters():
            codex.open_chapter(chapter)
            current = codex.pages.currentWidget()
            assert "Not in the catalog" not in words(current)
            for button in current.findChildren(QPushButton):
                if button.objectName() == "edit":
                    button.click()

    # The one still being made is the only one handed anything to do.
    assert asked == [("Jocosa", "Spend xp"), ("Jocosa", "Are you sure?")]


def buy_characteristic(character_id: str) -> FormRequest:
    """A second form, to show one needs no screen code of its own."""

    def asks(given: Mapping[str, Answer]) -> Asked:
        which = Question(
            key="characteristic",
            label="Characteristic",
            kind="pick",
            now="",
            choices=tuple(
                Choice(value=name, label=name.capitalize()) for name in CHARACTERISTICS
            ),
        )
        score = Question(key="score", label="Score", kind="number", now=0)
        return Asked(questions=(which, score), says="What it costs.")

    def build(answers: Mapping[str, Answer]) -> Command:
        name, score = answers["characteristic"], answers["score"]
        assert name == "stamina" and isinstance(score, int)
        return BuyCharacteristic(
            actor=Desk(),
            read=RecordsRead({character_id: 1}),
            character_id=character_id,
            characteristic=name,
            score=score,
        )

    return FormRequest(title="Characteristic", asks=asks, build=build, confirm="Buy")


def test_a_second_form_needs_no_screen_code(window: MainWindow, sagas: Path):
    path = saga(sagas, records=(NOVA,))
    window.open_saga(path)

    def answer(box: QDialog) -> int:
        assert isinstance(box, FormWindow)
        box.show()
        press(box, "Buy")
        assert box.isVisible() and "Characteristic: choose one." in words(box)
        pick(box, "Characteristic", "stamina")
        # A number below zero is typed, rubbed out to its sign and typed again.
        typed(box, "Score", "-1")
        score = rows(box)["Score"]
        QTest.keyClick(score, Qt.Key.Key_Backspace)
        QTest.keyClicks(score, "2")
        press(box, "Buy")
        return box.result()

    window.ask = answer
    window.ask_form(lambda: buy_characteristic("ch-nova"))
    with SagaReader.open(path) as reader:
        assert reader.get(Character, "ch-nova").record.stamina == -2


def test_the_style_sheet_draws_a_rule_in_its_pages_colours_and_a_rail_short(
    app: QApplication,
):
    """A draft's page is ruled in its own colours, and a rule shows in the
    Inspector, whose scrolled part is otherwise clear. A rail's rows are
    lower in a short window."""
    theirs = liveries.THEMES[0].palette_for(False)
    page = QWidget()
    page.setStyleSheet(style_sheet(theirs, "Serif"))
    column = QVBoxLayout(page)
    inspector, scrolled, within = QFrame(), QScrollArea(), QWidget()
    inspector.setObjectName("inspector")
    QVBoxLayout(inspector).addWidget(scrolled)
    scrolled.setWidgetResizable(True)
    scrolled.setWidget(within)
    column.addWidget(inspector)
    places = (column, QVBoxLayout(within))
    rules: list[tuple[QLabel, Palette]] = []
    for place in places:
        for p in (theirs, for_mode(theirs, True)):
            line = QLabel()
            line.setFixedHeight(4)
            styled(line, p, "rowRule")
            place.addWidget(line)
            rules.append((line, p))
    rail = QListWidget()
    styled(rail, theirs, "rail")
    rail.addItem("Abilities")
    column.addWidget(rail)
    page.show()
    app.processEvents()
    tall = rail.sizeHintForRow(0)
    rail.setProperty("short", True)
    rail.style().polish(rail)
    assert tall - rail.sizeHintForRow(0) == 2 * (RAIL_ROW - SHORT_RAIL_ROW)
    assert theirs["rule"] != for_mode(theirs, True)["rule"]
    for line, p in rules:
        drawn = line.grab().toImage().pixelColor(2, 2)
        assert drawn.name() == QColor(p["rule"]).name()


@pytest.mark.shows("page/shelf | Settings gear")
def test_the_gear_opens_settings(window: MainWindow):
    QTest.mouseClick(window.settings, Qt.MouseButton.LeftButton)

    assert any(w.isVisible() for w in window.findChildren(SettingsWindow))


@pytest.mark.shows("page/shelf | q: quit")
def test_q_closes_the_window(window: MainWindow):
    QTest.keyClick(window, Qt.Key.Key_Q)

    assert not window.isVisible()


@pytest.mark.shows("page/shelf | Window buttons and dragging the title bar")
def test_the_title_bar_drags_maximises_minimises_and_closes(window: MainWindow):
    with patch.object(window.windowHandle(), "startSystemMove") as moved:
        QTest.mousePress(window.drag, Qt.MouseButton.LeftButton)
    moved.assert_called_once()

    QTest.mouseDClick(window.drag, Qt.MouseButton.LeftButton)
    assert window.isMaximized()
    buttons = window.controls.buttons
    QTest.mouseClick(buttons[MAXIMISE], Qt.MouseButton.LeftButton)
    assert not window.isMaximized()
    QTest.mouseClick(buttons[MINIMISE], Qt.MouseButton.LeftButton)
    assert window.isMinimized()
    QTest.mouseClick(buttons[CLOSE], Qt.MouseButton.LeftButton)
    assert not window.isVisible()


@pytest.mark.shows("page/shelf | Season headpiece under the title bar")
def test_the_headpiece_shows_the_open_sagas_season(window: MainWindow, sagas: Path):
    path = saga(sagas)
    plain = window.headpiece.grab().toImage()

    window.open_saga(path)

    assert window.headpiece.saga == INFO
    assert window.headpiece.grab().toImage() != plain
    window.back()
    assert window.headpiece.saga is None


def _assert_codex_retries_and_cleans_rows(
    codex: Codex, attempts: dict[str, int], built: list[str]
) -> None:
    _click_rail(codex, "Spells")
    assert attempts["Spells"] == 1 and built == ["Abilities"]
    _click_rail(codex, "Spells")
    assert attempts["Spells"] == 2 and built == ["Abilities", "Spells"]

    _right_click_rail(codex, "Flaws")
    assert attempts["Flaws"] == 1
    _click_rail(codex, "Flaws")
    assert attempts["Flaws"] == 2 and "Flaws" in built
    _press_and_drag_off(codex, "Notes")
    assert attempts["Notes"] == 1
    _click_rail(codex, "Notes")
    assert attempts["Notes"] == 2 and "Notes" in built

    codex.open_chapter("Virtues")
    assert attempts["Virtues"] == 1 and "Virtues" not in built
    assert codex.open_chapter("Virtues")
    assert attempts["Virtues"] == 2 and "Virtues" in built
    assert codex.open_chapter("Missing") is False and codex.open_chapter("Abilities")

    codex.inspect_summary(
        Summary(
            title="Pilum of Fire",
            subtitle="CrIg",
            facts=(Fact(label="Level", value="20"),),
            description="Short",
            abridged=True,
            full_description="Full text for Pilum of Fire",
        ),
        extra=QLabel("Extra note"),
    )
    assert codex.inspector.title.text() == "Pilum of Fire"
    assert "Extra note" in words(codex.inspector)
    assert any(
        b.text() == "Read in full" for b in codex.inspector.findChildren(QPushButton)
    )
    holder = offer_rows(QLabel("rows"), "spells", lambda _id: None)
    offer_rows(holder, "spells", lambda _id, w=holder: w)
    ref = weakref.ref(holder)
    del holder
    gc.collect()
    assert ref() is None


def _press_and_drag_off(codex: Codex, name: str) -> None:
    row = codex.chapters().index(name)
    rect = codex.rail.visualItemRect(codex.rail.item(row))
    viewport = codex.rail.viewport()
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=rect.center())
    QTest.mouseRelease(
        viewport, Qt.MouseButton.LeftButton, pos=viewport.rect().bottomRight()
    )


def _right_click_rail(codex: Codex, name: str) -> None:
    row = codex.chapters().index(name)
    rect = codex.rail.visualItemRect(codex.rail.item(row))
    QTest.mouseClick(
        codex.rail.viewport(), Qt.MouseButton.RightButton, pos=rect.center()
    )


def test_codex_runs_on_port_summary_and_edge_grip_folds_inspector(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
):
    """The Codex opens on the port's Summary, retries a failed lazy chapter,
    folds the Inspector via its left-edge grip even when settings can't save,
    and keeps titles plain text."""
    p = liveries.THEMES[0].palette_for(False)
    assert "</span> after" in to_html(markdown_text("**foo\\\\** after"), p)
    assert (
        plain("[b]foo\\\\[/b] after"),
        markdown_text("*first **second***"),
        markdown_text("**first *second***"),
        markdown_text("~~(***both** italic*)~~"),
        markdown_text("***both***"),
    ) == (
        "foo\\ after",
        "[i]first [b]second[/b][/i]",
        "[b]first [i]second[/i][/b]",
        "[s]([i][b]both[/b] italic[/i])[/s]",
        "[b][i]both[/i][/b]",
    )

    summary = Summary(
        title="<b>Leandro</b><img src='x'>",
        subtitle="<i>Seeker</i>",
        facts=(Fact(label="Age", value="50"),),
    )
    codex = Codex(p, summary)
    built: list[str] = []
    attempts: dict[str, int] = {}
    fail_once = {
        "Abilities": True,
        "Spells": True,
        "Virtues": True,
        "Flaws": True,
        "Notes": True,
    }

    def lazy(name: str) -> QWidget:
        attempts[name] = attempts.get(name, 0) + 1
        if fail_once.pop(name, False):
            raise RuntimeError(f"{name} failed once")
        built.append(name)
        return QLabel(f"Chapter {name}")

    for title, icon in (
        ("Abilities", "abilities"),
        ("Spells", "spells"),
        ("Virtues", "virtues_and_flaws"),
        ("Flaws", "virtues_and_flaws"),
        ("Notes", "abilities"),
    ):
        codex.add(title, icon, lambda n=title: lazy(n))
    codex.resize(1200, 720)
    with pytest.raises(RuntimeError, match="Abilities failed once"):
        codex.settle()
    codex.show()
    app.processEvents()
    assert built == ["Abilities"]
    assert (
        codex.inspector.title.textFormat()
        == codex.inspector.subtitle.textFormat()
        == Qt.TextFormat.PlainText
    )
    assert codex.inspector.title.text() == "<b>Leandro</b><img src='x'>"
    assert "Age:" in codex.inspector.body.text() and "50" in codex.inspector.body.text()
    assert not hasattr(codex.inspector, "fold")
    assert codex.inspector_pane.fold_button.isVisible()

    def refuse_save(**_: object) -> None:
        raise PermissionError("read only")

    with monkeypatch.context() as patch:
        patch.setattr("armarius.settings.update_settings", refuse_save)
        QTest.mouseClick(codex.inspector_pane.fold_button, Qt.MouseButton.LeftButton)
        app.processEvents()
        assert (
            codex.inspector_pane.collapsed
            and codex.inspector_pane.strip.isVisible()
            and not codex.inspector_pane.fold_button.isVisible()
        )
        QTest.mouseClick(codex.inspector_pane.strip, Qt.MouseButton.LeftButton)
        app.processEvents()
        assert not codex.inspector_pane.collapsed

    _assert_codex_retries_and_cleans_rows(codex, attempts, built)
    codex.close()


def _click_rail(codex: Codex, name: str) -> None:
    row = codex.chapters().index(name)
    rect = codex.rail.visualItemRect(codex.rail.item(row))
    QTest.mouseClick(
        codex.rail.viewport(), Qt.MouseButton.LeftButton, pos=rect.center()
    )


def _assert_creation_scroll_resets(
    window: MainWindow, creating: Character, monkeypatch: pytest.MonkeyPatch
) -> None:
    window.resize(1280, 420)
    window.open_character(creating.id)
    creating_codex = window.page().findChild(Codex)
    assert creating_codex is not None and creating_codex.chapters()[0] == "Creation"
    step_row = creating_codex.pages.currentWidget().findChild(QFrame, "sheetRow")
    assert step_row is not None
    QTest.mouseClick(step_row, Qt.MouseButton.LeftButton)
    assert creating_codex.inspector.subtitle.text() == ""
    assert "Source:" in creating_codex.inspector.body.text()
    creating_area = creating_codex.pages.currentWidget()
    assert isinstance(creating_area, QScrollArea)
    bar = creating_area.verticalScrollBar()
    bar.setRange(0, 200)
    bar.setValue(120)
    with monkeypatch.context() as patch:
        patch.setattr("armarius.port.views.creation_view", lambda *_a: None)
        window.redraw(keep_place=True)
        QApplication.processEvents()
    after_codex = window.page().findChild(Codex)
    assert after_codex is not None and after_codex.chapters()[0] == "Abilities"
    after_area = after_codex.pages.currentWidget()
    assert isinstance(after_area, QScrollArea)
    assert after_area.verticalScrollBar().maximum() > 0
    assert after_area.verticalScrollBar().value() == 0
    window.resize(1280, 860)


def test_sheet_rail_clicks_compact_window_and_single_chapter(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    """Clicking rail chapters turns the sheet, resizing a short window draws
    compact rail rows, finishing Creation resets scroll on Abilities, and a
    single-chapter page renders without other tabs."""
    from armarius.gui import sheet_page as sheet_page_mod
    from armarius.port import SECTIONS

    assert set(SECTIONS) <= set(sheet_page_mod._SECTION_ICONS)
    creating = replace(
        FLAMMA,
        id="ch-creating",
        name="Novice",
        play_state="In Creation",
        year_of_birth=1200,
        abilities=tuple(
            AbilityXp(id=ab_id, xp=15)
            for ab_id in (
                "ab_awareness",
                "ab_artes_liberales",
                "ab_athletics",
                "ab_brawl",
                "ab_charm",
                "ab_concentration",
                "ab_folk_ken",
                "ab_guile",
                "ab_magic_theory",
                "ab_parma_magica",
            )
        ),
    )
    window.resize(1280, 860)
    window.open_saga(saga(sagas, records=(*RECORDS, FLAMMA, creating)))
    _assert_creation_scroll_resets(window, creating, monkeypatch)

    window.open_character("ch-flamma")
    codex = window.page().findChild(Codex)
    assert codex is not None and not codex.short_rows()
    assert codex.chapters() == ["Abilities", "Virtues and Flaws", "Spells"]
    assert "Spring 1220" in words(codex.side)

    _click_rail(codex, "Spells")
    assert "Pilum of Fire" in words(codex.pages.currentWidget())
    codex.rail.setFocus()
    QTest.keyClick(codex.rail, Qt.Key.Key_Up)
    assert codex.rail.currentItem().text() == "Virtues and Flaws"
    assert "Tough" in words(codex.pages.currentWidget())

    window.resize(1100, 700)
    QApplication.processEvents()
    assert codex.short_rows()
    window.resize(1280, 860)
    QApplication.processEvents()
    assert not codex.short_rows()

    only_abilities = {"abilities": SECTIONS["abilities"]}
    monkeypatch.setattr("armarius.port.views.SECTIONS", only_abilities)
    window.redraw()
    single = window.page().findChild(Codex)
    assert single is not None and single.chapters() == ["Abilities"]


def _assert_read_in_full_survives_redraw_and_cleans_up(
    window: MainWindow, codex: Codex
) -> None:
    from PySide6.QtWidgets import QDialog
    from shiboken6 import isValid

    read_button = next(
        b
        for b in codex.inspector.findChildren(QPushButton)
        if b.text() == "Read in full"
    )
    QTest.mouseClick(read_button, Qt.MouseButton.LeftButton)
    reading = codex.inspector._reading
    assert reading is not None and reading.isVisible()
    full_labels = " ".join(label.text() for label in reading.findChildren(QLabel))
    assert len(full_labels) > 750 and "Artes Liberales" in full_labels

    # An unrelated saga change redraws the sheet without destroying the open dialog.
    opened = window.saga
    assert opened is not None
    assert isinstance(
        opened.writer.submit(
            Put(
                actor=Desk(),
                read=RecordsRead({FLAMMA.id: 1}),
                record=replace(FLAMMA, name="Flamma Renamed"),
                words="Renamed Flamma.",
            )
        ).result(WAIT),
        Applied,
    )
    QApplication.processEvents()
    assert isValid(reading) and reading.isVisible()
    reading.close()
    QApplication.processEvents()
    assert not isValid(reading)

    # Opening and closing Read in full repeatedly leaves no hidden dialogs behind.
    redrawn = window.page().findChild(Codex)
    assert redrawn is not None
    row = redrawn.pages.currentWidget().findChild(QFrame, "sheetRow")
    assert row is not None
    QTest.mouseClick(row, Qt.MouseButton.LeftButton)
    again_button = next(
        b
        for b in redrawn.inspector.findChildren(QPushButton)
        if b.text() == "Read in full"
    )
    for _ in range(3):
        QTest.mouseClick(again_button, Qt.MouseButton.LeftButton)
        QApplication.processEvents()
        opened_dialog = redrawn.inspector._reading
        assert opened_dialog is not None
        opened_dialog.close()
        QApplication.processEvents()
    assert not window.findChildren(QDialog)


def test_sheet_inspector_rules_totals_fold_memory_and_themes(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    """Clicking sheet rows shows rules, Read in full, and worked totals in the
    Inspector; the left-edge grip folds it and remembers the fold across
    pages and House liveries."""
    from armarius.gui import motion

    leandro = replace(
        FLAMMA,
        id="ch-leandro",
        name="Leandro",
        year_of_birth=1170,
        abilities=(AbilityXp(id="ab_artes_liberales", xp=30, specialty="astronomy"),),
    )
    window.resize(1280, 860)
    window.open_saga(saga(sagas, records=(*RECORDS, FLAMMA, leandro)))
    window.open_character("ch-leandro")
    codex = window.page().findChild(Codex)
    assert codex is not None
    assert codex.inspector.title.text() == "Leandro"
    assert "Age:" in codex.inspector.body.text() and "50" in codex.inspector.body.text()

    row = codex.pages.currentWidget().findChild(QFrame, "sheetRow")
    assert row is not None
    QTest.mouseClick(row, Qt.MouseButton.LeftButton)
    assert codex.inspector.title.text() == "Artes Liberales"
    assert "Read in full" in codex.inspector.body.text()
    _assert_read_in_full_survives_redraw_and_cleans_up(window, codex)
    codex = window.page().findChild(Codex)
    assert codex is not None

    _click_rail(codex, "Spells")
    spell_row = codex.pages.currentWidget().findChild(QFrame, "sheetRow")
    assert spell_row is not None
    QTest.mouseClick(spell_row, Qt.MouseButton.LeftButton)
    assert codex.inspector.title.text() == "Pilum of Fire"
    assert (
        "Creo:" in codex.inspector.body.text()
        and "DE p. 213" in codex.inspector.body.text()
    )

    QTest.mouseClick(codex.inspector_pane.fold_button, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    assert codex.inspector_pane.collapsed
    for theme_name, dark in (
        ("Flambeau", True),
        ("Bonisagus", False),
        ("Tytalus", True),
    ):
        window.choose_theme(theme_name, dark)
        reopened = window.page().findChild(Codex)
        assert reopened is not None and reopened.inspector_pane.collapsed
        assert reopened.rail.currentItem().text() == "Spells"

    # Reset motion's cached player afterwards so animation stays off for later tests.
    monkeypatch.setattr(motion, "_player", None)
    monkeypatch.delenv(motion.ENV_VAR, raising=False)
    motion.set_reduced(True)
    reopened.inspect_summary(Summary(title="Quiet"))
    assert reopened.inspector_pane.pulses == 0
    motion.set_reduced(False)
    reopened.inspect_summary(Summary(title="Pulsed"))
    assert reopened.inspector_pane.pulses == 1
    QTest.mouseClick(reopened.inspector_pane.strip, Qt.MouseButton.LeftButton)
    assert not reopened.inspector_pane.collapsed


def test_picture_script_saves_light_and_dark_pictures_of_fixture_pages(
    app: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """tools/page_pictures.py renders distinct light and dark pictures of
    fixture-saga pages offscreen, rejects unknown pages/themes, and maps
    renamed 5.4.0 chapters cleanly."""
    import subprocess

    import page_pictures

    out = tmp_path / "shots"
    assert page_pictures.main(["--out", str(out), "no_such_page"]) == 1
    assert (
        page_pictures.main(["--out", str(out), "--theme", "NoSuchTheme", "saga"]) == 1
    )
    assert (
        page_pictures.resolve_v5_chapter(
            "Virtues and Flaws", ["Abilities", "Virtues & Flaws"]
        )
        == "Virtues & Flaws"
    )
    assert (
        page_pictures.resolve_v5_chapter("Spells", ["Abilities", "Hermetic Magic"])
        == "Hermetic Magic"
    )
    with pytest.raises(ValueError, match="no chapter"):
        page_pictures.resolve_v5_chapter("Missing", ["Abilities"])

    def fail_before(*_args: object, **_kwargs: object) -> list[Path]:
        raise subprocess.CalledProcessError(
            1, ["python", "-c", "HIDDEN_RUNNER_SOURCE"], stderr="missing 5.4.0 tag\n"
        )

    with monkeypatch.context() as patch:
        patch.setattr(page_pictures, "shoot_current", lambda *_a, **_k: [])
        patch.setattr(page_pictures, "shoot_before", fail_before)
        assert page_pictures.main(["--out", str(out), "--before", "saga"]) == 1
        err = capsys.readouterr().err
        assert "missing 5.4.0 tag" in err and "HIDDEN_RUNNER_SOURCE" not in err

    assert (
        page_pictures.main(
            [
                "--out",
                str(out),
                "--size",
                "1280x720",
                "saga",
                "character:mag1",
                "character:creating",
            ]
        )
        == 0
    )
    expected = {
        "saga-light.webp",
        "saga-dark.webp",
        "character-mag1-light.webp",
        "character-mag1-dark.webp",
        "character-creating-light.webp",
        "character-creating-dark.webp",
    }
    written = {p.name for p in out.iterdir() if p.is_file() and p.stat().st_size > 0}
    assert expected <= written
    assert (out / "character-mag1-light.webp").read_bytes() != (
        out / "character-mag1-dark.webp"
    ).read_bytes()
    assert (out / "saga-light.webp").read_bytes() != (
        out / "character-mag1-light.webp"
    ).read_bytes()
