"""The corrected magi offer: a saga holding a magus a content pack
generated before the packs built them by the creation rules is offered
the corrected one, once."""

from __future__ import annotations

from dataclasses import asdict

import pytest

from ars_magica_manager import corrected_magi, packs, transfer
from ars_magica_manager.models import Saga

RHINE_FILE = packs.SHIPPED_DIR / "rhine.amm.json"
RHINE_TITLE = "Guardians of the Forests: The Rhine Tribunal"


@pytest.fixture(scope="module")
def rhine_data():
    return transfer.read(RHINE_FILE)


def _saga(rhine_data, *old: str) -> Saga:
    """A saga with the Rhine pack imported, `old` magi as the packs built
    them before: no creation records, other scores (here, no Arts)."""
    saga = Saga(id="s", name="Saga")
    transfer.apply(saga, transfer.plan_import(saga, rhine_data))
    for character in saga.characters:
        if character.name in old:
            character.creation_xp = []
            character.arts = {}
    return saga


def test_a_saga_holding_old_generated_magi_is_offered_them_by_book(rhine_data):
    saga = _saga(rhine_data, "Murion", "Caprea")
    offered = corrected_magi.offered(saga)
    assert sorted(o.character.name for o in offered) == ["Caprea", "Murion"]
    assert {o.book for o in offered} == {RHINE_TITLE}


def test_a_magus_already_corrected_or_from_a_printed_block_is_not_offered(
    rhine_data,
):
    saga = _saga(rhine_data)
    assert corrected_magi.offered(saga) == []


def test_an_answered_offer_is_not_made_again(rhine_data):
    saga = _saga(rhine_data, "Murion")
    corrected_magi.decline(saga)
    assert saga.corrected_magi_answered == corrected_magi.OFFER
    assert corrected_magi.offered(saga) == []


def test_replacing_keeps_the_magus_s_place_and_the_old_copy_aside(rhine_data):
    saga = _saga(rhine_data, "Murion", "Caprea")
    murion = next(c for c in saga.characters if c.name == "Murion")
    old_id, covenant = murion.id, murion.covenant_id
    count = len(saga.characters)
    chosen = [o for o in corrected_magi.offered(saga) if o.character is murion]
    corrected_magi.replace(saga, chosen)
    assert murion.id == old_id and murion.covenant_id == covenant
    assert murion.creation_xp and murion.arts
    kept = next(c for c in saga.characters if c.name == "Murion (before correction)")
    assert kept.id != old_id and not kept.arts and not kept.creation_xp
    assert kept.covenant_id is None and not kept.background.player_ids
    assert not kept.hermetic.held_sigils
    assert len(saga.characters) == count + 1
    caprea = next(c for c in saga.characters if c.name == "Caprea")
    assert not caprea.creation_xp, "an unticked magus keeps the copy they have"


def test_converting_some_leaves_the_rest_offered(rhine_data):
    saga = _saga(rhine_data, "Murion", "Caprea")
    murion = [o for o in corrected_magi.offered(saga) if o.character.name == "Murion"]
    corrected_magi.replace(saga, murion)
    assert saga.corrected_magi_answered == 0
    assert [o.character.name for o in corrected_magi.offered(saga)] == ["Caprea"]


def test_converting_every_one_answers_the_offer(rhine_data):
    saga = _saga(rhine_data, "Murion", "Caprea")
    corrected_magi.replace(saga, corrected_magi.offered(saga))
    assert saga.corrected_magi_answered == corrected_magi.OFFER


def test_a_conversion_that_fails_changes_no_one(rhine_data):
    saga = _saga(rhine_data, "Murion", "Caprea")
    offered = corrected_magi.offered(saga)
    offered[-1].character.name = "No such magus"
    before = asdict(saga)
    with pytest.raises(ValueError):
        corrected_magi.replace(saga, offered)
    assert asdict(saga) == before


def test_opening_again_reads_no_pack(rhine_data, monkeypatch):
    saga = _saga(rhine_data, "Murion")
    corrected_magi.offered(saga)
    monkeypatch.setattr(
        transfer, "read", lambda *_: pytest.fail("a pack was read again")
    )
    assert [o.character.name for o in corrected_magi.offered(saga)] == ["Murion"]
