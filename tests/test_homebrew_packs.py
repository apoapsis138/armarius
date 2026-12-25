"""Homebrew packs: prefixed catalog ids, `pack.json`, format version and
boundary checks (ADR 0049)."""

from __future__ import annotations

import json
import os
import stat
import tracemalloc
from dataclasses import replace
from pathlib import Path
from typing import Any, Self

import pytest
from conftest import new_saga, write_homebrew_pack, writer_on

from armarius.catalog import (
    DEFAULT_PACK_LIMITS,
    MAX_PACK_NAME_LENGTH,
    PACK_FORMAT_VERSION,
    Ability,
    Catalog,
    CatalogError,
    CatalogId,
    Citation,
    EntryRef,
    NewerPack,
    PackInfo,
    PackLimits,
    Spell,
    VirtueOrFlaw,
    check_catalog_id,
    load_catalog,
    load_definitive_edition,
    load_pack,
    parse_catalog_id,
)
from armarius.commands import (
    Applied,
    CastSpell,
    ChooseHouse,
    ChooseMythicKind,
    Create,
    Desk,
    Put,
    RecordsRead,
    Refused,
    SpendCreationXp,
    TakeStartingSpell,
    TakeVirtueOrFlaw,
)
from armarius.port import SpendCreationForm, character_sheet
from armarius.records import (
    AbilityXp,
    Character,
    Grant,
    Reputation,
    RuleChoice,
    TakenEntry,
)
from armarius.remote.protocol import (
    PROTOCOL_VERSION,
    CommandMessage,
    WireProtocolError,
    build_command,
    decode_client_message,
)
from armarius.rules import (
    NO_AURA,
    Pick,
    RuleContext,
    ability_total,
    casting_score,
    check_experience,
    check_house,
    check_mythic_kind,
    check_requirements,
    reputation_roll,
    soak_total,
)
from armarius.rules.virtue_points import check_virtues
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
    entries_by_file = {"entries.json": [_pack_entry()]} if files is None else files
    return write_homebrew_pack(
        folder, entries_by_file, name=name, format_version=format_version
    )


def _assert_wide_v2_manifest_skips_unknown_fields(folder: Path) -> None:
    wide_v2 = _write_raw_pack(
        folder,
        "pack.json",
        '{"format_version":2,"extra":[' + ",".join("[]" for _ in range(100_000)) + "]}",
    )
    tracemalloc.start()
    try:
        with pytest.raises(NewerPack):
            load_pack(wide_v2)
        _, peak_bytes = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak_bytes < 2 * 1024 * 1024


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

    # Direct CatalogId construction enforces the same prefix and name rules.
    for bad_prefix, bad_name in (
        ("Bad!", "strength"),
        ("a" * (MAX_PACK_NAME_LENGTH + 1), "strength"),
        ("mypack", "Bad!"),
        ("a" * MAX_PACK_NAME_LENGTH, "b" * (200 - MAX_PACK_NAME_LENGTH)),
    ):
        with pytest.raises(ValueError):
            CatalogId(prefix=bad_prefix, name=bad_name)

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
        {
            **base,
            "type": "take_virtue_or_flaw",
            "id": "mypack:vf_iron_hide",
            "picks": [{"choice": "gift", "id": "mypack:vf_bonus"}],
        },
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

    # Record, seat, saga, request, copy, choice, roll and rule ids refuse colons.
    for bad in (
        {
            "type": "hello",
            "protocol": PROTOCOL_VERSION,
            "saga_id": "saga-1",
            "seat_id": "mypack:seat",
            "credential": "cred",
        },
        {
            "type": "hello",
            "protocol": PROTOCOL_VERSION,
            "saga_id": "mypack:saga",
            "seat_id": "seat-1",
            "credential": "cred",
        },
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
        {
            **base,
            "type": "take_virtue_or_flaw",
            "id": "mypack:vf_iron_hide",
            "picks": [{"choice": "mypack:gift", "id": "mypack:vf_bonus"}],
        },
        {
            **base,
            "type": "take_virtue_or_flaw",
            "id": "mypack:vf_iron_hide",
            "picks": [{"choice": "gift", "id": "a:b:c"}],
        },
        {**base, "type": "drop_virtue_or_flaw", "copy_id": "mypack:copy"},
        {
            "type": "get_latest_roll",
            "request_id": "req-1",
            "character_id": "ch-1",
            "roll_request_id": "mypack:req",
            "as_role": "player",
        },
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


def _write_raw_pack(folder: Path, manifest_name: str, manifest_text: str) -> Path:
    folder.mkdir()
    (folder / manifest_name).write_text(manifest_text, encoding="utf-8")
    (folder / "entries.json").write_text(
        json.dumps({"entries": [_pack_entry()]}), encoding="utf-8"
    )
    return folder


def test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed(
    tmp_path: Path,
) -> None:
    """`pack.json` carries pack name and `format_version` >= 1; newer versions
    raise `NewerPack` with an update message before v1 manifest or layout rules
    run; bad names, versions, JSON and wrong-case filenames fail whole without
    leaking local paths."""
    good = _write_homebrew_pack(tmp_path / "good")
    loaded = load_pack(good, base=load_definitive_edition())
    assert loaded.packs == {"mypack": PackInfo(name="mypack", format_version=1)}

    for idx, manifest_text in enumerate(
        (
            json.dumps({"name": "mypack", "format_version": PACK_FORMAT_VERSION + 1}),
            json.dumps(
                {"format_version": PACK_FORMAT_VERSION + 1, "title": "Future Pack"}
            ),
            '{"name":"mypack","format_version":' + "9" * 4305 + "}",
            '{"format_version":2,"extra":' + "[" * 250 + "]" * 250 + "}",
        )
    ):
        future = tmp_path / f"future_{idx}"
        future.mkdir()
        (future / "pack.json").write_text(manifest_text, encoding="utf-8")
        (future / "entries.yaml").write_text("entries: []\n", encoding="utf-8")
        (future / "sub").mkdir()
        (future / "sub" / "pack.json").write_text("{}", encoding="utf-8")
        with pytest.raises(NewerPack) as raised:
            load_pack(future, limits=PackLimits(max_files=1))
        msg = str(raised.value)
        assert "pack.json" in msg and "update" in msg.lower()
        assert str(tmp_path) not in msg and "999999" not in msg

    deep_json = _write_raw_pack(tmp_path / "deep_json", "pack.json", "[" * 50_000)
    with pytest.raises(CatalogError, match="pack.json"):
        load_pack(deep_json)

    _assert_wide_v2_manifest_skips_unknown_fields(tmp_path / "wide_v2")

    for idx, raw_manifest in enumerate(
        (
            json.dumps({"name": "mypack", "format_version": 0}),
            json.dumps({"name": "mypack", "format_version": -1}),
            json.dumps({"name": "mypack", "format_version": True}),
            json.dumps({"name": "mypack", "format_version": "1"}),
            json.dumps({"name": "mypack", "format_version": 1.5}),
            json.dumps({"name": "mypack"}),
            json.dumps({"name": "mypack", "format_version": 1, "entries": []}),
            json.dumps({"name": "MyPack", "format_version": 1}),
            json.dumps({"name": "my pack", "format_version": 1}),
            json.dumps({"name": "my:pack", "format_version": 1}),
            json.dumps({"name": "../evil", "format_version": 1}),
            json.dumps({"name": "", "format_version": 1}),
            json.dumps({"name": "a" * (MAX_PACK_NAME_LENGTH + 1), "format_version": 1}),
            '{"format_version": 2, "extra": "\\ud800"}',
            '{"format_version": ' + "9" * 4305 + ', "extra": "\\ud800"}',
            "{not valid json",
            "[]",
        )
    ):
        bad = _write_raw_pack(
            tmp_path / f"bad_manifest_{idx}", "pack.json", raw_manifest
        )
        with pytest.raises(CatalogError) as raised:
            load_pack(bad)
        msg = str(raised.value)
        assert not isinstance(raised.value, NewerPack) and "pack.json" in msg
        assert str(tmp_path) not in msg and "../evil" not in msg and "MyPack" not in msg

    bad_utf8 = _write_raw_pack(tmp_path / "bad_utf8", "pack.json", "{}")
    (bad_utf8 / "pack.json").write_bytes(b"\xff")
    with pytest.raises(CatalogError, match="pack.json:.*UTF-8"):
        load_pack(bad_utf8)

    missing_manifest = tmp_path / "no_manifest"
    missing_manifest.mkdir()
    (missing_manifest / "entries.json").write_text(
        json.dumps({"entries": [_pack_entry()]}), encoding="utf-8"
    )
    with pytest.raises(CatalogError, match="no pack.json"):
        load_pack(missing_manifest)

    wrong_case = _write_raw_pack(
        tmp_path / "wrong_manifest_case",
        "Pack.json",
        json.dumps({"name": "mypack", "format_version": 1}),
    )
    with pytest.raises(CatalogError, match="Pack.json:.*lower case"):
        load_pack(wrong_case)

    wrong_ext = tmp_path / "wrong_ext_case"
    wrong_ext.mkdir()
    (wrong_ext / "pack.json").write_text(
        json.dumps({"name": "mypack", "format_version": 1}), encoding="utf-8"
    )
    (wrong_ext / "MORE.JSON").write_text(
        json.dumps({"entries": [_pack_entry()]}), encoding="utf-8"
    )
    with pytest.raises(CatalogError, match="MORE.JSON:.*lower case"):
        load_pack(wrong_ext)


def test_pack_refuses_unprefixed_and_other_pack_entry_ids_naming_the_entry(
    tmp_path: Path,
) -> None:
    """Every entry in a pack must carry its own `<pack>:` prefix; unprefixed
    ids, another pack's prefix, nested `pack.json`, missing entry files and
    missing folders refuse the whole pack without touching `base`."""
    shipped = load_definitive_edition()
    before = dict(shipped.entries)

    for label, bad_id in (
        ("unprefixed", "strength"),
        ("shipped_collision", "vf_tough"),
        ("other_pack", "other:strength"),
    ):
        folder = _write_homebrew_pack(
            tmp_path / label,
            name="mypack",
            files={"sub/entries.json": [_pack_entry(), _pack_entry(id=bad_id)]},
        )
        with pytest.raises(CatalogError) as raised:
            load_pack(folder, base=shipped)
        msg = str(raised.value)
        assert "sub/entries.json" in msg
        assert bad_id in msg
        assert "mypack:" in msg
        assert str(tmp_path) not in msg
        assert dict(shipped.entries) == before

    nested = _write_homebrew_pack(tmp_path / "nested_manifest")
    (nested / "sub").mkdir()
    (nested / "sub" / "Pack.json").write_text(
        json.dumps({"name": "sub", "format_version": 1}), encoding="utf-8"
    )
    with pytest.raises(CatalogError, match="sub/Pack.json:.*only one pack.json"):
        load_pack(nested, base=shipped)

    no_entries = tmp_path / "no_entries"
    no_entries.mkdir()
    (no_entries / "pack.json").write_text(
        json.dumps({"name": "mypack", "format_version": 1}), encoding="utf-8"
    )
    with pytest.raises(CatalogError, match="holds no entry .json files"):
        load_pack(no_entries, base=shipped)

    with pytest.raises(CatalogError, match="does not exist"):
        load_pack(tmp_path / "missing_pack", base=shipped)
    with pytest.raises(CatalogError, match="At least one pack folder"):
        load_pack(base=shipped)


def test_pack_entries_run_through_the_full_catalog_schema_and_checks(
    tmp_path: Path,
) -> None:
    """Homebrew packs run through the exact same schema, reference, state,
    reputation, single-measure table, allowance and Characteristic checks as
    the Definitive Edition, failing whole without altering `base`."""
    shipped = load_definitive_edition()
    before = dict(shipped.entries)

    bad_cases: list[tuple[str, list[dict[str, Any]], str]] = [
        ("bad_page", [_pack_entry(page=0)], "page"),
        (
            "unknown_ability_target",
            [
                _pack_entry(
                    modifiers=[
                        {"total": "ability", "target": "mypack:ab_missing", "amount": 1}
                    ]
                )
            ],
            "unknown Ability 'mypack:ab_missing'",
        ),
        (
            "unoffered_state",
            [
                _pack_entry(
                    modifiers=[
                        {
                            "total": "soak",
                            "amount": 1,
                            "when": {"kind": "character_state", "state": "unoffered"},
                        }
                    ]
                )
            ],
            "state nothing offers",
        ),
        (
            "unknown_reputation_type",
            [
                _pack_entry(
                    grants={
                        "reputations": [
                            {
                                "type": "mypack:table_none",
                                "score": 1,
                                "content": "Fame",
                                "bad": False,
                            }
                        ]
                    }
                )
            ],
            "no table has, 'mypack:table_none'",
        ),
        (
            "duplicate_single_measure",
            [
                {
                    "id": "mypack:table_ef",
                    "kind": "table",
                    "name": "House EF",
                    "measures": "ease_factor",
                    "book": "House Rules",
                    "page": 1,
                    "verified": False,
                    "columns": {"label": "text"},
                    "rows": [{"at": 0, "values": {"label": "Zero"}}],
                }
            ],
            "already has a table",
        ),
        (
            "duplicate_allowance",
            [
                {
                    "id": "mypack:allowance_grog",
                    "kind": "allowance",
                    "name": "Grog",
                    "character_type": "grog",
                    "flaw_points": 3,
                    "virtue_points_per_flaw_point": 1,
                    "virtue_points": 3,
                    "tainted_flaw_points": 1,
                    "tainted_virtue_points": 1,
                    "book": "House Rules",
                    "page": 1,
                    "verified": False,
                }
            ],
            "already has an allowance",
        ),
        (
            "ninth_characteristic",
            [
                {
                    "id": "mypack:luck",
                    "kind": "characteristic",
                    "name": "Luck",
                    "description": "Lucky.",
                    "book": "House Rules",
                    "page": 1,
                    "verified": False,
                }
            ],
            "one of the eight",
        ),
        (
            "duplicate_id_in_pack",
            [_pack_entry(), _pack_entry()],
            "duplicate catalog entry id 'mypack:vf_iron_hide'",
        ),
    ]
    for label, entries, expected in bad_cases:
        folder = _write_homebrew_pack(tmp_path / label, files={"entries.json": entries})
        with pytest.raises(CatalogError) as raised:
            load_pack(folder, base=shipped)
        assert expected in str(raised.value), f"{label}: {raised.value}"
        assert str(tmp_path) not in str(raised.value)
        assert dict(shipped.entries) == before


def test_duplicate_pack_names_and_case_variants_are_refused(tmp_path: Path) -> None:
    """Two packs with the same name (in one call, layered, or colliding with a
    prefixed entry already in `base`) and different-case pack names are refused."""
    shipped = load_definitive_edition()
    pack_a = _write_homebrew_pack(
        tmp_path / "pack_a",
        name="mypack",
        files={"a.json": [_pack_entry(id="mypack:vf_a")]},
    )
    pack_b = _write_homebrew_pack(
        tmp_path / "pack_b",
        name="mypack",
        files={"b.json": [_pack_entry(id="mypack:vf_b")]},
    )
    with pytest.raises(CatalogError, match="pack 'mypack' is already loaded"):
        load_pack(pack_a, pack_b, base=shipped)

    first = load_pack(pack_a, base=shipped)
    with pytest.raises(CatalogError, match="pack 'mypack' is already loaded"):
        load_pack(pack_b, base=first)

    # Even a base Catalog carrying a prefixed entry without `packs` blocks reuse.
    pre_seeded = Catalog(
        {
            "mypack:vf_a": VirtueOrFlaw(
                id="mypack:vf_a",
                kind="virtue",
                name="A",
                size="minor",
                category="general",
                citation=Citation(book="House Rules", page=1, verified=False),
            )
        }
    )
    with pytest.raises(CatalogError, match="pack 'mypack' is already loaded"):
        load_pack(pack_b, base=pre_seeded)

    upper = _write_homebrew_pack(
        tmp_path / "pack_upper",
        name="MyPack",
        files={"u.json": [_pack_entry(id="mypack:vf_u")]},
    )
    with pytest.raises(CatalogError, match="pack name"):
        load_pack(upper, base=first)


def test_pack_entries_may_reference_shipped_and_other_pack_entries(
    tmp_path: Path,
) -> None:
    """A pack entry may point at a shipped entry or another loaded pack's entry
    in any load order, wrong-kind awaited references are caught even when
    layered, and a pack named after a shipped Ability does not collide on form
    question keys."""
    shipped = load_definitive_edition()
    alpha = _write_homebrew_pack(
        tmp_path / "alpha",
        name="alpha",
        files={
            "alpha.json": [
                _pack_entry(
                    id="alpha:vf_keen",
                    modifiers=[
                        {"total": "ability", "target": "ab_awareness", "amount": 1},
                        {
                            "total": "ability",
                            "target": "beta:ab_wild_lore",
                            "amount": 2,
                        },
                        {
                            "total": "soak",
                            "amount": 1,
                            "when": {
                                "kind": "character_state",
                                "state": "wild_heart",
                            },
                        },
                    ],
                    grants={
                        "reputations": [
                            {
                                "type": "beta:table_rep_guild",
                                "score": 2,
                                "content": "Scout",
                                "bad": False,
                            }
                        ]
                    },
                ),
                {
                    "id": "alpha:house_oak",
                    "kind": "house",
                    "name": "Oak",
                    "book": "Alpha Rules",
                    "page": 2,
                    "verified": False,
                    "grants": {"entries": [{"id": "beta:vf_gift"}]},
                },
            ]
        },
    )
    beta = _write_homebrew_pack(
        tmp_path / "beta",
        name="beta",
        files={
            "beta.json": [
                {
                    "id": "beta:ab_wild_lore",
                    "kind": "ability",
                    "name": "Wild Lore",
                    "type": "general",
                    "needs_experience": False,
                    "book": "Beta Rules",
                    "page": 3,
                    "verified": False,
                },
                _pack_entry(
                    id="beta:vf_gift",
                    facts=[{"name": "may_enter", "target": "wild_heart"}],
                ),
                {
                    "id": "beta:table_rep_guild",
                    "kind": "table",
                    "name": "Guild Reputation",
                    "measures": "reputation_type",
                    "book": "Beta Rules",
                    "page": 4,
                    "verified": False,
                    "columns": {"distance": "text"},
                    "rows": [{"at": 6, "values": {"distance": "Hall"}}],
                },
            ]
        },
    )

    # Both load orders and layered loading succeed.
    both_ab = load_pack(alpha, beta, base=shipped)
    both_ba = load_pack(beta, alpha, base=shipped)
    layered = load_pack(alpha, base=load_pack(beta, base=shipped))
    for combined in (both_ab, both_ba, layered):
        assert "alpha:vf_keen" in combined and "beta:ab_wild_lore" in combined
        assert set(combined.packs) == {"alpha", "beta"}

    # Missing cross-pack target fails whole, naming the offending pack folder.
    with pytest.raises(
        CatalogError, match="alpha/alpha.json:.*unknown Ability 'beta:ab_wild_lore'"
    ):
        load_pack(alpha, base=shipped)

    # Multi-pack errors identify which pack folder failed.
    bad_second = _write_homebrew_pack(
        tmp_path / "bad_second",
        name="bad_second",
        files={"entries.json": [_pack_entry(id="bad_second:vf_bad", page=0)]},
    )
    with pytest.raises(CatalogError, match="bad_second/entries.json:"):
        load_pack(beta, bad_second, base=shipped)

    # Layered wrong-kind awaited reference is caught in every load order and
    # attributes the failure to the pack providing the wrong-kind entry.
    house_only = _write_homebrew_pack(
        tmp_path / "house_only",
        name="gamma",
        files={
            "g.json": [
                {
                    "id": "gamma:house_test",
                    "kind": "house",
                    "name": "Test",
                    "book": "Gamma",
                    "page": 1,
                    "verified": False,
                    "grants": {"entries": [{"id": "delta:wrong_kind"}]},
                }
            ]
        },
    )
    wrong_kind = _write_homebrew_pack(
        tmp_path / "wrong_kind",
        name="delta",
        files={
            "d.json": [
                {
                    "id": "delta:wrong_kind",
                    "kind": "ability",
                    "name": "Not a Virtue",
                    "type": "general",
                    "needs_experience": False,
                    "book": "Delta",
                    "page": 1,
                    "verified": False,
                }
            ]
        },
    )
    first_gamma = load_pack(house_only, base=shipped)
    with pytest.raises(
        CatalogError,
        match="wrong_kind/d.json:.*unknown VirtueOrFlaw 'delta:wrong_kind'",
    ):
        load_pack(wrong_kind, base=first_gamma)
    first_delta = load_pack(wrong_kind, base=shipped)
    with pytest.raises(
        CatalogError,
        match="house_only/g.json:.*unknown VirtueOrFlaw 'delta:wrong_kind'",
    ):
        load_pack(house_only, base=first_delta)
    with pytest.raises(CatalogError, match="unknown VirtueOrFlaw 'delta:wrong_kind'"):
        load_pack(house_only, wrong_kind, base=shipped)

    # A pack named after a shipped Ability keeps distinct specialty keys even
    # when both Abilities are held with details that collide under ':'.
    craft_pack = _write_homebrew_pack(
        tmp_path / "ab_craft",
        name="ab_craft",
        files={
            "c.json": [
                {
                    "id": "ab_craft:smith",
                    "kind": "ability",
                    "name": "Smithing: {metal}",
                    "type": "general",
                    "needs_experience": False,
                    "book": "Craft Rules",
                    "page": 1,
                    "verified": False,
                }
            ]
        },
    )
    with_craft = load_pack(craft_pack, base=shipped)
    saga_path = new_saga(
        tmp_path,
        Character(
            id="ch-craft",
            name="Bram",
            play_state="In Creation",
            year_of_birth=1195,
            abilities=(
                AbilityXp(id="ab_craft", detail="smith:Iron", xp=5, specialty="tongs"),
                AbilityXp(id="ab_craft:smith", detail="Iron", xp=5, specialty="anvil"),
            ),
        ),
    )
    with SagaReader.open(saga_path) as reader:
        req = SpendCreationForm(character_id="ch-craft").request(
            reader, DESKTOP, with_craft
        )
    assert req is not None
    shipped_q = req.asked(
        {
            "budget": "stage_later_life",
            "ability": "ab_craft",
            "detail:ab_craft": "smith:Iron",
        }
    )
    pack_q = req.asked(
        {
            "budget": "stage_later_life",
            "ability": "ab_craft:smith",
            "detail:ab_craft:smith": "Iron",
        }
    )
    assert shipped_q.questions[-1].key == "specialty:ab_craft/smith:Iron"
    assert pack_q.questions[-1].key == "specialty:ab_craft:smith/Iron"
    assert shipped_q.questions[-1].now == "tongs"
    assert pack_q.questions[-1].now == "anvil"


def _seed_saga_with_gone_pack(tmp_path: Path) -> tuple[Path, str, str]:
    """Create a saga populated with prefixed entries from `gonepack`, returning
    `(saga_path, magus_id, mythic_companion_id)`."""
    pack_dir = _write_homebrew_pack(
        tmp_path / "gonepack",
        name="gonepack",
        files={
            "entries.json": [
                _pack_entry(id="gonepack:vf_iron_hide"),
                {
                    "id": "gonepack:ab_forest_craft",
                    "kind": "ability",
                    "name": "Forest Craft: {wood}",
                    "type": "general",
                    "needs_experience": False,
                    "book": "Gone Rules",
                    "page": 2,
                    "verified": False,
                },
                {
                    "id": "gonepack:spell_spark",
                    "kind": "spell",
                    "name": "Spark of Hearth",
                    "technique": "creo",
                    "form": "ignem",
                    "level": 5,
                    "book": "Gone Rules",
                    "page": 3,
                    "verified": False,
                },
                {
                    "id": "gonepack:house_oak",
                    "kind": "house",
                    "name": "Oak",
                    "book": "Gone Rules",
                    "page": 4,
                    "verified": False,
                },
                {
                    "id": "gonepack:kind_warden",
                    "kind": "mythic_companion_kind",
                    "name": "Warden",
                    "type_virtue": "gonepack:vf_iron_hide",
                    "free": {"entries": [{"id": "gonepack:vf_iron_hide"}]},
                    "book": "Gone Rules",
                    "page": 5,
                    "verified": False,
                },
                {
                    "id": "gonepack:stage_wander",
                    "kind": "creation_stage",
                    "name": "Wandering",
                    "book": "Gone Rules",
                    "page": 6,
                    "verified": False,
                    "buys": ["abilities", "spells"],
                    "xp": 30,
                    "lab_ability": "ab_magic_theory",
                },
                {
                    "id": "gonepack:table_rep_guild",
                    "kind": "table",
                    "name": "Guild Reputation",
                    "measures": "reputation_type",
                    "book": "Gone Rules",
                    "page": 7,
                    "verified": False,
                    "columns": {"distance": "text"},
                    "rows": [{"at": 6, "values": {"distance": "Hall"}}],
                },
            ]
        },
    )
    with_pack = load_pack(pack_dir, base=load_definitive_edition())
    saga_path = new_saga(tmp_path)

    with writer_on(saga_path, catalog=with_pack) as writer:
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
                            type="gonepack:table_rep_guild",
                            bad=False,
                            xp=5,
                        ),
                    ),
                ),
                words="Created Talia.",
            )
        ).result(timeout=10)
        assert isinstance(created, Applied) and created.created_id is not None
        char_id = created.created_id

        mc = writer.submit(
            Create(
                actor=Desk(),
                record=Character(
                    id="",
                    name="Rowan",
                    type="Mythic Companion",
                    play_state="In Creation",
                ),
                words="Created Rowan.",
            )
        ).result(timeout=10)
        assert isinstance(mc, Applied) and mc.created_id is not None
        mc_id = mc.created_id

        def submit(record_id: str, build: Any) -> None:
            with SagaReader.open(saga_path) as reader:
                ver = RecordsRead({record_id: reader.get(Character, record_id).version})
            res = writer.submit(build(ver)).result(timeout=10)
            assert isinstance(res, Applied), res

        submit(
            char_id,
            lambda ver: ChooseHouse(
                actor=Desk(), read=ver, character_id=char_id, house="gonepack:house_oak"
            ),
        )
        submit(
            char_id,
            lambda ver: TakeVirtueOrFlaw(
                actor=Desk(),
                read=ver,
                character_id=char_id,
                entry=EntryRef(id="gonepack:vf_iron_hide"),
            ),
        )
        submit(
            char_id,
            lambda ver: SpendCreationXp(
                actor=Desk(),
                read=ver,
                character_id=char_id,
                budget="gonepack:stage_wander",
                target="gonepack:ab_forest_craft",
                detail="Black Forest",
                amount=5,
            ),
        )
        submit(
            char_id,
            lambda ver: TakeStartingSpell(
                actor=Desk(),
                read=ver,
                character_id=char_id,
                budget="gonepack:stage_wander",
                spell="gonepack:spell_spark",
            ),
        )
        submit(
            mc_id,
            lambda ver: ChooseMythicKind(
                actor=Desk(),
                read=ver,
                character_id=mc_id,
                kind="gonepack:kind_warden",
            ),
        )
    return saga_path, char_id, mc_id


def test_saga_whose_pack_is_gone_reopens_with_entries_listed_as_not_in_catalog(
    tmp_path: Path,
) -> None:
    """When a pack is removed after a saga saved its prefixed entries, the saga
    still opens, the sheet lists missing entries by prefixed id as not in the
    catalog, Breakdowns report them in `unknown`, creation checks handle them,
    and edits keep already-saved missing ids while refusing new ones."""
    saga_path, char_id, mc_id = _seed_saga_with_gone_pack(tmp_path)
    de = load_definitive_edition()

    # Now reopen with ONLY the Definitive Edition catalog (pack is gone).
    with SagaStore.open(saga_path) as reopened:
        talia = reopened.get(Character, char_id).record
        rowan = reopened.get(Character, mc_id).record
        sheet = character_sheet(reopened, DESKTOP, char_id, de)
        assert sheet is not None
        by_key = {sec.key: sec for sec in sheet.sections}
        assert by_key["virtues_and_flaws"].entries[0].cells == (
            "gonepack:vf_iron_hide",
        )
        assert by_key["virtues_and_flaws"].entries[0].note == "Not in the catalog"
        assert by_key["abilities"].entries[0].cells == (
            "gonepack:ab_forest_craft (Black Forest)",
        )
        assert by_key["abilities"].entries[0].note == "Not in the catalog"
        assert by_key["spells"].entries[0].cells == ("gonepack:spell_spark",)
        assert by_key["spells"].entries[0].note == "Not in the catalog"

        ctx = RuleContext(
            saga=reopened.info(), character=talia, place=NO_AURA, catalog=de
        )
        soak = soak_total(ctx)
        assert soak.total == 1 and soak.unknown == ("gonepack:vf_iron_hide",)
        house_check, virtue_check = check_house(ctx), check_virtues(ctx)
        assert house_check is not None and "catalog" in house_check.words
        assert virtue_check is not None and "catalog" in virtue_check.words
        assert any("catalog" in chk.words for chk in check_experience(ctx))
        mc_ctx = RuleContext(
            saga=reopened.info(), character=rowan, place=NO_AURA, catalog=de
        )
        kind_checks = check_mythic_kind(mc_ctx)
        assert kind_checks is not None and "catalog" in kind_checks[0].words

    with writer_on(saga_path, catalog=de) as writer:
        with SagaReader.open(saga_path) as reader:
            stored = reader.get(Character, char_id)
        ok = writer.submit(
            Put(
                actor=Desk(),
                read=RecordsRead({char_id: stored.version}),
                record=replace(stored.record, concept="Wanderer"),
                words="Updated concept.",
            )
        ).result(timeout=10)
        assert isinstance(ok, Applied)

        with SagaReader.open(saga_path) as reader:
            after_edit = reader.get(Character, char_id)
        assert after_edit.record.concept == "Wanderer"
        assert after_edit.record.house == "gonepack:house_oak"
        assert [t.id for t in after_edit.record.virtues_and_flaws] == [
            "gonepack:vf_iron_hide"
        ]
        assert [a.id for a in after_edit.record.abilities] == [
            "gonepack:ab_forest_craft"
        ]
        assert [s.id for s in after_edit.record.spells] == ["gonepack:spell_spark"]

        added = replace(
            after_edit.record,
            virtues_and_flaws=(
                *after_edit.record.virtues_and_flaws,
                TakenEntry(id="gonepack:vf_new_missing"),
            ),
        )
        ver = RecordsRead({char_id: after_edit.version})
        for cmd, expected_msg in (
            (
                Put(actor=Desk(), read=ver, record=added, words="Added missing."),
                "The catalog has no such Virtue or Flaw.",
            ),
            (
                CastSpell(
                    actor=Desk(),
                    read=ver,
                    character_id=char_id,
                    place=NO_AURA,
                    mode="simple",
                    spell_id="gonepack:spell_spark",
                    within_focus=False,
                ),
                "Talia knows no such spell.",
            ),
            (
                TakeVirtueOrFlaw(
                    actor=Desk(),
                    read=ver,
                    character_id=char_id,
                    entry=EntryRef(id="gonepack:vf_iron_hide"),
                ),
                "The catalog has no such Virtue or Flaw.",
            ),
        ):
            assert writer.submit(cmd).result(timeout=10) == Refused(
                "invalid", expected_msg
            )

    with SagaStore.open(saga_path) as final:
        assert final.get(Character, char_id) == after_edit


def test_pack_loader_refuses_symlinks_junctions_and_paths_outside_pack_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pack cannot follow symlinks, junctions or paths resolving outside its
    folder, and refusals never leak local paths or targets."""
    outside = tmp_path / "secret_outside"
    outside.mkdir()
    secret_file = outside / "entries.json"
    secret_file.write_text(json.dumps({"entries": [_pack_entry()]}), encoding="utf-8")

    # First exercise real OS symlinks when the platform grants privilege.
    real_pack = tmp_path / "real_symlink_pack"
    real_pack.mkdir()
    (real_pack / "pack.json").write_text(
        json.dumps({"name": "mypack", "format_version": 1}), encoding="utf-8"
    )
    try:
        (real_pack / "entries.json").symlink_to(secret_file)
    except OSError:
        pass
    else:
        with pytest.raises(CatalogError) as raised:
            load_pack(real_pack)
        msg = str(raised.value)
        assert "entries.json" in msg and "link" in msg.lower()
        assert str(tmp_path) not in msg and "secret_outside" not in msg

    pack = _write_homebrew_pack(
        tmp_path / "guarded_pack",
        files={
            "entries.json": [_pack_entry()],
            "sub/more.json": [_pack_entry(id="mypack:vf_two")],
        },
    )
    target_entry, sub = pack / "entries.json", pack / "sub"
    real_is_symlink, real_is_junction = Path.is_symlink, Path.is_junction
    real_resolve, real_stat = Path.resolve, Path.stat

    monkeypatch.setattr(
        Path,
        "is_symlink",
        lambda self: True if self == target_entry else real_is_symlink(self),
    )
    with pytest.raises(CatalogError) as sym_err:
        load_pack(pack)
    assert "entries.json" in str(sym_err.value) and str(tmp_path) not in str(
        sym_err.value
    )
    monkeypatch.undo()

    monkeypatch.setattr(
        Path,
        "is_junction",
        lambda self: True if self == sub else real_is_junction(self),
    )
    with pytest.raises(CatalogError) as junc_err:
        load_pack(pack)
    assert "sub" in str(junc_err.value) and str(tmp_path) not in str(junc_err.value)
    monkeypatch.undo()

    monkeypatch.setattr(
        Path,
        "resolve",
        lambda self, strict=False: (
            secret_file if self == target_entry else real_resolve(self, strict=strict)
        ),
    )
    with pytest.raises(CatalogError) as esc_err:
        load_pack(pack)
    msg = str(esc_err.value)
    assert (
        "entries.json" in msg
        and "secret_outside" not in msg
        and str(tmp_path) not in msg
    )
    monkeypatch.undo()

    def fake_fifo(self: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        res = real_stat(self, follow_symlinks=follow_symlinks)
        if self == target_entry:
            return os.stat_result((stat.S_IFIFO | 0o600, *res[1:]))
        return res

    monkeypatch.setattr(Path, "stat", fake_fifo)
    with pytest.raises(CatalogError, match="entries.json: not a regular file"):
        load_pack(pack)


def test_pack_loader_enforces_size_file_count_and_depth_limits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Packs are bounded by per-file bytes, total bytes, directory-entry count
    (files and subfolders) and folder depth so a hostile pack cannot exhaust
    memory or disk traversal."""
    assert DEFAULT_PACK_LIMITS.max_file_bytes == 10 * 1024 * 1024
    assert DEFAULT_PACK_LIMITS.max_total_bytes == 50 * 1024 * 1024
    assert DEFAULT_PACK_LIMITS.max_files == 500
    assert DEFAULT_PACK_LIMITS.max_depth == 10

    pack = _write_homebrew_pack(
        tmp_path / "sized",
        files={
            "a.json": [_pack_entry(id="mypack:vf_a")],
            "b.json": [_pack_entry(id="mypack:vf_b")],
        },
    )
    with pytest.raises(CatalogError, match="a.json:.*size limit"):
        load_pack(pack, limits=PackLimits(max_file_bytes=60))

    # A file whose st_size under-reports (growing during read) is still refused
    # by the bounded read.
    target_a = pack / "a.json"
    real_stat = Path.stat

    def small_stat(self: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        res = real_stat(self, follow_symlinks=follow_symlinks)
        if self == target_a:
            return os.stat_result((*res[:6], 10, *res[7:]))
        return res

    monkeypatch.setattr(Path, "stat", small_stat)
    with pytest.raises(CatalogError, match="a.json:.*size limit"):
        load_pack(pack, limits=PackLimits(max_file_bytes=60))
    monkeypatch.undo()

    file_size = (pack / "a.json").stat().st_size
    manifest_size = (pack / "pack.json").stat().st_size
    with pytest.raises(CatalogError, match="size limit"):
        load_pack(
            pack,
            limits=PackLimits(
                max_file_bytes=file_size + 50,
                max_total_bytes=manifest_size + file_size + 10,
            ),
        )

    with pytest.raises(CatalogError, match="too many files or folders"):
        load_pack(pack, limits=PackLimits(max_files=2))

    # Empty subdirectories count toward the entry limit (directory bomb) and
    # `_find_root_manifest` never scans the full root before `max_files` runs.
    dir_bomb = _write_homebrew_pack(tmp_path / "dir_bomb")
    for idx in range(20):
        (dir_bomb / f"empty_{idx}").mkdir()
    visited = 0
    real_scandir = os.scandir

    def counting_scandir(path: Any) -> Any:
        scanner = real_scandir(path)

        class _BoundedIter:
            def __enter__(self) -> Self:
                scanner.__enter__()
                return self

            def __exit__(self, *args: object) -> None:
                scanner.__exit__(*args)

            def __iter__(self) -> _BoundedIter:
                return self

            def __next__(self) -> os.DirEntry[str]:
                nonlocal visited
                entry = next(scanner)
                visited += 1
                return entry

        return _BoundedIter()

    monkeypatch.setattr(os, "scandir", counting_scandir)
    with pytest.raises(CatalogError, match="too many files or folders"):
        load_pack(dir_bomb, limits=PackLimits(max_files=4))
    assert visited == 5
    monkeypatch.undo()

    deep = _write_homebrew_pack(
        tmp_path / "deep",
        files={"a/b/c/entries.json": [_pack_entry()]},
    )
    with pytest.raises(CatalogError, match="too deeply nested"):
        load_pack(deep, limits=PackLimits(max_depth=2))
    assert "mypack:vf_iron_hide" in load_pack(deep, limits=PackLimits(max_depth=3))


def test_pack_virtue_picks_requirements_and_gift_checks_work_with_prefixed_ids(
    tmp_path: Path,
) -> None:
    """A pack Virtue's `grants.picks`, `holds` requirements and `_check_gifts`
    all work on prefixed catalog ids end to end, including wire `picks`."""
    pack_dir = _write_homebrew_pack(
        tmp_path / "pack",
        files={
            "entries.json": [
                _pack_entry(id="mypack:vf_gift_a", name="Forest Gift A"),
                _pack_entry(id="mypack:vf_gift_b", name="Forest Gift B"),
                _pack_entry(
                    id="mypack:vf_patron",
                    name="Forest Patron",
                    grants={
                        "picks": [
                            {
                                "key": "boon",
                                "name": "Patron's Boon",
                                "options": [
                                    {"id": "mypack:vf_gift_a"},
                                    {"id": "mypack:vf_gift_b"},
                                ],
                            }
                        ]
                    },
                    requires=[
                        {
                            "condition": {
                                "kind": "holds",
                                "entry": "mypack:vf_gift_a",
                                "least": 1,
                            },
                            "words": "Requires Forest Gift A.",
                        }
                    ],
                ),
            ]
        },
    )
    catalog = load_pack(pack_dir, base=load_definitive_edition())

    saga_path = new_saga(tmp_path)
    with writer_on(saga_path, catalog=catalog) as writer:
        created = writer.submit(
            Create(
                actor=Desk(),
                read=RecordsRead({}),
                record=Character(
                    id="", name="Bran", play_state="In Creation", type="companion"
                ),
                words="Created Bran.",
            )
        ).result()
        assert isinstance(created, Applied) and created.created_id is not None
        char_id = created.created_id

        bad_pick = writer.submit(
            TakeVirtueOrFlaw(
                actor=Desk(),
                read=RecordsRead({char_id: 1}),
                character_id=char_id,
                entry=EntryRef(id="mypack:vf_patron"),
                picks=(Pick(choice="boon", entry=EntryRef(id="mypack:vf_missing")),),
            )
        ).result()
        assert isinstance(bad_pick, Refused)

        wire_msg = decode_client_message(
            json.dumps(
                {
                    "type": "take_virtue_or_flaw",
                    "request_id": "req-patron",
                    "character_id": char_id,
                    "read": {char_id: 1},
                    "id": "mypack:vf_patron",
                    "picks": [{"choice": "boon", "id": "mypack:vf_gift_a"}],
                    "as_role": "storyguide",
                }
            ).encode("utf-8")
        )
        assert isinstance(wire_msg, CommandMessage)
        command = build_command(wire_msg, "sg-1")
        assert isinstance(command, TakeVirtueOrFlaw)
        assert command.picks == (
            Pick(choice="boon", entry=EntryRef(id="mypack:vf_gift_a")),
        )
        taken = writer.submit(
            TakeVirtueOrFlaw(
                actor=Desk(),
                read=command.read,
                character_id=command.character_id,
                entry=command.entry,
                picks=command.picks,
            )
        ).result()
        assert isinstance(taken, Applied)

    with SagaReader.open(saga_path) as reader:
        saved = reader.get(Character, char_id)
        assert saved.version == 2
        ch = saved.record
        assert [e.id for e in ch.virtues_and_flaws] == [
            "mypack:vf_patron",
            "mypack:vf_gift_a",
        ]
        assert ch.virtues_and_flaws[1].grant is not None
        assert ch.virtues_and_flaws[1].grant.by == "mypack:vf_patron"
        checks = check_requirements(
            RuleContext(
                character=ch, catalog=catalog, saga=reader.info(), place=NO_AURA
            )
        )
        patron_check = next(
            c for c in checks if c.step == "What Forest Patron requires"
        )
        assert patron_check.mark == "✔"

    chained = _write_homebrew_pack(
        tmp_path / "chained",
        files={
            "entries.json": [
                _pack_entry(id="mypack:vf_leaf", name="Leaf"),
                _pack_entry(
                    id="mypack:vf_mid",
                    name="Mid",
                    grants={"entries": [{"id": "mypack:vf_leaf"}]},
                ),
                _pack_entry(
                    id="mypack:vf_top",
                    name="Top",
                    grants={"entries": [{"id": "mypack:vf_mid"}]},
                ),
            ]
        },
    )
    with pytest.raises(CatalogError, match="gives more in turn"):
        load_pack(chained, base=load_definitive_edition())
