"""Content pack boundary checks: prefixed CatalogId round-trips, wire
validation, symlinks/junctions and size/file/depth limits (ADR 0049,
docs/threat-model-content-packs.md)."""

from __future__ import annotations

import json
import os
import stat
import tempfile
import tracemalloc
from pathlib import Path
from typing import Any, Self

import pytest
from catalog_kit import HALVED
from conftest import JSON_VALUES, made_up_pack, new_saga, writer_on
from hypothesis import given
from hypothesis import strategies as st
from pack_kit import pack_entry, write_raw_pack, write_sample_pack

from armarius.catalog import (
    DEFAULT_PACK_LIMITS,
    MAX_PACK_NAME_LENGTH,
    PACK_FORMAT_VERSION,
    Ability,
    CatalogError,
    CatalogId,
    NewerPack,
    PackInfo,
    PackLimits,
    Spell,
    check_catalog_id,
    load_catalog,
    load_definitive_edition,
    load_pack,
    parse_catalog_id,
    read_pack,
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
    PROTOCOL_VERSION,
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
from armarius.store import SagaReader, SagaStore
from armarius.store.transfer import export_saga, import_saga


def _assert_wide_v2_manifest_skips_unknown_fields(folder: Path) -> None:
    wide_v2 = write_raw_pack(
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


def test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed(
    tmp_path: Path,
) -> None:
    """`pack.json` carries pack name and `format_version` >= 1; newer versions
    raise `NewerPack` with an update message before v1 manifest or layout rules
    run; bad names, versions, JSON and wrong-case filenames fail whole without
    leaking local paths."""
    good = write_sample_pack(tmp_path / "good")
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

    deep_json = write_raw_pack(tmp_path / "deep_json", "pack.json", "[" * 50_000)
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
        bad = write_raw_pack(
            tmp_path / f"bad_manifest_{idx}", "pack.json", raw_manifest
        )
        with pytest.raises(CatalogError) as raised:
            load_pack(bad)
        msg = str(raised.value)
        assert not isinstance(raised.value, NewerPack) and "pack.json" in msg
        assert str(tmp_path) not in msg and "../evil" not in msg and "MyPack" not in msg

    bad_utf8 = write_raw_pack(tmp_path / "bad_utf8", "pack.json", "{}")
    (bad_utf8 / "pack.json").write_bytes(b"\xff")
    with pytest.raises(CatalogError, match="pack.json:.*UTF-8"):
        load_pack(bad_utf8)

    missing_manifest = tmp_path / "no_manifest"
    missing_manifest.mkdir()
    (missing_manifest / "entries.json").write_text(
        json.dumps({"entries": [pack_entry()]}), encoding="utf-8"
    )
    with pytest.raises(CatalogError, match="no pack.json"):
        load_pack(missing_manifest)

    wrong_case = write_raw_pack(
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
        json.dumps({"entries": [pack_entry()]}), encoding="utf-8"
    )
    with pytest.raises(CatalogError, match="MORE.JSON:.*lower case"):
        load_pack(wrong_ext)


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
    pack_dir = write_sample_pack(
        tmp_path / "mypack",
        files={
            "entries.json": [
                pack_entry(id="mypack:vf_iron_hide"),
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
                    "range": "Voice",
                    "duration": "Momentary",
                    "target": "Individual",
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
        given = {t.id: t.grant and t.grant.by for t in saved.virtues_and_flaws}
        assert given == {
            "vf_the_gift": "allowance_magus",
            "vf_hermetic_magus": "allowance_magus",
            "mypack:vf_iron_hide": "mypack:house_oak",
        }
        assert [a.id for a in saved.abilities] == ["mypack:ab_forest_craft"]
        assert [s.id for s in saved.spells] == ["mypack:spell_spark"]

        exported = export_saga(reopened)
        sheet = character_sheet(reopened, DESKTOP, char_id, catalog)
        assert sheet is not None
        by_key = {sec.key: sec for sec in sheet.sections}
        assert by_key["virtues_and_flaws"].entries[-1].cells[0] == "Iron Hide"
        assert by_key["abilities"].entries[0].cells[0] == "Forest Craft"
        assert by_key["spells"].entries[0].cells[0] == "Spark of Hearth"

        context = RuleContext(
            saga=reopened.info(), character=saved, aura=NO_AURA, catalog=catalog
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
            "type": "change_virtues_and_flaws",
            "takes": [
                {
                    "id": "mypack:vf_iron_hide",
                    "picks": [{"choice": "gift", "id": "mypack:vf_bonus"}],
                }
            ],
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
            "type": "change_virtues_and_flaws",
            "takes": [{"id": "vf_tough"}],
        },
        {
            **base,
            "character_id": "mypack:ch",
            "type": "change_virtues_and_flaws",
            "takes": [{"id": "vf_tough"}],
        },
        {
            **base,
            "type": "change_virtues_and_flaws",
            "takes": [
                {
                    "id": "mypack:vf_iron_hide",
                    "picks": [{"choice": "mypack:gift", "id": "mypack:vf_bonus"}],
                }
            ],
        },
        {
            **base,
            "type": "change_virtues_and_flaws",
            "takes": [
                {
                    "id": "mypack:vf_iron_hide",
                    "picks": [{"choice": "gift", "id": "a:b:c"}],
                }
            ],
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
        {**base, "type": "change_virtues_and_flaws", "takes": [{"id": "a:b:c"}]},
    ):
        with pytest.raises(WireProtocolError) as raised:
            decode_client_message(json.dumps(bad).encode("utf-8"))
        assert raised.value.code == "malformed"


def test_shipped_load_catalog_refuses_prefixed_entry_ids(tmp_path: Path) -> None:
    """Shipped book folders loaded via `load_catalog` stay unprefixed."""
    book = tmp_path / "book"
    book.mkdir()
    (book / "entries.json").write_text(
        json.dumps({"entries": [pack_entry(id="mypack:vf_iron_hide")]}),
        encoding="utf-8",
    )
    with pytest.raises(CatalogError, match="entries.json:.*mypack:vf_iron_hide"):
        load_catalog(book)


def test_pack_loader_refuses_symlinks_junctions_and_paths_outside_pack_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pack cannot follow symlinks, junctions or paths resolving outside its
    folder, and refusals never leak local paths or targets."""
    outside = tmp_path / "secret_outside"
    outside.mkdir()
    secret_file = outside / "entries.json"
    secret_file.write_text(json.dumps({"entries": [pack_entry()]}), encoding="utf-8")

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

    pack = write_sample_pack(
        tmp_path / "guarded_pack",
        files={
            "entries.json": [pack_entry()],
            "sub/more.json": [pack_entry(id="mypack:vf_two")],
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

    pack = write_sample_pack(
        tmp_path / "sized",
        files={
            "a.json": [pack_entry(id="mypack:vf_a")],
            "b.json": [pack_entry(id="mypack:vf_b")],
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
    dir_bomb = write_sample_pack(tmp_path / "dir_bomb")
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

    deep = write_sample_pack(
        tmp_path / "deep",
        files={"a/b/c/entries.json": [pack_entry()]},
    )
    with pytest.raises(CatalogError, match="too deeply nested"):
        load_pack(deep, limits=PackLimits(max_depth=2))
    assert "mypack:vf_iron_hide" in load_pack(deep, limits=PackLimits(max_depth=3))


def _changed_file(data: st.DataObject, sound: dict[str, Any]) -> bytes:
    """`sound` with some fields replaced, and perhaps cut through or spoiled."""
    fields = st.sampled_from([*sound, "surprise"])
    text = json.dumps(
        sound | data.draw(st.dictionaries(fields, JSON_VALUES, max_size=2))
    )
    raw = text.encode("utf-8")
    if data.draw(st.booleans()):
        cut = data.draw(st.integers(0, len(raw)))
        raw = raw[:cut] + data.draw(st.binary(max_size=5)) + raw[cut:]
    return raw


@given(st.data())
def test_a_pack_folder_changed_anyhow_is_read_or_refused_and_nothing_else(
    data: st.DataObject,
):
    manifest = {"name": "mypack", "format_version": PACK_FORMAT_VERSION}
    entry = pack_entry(
        **data.draw(
            st.dictionaries(
                st.sampled_from([*pack_entry(), "surprise"]), JSON_VALUES, max_size=2
            )
        )
    )
    with tempfile.TemporaryDirectory() as made:
        folder = Path(made)
        (folder / "pack.json").write_bytes(_changed_file(data, manifest))
        (folder / "entries.json").write_bytes(_changed_file(data, {"entries": [entry]}))
        try:
            read_pack(folder).entries()
        except CatalogError as error:
            assert made not in str(error)


LEARNING = {"kind": "studying"}
GAINING = {**HALVED, "total": "experience_gained", "when": LEARNING}
WRITING = {**LEARNING, "role": "teacher", "sources": ["teaching", "writing"]}
LANGUAGES = {"ability_groups": ["abgroup_languages"]}


@pytest.mark.parametrize(
    ("written", "where", "words"),
    [
        ({**HALVED, "chosen": "x"}, "ratio.chosen", "adds no Art"),
        ({**HALVED, **LANGUAGES}, "ratio.ability_groups", "no Ability studied"),
        ({**HALVED, "when": LEARNING}, "ratio.when", "a studying condition"),
        ({**GAINING, "when": None}, "ratio.when", "a studying condition"),
        ({**GAINING, "all_but": True}, "ratio.all_but", "nothing studied"),
        ({**GAINING, "chosen": "x"}, "chosen", "no such blank"),
        ({**GAINING, "chosen": "words"}, "modifiers.0.chosen", "can't name"),
        (
            {"total": "source_quality", "kind": "unstacked", "amount": 1}
            | {"when": LEARNING},
            "unstacked.total",
            "always adds up",
        ),
        (
            {**GAINING, "chosen": "x", **LANGUAGES},
            "ratio.ability_groups",
            "not both",
        ),
        (
            {**GAINING, "ability_groups": ["abgroup_naps"]},
            "modifiers.0.ability_groups.0",
            "abgroup_naps",
        ),
        (
            {**GAINING, "total": "source_quality", **LANGUAGES},
            "ratio.ability_groups",
            "the whole season's",
        ),
        (
            {**GAINING, "total": "source_quality", "chosen": "x"},
            "ratio.chosen",
            "the whole season's",
        ),
        ({**GAINING, "when": WRITING}, "ratio.when", "only a Source Quality"),
        *(
            ({**GAINING, "when": {**LEARNING, **said}}, f"ratio.when.{where}", words)
            for said, where, words in (
                ({"sources": ["naps"]}, "studying.sources.0", "'exposure'"),
                ({"role": "parent"}, "studying.role", "'learner' or 'teacher'"),
                ({"sources": ["vis", "vis"]}, "studying.sources", "named once"),
                ({"sources": ["writing"]}, "studying.sources", "nobody learns"),
                ({"role": "teacher"}, "studying.sources", "name what they teach"),
                (
                    {"sources": ["vis"], "role": "teacher"},
                    "studying.sources",
                    "nobody else",
                ),
            )
        ),
        (
            {"total": "source_quality", "amount": -1, "floor": 1, "when": LEARNING},
            "floor",
            "has a floor",
        ),
    ],
)
def test_a_study_rule_no_season_could_follow_refuses_the_whole_pack(
    tmp_path: Path, written: dict[str, Any], where: str, words: str
):
    entry = {
        "id": "vf_bookish",
        "kind": "virtue",
        "name": "Bookish",
        "size": "minor",
        "category": "general",
        "blanks": [{"name": "words", "kind": "words"}],
        "modifiers": [written],
    }
    with pytest.raises(CatalogError) as raised:
        made_up_pack(tmp_path, entry, base=load_definitive_edition())
    assert where in str(raised.value)
    assert words in str(raised.value)
