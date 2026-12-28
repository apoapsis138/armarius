"""Content packs: entry id prefixes, schema checks, duplicate pack names,
cross-pack references, missing-pack reopening and pack virtue picks
(ADR 0049)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import new_saga, write_content_pack, writer_on
from creation_kit import take_one
from pack_kit import pack_entry, write_sample_pack

from armarius.catalog import (
    Catalog,
    CatalogError,
    Citation,
    EntryRef,
    VirtueOrFlaw,
    load_definitive_edition,
    load_pack,
)
from armarius.commands import (
    Applied,
    CastSpell,
    ChangeVirtuesAndFlaws,
    ChooseHouse,
    ChooseMythicKind,
    Create,
    Desk,
    Put,
    RecordsRead,
    Refused,
    SpendCreationXp,
    TakeStartingSpell,
)
from armarius.port import Typed, character_sheet, character_worksheet
from armarius.records import (
    AbilityXp,
    Character,
    Reputation,
    TakenEntry,
)
from armarius.remote.protocol import (
    CommandMessage,
    build_command,
    decode_client_message,
)
from armarius.rules import (
    NO_AURA,
    Pick,
    RuleContext,
    check_experience,
    check_house,
    check_mythic_kind,
    check_requirements,
    soak_total,
)
from armarius.rules.virtue_points import check_virtues
from armarius.seats import DESKTOP
from armarius.store import SagaReader, SagaStore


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
        folder = write_sample_pack(
            tmp_path / label,
            name="mypack",
            files={"sub/entries.json": [pack_entry(), pack_entry(id=bad_id)]},
        )
        with pytest.raises(CatalogError) as raised:
            load_pack(folder, base=shipped)
        msg = str(raised.value)
        assert "sub/entries.json" in msg
        assert bad_id in msg
        assert "mypack:" in msg
        assert str(tmp_path) not in msg
        assert dict(shipped.entries) == before

    nested = write_sample_pack(tmp_path / "nested_manifest")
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
    """Content packs run through the exact same schema, reference, state,
    reputation, single-measure table, allowance and Characteristic checks as
    the Definitive Edition, failing whole without altering `base`."""
    shipped = load_definitive_edition()
    before = dict(shipped.entries)

    bad_cases: list[tuple[str, list[dict[str, Any]], str]] = [
        ("bad_page", [pack_entry(page=0)], "page"),
        (
            "unknown_ability_target",
            [
                pack_entry(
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
                pack_entry(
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
                pack_entry(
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
            [pack_entry(), pack_entry()],
            "duplicate catalog entry id 'mypack:vf_iron_hide'",
        ),
    ]
    for label, entries, expected in bad_cases:
        folder = write_sample_pack(tmp_path / label, files={"entries.json": entries})
        with pytest.raises(CatalogError) as raised:
            load_pack(folder, base=shipped)
        assert expected in str(raised.value), f"{label}: {raised.value}"
        assert str(tmp_path) not in str(raised.value)
        assert dict(shipped.entries) == before


def test_duplicate_pack_names_and_case_variants_are_refused(tmp_path: Path) -> None:
    """Two packs with the same name (in one call, layered, or colliding with a
    prefixed entry already in `base`) and different-case pack names are refused."""
    shipped = load_definitive_edition()
    pack_a = write_sample_pack(
        tmp_path / "pack_a",
        name="mypack",
        files={"a.json": [pack_entry(id="mypack:vf_a")]},
    )
    pack_b = write_sample_pack(
        tmp_path / "pack_b",
        name="mypack",
        files={"b.json": [pack_entry(id="mypack:vf_b")]},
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

    upper = write_sample_pack(
        tmp_path / "pack_upper",
        name="MyPack",
        files={"u.json": [pack_entry(id="mypack:vf_u")]},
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
    alpha = write_sample_pack(
        tmp_path / "alpha",
        name="alpha",
        files={
            "alpha.json": [
                pack_entry(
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
    beta = write_sample_pack(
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
                pack_entry(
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
    bad_second = write_sample_pack(
        tmp_path / "bad_second",
        name="bad_second",
        files={"entries.json": [pack_entry(id="bad_second:vf_bad", page=0)]},
    )
    with pytest.raises(CatalogError, match="bad_second/entries.json:"):
        load_pack(beta, bad_second, base=shipped)

    # Layered wrong-kind awaited reference is caught in every load order and
    # attributes the failure to the pack providing the wrong-kind entry.
    held = {"kind": "holds", "entry": "delta:wrong_kind", "least": 1}
    needs = pack_entry(
        id="gamma:vf_needs", requires=[{"condition": held, "words": "Needs it."}]
    )
    needy = write_sample_pack(
        tmp_path / "needy", name="gamma", files={"g.json": [needs]}
    )
    wrong_kind = write_sample_pack(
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
    first_needy = load_pack(needy, base=shipped)
    with pytest.raises(
        CatalogError,
        match="wrong_kind/d.json:.*unknown VirtueOrFlaw 'delta:wrong_kind'",
    ):
        load_pack(wrong_kind, base=first_needy)
    first_delta = load_pack(wrong_kind, base=shipped)
    with pytest.raises(
        CatalogError,
        match="needy/g.json:.*unknown VirtueOrFlaw 'delta:wrong_kind'",
    ):
        load_pack(needy, base=first_delta)
    with pytest.raises(CatalogError, match="unknown VirtueOrFlaw 'delta:wrong_kind'"):
        load_pack(needy, wrong_kind, base=shipped)

    # A pack named after a shipped Ability keeps distinct specialty keys even
    # when both Abilities are held with details that collide under ':'.
    craft_pack = write_sample_pack(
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
    from armarius.port import xp_table_rows

    with SagaReader.open(saga_path) as reader:
        made = character_worksheet(reader, DESKTOP, "ch-craft", with_craft)
        assert made is not None
        (table,) = [s.table for s in made.steps if s.table and s.title == "Later Life"]
        typed = Typed().with_specialty("ab_craft:smith Iron", "anvil", "hammer")
        evaluated = xp_table_rows(
            reader, DESKTOP, "ch-craft", table.stage_id, with_craft, typed
        )
    assert evaluated is not None
    rows = {row.key: row.specialty for row in evaluated.rows}
    assert rows == {"ab_craft smith:Iron": "tongs", "ab_craft:smith Iron": "hammer"}


def _seed_saga_with_gone_pack(tmp_path: Path) -> tuple[Path, str, str]:
    """Create a saga populated with prefixed entries from `gonepack`, returning
    `(saga_path, magus_id, mythic_companion_id)`."""
    pack_dir = write_sample_pack(
        tmp_path / "gonepack",
        name="gonepack",
        files={
            "entries.json": [
                pack_entry(id="gonepack:vf_iron_hide"),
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
                    "range": "Voice",
                    "duration": "Momentary",
                    "target": "Individual",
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
            lambda ver: take_one(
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
        gone = by_key["virtues_and_flaws"].entries[-1]
        assert gone.cells == ("gonepack:vf_iron_hide",)
        assert gone.note == "Not in the catalog"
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
        assert after_edit.record.virtues_and_flaws == talia.virtues_and_flaws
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
                take_one(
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


def test_pack_virtue_picks_requirements_and_gift_checks_work_with_prefixed_ids(
    tmp_path: Path,
) -> None:
    """A pack Virtue's `grants.picks`, `holds` requirements and `_check_gifts`
    all work on prefixed catalog ids end to end, including wire `picks`."""
    pack_dir = write_sample_pack(
        tmp_path / "pack",
        files={
            "entries.json": [
                pack_entry(id="mypack:vf_gift_a", name="Forest Gift A"),
                pack_entry(id="mypack:vf_gift_b", name="Forest Gift B"),
                pack_entry(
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
            take_one(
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
                    "type": "change_virtues_and_flaws",
                    "request_id": "req-patron",
                    "character_id": char_id,
                    "read": {char_id: 1},
                    "takes": [
                        {
                            "id": "mypack:vf_patron",
                            "picks": [{"choice": "boon", "id": "mypack:vf_gift_a"}],
                        }
                    ],
                    "as_role": "storyguide",
                }
            ).encode("utf-8")
        )
        assert isinstance(wire_msg, CommandMessage)
        command = build_command(wire_msg, "sg-1")
        assert isinstance(command, ChangeVirtuesAndFlaws)
        (take,) = command.takes
        assert take.picks == (
            Pick(choice="boon", entry=EntryRef(id="mypack:vf_gift_a")),
        )
        taken = writer.submit(
            take_one(
                actor=Desk(),
                read=command.read,
                character_id=command.character_id,
                entry=take.entry,
                picks=take.picks,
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
        assert "What Forest Patron requires" not in {c.step for c in checks}

    chained = write_sample_pack(
        tmp_path / "chained",
        files={
            "entries.json": [
                pack_entry(id="mypack:vf_leaf", name="Leaf"),
                pack_entry(
                    id="mypack:vf_mid",
                    name="Mid",
                    grants={"entries": [{"id": "mypack:vf_leaf"}]},
                ),
                pack_entry(
                    id="mypack:vf_top",
                    name="Top",
                    grants={"entries": [{"id": "mypack:vf_mid"}]},
                ),
            ]
        },
    )
    with pytest.raises(CatalogError, match="gives more in turn"):
        load_pack(chained, base=load_definitive_edition())


def test_has_fact_references_are_validated_in_packs(tmp_path: Path) -> None:
    """Fact targets inside a Requirement's HasFact condition are checked by
    load_pack."""
    folder = write_content_pack(
        tmp_path / "badfact",
        {
            "vf.json": [
                {
                    "id": "mypack:vf_bad",
                    "kind": "virtue",
                    "name": "Bad Fact",
                    "book": "House Rules",
                    "page": 1,
                    "verified": False,
                    "size": "minor",
                    "category": "general",
                    "requires": [
                        {
                            "condition": {
                                "kind": "fact",
                                "fact": {
                                    "name": "opens",
                                    "target": "vf_tough",
                                    "detail": "wrong",
                                },
                            },
                            "words": "Bad.",
                        }
                    ],
                }
            ]
        },
    )
    with pytest.raises(CatalogError, match="requires.0.fact.target"):
        load_pack(folder, base=load_definitive_edition())
