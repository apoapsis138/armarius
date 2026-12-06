"""A table row that names a record opens it: Open on the section's title
line acts on the chosen row, and a double-click on the row opens it too.
A single click still shows the row in the Inspector. A row naming no
record, or one the reader doesn't know of, has nothing to open."""

from __future__ import annotations

import os
from collections.abc import Callable

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import click, section_buttons
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QTableView, QWidget
from sagas import everything_saga

from ars_magica_manager import memberships, storage
from ars_magica_manager.commands import Refuse
from ars_magica_manager.forms import go_to
from ars_magica_manager.gui import editing, pictures
from ars_magica_manager.gui.editing import Section
from ars_magica_manager.gui.ledger_rows import LedgerRow
from ars_magica_manager.gui.widgets import Codex
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import (
    SKETCH,
    AegisInvitation,
    Character,
    GuestStay,
    Link,
    Neighbour,
    Saga,
    Tribunal,
)


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _section(page: QWidget, title: str) -> Section:
    """The section titled `title` (any count in brackets left off)."""
    for label in page.findChildren(QLabel):
        if label.text().split(" (")[0] != title:
            continue
        found: QWidget | None = label
        while found is not None and not isinstance(found, Section):
            found = found.parentWidget()
        if found is not None:
            return found
    raise AssertionError(f"No section {title!r}")


def _table(page: QWidget, title: str) -> QTableView:
    return _section(page, title).findChildren(QTableView)[0]


def _row(view: QTableView, name: str) -> int:
    model = view.model()
    return next(r for r in range(model.rowCount()) if model.index(r, 0).data() == name)


def _choose(view: QTableView, name: str) -> None:
    """Click the row whose first cell reads `name`."""
    index = view.model().index(_row(view, name), 0)
    QTest.mouseClick(
        view.viewport(), Qt.MouseButton.LeftButton, pos=view.visualRect(index).center()
    )


def _double_click(view: QTableView, name: str) -> None:
    """What Qt sends for a double-click on the row: a click, then the
    double-click's press (QTest's mouseDClick sends that alone)."""
    _choose(view, name)
    index = view.model().index(_row(view, name), 0)
    QTest.mouseDClick(
        view.viewport(), Qt.MouseButton.LeftButton, pos=view.visualRect(index).center()
    )


def _window(saga: Saga) -> MainWindow:
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.resize(1400, 900)
    window.show()
    return window


def _codex(window: MainWindow) -> Codex:
    codex = getattr(window.page(), "codex", None)
    assert isinstance(codex, Codex)
    return codex


def _chapter(window: MainWindow, name: str) -> QWidget:
    codex = _codex(window)
    return codex.chapter(codex.chapters().index(name))


# -- a sketch covenant's Magi --


def _sketch(window: MainWindow) -> QWidget:
    window.open_covenant("cov_sketch")
    QApplication.processEvents()
    return _chapter(window, "Sketch")


def test_open_on_a_sketch_covenant_s_magi_opens_the_chosen_magus(
    app: QApplication,
) -> None:
    window = _window(everything_saga())
    chapter = _sketch(window)
    verbs = section_buttons(chapter, "Magi")
    assert "Open" in verbs
    _choose(_table(chapter, "Magi"), "Severinus")
    assert verbs["Open"].isEnabled()
    click(verbs["Open"])
    assert window.crumb_names()[-1] == "Severinus"


def test_double_clicking_a_magus_opens_their_page(app: QApplication) -> None:
    window = _window(everything_saga())
    _double_click(_table(_sketch(window), "Magi"), "Severinus")
    assert window.crumb_names()[-1] == "Severinus"


def test_open_waits_for_a_row_to_be_chosen(app: QApplication) -> None:
    """With two magi listed, Open waits for one (a lone row is chosen
    already)."""
    saga = everything_saga()
    saga.characters.append(
        Character(
            id="mag_sketch2",
            name="Ottilia",
            type="magus",
            covenant_id="cov_sketch",
            detail=SKETCH,
            in_creation=False,
        )
    )
    window = _window(saga)
    verbs = section_buttons(_sketch(window), "Magi")
    assert not verbs["Open"].isEnabled()
    assert verbs["Open"].toolTip() == "Choose a row first."


def test_back_returns_from_the_magus_to_the_covenant(app: QApplication) -> None:
    window = _window(everything_saga())
    _double_click(_table(_sketch(window), "Magi"), "Severinus")
    window.back()
    QApplication.processEvents()
    assert window.crumb_names()[-1] == "Fengheld"


def test_a_row_whose_magus_was_deleted_since_opens_nothing(app: QApplication) -> None:
    window = _window(everything_saga())
    view = _table(_sketch(window), "Magi")
    saga = window.saga
    assert saga is not None
    magus = saga.character("mag_sketch")
    assert magus is not None
    saga.characters.remove(magus)
    _double_click(view, "Severinus")
    assert window.crumb_names()[-1] == "Fengheld"


def test_a_single_click_shows_the_magus_in_the_inspector(app: QApplication) -> None:
    window = _window(everything_saga())
    _choose(_table(_sketch(window), "Magi"), "Severinus")
    assert window.crumb_names()[-1] == "Fengheld"
    assert _codex(window).inspector.title.text() == "Severinus"


def test_magi_sit_above_in_the_saga_straight_after_the_arms(
    app: QApplication,
) -> None:
    window = _window(everything_saga())
    chapter = _sketch(window)

    def top(title: str) -> int:
        return _section(chapter, title).mapTo(chapter, QPoint(0, 0)).y()

    assert top("Arms") < top("Magi") < top("In the Saga")


def _with_an_unknown_magus() -> Saga:
    """everything_saga, Fengheld with a second magus the players don't
    know of."""
    saga = everything_saga()
    saga.characters.append(
        Character(
            id="mag_hidden",
            name="Theodric",
            type="magus",
            covenant_id="cov_sketch",
            detail=SKETCH,
            in_creation=False,
            known=False,
        )
    )
    return saga


def _words(widget: QWidget) -> str:
    """Every word `widget` shows or tells: its labels, cells and tooltips."""
    said = [w.toolTip() for w in widget.findChildren(QWidget)]
    said += [label.text() for label in widget.findChildren(QLabel)]
    for view in widget.findChildren(QTableView):
        model = view.model()
        said += [
            str(model.index(r, c).data())
            for r in range(model.rowCount())
            for c in range(model.columnCount())
        ]
    return "\n".join(said)


def test_a_magus_the_players_dont_know_of_is_neither_named_nor_opened(
    app: QApplication,
) -> None:
    saga = _with_an_unknown_magus()
    hidden = saga.characters[-1]
    window = _window(saga)
    window.toggle_player_view()
    chapter = _sketch(window)
    magi = _section(chapter, "Magi")
    assert "Theodric" not in _words(magi)
    assert not go_to.openable(hidden)
    # The one they know of still opens.
    _double_click(_table(chapter, "Magi"), "Severinus")
    assert window.crumb_names()[-1] == "Severinus"


def test_the_storyguide_opens_a_magus_the_players_dont_know_of(
    app: QApplication,
) -> None:
    window = _window(_with_an_unknown_magus())
    chapter = _sketch(window)
    _choose(_table(chapter, "Magi"), "Theodric")
    click(section_buttons(chapter, "Magi")["Open"])
    assert window.crumb_names()[-1] == "Theodric"


def _tribunal(window: MainWindow) -> QWidget:
    window.open_tribunal("rhine")
    QApplication.processEvents()
    return _chapter(window, "Roster")


def test_open_on_a_tribunal_s_roster_opens_the_chosen_covenant(
    app: QApplication,
) -> None:
    window = _window(everything_saga())
    chapter = _tribunal(window)
    _choose(_table(chapter, "Covenants"), "Fengheld")
    click(section_buttons(chapter, "Covenants")["Open"])
    assert window.crumb_names()[-1] == "Fengheld"


def test_double_clicking_a_covenant_on_the_roster_opens_it(app: QApplication) -> None:
    window = _window(everything_saga())
    _double_click(_table(_tribunal(window), "Covenants"), "Fengheld")
    assert window.crumb_names()[-1] == "Fengheld"


def test_open_on_the_magi_of_note_opens_the_chosen_magus(app: QApplication) -> None:
    window = _window(everything_saga())
    chapter = _tribunal(window)
    _choose(_table(chapter, "Magi of Note"), "Severinus")
    assert _codex(window).inspector.title.text() == "Severinus"
    click(section_buttons(chapter, "Magi of Note")["Open"])
    assert window.crumb_names()[-1] == "Severinus"


def test_double_clicking_a_magus_of_note_opens_their_page(app: QApplication) -> None:
    window = _window(everything_saga())
    _double_click(_table(_tribunal(window), "Magi of Note"), "Severinus")
    assert window.crumb_names()[-1] == "Severinus"


def test_the_magi_of_note_name_no_magus_the_players_dont_know_of(
    app: QApplication,
) -> None:
    window = _window(_with_an_unknown_magus())
    window.toggle_player_view()
    chapter = _tribunal(window)
    assert "Theodric" not in _words(_section(chapter, "Magi of Note"))


def _covenfolk(window: MainWindow) -> QWidget:
    window.open_covenant("cov1")
    QApplication.processEvents()
    return _chapter(window, "Covenfolk")


def _with_a_guest() -> Saga:
    """everything_saga, Severinus staying at the Keep as its guest."""
    saga = everything_saga()
    guest = saga.character("mag_sketch")
    assert guest is not None
    guest.stay = GuestStay("cov1", 1220, "Spring")
    return saga


def test_open_on_a_covenant_s_guests_opens_the_chosen_guest(
    app: QApplication,
) -> None:
    window = _window(_with_a_guest())
    chapter = _covenfolk(window)
    _choose(_table(chapter, "Guests"), "Severinus")
    click(section_buttons(chapter, "Guests")["Open"])
    assert window.crumb_names()[-1] == "Severinus"


def test_double_clicking_a_guest_opens_their_page(app: QApplication) -> None:
    window = _window(_with_a_guest())
    _double_click(_table(_covenfolk(window), "Guests"), "Severinus")
    assert window.crumb_names()[-1] == "Severinus"


def test_open_on_a_covenant_s_magi_opens_the_chosen_magus(app: QApplication) -> None:
    window = _window(everything_saga())
    chapter = _covenfolk(window)
    _choose(_table(chapter, "Magi"), "Leandro")
    click(section_buttons(chapter, "Magi")["Open"])
    assert window.crumb_names()[-1] == "Leandro"


def test_double_clicking_a_covenant_s_magus_opens_their_page(
    app: QApplication,
) -> None:
    window = _window(everything_saga())
    _double_click(_table(_covenfolk(window), "Magi"), "Leandro")
    assert window.crumb_names()[-1] == "Leandro"


def test_a_list_naming_no_one_offers_no_open(app: QApplication) -> None:
    chapter = _covenfolk(_window(everything_saga()))
    assert "Open" not in section_buttons(chapter, "Horses")


def _seasons(window: MainWindow) -> QWidget:
    window.open_covenant("cov1")
    QApplication.processEvents()
    return _chapter(window, "Seasons")


def test_open_on_this_season_s_magi_opens_the_chosen_magus(
    app: QApplication,
) -> None:
    window = _window(everything_saga())
    chapter = _seasons(window)
    _choose(_table(chapter, "Magi"), "Leandro")
    click(section_buttons(chapter, "Magi")["Open"])
    assert window.crumb_names()[-1] == "Leandro"


def test_double_clicking_a_magus_on_the_seasons_page_opens_them(
    app: QApplication,
) -> None:
    window = _window(everything_saga())
    _double_click(_table(_seasons(window), "Magi"), "Leandro")
    assert window.crumb_names()[-1] == "Leandro"


def _holding(window: MainWindow, title: str) -> QWidget:
    """The chapter of the page on show that holds the table `title`."""
    codex = _codex(window)
    for name in codex.chapters():
        chapter = _chapter(window, name)
        try:
            if _table(chapter, title) is not None:
                return chapter
        except AssertionError, IndexError:
            continue
    raise AssertionError(f"No {title} table on the page")


def _links(window: MainWindow) -> QWidget:
    return _holding(window, "Links")


def test_open_on_a_creature_s_links_opens_the_one_linked(app: QApplication) -> None:
    window = _window(everything_saga())
    window.open_creature("aeolus")
    QApplication.processEvents()
    chapter = _links(window)
    _choose(_table(chapter, "Links"), "Leandro")
    click(section_buttons(chapter, "Links")["Open"])
    assert window.crumb_names()[-1] == "Leandro"


def test_double_clicking_a_creature_s_link_opens_it(app: QApplication) -> None:
    window = _window(everything_saga())
    window.open_creature("aeolus")
    QApplication.processEvents()
    _double_click(_table(_links(window), "Links"), "Leandro")
    assert window.crumb_names()[-1] == "Leandro"


def test_double_clicking_a_covenant_s_link_opens_it(app: QApplication) -> None:
    saga = everything_saga()
    sketch = saga.covenant("cov_sketch")
    assert sketch is not None
    sketch.links = [Link("creatures", "aeolus", "Carries its messengers")]
    window = _window(saga)
    window.open_covenant("cov_sketch")
    QApplication.processEvents()
    _double_click(_table(_links(window), "Links"), "Aeolus")
    assert window.crumb_names()[-1] == "Aeolus"


# -- a region's lists, each naming a character --


def _neighbour(saga: Saga, neighbour_id: str) -> Neighbour:
    found = saga.neighbour(neighbour_id)
    assert found is not None
    return found


def _with_leandro_listed() -> Saga:
    """everything_saga, Leandro on the coven's roster, a master of the
    Studium, a citizen of Soest and in its weavers' guild, and Severinus
    invited into the Keep's Aegis."""
    saga = everything_saga()
    leandro = saga.character("mag1")
    _neighbour(saga, "coven").details["roster"] = [
        {"who": memberships.who_of(leandro), "role": "Envoy"}
    ]
    _neighbour(saga, "studium").details["masters"].append(
        {"name": "", "licence": "Doctor", "faculty": "Arts", "who": "mag1"}
    )
    soest = _neighbour(saga, "soest")
    soest.details["citizens"] = [{"character_id": "mag1"}]
    soest.details["guild_members"] = [
        {"character_id": "mag1", "guild": "Weavers", "rank": "master"}
    ]
    keep = saga.covenant("cov1")
    assert keep is not None
    keep.aegis_invited = [AegisInvitation("mag_sketch", "mag1")]
    return saga


@pytest.mark.parametrize(
    ("open_page", "title", "name"),
    [
        (lambda w: w.open_neighbour("coven"), "Members", "Leandro"),
        (lambda w: w.open_neighbour("studium"), "Masters", "Leandro"),
        (lambda w: w.open_neighbour("soest"), "Citizens", "Leandro"),
        (lambda w: w.open_neighbour("soest"), "Members from the Saga", "Leandro"),
        (lambda w: w.open_covenant("cov1"), "Invited", "Severinus"),
    ],
    ids=["faction", "university", "citizens", "guild", "aegis"],
)
def test_open_and_double_click_on_a_region_list(
    app: QApplication,
    open_page: Callable[[MainWindow], object],
    title: str,
    name: str,
) -> None:
    window = _window(_with_leandro_listed())
    open_page(window)
    QApplication.processEvents()
    chapter = _holding(window, title)
    _choose(_table(chapter, title), name)
    click(section_buttons(chapter, title)["Open"])
    assert window.crumb_names()[-1] == name
    window.back()
    QApplication.processEvents()
    _double_click(_table(_holding(window, title), title), name)
    assert window.crumb_names()[-1] == name


# -- a Tribunal package's lists, each naming a magus --


def _with_packages_naming_leandro() -> Saga:
    """everything_saga, a Grand Tribunal with Leandro a delegate, and
    Leandro with credit at the Rhine's library."""
    saga = everything_saga()
    saga.tribunals.append(
        Tribunal(
            id="grand",
            name="Grand Tribunal",
            package="grand",
            package_data={
                "grand": {
                    "delegates": [
                        {"id": "d1", "name": "Leandro", "character_id": "mag1"}
                    ]
                }
            },
        )
    )
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    rhine.package_data["rhine"]["library_credit"] = [{"magus_id": "mag1"}]
    return saga


@pytest.mark.parametrize(
    ("tribunal_id", "title"),
    [
        ("alps", "Ostracism"),
        ("thebes", "Tokens and Shards"),
        ("transylvania", "The Five Covenants"),
        ("grand", "Delegates"),
    ],
    ids=["alps", "theban", "transylvania", "grand"],
)
def test_open_and_double_click_on_a_tribunal_package_list(
    app: QApplication, tribunal_id: str, title: str
) -> None:
    window = _window(_with_packages_naming_leandro())
    window.open_tribunal(tribunal_id)
    QApplication.processEvents()
    chapter = _holding(window, title)
    _choose(_table(chapter, title), "Leandro")
    click(section_buttons(chapter, title)["Open"])
    assert window.crumb_names()[-1] == "Leandro"
    window.back()
    QApplication.processEvents()
    _double_click(_table(_holding(window, title), title), "Leandro")
    assert window.crumb_names()[-1] == "Leandro"


def _ledger_entry(window: MainWindow, title: str) -> tuple[QWidget, LedgerRow]:
    """The chapter holding the ruled-off list `title`, and its first entry."""
    codex = _codex(window)
    for name in codex.chapters():
        chapter = _chapter(window, name)
        try:
            rows = _section(chapter, title).findChildren(LedgerRow)
        except AssertionError:
            continue
        if rows:
            return chapter, rows[0]
    raise AssertionError(f"No {title} entries on the page")


def test_open_and_double_click_on_the_library_s_credit(app: QApplication) -> None:
    window = _window(_with_packages_naming_leandro())
    window.open_tribunal("rhine")
    QApplication.processEvents()
    chapter, entry = _ledger_entry(window, "Credit")
    QTest.mouseClick(entry, Qt.MouseButton.LeftButton)
    click(section_buttons(chapter, "Credit")["Open"])
    assert window.crumb_names()[-1] == "Leandro"
    window.back()
    QApplication.processEvents()
    _, entry = _ledger_entry(window, "Credit")
    QTest.mouseClick(entry, Qt.MouseButton.LeftButton)
    QTest.mouseDClick(entry, Qt.MouseButton.LeftButton)
    assert window.crumb_names()[-1] == "Leandro"


def test_the_unnamed_row_opens_nothing(app: QApplication) -> None:
    window = _window(everything_saga())
    view = _table(_sketch(window), "Magi")
    _double_click(view, "2 more")
    assert window.crumb_names()[-1] == "Fengheld"


def test_a_list_naming_no_records_gets_no_open() -> None:
    more: list[editing.RowVerb] = [
        ("Give", "give", lambda row: Refuse("Give", "No."), lambda row: True)
    ]
    verbs, on_open = editing.opening(lambda command: None, None, more)
    assert (verbs, on_open) == (more, None)


def test_a_list_naming_records_gets_open_first_and_a_double_click() -> None:
    ran: list[object] = []
    verbs, on_open = editing.opening(ran.append, editing.record_at(lambda: [None]))
    assert [verb[0] for verb in verbs] == ["Open"]
    assert on_open is not None
    on_open(0)  # a row naming nothing opens nothing
    assert ran == []
