"""What a New action made (forms/menu_refresh.py): the record listed since
the desktop last looked, so its page can be opened. No UI library."""

from __future__ import annotations

from sagas import _sample_saga_with_covenant

from ars_magica_manager.forms import menu_refresh
from ars_magica_manager.models import Familiar


def test_the_record_made_since_is_the_last_new_one() -> None:
    saga = _sample_saga_with_covenant()
    before = set(menu_refresh.listed(saga, "familiars"))
    assert menu_refresh.made_since(saga, "familiars", before) is None
    saga.familiars.append(Familiar(id="fam1", character_id="char1", name="Grey"))
    saga.familiars.append(Familiar(id="fam2", character_id="char1", name="Ash"))
    assert menu_refresh.made_since(saga, "familiars", before) == "fam2"


def test_each_kind_a_new_action_makes_is_listed() -> None:
    saga = _sample_saga_with_covenant()
    for kind in (
        "covenants",
        "tribunals",
        "neighbours",
        "creatures",
        "characters",
        "laboratories",
        "familiars",
    ):
        assert isinstance(menu_refresh.listed(saga, kind), list), kind
    assert menu_refresh.listed(saga, "covenants") == [c.id for c in saga.covenants]
