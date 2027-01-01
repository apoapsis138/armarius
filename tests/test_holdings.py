"""Which ids a character is found to hold (`catalog.holdings`)."""

from __future__ import annotations

import pytest

from armarius.catalog import FIELD_ROLES, catalog_ids, holdings
from armarius.records import Character


def test_a_newly_classified_record_field_is_held_without_naming_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    roles = {**FIELD_ROLES[Character], "covenant_id": "entry_id"}
    monkeypatch.setattr(holdings, "FIELD_ROLES", {**FIELD_ROLES, Character: roles})
    character = Character(id="c", name="Alys", covenant_id="probe:place_x")
    assert "probe:place_x" in [entry_id for _, entry_id in catalog_ids(character)]
