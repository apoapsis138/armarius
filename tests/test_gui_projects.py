"""The desktop covenant's Hermetic Works chapter: on every covenant,
between Covenfolk and Laboratories (after a Sketch's Sketch); its Aegis of the Hearth with Edit Aegis and Cast, those
invited into it with Invite and Revoke, then its Hermetic Projects (begun with Begin Project, in the Seasons chapter's
Undertakings); the tower's facts, its works and craft devices as ledger
entries, and Stress Check and Conjure Levels as the tower's buttons
(answered without showing the dialogs, gui_steps.answering)."""

from __future__ import annotations

import html
import os
import re

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fake_table import FakeTable
from gui_steps import answering, buttons, section_buttons
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QTableView
from test_aegis_invitations import _played
from test_cast_aegis import _saga as aegis_saga
from test_hermetic_projects import tower_saga
from test_menagerie import menagerie_saga

from ars_magica_manager import aegis_invites, at_table, seat, staged_projects, storage
from ars_magica_manager.forms import cast_ritual
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.covenant import CovenantPage
from ars_magica_manager.gui.forms import ConfirmDialog, FieldsDialog
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.hermetic_works import INVITE, INVITED_TITLE, REVOKE
from ars_magica_manager.hermetic_works import TITLE as WORKS
from ars_magica_manager.models import (
    SKETCH,
    AegisInvitation,
    Character,
    HermeticProject,
)


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _window(with_project: bool = True) -> tuple[MainWindow, str]:
    saga = tower_saga()
    if not with_project:
        saga.covenants[0].hermetic_projects = []
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_covenant("dam")
    return window, saga.id


def _page(window: MainWindow, chapter: str) -> CovenantPage:
    page = window.page()
    assert isinstance(page, CovenantPage)
    page.codex.open_chapter(chapter)
    return page


def _words(widget) -> str:
    return "\n".join(
        html.unescape(re.sub(r"<[^>]+>", "", label.text()))
        for label in widget.findChildren(QLabel)
    )


FULL_ORDER = ["Covenfolk", WORKS, "Laboratories"]


def _around_works(chapters: list[str]) -> list[str]:
    at = chapters.index(WORKS)
    return chapters[at - 1 : at + 2]


def test_the_chapter_sits_between_covenfolk_and_laboratories_before_any_project(
    app,
):
    window, saga_id = _window(with_project=False)
    page = _page(window, "Overview")
    assert _around_works(page.chapters()) == FULL_ORDER
    assert "Begin Project" not in section_buttons(page, "The Covenant")
    page = _page(window, WORKS)
    words = _words(page.codex.chapter(page.codex.chapters().index(WORKS)))
    assert "Aegis of the Hearth" in words and "Hermetic Projects (0)" in words
    # Begin Project is one of the Seasons chapter's Undertakings.
    page = _page(window, "Seasons")
    (begin,) = buttons(page, "Begin Project")
    asked = answering(window, {"name": "The Spire"})
    begin.click()
    assert [type(d) for d in asked] == [FieldsDialog]
    assert [
        p.name for p in storage.load_saga(saga_id).covenants[0].hermetic_projects
    ] == ["The Spire"]
    assert _around_works(window.page().chapters()) == FULL_ORDER  # type: ignore[union-attr]


def test_a_sketch_covenant_has_the_chapter_after_its_sketch(app):
    saga = tower_saga()
    saga.covenants[0].detail = SKETCH
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_covenant("dam")
    assert window.page().chapters()[:2] == ["Sketch", WORKS]  # type: ignore[union-attr]


def _aegis_window() -> tuple[MainWindow, str]:
    saga, _ = aegis_saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_covenant("c")
    return window, saga.id


def test_the_aegis_section_and_its_buttons(app):
    window, _ = _aegis_window()
    page = _page(window, WORKS)
    assert list(section_buttons(page, "Aegis of the Hearth")) == ["Edit Aegis", "Cast"]


def test_a_seat_that_may_only_read_sees_the_aegis_without_its_buttons(
    app, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(seat, "read_only", lambda part="": True)
    window, _ = _aegis_window()
    page = _page(window, WORKS)
    chapter = page.codex.chapter(page.codex.chapters().index(WORKS))
    assert "Aegis of the Hearth" in _words(chapter)
    shown = {b.text().strip() for b in chapter.findChildren(QPushButton)}
    assert not shown & {"Edit Aegis", "Cast"}


def test_edit_aegis_from_the_desktop(app):
    window, saga_id = _aegis_window()
    page = _page(window, WORKS)
    asked = answering(
        window,
        {
            "aegis_of_the_hearth": 25,
            "aegis_penetration": 5,
            "aegis_cast_season": "Spring",
            "aegis_cast_year": 1221,
        },
    )
    section_buttons(page, "Aegis of the Hearth")["Edit Aegis"].click()
    assert [d.windowTitle() for d in asked] == ["Edit Aegis"]
    covenant = storage.load_saga(saga_id).covenant("c")
    assert covenant is not None
    assert (covenant.aegis_of_the_hearth, covenant.aegis_cast_year) == (25, 1221)


def test_cast_opens_cast_a_ritual_with_the_aegis_chosen(app):
    window, _ = _aegis_window()
    page = _page(window, WORKS)
    asked = answering(window, None)
    section_buttons(page, "Aegis of the Hearth")["Cast"].click()
    assert [d.windowTitle() for d in asked] == [cast_ritual.TITLE]


def _invited_window(invited: bool) -> tuple[MainWindow, str]:
    saga, _ = aegis_saga()
    saga.characters.append(Character(id="v", name="Viator", type="companion"))
    keep = saga.covenants[0]
    keep.aegis_of_the_hearth, keep.aegis_participant_ids = 20, ["m"]
    keep.aegis_invited = [AegisInvitation("v", "m")] if invited else []
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_covenant("c")
    return window, saga.id


def test_invite_from_the_desktop(app):
    window, saga_id = _invited_window(invited=False)
    page = _page(window, WORKS)
    invited = section_buttons(page, INVITED_TITLE)
    assert list(invited) == [INVITE, REVOKE, "Open"]
    asked = answering(window, {"invited": "v", "giver": "m"})
    invited[INVITE].click()
    assert [d.windowTitle() for d in asked] == [INVITE]
    covenant = storage.load_saga(saga_id).covenant("c")
    assert covenant is not None
    assert covenant.aegis_invited == [AegisInvitation("v", "m")]


def test_revoke_from_the_desktop(app):
    window, saga_id = _invited_window(invited=True)
    page = _page(window, WORKS)
    invited = section_buttons(page, INVITED_TITLE)
    holder = invited[REVOKE].parentWidget()
    section = holder.parentWidget() if holder is not None else None
    view = section.findChild(QTableView) if section is not None else None
    assert view is not None
    view.selectRow(0)
    asked = answering(window, True)
    section_buttons(page, INVITED_TITLE)[REVOKE].click()
    assert isinstance(asked[0], ConfirmDialog) and "Viator" in asked[0].question
    covenant = storage.load_saga(saga_id).covenant("c")
    assert covenant is not None and covenant.aegis_invited == []


def test_a_seat_that_may_only_read_sees_no_invite_or_revoke(
    app, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(seat, "read_only", lambda part="": True)
    window, _ = _invited_window(invited=True)
    page = _page(window, WORKS)
    chapter = page.codex.chapter(page.codex.chapters().index(WORKS))
    assert "Invited" in _words(chapter)
    shown = {b.text().strip() for b in chapter.findChildren(QPushButton)}
    assert not shown & {INVITE, REVOKE}


def _player_window(invited: bool, plays_a_participant: bool = True) -> MainWindow:
    """The covenant's Hermetic Works with Pia seated, who plays Custos (m)
    without covenant rights; Altera (n) is a participating magus too, and
    Custos one only if `plays_a_participant`."""
    saga, _ = aegis_saga()
    saga.characters.append(Character(id="v", name="Viator", type="companion"))
    keep = saga.covenants[0]
    player = _played(saga)
    keep.aegis_of_the_hearth = 20
    keep.aegis_participant_ids = ["m", "n"] if plays_a_participant else ["n"]
    keep.aegis_invited = [AegisInvitation("v", "n")] if invited else []
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_covenant("c")
    window.sit_as(player)
    return window


def test_a_player_invites_as_their_own_magus_from_the_covenant_page(app):
    window = _player_window(invited=False)
    page = _page(window, WORKS)
    assert list(section_buttons(page, INVITED_TITLE)) == [INVITE, REVOKE, "Open"]
    assert not _shown(page) & {"Edit Aegis", "Cast"}
    asked = answering(window, {"invited": "v", "giver": "m"})
    section_buttons(page, INVITED_TITLE)[INVITE].click()
    assert [d.windowTitle() for d in asked] == [INVITE]
    covenant = storage.load_saga(window.saga.id).covenant("c")  # type: ignore[union-attr]
    assert covenant is not None
    assert covenant.aegis_invited == [AegisInvitation("v", "m")]


def test_a_player_revokes_another_magus_token_from_the_covenant_page(app):
    window = _player_window(invited=True)
    page = _page(window, WORKS)
    invited = section_buttons(page, INVITED_TITLE)
    holder = invited[REVOKE].parentWidget()
    section = holder.parentWidget() if holder is not None else None
    view = section.findChild(QTableView) if section is not None else None
    assert view is not None
    view.selectRow(0)
    asked = answering(window, True)
    section_buttons(page, INVITED_TITLE)[REVOKE].click()
    assert isinstance(asked[0], ConfirmDialog)
    covenant = storage.load_saga(window.saga.id).covenant("c")  # type: ignore[union-attr]
    assert covenant is not None and covenant.aegis_invited == []


@pytest.fixture
def seated_table(monkeypatch: pytest.MonkeyPatch) -> FakeTable:
    """A FakeTable as a joined game's seat, whatever the window draws."""
    table = FakeTable()
    monkeypatch.setattr(at_table, "seat", lambda: table)
    return table


def test_a_player_at_a_remote_seat_invites_by_asking_the_host(app, seated_table):
    window = _player_window(invited=False)
    page = _page(window, WORKS)
    asked = answering(window, {"invited": "v", "giver": "m"})
    section_buttons(page, INVITED_TITLE)[INVITE].click()
    assert [d.windowTitle() for d in asked] == [INVITE]
    assert seated_table.aegis_calls == [
        aegis_invites.AegisCall(aegis_invites.INVITE, "c", "v", "m")
    ]
    # The host makes the change; the seat's own copy isn't written.
    covenant = storage.load_saga(window.saga.id).covenant("c")  # type: ignore[union-attr]
    assert covenant is not None and covenant.aegis_invited == []


def test_a_player_whose_magus_took_no_part_sees_no_invite_or_revoke(app):
    window = _player_window(invited=True, plays_a_participant=False)
    assert not _shown(_page(window, WORKS)) & {INVITE, REVOKE}


def _shown(page: CovenantPage) -> set[str]:
    """The words on the Hermetic Works chapter's buttons."""
    chapter = page.codex.chapter(page.codex.chapters().index(WORKS))
    return {b.text().strip() for b in chapter.findChildren(QPushButton)}


def test_the_tower_its_works_and_devices(app):
    window, _ = _window()
    page = _page(window, WORKS)
    chapter = page.codex.chapter(page.codex.chapters().index(WORKS))
    words = _words(chapter)
    assert "Hermetic Projects (1)" in words
    assert "280 ft (14 levels)" in words
    assert "Works (3)" in words and "Craft Devices (+2, at most +6)" in words
    buttons = section_buttons(page, "The Schattenbach Spire: Great Tower")
    assert list(buttons) == ["Edit Project", "Stress Check", "Conjure Levels"]


def test_a_stress_check_from_the_desktop_is_kept_in_the_works(app):
    window, saga_id = _window()
    page = _page(window, WORKS)
    asked = answering(window, {"severity": -1})
    section_buttons(page, "The Schattenbach Spire: Great Tower")["Stress Check"].click()
    assert [type(d) for d in asked] == [FieldsDialog]
    project = storage.load_saga(saga_id).covenants[0].hermetic_projects[0]
    assert project.works[-1].kind == "stress"


def test_a_menagerie_its_beasts_and_breedings(app):
    """A Menagerie shown: its facts, its beasts as ledger entries with Tame
    a Beast beside Add, Edit and Delete, and its breedings (HP pp.
    119-142)."""
    saga = menagerie_saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_covenant("dam")
    page = _page(window, WORKS)
    chapter = page.codex.chapter(page.codex.chapters().index(WORKS))
    words = _words(chapter)
    assert "Beasts (8, in 5 rows)" in words and "Breedings (0)" in words
    assert "Ol Thomae (Animal Handling 4), Lech" in words
    buttons = [b.text().strip() for b in chapter.findChildren(QPushButton)]
    assert "Tame a Beast" in buttons and "Show Project" in buttons


def test_a_staged_project_its_stages_and_its_kinds_buttons(app):
    saga = tower_saga()
    covenant = saga.covenants[0]
    covenant.hermetic_projects.insert(
        0,
        HermeticProject(
            id="hearth",
            name="Vulcan's Hearth",
            kind="Burning City",
            stages=staged_projects.seed("Burning City"),
        ),
    )
    covenant.project_shown = "hearth"
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_covenant("dam")
    page = _page(window, WORKS)
    chapter = page.codex.chapter(page.codex.chapters().index(WORKS))
    words = _words(chapter)
    assert "Vulcan's Hearth: Burning City" in words
    assert "Stages (8)" in words and "Find a volcano" in words
    assert "Warning Bell" in section_buttons(page, "Vulcan's Hearth: Burning City")
