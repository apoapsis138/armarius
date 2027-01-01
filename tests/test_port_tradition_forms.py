"""Port-layer tests for full magical tradition forms, warn-then-apply editing,
quick-to-full 'Write it in full' handoff, and moving saga traditions."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from conftest import writer_on
from sources_kit import (
    CITED,
    PACK_TRADITION,
    answer,
    bring_in,
    damage,
    pack,
    played,
    put_magi,
    set_tradition,
)

from armarius import port
from armarius.catalog import (
    LONG_TEXT,
    EntryRef,
    GivenAbility,
    load_definitive_edition,
)
from armarius.commands import (
    AddEmptySource,
    Applied,
    Desk,
    JoinHouse,
    MoveHouseRules,
    RemoveSource,
    SaveHouseRule,
    SaveTraditionAndJoin,
    SwitchSource,
    TraditionDraft,
)
from armarius.port.houses import EditHouseForm
from armarius.port.tradition_choices import OWN
from armarius.port.tradition_form import ConfirmTraditionEdit
from armarius.port.traditions import ChooseTraditionForm
from armarius.records import Chosen
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

TORTURE_TRADITION: dict[str, Any] = {
    **CITED,
    "id": "torture:tricky",
    "kind": "magical_tradition",
    "name": "Tricky Wardens",
    "text": "Tests every tricky round-trip shape.",
    "founder": "Bede",
    "house_gifts": [
        {"slot": "major_flaw", "entry": {"id": "vf_study_requirement"}},
        {
            "slot": "minor_virtue",
            "entry": {
                "id": "vf_guest_of_house_criamon",
                "choices": [{"blank": "house of origin", "value": "house_bonisagus"}],
            },
        },
        {"slot": "major_virtue", "entry": {"id": "vf_summon_animals"}},
    ],
    "required": {
        "entries": [
            {
                "id": "vf_careless_with_ability",
                "choices": [
                    {"blank": "ability", "value": "ab_area_lore", "detail": "Rhine"}
                ],
            },
            {
                "id": "vf_corrupted_abilities",
                "choices": [{"blank": "abilities", "value": "ab_awareness"}],
            },
        ],
    },
    "suggested": [
        {"id": "vf_sufi", "choices": [{"blank": "type", "value": "social_status"}]},
        {"id": "vf_minor_magical_focus"},
        {"id": "vf_summon_animals"},
    ],
}
DORMANT_ENTRIES: tuple[dict[str, Any], ...] = (
    {
        **CITED,
        "id": "dormant:minor_h",
        "kind": "virtue",
        "name": "Dormant Minor",
        "size": "minor",
        "category": "hermetic",
        "text": "Minor.",
    },
    {
        **CITED,
        "id": "dormant:major_nh",
        "kind": "virtue",
        "name": "Dormant Major",
        "size": "major",
        "category": "general",
        "text": "Major.",
    },
    {
        **CITED,
        "id": "dormant:flaw_h",
        "kind": "flaw",
        "name": "Dormant Flaw",
        "size": "major",
        "category": "hermetic",
        "text": "Flaw.",
    },
    {
        **CITED,
        "id": "dormant:marsh",
        "kind": "magical_tradition",
        "name": "Dormant Tradition",
        "text": "Lives in a disabled source.",
        "founder": "Old",
        "house_gifts": [
            {"slot": "minor_virtue", "entry": {"id": "dormant:minor_h"}},
            {"slot": "major_virtue", "entry": {"id": "dormant:major_nh"}},
            {"slot": "major_flaw", "entry": {"id": "dormant:flaw_h"}},
        ],
        "required": {"entries": [{"id": "vf_guest_of_house_criamon"}]},
    },
)


def _assert_tricky_and_dormant_round_trips(tmp_path: Path, path: Path) -> None:
    with writer_on(path) as writer:
        t_src = bring_in(
            writer,
            pack(tmp_path, TORTURE_TRADITION, name="torture"),
            "TP",
            "Torture Pack",
        )
        d_src = bring_in(
            writer,
            pack(tmp_path, *DORMANT_ENTRIES, name="dormant"),
            "DP",
            "Dormant Pack",
        )
        assert isinstance(
            answer(writer, SwitchSource(actor=Desk(), source_id=d_src, in_play=False)),
            Applied,
        )
        cat2 = played(writer, path)
    set_tradition(path, "torture:tricky", "ch-ana")
    with SagaReader.open(path) as saga:
        t_req = port.EditTraditionForm(
            source_id=t_src, entry_id="torture:tricky"
        ).request(saga, DESKTOP, cat2)
        d_req = port.EditTraditionForm(
            source_id=d_src, entry_id="dormant:marsh"
        ).request(saga, DESKTOP, cat2)
    assert t_req is not None and d_req is not None
    t_asked = t_req.asked()
    t_cmd = t_req.command(
        {**{q.key: q.now for q in t_asked.questions}, "founder": "Bede II"}
    )
    assert isinstance(t_cmd, SaveHouseRule) and t_cmd.confirm_at is None
    assert isinstance(t_cmd.draft, TraditionDraft)
    assert t_cmd.draft.required_entries == (
        EntryRef(
            id="vf_careless_with_ability",
            choices=(Chosen(blank="ability", value="ab_area_lore", detail="Rhine"),),
        ),
        EntryRef(
            id="vf_corrupted_abilities",
            choices=(Chosen(blank="abilities", value="ab_awareness"),),
        ),
    )
    assert [r.id for r in t_cmd.draft.suggested] == [
        "vf_sufi",
        "vf_minor_magical_focus",
        "vf_summon_animals",
    ]
    assert t_cmd.draft.suggested[1].choices == ()
    t_base = {q.key: q.now for q in t_asked.questions}
    cleared = t_req.command(
        {
            **t_base,
            "house_minor_virtue:vf_guest_of_house_criamon:house of origin": "(none)",
        }
    )
    assert isinstance(cleared, ConfirmTraditionEdit)
    assert isinstance(cleared.command.draft, TraditionDraft)
    minor = next(
        g for g in cleared.command.draft.house_gifts if g.slot == "minor_virtue"
    )
    assert minor.entry == EntryRef(id="vf_guest_of_house_criamon")
    for blank_vf in (
        "vf_minor_magical_focus",
        "vf_puissant_ability",
        "vf_necessary_aura",
        "vf_guest_of_house_criamon",
        "vf_corrupted_abilities",
    ):
        sugg_tick = t_req.tick(t_base, "suggested", blank_vf, ())
        sugg_asked = sugg_tick.asked()
        assert sugg_asked.problem == "", (blank_vf, sugg_asked.problem)
        ticked = sugg_tick.command({q.key: q.now for q in sugg_asked.questions})
        assert ticked == port.Ticked(value=blank_vf, answers=())
    over_tick = t_req.tick(t_base, "suggested", "vf_restricted_learning", ())
    too_many = tuple(
        port.Ticked(value=ab)
        for ab in (
            "ab_animal_handling",
            "ab_athletics",
            "ab_awareness",
            "ab_bargain",
            "ab_brawl",
            "ab_charm",
        )
    )
    assert over_tick.asked({"five abilities": too_many}).problem != ""

    d_asked = d_req.asked()
    d_cmd = d_req.command(
        {**{q.key: q.now for q in d_asked.questions}, "founder": "New"}
    )
    assert isinstance(d_cmd, SaveHouseRule) and isinstance(d_cmd.draft, TraditionDraft)
    assert {g.entry.id for g in d_cmd.draft.house_gifts} == {
        "dormant:minor_h",
        "dormant:major_nh",
        "dormant:flaw_h",
    }
    assert d_cmd.draft.required_entries == (EntryRef(id="vf_guest_of_house_criamon"),)


def test_full_tradition_form_progressive_sections_house_pickers_and_long_summary(
    path: Path,
) -> None:
    """AddTraditionForm starts with always-shown optional House pickers (no
    secret warning), reveals optional sections via 'Add a section…' until all
    three are shown, validates all-or-none House picks and long summaries, and
    returns None for a player."""
    catalog = load_definitive_edition()
    with SagaReader.open(path) as saga:
        assert (
            port.AddTraditionForm().request(saga, Viewer("ana", "player"), catalog)
            is None
        )
        req = port.AddTraditionForm().request(saga, DESKTOP, catalog)
    assert req is not None
    initial = req.asked()
    keys = [q.key for q in initial.questions]
    assert "source" not in keys
    assert "House Rules (HR)" in initial.says
    assert "Every player can read" not in initial.says
    assert "Every player can read" not in initial.advice
    assert {"house_minor_virtue", "house_major_virtue", "house_major_flaw"} <= set(keys)
    assert "add_section_1" in keys
    assert not ({"year_founded", "culture", "favored_tribunals"} & set(keys))

    again = {q.key: q.listing for q in req.asked({"name": "Fen-Wardens"}).questions}
    long_lists = ("house_minor_virtue", "required_entries", "required_abilities")
    for question in initial.questions:
        if question.key in long_lists:
            first, second = question.listing, again[question.key]
            assert first is not None and second is not None
            # The first House row is "none", which isn't a catalog entry.
            rows = zip(first.entries[1:], second.entries[1:], strict=True)
            assert all(one is other for one, other in rows), question.key

    half = req.asked(
        {"name": "Fen-Wardens", "house_major_virtue": "vf_whistle_up_the_wind"}
    )
    assert "major_or_similar" in {q.key for q in half.questions}
    assert "Fill all three" in half.problem

    g1 = req.asked({"add_section_1": "year_founded"})
    assert "year_founded" in {q.key for q in g1.questions}
    assert "add_section_2" in {q.key for q in g1.questions}
    g3 = req.asked(
        {
            "add_section_1": "year_founded",
            "add_section_2": "culture",
            "add_section_3": "favored_tribunals",
        }
    )
    g3_keys = {q.key for q in g3.questions}
    assert {"year_founded", "culture", "favored_tribunals"} <= g3_keys
    assert not any(k.startswith("add_section_") for k in g3_keys)

    long_asked = req.asked({"name": "Long", "text": "L" * (LONG_TEXT + 10)})
    assert "summary" in {q.key for q in long_asked.questions}
    answers: dict[str, port.Answer] = {
        q.key: q.now
        for q in req.asked(
            {
                "name": "Long",
                "text": "L" * (LONG_TEXT + 10),
                "summary": "Short.",
                "add_section_1": "year_founded",
                "year_founded": "1140",
            }
        ).questions
    }
    cmd = req.command(answers)
    assert isinstance(cmd, SaveHouseRule)
    assert isinstance(cmd.draft, TraditionDraft)
    assert (cmd.draft.name, cmd.draft.summary, cmd.draft.year_founded) == (
        "Long",
        "Short.",
        "1140",
    )


def test_edit_tradition_form_warns_only_on_rule_change_and_notes_unexposed_fields(
    tmp_path: Path, path: Path
) -> None:
    """EditTraditionForm saves prose changes directly, returns a confirmation
    form naming readable members + 'A character another storyguide runs' when
    House/Required entries change on a held tradition, notes unexposed pack
    fields, and refuses unreadable traditions immediately."""
    put_magi(path)
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, PACK_TRADITION))
        cat = played(writer, path)
    trad_id = "practice:pack_wardens"
    set_tradition(path, trad_id, "ch-ana", "ch-hidden")

    with SagaReader.open(path) as saga:
        req = port.EditTraditionForm(source_id=src_id, entry_id=trad_id).request(
            saga, DESKTOP, cat
        )
    assert req is not None
    initial = req.asked()
    assert "Ana" in initial.advice and "another storyguide" in initial.advice
    assert "Secret Magus" not in initial.advice
    assert any("required choices" in p.lead for p in initial.passages)

    base = {q.key: q.now for q in initial.questions}
    prose_cmd = req.command({**base, "founder": "New Founder"})
    assert isinstance(prose_cmd, SaveHouseRule) and prose_cmd.confirm_at is None

    rule_next = req.command({**base, "house_minor_virtue": "vf_quiet_magic"})
    assert isinstance(rule_next, ConfirmTraditionEdit)
    with SagaReader.open(path) as saga:
        confirm_req = rule_next.request(saga, DESKTOP, cat)
    assert confirm_req is not None
    confirm_asked = confirm_req.asked()
    assert "Ana" in confirm_asked.says
    assert "A character another storyguide runs" in confirm_asked.says
    assert "Secret Magus" not in confirm_asked.says
    confirmed_cmd = confirm_req.command({})
    assert isinstance(confirmed_cmd, SaveHouseRule)
    assert confirmed_cmd.confirm_at is not None

    with SagaReader.open(path) as saga:
        switch_req = port.SwitchSourceForm(source_id=src_id, in_play=False).request(
            saga, DESKTOP, cat
        )
    assert switch_req is not None
    switch_says = switch_req.asked().says
    assert "Ana" in switch_says
    assert "A character another storyguide runs" in switch_says
    assert "Secret Magus" not in switch_says
    _assert_tricky_and_dormant_round_trips(tmp_path, path)

    with SagaReader.open(path) as saga:
        raw_entry = next(
            e for e in saga.saga_sources()[0].entries if e.id == trad_id
        ).entry
    damage(path, trad_id, {**json.loads(raw_entry), "unknown_future": 1})
    with SagaReader.open(path) as saga:
        bad_req = port.EditTraditionForm(source_id=src_id, entry_id=trad_id).request(
            saga, DESKTOP, cat
        )
    assert bad_req is not None and bad_req.asked().questions == ()


def test_quick_to_full_handoff_form_prefills_and_hidden_from_players(
    path: Path,
) -> None:
    """EditHouseForm and ChooseTraditionForm expose storyguide-only 'Write it
    in full' aside when A tradition of my own… is picked, prefilling Name and
    House picks into WriteTraditionForm; players never see it."""
    put_magi(path)
    catalog = load_definitive_edition()
    with SagaReader.open(path) as saga:
        sg_house = EditHouseForm(character_id="ch-ana").request(saga, DESKTOP, catalog)
        pl_house = EditHouseForm(character_id="ch-ana").request(
            saga, Viewer("ana", "player"), catalog
        )
        sg_trad = ChooseTraditionForm(character_id="ch-ana").request(
            saga, DESKTOP, catalog
        )
        pl_trad = ChooseTraditionForm(character_id="ch-ana").request(
            saga, Viewer("ana", "player"), catalog
        )
        # A seat can't write one, its storyguide's included.
        seat_house, seat_trad = (
            form.request(saga, Viewer("sg", "storyguide"), catalog)
            for form in (
                EditHouseForm(character_id="ch-ana"),
                ChooseTraditionForm(character_id="ch-ana"),
            )
        )
    assert sg_house and pl_house and sg_trad and pl_trad and seat_house and seat_trad

    given_house: dict[str, port.Answer] = {
        "house": "house_ex_miscellanea",
        "tradition": OWN,
        "tradition_name": "Fen-Wardens",
        "house_ex_miscellanea+minor_virtue:0": "vf_subtle_magic",
        "house_ex_miscellanea+major_virtue:0": "vf_entrancement",
        "house_ex_miscellanea+major_virtue:0:vf_entrancement:+associated with": "faerie",
        "house_ex_miscellanea+major_flaw:0": "vf_study_requirement",
    }
    sg_asked = sg_house.asked(given_house)
    assert sg_asked.aside is not None and sg_asked.aside.label == "Write it in full"
    assert pl_house.asked(given_house).aside is None
    assert seat_house.asked(given_house).aside is None
    assert (
        sg_house.asked({"house": "house_ex_miscellanea", "tradition": "(none)"}).aside
        is None
    )

    given_trad: dict[str, port.Answer] = {
        "tradition": OWN,
        "tradition_name": "Fen-Wardens",
    }
    assert sg_trad.asked(given_trad).aside is not None
    assert pl_trad.asked(given_trad).aside is None
    assert seat_trad.asked(given_trad).aside is None

    with SagaReader.open(path) as saga:
        assert (
            sg_asked.aside.form.request(saga, Viewer("ana", "player"), catalog) is None
        )
        write_req = sg_asked.aside.form.request(saga, DESKTOP, catalog)
    assert write_req is not None
    write_asked = write_req.asked()
    by_key = {q.key: q.now for q in write_asked.questions}
    assert by_key["name"] == "Fen-Wardens"
    assert by_key["house_minor_virtue"] == "vf_subtle_magic"
    assert by_key["house_major_virtue"] == "vf_entrancement"
    assert by_key["house_major_flaw"] == "vf_study_requirement"
    built = write_req.command({q.key: q.now for q in write_asked.questions})
    assert isinstance(built, SaveTraditionAndJoin)
    assert built.with_house == JoinHouse(house="house_ex_miscellanea")
    assert any(
        p.choice == "major_virtue"
        and p.entry.id == "vf_entrancement"
        and p.realm == "faerie"
        for p in built.house_picks
    )

    # In Play character or non-Ex-Miscellanea outsider joining via Write it in
    # full with a realm-asking House Virtue must not carry house_picks.
    for cid in ("ch-ben", "ch-ana"):
        with SagaReader.open(path) as saga:
            req_other = port.WriteTraditionForm(
                character_id=cid, name="Realm Hedge"
            ).request(saga, DESKTOP, catalog)
        assert req_other is not None
        base_other = {q.key: q.now for q in req_other.asked().questions}
        filled_other = {
            **base_other,
            "name": f"Realm Hedge {cid}",
            "house_minor_virtue": "vf_subtle_magic",
            "house_major_virtue": "vf_entrancement",
            "house_major_flaw": "vf_study_requirement",
        }
        cmd_other = req_other.command(
            {q.key: q.now for q in req_other.asked(filled_other).questions}
        )
        assert isinstance(cmd_other, SaveTraditionAndJoin)
        assert cmd_other.house_picks == ()
        with writer_on(path) as writer:
            assert isinstance(answer(writer, cmd_other), Applied)


def test_move_house_rules_form_includes_saga_traditions(
    tmp_path: Path, path: Path
) -> None:
    """MoveHouseRulesForm lists movable saga magical traditions alongside House
    rules and builds a MoveHouseRules command with was_delivered tracked."""
    with writer_on(path) as writer:
        bring_in(writer, pack(tmp_path, PACK_TRADITION))
        assert isinstance(
            answer(
                writer,
                AddEmptySource(
                    actor=Desk(), abbreviation="HR", title="Our House Rules"
                ),
            ),
            Applied,
        )
        cat = played(writer, path)
    with SagaReader.open(path) as saga:
        view = port.saga_content_view(saga, DESKTOP, cat)
        assert any(act.label == "Move to Source" for act in view.listed_rules.then)
        req = port.MoveHouseRulesForm().request(saga, DESKTOP, cat)
    assert req is not None
    asked = req.asked()
    entries_q = next(q for q in asked.questions if q.key == "entries")
    assert entries_q.listing is not None
    assert "practice:pack_wardens" in {e.key for e in entries_q.listing.entries}
    dest_q = next(q for q in asked.questions if q.key == "dest")
    cmd = req.command(
        {
            "dest": dest_q.now,
            "entries": (port.Ticked(value="practice:pack_wardens"),),
        }
    )
    assert isinstance(cmd, MoveHouseRules)
    assert cmd.moving[0].instead_of.delivered is True


def _assert_unlisted_required_ability_round_trip(tmp_path: Path, path: Path) -> None:
    alpha_ab = {
        **CITED,
        "id": "alpha:fen_lore",
        "kind": "ability",
        "name": "Fen Lore: {area}",
        "type": "general",
        "needs_experience": False,
        "text": "Lore of the fens.",
    }
    beta_trad = {
        **CITED,
        "id": "beta:marsh",
        "kind": "magical_tradition",
        "name": "Marsh Folk",
        "text": "Marsh folk.",
        "required": {
            "abilities": [
                {"id": "alpha:fen_lore", "detail": "North"},
                {"id": "alpha:fen_lore", "detail": "South"},
            ]
        },
    }
    with writer_on(path) as writer:
        a_src = bring_in(
            writer, pack(tmp_path, alpha_ab, name="alpha"), "AP", "Alpha Pack"
        )
        b_src = bring_in(
            writer, pack(tmp_path, beta_trad, name="beta"), "BP", "Beta Pack"
        )
        assert isinstance(
            answer(writer, SwitchSource(actor=Desk(), source_id=b_src, in_play=False)),
            Applied,
        )
        assert isinstance(
            answer(writer, RemoveSource(actor=Desk(), source_id=a_src)), Applied
        )
        cat_after = played(writer, path)
    with SagaReader.open(path) as saga:
        b_req = port.EditTraditionForm(source_id=b_src, entry_id="beta:marsh").request(
            saga, DESKTOP, cat_after
        )
    assert b_req is not None
    b_init = b_req.asked()
    b_ab = next(q for q in b_init.questions if q.key == "required_abilities")
    assert isinstance(b_ab.now, tuple) and len(b_ab.now) == 2
    assert len({t.value for t in b_ab.now}) == 2
    b_base = {q.key: q.now for q in b_init.questions}
    kept_cmd = b_req.command({**b_base, "founder": "Aldric"})
    assert isinstance(kept_cmd, SaveHouseRule) and isinstance(
        kept_cmd.draft, TraditionDraft
    )
    assert kept_cmd.draft.required_abilities == (
        GivenAbility(id="alpha:fen_lore", detail="North"),
        GivenAbility(id="alpha:fen_lore", detail="South"),
    )
    with writer_on(path) as writer:
        assert isinstance(answer(writer, kept_cmd), Applied)
        cat_mid = played(writer, path)
    with SagaReader.open(path) as saga:
        raw_kept = json.loads(
            next(
                e.entry
                for s in saga.saga_sources()
                if s.id == b_src
                for e in s.entries
                if e.id == "beta:marsh"
            )
        )
    assert len(raw_kept["required"]["abilities"]) == 2
    with SagaReader.open(path) as saga:
        b_req2 = port.EditTraditionForm(source_id=b_src, entry_id="beta:marsh").request(
            saga, DESKTOP, cat_mid
        )
    assert b_req2 is not None
    b2_init = b_req2.asked()
    b2_ab = next(q for q in b2_init.questions if q.key == "required_abilities")
    assert isinstance(b2_ab.now, tuple) and len(b2_ab.now) == 2
    b2_base = {q.key: q.now for q in b2_init.questions}
    partial_cmd = b_req2.command({**b2_base, "required_abilities": (b2_ab.now[1],)})
    assert isinstance(partial_cmd, SaveHouseRule) and isinstance(
        partial_cmd.draft, TraditionDraft
    )
    assert partial_cmd.draft.required_abilities == (
        GivenAbility(id="alpha:fen_lore", detail="South"),
    )
    repaired_cmd = b_req2.command({**b2_base, "required_abilities": ()})
    assert isinstance(repaired_cmd, SaveHouseRule)
    with writer_on(path) as writer:
        assert isinstance(answer(writer, repaired_cmd), Applied)
    with SagaReader.open(path) as saga:
        raw_repaired = json.loads(
            next(
                e.entry
                for s in saga.saga_sources()
                if s.id == b_src
                for e in s.entries
                if e.id == "beta:marsh"
            )
        )
    assert "required" not in raw_repaired
    retick = b_req2.tick_request(b2_base, "required_abilities", b2_ab.now[0].value, ())
    assert "isn't in the catalog" in retick.asked().problem


def _assert_prior_pack_ability_preserved_past_new_input_limits(
    tmp_path: Path, path: Path
) -> None:
    """Editing a founder on a pack tradition whose stored required Ability
    exceeds new-input detail length preserves it without warning or loss."""
    long_detail = "d" * 201
    long_trad = {
        **CITED,
        "id": "longpack:wardens",
        "kind": "magical_tradition",
        "name": "Long Wardens",
        "text": "Keepers of a long-named place.",
        "required": {
            "abilities": [{"id": "ab_area_lore", "detail": long_detail}],
        },
    }
    with writer_on(path) as writer:
        l_src = bring_in(
            writer, pack(tmp_path, long_trad, name="longpack"), "LP", "Long Pack"
        )
        cat = played(writer, path)
    set_tradition(path, "longpack:wardens", "ch-ben")
    with SagaReader.open(path) as saga:
        req = port.EditTraditionForm(
            source_id=l_src, entry_id="longpack:wardens"
        ).request(saga, DESKTOP, cat)
    assert req is not None
    init = req.asked()
    base = {q.key: q.now for q in init.questions}
    cmd = req.command({**base, "founder": "Bede"})
    assert isinstance(cmd, SaveHouseRule) and cmd.confirm_at is None
    assert isinstance(cmd.draft, TraditionDraft)
    assert cmd.draft.required_abilities == (
        GivenAbility(id="ab_area_lore", detail=long_detail),
    )


def test_required_abilities_port_picker_blanks_dedup_pack_edit_and_unlisted(
    tmp_path: Path, path: Path
) -> None:
    """AddTraditionForm and EditTraditionForm expose Required Abilities with
    detail ticks, AbilityKey deduplication, held-member confirmation, no
    unexposed note when only required Abilities are set, and visibility/removal
    of an Ability whose source was removed."""
    put_magi(path)
    catalog = load_definitive_edition()
    with SagaReader.open(path) as saga:
        req = port.AddTraditionForm().request(saga, DESKTOP, catalog)
    assert req is not None
    initial = req.asked()
    keys = [q.key for q in initial.questions]
    assert keys.index("required_abilities") == keys.index("required_entries") + 1
    assert keys.index("suggested") == keys.index("required_abilities") + 1
    ab_q = next(q for q in initial.questions if q.key == "required_abilities")
    assert (ab_q.label, ab_q.opens, ab_q.note) == (
        "Required Abilities",
        "Choose Required Abilities",
        "Abilities every member must also have.",
    )
    assert "ab_area_lore" in ab_q.again and "ab_animal_handling" not in ab_q.again

    base = {q.key: q.now for q in initial.questions}
    plain_tick = req.tick_request(base, "required_abilities", "ab_animal_handling", ())
    assert plain_tick.asked().questions == ()
    t_plain = plain_tick.command({})
    assert t_plain == port.Ticked(value="ab_animal_handling")

    blank_tick = req.tick_request(base, "required_abilities", "ab_area_lore", ())
    assert "Say which region." in blank_tick.asked().problem
    assert "too long" in blank_tick.asked({"detail": "x" * 201}).problem
    t_fens = blank_tick.command({"detail": " the Fens "})
    assert t_fens == port.Ticked(
        value="ab_area_lore", answers=(("detail", "the Fens"),)
    )

    dup_tick = req.tick_request(base, "required_abilities", "ab_area_lore", (t_fens,))
    assert "ticked already" in dup_tick.asked({"detail": "The Fens"}).problem
    t_stone = dup_tick.command({"detail": "Stonehenge"})

    filled = {
        **base,
        "name": "Fen-Wardens",
        "required_abilities": (
            t_fens,
            port.Ticked(value="ab_area_lore", answers=(("detail", "The Fens"),)),
            t_stone,
            t_plain,
        ),
    }
    asked_filled = req.asked(filled)
    ab_filled = next(q for q in asked_filled.questions if q.key == "required_abilities")
    assert (
        ab_filled.ticked
        == "Area Lore: the Fens, Area Lore: Stonehenge, Animal Handling"
    )
    cmd = req.command({q.key: q.now for q in asked_filled.questions})
    assert isinstance(cmd, SaveHouseRule) and isinstance(cmd.draft, TraditionDraft)
    assert cmd.draft.required_abilities == (
        GivenAbility(id="ab_area_lore", detail="the Fens"),
        GivenAbility(id="ab_area_lore", detail="Stonehenge"),
        GivenAbility(id="ab_animal_handling"),
    )

    pack_ab_only = {
        **CITED,
        "id": "fenpack:wardens",
        "kind": "magical_tradition",
        "name": "Fen-Wardens",
        "text": "Keepers of the marsh.",
        "required": {
            "entries": [{"id": "vf_second_sight"}],
            "abilities": [
                {"id": "ab_area_lore", "detail": "the Fens"},
                {"id": "ab_animal_handling"},
            ],
        },
    }
    with writer_on(path) as writer:
        src_id = bring_in(
            writer, pack(tmp_path, pack_ab_only, name="fenpack"), "FP", "Fen Pack"
        )
        cat = played(writer, path)
    set_tradition(path, "fenpack:wardens", "ch-ana")
    with SagaReader.open(path) as saga:
        edit_req = port.EditTraditionForm(
            source_id=src_id, entry_id="fenpack:wardens"
        ).request(saga, DESKTOP, cat)
    assert edit_req is not None
    edit_initial = edit_req.asked()
    assert edit_initial.passages == ()
    edit_ab = next(q for q in edit_initial.questions if q.key == "required_abilities")
    assert edit_ab.ticked == "Area Lore: the Fens, Animal Handling"
    edit_base = {q.key: q.now for q in edit_initial.questions}
    assert isinstance(
        edit_req.command({**edit_base, "required_abilities": (t_plain,)}),
        ConfirmTraditionEdit,
    )
    _assert_unlisted_required_ability_round_trip(tmp_path, path)
    _assert_prior_pack_ability_preserved_past_new_input_limits(tmp_path, path)
