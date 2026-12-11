"""The desktop driver (place_driver.py) running a Place's recipe on a
fixture saga, offscreen: it opens the Place and saves a picture of it, and
a Trail that leads nowhere fails naming the step."""

from __future__ import annotations

import os
from dataclasses import replace

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from place_driver import open_place, picture_name
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication
from sagas import _sample_saga_with_covenant

from ars_magica_manager import index_locorum as il
from ars_magica_manager import place_recipes as pr
from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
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


def test_places_that_share_a_trail_get_pictures_of_their_own():
    tab = il.find((*ABILITIES[:3], "Ars Fabulosa"), il.TAB)
    dialog = replace(
        il.find((*ABILITIES[:3], "Deeds", "Ars Fabulosa")), trail=tab.trail
    )
    assert picture_name(tab) != picture_name(dialog)


def test_a_trail_that_leads_nowhere_fails_naming_the_step(app, tmp_path):
    tab = il.find(ABILITIES[:-1], il.TAB)
    gone = replace(tab, trail=(*ABILITIES[:3], "Gone"), key="character/Gone")
    with pytest.raises(pr.RecipeFailed) as failed:
        open_place(gone, _saga(), tmp_path)
    words = str(failed.value)
    assert "Open the tab 'Gone' failed on Sagas › Saga › Character › Gone" in words
    assert "Abilities" in words  # The tabs it found instead.
    assert not list(tmp_path.glob("*.png"))
