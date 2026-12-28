"""Definitive Edition magical traditions, edge cases, lifecycle invariants,
and older-save compatibility (DE pp. 38-39, 46, 83, 203, 243-246)."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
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
    MagicalTradition,
    load_definitive_edition,
    load_pack,
    read_pack,
    saga_catalog,
    source_entries,
)
from armarius.commands import (
    AddSource,
    Applied,
    ChooseHouse,
    ChooseTradition,
    Desk,
    DropVirtueOrFlaw,
    FinishCreation,
    Put,
    RecordsRead,
    RemoveSource,
    ReplaceSource,
    SourceSnapshot,
    SwitchSource,
    SwitchTradition,
    TakeVirtueOrFlaw,
)
from armarius.records import Character, Chosen, Grant, TakenEntry
from armarius.rules import (
    NO_AURA,
    Pick,
    RuleContext,
    belongs_to_tradition,
    character_tradition,
    check_house,
    check_requirements,
    check_tradition,
    flaw_points,
    offered_traditions,
    points_held,
    virtue_points,
)
from armarius.store import SagaReader

FOCUS_WOLVES = EntryRef(
    id="vf_minor_magical_focus",
    choices=(Chosen(blank="focus", value="wolves"),),
)
FOCUS_BEARS = EntryRef(
    id="vf_minor_magical_focus",
    choices=(Chosen(blank="focus", value="bears"),),
)


def _magus(char_id: str = "ch-m", name: str = "Maga") -> Character:
    return Character(
        id=char_id,
        name=name,
        owner="ana",
        type="magus",
        play_state="In Creation",
        known=True,
        year_of_birth=1195,
    )


def _read_version(path: Path, char_id: str) -> tuple[Character, int]:
    with SagaReader.open(path) as saga:
        stored = saga.get(Character, char_id)
        return stored.record, stored.version


def test_beast_masters_package_points_and_incompatibility(tmp_path: Path) -> None:
    """DE p. 243: Beast Masters fills House Ex Miscellanea's three free slots
    and adds Animal Ken, Minor Magical Focus, and Incompatible Arts (MuCo &
    PeAn) at normal cost, leaving 8/8 points after one more Minor Flaw and
    clashing with Deficient Technique/Form."""
    catalog = load_definitive_edition()
    beast = catalog.get("tradition_beast_masters")
    assert isinstance(beast, MagicalTradition)
    assert beast.citation.page == 243

    path = new_saga(tmp_path, _magus(), info=INFO)
    with writer_on(path, catalog=catalog) as writer:
        _, v = _read_version(path, "ch-m")
        joined = writer.submit(
            ChooseHouse(
                actor=Desk(),
                read=RecordsRead({"ch-m": v}),
                character_id="ch-m",
                house="house_ex_miscellanea",
                tradition_id="tradition_beast_masters",
                tradition_picks=(Pick(choice="focus", entry=FOCUS_WOLVES),),
            )
        ).result(5)
        assert isinstance(joined, Applied)

        char, v = _read_version(path, "ch-m")
        assert belongs_to_tradition(char, "tradition_beast_masters")
        assert char.house == "house_ex_miscellanea"
        house_ids = {
            t.id for t in char.virtues_and_flaws if t.grant and t.grant.by_house
        }
        assert house_ids == {
            "vf_inoffensive_to_beings",
            "vf_summon_animals",
            "vf_study_requirement",
        }
        trad_ids = {
            t.id for t in char.virtues_and_flaws if t.grant and t.grant.by_tradition
        }
        assert trad_ids == {
            "vf_animal_ken",
            "vf_minor_magical_focus",
            "vf_incompatible_arts",
        }

        ctx = RuleContext(saga=INFO, character=char, place=NO_AURA, catalog=catalog)
        assert character_tradition(ctx) == beast
        trad_check = check_tradition(ctx)
        assert trad_check is not None and trad_check.mark == "☞"
        # Paid required entries: 2 Virtue pts, 1 Flaw pt -> short 1 Flaw pt.
        vp_before = virtue_points(ctx)
        fp_before = flaw_points(ctx)
        assert vp_before is not None and vp_before.total == -1
        assert fp_before is not None and fp_before.total == 9

        # Taking 1 Minor Flaw balances Virtues and Flaws, leaving 8 pts of each.
        flaw_res = writer.submit(
            TakeVirtueOrFlaw(
                actor=Desk(),
                read=RecordsRead({"ch-m": v}),
                character_id="ch-m",
                entry=EntryRef(id="vf_weak_characteristics"),
            )
        ).result(5)
        assert isinstance(flaw_res, Applied)
        char, v = _read_version(path, "ch-m")
        ctx = RuleContext(saga=INFO, character=char, place=NO_AURA, catalog=catalog)
        vp_after = virtue_points(ctx)
        fp_after = flaw_points(ctx)
        assert vp_after is not None and vp_after.total == 0
        # 10 max Flaw pts - 2 taken (Incompatible Arts + Weak Characteristics) = 8 left.
        assert fp_after is not None and fp_after.total == 8
        assert points_held(ctx, "virtue") == 2 and points_held(ctx, "flaw") == 2

        # Taking Deficient Technique clashes with Incompatible Arts (DE p. 243).
        bad_flaw = writer.submit(
            TakeVirtueOrFlaw(
                actor=Desk(),
                read=RecordsRead({"ch-m": v}),
                character_id="ch-m",
                entry=EntryRef(
                    id="vf_deficient_technique",
                    choices=(Chosen(blank="technique", value="creo"),),
                ),
            )
        ).result(5)
        assert isinstance(bad_flaw, Applied)
        char, v = _read_version(path, "ch-m")
        ctx = RuleContext(saga=INFO, character=char, place=NO_AURA, catalog=catalog)
        req_checks = check_requirements(ctx)
        assert any(c.mark == "✘" for c in req_checks)

        # Dropping a required entry raises ✘ on check_tradition.
        ken = next(t for t in char.virtues_and_flaws if t.id == "vf_animal_ken")
        dropped = writer.submit(
            DropVirtueOrFlaw(
                actor=Desk(),
                read=RecordsRead({"ch-m": v}),
                character_id="ch-m",
                copy_id=ken.copy_id,
            )
        ).result(5)
        assert isinstance(dropped, Applied)
        char, _ = _read_version(path, "ch-m")
        after_drop = check_tradition(
            RuleContext(saga=INFO, character=char, place=NO_AURA, catalog=catalog)
        )
        assert after_drop is not None and after_drop.mark == "✘"


def test_nemthengacha_and_tempestaria_including_or_similar_swap(tmp_path: Path) -> None:
    """DE pp. 244-245: Nemthengacha fills Subtle Magic, Embitterment, and
    Deficient Technique (Rego); Tempestaria allows swapping Whistle Up The Wind
    for any Major Supernatural Virtue (including one already paid for) and
    refuses non-Major, non-Supernatural, or fixed-slot swaps."""
    catalog = load_definitive_edition()
    path = new_saga(tmp_path, _magus(), info=INFO)
    with writer_on(path, catalog=catalog) as writer:
        _, v = _read_version(path, "ch-m")
        nem = writer.submit(
            ChooseHouse(
                actor=Desk(),
                read=RecordsRead({"ch-m": v}),
                character_id="ch-m",
                house="house_ex_miscellanea",
                tradition_id="tradition_nemthengacha",
            )
        ).result(5)
        assert isinstance(nem, Applied)
        char, v = _read_version(path, "ch-m")
        assert {
            t.id for t in char.virtues_and_flaws if t.grant and t.grant.by_house
        } == {
            "vf_subtle_magic",
            "vf_embitterment",
            "vf_deficient_technique",
        }
        ctx = RuleContext(saga=INFO, character=char, place=NO_AURA, catalog=catalog)
        chk = check_tradition(ctx)
        assert chk is not None and chk.mark == "✔"

        # Buy a Major Supernatural Virtue BEFORE switching to Tempestaria, then
        # swap Whistle Up The Wind for it so the House makes that copy free.
        bought = writer.submit(
            TakeVirtueOrFlaw(
                actor=Desk(),
                read=RecordsRead({"ch-m": v}),
                character_id="ch-m",
                entry=EntryRef(id="vf_shapeshifter"),
            )
        ).result(5)
        assert isinstance(bought, Applied)
        _, v = _read_version(path, "ch-m")

        # Fixed slot swap and non-Major/non-Supernatural swaps are refused.
        for bad_picks in (
            (Pick(choice="minor_virtue", entry=EntryRef(id="vf_subtle_magic")),),
            (Pick(choice="major_flaw", entry=EntryRef(id="vf_study_requirement")),),
            (Pick(choice="major_virtue", entry=EntryRef(id="vf_animal_ken")),),
            (Pick(choice="major_virtue", entry=EntryRef(id="vf_gentle_gift")),),
        ):
            assert_refused_unchanged(
                writer,
                path,
                ChooseTradition(
                    actor=Desk(),
                    read=RecordsRead({"ch-m": v}),
                    character_id="ch-m",
                    tradition_id="tradition_tempestaria",
                    house_picks=bad_picks,
                ),
                reason="invalid",
            )

        swapped = writer.submit(
            ChooseTradition(
                actor=Desk(),
                read=RecordsRead({"ch-m": v}),
                character_id="ch-m",
                tradition_id="tradition_tempestaria",
                house_picks=(
                    Pick(choice="major_virtue", entry=EntryRef(id="vf_shapeshifter")),
                ),
            )
        ).result(5)
        assert isinstance(swapped, Applied)
        char, _ = _read_version(path, "ch-m")
        shapes = [t for t in char.virtues_and_flaws if t.id == "vf_shapeshifter"]
        assert len(shapes) == 1
        assert shapes[0].grant is not None and shapes[0].grant.by_house is True
        house_ids = {
            t.id for t in char.virtues_and_flaws if t.grant and t.grant.by_house
        }
        assert house_ids == {
            "vf_affinity_with_art",
            "vf_shapeshifter",
            "vf_necessary_condition",
        }
        ctx = RuleContext(saga=INFO, character=char, place=NO_AURA, catalog=catalog)
        t_chk = check_tradition(ctx)
        assert t_chk is not None and t_chk.mark == "☞"
        assert "weather Virtue" in t_chk.words


def test_quick_tradition_outsiders_and_leaving_house(tmp_path: Path) -> None:
    """Quick tradition saves only typed name + manual House picks; outsiders
    join with nothing added; leaving Ex Miscellanea strips by_tradition BEFORE
    join_house so Tremere's free Focus is not blocked."""
    catalog = load_definitive_edition()
    comp = Character(
        id="ch-c",
        name="Comp",
        type="companion",
        play_state="In Creation",
        known=True,
        year_of_birth=1195,
    )
    path = new_saga(tmp_path, _magus("ch-m"), comp, info=INFO)
    with writer_on(path, catalog=catalog) as writer:
        _, v = _read_version(path, "ch-m")
        assert isinstance(
            writer.submit(
                ChooseHouse(
                    actor=Desk(),
                    read=RecordsRead({"ch-m": v}),
                    character_id="ch-m",
                    house="house_ex_miscellanea",
                    tradition_name="Coven of the Willow",
                    picks=(
                        Pick(
                            choice="minor_virtue", entry=EntryRef(id="vf_subtle_magic")
                        ),
                        Pick(
                            choice="major_virtue", entry=EntryRef(id="vf_shapeshifter")
                        ),
                        Pick(
                            choice="major_flaw",
                            entry=EntryRef(id="vf_study_requirement"),
                        ),
                    ),
                )
            ).result(5),
            Applied,
        )
        char, v = _read_version(path, "ch-m")
        assert (
            char.tradition_id is None and char.tradition_name == "Coven of the Willow"
        )
        assert belongs_to_tradition(char) is True
        assert belongs_to_tradition(char, "tradition_beast_masters") is False

        # Switch to Beast Masters, then leave House Ex Miscellanea for Tremere.
        assert isinstance(
            writer.submit(
                ChooseTradition(
                    actor=Desk(),
                    read=RecordsRead({"ch-m": v}),
                    character_id="ch-m",
                    tradition_id="tradition_beast_masters",
                    picks=(Pick(choice="focus", entry=FOCUS_WOLVES),),
                )
            ).result(5),
            Applied,
        )
        _, v = _read_version(path, "ch-m")
        assert isinstance(
            writer.submit(
                ChooseHouse(
                    actor=Desk(),
                    read=RecordsRead({"ch-m": v}),
                    character_id="ch-m",
                    house="house_tremere",
                )
            ).result(5),
            Applied,
        )
        char, _ = _read_version(path, "ch-m")
        assert char.house == "house_tremere"
        assert char.tradition_id == "tradition_beast_masters"
        assert not any(t.grant and t.grant.by_tradition for t in char.virtues_and_flaws)
        ctx = RuleContext(saga=INFO, character=char, place=NO_AURA, catalog=catalog)
        house_chk = check_house(ctx)
        assert house_chk is not None and house_chk.mark == "✔"
        trad_chk = check_tradition(ctx)
        assert trad_chk is not None and trad_chk.mark == "✔"

        # Companion outsider joins Beast Masters: nothing added or marked.
        _, vc = _read_version(path, "ch-c")
        assert isinstance(
            writer.submit(
                ChooseTradition(
                    actor=Desk(),
                    read=RecordsRead({"ch-c": vc}),
                    character_id="ch-c",
                    tradition_id="tradition_beast_masters",
                    suggested=(Pick(choice="", entry=EntryRef(id="vf_animal_ken")),),
                )
            ).result(5),
            Applied,
        )
        c_rec, _ = _read_version(path, "ch-c")
        assert c_rec.tradition_id == "tradition_beast_masters"
        assert [t.id for t in c_rec.virtues_and_flaws] == ["vf_animal_ken"]
        assert c_rec.virtues_and_flaws[0].grant is None


def test_guest_of_house_criamon_from_ex_miscellanea_keeps_tradition(
    tmp_path: Path,
) -> None:
    """Guest of House Criamon with House of Origin Ex Miscellanea gets Beast
    Masters' benefits and keeps them when Guest of House Criamon is dropped."""
    catalog = load_definitive_edition()
    path = new_saga(tmp_path, _magus("ch-g", "Guest"), info=INFO)
    with writer_on(path, catalog=catalog) as writer:
        _, vg = _read_version(path, "ch-g")
        assert isinstance(
            writer.submit(
                TakeVirtueOrFlaw(
                    actor=Desk(),
                    read=RecordsRead({"ch-g": vg}),
                    character_id="ch-g",
                    entry=EntryRef(id="vf_guest_of_house_criamon"),
                )
            ).result(5),
            Applied,
        )
        _, vg = _read_version(path, "ch-g")
        assert isinstance(
            writer.submit(
                ChooseHouse(
                    actor=Desk(),
                    read=RecordsRead({"ch-g": vg}),
                    character_id="ch-g",
                    house="house_criamon",
                    origin="house_ex_miscellanea",
                    tradition_id="tradition_beast_masters",
                    tradition_picks=(Pick(choice="focus", entry=FOCUS_BEARS),),
                )
            ).result(5),
            Applied,
        )
        g_rec, vg = _read_version(path, "ch-g")
        assert g_rec.house == "house_criamon"
        assert g_rec.tradition_id == "tradition_beast_masters"
        assert any(
            t.id == "vf_summon_animals" and t.grant and t.grant.by_house
            for t in g_rec.virtues_and_flaws
        )
        assert any(
            t.id == "vf_animal_ken" and t.grant and t.grant.by_tradition
            for t in g_rec.virtues_and_flaws
        )
        guest_copy = next(
            t for t in g_rec.virtues_and_flaws if t.id == "vf_guest_of_house_criamon"
        )
        assert isinstance(
            writer.submit(
                DropVirtueOrFlaw(
                    actor=Desk(),
                    read=RecordsRead({"ch-g": vg}),
                    character_id="ch-g",
                    copy_id=guest_copy.copy_id,
                )
            ).result(5),
            Applied,
        )
        g_rec, _ = _read_version(path, "ch-g")
        assert g_rec.house == "house_ex_miscellanea"
        assert g_rec.tradition_id == "tradition_beast_masters"


def test_pack_tradition_lifecycle_and_replace_source_lock(tmp_path: Path) -> None:
    """In-Play leave releases by_tradition marks; leaving with source out of
    play clears House gifts; ChooseHouse without tradition fields keeps
    membership; SwitchSource keeps unoffered_traditions and RemoveSource
    forgets its own; ReplaceSource locks house_gifts/or_similar/required while
    held; suggested Guest settles House."""
    base = load_definitive_edition()
    pack_trad: dict[str, Any] = {
        "id": "ep:root",
        "kind": "magical_tradition",
        "name": "Root Keepers",
        "text": "Hedge root magic.",
        "house_gifts": [
            {"slot": "minor_virtue", "entry": {"id": "vf_subtle_magic"}},
            {
                "slot": "major_virtue",
                "entry": {"id": "vf_summon_animals"},
                "or_similar": "a root Virtue",
            },
            {"slot": "major_flaw", "entry": {"id": "vf_study_requirement"}},
        ],
        "required": {"entries": [{"id": "vf_animal_ken"}]},
        "suggested": [{"id": "vf_guest_of_house_criamon"}],
        "book": "House Rules",
        "verified": False,
    }
    pack_dir = write_content_pack(
        tmp_path / "p1", {"traditions.json": [pack_trad]}, name="ep"
    )
    entries = source_entries(read_pack(pack_dir))
    path = new_saga(
        tmp_path,
        _magus("ch-a", "A"),
        _magus("ch-b", "B"),
        # Another source's, under a prefix that starts the same.
        info=replace(INFO, unoffered_traditions=("ep2:root",)),
    )

    with writer_on(path, catalog=base) as writer:
        assert isinstance(
            writer.submit(
                AddSource(
                    actor=Desk(),
                    prefix="ep",
                    abbreviation="EP",
                    title="Early Pack",
                    entries=entries,
                )
            ).result(5),
            Applied,
        )
        with SagaReader.open(path) as saga:
            source_id = saga.saga_sources()[0].id
            v_a = saga.get(Character, "ch-a").version
            v_b = saga.get(Character, "ch-b").version

        assert isinstance(
            writer.submit(
                ChooseHouse(
                    actor=Desk(),
                    read=RecordsRead({"ch-a": v_a}),
                    character_id="ch-a",
                    house="house_ex_miscellanea",
                    tradition_id="ep:root",
                )
            ).result(5),
            Applied,
        )
        assert isinstance(
            writer.submit(
                ChooseHouse(
                    actor=Desk(),
                    read=RecordsRead({"ch-b": v_b}),
                    character_id="ch-b",
                    house="house_ex_miscellanea",
                    tradition_id="ep:root",
                    suggested=(
                        Pick(choice="", entry=EntryRef(id="vf_guest_of_house_criamon")),
                    ),
                )
            ).result(5),
            Applied,
        )
        b_rec, v_b = _read_version(path, "ch-b")
        assert b_rec.house == "house_criamon"

        # Tradition picked before the House: joining Ex Miscellanea fills
        # both the three House gifts and paid required entries automatically.
        _, v_a = _read_version(path, "ch-a")
        assert isinstance(
            writer.submit(
                ChooseHouse(
                    actor=Desk(),
                    read=RecordsRead({"ch-a": v_a}),
                    character_id="ch-a",
                    house="house_ex_miscellanea",
                )
            ).result(5),
            Applied,
        )
        a_rec, _ = _read_version(path, "ch-a")
        assert a_rec.tradition_id == "ep:root"
        assert {
            t.id for t in a_rec.virtues_and_flaws if t.grant and t.grant.by_house
        } == {"vf_subtle_magic", "vf_summon_animals", "vf_study_requirement"}
        assert {
            t.id for t in a_rec.virtues_and_flaws if t.grant and t.grant.by_tradition
        } == {"vf_animal_ken"}

        # ReplaceSource allows prose/about fixes while held and refuses structural edits.
        prose_pack = write_content_pack(
            tmp_path / "prose_ok",
            {"traditions.json": [{**pack_trad, "text": "Updated root lore."}]},
            name="ep",
        )
        with SagaReader.open(path) as saga:
            cur_src = saga.saga_sources()[0]
        assert isinstance(
            writer.submit(
                ReplaceSource(
                    actor=Desk(),
                    source_id=source_id,
                    entries=source_entries(read_pack(prose_pack)),
                    instead_of=SourceSnapshot.of(cur_src),
                )
            ).result(5),
            Applied,
        )
        for label, mutated in (
            (
                "drop_or_similar",
                {
                    **pack_trad,
                    "house_gifts": [
                        {k: v for k, v in g.items() if k != "or_similar"}
                        for g in pack_trad["house_gifts"]
                    ],
                },
            ),
            (
                "add_required",
                {
                    **pack_trad,
                    "required": {
                        "entries": [{"id": "vf_animal_ken"}, {"id": "vf_tough"}]
                    },
                },
            ),
        ):
            bad_pack = write_content_pack(
                tmp_path / label, {"traditions.json": [mutated]}, name="ep"
            )
            bad_entries = source_entries(read_pack(bad_pack))
            with SagaReader.open(path) as saga:
                cur_src = saga.saga_sources()[0]
            assert_refused_unchanged(
                writer,
                path,
                ReplaceSource(
                    actor=Desk(),
                    source_id=source_id,
                    entries=bad_entries,
                    instead_of=SourceSnapshot.of(cur_src),
                ),
                reason="invalid",
            )

        # Disabling source then leaving clears House gifts too.
        assert isinstance(
            writer.submit(
                SwitchSource(actor=Desk(), source_id=source_id, in_play=False)
            ).result(5),
            Applied,
        )
        _, v_a = _read_version(path, "ch-a")
        assert isinstance(
            writer.submit(
                ChooseTradition(
                    actor=Desk(),
                    read=RecordsRead({"ch-a": v_a}),
                    character_id="ch-a",
                    tradition_id=None,
                )
            ).result(5),
            Applied,
        )
        a_rec, _ = _read_version(path, "ch-a")
        assert a_rec.tradition_id is None
        assert not any(
            t.grant and (t.grant.by_house or t.grant.by_tradition)
            for t in a_rec.virtues_and_flaws
        )

        # Leaving In Play releases by_tradition marks so entries survive a
        # return to creation and no longer block RemoveSource.
        for cmd in (
            SwitchSource(actor=Desk(), source_id=source_id, in_play=True),
            SwitchTradition(actor=Desk(), tradition_id="ep:root", offered=False),
            SwitchTradition(
                actor=Desk(), tradition_id="tradition_beast_masters", offered=False
            ),
            FinishCreation(
                actor=Desk(), read=RecordsRead({"ch-b": v_b}), character_id="ch-b"
            ),
        ):
            assert isinstance(writer.submit(cmd).result(5), Applied)
        _, v_b = _read_version(path, "ch-b")
        assert isinstance(
            writer.submit(
                ChooseTradition(
                    actor=Desk(),
                    read=RecordsRead({"ch-b": v_b}),
                    character_id="ch-b",
                    tradition_id=None,
                )
            ).result(5),
            Applied,
        )
        b_rec, v_b = _read_version(path, "ch-b")
        assert any(
            t.id == "vf_animal_ken" and t.grant is None for t in b_rec.virtues_and_flaws
        )
        assert isinstance(
            writer.submit(
                Put(
                    actor=Desk(),
                    read=RecordsRead({"ch-b": v_b}),
                    record=replace(b_rec, play_state="In Creation"),
                    words="Back in creation.",
                )
            ).result(5),
            Applied,
        )
        b_rec, _ = _read_version(path, "ch-b")
        with SagaReader.open(path) as saga:
            cat = saga_catalog(base, saga.saga_sources())
        assert (
            check_tradition(
                RuleContext(saga=INFO, character=b_rec, place=NO_AURA, catalog=cat)
            )
            is None
        )
        for cmd, unoffered in (
            (
                SwitchSource(actor=Desk(), source_id=source_id, in_play=False),
                ("ep2:root", "ep:root", "tradition_beast_masters"),
            ),
            (
                RemoveSource(actor=Desk(), source_id=source_id),
                ("ep2:root", "tradition_beast_masters"),
            ),
        ):
            assert isinstance(writer.submit(cmd).result(5), Applied)
            with SagaReader.open(path) as saga:
                assert saga.info().unoffered_traditions == unoffered


def test_tradition_slot_and_out_of_play_house_guards(tmp_path: Path) -> None:
    """Colliding required choice key and mismatched/extra House slots are
    refused at load; an out-of-play pack House reports ☞ unchecked."""
    base = load_definitive_edition()
    for label, files in (
        (
            "bad_req_key",
            {
                "traditions.json": [
                    {
                        "id": "bad:reqkey",
                        "kind": "magical_tradition",
                        "name": "Bad Key",
                        "text": "Reuses House slot key.",
                        "required": {
                            "slots": [
                                {
                                    "key": "minor_virtue",
                                    "name": "Bad",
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
        ),
        (
            "bad_house_slots",
            {
                "houses.json": [
                    {
                        "id": "bad:house_x",
                        "kind": "house",
                        "name": "Bad House",
                        "has_traditions": True,
                        "book": "House Rules",
                        "verified": False,
                        "grants": {
                            "slots": [
                                {
                                    "key": "minor_virtue",
                                    "name": "Wrong",
                                    "kind": "flaw",
                                    "size": "major",
                                },
                                {
                                    "key": "major_virtue",
                                    "name": "M",
                                    "kind": "virtue",
                                    "size": "major",
                                    "outside_category": "hermetic",
                                },
                                {
                                    "key": "major_flaw",
                                    "name": "F",
                                    "kind": "flaw",
                                    "size": "major",
                                    "category": "hermetic",
                                },
                            ]
                        },
                    }
                ]
            },
        ),
    ):
        bad_dir = write_content_pack(tmp_path / label, files, name="bad")
        with pytest.raises(CatalogError):
            load_pack(bad_dir, base=base)

    char_missing_house = Character(
        id="ch-oh",
        name="OutHouse",
        type="magus",
        house="missing:house_trad",
        tradition_id="tradition_beast_masters",
        virtues_and_flaws=(
            TakenEntry(
                id="vf_animal_ken",
                grant=Grant(
                    by="tradition_beast_masters",
                    by_tradition=True,
                    reason="required by Beast Masters",
                    book="Ars Magica Fifth Edition: Definitive Edition",
                    page=243,
                ),
            ),
        ),
    )
    chk_missing = check_tradition(
        RuleContext(
            saga=INFO, character=char_missing_house, place=NO_AURA, catalog=base
        )
    )
    assert chk_missing is not None and chk_missing.mark == "☞"
    assert "House isn't in play" in chk_missing.words


def test_required_no_room_switch_off_and_older_save_compatibility(
    tmp_path: Path,
) -> None:
    """Required entry with no room raises ✘; switching off a tradition drops it
    from offered_traditions while keeping members checked; older saves lacking
    tradition fields open unchanged."""
    base = load_definitive_edition()
    # Minor Magical Focus has most_copies=1, so holding a different focus leaves
    # no room for the tradition's required focus.
    no_room_pack = write_content_pack(
        tmp_path / "nr",
        {
            "traditions.json": [
                {
                    "id": "nr:wolf_cult",
                    "kind": "magical_tradition",
                    "name": "Wolf Cult",
                    "text": "Requires Minor Magical Focus in wolves.",
                    "required": {
                        "entries": [
                            {
                                "id": "vf_minor_magical_focus",
                                "choices": [{"blank": "focus", "value": "wolves"}],
                            }
                        ]
                    },
                    "book": "House Rules",
                    "verified": False,
                }
            ]
        },
        name="nr",
    )
    catalog = load_pack(no_room_pack, base=base)
    path = new_saga(tmp_path, _magus("ch-m"), _magus("ch-n", "New"), info=INFO)

    with writer_on(path, catalog=catalog) as writer:
        _, v = _read_version(path, "ch-m")
        # Already holds Minor Magical Focus (bears) -> leaves no room for wolves!
        assert isinstance(
            writer.submit(
                TakeVirtueOrFlaw(
                    actor=Desk(),
                    read=RecordsRead({"ch-m": v}),
                    character_id="ch-m",
                    entry=FOCUS_BEARS,
                )
            ).result(5),
            Applied,
        )
        _, v = _read_version(path, "ch-m")
        assert isinstance(
            writer.submit(
                ChooseHouse(
                    actor=Desk(),
                    read=RecordsRead({"ch-m": v}),
                    character_id="ch-m",
                    house="house_ex_miscellanea",
                    tradition_id="nr:wolf_cult",
                )
            ).result(5),
            Applied,
        )
        char, _ = _read_version(path, "ch-m")
        chk = check_tradition(
            RuleContext(saga=INFO, character=char, place=NO_AURA, catalog=catalog)
        )
        assert chk is not None and chk.mark == "✘"
        assert "no room" in chk.words

        # Switch off nr:wolf_cult: dropped from offered_traditions, new joiner
        # refused, existing member keeps it and stays checked (and can re-choose).
        assert isinstance(
            writer.submit(
                SwitchTradition(
                    actor=Desk(), tradition_id="nr:wolf_cult", offered=False
                )
            ).result(5),
            Applied,
        )
        with SagaReader.open(path) as saga:
            info_off = saga.info()
        assert "nr:wolf_cult" not in {
            t.id
            for t in offered_traditions(
                RuleContext(
                    saga=info_off, character=char, place=NO_AURA, catalog=catalog
                )
            )
        }
        _, vn = _read_version(path, "ch-n")
        assert_refused_unchanged(
            writer,
            path,
            ChooseTradition(
                actor=Desk(),
                read=RecordsRead({"ch-n": vn}),
                character_id="ch-n",
                tradition_id="nr:wolf_cult",
            ),
            reason="invalid",
        )

    # Older .armarius save compatibility: strip new fields from saga, character,
    # and a held Grant in SQLite and confirm SagaReader opens unchanged.
    with sqlite3.connect(path) as conn:
        row = conn.execute("SELECT body FROM saga").fetchone()
        saga_body = json.loads(row[0])
        saga_body.pop("unoffered_traditions", None)
        conn.execute("UPDATE saga SET body = ?", (json.dumps(saga_body),))

        for cid in ("ch-m", "ch-n"):
            ch_row = conn.execute(
                "SELECT body FROM character WHERE id = ?", (cid,)
            ).fetchone()
            ch_body = json.loads(ch_row[0])
            if cid == "ch-n":
                ch_body.pop("tradition_id", None)
                ch_body.pop("tradition_name", None)
            for taken in ch_body.get("virtues_and_flaws", ()):
                if isinstance(taken.get("grant"), dict):
                    taken["grant"].pop("by_tradition", None)
            conn.execute(
                "UPDATE character SET body = ? WHERE id = ?",
                (json.dumps(ch_body), cid),
            )
        conn.commit()

    with SagaReader.open(path) as saga:
        assert saga.info().unoffered_traditions == ()
        older = saga.get(Character, "ch-n").record
        assert older.tradition_id is None
        assert older.tradition_name == ""
        assert belongs_to_tradition(older) is False
        assert saga.get(Character, "ch-m").record.virtues_and_flaws
