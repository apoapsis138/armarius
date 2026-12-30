"""An entry written as the same as another: what it is given as the catalog
loads, and which it refuses."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from conftest import made_up_pack, write_content_pack

from armarius.catalog import (
    CatalogError,
    VirtueOrFlaw,
    load_definitive_edition,
    load_pack,
)
from armarius.records import Character, Chosen, SagaDate, SagaInfo, TakenEntry
from armarius.rules import (
    NO_AURA,
    RuleContext,
    characteristic_total,
    check_requirements,
)

SAGA = SagaInfo(name="Durenmar", date=SagaDate(year=1220, month=3, day=1))
WORDS = {"blanks": [{"name": "thing", "kind": "characteristic"}]}
CHOSEN = {"total": "characteristic", "chosen": "thing", "amount": 1}


def _virtue(name: str, **more: Any) -> dict[str, Any]:
    head = {"id": f"mypack:{name}", "kind": "virtue", "name": name.title()}
    cited = {"book": "My House Rules", "page": 4, "verified": False}
    return {**head, **cited, "size": "minor", "category": "general", **more}


def _needs(entry: str) -> dict[str, Any]:
    condition = {"kind": "holds", "entry": entry, "least": 1}
    return {"requires": [{"condition": condition, "words": f"{entry} held."}]}


ELDER = _virtue(
    "elder",
    modifiers=[{"total": "soak", "amount": 2}],
    grants={"abilities": [{"id": "ab_awareness"}]},
    facts=[{"name": "opens", "target": "abtype_martial"}],
    handler="lowest_art_again",
    **_needs("vf_tough"),
    most_copies=2,
    most_alike=2,
)


def _loaded(folder: Path, *entries: dict[str, Any]) -> dict[str, VirtueOrFlaw]:
    pack = write_content_pack(folder, {"virtues.json": entries})
    catalog = load_pack(pack, base=load_definitive_edition())
    ids = [entry["id"] for entry in entries]
    return {
        entry_id: entry
        for entry_id in ids
        if isinstance(entry := catalog.get(entry_id), VirtueOrFlaw)
    }


def test_the_same_as_another_does_what_it_does_and_never_counts_as_it(
    tmp_path: Path,
) -> None:
    """Whichever of the two is written first, and who may hold it isn't copied."""
    twin = _virtue("twin", same_as="mypack:elder")
    needs = _virtue("needs", **_needs("mypack:elder"))
    found = _loaded(tmp_path, twin, ELDER, needs)
    twin_entry, elder = found["mypack:twin"], found["mypack:elder"]
    for name in ("modifiers", "grants", "facts", "handler"):
        assert getattr(twin_entry, name) == getattr(elder, name)
        assert getattr(twin_entry, name)
    assert (twin_entry.name, twin_entry.requires, twin_entry.most_copies) == (
        "Twin",
        (),
        1,
    )

    catalog = load_pack(tmp_path, base=load_definitive_edition())
    for held, lacking in (("twin", True), ("elder", False)):
        who = Character(
            id="ch",
            name="Bo",
            virtues_and_flaws=(
                TakenEntry(id=f"mypack:{held}", copy_id="a"),
                TakenEntry(id="mypack:needs", copy_id="b"),
            ),
        )
        context = RuleContext(saga=SAGA, character=who, place=NO_AURA, catalog=catalog)
        steps = [check.step for check in check_requirements(context)]
        assert ("What Needs requires" in steps) is lacking


def test_what_is_chosen_for_the_blank_of_the_twin_is_what_changes(
    tmp_path: Path,
) -> None:
    twin = _virtue("twin", same_as="mypack:other", **WORDS)
    _loaded(tmp_path, twin, _virtue("other", **WORDS, modifiers=[CHOSEN]))
    chosen = (Chosen(blank="thing", value="strength"),)
    held = TakenEntry(id="mypack:twin", choices=chosen)
    context = RuleContext(
        saga=SAGA,
        character=Character(id="ch", name="Bo", virtues_and_flaws=(held,)),
        place=NO_AURA,
        catalog=load_pack(tmp_path, base=load_definitive_edition()),
    )
    assert characteristic_total(context, "strength").total == 1
    assert characteristic_total(context, "stamina").total == 0


@pytest.mark.parametrize(
    ("twin", "other", "words"),
    [
        ({"same_as": "mypack:gone"}, {}, " names unknown VirtueOrFlaw 'mypack:gone'."),
        (
            {"same_as": "ab_awareness"},
            {},
            " names unknown VirtueOrFlaw 'ab_awareness'.",
        ),
        # A chain, a loop of two and one of itself.
        ({}, {"same_as": "vf_tough"}, " names 'mypack:other', which is itself the"),
        ({}, {"same_as": "mypack:twin"}, " names 'mypack:other', which is itself the"),
        ({"same_as": "mypack:twin"}, {}, " names 'mypack:twin', which is itself the"),
        (
            {"modifiers": [{"total": "soak", "amount": 1}]},
            {},
            ": it takes its modifiers from 'mypack:other', so it can't have its own.",
        ),
        (
            {},
            {**WORDS, "modifiers": [CHOSEN]},
            ": copied from 'mypack:other', modifiers.0.chosen: ",
        ),
        (
            {},
            {"creation_xp": {"xp": 5, "abilities": [{"id": "ab_awareness"}]}},
            " names 'mypack:other', whose creation_xp can't be copied.",
        ),
        (
            {"same_as": "vf_warped_by_magic"},
            {},
            " names 'vf_warped_by_magic', whose grants have a choice to make",
        ),
    ],
)
def test_what_cannot_be_the_same_is_refused_naming_file_entry_and_field(
    tmp_path: Path, twin: dict[str, Any], other: dict[str, Any], words: str
) -> None:
    entries = (
        _virtue("twin", **{"same_as": "mypack:other", **twin}),
        _virtue("other", **other),
    )
    with pytest.raises(CatalogError) as raised:
        _loaded(tmp_path, *entries)
    said = str(raised.value)
    assert said.startswith(f"{tmp_path.name}/virtues.json: entry 'mypack:twin' same_as")
    assert words in said


def test_a_chain_through_what_was_loaded_before_is_refused(tmp_path: Path) -> None:
    base = made_up_pack(
        tmp_path / "book",
        {**ELDER, "id": "vf_elder"},
        {**_virtue("twin", same_as="vf_elder"), "id": "vf_twin"},
        base=load_definitive_edition(),
    )
    pack = write_content_pack(
        tmp_path / "third", {"v.json": [_virtue("third", same_as="vf_twin")]}
    )
    with pytest.raises(CatalogError, match="'vf_twin', which is itself the same as"):
        load_pack(pack, base=base)
