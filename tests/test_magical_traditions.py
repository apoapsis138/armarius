"""Magical traditions: catalog kind, paid required-entry ownership, choosing,
leaving, switching, and threat-model controls (DE pp. 46, 83, 243-246)."""

from __future__ import annotations

import json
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
    Catalog,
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
    Create,
    Desk,
    DropVirtueOrFlaw,
    Put,
    RecordsRead,
    RemoveSource,
    Seat,
    SpendCreationXp,
    SwitchSource,
    SwitchTradition,
    TakeVirtueOrFlaw,
)
from armarius.records import (
    AbilityXp,
    Character,
    Chosen,
    Grant,
)
from armarius.remote.protocol import WireProtocolError, decode_client_message
from armarius.rules import (
    NO_AURA,
    Pick,
    RuleContext,
    belongs_to_tradition,
    check_tradition,
)
from armarius.store import SagaReader

FOCUS_WOLVES = EntryRef(
    id="vf_minor_magical_focus",
    choices=(Chosen(blank="focus", value="wolves"),),
)


def _sample_tradition_pack(tmp_path: Path) -> Path:
    """A minimal valid pack with one tradition that requires paid entries and
    one with an 'or similar' swap."""
    return write_content_pack(
        tmp_path / "trad_pack",
        {
            "traditions.json": [
                {
                    "id": "tpack:beast_like",
                    "kind": "magical_tradition",
                    "name": "Hound Masters",
                    "text": "Wilderness summoners of hounds.",
                    "house_gifts": [
                        {
                            "slot": "minor_virtue",
                            "entry": {
                                "id": "vf_inoffensive_to_beings",
                                "choices": [{"blank": "beings", "value": "animals"}],
                            },
                        },
                        {
                            "slot": "major_virtue",
                            "entry": {"id": "vf_summon_animals"},
                        },
                        {
                            "slot": "major_flaw",
                            "entry": {"id": "vf_study_requirement"},
                        },
                    ],
                    "required": {
                        "entries": [
                            {"id": "vf_animal_ken"},
                            {
                                "id": "vf_incompatible_arts",
                                "choices": [
                                    {"blank": "first technique", "value": "muto"},
                                    {"blank": "first form", "value": "corpus"},
                                    {"blank": "second technique", "value": "perdo"},
                                    {"blank": "second form", "value": "animal"},
                                ],
                            },
                        ],
                        "slots": [
                            {
                                "key": "focus",
                                "name": "Minor Magical Focus",
                                "kind": "virtue",
                                "size": "minor",
                                "category": "hermetic",
                                "entry": "vf_minor_magical_focus",
                                "about": "a specific group of animals",
                            }
                        ],
                    },
                    "book": "House Rules",
                    "verified": False,
                },
                {
                    "id": "tpack:storm_like",
                    "kind": "magical_tradition",
                    "name": "Gale Witches",
                    "text": "Weather witches who call the winds.",
                    "house_gifts": [
                        {
                            "slot": "minor_virtue",
                            "entry": {
                                "id": "vf_affinity_with_art",
                                "choices": [{"blank": "art", "value": "auram"}],
                            },
                        },
                        {
                            "slot": "major_virtue",
                            "entry": {"id": "vf_whistle_up_the_wind"},
                            "or_similar": "a weather Virtue",
                        },
                        {
                            "slot": "major_flaw",
                            "entry": {
                                "id": "vf_necessary_condition",
                                "choices": [
                                    {
                                        "blank": "condition",
                                        "value": "tools for their magic to work",
                                    }
                                ],
                            },
                        },
                    ],
                    "book": "House Rules",
                    "verified": False,
                },
            ]
        },
        name="tpack",
    )


def _with_sample_pack(tmp_path: Path) -> tuple[Path, Catalog]:
    base = load_definitive_edition()
    catalog = load_pack(_sample_tradition_pack(tmp_path), base=base)
    path = new_saga(
        tmp_path,
        Character(
            id="ch-ana",
            name="Ana",
            owner="ana",
            type="magus",
            play_state="In Creation",
            known=True,
            year_of_birth=1195,
        ),
        Character(
            id="ch-ben",
            name="Ben",
            owner="ben",
            type="magus",
            play_state="In Play",
            known=True,
            year_of_birth=1195,
        ),
        Character(
            id="ch-hidden",
            name="Secret Magus",
            owner="other",
            type="magus",
            play_state="In Creation",
            known=False,
            storyguide_id="other",
            year_of_birth=1195,
        ),
        info=INFO,
    )
    return path, catalog


def test_paid_required_entry_ownership_and_leave_preserves_preexisting_and_xp(
    tmp_path: Path,
) -> None:
    """A required entry bought before joining stays unmarked and survives
    leaving, while tradition-added required entries go on leave and
    player-spent Ability XP stays (DE p. 243)."""
    path, catalog = _with_sample_pack(tmp_path)
    with writer_on(path, catalog=catalog) as writer:
        # Ana buys Animal Ken BEFORE joining the tradition (paid, unmarked).
        with SagaReader.open(path) as saga:
            v = saga.get(Character, "ch-ana").version
        bought = writer.submit(
            TakeVirtueOrFlaw(
                actor=Desk(),
                read=RecordsRead({"ch-ana": v}),
                character_id="ch-ana",
                entry=EntryRef(id="vf_animal_ken"),
            )
        ).result(5)
        assert isinstance(bought, Applied)
        with SagaReader.open(path) as saga:
            before_join = saga.get(Character, "ch-ana")
        preexisting_id = before_join.record.virtues_and_flaws[0].copy_id

        # Join House Ex Miscellanea with Hound Masters.
        joined = writer.submit(
            ChooseHouse(
                actor=Desk(),
                read=RecordsRead({"ch-ana": before_join.version}),
                character_id="ch-ana",
                house="house_ex_miscellanea",
                tradition_id="tpack:beast_like",
                tradition_picks=(Pick(choice="focus", entry=FOCUS_WOLVES),),
            )
        ).result(5)
        assert isinstance(joined, Applied)
        with SagaReader.open(path) as saga:
            after_join = saga.get(Character, "ch-ana")
        ch = after_join.record
        assert belongs_to_tradition(ch, "tpack:beast_like")
        by_id = {t.id: t for t in ch.virtues_and_flaws}
        # Pre-existing Animal Ken stayed unmarked with its original copy_id.
        assert by_id["vf_animal_ken"].copy_id == preexisting_id
        assert by_id["vf_animal_ken"].grant is None
        # Newly added required entries are marked by_tradition=True.
        assert by_id["vf_incompatible_arts"].grant is not None
        assert by_id["vf_incompatible_arts"].grant.by_tradition is True
        assert by_id["vf_minor_magical_focus"].grant is not None
        assert by_id["vf_minor_magical_focus"].grant.by_tradition is True
        # House-three entries stay House gifts (by_house=True, not by_tradition).
        for house_entry in (
            "vf_inoffensive_to_beings",
            "vf_summon_animals",
            "vf_study_requirement",
        ):
            grant = by_id[house_entry].grant
            assert grant is not None and grant.by_house and not grant.by_tradition

        # Spend creation XP in Summon Animals, then leave the tradition.
        spent = writer.submit(
            SpendCreationXp(
                actor=Desk(),
                read=RecordsRead({"ch-ana": after_join.version}),
                character_id="ch-ana",
                budget="stage_apprenticeship",
                target="ab_summon_animals",
                amount=10,
            )
        ).result(5)
        assert isinstance(spent, Applied)
        with SagaReader.open(path) as saga:
            v = saga.get(Character, "ch-ana").version
        left = writer.submit(
            ChooseTradition(
                actor=Desk(),
                read=RecordsRead({"ch-ana": v}),
                character_id="ch-ana",
                tradition_id=None,
            )
        ).result(5)
        assert isinstance(left, Applied)
        with SagaReader.open(path) as saga:
            after_leave = saga.get(Character, "ch-ana").record
        assert not belongs_to_tradition(after_leave)
        # Pre-existing Animal Ken stayed; tradition-added required entries went.
        kept_ids = [t.id for t in after_leave.virtues_and_flaws]
        assert kept_ids == ["vf_animal_ken"]
        # Player-spent XP in Summon Animals stayed; granted 5 xp went.
        summon_ab = next(
            a for a in after_leave.abilities if a.id == "ab_summon_animals"
        )
        assert (summon_ab.xp, summon_ab.granted_xp, summon_ab.grants) == (10, 0, ())

        # Re-join and drop Animal Ken -> check_tradition reports ✘.
        with SagaReader.open(path) as saga:
            v = saga.get(Character, "ch-ana").version
        rejoined = writer.submit(
            ChooseTradition(
                actor=Desk(),
                read=RecordsRead({"ch-ana": v}),
                character_id="ch-ana",
                tradition_id="tpack:beast_like",
                picks=(Pick(choice="focus", entry=FOCUS_WOLVES),),
            )
        ).result(5)
        assert isinstance(rejoined, Applied)
        with SagaReader.open(path) as saga:
            stored = saga.get(Character, "ch-ana")
        ak_copy = next(
            t.copy_id
            for t in stored.record.virtues_and_flaws
            if t.id == "vf_animal_ken"
        )
        dropped = writer.submit(
            DropVirtueOrFlaw(
                actor=Desk(),
                read=RecordsRead({"ch-ana": stored.version}),
                character_id="ch-ana",
                copy_id=ak_copy,
            )
        ).result(5)
        assert isinstance(dropped, Applied)
        trad_checks = [c for c in dropped.checks if c.step == "Tradition"]
        assert trad_checks and trad_checks[0].mark == "✘"


def test_who_may_choose_or_switch_a_tradition_and_in_play_rules(
    tmp_path: Path,
) -> None:
    """Threat-model control: player chooses own character's tradition In Creation
    only; In Play is storyguide-only and changes membership alone; SwitchTradition
    is storyguide-only."""
    path, catalog = _with_sample_pack(tmp_path)
    with writer_on(path, catalog=catalog) as writer:
        writer.admit("ana", "player")
        writer.admit("ben", "player")
        writer.admit("sg", "storyguide")

        with SagaReader.open(path) as saga:
            v_ana = saga.get(Character, "ch-ana").version
            v_ben = saga.get(Character, "ch-ben").version
            v_hidden = saga.get(Character, "ch-hidden").version

        # Ana can choose her own character's tradition In Creation.
        ok = writer.submit(
            ChooseTradition(
                actor=Seat("ana"),
                read=RecordsRead({"ch-ana": v_ana}),
                character_id="ch-ana",
                tradition_id="tpack:beast_like",
            )
        ).result(5)
        assert isinstance(ok, Applied)

        # Ana cannot choose Ben's or a hidden character's tradition.
        for target_id, ver in (("ch-ben", v_ben), ("ch-hidden", v_hidden)):
            assert_refused_unchanged(
                writer,
                path,
                ChooseTradition(
                    actor=Seat("ana"),
                    read=RecordsRead({target_id: ver}),
                    character_id=target_id,
                    tradition_id="tpack:beast_like",
                ),
                reason="not permitted",
            )

        # Ben cannot change his own character's tradition In Play.
        assert_refused_unchanged(
            writer,
            path,
            ChooseTradition(
                actor=Seat("ben"),
                read=RecordsRead({"ch-ben": v_ben}),
                character_id="ch-ben",
                tradition_id="tpack:beast_like",
            ),
            reason="not permitted",
        )

        # Storyguide CAN change Ben's tradition In Play (membership only, picks refused).
        assert_refused_unchanged(
            writer,
            path,
            ChooseTradition(
                actor=Seat("sg"),
                read=RecordsRead({"ch-ben": v_ben}),
                character_id="ch-ben",
                tradition_id="tpack:beast_like",
                picks=(Pick(choice="focus", entry=FOCUS_WOLVES),),
            ),
            reason="invalid",
        )
        in_play = writer.submit(
            ChooseTradition(
                actor=Seat("sg"),
                read=RecordsRead({"ch-ben": v_ben}),
                character_id="ch-ben",
                tradition_id="tpack:beast_like",
            )
        ).result(5)
        assert isinstance(in_play, Applied)
        with SagaReader.open(path) as saga:
            ben = saga.get(Character, "ch-ben").record
        assert ben.tradition_id == "tpack:beast_like"
        assert ben.virtues_and_flaws == ()

        # Only storyguide may switch a tradition on or off.
        assert_refused_unchanged(
            writer,
            path,
            SwitchTradition(
                actor=Seat("ana"), tradition_id="tpack:beast_like", offered=False
            ),
            reason="not permitted",
        )
        switched = writer.submit(
            SwitchTradition(
                actor=Seat("sg"), tradition_id="tpack:beast_like", offered=False
            )
        ).result(5)
        assert isinstance(switched, Applied)
        with SagaReader.open(path) as saga:
            assert "tpack:beast_like" in saga.info().unoffered_traditions


def test_tradition_fields_and_grants_are_closed_to_plain_edits(
    tmp_path: Path,
) -> None:
    """Threat-model control: tradition_id, tradition_name, and Grant.by_tradition
    cannot be forged by a player's Put/Create; Character enforces mutual exclusion;
    storyguide edits refuse unknown or wrong-kind tradition_id."""
    with pytest.raises(ValueError, match="both"):
        Character(
            id="ch-bad",
            name="Bad",
            tradition_id="tpack:beast_like",
            tradition_name="Quick",
        )

    path, catalog = _with_sample_pack(tmp_path)
    with writer_on(path, catalog=catalog) as writer:
        writer.admit("ana", "player")
        writer.admit("sg", "storyguide")
        with SagaReader.open(path) as saga:
            stored = saga.get(Character, "ch-ana")

        # Player cannot set tradition_id, tradition_name, or by_tradition grant via Put.
        for bad_record in (
            replace(stored.record, tradition_id="tpack:beast_like"),
            replace(stored.record, tradition_name="Storm Callers"),
            replace(
                stored.record,
                abilities=(
                    AbilityXp(
                        id="ab_awareness",
                        xp=5,
                        granted_xp=5,
                        grants=(
                            Grant(
                                by="tpack:beast_like",
                                by_tradition=True,
                                reason="forged",
                                book="House Rules",
                            ),
                        ),
                    ),
                ),
            ),
        ):
            assert_refused_unchanged(
                writer,
                path,
                Put(
                    actor=Seat("ana"),
                    read=RecordsRead({"ch-ana": stored.version}),
                    record=bad_record,
                    words="Edit.",
                ),
                reason="invalid",
            )
            assert_refused_unchanged(
                writer,
                path,
                Create(
                    actor=Seat("ana"),
                    record=replace(bad_record, id=""),
                    words="Create.",
                ),
                reason="invalid",
            )

        # Storyguide Put refuses unknown or wrong-kind tradition_id.
        for bad_id in ("tpack:does_not_exist", "house_ex_miscellanea"):
            assert_refused_unchanged(
                writer,
                path,
                Put(
                    actor=Seat("sg"),
                    read=RecordsRead({"ch-ana": stored.version}),
                    record=replace(stored.record, tradition_id=bad_id),
                    words="Edit.",
                ),
                reason="invalid",
            )


def test_tradition_refusals_and_wire_limits_leave_saga_unchanged(
    tmp_path: Path,
) -> None:
    """Threat-model control: non-similar swaps, unoffered traditions, oversized
    names/picks, mutual exclusion on wire, and unknown SwitchTradition wire type
    are refused cleanly."""
    path, catalog = _with_sample_pack(tmp_path)
    with writer_on(path, catalog=catalog) as writer:
        # Non-Major or non-Supernatural swap on Tempestaria-like tradition is refused.
        with SagaReader.open(path) as saga:
            v = saga.get(Character, "ch-ana").version
        for bad_swap in ("vf_gentle_gift", "vf_animal_ken", "vf_tough"):
            assert_refused_unchanged(
                writer,
                path,
                ChooseHouse(
                    actor=Desk(),
                    read=RecordsRead({"ch-ana": v}),
                    character_id="ch-ana",
                    house="house_ex_miscellanea",
                    tradition_id="tpack:storm_like",
                    picks=(Pick(choice="major_virtue", entry=EntryRef(id=bad_swap)),),
                ),
                reason="invalid",
            )

        # Queued ChooseTradition submitted right behind SwitchTradition(offered=False)
        # refuses cleanly and leaves the character and change_counter untouched.
        off_fut = writer.submit(
            SwitchTradition(
                actor=Desk(), tradition_id="tpack:storm_like", offered=False
            )
        )
        queued_fut = writer.submit(
            ChooseTradition(
                actor=Desk(),
                read=RecordsRead({"ch-ana": v}),
                character_id="ch-ana",
                tradition_id="tpack:storm_like",
            )
        )
        assert isinstance(off_fut.result(5), Applied)
        with SagaReader.open(path) as saga:
            after_switch = saga.change_counter
        queued_res = queued_fut.result(5)
        assert not isinstance(queued_res, Applied)
        with SagaReader.open(path) as saga:
            assert saga.change_counter == after_switch
            assert saga.get(Character, "ch-ana").record.tradition_id is None
        assert_refused_unchanged(
            writer,
            path,
            ChooseTradition(
                actor=Desk(),
                read=RecordsRead({"ch-ana": v}),
                character_id="ch-ana",
                tradition_id="tpack:storm_like",
            ),
            reason="invalid",
        )

    # Wire decoder limits & refusals.
    base_msg: dict[str, Any] = {
        "type": "choose_tradition",
        "request_id": "r1",
        "character_id": "ch-ana",
        "read": {"ch-ana": 1},
        "as_role": "player",
    }
    for bad_msg in (
        {**base_msg, "tradition_id": "tpack:a", "tradition_name": "Both"},
        {**base_msg, "tradition_name": "x" * 201},
        {
            **base_msg,
            "picks": [{"choice": f"c{i}", "id": "vf_tough"} for i in range(21)],
        },
        {
            "type": "switch_tradition",
            "request_id": "r2",
            "tradition_id": "tpack:storm_like",
            "offered": False,
            "as_role": "storyguide",
        },
    ):
        with pytest.raises(WireProtocolError) as raised:
            decode_client_message(json.dumps(bad_msg).encode("utf-8"))
        assert raised.value.code == "malformed"


def test_magical_tradition_pack_validation_refuses_bad_entries(
    tmp_path: Path,
) -> None:
    """Threat-model control: packs with unknown entries, slot mismatches,
    incomplete house_gifts, or shipped id collisions are refused whole."""
    base = load_definitive_edition()
    bad_cases: list[tuple[str, dict[str, Any]]] = [
        (
            "unknown_entry",
            {
                "id": "bad:t1",
                "kind": "magical_tradition",
                "name": "Bad",
                "required": {"entries": [{"id": "vf_no_such_thing"}]},
                "book": "Bad Pack",
                "verified": False,
            },
        ),
        (
            "incomplete_house_gifts",
            {
                "id": "bad:t2",
                "kind": "magical_tradition",
                "name": "Incomplete",
                "house_gifts": [
                    {"slot": "minor_virtue", "entry": {"id": "vf_subtle_magic"}}
                ],
                "book": "Bad Pack",
                "verified": False,
            },
        ),
        (
            "wrong_slot_kind",
            {
                "id": "bad:t3",
                "kind": "magical_tradition",
                "name": "Wrong Slot",
                "house_gifts": [
                    {"slot": "minor_virtue", "entry": {"id": "vf_tough"}},
                    {"slot": "major_virtue", "entry": {"id": "vf_summon_animals"}},
                    {"slot": "major_flaw", "entry": {"id": "vf_study_requirement"}},
                ],
                "book": "Bad Pack",
                "verified": False,
            },
        ),
        (
            "unprefixed_id",
            {
                "id": "tradition_stolen",
                "kind": "magical_tradition",
                "name": "Stolen",
                "book": "Bad Pack",
                "verified": False,
            },
        ),
    ]
    for label, entry in bad_cases:
        pack_dir = write_content_pack(
            tmp_path / label, {"traditions.json": [entry]}, name="bad"
        )
        with pytest.raises(CatalogError):
            load_pack(pack_dir, base=base)


def test_tradition_source_holders_and_out_of_play_checks(tmp_path: Path) -> None:
    """Threat-model control: Saga source removal counts tradition members without
    disclosing hidden characters; disabling a source keeps members and marks the
    tradition unchecked."""
    pack_dir = _sample_tradition_pack(tmp_path)
    entries = source_entries(read_pack(pack_dir))
    path = new_saga(
        tmp_path,
        Character(
            id="ch-ana",
            name="Ana",
            owner="ana",
            type="magus",
            play_state="In Creation",
            known=True,
        ),
        Character(
            id="ch-secret",
            name="Hidden Maga",
            type="magus",
            play_state="In Creation",
            known=False,
            storyguide_id="other",
        ),
        info=INFO,
    )
    with writer_on(path, catalog=load_definitive_edition()) as writer:
        writer.admit("sg", "storyguide")
        writer.admit("other", "storyguide")
        added = writer.submit(
            AddSource(
                actor=Desk(),
                prefix="tpack",
                abbreviation="TP",
                title="Tradition Pack",
                entries=entries,
            )
        ).result(5)
        assert isinstance(added, Applied)
        with SagaReader.open(path) as saga:
            source_id = saga.saga_sources()[0].id
            v_ana = saga.get(Character, "ch-ana").version
            v_sec = saga.get(Character, "ch-secret").version

        assert isinstance(
            writer.submit(
                ChooseTradition(
                    actor=Desk(),
                    read=RecordsRead({"ch-ana": v_ana}),
                    character_id="ch-ana",
                    tradition_id="tpack:beast_like",
                )
            ).result(5),
            Applied,
        )
        assert isinstance(
            writer.submit(
                ChooseTradition(
                    actor=Seat("other"),
                    read=RecordsRead({"ch-secret": v_sec}),
                    character_id="ch-secret",
                    tradition_id="tpack:beast_like",
                )
            ).result(5),
            Applied,
        )

        # Removing source is refused, naming Ana and anonymising Hidden Maga.
        refused = assert_refused_unchanged(
            writer,
            path,
            RemoveSource(actor=Seat("sg"), source_id=source_id),
            reason="invalid",
        )
        assert "Ana" in refused.words
        assert "Hidden Maga" not in refused.words
        assert "A character another storyguide runs" in refused.words

        # Disabling source succeeds; members keep tradition and check reports out of play.
        disabled = writer.submit(
            SwitchSource(actor=Desk(), source_id=source_id, in_play=False)
        ).result(5)
        assert isinstance(disabled, Applied)
        with SagaReader.open(path) as saga:
            ana = saga.get(Character, "ch-ana").record
            out_catalog = saga_catalog(load_definitive_edition(), saga.saga_sources())
        assert ana.tradition_id == "tpack:beast_like"

        check = check_tradition(
            RuleContext(
                saga=INFO,
                character=ana,
                place=NO_AURA,
                catalog=out_catalog,
            )
        )
        assert check is not None
        assert check.mark == "☞"
        assert "out of play" in check.words
        assert isinstance(out_catalog.known("tpack:beast_like"), MagicalTradition)


def test_tradition_before_house_required_slot_flaw_and_unloaded_house(
    tmp_path: Path,
) -> None:
    """Tradition picked before House fills House-three + required on ChooseHouse;
    required OpenSlot ignores by_house copies and accepts multiple unmarked paid
    copies; dropped RequiredFlaw raises ✘; unloaded House refuses ChooseTradition."""
    base = load_definitive_edition()
    pack_dir = write_content_pack(
        tmp_path / "adv",
        {
            "traditions.json": [
                {
                    "id": "adv:order",
                    "kind": "magical_tradition",
                    "name": "Hedge Order",
                    "text": "Requires a Minor Hermetic Virtue and a RequiredFlaw.",
                    "house_gifts": [
                        {"slot": "minor_virtue", "entry": {"id": "vf_subtle_magic"}},
                        {"slot": "major_virtue", "entry": {"id": "vf_summon_animals"}},
                        {"slot": "major_flaw", "entry": {"id": "vf_study_requirement"}},
                    ],
                    "required": {
                        "slots": [
                            {
                                "key": "herm_v",
                                "name": "Minor Hermetic Virtue",
                                "kind": "virtue",
                                "size": "minor",
                                "category": "hermetic",
                            }
                        ],
                        "flaws": [
                            {
                                "key": "req_flaw",
                                "name": "Required Flaw",
                                "entry": {"id": "vf_weak_characteristics"},
                                "size": "minor",
                            }
                        ],
                    },
                    "book": "House Rules",
                    "verified": False,
                }
            ]
        },
        name="adv",
    )
    catalog = load_pack(pack_dir, base=base)
    out_house = Character(
        id="ch-oh",
        name="Out",
        type="magus",
        house="missing:house",
        tradition_id="tradition_beast_masters",
        play_state="In Creation",
        known=True,
    )
    path = new_saga(
        tmp_path,
        Character(
            id="ch-m",
            name="Maga",
            type="magus",
            play_state="In Creation",
            known=True,
            year_of_birth=1195,
        ),
        out_house,
        info=INFO,
    )
    with writer_on(path, catalog=catalog) as writer:
        with SagaReader.open(path) as saga:
            v = saga.get(Character, "ch-m").version
        assert isinstance(
            writer.submit(
                ChooseTradition(
                    actor=Desk(),
                    read=RecordsRead({"ch-m": v}),
                    character_id="ch-m",
                    tradition_id="adv:order",
                )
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
            v = saga.get(Character, "ch-m").version
        # House-three + RequiredFlaw added; free Subtle Magic must NOT satisfy herm_v slot.
        assert {
            t.id for t in char.virtues_and_flaws if t.grant and t.grant.by_house
        } == {"vf_subtle_magic", "vf_summon_animals", "vf_study_requirement"}
        chk_missing_slot = check_tradition(
            RuleContext(saga=INFO, character=char, place=NO_AURA, catalog=catalog)
        )
        assert chk_missing_slot is not None and chk_missing_slot.mark == "✘"

        # Buy two paid Minor Hermetic Virtues -> satisfies herm_v with no false ✘.
        for vid in ("vf_quiet_magic", "vf_inventive_genius"):
            assert isinstance(
                writer.submit(
                    TakeVirtueOrFlaw(
                        actor=Desk(),
                        read=RecordsRead({"ch-m": v}),
                        character_id="ch-m",
                        entry=EntryRef(id=vid),
                    )
                ).result(5),
                Applied,
            )
            with SagaReader.open(path) as saga:
                v = saga.get(Character, "ch-m").version
        with SagaReader.open(path) as saga:
            char = saga.get(Character, "ch-m").record
        chk_ok = check_tradition(
            RuleContext(saga=INFO, character=char, place=NO_AURA, catalog=catalog)
        )
        assert chk_ok is not None and chk_ok.mark == "✔"

        # Dropping the RequiredFlaw raises ✘ on check_tradition.
        req_f = next(
            t for t in char.virtues_and_flaws if t.id == "vf_weak_characteristics"
        )
        assert isinstance(
            writer.submit(
                DropVirtueOrFlaw(
                    actor=Desk(),
                    read=RecordsRead({"ch-m": v}),
                    character_id="ch-m",
                    copy_id=req_f.copy_id,
                )
            ).result(5),
            Applied,
        )
        with SagaReader.open(path) as saga:
            char = saga.get(Character, "ch-m").record
        chk_dropped = check_tradition(
            RuleContext(saga=INFO, character=char, place=NO_AURA, catalog=catalog)
        )
        assert chk_dropped is not None and chk_dropped.mark == "✘"

        # Unloaded pack House refuses In Creation ChooseTradition cleanly.
        with SagaReader.open(path) as saga:
            v_oh = saga.get(Character, "ch-oh").version
        assert_refused_unchanged(
            writer,
            path,
            ChooseTradition(
                actor=Desk(),
                read=RecordsRead({"ch-oh": v_oh}),
                character_id="ch-oh",
                tradition_id=None,
            ),
            reason="invalid",
        )
