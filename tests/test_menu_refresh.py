"""What a New action made (forms/menu_refresh.py): the record listed since
the desktop last looked, so its page can be opened. No UI library."""

from __future__ import annotations

from sagas import _sample_saga_with_covenant

from ars_magica_manager.forms import menu_refresh
from ars_magica_manager.forms.more import registry
from ars_magica_manager.models import Familiar


def test_the_record_made_since_is_the_last_new_one() -> None:
    saga = _sample_saga_with_covenant()
    before = set(menu_refresh.listed(saga, "familiars"))
    assert menu_refresh.made_since(saga, "familiars", before) is None
    saga.familiars.append(Familiar(id="fam1", character_id="char1", name="Grey"))
    saga.familiars.append(Familiar(id="fam2", character_id="char1", name="Ash"))
    assert menu_refresh.made_since(saga, "familiars", before) == "fam2"


def test_each_kind_a_new_action_makes_is_listed_from_the_saga() -> None:
    saga = _sample_saga_with_covenant()
    saga.familiars.append(Familiar(id="fam1", character_id="char1", name="Grey"))
    made = {r.made for r in registry.REFRESH.values() if r.made is not None}
    assert made, "no New action in the registry"
    for kind in made:
        # Each kind names the saga's own list of that record.
        assert menu_refresh.listed(saga, kind) == [
            record.id for record in getattr(saga, kind)
        ], kind
