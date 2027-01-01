"""Which ids a character is found to hold (`catalog.holdings`)."""

from __future__ import annotations

from typing import Any

import pytest

from armarius.catalog import (
    FIELD_ROLES,
    catalog_ids,
    held_by,
    holdings,
    load_definitive_edition,
)
from armarius.records import (
    Character,
    Kept,
    PersonalityTrait,
    SagaSource,
    SourceEntry,
)

PROBE_TRAIT = PersonalityTrait(name="probe:x", score=1)


@pytest.mark.parametrize(
    ("record", "name", "held"),
    [
        (Character, "covenant_id", {"covenant_id": "probe:x"}),
        (PersonalityTrait, "name", {"personality_traits": (PROBE_TRAIT,)}),
    ],
)
def test_a_newly_classified_record_field_is_held_without_naming_it(
    monkeypatch: pytest.MonkeyPatch,
    record: type[Kept],
    name: str,
    held: dict[str, Any],
) -> None:
    roles = {**FIELD_ROLES[record], name: "entry_id"}
    monkeypatch.setattr(holdings, "FIELD_ROLES", {**FIELD_ROLES, record: roles})
    character = Character(id="c", name="Alys", **held)
    entry = SourceEntry(id="probe:x", entry="{}")
    source = SagaSource(
        id="s",
        prefix="probe",
        title="Probe",
        abbreviation="P",
        in_play=True,
        entries=(entry,),
    )
    assert "probe:x" in [entry_id for _, entry_id in catalog_ids(character)]
    assert held_by(character, source, load_definitive_edition()) == (entry,)
