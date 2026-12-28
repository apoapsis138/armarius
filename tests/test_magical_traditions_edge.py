"""Edge-case regression tests for pack magical traditions: or_minors mixing,
House-gift overlap refusal, entry-order locking on ReplaceSource, and
ChooseHouse pick preservation across out-of-play sources."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    assert_refused_unchanged,
    new_saga,
    write_content_pack,
    writer_on,
)

from armarius.catalog import (
    CatalogError,
    EntryRef,
    load_definitive_edition,
    load_pack,
    read_pack,
    source_entries,
)
from armarius.commands import (
    AddSource,
    Applied,
    ChooseHouse,
    Desk,
    RecordsRead,
    ReplaceSource,
    SwitchSource,
    TakeVirtueOrFlaw,
)
from armarius.records import Character, Grant, TakenEntry
from armarius.rules import NO_AURA, Pick, RuleContext, check_tradition
from armarius.store import SagaReader


def test_or_minors_mix_house_overlap_and_entry_order_lock(tmp_path: Path) -> None:
    """An or_minors required slot passes when 1 Minor was pre-bought and 1 is
    tradition-added; a House gift cannot answer a required slot or repeat a
    RequiredFlaw; ReplaceSource refuses reordering required.entries while held."""
    base = load_definitive_edition()
    bad_flaw_pack = write_content_pack(
        tmp_path / "dup_flaw",
        {
            "traditions.json": [
                {
                    "id": "df:dup",
                    "kind": "magical_tradition",
                    "name": "Dup Flaw",
                    "house_gifts": [
                        {"slot": "minor_virtue", "entry": {"id": "vf_subtle_magic"}},
                        {"slot": "major_virtue", "entry": {"id": "vf_summon_animals"}},
                        {"slot": "major_flaw", "entry": {"id": "vf_study_requirement"}},
                    ],
                    "required": {
                        "flaws": [
                            {
                                "key": "req_study",
                                "name": "Study Requirement",
                                "entry": {"id": "vf_study_requirement"},
                                "size": "major",
                            }
                        ]
                    },
                    "book": "House Rules",
                    "verified": False,
                }
            ]
        },
        name="df",
    )
    with pytest.raises(CatalogError):
        load_pack(bad_flaw_pack, base=base)

    trad_entry: dict[str, Any] = {
        "id": "om:mix",
        "kind": "magical_tradition",
        "name": "Mixed Minors",
        "house_gifts": [
            {"slot": "minor_virtue", "entry": {"id": "vf_subtle_magic"}},
            {"slot": "major_virtue", "entry": {"id": "vf_summon_animals"}},
            {"slot": "major_flaw", "entry": {"id": "vf_study_requirement"}},
        ],
        "required": {
            "entries": [{"id": "vf_animal_ken"}, {"id": "vf_tough"}],
            "slots": [
                {
                    "key": "herm_major",
                    "name": "Major Hermetic Virtue",
                    "kind": "virtue",
                    "size": "major",
                    "category": "hermetic",
                    "or_minors": 2,
                }
            ],
        },
        "book": "House Rules",
        "verified": False,
    }
    pack_dir = write_content_pack(
        tmp_path / "om", {"traditions.json": [trad_entry]}, name="om"
    )
    entries = source_entries(read_pack(pack_dir))
    magus = Character(
        id="ch-m",
        name="Maga",
        type="magus",
        play_state="In Creation",
        known=True,
        year_of_birth=1195,
    )
    path = new_saga(tmp_path, magus, info=INFO)
    with writer_on(path, catalog=base) as writer:
        assert isinstance(
            writer.submit(
                AddSource(
                    actor=Desk(),
                    prefix="om",
                    abbreviation="OM",
                    title="Order Pack",
                    entries=entries,
                )
            ).result(5),
            Applied,
        )
        with SagaReader.open(path) as saga:
            source_id = saga.saga_sources()[0].id
            v = saga.get(Character, "ch-m").version

        # Pre-buy Quiet Magic, then join with Quiet Magic + Inventive Genius.
        assert isinstance(
            writer.submit(
                TakeVirtueOrFlaw(
                    actor=Desk(),
                    read=RecordsRead({"ch-m": v}),
                    character_id="ch-m",
                    entry=EntryRef(id="vf_quiet_magic"),
                )
            ).result(5),
            Applied,
        )
        with SagaReader.open(path) as saga:
            v = saga.get(Character, "ch-m").version

        # Answering the required slot with House gift Subtle Magic is refused.
        assert_refused_unchanged(
            writer,
            path,
            ChooseHouse(
                actor=Desk(),
                read=RecordsRead({"ch-m": v}),
                character_id="ch-m",
                house="house_ex_miscellanea",
                tradition_id="om:mix",
                tradition_picks=(
                    Pick(choice="herm_major", entry=EntryRef(id="vf_subtle_magic")),
                    Pick(choice="herm_major", entry=EntryRef(id="vf_inventive_genius")),
                ),
            ),
            reason="invalid",
        )

        assert isinstance(
            writer.submit(
                ChooseHouse(
                    actor=Desk(),
                    read=RecordsRead({"ch-m": v}),
                    character_id="ch-m",
                    house="house_ex_miscellanea",
                    tradition_id="om:mix",
                    tradition_picks=(
                        Pick(choice="herm_major", entry=EntryRef(id="vf_quiet_magic")),
                        Pick(
                            choice="herm_major",
                            entry=EntryRef(id="vf_inventive_genius"),
                        ),
                    ),
                )
            ).result(5),
            Applied,
        )
        with SagaReader.open(path) as saga:
            char = saga.get(Character, "ch-m").record
        cat = load_pack(pack_dir, base=base)
        chk = check_tradition(
            RuleContext(saga=INFO, character=char, place=NO_AURA, catalog=cat)
        )
        assert chk is not None and chk.mark == "✔"

        # ReplaceSource refuses reordering required.entries while held.
        reordered = {
            **trad_entry,
            "required": {
                **trad_entry["required"],
                "entries": [{"id": "vf_tough"}, {"id": "vf_animal_ken"}],
            },
        }
        bad_dir = write_content_pack(
            tmp_path / "om_reord", {"traditions.json": [reordered]}, name="om"
        )
        with SagaReader.open(path) as saga:
            cur_src = saga.saga_sources()[0]
        assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=source_id,
                entries=source_entries(read_pack(bad_dir)),
                instead_of=cur_src.entries,
                instead_of_deleted=cur_src.deleted_ids,
                instead_of_title=cur_src.title,
            ),
            reason="invalid",
        )


def test_choose_house_preserves_manual_gifts_and_unloaded_required_pick(
    tmp_path: Path,
) -> None:
    """Re-submitting ChooseHouse with no picks preserves manual House gifts for
    a tradition with no house_gifts (or out-of-play source) and preserves an
    unloaded required pick without error."""
    base = load_definitive_edition()
    pack_dir = write_content_pack(
        tmp_path / "nohg",
        {
            "traditions.json": [
                {
                    "id": "nohg:free",
                    "kind": "magical_tradition",
                    "name": "Free Circle",
                    "required": {
                        "slots": [
                            {
                                "key": "bonus",
                                "name": "Minor Virtue",
                                "kind": "virtue",
                                "size": "minor",
                            }
                        ]
                    },
                    "book": "House Rules",
                    "verified": False,
                }
            ]
        },
        name="nohg",
    )
    entries = source_entries(read_pack(pack_dir))
    magus = Character(
        id="ch-m",
        name="Maga",
        type="magus",
        house="house_ex_miscellanea",
        tradition_id="nohg:free",
        play_state="In Creation",
        known=True,
        year_of_birth=1195,
        virtues_and_flaws=(
            TakenEntry(
                id="vf_subtle_magic",
                grant=Grant(
                    by="house_ex_miscellanea",
                    by_house=True,
                    choice="minor_virtue",
                    reason="House",
                    book="Ars Magica Fifth Edition: Definitive Edition",
                    page=46,
                ),
            ),
            TakenEntry(
                id="gone:virtue",
                grant=Grant(
                    by="nohg:free",
                    by_tradition=True,
                    choice="bonus",
                    reason="required by Free Circle",
                    book="House Rules",
                ),
            ),
        ),
    )
    path = new_saga(tmp_path, magus, info=INFO)
    with writer_on(path, catalog=base) as writer:
        assert isinstance(
            writer.submit(
                AddSource(
                    actor=Desk(),
                    prefix="nohg",
                    abbreviation="NH",
                    title="No House Gifts Pack",
                    entries=entries,
                )
            ).result(5),
            Applied,
        )
        with SagaReader.open(path) as saga:
            source_id = saga.saga_sources()[0].id
            v = saga.get(Character, "ch-m").version

        # Same House, no picks: keeps manual House gift AND unloaded required pick.
        assert isinstance(
            writer.submit(
                ChooseHouse(
                    actor=Desk(),
                    read=RecordsRead({"ch-m": v}),
                    character_id="ch-m",
                    house="house_ex_miscellanea",
                )
            ).result(5),
            Applied,
        )
        with SagaReader.open(path) as saga:
            char = saga.get(Character, "ch-m").record
        assert {t.id for t in char.virtues_and_flaws} == {
            "vf_subtle_magic",
            "gone:virtue",
        }

        # Disable source, re-submit ChooseHouse with no picks: manual House gift stays.
        assert isinstance(
            writer.submit(
                SwitchSource(actor=Desk(), source_id=source_id, in_play=False)
            ).result(5),
            Applied,
        )
        with SagaReader.open(path) as saga:
            v = saga.get(Character, "ch-m").version
        assert isinstance(
            writer.submit(
                ChooseHouse(
                    actor=Desk(),
                    read=RecordsRead({"ch-m": v}),
                    character_id="ch-m",
                    house="house_ex_miscellanea",
                )
            ).result(5),
            Applied,
        )
        with SagaReader.open(path) as saga:
            char = saga.get(Character, "ch-m").record
        assert any(
            t.id == "vf_subtle_magic" and t.grant and t.grant.by_house
            for t in char.virtues_and_flaws
        )
        assert char.tradition_id == "nohg:free"
