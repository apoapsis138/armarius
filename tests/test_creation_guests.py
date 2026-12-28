"""Guest of House Criamon In Play (DE p. 84), and a House in a Content pack that
gives what makes someone of another House."""

from __future__ import annotations

from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, made_up_pack, taken_as, value_of, writer_on
from creation_kit import (
    MAKING,
    checks_of,
    edit,
    held,
    picked,
    saga_at,
    send,
)

from armarius.catalog import Ability, CatalogError, load_definitive_edition
from armarius.commands import Applied, ChooseHouse, Desk
from armarius.records import AbilityXp
from armarius.rules import NO_AURA, RuleContext, ability_access

GUEST = "vf_guest_of_house_criamon"
FLAW = "vf_sent_away"
OFFERED = {
    "picks": [
        {"key": "gift", "name": "Gift", "options": [{"id": GUEST}, {"id": "vf_quiet"}]}
    ]
}
REQUIRED = {
    "flaws": [{"key": "gift", "name": "Gift", "entry": {"id": FLAW}, "size": "minor"}]
}
SENT_AWAY = {
    "id": FLAW,
    "kind": "flaw",
    "name": "Sent Away",
    "size": "minor",
    "category": "hermetic",
    "blanks": [
        {
            "name": "thing",
            "kind": "house",
            "leaves_out": ["house_criamon"],
            "or_none": "None.",
        }
    ],
    "facts": [
        {
            "name": "created_as_another_house",
            "house": "house_criamon",
            "chosen": "thing",
        }
    ],
}


@pytest.mark.parametrize(
    ("origin", "ability", "reason"),
    [
        ("house_bjornaer", "ab_heartbeast", "anyone"),
        ("house_merinita", "ab_faerie_magic", "anyone"),
        # DE p. 165: Heartbeast is for House Bjornaer alone.
        ("house_merinita", "ab_heartbeast", "barred"),
        ("", "ab_heartbeast", "barred"),
    ],
)
def test_a_guest_in_play_goes_on_with_what_their_house_of_origin_taught(
    origin: str, ability: str, reason: str
):
    """DE p. 84, though only that House ever learns it otherwise."""
    catalog = load_definitive_edition()
    magus = replace(
        MAKING,
        type="magus",
        play_state="In Play",
        house="house_criamon",
        virtues_and_flaws=(taken_as(GUEST, origin),),
        abilities=(AbilityXp(id=ability, xp=5),),
    )
    context = RuleContext(saga=INFO, character=magus, place=NO_AURA, catalog=catalog)
    entry = catalog.get(ability)
    assert isinstance(entry, Ability)
    assert ability_access(context, entry, "in_play").reason == reason


@pytest.mark.parametrize(("grants", "gift"), [(OFFERED, GUEST), (REQUIRED, FLAW)])
def test_a_house_may_offer_or_require_what_makes_them_a_guest(
    tmp_path: Path, grants: dict[str, Any], gift: str
):
    """It is what the House gave, so its check is met and choosing the House
    again keeps the copy."""
    host = {"id": "house_hosts", "kind": "house", "name": "Hosts", "grants": grants}
    base = load_definitive_edition()
    catalog = made_up_pack(tmp_path / "hosts", host, SENT_AWAY, base=base)
    path = saga_at(tmp_path, strict=False)
    with writer_on(path, catalog=catalog) as writer:
        writer.admit("ana", "player")
        edit(writer, path, type="magus")
        picks = picked(("gift", gift, ""))
        choose = partial(send, writer, path, ChooseHouse, actor=Desk(), picks=picks)
        assert isinstance(choose(house="house_hosts"), Applied)
        before, _ = held(path)
        (copy,) = (t for t in before.virtues_and_flaws if t.id == gift)
        assert (before.house, value_of(copy)) == ("house_criamon", "house_hosts")
        (check,) = (c for c in checks_of(writer, path) if c.step == "House")
        assert (check.mark, check.words) == ("✔", "")

        again = choose(house="house_criamon", origin="house_hosts")
        assert isinstance(again, Applied)
        assert held(path)[0] == before

    # The House that gives it is the one they were created in, so names no other.
    origin = {"blank": "house of origin", "value": "house_tytalus"}
    named = {"entries": [{"id": GUEST, "choices": [origin]}]}
    with pytest.raises(CatalogError, match="names the House they were created in"):
        made_up_pack(tmp_path / "names", host | {"grants": named}, base=base)
