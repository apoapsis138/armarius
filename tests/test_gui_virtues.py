"""The Virtues & Flaws chapter of the Character sheet, clicked through
offscreen: what is added, chosen differently and taken off, and what is gained
and lost during the saga.

Books cited:
- A Virtue or Flaw chosen wrongly, and a change of Social Status: Grogs, p. 61
- Ability Block: Definitive Edition, p. 119
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from html import unescape
from pathlib import Path

import pytest
from gui_kit import (
    WAIT,
    answers,
    app_fixture,  # noqa: F401
    buttons_of,
    click_rail,
    click_row,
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
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import (
    QFontMetricsF,
    QTextDocument,
    QTextDocumentFragment,
    QTextTable,
)
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QLabel,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QWidget,
)
from sources_kit import MARSH_BORN, practice

from armarius.commands import (
    AddSource,
    Applied,
    Desk,
    DropVirtueOrFlaw,
    EditSource,
    RecordsRead,
)
from armarius.gui.cards import ClickableCard
from armarius.gui.form_window import FormWindow
from armarius.gui.listed_field import ListedField
from armarius.gui.sections import LINE_WIDTH, SIDE_WIDTH, section
from armarius.gui.style import liveries
from armarius.gui.style.opening import opening_lines
from armarius.gui.style.ornaments import FleuronRule
from armarius.gui.widgets import Codex
from armarius.gui.widgets.reading import Reading
from armarius.gui.window import MainWindow
from armarius.records import (
    AbilityXp,
    Character,
    Chosen,
    Grant,
    SourceEntry,
    TakenEntry,
)
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

#: The end of a text, in Markdown: a table, then a line that isn't one.
RISKS = """

| Depth | Risk |
| --- | :-: |
| Knee | **Low** |
|| <High> |
| 2. Neck |
| 2*3 | 4*5 |

| Not a table |
Mind the eels."""
RISK_ROWS = [
    ["Depth", "Risk"],
    ["Knee", "Low"],
    ["", "<High>"],
    ["2. Neck", ""],
    ["2*3", "4*5"],
]

#: In Play, a Sufi by Social Status, which gave them a Story Flaw.
IDA = Character(
    id="ch-ida",
    name="Ida",
    type="companion",
    play_state="In Play",
    owner="ana",
    virtues_and_flaws=(
        TakenEntry(id="vf_tough", copy_id="a"),
        TakenEntry(
            id="vf_puissant_ability",
            copy_id="b",
            choices=(Chosen(blank="ability", value="ab_awareness"),),
        ),
        TakenEntry(
            id="vf_sufi",
            copy_id="c",
            choices=(Chosen(blank="type", value="social_status"),),
        ),
        TakenEntry(
            id="vf_primogeniture_lineage",
            copy_id="d",
            grant=Grant(
                by="vf_sufi",
                by_copy="c",
                choice="story_flaw",
                reason="given by Sufi",
                book="Ars Magica Fifth Edition: Definitive Edition",
                page=111,
            ),
        ),
    ),
)


def _chapter(window: MainWindow) -> QWidget:
    QApplication.processEvents()  # the page is drawn again once it is saved
    codex = window.page().findChild(Codex)
    assert codex is not None
    click_rail(codex, "Virtues & Flaws")
    shown = codex.pages.currentWidget()
    assert shown is not None
    return shown


def _open(window: MainWindow, sagas: Path) -> Path:
    path = saga(sagas, records=(IDA,))
    window.open_saga(path)
    window.open_character(IDA.id)
    return path


def _saved(path: Path) -> Character:
    with SagaReader.open(path) as reader:
        return reader.get(Character, IDA.id).record


def _choose(window: MainWindow, name: str) -> dict[str, QPushButton]:
    """Choose the card of that name: the buttons on show then, by their words,
    but the two Adds."""
    page = _chapter(window)
    cards = {c.accessibleName(): c for c in page.findChildren(ClickableCard)}
    cards[name].clicked()
    return {
        each.text().strip(): each
        for each in page.findChildren(QPushButton)
        if each.isVisibleTo(page) and each.text().strip() != "Add"
    }


def _add(window: MainWindow, name: str) -> QPushButton:
    adds = _chapter(window).findChildren(QPushButton)
    return next(each for each in adds if each.accessibleName() == name)


@pytest.mark.shows("tab/character/Virtues & Flaws | Virtues: Add, Edit and Remove")
@pytest.mark.shows("tab/character/Virtues & Flaws | Flaws: Add, Edit and Remove")
@pytest.mark.shows("tab/character/Virtues & Flaws | Add Virtue or Flaw picker")
@pytest.mark.shows(
    "tab/character/Virtues & Flaws | Tick another copy (a repeatable Virtue or Flaw)"
)
def test_a_side_of_the_sheet_is_added_to_changed_and_taken_from(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    path = _open(window, sagas)
    strip = "Gain or Lose in Play"
    page = _chapter(window)
    for hidden in page.findChildren(QPushButton):
        if hidden.text().strip() in ("Edit", "Delete"):
            assert not hidden.isVisibleTo(page)

    # One given free goes when its giver does, so only its giver is changed.
    shown = _choose(window, "Primogeniture Lineage")
    assert [*shown] == ["Edit", "Delete", strip]
    assert not shown["Edit"].isEnabled() and not shown["Delete"].isEnabled()
    assert "Given by Sufi (DE p. 111)" in " ".join(words(window.page()))
    shown = _choose(window, "Tough")
    assert not shown["Edit"].isEnabled() and shown["Delete"].isEnabled()

    def twice(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        listed_in(box)["Puissant Ability"].setCheckState(Qt.CheckState.Checked)
        listed = box.findChild(QListWidget)
        assert listed is not None
        listed.setCurrentItem(listed_in(box)["Puissant Ability"])
        press_on(box, "Tick another copy")
        press(box, "Add 2")

    def ability(value: str, agree: str):
        def drive(box: QDialog) -> None:
            assert isinstance(box, FormWindow)
            pick(box, "Ability", value)
            press(box, agree)

        return drive

    asked = answers(
        window,
        lambda box: press(box, "Delete"),
        ability("ab_swim", "OK"),
        twice,
        ability("ab_brawl", "Tick it"),
        ability("ab_awareness", "Tick it"),
    )
    shown["Delete"].click()
    _choose(window, "Puissant Awareness")["Edit"].click()
    _add(window, "Add Virtues").click()
    assert asked == [
        "Delete Tough?",
        "Change Puissant Awareness",
        "Add Virtues",
        "Puissant Ability",
        "Puissant Ability",
    ]
    assert [
        (held.id, held.choices[0].value if held.choices else "", bool(held.grant))
        for held in _saved(path).virtues_and_flaws
    ] == [
        ("vf_puissant_ability", "ab_swim", False),
        ("vf_sufi", "social_status", False),
        ("vf_primogeniture_lineage", "", True),
        ("vf_puissant_ability", "ab_brawl", True),
        ("vf_puissant_ability", "ab_awareness", True),
    ]
    _choose(window, "Puissant Brawl")
    assert "How it was gained" in " ".join(words(window.page()))

    # In Play it is for their storyguide alone.
    monkeypatch.setattr(window, "viewer", Viewer("ana", "player"))
    window.redraw()
    assert not _chapter(window).findChildren(QPushButton)


def _tops(page: QWidget) -> dict[str, list[tuple[int, int]]]:
    """How far down the page each side's rule and first card are, and how wide
    each is."""
    cards = {c.accessibleName(): c for c in page.findChildren(ClickableCard)}
    shown: dict[str, list[QWidget]] = {
        "rules": [*page.findChildren(FleuronRule)[:2]],
        "cards": [cards["Book Learner"], cards["Blatant Gift"]],
    }
    return {
        what: [(each.mapTo(page, QPoint()).y(), each.width()) for each in side]
        for what, side in shown.items()
    }


@pytest.mark.parametrize("wide", [0, 1280])
def test_the_two_sides_stay_level_whichever_card_is_chosen(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch, wide: int
):
    """At the narrowest the window goes, and at 1280, with ten points a side."""
    minor = ("book_learner", "good_teacher", "keen_vision", "strong_willed", "large")
    minor += ("unaffected_by_the_gift", "hermetic_prestige", "keen_sense_of_smell")
    held = (*minor, "tough", "second_sight")
    held += ("blatant_gift", "major_driven", "enemies", "poor_eyesight")
    ida = replace(
        IDA,
        virtues_and_flaws=tuple(
            TakenEntry(id=f"vf_{each}", copy_id=each) for each in held
        ),
    )
    window.open_saga(saga(sagas, records=(ida,)))
    window.open_character(IDA.id)
    window.show()
    _chapter(window)
    window.resize(wide or window.minimumSizeHint().width(), 720)
    QApplication.processEvents()

    def level() -> dict[str, list[tuple[int, int]]]:
        QApplication.processEvents()
        tops = _tops(_chapter(window))
        assert all(virtues == flaws for virtues, flaws in tops.values()), tops
        return tops

    before = level()
    for side, name in (("Virtues", "Book Learner"), ("Flaws", "Blatant Gift")):
        shown = _choose(window, name)
        assert level() == before
        page = _chapter(window)
        (title,) = (
            each
            for each in page.findChildren(QLabel)
            if each.property("chapterHeading") == each.text()
            and each.text().startswith(side)
        )
        rule = before["rules"][0][0]
        for button in (_add(window, f"Add {side}"), shown["Edit"], shown["Delete"]):
            top = button.mapTo(page, QPoint()).y()
            assert title.mapTo(page, title.rect().bottomLeft()).y() < top
            assert top + button.height() <= rule

    monkeypatch.setattr(window, "viewer", Viewer("ana", "player"))
    window.redraw()
    assert not _chapter(window).findChildren(QPushButton)
    level()


def test_buttons_under_a_title_have_the_whole_line(app: QApplication):
    """Wider together than there is room for beside a title."""
    buttons = [QPushButton("A button of many more words") for _ in range(3)]
    assert SIDE_WIDTH < sum(b.sizeHint().width() for b in buttons) < LINE_WIDTH
    box = section(
        "Virtues",
        liveries.THEMES[0].palette_for(False),
        buttons=buttons,
        title_alone=True,
    )
    box.resize(LINE_WIDTH, 200)
    box.show()
    assert len({each.mapTo(box, QPoint()).y() for each in buttons}) == 1


def test_what_an_entry_gives_is_picked_from_a_list_of_its_own(
    window: MainWindow, sagas: Path
):
    """A Sufi has a Minor Story Flaw of the player's finding (DE p. 111)."""
    path = _open(window, sagas)
    asks = "Minor Story Flaw"

    def story(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        field = rows(box)[asks]
        assert isinstance(field, QPushButton)
        box.ask = lambda chooser: press_on(chooser, "Cancel")
        field.click()
        assert field.text() == "Primogeniture Lineage"
        assert picks_in_a_list(window, box, asks, "Visions") == f"Choose the {asks}"
        press(box, "OK")

    answers(window, story)
    _choose(window, "Sufi")["Edit"].click()
    sufi, given = _saved(path).virtues_and_flaws[2:]
    assert (sufi.copy_id, given.id) == ("c", "vf_visions")
    assert given.grant is not None and given.grant.by_copy == "c"


def _plain(label: QLabel) -> str:
    """What a label of rich text reads as."""
    return " ".join(QTextDocumentFragment.fromHtml(label.text()).toPlainText().split())


def _only_table(html: str) -> list[list[str]]:
    """What each row of the one table drawn in `html` says, each ruled across."""
    drawn = QTextDocument()
    drawn.setHtml(html)
    (table,) = drawn.rootFrame().childFrames()
    assert isinstance(table, QTextTable)
    rows, columns = range(table.rows()), range(table.columns())
    cells = [[table.cellAt(row, column) for column in columns] for row in rows]
    assert all(
        cell.format().toTableCellFormat().bottomBorder()
        for row in cells
        for cell in row
    )
    return [[c.firstCursorPosition().block().text() for c in row] for row in cells]


def _read_in_full(
    within: QWidget, reading: Reading, button: str = "Read in full"
) -> str:
    """Press `button` (More in the Inspector, Read in full in a picker): all
    that the window it opens says."""
    press_on(within, button)
    opened = reading.window
    assert opened is not None and opened.isVisible()
    said = " ".join(words(opened))
    opened.close()
    return said


@pytest.mark.shows("dialog/read-in-full")
@pytest.mark.shows("page/character | read_in_full (More action)")
@pytest.mark.shows("tab/character/Virtues & Flaws | Virtue or Flaw: Read in full")
@pytest.mark.shows(
    "tab/character/Virtues & Flaws | Virtue or Flaw card: problem mark and advice"
)
@pytest.mark.shows("tab/character/Virtues & Flaws | Inspector: Virtue and Flaw text")
@pytest.mark.shows(
    "tab/character/Virtues & Flaws | Inspector: Read in full for a Virtue or Flaw"
)
def test_a_card_opens_its_text_and_says_what_is_wrong(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    """Magic Items is only for a Redcap (DE p. 92), and a Bard should be
    Educated in it (DE p. 71)."""
    held = ("vf_magic_items", "vf_bard", "vf_berserk", MARSH_BORN["id"])
    alys = replace(IDA, virtues_and_flaws=tuple(TakenEntry(id=each) for each in held))
    path = saga(sagas, records=(alys,))
    fen = "You grew up **on the fen**, <far> from any road." + " Peat." * 130 + RISKS
    practice(path, sagas, {**MARSH_BORN, "text": fen, "summary": "*Fen* folk."})
    window.open_saga(path)
    window.open_character(IDA.id)

    # The player of a character reads what their storyguide does.
    for viewer in (DESKTOP, Viewer("ana", "player")):
        monkeypatch.setattr(window, "viewer", viewer)
        window.redraw()
        cards = {
            card.accessibleName(): words(card)
            for card in _chapter(window).findChildren(ClickableCard)
        }
        name, tier, opening, mark, category = cards["Magic Items"]
        assert (name, tier, category) == ("Magic Items", "Minor", "General")
        assert "You begin with 25 more starting" in opening.replace("\n", " ")
        assert opening.endswith("…") and opening.count("\n") == 1
        assert mark == "✘ Magic Items is only for a Redcap."
        assert "☞ They should take the Educated (Bardic) Virtue." in cards["Bard"]
        assert cards["Marsh-Born"][2:] == ["Fen folk.", "General"]

        codex = window.page().findChild(Codex)
        assert codex is not None
        inspector = codex.inspector
        _choose(window, "Magic Items")
        said = _plain(inspector.body)
        assert "Tier: Minor ✘ Magic Items is only for a Redcap. You begin" in said
        assert (
            "greater than Level 30. Source: Ars Magica Definitive Edition, p. 92"
            in said
        )
        assert "More" not in buttons_of(inspector)
        _choose(window, "Marsh-Born")
        assert "Fen folk." in _plain(inspector.body)
        assert "A long entry:" not in _plain(inspector.body)
        whole = _read_in_full(inspector, inspector.reading, "More")
        assert "<far>" in unescape(whole) and "Practice Pack" in whole
        # A line that only looks like a table stays as it is written.
        assert _only_table(whole) == RISK_ROWS and "| Not a table |" in whole

    metrics = QFontMetricsF(window.font())
    (line,) = opening_lines("x" * 200, metrics, 120)
    assert line.endswith("…") and metrics.horizontalAdvance(line) <= 120

    monkeypatch.setattr(window, "viewer", DESKTOP)
    window.redraw()

    def reads(box: QDialog) -> None:
        listed, field = box.findChild(QListWidget), box.findChild(ListedField)
        assert listed is not None and field is not None
        listed.setCurrentItem(listed_in(box)["Tough"])
        assert "bonus on your Soak" in field.facts.text()
        assert not field.read.isVisible()
        listed.setCurrentItem(listed_in(box)["Magical Blood"])
        assert "A long entry:" in field.facts.text()
        assert len(_read_in_full(box, field.reading)) > 750
        assert box.isVisible() and listed.currentItem().text().startswith("Magical")
        press_on(box, "Cancel")

    answers(window, reads)
    _add(window, "Add Virtues").click()


def test_a_group_of_abilities_is_named_and_ticked_beside_its_other_questions(
    window: MainWindow, sagas: Path
):
    path = _open(window, sagas)
    flaw = "Ability Block"

    def tick(chooser: QDialog, name: str) -> None:
        listed_in(chooser)[name].setCheckState(Qt.CheckState.Checked)

    def craft(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Which one", "Weaving")
        press(box, "Tick it")

    def adds(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        tick(box, flaw)
        press(box, "Add 1")

    def takes(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Abilities", "martial")
        assert [*rows(box)] == ["Abilities"]
        shown = " ".join(words(box))
        assert "It covers Bows, Great Weapon, Single Weapon and Thrown Weapon." in shown
        pick(box, "Abilities", "named")
        assert "It covers" not in " ".join(words(box))
        typed(box, "Name of the group", "Street skills")
        press(box, "Tick it")
        assert "Choose the abilities in it." in box.says.text()
        _ticks_in_a_list(box, lambda it: (tick(it, "Guile"), tick(it, "Carouse")))
        assert _button(box).text() == "Carouse, Guile"
        press(box, "Tick it")

    def changes(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        assert _button(box).text() == "Carouse, Guile"

        def drive(chooser: FormWindow) -> None:
            chooser.ask = craft_box
            listed, field = (chooser.findChild(t) for t in (QListWidget, ListedField))
            assert listed is not None and field is not None
            listed.setCurrentItem(listed_in(chooser)["Guile"])
            assert "Telling convincing lies" in field.facts.text()
            listed_in(chooser)["Guile"].setCheckState(Qt.CheckState.Unchecked)
            tick(chooser, "Craft: (type)")

        def craft_box(it: QDialog) -> None:
            it.show()
            craft(it)

        _ticks_in_a_list(box, drive)
        press(box, "OK")

    answers(window, adds, takes, changes)
    _add(window, "Add Flaws").click()
    _choose(window, "Ability Block (Street skills)")["Edit"].click()
    held = next(e for e in _saved(path).virtues_and_flaws if e.id == "vf_ability_block")
    assert {(c.value, c.detail) for c in held.choices} == {
        ("named", ""),
        ("Street skills", ""),
        ("ab_carouse", ""),
        ("ab_craft", "Weaving"),
    }


def _button(box: FormWindow) -> QPushButton:
    field = rows(box)["Abilities in it"]
    assert isinstance(field, QPushButton)
    return field


def _ticks_in_a_list(box: FormWindow, drive: Callable[[FormWindow], object]) -> None:
    """Have `drive` tick what it will in the list the group's field opens."""

    def choose(chooser: QDialog) -> None:
        assert isinstance(chooser, FormWindow)
        assert chooser.windowTitle() == "Choose the Abilities"
        chooser.show()
        drive(chooser)
        press(chooser, "Choose")

    box.ask = choose
    _button(box).click()


def _goes_meanwhile(window: MainWindow, path: Path, copy_id: str, box: QDialog):
    """The one they exchange is dropped before they save."""
    assert isinstance(box, FormWindow)
    pick(box, "What changes", "exchange")
    pick(box, "Chosen wrongly", copy_id)
    picks_in_a_list(window, box, "Exchanged for", "Tough")
    assert window.saga is not None
    with SagaReader.open(path) as reader:
        version = reader.get(Character, IDA.id).version
    dropped = DropVirtueOrFlaw(
        actor=Desk(),
        read=RecordsRead({IDA.id: version}),
        character_id=IDA.id,
        copy_id=copy_id,
    )
    assert isinstance(window.saga.writer.submit(dropped).result(WAIT), Applied)
    press(box, "Save")
    assert box.isVisible() and "Exchanged for" not in rows(box)
    # What was asked of the one that went isn't answered for another.
    pick(box, "Chosen wrongly", "b")
    assert "Choose the Virtue it is exchanged for." in box.says.text()


@pytest.mark.shows("dialog/vf-change")
@pytest.mark.shows("tab/character/Virtues & Flaws | change_virtues_flaws (More action)")
def test_what_changes_during_the_saga_is_gained_lost_and_exchanged(
    window: MainWindow, sagas: Path
):
    path = _open(window, sagas)

    def gain(box: QDialog) -> None:
        pick(box, "What changes", "gain_virtue")
        picks_in_a_list(window, box, "Virtue gained", "Knight")
        assert "choose A change of Social Status" in box.says.text()
        pick(box, "What changes", "gain_flaw")
        press(box, "Save")
        assert box.isVisible() and "Choose the Flaw gained." in box.says.text()
        assert picks_in_a_list(window, box, "Flaw gained", "Visions") == (
            "Choose the Flaw"
        )

    def lose(box: QDialog) -> None:
        pick(box, "What changes", "lose_flaw")
        # The one Sufi gave them isn't theirs to lose.
        field = rows(box)["Flaw lost"]
        assert isinstance(field, QComboBox)
        said = [field.itemText(at) for at in range(field.count())]
        assert said == ["(choose one of their Flaws)", "Visions (Minor Flaw)"]
        field.setCurrentIndex(1)

    def status(box: QDialog) -> None:
        pick(box, "What changes", "social_status")
        pick(box, "Old Social Status", "c")
        picks_in_a_list(window, box, "New Social Status", "Knight")
        assert "Knight (Minor Virtue) replaces Sufi." in box.says.text()

    def exchange(box: QDialog) -> None:
        pick(box, "What changes", "exchange")
        # There is room for the same one again once the wrong one has gone.
        pick(box, "Chosen wrongly", "b")
        picks_in_a_list(window, box, "Exchanged for", "Puissant Ability")
        pick(box, "Ability", "ab_awareness")
        assert "Awareness touches the character's" in unescape(box.says.text())
        pick(box, "Chosen wrongly", "a")
        picks_in_a_list(window, box, "Exchanged for", "Giant Blood")
        assert "only for another Minor one (Grogs p. 61)" in box.says.text()
        new = rows(box)["New to the saga (bigger changes)"]
        assert isinstance(new, QCheckBox)
        new.click()
        assert "change the character's Characteristics" in unescape(box.says.text())
        picks_in_a_list(window, box, "Exchanged for", "Large")

    def change(drive: Callable[[QDialog], None]) -> tuple[TakenEntry, ...]:
        def then_save(box: QDialog) -> None:
            drive(box)
            press(box, "Save")

        assert answers(window, then_save) == []
        press_on(_chapter(window), "Gain or Lose in Play")
        return _saved(path).virtues_and_flaws

    gained = change(gain)
    assert gained[:-1] == IDA.virtues_and_flaws and gained[-1].id == "vf_visions"
    assert gained[-1].grant is not None and gained[-1].grant.gained
    assert change(lose) == IDA.virtues_and_flaws
    # What Sufi gave goes with it.
    assert [held.id for held in change(status)] == [
        "vf_tough",
        "vf_puissant_ability",
        "vf_knight",
    ]
    # Chosen wrongly, it was never theirs: the new one counts as it did.
    large = change(exchange)[0]
    assert (large.id, large.grant) == ("vf_large", None) and large.copy_id != "a"

    answers(window, partial(_goes_meanwhile, window, path, large.copy_id))
    press_on(_chapter(window), "Gain or Lose in Play")


def test_a_change_during_the_saga_says_how_it_came_about_and_what_happened(
    window: MainWindow, sagas: Path
):
    path = _open(window, sagas)

    def told() -> list[tuple[str, str]]:
        with SagaReader.open(path) as saga:
            return [(line.words, line.longer_text) for line in saga.diary()]

    def say(button: str, box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        picks_in_a_list(window, box, "Flaw gained", "Visions")
        ways = rows(box)["How it came about"]
        assert isinstance(ways, QComboBox) and ways.currentText() == "Not said"
        pick(box, "How it came about", "warping")
        assert "anyone not aligned to a realm" in box.says.text()
        happened = rows(box)["What happened"]
        assert isinstance(happened, QPlainTextEdit)
        QTest.keyClicks(happened, "The regio closed.")
        press(box, button)

    before = told()
    for button in ("Cancel", "Save"):
        assert told() == before and _saved(path) == IDA
        answers(window, partial(say, button))
        press_on(_chapter(window), "Gain or Lose in Play")
    words, happened = told()[0]
    assert words.endswith("It came about by Warping.")
    assert happened == "The regio closed."


def _covenant_rules_entries() -> tuple[SourceEntry, ...]:
    def _entry(entry_id: str, data: dict[str, object]) -> SourceEntry:
        raw = json.dumps(
            {"id": entry_id, "book": "Covenant Rules", "verified": False, **data}
        )
        return SourceEntry(id=entry_id, entry=raw, delivered=raw)

    return (
        _entry(
            "cr:vf_lore",
            {
                "kind": "virtue",
                "name": "Covenant Lore-Master",
                "size": "minor",
                "category": "general",
                "page": 4,
                "modifiers": [
                    {"total": "ability", "target": "ab_awareness", "amount": 2}
                ],
            },
        ),
        _entry(
            "cr:vf_voice",
            {
                "kind": "virtue",
                "name": "Voice of the Council",
                "size": "minor",
                "category": "general",
            },
        ),
        _entry(
            "cr:vf_charter_oath",
            {
                "kind": "virtue",
                "name": "Charter Oath",
                "size": "minor",
                "category": "general",
                "page": 4,
            },
        ),
        _entry(
            "cr:ab_law",
            {
                "kind": "ability",
                "name": "Covenant Law",
                "type": "academic",
                "needs_experience": True,
                "page": 7,
            },
        ),
        _entry(
            "cr:spell_lantern",
            {
                "kind": "spell",
                "name": "Lantern of the Covenant",
                "technique": "creo",
                "form": "ignem",
                "level": 10,
                "range": "Touch",
                "duration": "Sun",
                "target": "Individual",
                "ritual": False,
            },
        ),
        _entry(
            "cr:house_charter",
            {
                "kind": "house",
                "name": "Charter",
                "page": 4,
                "grants": {"entries": [{"id": "vf_tough"}]},
                "warping": {"points": 1, "condition": "Always."},
            },
        ),
    )


def _combo_items(root: QWidget) -> list[str]:
    return [
        box.itemText(i)
        for box in root.findChildren(QComboBox)
        for i in range(box.count())
    ]


def _assert_abbreviations_in_theme(
    window: MainWindow, magus_id: str, dark: bool
) -> None:
    window.choose_theme("Scriptorum", dark)
    window.open_character(magus_id)
    codex = window.page().findChild(Codex)
    assert codex is not None
    inspector = codex.inspector

    codex.open_chapter("Virtues & Flaws")
    _choose(window, "Covenant Lore-Master")
    assert "Source: Covenant Rules, p. 4" in _plain(inspector.body)
    _choose(window, "Tough")
    assert "Source: Ars Magica Definitive Edition, p. 113" in _plain(inspector.body)

    def inspect_picker(box: QDialog) -> None:
        field = box.findChild(ListedField)
        assert field is not None
        items = _combo_items(field)
        assert "CR" in items and "DE" in items and "Covenant Rules" not in items
        for title, expected in (
            ("Charter Oath", "Source: CR p. 4"),
            ("Voice of the Council", "Source: CR"),
        ):
            for row in range(field.list.count()):
                item = field.list.item(row)
                if item and item.text().startswith(title):
                    field.list.setCurrentRow(row)
                    break
            QApplication.processEvents()
            said = _plain(field.facts)
            assert said.endswith(expected) and "Covenant Rules" not in said
        box.reject()

    answers(window, inspect_picker)
    _add(window, "Add Virtues").click()

    codex.open_chapter("Abilities")
    click_row(codex.pages.currentWidget(), "Awareness")
    QApplication.processEvents()
    awareness_body = _plain(inspector.body)
    assert "(CR p. 4)" in awareness_body
    assert "Source: Ars Magica Definitive Edition, p. 161" in awareness_body
    click_row(codex.pages.currentWidget(), "Covenant Law")
    QApplication.processEvents()
    assert "Source: Covenant Rules, p. 7" in _plain(inspector.body)

    codex.open_chapter("Hermetic Magic")
    magic_items = _combo_items(codex.pages.currentWidget())
    assert "CR" in magic_items and "DE" in magic_items
    assert "Covenant Rules" not in magic_items
    click_row(codex.pages.currentWidget(), "Lantern of the Covenant")
    QApplication.processEvents()
    assert _plain(inspector.body).endswith("Source: Covenant Rules")

    window.open_worksheet(magus_id)
    ws_codex = window.page().findChild(Codex)
    assert ws_codex is not None
    ws_codex.open_chapter("Concept")
    assert "CR p. 4" in " ".join(words(ws_codex.pages.currentWidget()))


def test_saga_source_abbreviations_show_in_inspector_breakdowns_facets_and_checks(
    window: MainWindow, sagas: Path
) -> None:
    """Saga source abbreviations appear in Breakdowns, Book facets, pickers and
    Creation Checks across light and dark themes and follow EditSource live,
    while the Inspector shows full book and source titles with page numbers."""
    magus = Character(
        id="ch-aldus",
        name="Aldus",
        known=True,
        type="magus",
        play_state="In Creation",
        house="cr:house_charter",
        abilities=(
            AbilityXp(id="ab_awareness", xp=15),
            AbilityXp(id="cr:ab_law", xp=5),
        ),
        virtues_and_flaws=(
            TakenEntry(id="cr:vf_lore", copy_id="c-lore"),
            TakenEntry(id="vf_tough", copy_id="c-tough"),
        ),
        spells=(
            TakenEntry(id="spell_pilum_of_fire"),
            TakenEntry(id="cr:spell_lantern"),
        ),
    )
    path = saga(sagas, records=(magus,))
    window.resize(1366, 768)
    window.open_saga(path)
    assert window.saga is not None
    added = window.saga.writer.submit(
        AddSource(
            actor=Desk(),
            prefix="cr",
            abbreviation="CR",
            title="Covenant Rules",
            entries=_covenant_rules_entries(),
        )
    ).result(5)
    assert isinstance(added, Applied)
    QApplication.processEvents()

    for dark in (False, True):
        _assert_abbreviations_in_theme(window, magus.id, dark)

    with SagaReader.open(path) as reader:
        source_id = reader.saga_sources()[0].id
    edited = window.saga.writer.submit(
        EditSource(
            actor=Desk(),
            source_id=source_id,
            instead_of=("CR", "Covenant Rules"),
            abbreviation="COV",
            title="Covenant Rules",
        )
    ).result(5)
    assert isinstance(edited, Applied)
    QApplication.processEvents()
    window.open_character(magus.id)
    codex = window.page().findChild(Codex)
    assert codex is not None
    codex.open_chapter("Abilities")
    click_row(codex.pages.currentWidget(), "Awareness")
    QApplication.processEvents()
    assert "(COV p. 4)" in _plain(codex.inspector.body)
    codex.open_chapter("Hermetic Magic")
    assert "COV" in _combo_items(codex.pages.currentWidget())
    window.open_worksheet(magus.id)
    ws_codex = window.page().findChild(Codex)
    assert ws_codex is not None
    ws_codex.open_chapter("Concept")
    assert "COV p. 4" in " ".join(words(ws_codex.pages.currentWidget()))
