"""Homebrew packs: prefixed catalog ids, `pack.json`, format version and
boundary checks (ADR 0049)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from conftest import new_saga, writer_on

from armarius.catalog import (
    MAX_PACK_NAME_LENGTH,
    PACK_FORMAT_VERSION,
    Ability,
    CatalogError,
    CatalogId,
    PackInfo,
    Spell,
    check_catalog_id,
    load_catalog,
    load_definitive_edition,
    load_pack,
    parse_catalog_id,
)
from armarius.commands import (
    Applied,
    ChooseHouse,
    Create,
    Desk,
    RecordsRead,
    SpendCreationXp,
    TakeStartingSpell,
)
from armarius.port import character_sheet
from armarius.records import (
    Character,
    Grant,
    Reputation,
    RuleChoice,
    TakenEntry,
)
from armarius.remote.protocol import (
    CommandMessage,
    WireProtocolError,
    build_command,
    decode_client_message,
)
from armarius.rules import (
    NO_AURA,
    RuleContext,
    ability_total,
    casting_score,
    reputation_roll,
    soak_total,
)
from armarius.seats import DESKTOP
from armarius.store import SagaReader, SagaStore, export_saga, import_saga


def _pack_entry(**overrides: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": "mypack:vf_iron_hide",
        "kind": "virtue",
        "name": "Iron Hide",
        "size": "minor",
        "category": "general",
        "book": "My House Rules",
        "page": 4,
        "verified": False,
        "modifiers": [{"total": "soak", "amount": 2}],
    }
    entry.update(overrides)
    return entry


def _write_homebrew_pack(
    folder: Path,
    *,
    name: str = "mypack",
    format_version: int = PACK_FORMAT_VERSION,
    files: dict[str, list[dict[str, Any]]] | None = None,
) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "pack.json").write_text(
        json.dumps({"name": name, "format_version": format_version}),
        encoding="utf-8",
    )
    entries_by_file = {"entries.json": [_pack_entry()]} if files is None else files
    for rel, entries in entries_by_file.items():
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"entries": entries}), encoding="utf-8")
    return folder


def test_catalog_id_parses_unprefixed_and_prefixed_and_refuses_bad_shapes() -> None:
    """A catalog id is a plain id or `<pack>:<name>`, at most 200 characters,
    while record, seat, copy, choice, rule and state ids stay plain ids."""
    assert parse_catalog_id("vf_tough") == CatalogId(prefix=None, name="vf_tough")
    assert str(parse_catalog_id("vf_tough")) == "vf_tough"
    parsed = parse_catalog_id("mypack:strength")
    assert parsed == CatalogId(prefix="mypack", name="strength")
    assert str(parsed) == "mypack:strength"
    assert check_catalog_id("pack_2:vf-1") == "pack_2:vf-1"
    # Exactly 200 characters with a max-length pack prefix passes.
    max_id = f"{'a' * MAX_PACK_NAME_LENGTH}:{'b' * (200 - MAX_PACK_NAME_LENGTH - 1)}"
    assert len(max_id) == 200
    assert check_catalog_id(max_id) == max_id

    for bad in (
        "",
        ":strength",
        "mypack:",
        "a:b:c",
        "MyPack:strength",
        "mypack:Strength",
        "my pack:strength",
        "../evil:strength",
        "mypack:../evil",
        "_pack:strength",
        "mypack:_strength",
        f"{'a' * (MAX_PACK_NAME_LENGTH + 1)}:b",
        f"{'a' * MAX_PACK_NAME_LENGTH}:{'b' * (200 - MAX_PACK_NAME_LENGTH)}",
        123,
    ):
        with pytest.raises(ValueError) as raised:
            parse_catalog_id(bad, "entry id")
        assert "catalog id" in str(raised.value)
        if isinstance(bad, str) and bad:
            assert bad not in str(raised.value)

    # Non-catalog ids still refuse colons.
    with pytest.raises(ValueError, match="plain id"):
        Character(id="ch-1", name="Aldric", states=("mypack:raging",))
    with pytest.raises(ValueError, match="plain id"):
        RuleChoice(key="mypack:rule", on=True)
    with pytest.raises(ValueError, match="plain id"):
        TakenEntry(id="mypack:vf_iron_hide", copy_id="mypack:copy1")
    with pytest.raises(ValueError, match="plain id"):
        Grant(
            by="mypack:house_oak",
            by_house=True,
            choice="mypack:pick",
            reason="House Oak",
            book="My House Rules",
            page=1,
        )


def test_prefixed_catalog_ids_round_trip_through_store_rules_and_sheet(
    tmp_path: Path,
) -> None:
    """A pack's prefixed entries can be taken, saved into a saga, reopened from
    disk, exported and re-imported, rolled in Breakdowns and drawn on a sheet."""
    pack_dir = _write_homebrew_pack(
        tmp_path / "mypack",
        files={
            "entries.json": [
                _pack_entry(id="mypack:vf_iron_hide"),
                {
                    "id": "mypack:ab_forest_craft",
                    "kind": "ability",
                    "name": "Forest Craft",
                    "type": "general",
                    "needs_experience": False,
                    "book": "My House Rules",
                    "page": 5,
                    "verified": False,
                },
                {
                    "id": "mypack:spell_spark",
                    "kind": "spell",
                    "name": "Spark of Hearth",
                    "technique": "creo",
                    "form": "ignem",
                    "level": 5,
                    "book": "My House Rules",
                    "page": 6,
                    "verified": False,
                },
                {
                    "id": "mypack:house_oak",
                    "kind": "house",
                    "name": "Oak",
                    "book": "My House Rules",
                    "page": 7,
                    "verified": False,
                    "grants": {"entries": [{"id": "mypack:vf_iron_hide"}]},
                },
                {
                    "id": "mypack:stage_wander",
                    "kind": "creation_stage",
                    "name": "Wandering Years",
                    "book": "My House Rules",
                    "page": 8,
                    "verified": False,
                    "buys": ["abilities", "spells"],
                    "xp": 30,
                    "lab_ability": "ab_magic_theory",
                },
                {
                    "id": "mypack:table_rep_guild",
                    "kind": "table",
                    "name": "Guild Reputation",
                    "measures": "reputation_type",
                    "book": "My House Rules",
                    "page": 9,
                    "verified": False,
                    "columns": {"distance": "text"},
                    "rows": [{"at": 6, "values": {"distance": "Chapterhouse"}}],
                },
            ]
        },
    )
    catalog = load_pack(pack_dir, base=load_definitive_edition())
    assert catalog.packs == {"mypack": PackInfo(name="mypack", format_version=1)}

    saga_path = new_saga(tmp_path)
    with writer_on(saga_path, catalog=catalog) as writer:
        created = writer.submit(
            Create(
                actor=Desk(),
                record=Character(
                    id="",
                    name="Talia",
                    type="magus",
                    play_state="In Creation",
                    stamina=1,
                    reputations=(
                        Reputation(
                            content="Woodwise",
                            type="mypack:table_rep_guild",
                            bad=False,
                            xp=15,
                        ),
                    ),
                ),
                words="Created Talia.",
            )
        ).result(timeout=10)
        assert isinstance(created, Applied) and created.created_id is not None
        char_id = created.created_id

        def submit(build: Any) -> None:
            with SagaReader.open(saga_path) as reader:
                ver = RecordsRead({char_id: reader.get(Character, char_id).version})
            res = writer.submit(build(ver)).result(timeout=10)
            assert isinstance(res, Applied), res

        submit(
            lambda ver: ChooseHouse(
                actor=Desk(),
                read=ver,
                character_id=char_id,
                house="mypack:house_oak",
            )
        )
        submit(
            lambda ver: SpendCreationXp(
                actor=Desk(),
                read=ver,
                character_id=char_id,
                budget="mypack:stage_wander",
                target="mypack:ab_forest_craft",
                amount=5,
            )
        )
        submit(
            lambda ver: TakeStartingSpell(
                actor=Desk(),
                read=ver,
                character_id=char_id,
                budget="mypack:stage_wander",
                spell="mypack:spell_spark",
            )
        )

    # Reopen from disk and round-trip through JSON export/import.
    with SagaStore.open(saga_path) as reopened:
        saved = reopened.get(Character, char_id).record
        assert saved.house == "mypack:house_oak"
        assert [t.id for t in saved.virtues_and_flaws] == ["mypack:vf_iron_hide"]
        assert saved.virtues_and_flaws[0].grant is not None
        assert saved.virtues_and_flaws[0].grant.by == "mypack:house_oak"
        assert [a.id for a in saved.abilities] == ["mypack:ab_forest_craft"]
        assert [s.id for s in saved.spells] == ["mypack:spell_spark"]

        exported = export_saga(reopened)
        sheet = character_sheet(reopened, DESKTOP, char_id, catalog)
        assert sheet is not None
        by_key = {sec.key: sec for sec in sheet.sections}
        assert by_key["virtues_and_flaws"].entries[0].cells[0] == "Iron Hide"
        assert by_key["abilities"].entries[0].cells[0] == "Forest Craft"
        assert by_key["spells"].entries[0].cells[0] == "Spark of Hearth"

        context = RuleContext(
            saga=reopened.info(), character=saved, place=NO_AURA, catalog=catalog
        )
        soak = soak_total(context)
        assert soak.total == 3
        assert [line.source_id for line in soak.lines] == [
            "stamina",
            "mypack:vf_iron_hide",
        ]
        ab = catalog.get("mypack:ab_forest_craft")
        sp = catalog.get("mypack:spell_spark")
        assert isinstance(ab, Ability) and isinstance(sp, Spell)
        assert (
            ability_total(context, ab, characteristic="stamina", specialty=False).total
            == 2
        )
        assert casting_score(context, sp, within_focus=False).total == 1
        rep_total, ef_line = reputation_roll(
            context,
            content="Woodwise",
            type="mypack:table_rep_guild",
            given_by=None,
            step=6,
        )
        assert rep_total.total == 2
        assert ef_line.source_id == "mypack:table_rep_guild"

    with import_saga(exported, tmp_path / "copy.armarius") as imported:
        assert imported.get(Character, char_id).record == saved


def test_prefixed_catalog_ids_cross_the_wire_while_record_ids_refuse_colons() -> None:
    """Seat wire messages accept prefixed catalog ids in catalog-id fields and
    refuse colons in record, seat, request, copy, choice and rule ids."""
    base = {
        "request_id": "req-1",
        "character_id": "ch-1",
        "read": {"ch-1": 1},
        "as_role": "player",
    }
    for payload in (
        {**base, "type": "take_virtue_or_flaw", "id": "mypack:vf_iron_hide"},
        {
            **base,
            "type": "cast_spell",
            "spell_id": "mypack:spell_spark",
            "within_focus": False,
            "realm": "mundane",
            "aura": 0,
            "mode": "simple",
        },
        {
            **base,
            "type": "roll_ability",
            "ability_id": "mypack:ab_forest_craft",
            "characteristic": "stamina",
            "specialty": False,
            "realm": "mundane",
            "aura": 0,
            "mode": "simple",
        },
        {
            **base,
            "type": "roll_reputation",
            "content": "Woodwise",
            "reputation_type": "mypack:table_rep_guild",
            "given_by": {"id": "mypack:vf_iron_hide"},
            "step": 6,
        },
        {
            **base,
            "type": "choose_house",
            "house": "mypack:house_oak",
            "picks": [{"choice": "gift", "id": "mypack:vf_iron_hide"}],
        },
        {
            **base,
            "type": "choose_mythic_kind",
            "kind": "mypack:kind_warden",
            "picks": [{"choice": "gift", "id": "mypack:vf_iron_hide"}],
        },
        {
            **base,
            "type": "spend_creation_xp",
            "budget": "mypack:stage_wander",
            "target": "mypack:ab_forest_craft",
            "amount": 5,
        },
        {
            **base,
            "type": "take_starting_spell",
            "budget": "mypack:stage_wander",
            "spell": "mypack:spell_spark",
        },
        {
            **base,
            "type": "declare_lab_seasons",
            "budget": "mypack:stage_wander",
            "age": 26,
            "seasons": 2,
        },
    ):
        msg = decode_client_message(json.dumps(payload).encode("utf-8"))
        assert isinstance(msg, CommandMessage)
        command = build_command(msg, "seat-1")
        assert command is not None

    # Record, seat, request, copy, choice, roll and rule ids still refuse colons.
    for bad in (
        {"type": "hello", "seat_id": "mypack:seat", "credential": "cred"},
        {
            **base,
            "request_id": "mypack:req",
            "type": "take_virtue_or_flaw",
            "id": "vf_tough",
        },
        {
            **base,
            "character_id": "mypack:ch",
            "type": "take_virtue_or_flaw",
            "id": "vf_tough",
        },
        {**base, "type": "drop_virtue_or_flaw", "copy_id": "mypack:copy"},
        {
            **base,
            "type": "choose_house",
            "house": "mypack:house_oak",
            "picks": [{"choice": "mypack:gift", "id": "mypack:vf_iron_hide"}],
        },
        {
            "type": "put",
            "request_id": "req-1",
            "kind": "character",
            "id": "mypack:ch-1",
            "fields": {"name": "Aldric"},
            "read": {"ch-1": 1},
            "words": "Renamed.",
            "as_role": "storyguide",
        },
        {
            "type": "switch_rule",
            "request_id": "req-1",
            "key": "mypack:rule",
            "on": True,
            "as_role": "storyguide",
        },
        {**base, "type": "spend_confidence", "roll_id": "mypack:roll", "points": 1},
        {**base, "type": "take_virtue_or_flaw", "id": "a:b:c"},
    ):
        with pytest.raises(WireProtocolError) as raised:
            decode_client_message(json.dumps(bad).encode("utf-8"))
        assert raised.value.code == "malformed"


def test_shipped_load_catalog_refuses_prefixed_entry_ids(tmp_path: Path) -> None:
    """Shipped book folders loaded via `load_catalog` stay unprefixed."""
    book = tmp_path / "book"
    book.mkdir()
    (book / "entries.json").write_text(
        json.dumps({"entries": [_pack_entry(id="mypack:vf_iron_hide")]}),
        encoding="utf-8",
    )
    with pytest.raises(CatalogError, match="entries.json:.*mypack:vf_iron_hide"):
        load_catalog(book)
