"""The desktop's written Handouts: Saga Content's Handouts chapter, its
table narrowed by the filter bar above it (handouts.py), and a
Handout drawn on its Stationery (gui/handout_page.py), as the Handout
form's Preview opens it."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import assert_framed
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QPixmap,
    QTextDocumentFragment,
)
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLabel,
    QPushButton,
    QTableView,
    QWidget,
)

from ars_magica_manager import handout_layout as layout
from ars_magica_manager import handouts
from ars_magica_manager import page_lists as pls
from ars_magica_manager.commands import Form, Go, search_prompt
from ars_magica_manager.forms.handouts import GRANT, handout_form, preview_handout
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.filter_bar import FilterBar
from ars_magica_manager.gui.forms import FieldsDialog, reply, step_dialog
from ars_magica_manager.gui.handout_page import (
    PAGE_WIDTH,
    TONES,
    Banner,
    HandoutPage,
    HandoutWindow,
    linked,
)
from ars_magica_manager.gui.saga_content import SagaContentPage
from ars_magica_manager.gui.style.illumination import IlluminatedInitial
from ars_magica_manager.gui.style.window_frame import Window
from ars_magica_manager.gui.themes import SCRIPTORUM, SCRIPTORUM_DARK, Palette
from ars_magica_manager.models import (
    PAGE,
    PROCLAMATION,
    STATIONERY,
    STORY_EVENT,
    VELLUM,
    Covenant,
    CovenantDiaryEntry,
    Handout,
    Player,
    Saga,
)
from ars_magica_manager.references import Ref


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _saga() -> Saga:
    saga = Saga(id="handout-gui", name="Fengheld")
    saga.covenants = [Covenant(id="c", saga_id=saga.id, name="Fengheld")]
    saga.covenants[0].diary = [
        CovenantDiaryEntry(
            1220, name="The Black Tower", category=STORY_EVENT, status="Open", id="st1"
        )
    ]
    saga.handouts = [
        Handout("h1", title="Of nothing"),
        Handout("h2", title="Of the tower", story_id="st1"),
    ]
    return saga


def _titles(page: SagaContentPage) -> list[str]:
    """The Handouts table's titles (the table whose second column is the
    Stationery)."""
    found = []
    for view in page.findChildren(QTableView):
        model = view.model()
        if model.headerData(1, Qt.Orientation.Horizontal) != "Stationery":
            continue
        found += [model.index(row, 0).data() for row in range(model.rowCount())]
    return found


def _handouts_bar(page: SagaContentPage) -> FilterBar:
    (bar,) = [
        b
        for b in page.findChildren(FilterBar)
        if b.search.placeholderText() == search_prompt("Handouts")
    ]
    return bar


def _two_stories() -> Saga:
    """`_saga` with a second Story and a Handout for it, so the bar's Story
    has a choice to offer (Facet.shows)."""
    saga = _saga()
    saga.covenants[0].diary.append(
        CovenantDiaryEntry(
            1221, name="The Drowned Mill", category=STORY_EVENT, status="Open", id="st2"
        )
    )
    saga.handouts.append(Handout("h3", title="Of the mill", story_id="st2"))
    return saga


def test_the_handouts_bar_hides_a_story_filter_with_one_story(
    app: QApplication,
) -> None:
    page = SagaContentPage(_saga(), SCRIPTORUM)
    page.codex.open_chapter("Handouts")
    bar = _handouts_bar(page)
    assert bar.controls["Story"].isHidden()
    # Its only filter hidden, the bar has nothing to clear.
    assert bar.clear.isHidden()
    assert bar.wanted()["Story"] is None


def test_the_filter_bar_narrows_the_handouts_table(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    saga = _two_stories()
    page = SagaContentPage(saga, SCRIPTORUM)
    page.codex.open_chapter("Handouts")
    every = ["Of nothing", "Of the tower", "Of the mill"]
    assert sorted(_titles(page)) == sorted(every)
    bar = _handouts_bar(page)
    assert bar.count.text() == "3 of 3"
    # Two Stories: chips, each filled when chosen.
    story = bar.controls["Story"]
    assert not story.isHidden() and not bar.clear.isHidden()

    def tower(on: FilterBar) -> QPushButton:
        return next(
            b for b in on.findChildren(QPushButton) if b.text() == "The Black Tower"
        )

    tower(bar).click()
    # Chosen by the Story's id, shown by its name.
    assert bar.wanted()["Story"] == "st1"
    assert _titles(page) == ["Of the tower"]
    assert bar.count.text() == "1 of 3"
    bar.clear.click()
    assert sorted(_titles(page)) == sorted(every)
    bar.search.setText("nothing")
    assert _titles(page) == ["Of nothing"]
    assert _handouts_bar(page) is bar
    bar.search.setText("")
    # The Story chosen (not the search) comes back after the settings are
    # read again, as after a restart.
    tower(bar).click()
    monkeypatch.setattr(pls, "_CHOSEN", {})
    page = SagaContentPage(saga, SCRIPTORUM)
    page.codex.open_chapter("Handouts")
    assert _handouts_bar(page).wanted()["Story"] == "st1"
    assert _titles(page) == ["Of the tower"]


def test_the_handouts_page_drawn_again_keeps_the_search_and_story(
    app: QApplication,
) -> None:
    # A save draws the page again: its bar starts from what the core has
    # the list narrowed to, the words typed too.
    saga = _two_stories()
    page = SagaContentPage(saga, SCRIPTORUM)
    page.codex.open_chapter("Handouts")
    bar = _handouts_bar(page)
    next(
        b for b in bar.findChildren(QPushButton) if b.text() == "The Black Tower"
    ).click()
    bar.search.setText("tower")

    again = SagaContentPage(saga, SCRIPTORUM)
    again.codex.open_chapter("Handouts")
    bar = _handouts_bar(again)
    assert bar.search.text() == "tower"
    assert bar.wanted()["Story"] == "st1"
    assert _titles(again) == ["Of the tower"]
    assert handouts.title(saga) == "Handouts (1 of 3)"


def test_two_same_named_stories_are_two_choices_each_keeping_its_own(
    app: QApplication,
) -> None:
    saga = _saga()
    saga.covenants.append(Covenant(id="k", saga_id=saga.id, name="Crintera"))
    saga.covenants[1].diary = [
        CovenantDiaryEntry(
            1220, name="The Black Tower", category=STORY_EVENT, status="Open", id="st2"
        )
    ]
    saga.handouts.append(Handout("h3", title="Of Crintera's tower", story_id="st2"))
    page = SagaContentPage(saga, SCRIPTORUM)
    page.codex.open_chapter("Handouts")
    bar = _handouts_bar(page)
    # Two Stories are two chips, each told apart by its covenant.
    chips = bar.controls["Story"].findChildren(QPushButton)
    assert [chip.text() for chip in chips] == [
        "The Black Tower (Crintera)",
        "The Black Tower (Fengheld)",
    ]
    chips[0].click()
    assert bar.wanted()["Story"] == "st2"
    assert _titles(page) == ["Of Crintera's tower"]


TEXT = (
    "[heading] A Proclamation\n"
    "[centre] By order of the Count\n"
    "[right] Given at Cologne\n"
    "[initial] Know all men that the ford is closed.\n"
    "\n"
    "Plain words, **bold** and *italic*.\n"
    "\n"
    "[flourish]\n"
    "[picture 1]\n"
    "[picture 2]"
)


@pytest.mark.parametrize("stationery", STATIONERY)
def test_each_stationery_draws_each_tag_s_block(
    app: QApplication, stationery: str
) -> None:
    picture = QPixmap(40, 30)
    picture.fill(QColor("navy"))
    laid = layout.lay_out("The ford", stationery, TEXT, ["Map", "Lost seal"])
    page = HandoutPage(laid, [picture, None])
    assert [type(w).__name__ for w in page.drawn] == [
        "QLabel",
        "QLabel",
        "QLabel",
        "QWidget",  # the illuminated initial beside its paragraph
        "QLabel",
        "ShortRule",
        "QLabel",  # the picture
        "_Placeholder",  # the one this computer hasn't got
    ]
    initial = page.findChild(IlluminatedInitial, "handout-initial")
    assert initial is not None and initial.letter == "K"
    assert page.drawn[6].pixmap().width() == 40
    assert page.drawn[7].lines == ["Picture 2: Lost seal"]  # type: ignore[attr-defined]
    assert page.height() >= PAGE_WIDTH * laid.stationery.aspect
    drawn = page.grab()
    assert not drawn.isNull() and drawn.width() == PAGE_WIDTH


def test_every_stationery_has_its_own_tone() -> None:
    assert set(TONES) == set(STATIONERY)


def test_the_window_s_title_keeps_bracketed_words(app: QApplication) -> None:
    laid = layout.lay_out("Writ of the [Tower] Guard", VELLUM, "")
    assert (
        HandoutWindow(laid, SCRIPTORUM).windowTitle()
        == "Writ of the [Tower] Guard (Vellum)"
    )


@pytest.mark.parametrize(
    "palette", [SCRIPTORUM, SCRIPTORUM_DARK], ids=["light", "dark"]
)
def test_the_window_s_margin_is_the_theme_s_paper(
    app: QApplication, palette: Palette
) -> None:
    laid = layout.lay_out("The ford", VELLUM, "Words.")
    window = HandoutWindow(laid, palette)
    bare = Window("The ford (Vellum)", palette, None)
    window.show()
    bare.show()
    bare.resize(window.size())
    # What lies round and behind the Handout's page: only the window's paper.
    window.handout.hide()
    app.processEvents()
    where = QPoint(window.width() // 2, window.height() // 2)
    seen = window.grab().toImage().pixelColor(where)
    try:
        assert seen == bare.grab().toImage().pixelColor(where)
    finally:
        window.close()
        bare.close()


def test_a_title_that_looks_like_html_is_drawn_as_written(app: QApplication) -> None:
    for stationery in STATIONERY:
        page = HandoutPage(layout.lay_out("Letter <to the Abbot>", stationery, ""))
        title = page.findChild(QWidget, "handout-title")
        assert title is not None, stationery
        if isinstance(title, QLabel):
            assert title.textFormat() == Qt.TextFormat.PlainText, stationery
            assert "<to the Abbot>" in title.text(), stationery
        assert "&lt;to the Abbot&gt;" in title.toolTip() or not title.toolTip()


def test_a_long_handout_runs_the_page_on_and_keeps_every_line(
    app: QApplication,
) -> None:
    words = " ".join(["Know all men by these presents that the ford is closed."] * 60)
    page = HandoutPage(layout.lay_out("Long", VELLUM, f"{words}\n\nThe end."))
    page.resize(PAGE_WIDTH, page.minimumHeight())
    layout_ = page.layout()
    assert layout_ is not None
    layout_.setGeometry(page.rect())
    margin = layout_.contentsMargins().bottom()
    for block in page.drawn:
        assert block.height() >= block.heightForWidth(block.width())
    assert page.drawn[-1].geometry().bottom() <= page.height() - margin


def test_a_long_proclamation_title_wraps_inside_the_measure(
    app: QApplication,
) -> None:
    title = "By Order of His Grace the Archbishop of Cologne Concerning the Ford at Fengheld"
    page = HandoutPage(layout.lay_out(title, PROCLAMATION, ""))
    banner = page.findChild(Banner, "handout-title")
    assert isinstance(banner, Banner)
    lines = banner.lines
    assert len(lines) > 1
    assert " ".join(lines) == title
    metrics = QFontMetricsF(banner.font_)
    assert all(metrics.horizontalAdvance(line) <= page.measure for line in lines)


def _clicked(button: QPushButton) -> None:
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)


def test_the_handout_form_s_preview_button_draws_it_unsaved(
    app: QApplication,
) -> None:
    """From Saga Content's Handouts: choose a Handout, click Edit, change
    its text and Stationery, click Preview. The window draws the form's
    values on their Stationery, and the Handout is unchanged."""
    saga = _saga()
    asked: list[QDialog] = []
    forms_opened: list[FieldsDialog] = []

    def ask(dialog: QDialog) -> int:
        asked.append(dialog)
        return QDialog.DialogCode.Rejected

    def run(command: object) -> None:
        assert isinstance(command, Form)
        dialog = step_dialog(command, SCRIPTORUM, None, ask=ask)
        assert isinstance(dialog, FieldsDialog)
        forms_opened.append(dialog)

    page = SagaContentPage(saga, SCRIPTORUM, run)
    page.codex.open_chapter("Handouts")
    (table,) = [
        v
        for v in page.findChildren(QTableView)
        if v.model().headerData(1, Qt.Orientation.Horizontal) == "Stationery"
    ]
    table.selectRow(1)
    # Its Add says what its form's title says: Add a Handout.
    (add,) = [
        b for b in page.findChildren(QPushButton) if b.text().strip() == "Add a Handout"
    ]
    row = add.parentWidget()
    assert row is not None
    (edit,) = [b for b in row.findChildren(QPushButton) if b.text().strip() == "Edit"]
    _clicked(edit)
    (form,) = forms_opened
    form.set_value("text", "[heading] Hear ye\n[initial] Let it be known.")
    form.set_value("stationery", PROCLAMATION)
    preview = form.findChild(QPushButton, "preview")
    assert preview is not None and preview.text() == "Preview"
    _clicked(preview)
    (window,) = asked
    assert isinstance(window, HandoutWindow)
    assert_framed(window)
    shown = window.handout.laid
    assert shown.title == "Of the tower"
    assert shown.stationery.name == PROCLAMATION
    assert [b.kind for b in shown.blocks] == ["heading", "initial"]
    assert window.windowTitle() == "Of the tower (A proclamation)"
    assert (saga.handouts[1].text, saga.handouts[1].stationery) == ("", "vellum")


def _row_buttons(page: SagaContentPage) -> dict[str, QPushButton]:
    """The Handouts list's buttons, by their words (Add's row)."""
    (add,) = [
        b for b in page.findChildren(QPushButton) if b.text().strip() == "Add a Handout"
    ]
    row = add.parentWidget()
    assert row is not None
    return {b.text().strip(): b for b in row.findChildren(QPushButton)}


def test_share_and_the_handout_form_set_reads_and_edits(app: QApplication) -> None:
    """Choose a Handout and click Share: give Ana Reads, and save. Then
    click Edit: the form holds Ana's Reads; give Bo Edits, and save."""
    saga = _saga()
    saga.players = [Player("ana", "Ana"), Player("bo", "Bo")]
    forms_opened: list[tuple[Form, FieldsDialog]] = []

    def run(command: object) -> None:
        assert isinstance(command, Form)
        dialog = step_dialog(command, SCRIPTORUM, None)
        assert isinstance(dialog, FieldsDialog)
        forms_opened.append((command, dialog))

    page = SagaContentPage(saga, SCRIPTORUM, run)
    page.codex.open_chapter("Handouts")
    (table,) = [
        v
        for v in page.findChildren(QTableView)
        if v.model().headerData(1, Qt.Orientation.Horizontal) == "Stationery"
    ]
    table.selectRow(0)
    _clicked(_row_buttons(page)["Share"])
    form, dialog = forms_opened.pop()
    dialog.set_value(f"{GRANT}ana", "reads")
    dialog.try_save()
    form.apply(reply(form, dialog))
    assert saga.handouts[0].grants == {"ana": "reads"}

    _clicked(_row_buttons(page)["Edit"])
    form, dialog = forms_opened.pop()
    dialog.set_value(f"{GRANT}bo", "edits")
    dialog.try_save()
    saved = reply(form, dialog)
    assert saved[f"{GRANT}ana"] == "reads"  # as Share left it
    form.apply(saved)
    assert saga.handouts[0].grants == {"ana": "reads", "bo": "edits"}


def test_links_are_put_in_the_words_alone_longest_name_first() -> None:
    mill = Ref("neighbours", "n1", "The Mill")
    short = Ref("neighbours", "n2", "Mill")
    rich, by_href = linked(
        '<b title="The Mill">The Mill</b> and Mill, not Millstone.', [short, mill]
    )
    assert rich.count("<a href") == 2
    assert '<b title="The Mill">' in rich
    assert ">The Mill</a></b>" in rich and ">Mill</a>," in rich
    assert "Millstone" in rich and ">Millstone" not in rich
    assert by_href == {"neighbours/n1": mill, "neighbours/n2": short}


def test_a_name_running_on_past_a_tag_is_no_whole_word() -> None:
    mill = Ref("neighbours", "n2", "Mill")
    rich, _ = linked("Mill went to <b>Mill</b>stone and <b>a</b>Mill.", [mill])
    assert rich.count("<a href") == 1
    assert rich.startswith("<a href")


def test_a_link_s_tooltip_names_its_record_as_written(app: QApplication) -> None:
    tom = Ref("characters", "t", "Tom & Jerry")
    laid = layout.lay_out("Notes", PAGE, "Tom & Jerry came.", links=[tom])
    page = HandoutPage(laid, (), print)
    (label,) = [w for w in page.findChildren(QLabel) if "<a href" in w.text()]
    # Qt reads a tooltip as rich text only when it looks like it (<qt>
    # says so): an escaped name in plain text would show its entities.
    assert label.toolTip().startswith("<qt>")
    assert QTextDocumentFragment.fromHtml(label.toolTip()).toPlainText() == (
        "Open Tom & Jerry"
    )


def test_a_page_s_link_opens_its_record_from_the_list_s_preview(
    app: QApplication,
) -> None:
    """Edit a Handout: choose Page, link Fengheld and Preview it (a plain
    page; the form's own Preview links nothing), then save. The list's
    Preview draws Fengheld as a link, and clicking it closes the window
    and opens Fengheld's page."""
    saga = _saga()
    asked: list[QDialog] = []

    def ask(dialog: QDialog) -> int:
        asked.append(dialog)
        return QDialog.DialogCode.Rejected

    form = handout_form(saga, saga.handouts[0])
    dialog = step_dialog(form, SCRIPTORUM, None, ask=ask)
    assert isinstance(dialog, FieldsDialog)
    (stationery,) = [f for f in form.fields() if f.key == "stationery"]
    assert ("Page", PAGE) in stationery.options
    dialog.set_value("stationery", PAGE)
    dialog.set_value("text", "Fengheld keeps the tower.")
    dialog.set_value("links", ["covenants:c"])
    preview = dialog.findChild(QPushButton, "preview")
    assert preview is not None
    _clicked(preview)
    (unsaved,) = asked
    assert isinstance(unsaved, HandoutWindow)
    assert unsaved.handout.laid.stationery.name == PAGE
    assert unsaved.windowTitle() == "Of nothing (A page)"
    assert not [w for w in unsaved.findChildren(QLabel) if "<a href" in w.text()]
    dialog.try_save()
    assert dialog.result() == QDialog.DialogCode.Accepted
    form.apply(reply(form, dialog))
    assert saga.handouts[0].links == ["covenants:c"]

    reading = preview_handout(saga, 0)
    assert isinstance(reading, Form)
    window = step_dialog(reading, SCRIPTORUM, None)
    assert isinstance(window, HandoutWindow)
    (link,) = [w for w in window.findChildren(QLabel) if "<a href" in w.text()]
    assert ">Fengheld</a>" in link.text()
    fengheld = Ref("covenants", "c", "Fengheld")
    link.linkActivated.emit("covenants/c")
    assert window.result() == QDialog.DialogCode.Accepted
    assert reply(reading, window) == {layout.FOLLOW: fengheld}
    assert reading.apply(reply(reading, window)) == Go(fengheld)
