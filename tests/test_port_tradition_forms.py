"""Port-layer tests for full magical tradition forms, warn-then-apply editing,
quick-to-full 'Write it in full' handoff, and moving saga traditions."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from conftest import writer_on
from sources_kit import CITED, answer, bring_in, damage, pack, played

from armarius import port
from armarius.catalog import LONG_TEXT, load_definitive_edition
from armarius.commands import (
    AddEmptySource,
    Applied,
    Desk,
    JoinHouse,
    MoveHouseRules,
    SaveHouseRule,
    SaveTraditionAndJoin,
    TraditionDraft,
)
from armarius.port.houses import EditHouseForm
from armarius.port.tradition_choices import OWN
from armarius.port.tradition_form import ConfirmTraditionEdit
from armarius.port.traditions import ChooseTraditionForm
from armarius.records import Character
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader, SagaStore

PACK_TRADITION: dict[str, Any] = {
    **CITED,
    "id": "practice:pack_wardens",
    "kind": "magical_tradition",
    "name": "Pack Wardens",
    "text": "Wilderness binders from a Content pack.",
    "founder": "Aldous",
    "history": "Old pact.",
    "house_gifts": [
        {"slot": "minor_virtue", "entry": {"id": "vf_subtle_magic"}},
        {"slot": "major_virtue", "entry": {"id": "vf_summon_animals"}},
        {"slot": "major_flaw", "entry": {"id": "vf_study_requirement"}},
    ],
    "required": {
        "entries": [{"id": "vf_animal_ken"}],
        "slots": [
            {
                "key": "focus",
                "name": "Minor Magical Focus",
                "kind": "virtue",
                "size": "minor",
                "category": "hermetic",
                "entry": "vf_minor_magical_focus",
                "about": "hounds",
            }
        ],
        "abilities": [{"id": "ab_animal_handling"}],
    },
    "suggested": [{"id": "vf_second_sight"}],
}


def _put_magi(path: Path) -> None:
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(
            Character(
                id="ch-ana",
                name="Ana",
                owner="ana",
                type="magus",
                play_state="In Creation",
                known=True,
                year_of_birth=1195,
            )
        )
        tx.put(
            Character(
                id="ch-hidden",
                name="Secret Magus",
                type="magus",
                play_state="In Creation",
                known=False,
                storyguide_id="other_sg",
                year_of_birth=1195,
            )
        )


def _set_tradition(path: Path, trad_id: str, *char_ids: str) -> None:
    with SagaStore.open(path) as saga, saga.write() as tx:
        for cid in char_ids:
            tx.put(
                replace(
                    saga.get(Character, cid).record,
                    house="house_ex_miscellanea",
                    tradition_id=trad_id,
                )
            )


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
    _put_magi(path)
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, PACK_TRADITION))
        cat = played(writer, path)
    trad_id = "practice:pack_wardens"
    _set_tradition(path, trad_id, "ch-ana", "ch-hidden")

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
    _put_magi(path)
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
        "house_ex_miscellanea+major_virtue:0": "vf_summon_animals",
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
    assert by_key["house_major_virtue"] == "vf_summon_animals"
    assert by_key["house_major_flaw"] == "vf_study_requirement"
    built = write_req.command({q.key: q.now for q in write_asked.questions})
    assert isinstance(built, SaveTraditionAndJoin)
    assert built.with_house == JoinHouse(house="house_ex_miscellanea")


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
    assert cmd.moving[0].was_delivered is True
