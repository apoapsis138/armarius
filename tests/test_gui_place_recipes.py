"""The desktop driver (place_driver.py) running a Place's recipe on a
fixture saga, offscreen: it opens the Place and saves a picture of it, and
a Trail that leads nowhere fails naming the step."""

from __future__ import annotations

import os
from dataclasses import replace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

from place_driver import _ARRANGEMENTS, SIZE, Desktop, open_place, picture_name
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication
from sagas import _sample_saga_with_covenant, place_saga

from ars_magica_manager import hosting, storage
from ars_magica_manager import index_locorum as il
from ars_magica_manager import place_recipes as pr
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui import window as w
from ars_magica_manager.models import Character

ABILITIES = ("Sagas", "Saga", "Character", "Abilities", "Abilities")


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _saga() -> str:
    saga = _sample_saga_with_covenant()
    storage.save_saga(saga)
    return saga.id


def test_a_recipe_opens_its_place_and_saves_a_picture(app, tmp_path):
    png = open_place(il.find(ABILITIES), _saga(), tmp_path)
    image = QImage(str(png))
    assert png.parent == tmp_path and not image.isNull()
    assert image.width() > 400 and image.height() > 200


def test_a_process_window_is_pictured_open(app, tmp_path):
    interests = il.find((*ABILITIES[:3], "Manage", "Interests"))
    png = open_place(interests, _saga(), tmp_path)
    image = QImage(str(png))
    assert not image.isNull() and image.width() > 200


def test_an_action_the_record_cant_take_fails_with_what_it_said(app, tmp_path):
    bargain = il.find((*ABILITIES[:3], "Deeds", "A Faerie Bargain"))
    with pytest.raises(pr.RecipeFailed) as failed:
        open_place(bargain, _saga(), tmp_path)
    assert "Run the action 'faerie_bargain' failed" in str(failed.value)
    assert "Ars Fabulosa" in str(failed.value)  # What the app told.
    assert not list(tmp_path.glob("*.png"))


def test_a_place_only_a_later_record_has_opens_on_that_record(app, tmp_path):
    saga = _sample_saga_with_covenant()
    grog = Character(id="grog1", name="Gunnar", type="grog", covenant_id="cov1")
    saga.characters.insert(0, grog)
    storage.save_saga(saga)
    magic = il.find((*ABILITIES[:3], "Hermetic Magic"), il.TAB)
    assert not QImage(str(open_place(magic, saga.id, tmp_path))).isNull()


def test_a_tradition_with_the_same_tab_title_does_not_stand_in_for_the_target(
    app, tmp_path
):
    saga = _sample_saga_with_covenant()
    saga.characters[0].traditions = ["trad_hunters"]
    storage.save_saga(saga)
    fectores = _place(il.SECTION, "section-trad-trad_hermetic_fectores")
    with pytest.raises(pr.RecipeFailed, match="No follower for"):
        open_place(fectores, saga.id, tmp_path)
    assert not list(tmp_path.glob("*.png"))


def test_places_that_share_a_trail_get_pictures_of_their_own():
    tab = il.find((*ABILITIES[:3], "Ars Fabulosa"), il.TAB)
    dialog = replace(
        il.find((*ABILITIES[:3], "Deeds", "Ars Fabulosa")), trail=tab.trail
    )
    assert picture_name(tab) != picture_name(dialog)


def test_sagas_saga_and_help_have_distinct_picture_names():
    trails = (("Sagas",), ("Sagas", "Saga"), ("Help",))
    names = {picture_name(il.find(trail, il.PAGE)) for trail in trails}
    assert len(names) == len(trails)


def test_a_page_with_no_record_of_its_own_opens(app, tmp_path):
    seasons = il.find(("Sagas", "Saga", "Seasons"), il.PAGE)
    assert not QImage(str(open_place(seasons, _saga(), tmp_path))).isNull()


def test_a_covenant_tab_opens_on_the_covenant(app, tmp_path):
    treasury = il.find(("Sagas", "Saga", "Covenant", "Treasury"), il.TAB)
    assert not QImage(str(open_place(treasury, _saga(), tmp_path))).isNull()


def test_a_section_is_sought_on_every_tab_of_its_page(app, tmp_path):
    vis = il.find(
        ("Sagas", "Saga", "Covenant", "Possessions (Inventory)", "Raw Vis Stores")
    )
    assert not QImage(str(open_place(vis, _saga(), tmp_path))).isNull()


def test_a_place_only_the_tabletop_preview_shows_opens(app, tmp_path):
    chronicle = il.find(("Sagas", "Saga", "Chronicle"), il.TAB)
    assert not QImage(str(open_place(chronicle, _saga(), tmp_path))).isNull()


def test_region_by_place_leaves_the_neighbour_groups_available(app, tmp_path):
    saga = place_saga()
    storage.save_saga(saga)
    land = _place(il.SECTION, "section-region-by-place")
    lords = _place(il.SECTION, "section-region-lords")
    land_picture = open_place(land, saga.id, tmp_path)
    lords_picture = open_place(lords, saga.id, tmp_path)
    assert land_picture.is_file() and lords_picture.is_file()


ONE_OF_EACH = (
    (il.TAB, "character/Folk Witch Magic"),
    (il.TAB, "character/The Enigma"),
    (il.SECTION, "section-trad-trad_hermetic_fectores"),
    (il.SECTION, "section-lib-books"),
    (il.SECTION, "section-lib-subjects"),
    (il.SECTION, "section-trib-treasury"),
    (il.SECTION, "section-conflict-battles"),
    (il.SECTION, "section-conflicts-info"),
    (il.SECTION, "section-stories"),
    (il.SECTION, "section-world-turns"),
    (il.SECTION, "section-known-secrets"),
    (il.TAB, "character/Rune Magic"),
    (il.SECTION, "section-teff-trad_vitkir"),
    (il.DIALOG, "recovery-roll"),
    (il.TAB, "familiar/Bond Powers"),
    (il.SECTION, "section-fam-health"),
    (il.TAB, "creature/Powers & Vis"),
    (il.SECTION, "section-cr-attacks"),
    (il.TAB, "neighbour/Tomb"),
    (il.TAB, "tribunal/Docket"),
    (il.DIALOG, "hold-tribunal"),
    (il.PAGE, "fight"),
    (il.DIALOG, "combat-options"),
    (il.DIALOG, "group-morale"),
    (il.PAGE, "siege"),
    (il.DIALOG, "siege-actions"),
    (il.DIALOG, "import-data"),
    (il.DIALOG, "import-spells"),
    (il.DIALOG, "import-pack"),
    (il.PAGE, "session"),
    (il.DIALOG, "scenes"),
    (il.DIALOG, "host-remote-seats"),
    (il.DIALOG, "remote-seats-list"),
    (il.DIALOG, "advance-unplanned"),
    (il.DIALOG, "grog-pension"),
    (il.DIALOG, "grog-templates"),
    (il.DIALOG, "spell-effects"),
    (il.DIALOG, "issue-invite"),
    (il.DIALOG, "wars-end"),
    (il.DIALOG, "handouts"),
    (il.DIALOG, "entered-dice"),
)


def _place(kind: str, key: str) -> il.Place:
    found = [p for p in il.PLACES if p.kind == kind and p.key == key]
    if not found:
        pytest.fail(f"no {kind} Place {key!r} in the Index Locorum")
    return found[0]


@pytest.mark.parametrize(("kind", "key"), ONE_OF_EACH, ids=[k for _, k in ONE_OF_EACH])
def test_one_place_of_each_kind_opens_on_the_fixture_saga(app, tmp_path, kind, key):
    saga = place_saga()
    storage.save_saga(saga)
    saved = storage.saga_path(saga.id)
    before = saved.read_bytes()
    png = open_place(_place(kind, key), saga.id, tmp_path)
    image = QImage(str(png))
    assert image.width() > 120 and image.height() > 100
    if kind == il.DIALOG:
        assert (image.width(), image.height()) != SIZE
        sample = image.scaled(32, 24)
        assert len({sample.pixel(x, y) for x in range(32) for y in range(24)}) > 1
    assert saved.read_bytes() == before


def _desktop(tmp_path: Path) -> Desktop:
    window = w.MainWindow(saga_ids=[_saga()])
    window.show()
    return Desktop(window, tmp_path / "picture.png")


def test_a_step_on_the_way_to_its_window_neither_hosts_nor_skips_checks(
    app, tmp_path, monkeypatch
):
    started: list[object] = []
    monkeypatch.setattr(hosting.HOST, "start", started.append)
    desktop = _desktop(tmp_path)
    with desktop, pytest.raises(pr.NotFound) as gone:
        desktop.open_record(w.SAGA)
        desktop.run_action("host_saga", window="nowhere")
    assert started == []
    assert "refused" in str(gone.value)


def test_advancing_to_a_window_that_never_comes_backs_nothing_up(
    app, tmp_path, monkeypatch
):
    backups: list[object] = []
    monkeypatch.setattr(storage, "backup_saga", backups.append)
    desktop = _desktop(tmp_path)
    with desktop, pytest.raises(pr.NotFound):
        desktop.open_record(w.SAGA)
        desktop.advance_season("nowhere")
    assert backups == []


def test_hosting_tabs_switched_off_fail_saying_so(app, tmp_path):
    desktop = _desktop(tmp_path)
    with desktop, pytest.raises(pr.NotFound) as gone:
        desktop.open_record(w.SAGA)
        desktop.open_hosting()
        desktop.surface.tabs.setEnabled(False)
        desktop.open_tab("Seats")
    assert "switched off" in str(gone.value)


def test_a_label_two_buttons_share_needs_its_section(app, tmp_path):
    desktop = _desktop(tmp_path)
    with desktop, pytest.raises(pr.NotFound) as gone:
        desktop.open_record(w.CHARACTER)
        desktop.open_tab("Description")
        desktop.press("Add")
    assert "buttons 'Add'" in str(gone.value)


def test_every_arranged_recipe_has_a_driver_handler():
    assert pr.ARRANGED == set(_ARRANGEMENTS)


def test_a_trail_that_leads_nowhere_fails_naming_the_step(app, tmp_path):
    tab = il.find(ABILITIES[:-1], il.TAB)
    gone = replace(tab, trail=(*ABILITIES[:3], "Gone"), key="character/Gone")
    with pytest.raises(pr.RecipeFailed) as failed:
        open_place(gone, _saga(), tmp_path)
    words = str(failed.value)
    assert "Open the tab 'Gone' failed on Sagas › Saga › Character › Gone" in words
    assert "Abilities" in words  # The tabs it found instead.
    assert not list(tmp_path.glob("*.png"))
