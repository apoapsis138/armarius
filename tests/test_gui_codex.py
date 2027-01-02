"""A sheet in its Codex, offscreen: the rail turns the chapters, the Inspector
shows what is chosen, and both keep their place when the page is drawn again."""

from __future__ import annotations

import gc
import weakref
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO, MAY_CAST
from gui_kit import (
    FLAMMA,
    RECORDS,
    WAIT,
    app_fixture,  # noqa: F401
    click_rail,
    click_row,
    press_on,
    saga,
    sagas_fixture,  # noqa: F401
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import QPoint, QRect, Qt, QVariantAnimation
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QLabel,
    QLineEdit,
    QProxyStyle,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStyle,
    QStyleOption,
    QTableView,
    QTreeView,
    QWidget,
)

from armarius import settings
from armarius.catalog import Catalog, Citation, Spell, load_definitive_edition
from armarius.commands import (
    Applied,
    Desk,
    Put,
    RecordsRead,
    Seat,
)
from armarius.gui.cards import ClickableCard
from armarius.gui.characteristic_cards import CharacterHeader
from armarius.gui.markup_html import to_html
from armarius.gui.themes import liveries
from armarius.gui.widgets import Codex, offer_rows, scroll_area_of
from armarius.gui.widgets.ledgers import rows_model, rows_view
from armarius.gui.window import MainWindow
from armarius.markup import markdown_text, plain
from armarius.port import (
    Fact,
    Summary,
)
from armarius.records import (
    AbilityXp,
    Character,
    TakenEntry,
)


def _assert_codex_retries_and_cleans_rows(
    codex: Codex, attempts: dict[str, int], built: list[str]
) -> None:
    click_rail(codex, "Spells")
    assert attempts["Spells"] == 1 and built == ["Abilities"]
    click_rail(codex, "Spells")
    assert attempts["Spells"] == 2 and built == ["Abilities", "Spells"]

    _right_click_rail(codex, "Flaws")
    assert attempts["Flaws"] == 1
    click_rail(codex, "Flaws")
    assert attempts["Flaws"] == 2 and "Flaws" in built
    _press_and_drag_off(codex, "Notes")
    assert attempts["Notes"] == 1
    click_rail(codex, "Notes")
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
    assert any(b.text() == "More" for b in codex.inspector.findChildren(QPushButton))
    holder = offer_rows(QLabel("rows"), "spells", lambda _id: None)
    offer_rows(holder, "spells", lambda _id, w=holder: w)
    ref = weakref.ref(holder)
    del holder
    gc.collect()
    assert ref() is None


class _Insetting(QProxyStyle):
    """A style that keeps the words of a cell clear of its sides, as the one
    Windows 11 draws with does."""

    INSET = 6

    def subElementRect(
        self,
        element: QStyle.SubElement,
        option: QStyleOption,
        widget: QWidget | None = None,
    ) -> QRect:
        rect = super().subElementRect(element, option, widget)
        if element == QStyle.SubElement.SE_ItemViewItemText:
            return rect.adjusted(self.INSET, 0, -self.INSET, 0)
        return rect


def test_a_column_has_room_for_its_words_in_a_style_that_insets_them(app: QApplication):
    model = rows_model(("Name", "Tier"), [("a", ("Wealthy", "Major"))], numeric=())
    view = rows_view(model, liveries.THEMES[0].palette_for(False), None, stretch=0)
    before = view.columnWidth(1)
    style = _Insetting()
    view.setStyle(style)
    view.resizeColumnsToContents()
    assert view.columnWidth(1) >= before + 2 * _Insetting.INSET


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

    handle = codex.handle(2)
    start = handle.rect().center()
    QTest.mousePress(handle, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(handle, start + QPoint(1200, 0))
    QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, pos=start + QPoint(1200, 0))
    assert codex.sizes()[2] >= codex.inspector.minimumWidth()

    _assert_codex_retries_and_cleans_rows(codex, attempts, built)
    codex.close()


def _assert_creation_scroll_resets(
    window: MainWindow, creating: Character, monkeypatch: pytest.MonkeyPatch
) -> None:
    window.resize(1280, 420)
    window.open_worksheet(creating.id)
    creating_codex = window.page().findChild(Codex)
    assert creating_codex is not None and creating_codex.open_chapter("Later Life")
    creating_area = scroll_area_of(window.page())
    assert creating_area is not None
    bar = creating_area.verticalScrollBar()
    bar.setRange(0, 200)
    bar.setValue(120)
    with monkeypatch.context() as patch:
        patch.setattr(
            "armarius.port.pages.character_worksheet", lambda *_a, **_kw: None
        )
        window.redraw(keep_place=True)
        QApplication.processEvents()
    after_codex = window.page().findChild(Codex)
    assert after_codex is not None and after_codex.chapters()[0] == "Description"
    after_area = after_codex.pages.currentWidget()
    assert isinstance(after_area, QScrollArea)
    assert after_area.verticalScrollBar().maximum() > 0
    assert after_area.verticalScrollBar().value() == 0
    window.resize(1280, 860)


def test_sheet_rail_clicks_compact_window_and_fewer_chapters(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    """Clicking rail chapters turns the sheet, resizing a short window draws
    compact rail rows, finishing Creation resets scroll on the first chapter, and a
    single-chapter page renders without other tabs."""
    from armarius.gui.character_sheet import CHAPTERS, TRADITION
    from armarius.port import SECTIONS

    # Neither is the character's own, so neither is in the table.
    shown = {key for c in CHAPTERS.values() for key in c.sections}
    assert shown - set(SECTIONS) == {
        "known_by_name",
        "teaching_requests",
    } and shown > set(SECTIONS)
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
    # Whoever runs them has their Secrets, and so no list of those revealed.
    assert codex.chapters() == [
        name for name in CHAPTERS if name not in ("Known", TRADITION)
    ]
    assert "Spring 1220" in words(codex.side)

    click_rail(codex, "Hermetic Magic")
    assert "Pilum of Fire" in words(codex.pages.currentWidget())
    codex.rail.setFocus()
    QTest.keyClick(codex.rail, Qt.Key.Key_Up)
    assert codex.rail.currentItem().text() == "Virtues & Flaws"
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
    fewer = window.page().findChild(Codex)
    assert fewer is not None and fewer.chapters() == ["Abilities", "Diary"]


def _assert_read_in_full_survives_redraw_and_cleans_up(
    window: MainWindow, codex: Codex
) -> None:
    from shiboken6 import isValid

    read_button = next(
        b for b in codex.inspector.findChildren(QPushButton) if b.text() == "More"
    )
    QTest.mouseClick(read_button, Qt.MouseButton.LeftButton)
    reading = codex.inspector.reading.window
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

    # What the redrawn page opens takes its place, and none is left when closed.
    redrawn = window.page().findChild(Codex)
    assert redrawn is not None
    assert redrawn is not codex  # and what was chosen still is
    assert redrawn.inspector.title.text() == "Artes Liberales"
    again_button = next(
        b for b in redrawn.inspector.findChildren(QPushButton) if b.text() == "More"
    )
    for _ in range(3):
        QTest.mouseClick(again_button, Qt.MouseButton.LeftButton)
        QApplication.processEvents()
        opened_dialog = redrawn.inspector.reading.window
        assert opened_dialog is not None and not isValid(reading)
        assert window.findChildren(QDialog) == [opened_dialog]
        opened_dialog.close()
        QApplication.processEvents()
    assert not window.findChildren(QDialog)


@pytest.mark.shows("tab/character/Abilities | Ability: Read in full")
@pytest.mark.shows(
    "tab/character/Abilities | Inspector: Read in full for a long Ability"
)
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

    click_rail(codex, "Abilities")
    click_row(codex.pages.currentWidget(), "Artes Liberales")
    assert codex.inspector.title.text() == "Artes Liberales"
    assert "A long entry:" not in codex.inspector.body.text()
    _assert_read_in_full_survives_redraw_and_cleans_up(window, codex)
    codex = window.page().findChild(Codex)
    assert codex is not None

    click_rail(codex, "Hermetic Magic")
    click_row(codex.pages.currentWidget(), "Pilum of Fire")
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
        assert reopened.rail.currentItem().text() == "Hermetic Magic"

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

    _assert_a_page_turned_to_twice_ends_in_its_place()
    click_rail(reopened, "Abilities")
    click_row(reopened.pages.currentWidget(), "Artes Liberales")
    press_on(reopened.inspector, "More")
    assert [each.isVisible() for each in window.findChildren(QDialog)] == [True]
    # An entry left open to read goes with its saga.
    window.open_saga(saga(sagas, replace(INFO, name="Semita"), RECORDS))
    QApplication.processEvents()
    assert not window.findChildren(QDialog)


def _assert_a_page_turned_to_twice_ends_in_its_place() -> None:
    from armarius.gui import motion

    stack = QWidget()
    page = QWidget(stack)
    home = page.pos()
    motion.slide_in(page)
    assert page.pos() != home
    motion.slide_in(page)
    slide = page.findChild(QVariantAnimation, "slide")
    assert slide is not None
    slide.setCurrentTime(slide.duration())
    assert page.pos() == home


def test_a_box_over_a_sheet_takes_its_own_clicks_from_a_score_being_typed(
    window: MainWindow, sagas: Path
):
    window.open_saga(saga(sagas, records=(replace(FLAMMA, play_state="In Creation"),)))
    window.open_character(FLAMMA.id)
    header = window.page().findChild(CharacterHeader)
    assert header is not None and header.cards is not None
    card = header.cards.cards["stamina"]
    QTest.mouseDClick(card, Qt.MouseButton.LeftButton)
    field = card.editing
    assert field is not None
    QTest.keyClicks(field, "2")

    box, pressed = QDialog(window), list[bool]()
    button = QPushButton("OK", box)
    button.clicked.connect(lambda: pressed.append(True))
    box.setModal(True)
    box.show()
    assert QApplication.activeModalWidget() is box
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    assert pressed and card.editing is field
    box.close()
    # With the box gone, a click away saves as ever.
    QTest.mouseClick(header, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    assert window.saga is not None
    assert window.saga.reader.get(Character, FLAMMA.id).record.stamina == 2


def _renamed(window: MainWindow, name: str, read: int) -> Codex:
    """The Codex drawn once another change has renamed Flamma."""
    assert window.saga is not None
    change = Put(
        actor=Desk(),
        read=RecordsRead({FLAMMA.id: read}),
        record=replace(FLAMMA, name=name, spells=LISTED),
        words=f"Renamed {name}.",
    )
    assert isinstance(window.saga.writer.submit(change).result(WAIT), Applied)
    QApplication.processEvents()
    assert window.crumb_names()[-1] == name
    return _codex(window)


def _codex(window: MainWindow) -> Codex:
    codex = window.page().findChild(Codex)
    assert codex is not None
    return codex


def _spell_table(codex: Codex) -> QTableView:
    (found,) = (
        view
        for view in codex.findChildren(QTableView)
        if view.accessibleName() == "Known Spells"
    )
    return found


def _spells(codex: Codex) -> list[str]:
    """The names in the list of spells, in the order they are in."""
    rows = _spell_table(codex).model()
    return [str(rows.index(row, 0).data()) for row in range(rows.rowCount())]


def _press_button(widget: QWidget, words_: str) -> None:
    (button,) = (b for b in widget.findChildren(QPushButton) if b.text() == words_)
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)


#: A spell for each of five Forms, with two Techniques and a Ritual among them.
MADE = tuple(
    Spell(
        id=f"spell_made_{form}",
        name=f"The {form.capitalize()} Spell",
        citation=Citation(book="The Troupe's Pack", page=7, verified=False),
        technique=technique,
        form=form,
        level=level,
        range="Voice",
        duration="Momentary",
        target="Individual",
        ritual=form == "herbam",
    )
    for technique, form, level in (
        ("rego", "corpus", 5),
        ("rego", "herbam", 10),
        ("creo", "terram", 15),
        ("creo", "vim", 40),
    )
)
LISTED = (
    TakenEntry(id="spell_pilum_of_fire"),
    *(TakenEntry(id=spell.id) for spell in MADE),
)


#: One whose spells are all of one Form.
NARROW = replace(FLAMMA, id="ch-narrow", name="Narrow", spells=LISTED[1:2])

#: Each of them by a word of its name, in the order they are first listed:
#: the highest level first.
NAMES = {
    "Vim": "The Vim Spell",
    "Pilum": "Pilum of Fire",
    "Terram": "The Terram Spell",
    "Herbam": "The Herbam Spell",
    "Corpus": "The Corpus Spell",
}


def _open_spells(window: MainWindow, sagas: Path) -> Codex:
    entries = {spell.id: spell for spell in MADE}
    window.catalog = Catalog({**load_definitive_edition().entries, **entries})
    flamma = replace(FLAMMA, spells=LISTED)
    window.open_saga(saga(sagas, records=(*RECORDS, flamma, NARROW)))
    window.open_character(FLAMMA.id)
    codex = _codex(window)
    codex.open_chapter("Hermetic Magic")
    assert _spells(codex) == list(NAMES.values())
    return codex


@pytest.mark.shows("tab/character/Hermetic Magic | Known Spells: column sorting")
def test_a_sheet_drawn_again_keeps_the_keyboard_and_the_spells_as_they_were(
    window: MainWindow, sagas: Path
):
    """Another seat's change draws the sheet again under someone reading it:
    the keyboard, the spell chosen, the words searched for and the order all
    stay."""
    codex = _open_spells(window, sagas)
    header = _spell_table(codex).horizontalHeader().viewport()
    QTest.mouseClick(header, Qt.MouseButton.LeftButton, pos=QPoint(20, 8))
    by_name = [NAMES[each] for each in ("Pilum", "Corpus", "Herbam", "Terram", "Vim")]
    assert _spells(codex) == by_name
    page = codex.pages.currentWidget()
    click_row(page, NAMES["Herbam"])
    (search,) = (box for box in page.findChildren(QLineEdit) if box.placeholderText())
    search.setFocus()
    QTest.keyClicks(search, "spell the")
    assert _spells(codex) == by_name[1:] and "4 of 5" in words(page)

    search.setCursorPosition(5)
    codex = _renamed(window, "Flamma the Bold", 1)
    search = QApplication.focusWidget()
    assert isinstance(search, QLineEdit) and search.text() == "spell the"
    assert _spells(codex) == by_name[1:]
    told = codex.inspector.title
    assert told.text() == NAMES["Herbam"]
    QTest.keyClicks(search, " vim")  # typed on, from where the reader was
    assert search.text() == "spell vim the"
    assert _spells(codex) == [NAMES["Vim"]] and told.text() == NAMES["Vim"]
    search.setText("pilum")  # which lists none of those listed before
    assert _spells(codex) == [NAMES["Pilum"]] and told.text() == NAMES["Pilum"]
    QTest.keyClicks(search, "x")
    assert {"Nothing matches.", "0 of 5"} <= set(words(codex))
    assert told.text() == "Flamma the Bold"
    assert "Choose anything" in codex.inspector.body.text()
    search.clear()
    assert told.text() == "Flamma the Bold"
    click_row(codex.pages.currentWidget(), NAMES["Terram"])

    _renamed(window, "Flamma the Bolder", 2)
    listed = QApplication.focusWidget()
    assert isinstance(listed, QTableView)
    assert listed.currentIndex().siblingAtColumn(0).data() == NAMES["Terram"]
    boxes = _codex(window).findChildren(QLineEdit)
    (search,) = (box for box in boxes if box.placeholderText())
    search.setText("a😀bc")
    search.setFocus()
    search.setSelection(1, 2)
    _renamed(window, "Flamma", 3)
    search = QApplication.focusWidget()
    assert isinstance(search, QLineEdit) and search.selectedText() == "😀"


def _form(codex: Codex) -> QComboBox:
    boxes = codex.pages.currentWidget().findChildren(QComboBox)
    return next(box for box in boxes if box.accessibleName() == "Form")


@pytest.mark.shows(
    "tab/character/Hermetic Magic | Known Spells: spell filter bar and search"
)
def test_the_filters_on_spells_are_kept_for_the_next_sheet(
    window: MainWindow, sagas: Path
):
    # What is no choice on the bar is not one that was kept.
    kept = {"character_spells": {"Level": [5, 20]}}
    settings.update_settings(page_filters=kept)
    codex = _open_spells(window, sagas)
    page = codex.pages.currentWidget()
    assert not page.findChildren(QSpinBox)
    _press_button(page, "Rego")
    assert _spells(codex) == [NAMES["Herbam"], NAMES["Corpus"]]
    form = _form(codex)
    form.setCurrentText("Corpus")
    assert _spells(codex) == [NAMES["Corpus"]]
    form.setCurrentIndex(0)
    _press_button(page, "Ritual")
    assert _spells(codex) == [NAMES["Herbam"]]

    window.back()
    window.open_character(FLAMMA.id)
    codex = _codex(window)
    assert _spells(codex) == [NAMES["Herbam"]]
    _press_button(codex.pages.currentWidget(), "Clear filters")
    assert _spells(codex) == list(NAMES.values())

    # A sheet with no choice of Form clears one kept from another sheet too.
    _form(codex).setCurrentText("Corpus")
    for each, listed in ((NARROW, 1), (FLAMMA, 5)):
        window.back()
        window.open_character(each.id)
        codex = _codex(window)
        codex.open_chapter("Hermetic Magic")
        assert len(_spells(codex)) == listed
        _press_button(codex.pages.currentWidget(), "Clear filters")


@pytest.mark.shows("page/character | Characteristics")
@pytest.mark.shows("tab/character/Manage | Characteristics: one row / two rows switch")
@pytest.mark.shows("tab/character/Manage")
def test_characteristics_are_chosen_from_their_cards_and_sit_in_one_row_or_two(
    window: MainWindow, sagas: Path
):
    window.resize(1280, 860)
    window.open_saga(saga(sagas, records=(*RECORDS, FLAMMA)))
    window.open_character(FLAMMA.id)

    def cards() -> dict[str, ClickableCard]:
        header = window.page().findChild(CharacterHeader)
        assert header is not None and header.cards is not None
        QApplication.processEvents()
        return header.cards.cards

    def rows() -> int:
        return len({card.y() for card in cards().values()})

    codex = _codex(window)
    click_rail(codex, "Abilities")
    click_row(codex.pages.currentWidget(), "Awareness")
    assert (len(cards()), rows()) == (8, 2)
    cards()["stamina"].setFocus()
    QTest.keyClick(cards()["stamina"], Qt.Key.Key_Space)
    told = codex.inspector
    assert told.title.text() == "Stamina" and "DE p. 27" in told.body.text()
    # One thing is chosen on the page at a time.
    assert [key for key, card in cards().items() if card.chosen] == ["stamina"]
    assert not any(v.selectedIndexes() for v in codex.findChildren(QTreeView))
    codex.open_chapter("Hermetic Magic")
    click_row(codex.pages.currentWidget(), "Creo")
    assert (told.title.text(), told.subtitle.text()) == (
        "Creo",
        "Technique  ·  Cr  ·  \u201cI Create\u201d  ·  said CRAY-oh",
    )
    codex.open_chapter("Virtues & Flaws")
    (tough,) = (
        card
        for card in codex.pages.currentWidget().findChildren(ClickableCard)
        if card.accessibleName() == "Tough"
    )
    QTest.mouseClick(tough, Qt.MouseButton.LeftButton)
    assert (
        told.title.text() == "Tough"
        and "Ars Magica Definitive Edition, p. 113" in told.body.text()
    )
    assert tough.chosen and not cards()["stamina"].chosen
    cards()["stamina"].setFocus()
    QTest.keyClick(cards()["stamina"], Qt.Key.Key_Space)
    assert not tough.chosen

    window.choose_theme("Bonisagus", True)
    assert QApplication.focusWidget() is cards()["stamina"]
    assert cards()["stamina"].chosen

    codex = _codex(window)
    codex.open_chapter("Manage")
    _press_button(codex.pages.currentWidget(), "One row")
    assert rows() == 1
    window.back()
    window.open_character(FLAMMA.id)
    assert rows() == 1
    _press_button(_codex(window).pages.currentWidget(), "Two rows")
    assert rows() == 2
    window.resize(1280, 700)  # a short window has room for one
    assert rows() == 1


def test_a_sheet_is_drawn_again_when_its_character_changes(
    window: MainWindow, sagas: Path
):
    gifted = replace(
        FLAMMA,
        virtues_and_flaws=(*FLAMMA.virtues_and_flaws, *MAY_CAST),
    )
    window.open_saga(saga(sagas, records=(*RECORDS, gifted)))
    opened = window.saga
    assert opened is not None
    window.open_character("ch-flamma")
    codex = window.page().findChild(Codex)
    assert codex is not None
    codex.open_chapter("Virtues & Flaws")
    assert "Tough" in words(window.page())
    codex.open_chapter("Hermetic Magic")
    assert "Pilum of Fire" in words(window.page())

    learnt = replace(
        gifted, name="Flamma the Bold", spells=(TakenEntry(id="spell_palm_of_flame"),)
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
    assert redrawn is not None
    assert redrawn.rail.currentItem().text() == "Hermetic Magic"
    assert {"Known Spells (1)", "Palm of Flame"} <= set(words(window.page()))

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


def test_picture_script_saves_light_and_dark_pictures_of_fixture_pages(
    app: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """tools/page_pictures.py renders distinct light and dark pictures of
    fixture-saga pages offscreen, and rejects unknown pages/themes."""
    import subprocess

    import page_pictures

    out = tmp_path / "shots"
    assert page_pictures.main(["--out", str(out), "no_such_page"]) == 1
    assert (
        page_pictures.main(["--out", str(out), "--theme", "NoSuchTheme", "saga"]) == 1
    )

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


@pytest.mark.shows(
    "tab/character/Hermetic Magic | Inspector: descriptions of the 15 Arts"
)
def test_art_inspector_shows_description_and_opens_more_dialog(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Clicking an Art on the Character sheet shows its symbol, Latin meaning,
    pronunciation, Score/XP, Used at bonus, description, citation, and a
    centred More button at the Inspector's foot for long Arts."""
    from armarius.records import Chosen
    from armarius.seats import DESKTOP, Viewer

    flamma = replace(
        FLAMMA,
        owner="ana",
        virtues_and_flaws=(
            *FLAMMA.virtues_and_flaws,
            TakenEntry(
                id="vf_puissant_art",
                choices=(Chosen(blank="art", value="creo"),),
            ),
        ),
    )
    window.resize(1280, 860)
    window.open_saga(saga(sagas, records=(*RECORDS, flamma)))
    window.open_character(flamma.id)
    window.show()

    for viewer in (DESKTOP, Viewer("ana", "player")):
        monkeypatch.setattr(window, "viewer", viewer)
        window.redraw()
        codex = _codex(window)
        codex.open_chapter("Hermetic Magic")
        QApplication.processEvents()
        page = codex.pages.currentWidget()
        inspector = codex.inspector

        click_row(page, "Creo")
        QApplication.processEvents()
        assert inspector.symbol.isVisibleTo(inspector)
        assert inspector.title.text() == "Creo"
        assert (
            inspector.subtitle.text()
            == "Technique  ·  Cr  ·  \u201cI Create\u201d  ·  said CRAY-oh"
        )
        body = inspector.body.text()
        assert (
            "Score:" in body
            and "5+3" in body
            and "15 (score 6 at 21 xp)" in body
            and "Used at:" in body
            and "8 (+3 from Puissant Creo)" in body
            and "Creo makes things" in body
            and "Ars Magica Definitive Edition, p. 207" in body
        )
        assert "A long entry:" not in body
        more = next(
            b for b in inspector.findChildren(QPushButton) if b.text() == "More"
        )
        scroll = inspector.findChild(QScrollArea)
        assert scroll is not None and not scroll.isAncestorOf(more)
        assert more.isVisibleTo(inspector)
        scroll_box = QRect(
            scroll.mapTo(inspector, scroll.rect().topLeft()), scroll.size()
        )
        more_box = QRect(more.mapTo(inspector, more.rect().topLeft()), more.size())
        assert more_box.top() >= scroll_box.bottom()
        assert abs(more_box.center().x() - inspector.rect().center().x()) <= 2

        QTest.mouseClick(more, Qt.MouseButton.LeftButton)
        reading = inspector.reading.window
        assert reading is not None and reading.isVisible()
        full_text = " ".join(words(reading))
        assert (
            "Creo magic makes things that exist independently" in full_text
            and "Ars Magica Definitive Edition, p. 207" in full_text
            and len(full_text) > 750
        )
        reading.close()

        click_row(page, "Ignem")
        assert inspector.title.text() == "Ignem"
        assert (
            inspector.subtitle.text()
            == "Form  ·  Ig  ·  \u201cfire\u201d  ·  said IG-nem"
        )
        ignem_body = inspector.body.text()
        assert (
            "Score:" in ignem_body
            and "55 (score 11 at 66 xp)" in ignem_body
            and "fire, heat, and light" in ignem_body
            and "Form bonus: Soak against fire and cold." in ignem_body
            and "Ars Magica Definitive Edition, p. 209" in ignem_body
        )
        assert not [
            b for b in inspector.findChildren(QPushButton) if b.text() == "More"
        ]
