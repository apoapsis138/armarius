"""A saga's own page on the desktop, offscreen: its chapters list what the port
hands over, and a card opens what it can."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, saga_snapshot, writer_on
from gui_kit import (
    RECORDS,
    answers,
    app_fixture,  # noqa: F401
    click_rail,
    listed_in,
    pick,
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
from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QColor, QImage, QImageWriter, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from armarius.catalog import load_definitive_edition
from armarius.commands import (
    AdvanceSeason,
    Applied,
    Command,
    Desk,
    Put,
    RecordsRead,
    Result,
    UndoAdvance,
    WholeSaga,
)
from armarius.gui.cards import ClickableCard, NewCard
from armarius.gui.character_sheet import CharacterSheet
from armarius.gui.form_window import FormWindow
from armarius.gui.saga_page import SagaPage
from armarius.gui.season_panel import SeasonPanel
from armarius.gui.style.few_lines import FewLines
from armarius.gui.style.pieces import Card, EndLine, serif
from armarius.gui.style.tab_order import stops
from armarius.gui.style.tokens import VALUE
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.gui.worksheet import WorksheetPage
from armarius.port import Asked, FormRequest, Question, saga_view
from armarius.port.biography import AgeForm
from armarius.records import Character, Covenant, SagaDate
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader, SagaStore
from armarius.store.pictures import file_of

LED = replace(INFO, storyguide="Alex", description="A young covenant.")
LEANDRO = Character(
    id="ch-leandro",
    name="Leandro",
    type="magus",
    house="house_criamon",
    covenant_id="cov-1",
    year_of_birth=1170,
)
NO_TEMPLATE = (
    "None: the character starts In Creation, built step by step. A template is a "
    "ready-to-play character from the book, or its Virtues and Flaws for one."
)
RED, BLUE = QColor("#ff0000"), QColor("#0000ff")


def codex(page: QWidget) -> Codex:
    found = page.findChild(Codex)
    assert found is not None
    return found


def chapter(window: MainWindow) -> QWidget:
    """The chapter on show."""
    shown = codex(window.page()).pages.currentWidget()
    assert shown is not None
    return shown


def cards(page: QWidget) -> dict[str, ClickableCard]:
    return {card.accessibleName(): card for card in page.findChildren(ClickableCard)}


def new_card(window: MainWindow) -> NewCard:
    [found] = chapter(window).findChildren(NewCard)
    return found


def answered(window: MainWindow, drive: Callable[[FormWindow], None]) -> None:
    """Press New Character on the page and let `drive` use the box it opens."""

    def answer(box: QDialog) -> int:
        assert isinstance(box, FormWindow)
        box.show()
        drive(box)
        box.close()
        return box.result()

    window.ask = answer
    new_card(window).setFocus()
    QTest.keyClick(new_card(window), Qt.Key.Key_Return)


def characters(path: Path) -> list[Character]:
    with SagaReader.open(path) as reader:
        return [each.record for each in reader.find(Character)]


def drawn_on(card: QWidget) -> QPixmap:
    """The picture at the head of `card`."""
    return next(
        label.pixmap()
        for label in card.findChildren(QLabel)
        if not label.pixmap().isNull()
    )


def wide_portrait() -> bytes:
    """A PNG three times as wide as it is high, red but for its blue middle."""
    image = QImage(90, 30, QImage.Format.Format_RGB32)
    image.fill(RED)
    for x in range(30, 60):
        for y in range(30):
            image.setPixelColor(x, y, BLUE)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    QImageWriter(buffer, b"png").write(image)
    return bytes(buffer.data().data())


@pytest.mark.shows("page/saga")
@pytest.mark.shows("tab/saga/The Troupe")
@pytest.mark.shows("page/saga | Side rail of chapters")
@pytest.mark.shows("page/saga | Inspector panel")
@pytest.mark.shows("page/saga | Inspector fold grip")
@pytest.mark.shows("page/saga | Season panel at the rail's foot: medallion and date")
@pytest.mark.shows("page/saga | Saga header: storyguide and description")
@pytest.mark.shows("page/saga | Saga summary in the Inspector")
@pytest.mark.shows("page/saga | Inspector: storyguide name")
def test_the_troupe_lists_every_character_and_a_card_opens_their_sheet(
    window: MainWindow, sagas: Path
):
    path = saga(sagas, LED, (*RECORDS, LEANDRO))
    window.open_saga(path)

    assert window.crumb_names() == ["Sagas", "Durenmar"]
    assert codex(window.page()).chapters() == [
        "The Troupe",
        "The Covenants",
        "Seasons",
        "Calendarium",
        "Places",
        "Saga Settings",
        "Saga Management",
    ]
    shown = words(window.page())
    assert {"Storyguide Alex  ·  Spring 1220", "A young covenant."} <= set(shown)
    listed = words(chapter(window))
    assert "Characters (3)" in listed
    assert {"Magus of House Criamon", "Age 50"} <= set(listed)
    # The Inspector sums the saga up until something is chosen.
    beside = codex(window.page()).inspector
    assert beside.title.text() == "Durenmar"
    assert "Storyguide Alex  ·  Spring 1220" in words(beside)
    QApplication.processEvents()  # a page just put in its layout is shown by it
    assert codex(window.page()).inspector_pane.fold_button.isVisible()
    foot = codex(window.page()).foot
    assert isinstance(foot, SeasonPanel)
    assert foot.card.accessibleName() == "Spring 1220. Advance Season"

    people = cards(chapter(window))
    assert list(people) == ["Aodhan", "Brigit", "Leandro"]
    people["Leandro"].setFocus()
    QTest.keyClick(people["Leandro"], Qt.Key.Key_Return)
    assert window.crumb_names() == ["Sagas", "Durenmar", "Leandro"]


@pytest.mark.shows("tab/saga/The Covenants")
@pytest.mark.shows("tab/saga/The Covenants | Covenant cards (listed only)")
@pytest.mark.shows("tab/saga/The Covenants | Unassigned Characters")
def test_the_covenants_lists_who_is_in_none_and_is_come_back_to(
    window: MainWindow, sagas: Path
):
    window.open_saga(saga(sagas, LED, (*RECORDS, LEANDRO)))
    click_rail(codex(window.page()), "The Covenants")
    listed = words(chapter(window))
    assert {"Covenants (1)", "Durenmar", "Unassigned Characters (2)"} <= set(listed)

    # A covenant has no page yet, so its card is no button.
    [held] = [
        card
        for card in chapter(window).findChildren(Card)
        if not isinstance(card, ClickableCard)
    ]
    QTest.mouseClick(held, Qt.MouseButton.LeftButton)
    assert window.crumb_names() == ["Sagas", "Durenmar"]

    people = cards(chapter(window))
    assert list(people) == ["Aodhan", "Brigit"]
    QTest.mouseClick(people["Brigit"], Qt.MouseButton.LeftButton)
    assert window.crumb_names() == ["Sagas", "Durenmar", "Brigit"]
    window.back()
    assert codex(window.page()).rail.currentItem().text() == "The Covenants"


@pytest.mark.shows("tab/saga/The Troupe | Character cards: portrait and detail line")
def test_a_portrait_is_cropped_to_its_middle_and_one_that_wont_draw_is_done_without(
    window: MainWindow, sagas: Path
):
    path = saga(sagas, LED)
    with SagaStore.open(path) as store, store.write() as tx:
        good = tx.keep_picture("portraits", wide_portrait())
        cut_short = tx.keep_picture("portraits", wide_portrait()[:40])
        tx.put(Character(id="ch-good", name="Good", portrait=good))
        tx.put(Character(id="ch-cut", name="Cut Short", portrait=cut_short))
        unread = tx.keep_picture("portraits", wide_portrait() + b"unread")
        tx.put(Character(id="ch-unread", name="Unread", portrait=unread))
    file = file_of(path, "portraits", unread)
    file.unlink()
    file.mkdir()  # there, but no file to read
    window.open_saga(path)

    people = cards(chapter(window))
    middle = drawn_on(people["Good"]).toImage()
    assert middle.width() == middle.height()
    assert {middle.pixelColor(x, 5).name() for x in (5, middle.width() - 5)} == {
        BLUE.name()
    }
    figure = drawn_on(people["Aodhan"]).toImage()
    assert drawn_on(people["Cut Short"]).toImage() == figure
    assert drawn_on(people["Unread"]).toImage() == figure


def test_a_sagas_words_are_shown_as_they_were_written(window: MainWindow, sagas: Path):
    marked = replace(LED, storyguide="<b>Alex</b>", description="<u>Old.</u>")
    window.open_saga(
        saga(sagas, marked, (replace(LEANDRO, name="<s>Leo</s>", covenant_id=None),))
    )
    page = window.page()
    by = "Storyguide <b>Alex</b>  ·  Spring 1220"
    shown = [
        label.text()
        for label in page.findChildren(QLabel)
        if label.textFormat() == Qt.TextFormat.PlainText
    ]
    assert shown.count(by) == 2  # the header and the Inspector
    assert {"<u>Old.</u>", "<s>Leo</s>"} <= set(shown)

    # A line cut short is whole in its tooltip, which Qt reads as HTML too.
    cut = EndLine("<b>Alex</b>", "#000000", serif(VALUE))
    cut.resize(20, 20)
    cut.set_cut(True)
    assert "&lt;b&gt;Alex" in cut.toolTip()


def described(window: MainWindow, sagas: Path, name: str, told: str) -> FewLines:
    """What the open page of a saga about `told` shows of it."""
    window.open_saga(saga(sagas, replace(LED, name=name, description=told)))
    QApplication.processEvents()
    box = window.page().findChild(FewLines)
    assert box is not None
    return box


def test_a_long_description_scrolls_within_four_lines(window: MainWindow, sagas: Path):
    window.resize(1280, 720)
    window.show()
    for name, told, scrolls in (
        ("One", "A line.", False),
        ("Four", "A line.\n" * 3 + "A line.", False),
        ("Runes", "\u16a0\u16a2\u16a6\n" * 3 + "\u16a8", False),
        ("Five", "A line.\n" * 4 + "A line.", True),
        ("Unbroken", "W" * 2000, True),
        ("Wide letters", "\u2e3b" * 35, False),
    ):
        box = described(window, sagas, name, told)
        assert window.height() == 720
        assert box.words.width() <= box.viewport().width()
        line = box.words.fontMetrics().lineSpacing()
        assert box.height() == (4 * line if scrolls else box.words.height())
        assert box.verticalScrollBar().isVisible() is scrolls
        assert (box in stops(window, [])) is scrolls
        QTest.keyClick(box, Qt.Key.Key_Down)
        assert (box.verticalScrollBar().value() > 0) is scrolls


def test_a_description_is_all_in_reach_at_every_width(window: MainWindow, sagas: Path):
    window.show()
    window.activateWindow()
    box = described(window, sagas, "Wide", "A young covenant in the forest. " * 20)
    seen: set[bool] = set()
    for width in (*range(1070, 1500, 10), 2200, *range(1500, 1070, -30)):
        window.resize(width, 820)
        QApplication.processEvents()
        scrolls = box in stops(window, [])
        seen.add(scrolls)
        bar = box.verticalScrollBar()
        assert (bar.isVisible(), bar.maximum() > 0) == (scrolls, scrolls), width
        if scrolls:
            box.setFocus()
        assert box.hasFocus() is scrolls
    assert seen == {True, False}


def test_a_short_description_lets_the_window_be_as_low_as_its_words_do(
    window: MainWindow, sagas: Path
):
    window.show()
    box = described(window, sagas, "Low", "A line.")
    line, least = box.height(), window.minimumSizeHint().height()
    window.open_saga(saga(sagas, replace(LED, name="Bare", description="")))
    QApplication.processEvents()
    layout = window.page().layout()
    assert layout is not None
    assert least - window.minimumSizeHint().height() == line + layout.spacing()


@pytest.mark.parametrize(
    ("told", "width", "height"),
    [
        ("A line.\n" * 4 + "A line.", 800, 200),
        ("A young covenant in the forest. " * 7, 800, 40),
        ("W" * 200, 500, 200),
        ("A\u00a0young\u00a0covenant\u00a0" * 20, 500, 200),
    ],
    ids=["room to spare", "too low", "narrow", "narrow with joined words"],
)
def test_few_lines_are_all_in_reach_in_a_box_of_any_size(
    app: QApplication, told: str, width: int, height: int
):
    label = QLabel(told)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    holder = QWidget()
    few = FewLines(label, 4)
    QVBoxLayout(holder).addWidget(few)
    holder.resize(width, height)
    holder.show()
    QApplication.processEvents()
    assert few.height() < 5 * label.fontMetrics().lineSpacing()
    assert label.width() <= few.viewport().width()
    bar = few.verticalScrollBar()
    scrolls = bar.maximum() > 0
    assert bar.isVisible() is scrolls
    assert (few.focusPolicy() == Qt.FocusPolicy.StrongFocus) is scrolls
    assert scrolls or label.height() <= few.height()


def test_only_the_left_button_clicks_a_card(window: MainWindow, sagas: Path):
    window.open_saga(saga(sagas, LED))
    window.ask = lambda box: pytest.fail(f"{box.windowTitle()} was asked")
    for button in (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton):
        QTest.mouseClick(new_card(window), button)
        QTest.mouseClick(cards(chapter(window))["Brigit"], button)
    assert window.crumb_names() == ["Sagas", "Durenmar"]


def test_a_box_with_no_line_to_wrap_is_as_high_as_what_it_asks(window: MainWindow):
    ready = Question(key="ready", label="Ready?", kind="yes_no", now=True)
    request = FormRequest(
        title="Ready",
        asks=lambda _: Asked(questions=(ready,)),
        build=lambda _: pytest.fail("nothing is built"),
    )
    box = FormWindow(
        request,
        lambda: request,
        lambda _command: pytest.fail("nothing was agreed to"),
        window.palette_,
        window,
        window.ask,
    )
    assert box.height() == box.sizeHint().height()


def test_an_age_asked_again_gives_the_same_year_of_birth_in_another_year(
    window: MainWindow, sagas: Path
):
    alone = replace(LEANDRO, covenant_id=None, play_state="In Creation")
    winter = SagaDate(year=1220, month=12, day=1)
    path = saga(sagas, replace(LED, date=winter), (alone,))
    with writer_on(path) as writer, SagaReader.open(path) as reader:

        def ask() -> FormRequest | None:
            form = AgeForm(character_id=alone.id)
            return form.request(reader, DESKTOP, load_definitive_edition())

        def send(command: Command | UndoAdvance) -> Result:
            return writer.submit(command).result(10)

        def meanwhile(**changes: Any) -> None:
            found = reader.get(Character, alone.id)
            read = RecordsRead({alone.id: found.version})
            record = replace(found.record, **changes)
            put = Put(actor=Desk(), read=read, record=record, words="Changed.")
            assert isinstance(send(put), Applied)

        def refused() -> None:
            before = saga_snapshot(path)
            press(box, "Save")
            assert box.error.text() and saga_snapshot(path) == before

        def advance() -> None:
            whole = WholeSaga(change_counter=reader.change_counter)
            assert isinstance(send(AdvanceSeason(actor=Desk(), read=whole)), Applied)

        before = ask()
        assert before is not None
        box = FormWindow(before, ask, send, window.palette_, window, window.ask)
        field = rows(box)["Age"]
        assert isinstance(field, QLineEdit)
        # The same age typed another way is no change, so theirs is taken up.
        typed(box, "Age", " 050")
        meanwhile(year_of_birth=1160)
        refused()
        assert field.text() == "60" and "born 1160" in words(box)

        typed(box, "Age", "31")
        meanwhile(name="Leandro of Criamon")
        advance()
        refused()
        assert field.text() == "32" and "born 1189" in words(box)
        press(box, "Save")
        assert reader.get(Character, alone.id).record.year_of_birth == 1189

        # Born this year, which is still to come once the season is undone.
        latest = ask()
        assert latest is not None
        box = FormWindow(latest, ask, send, window.palette_, window, window.ask)
        typed(box, "Age", "0")
        undo = UndoAdvance(actor=Desk(), confirm_at=reader.change_counter)
        assert isinstance(send(undo), Applied)
        meanwhile(name="Leandro")
        refused()
        assert box.says.text() == "Age is a whole number, or nothing."
        field = rows(box)["Age"]
        assert isinstance(field, QLineEdit) and field.text() == "-1"
        assert not any(said.startswith("born") for said in words(box))


def test_a_year_of_birth_still_to_come_is_cleared_from_an_empty_line(
    window: MainWindow, sagas: Path
):
    who = replace(LEANDRO, covenant_id=None, play_state="In Creation")
    path = saga(sagas, LED, (replace(who, year_of_birth=1300),))
    with SagaReader.open(path) as reader:
        form = AgeForm(character_id=who.id)
        request = form.request(reader, DESKTOP, load_definitive_edition())
    assert request is not None
    box = FormWindow(
        request, lambda: request, lambda made: made, window.palette_, window, window.ask
    )
    field = rows(box)["Age"]
    assert isinstance(field, QLineEdit)
    assert field.text() == "" and "born 1300" in words(box)
    QTest.keyClick(field, Qt.Key.Key_Delete)
    assert "born 1300" not in words(box)
    # With nothing left to clear, why a save was refused stays in view.
    box.error.show()
    QTest.keyClick(field, Qt.Key.Key_Delete)
    assert not box.error.isHidden()
    press(box, "Save")
    assert isinstance(box.outcome, Put)
    assert box.outcome.record == replace(who, year_of_birth=None)


@pytest.mark.shows("tab/saga/The Covenants | New Character under Unassigned Characters")
@pytest.mark.shows("tab/saga/The Troupe | New Character: Covenant choice")
def test_new_character_makes_one_and_opens_their_sheet(window: MainWindow, sagas: Path):
    path = saga(sagas, LED)
    window.open_saga(path)
    click_rail(codex(window.page()), "The Covenants")

    def drive(box: FormWindow) -> None:
        assert list(rows(box)) == [*("Name", "Type", "Template", "Covenant", "Age")]
        covenants = rows(box)["Covenant"]
        assert isinstance(covenants, QComboBox)
        offered = [covenants.itemText(at) for at in range(covenants.count())]
        assert offered == ["(no covenant)", "Durenmar"]
        typed(box, "Name", "Gunnar")
        pick(box, "Type", "Mythic Companion")
        pick(box, "Covenant", "in:cov-1")
        typed(box, "Age", "2")
        assert "born 1218" in words(box)
        typed(box, "Age", "25")
        assert "born 1195" in words(box) and "born 1218" not in words(box)
        press(box, "Create")
        assert not box.isVisible()

    held = characters(path)
    answered(window, drive)

    assert window.crumb_names() == ["Sagas", "Durenmar", "Gunnar"]
    [made] = [each for each in characters(path) if each not in held]
    assert made == Character(
        id=made.id,
        name="Gunnar",
        type="Mythic Companion",
        covenant_id="cov-1",
        year_of_birth=1195,
        play_state="In Creation",
    )
    with SagaReader.open(path) as reader:
        assert reader.change_counter == 2
        assert [each.words for each in reader.diary()] == ["Gunnar was made."]
    window.back()
    assert codex(window.page()).rail.currentItem().text() == "The Covenants"

    window.open_worksheet(made.id)
    assert "Mythic Companion" in words(window.page())

    def nephilim(box: QDialog) -> None:
        listed = listed_in(box)
        listed["Nephilim"].listWidget().setCurrentItem(listed["Nephilim"])
        press(box, "Choose")

    def of_a_realm(box: FormWindow) -> None:
        [asked] = rows(box)
        assert asked.startswith("Greater Immunity") and asked.endswith("with")
        pick(box, asked, "divine")
        press(box, "Choose")

    answers(window, nephilim, of_a_realm)
    press_on(chapter(window), "Choose status Virtue")
    [chosen] = [each for each in characters(path) if each.id == made.id]
    assert chosen.mythic_kind == "kind_nephilim"
    realms = {each.id: each.realm for each in chosen.virtues_and_flaws}
    assert realms["vf_greater_immunity"] == "divine"


@pytest.mark.shows("tab/saga/The Troupe | New Character: magus type")
def test_a_new_magus_is_given_the_gift_and_hermetic_magus(
    window: MainWindow, sagas: Path
):
    path = saga(sagas, LED, ())
    window.open_saga(path)

    def drive(box: FormWindow) -> None:
        pick(box, "Type", "companion")
        pick(box, "Type", "magus")
        typed(box, "Name", "Darius")
        press(box, "Create")

    answered(window, drive)
    [made] = characters(path)
    assert made.type == "magus"
    given = {each.id for each in made.virtues_and_flaws if each.grant}
    assert given == {"vf_the_gift", "vf_hermetic_magus"}


@pytest.mark.parametrize("starts", [True, False])
@pytest.mark.shows("tab/saga/The Troupe | New Character: Template choice")
@pytest.mark.shows("tab/saga/The Troupe | New Character: what a template asks")
@pytest.mark.shows("tab/saga/The Troupe | New Character: Start in play?")
def test_a_template_makes_a_character_ready_to_play(
    window: MainWindow, sagas: Path, starts: bool
) -> None:
    """The Flambeau of DE p. 39."""
    path = saga(sagas, LED, ())
    window.open_saga(path)

    def drive(box: FormWindow) -> None:
        typed(box, "Name", "Leandro")
        assert picks_in_a_list(window, box, "Template", "Flambeau") == "Choose Template"
        assert list(rows(box)) == [
            *("Name", "Type", "Template", "Area", "Language", "Covenant"),
            "Start in play?",
        ]
        said = box.says.text().split("<br>")
        assert said[:3] == [
            "Flambeau (age 25, House Flambeau)",
            "Virtues and Flaws: The Gift, Hermetic Magus, Greater Immunity (Fire), "
            "Major Magical Focus (Flames), Affinity with Creo, Affinity with Ignem, "
            "Life Boost, Puissant Ignem, Enemies, Necessary Condition, Wrathful (Major)",
            "Best Arts: Creo 12, Ignem 12, Rego 5, Perdo 4",
        ]
        press(box, "Create")
        assert box.isVisible() and box.says.text() == "Say which area."
        typed(box, "Area", "Rhine")
        typed(box, "Language", "Latin")
        press(box, "Create")
        # What the rules refuse is said here, with every answer kept.
        assert box.isVisible()
        assert "Native Language can't be spent on Latin." in words(box)
        typed(box, "Language", "German")
        plays = rows(box)["Start in play?"]
        assert isinstance(plays, QCheckBox) and plays.isChecked()
        if not starts:
            plays.click()
        press(box, "Create")

    answered(window, drive)
    [made] = characters(path)
    assert isinstance(window.page(), CharacterSheet if starts else WorksheetPage)
    assert made.play_state == ("In Play" if starts else "In Creation")
    assert {"Rhine", "German"} <= {row.detail for row in made.abilities}


@pytest.mark.parametrize("damaged", [False, True])
def test_someone_made_and_gone_leaves_the_saga_open_and_a_damaged_one_closes(
    window: MainWindow, sagas: Path, damaged: bool
) -> None:
    """A seat may delete them before their page is turned to."""
    path = saga(sagas, LED, ())
    window.open_saga(path)
    told: list[QDialog] = []
    window.ask = lambda box: told.append(box) or 0
    if damaged:
        with closing(sqlite3.connect(path)) as harm:
            harm.execute("DROP TABLE record")
    assert window.saga is not None
    window.changes.open_new("gone")
    assert window.character_id is None
    assert len(told) == damaged
    assert (window.saga is None) == damaged
    assert isinstance(window.page(), SagaPage) != damaged


@pytest.mark.shows(
    "page/saga | create_character (More action, now the New Character card)"
)
@pytest.mark.shows("tab/saga/The Troupe | New Character")
def test_new_character_says_what_is_wrong_and_makes_no_one_when_cancelled(
    window: MainWindow, sagas: Path
):
    path = saga(sagas, LED, ())
    window.open_saga(path)
    empty = "No characters yet. New Character makes the first one."
    assert empty in words(chapter(window))

    def drive(box: FormWindow) -> None:
        assert box.says.text() == NO_TEMPLATE
        press(box, "Create")
        assert box.isVisible() and box.says.text() == "Name: give them one."
        typed(box, "Name", "Gunnar")
        typed(box, "Age", "-1")
        press(box, "Create")
        wrong = "Age is a whole number, or nothing."
        assert box.isVisible() and box.says.text() == wrong
        press(box, "Cancel")

    answered(window, drive)

    assert characters(path) == []
    assert window.crumb_names() == ["Sagas", "Durenmar"]


@pytest.mark.shows("tab/saga/Compendium | Saga Content card (players)")
def test_a_players_page_lists_who_they_know_and_offers_new_character(
    window: MainWindow, sagas: Path
):
    ana = Viewer("ana", "player")
    known = replace(LEANDRO, known=True, covenant_id=None)
    home = Covenant(id="cov-known", name="Known", known=True)
    path = saga(sagas, LED, (*RECORDS, known, home))
    opened: list[str] = []
    asked: list[str] = []
    with SagaReader.open(path) as reader:
        page = SagaPage(
            saga_view(reader, ana, load_definitive_edition()),
            window.palette_,
            opened.append,
            lambda act: asked.append(act.label),
            lambda _name: None,
            lambda: opened.append("Saga Content"),
        )
    found = codex(page)
    for name, title in (
        ("The Troupe", "Characters (1)"),
        ("The Covenants", "Unassigned Characters (1)"),
    ):
        assert found.open_chapter(name)
        shown = found.pages.currentWidget()
        assert shown is not None and title in words(shown)
        for card in [*shown.findChildren(Card), *shown.findChildren(NewCard)]:
            QTest.mouseClick(card, Qt.MouseButton.LeftButton)
    assert found.open_chapter("Compendium")
    shown = found.pages.currentWidget()
    assert shown is not None and "Content in Play" in words(shown)
    [content] = shown.findChildren(ClickableCard)
    QTest.mouseClick(content, Qt.MouseButton.LeftButton)
    assert opened.pop() == "Saga Content"
    # Theirs on each chapter; the covenant's card does nothing.
    assert "Known" in words(page) and opened == ["ch-leandro"] * 2
    assert asked == ["New Character"] * 2
