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
    Catalog,
    CatalogError,
    CatalogId,
    Citation,
    NewerPack,
    PackInfo,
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
    ChooseHouse,
    Create,
    Desk,
    RecordsRead,
    SpendCreationXp,
    TakeStartingSpell,
)
from armarius.port import SpendCreationForm, character_sheet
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


def test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed(
    tmp_path: Path,
) -> None:
    """`pack.json` carries pack name and `format_version` >= 1; newer versions
    raise `NewerPack` with an update message even with unknown/renamed keys and
    without echoing giant numbers; bad names, versions, JSON and wrong-case
    filenames fail whole without leaking local paths."""
    good = _write_homebrew_pack(tmp_path / "good")
    loaded = load_pack(good, base=load_definitive_edition())
    assert loaded.packs == {"mypack": PackInfo(name="mypack", format_version=1)}

    # Newer format versions always raise NewerPack telling the user to update,
    # even when v2 adds or renames manifest fields or uses a huge integer.
    for idx, manifest in enumerate(
        (
            {"name": "mypack", "format_version": PACK_FORMAT_VERSION + 1},
            {"format_version": PACK_FORMAT_VERSION + 1, "title": "Future Pack"},
            {"name": "mypack", "format_version": 10**400},
        )
    ):
        future = tmp_path / f"future_{idx}"
        future.mkdir()
        (future / "pack.json").write_text(json.dumps(manifest), encoding="utf-8")
        (future / "entries.json").write_text(
            json.dumps({"entries": [_pack_entry()]}), encoding="utf-8"
        )
        with pytest.raises(NewerPack) as raised:
            load_pack(future)
        msg = str(raised.value)
        assert "pack.json" in msg and "update" in msg.lower()
        assert str(tmp_path) not in msg
        assert "000000" not in msg

    # Bad format_version, extra keys, missing/malformed pack.json, bad pack names.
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
            "{not valid json",
            "[]",
        )
    ):
        bad = tmp_path / f"bad_manifest_{idx}"
        bad.mkdir()
        (bad / "pack.json").write_text(raw_manifest, encoding="utf-8")
        (bad / "entries.json").write_text(
            json.dumps({"entries": [_pack_entry()]}), encoding="utf-8"
        )
        with pytest.raises(CatalogError) as raised:
            load_pack(bad)
        assert not isinstance(raised.value, NewerPack)
        assert "pack.json" in str(raised.value)
        assert str(tmp_path) not in str(raised.value)
        assert "../evil" not in str(raised.value)
        assert "MyPack" not in str(raised.value)

    bad_utf8 = tmp_path / "bad_utf8"
    bad_utf8.mkdir()
    (bad_utf8 / "pack.json").write_bytes(b"\xff")
    (bad_utf8 / "entries.json").write_text(
        json.dumps({"entries": [_pack_entry()]}), encoding="utf-8"
    )
    with pytest.raises(CatalogError, match="pack.json:.*UTF-8"):
        load_pack(bad_utf8)

    missing_manifest = tmp_path / "no_manifest"
    missing_manifest.mkdir()
    (missing_manifest / "entries.json").write_text(
        json.dumps({"entries": [_pack_entry()]}), encoding="utf-8"
    )
    with pytest.raises(CatalogError, match="no pack.json"):
        load_pack(missing_manifest)

    # Wrong-case filenames are refused consistently on Windows and Linux.
    wrong_manifest_case = tmp_path / "wrong_manifest_case"
    wrong_manifest_case.mkdir()
    (wrong_manifest_case / "Pack.json").write_text(
        json.dumps({"name": "mypack", "format_version": 1}), encoding="utf-8"
    )
    (wrong_manifest_case / "entries.json").write_text(
        json.dumps({"entries": [_pack_entry()]}), encoding="utf-8"
    )
    with pytest.raises(CatalogError, match="Pack.json:.*lower case"):
        load_pack(wrong_manifest_case)

    wrong_ext_case = tmp_path / "wrong_ext_case"
    wrong_ext_case.mkdir()
    (wrong_ext_case / "pack.json").write_text(
        json.dumps({"name": "mypack", "format_version": 1}), encoding="utf-8"
    )
    (wrong_ext_case / "MORE.JSON").write_text(
        json.dumps({"entries": [_pack_entry()]}), encoding="utf-8"
    )
    with pytest.raises(CatalogError, match="MORE.JSON:.*lower case"):
        load_pack(wrong_ext_case)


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

    # Missing cross-pack target fails whole.
    with pytest.raises(CatalogError, match="unknown Ability 'beta:ab_wild_lore'"):
        load_pack(alpha, base=shipped)

    # Layered wrong-kind awaited reference is caught in either order.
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
    with pytest.raises(CatalogError, match="unknown VirtueOrFlaw 'delta:wrong_kind'"):
        load_pack(wrong_kind, base=first_gamma)

    # A pack named after a shipped Ability gets distinct specialty keys in forms.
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
            "specialty:ab_craft/": "tongs",
        }
    )
    pack_q = req.asked(
        {
            "budget": "stage_later_life",
            "ability": "ab_craft:smith",
            "detail:ab_craft:smith": "Iron",
            "specialty:ab_craft/": "tongs",
            "specialty:ab_craft:smith/": "anvil",
        }
    )
    assert shipped_q.questions[-1].key != pack_q.questions[-1].key
    assert shipped_q.questions[-1].now == "tongs"
    assert pack_q.questions[-1].now == "anvil"
