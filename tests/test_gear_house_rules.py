"""Weapons, shields and armor of a saga's own: written, changed and deleted
through their forms, and what is said of each."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from catalog_kit import HEAD, SWORD
from conftest import assert_refused_unchanged, writer_on
from sources_kit import answer, pack, played, practice, with_sources
from test_gear_catalog import MAIL
from test_house_rule_forms import asked, facts, filled, labels, view
from test_house_rules import own, written

from armarius.catalog import read_pack, source_entries
from armarius.commands import (
    Applied,
    ArmorDraft,
    DeleteHouseRule,
    Desk,
    ReplaceSource,
    Seat,
    SeenEntry,
    SingleWriter,
    SourceSnapshot,
    SwitchSource,
    WeaponDraft,
    draft_rules_changed,
)
from armarius.port import (
    AddHouseRuleForm,
    Answer,
    DeleteHouseRuleForm,
    EditHouseRuleForm,
    FormRequest,
)
from armarius.port.house_rules import FixedKind, HouseRuleView, house_rules
from armarius.records import Character, GearItem
from armarius.seats import Viewer
from armarius.store import SagaReader, SagaStore

SCYTHE = {
    "name": "War Scythe",
    "ability": "ab_great_weapon",
    "initiative": 2,
    "attack": 4,
    "defense": -1,
    "damage": 7,
    "min_strength": 1,
    "load": 2,
}
SAID = {key: value for key, value in SCYTHE.items() if key != "min_strength"}


#: An Ability of a pack's own to use a weapon with.
WHIPS: dict[str, Any] = {
    **HEAD,
    "id": "practice:whips",
    "kind": "ability",
    "name": "Whips",
    "type": "martial",
    "needs_experience": False,
}


def _gear(path: Path) -> dict[str, HouseRuleView]:
    """What the Inspector is to say of each House rule, by its entry's id."""
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        sources = saga.saga_sources()
        nobody = {source.id: () for source in sources}
        shown = house_rules(sources, nobody, writer.catalog_for(saga), runs=True)
    return {rule.entry.key: rule for rule in shown}


def _own_id(path: Path) -> str:
    [entry] = own(path).entries
    return entry.id


def _edit(writer: SingleWriter, path: Path, entry_id: str) -> FormRequest:
    source_id = own(path).id
    form = EditHouseRuleForm(source_id=source_id, entry_id=entry_id)
    return asked(writer, path, form)


@pytest.mark.parametrize(
    ("kind", "given", "said", "change"),
    [
        (
            "weapon",
            {**SCYTHE, "text": "Mown men."},
            {**SCYTHE, "type": "melee", "cost": "standard", "text": "Mown men."},
            {"attack": 5},
        ),
        (
            "weapon",
            {**SCYTHE, "type": "missile", "range": 15, "cost": "expensive"},
            {**SCYTHE, "type": "missile", "range": 15, "cost": "expensive"},
            {"range": 20},
        ),
        (
            "weapon",
            {**SCYTHE, "type": "shield", "cost": "inexpensive"},
            {**SCYTHE, "type": "shield", "cost": "inexpensive"},
            {"defense": 3},
        ),
        (
            "weapon",
            {**SAID, "unarmed": True},
            {**SAID, "type": "melee", "load": 0},
            {"damage": 1},
        ),
        (
            "weapon",
            {**SAID, "unarmed": True, "harmless": True},
            {
                "name": "War Scythe",
                "type": "melee",
                "ability": "ab_great_weapon",
                "initiative": 2,
                "defense": -1,
                "load": 0,
            },
            {"initiative": 1},
        ),
        (
            "armor",
            {"name": "Hide", "partial_protection": 2, "partial_load": 3},
            {
                "name": "Hide",
                "partial": {"protection": 2, "load": 3},
                "cost": "standard",
            },
            {"cost": "expensive"},
        ),
        (
            "armor",
            {"name": "Shell", "partial": False, "full": True, "full_load": 5},
            {
                "name": "Shell",
                "full": {"protection": 0, "load": 5},
                "cost": "standard",
            },
            {"name": "Carapace"},
        ),
    ],
    ids=["melee", "missile", "shield", "unarmed", "harmless", "partial", "full"],
)
def test_gear_is_written_changed_and_deleted_through_its_form(
    path: Path,
    kind: FixedKind,
    given: Mapping[str, Answer],
    said: Mapping[str, Any],
    change: Mapping[str, Answer],
):
    with writer_on(path) as writer:
        adding = asked(writer, path, AddHouseRuleForm(kind=kind))
        assert "Kind" not in labels(adding, {})
        assert isinstance(answer(writer, filled(adding, given)), Applied)
        entry_id = _own_id(path)
        assert entry_id.startswith(f"house_rules:{kind}_")
        cited = {"book": "House Rules", "verified": False}
        stored = {"id": entry_id, "kind": kind, "text": "", **said, **cited}
        assert written(own(path), entry_id) == stored

        before = own(path)
        unchanged = filled(_edit(writer, path, entry_id), {})
        assert isinstance(answer(writer, unchanged), Applied)
        assert own(path) == before

        changed = filled(_edit(writer, path, entry_id), change)
        assert isinstance(answer(writer, changed), Applied)
        assert written(own(path), entry_id) == {**stored, **change}

        form = DeleteHouseRuleForm(source_id=own(path).id, entry_id=entry_id)
        gone = asked(writer, path, form).command({})
        assert isinstance(answer(writer, gone), Applied)
        assert own(path).entries == ()


@pytest.mark.parametrize("stored", [SWORD, MAIL], ids=["weapon", "armor"])
def test_an_edit_of_pack_gear_leaves_every_other_key_as_the_pack_wrote_it(
    tmp_path: Path, path: Path, stored: dict[str, Any]
):
    practice(path, tmp_path, stored)
    with writer_on(path) as writer:
        saving = filled(_edit(writer, path, stored["id"]), {"page": "9"})
        assert isinstance(answer(writer, saving), Applied)
    assert written(own(path), stored["id"]) == {**stored, "page": 9}


def test_a_weapon_out_of_play_keeps_the_ability_of_its_own_source(
    tmp_path: Path, path: Path
):
    whip = {**SWORD, "ability": WHIPS["id"]}
    practice(path, tmp_path, WHIPS, whip)
    with writer_on(path) as writer:
        off = SwitchSource(actor=Desk(), source_id=own(path).id, in_play=False)
        assert isinstance(answer(writer, off), Applied)
        assert WHIPS["id"] not in played(writer, path).entries
        saving = filled(_edit(writer, path, SWORD["id"]), {"page": "9"})
        assert isinstance(answer(writer, saving), Applied)
    assert written(own(path), SWORD["id"]) == {**whip, "page": 9}
    assert facts(_gear(path)[SWORD["id"]])["Ability"] == "Whips"


def test_gear_is_listed_with_the_other_house_rules(tmp_path: Path, path: Path):
    ours, vale = pack(tmp_path, SWORD, MAIL), pack(tmp_path, name="vale")
    with_sources(path, tmp_path, ("PP", "Practice Pack", ours), ("HV", "Vale", vale))
    seen = view(path)
    assert [rule.kind for rule in seen.rules] == ["weapon", "armor"]
    assert seen.header_facts[0].value == "2"
    assert [act.label for act in seen.listed_rules.then] == ["Move to Source"]


def test_a_weapon_that_becomes_a_shield_loses_its_range(tmp_path: Path, path: Path):
    bow = {**SWORD, "type": "missile", "range": 30}
    practice(path, tmp_path, bow)
    with writer_on(path) as writer:
        saving = filled(_edit(writer, path, SWORD["id"]), {"type": "shield"})
        assert isinstance(answer(writer, saving), Applied)
    assert written(own(path), SWORD["id"]) == {**SWORD, "type": "shield"}


def _hers(path: Path, piece: GearItem) -> None:
    """Give a character of the storyguide's own `piece`."""
    with SagaStore.open(path) as store, store.write() as tx:
        tx.put(Character(id="alys", name="Alys", gear=(piece,)))


#: The pack's sword as a way to fight unarmed, and its mail only as partial.
FISTS = {
    **{key: said for key, said in SWORD.items() if key not in ("cost", "min_strength")},
    "load": 0,
}
PARTIAL = {key: said for key, said in MAIL.items() if key != "full"}
PIECES = {
    SWORD["id"]: GearItem(id="p", entry=SWORD["id"], place="left_behind"),
    MAIL["id"]: GearItem(id="p", entry=MAIL["id"], coverage="full"),
}


@pytest.mark.parametrize(
    ("stored", "change", "newer", "fits"),
    [
        (SWORD, {"unarmed": True}, FISTS, {"load": 9}),
        (MAIL, {"full": False}, PARTIAL, {"partial": False}),
    ],
    ids=["weapon", "armor"],
)
def test_gear_someone_has_keeps_the_form_they_have_it_in(
    tmp_path: Path,
    path: Path,
    stored: dict[str, Any],
    change: dict[str, Answer],
    newer: dict[str, Any],
    fits: dict[str, Answer],
):
    """Neither an edit nor a newer copy of its pack takes it away, and it isn't
    deleted, while they have it."""
    practice(path, tmp_path, stored)
    with writer_on(path) as writer:
        saving = filled(_edit(writer, path, stored["id"]), change)
        kept = filled(_edit(writer, path, stored["id"]), fits)
    _hers(path, PIECES[stored["id"]])
    with SagaReader.open(path) as saga:
        seen = saga.change_counter
    with writer_on(path) as writer:
        for confirm_at in (None, seen):
            assert_refused_unchanged(
                writer,
                path,
                replace(saving, confirm_at=confirm_at),
                match="in a form that this takes away",
            )
        replacing = ReplaceSource(
            actor=Desk(),
            source_id=own(path).id,
            instead_of=SourceSnapshot.of(own(path)),
            entries=source_entries(read_pack(pack(tmp_path / "newer", newer))),
        )
        assert_refused_unchanged(writer, path, replacing, match="Take the entry off")
        gone = DeleteHouseRule(
            actor=Desk(),
            source_id=own(path).id,
            entry_id=stored["id"],
            instead_of=SeenEntry.of(own(path).entries[0]),
        )
        assert_refused_unchanged(writer, path, gone, match="Alys")
        assert isinstance(answer(writer, replace(kept, confirm_at=seen)), Applied)


def test_a_form_says_what_is_wrong_and_the_command_refuses_it(path: Path):
    with writer_on(path) as writer:
        weapon = asked(writer, path, AddHouseRuleForm(kind="weapon"))
        armor = asked(writer, path, AddHouseRuleForm(kind="armor"))
        for form, given, problem in (
            (weapon, {"attack": 101}, "Attack is from -100 to 100."),
            (weapon, {"load": -1}, "Load is from 0 to 100."),
            (weapon, {"type": "missile", "range": 0}, "Range is from 1 to 1000."),
            (weapon, {"name": " "}, "Give it a name."),
            (armor, {"full": True, "full_load": 101}, "Full Load is from 0 to 100."),
            (
                armor,
                {"partial": False},
                "Armor is worn as partial, as full, or as either.",
            ),
        ):
            assert form.asked(given).problem == f"✘ {problem}"
        scythe = filled(weapon, SCYTHE)
        hide = filled(armor, {"name": "Hide"})
        assert isinstance(scythe.draft, WeaponDraft)
        assert isinstance(hide.draft, ArmorDraft)
        assert draft_rules_changed(scythe.draft, hide.draft)
        assert draft_rules_changed(hide.draft, scythe.draft)
        for draft, match in (
            (replace(scythe.draft, attack=101), "at most 100"),
            (replace(scythe.draft, ability="ab_area_lore"), "doesn't say which"),
            (replace(scythe.draft, ability="ab_penetration"), "never rolled"),
            (replace(scythe.draft, cost=None), "go together"),
            (replace(hide.draft, partial=None), "partial, full or both"),
        ):
            saving = replace(scythe, draft=draft)
            assert_refused_unchanged(writer, path, saving, match=match)


def test_only_a_storyguide_writes_or_deletes_gear(tmp_path: Path, path: Path):
    practice(path, tmp_path, SWORD)
    source, player = own(path), Viewer("p1", "player")
    form = {"source_id": source.id, "entry_id": SWORD["id"]}
    with writer_on(path) as writer:
        saving = filled(_edit(writer, path, SWORD["id"]), {"attack": 9})
        gone = asked(writer, path, DeleteHouseRuleForm(**form)).command({})
        assert isinstance(gone, DeleteHouseRule)
        writer.admit("ana", "player")
        for command in (saving, gone):
            theirs = replace(command, actor=Seat("ana"))
            assert_refused_unchanged(writer, path, theirs, match="may not")
        with SagaReader.open(path) as saga:
            catalog = writer.catalog_for(saga)
            for each in (
                AddHouseRuleForm(kind="weapon"),
                EditHouseRuleForm(**form),
                DeleteHouseRuleForm(**form),
            ):
                assert each.request(saga, player, catalog) is None


def test_the_inspector_says_every_figure_the_entry_has(tmp_path: Path, path: Path):
    bow = {**SWORD, "id": "practice:bow", "type": "missile", "range": 30}
    kick = {**SWORD, "id": "practice:kick", "load": 0, "attack": -1}
    del kick["cost"], kick["min_strength"]
    hide = {**MAIL, "id": "practice:hide", "cost": "inexpensive"}
    del hide["full"]
    practice(path, tmp_path, SWORD, bow, kick, MAIL, hide)
    shown = {
        key.removeprefix("practice:"): (rule.line, facts(rule))
        for key, rule in _gear(path).items()
    }
    source = {"Source": "Practice Pack, p. 1"}
    figures = {
        "Ability": "Single Weapon",
        "Initiative": "+2",
        "Attack": "+4",
        "Defense": "+1",
        "Damage": "+6",
        "Minimum Strength": "0",
    }
    cost = {"Load": "1", "Cost": "Expensive"}
    assert shown["sword"] == ("Melee weapon", {**figures, **cost, **source})
    paces = {"Range": "30 paces"}
    assert shown["bow"] == ("Missile weapon", {**figures, **paces, **cost, **source})
    del figures["Minimum Strength"]
    unarmed = {**figures, "Attack": "-1", "Load": "0", **source}
    assert shown["kick"] == ("Way to fight unarmed", unarmed)
    worn = {"Partial": "Protection 6, Load 4", "Full": "Protection 9, Load 6"}
    assert shown["mail"] == ("Armor", {**worn, "Cost": "Expensive", **source})
    worn["Full"] = "Not worn this way"
    assert shown["hide"] == ("Armor", {**worn, "Cost": "Inexpensive", **source})
