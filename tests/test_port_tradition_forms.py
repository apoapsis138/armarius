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
from armarius.catalog import LONG_TEXT, EntryRef, load_definitive_edition
from armarius.commands import (
    AddEmptySource,
    Applied,
    Desk,
    JoinHouse,
    MoveHouseRules,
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
    assert sg_house and pl_house and sg_trad and pl_trad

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
