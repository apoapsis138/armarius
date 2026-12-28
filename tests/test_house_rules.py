"""House rules written, changed and deleted one at a time."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged, writer_on
from sources_kit import (
    FEN_LORE,
    MARSH_BORN,
    NIGHT_LORE,
    answer,
    bring_in,
    damage,
    holding,
    pack,
    played,
)

from armarius import port
from armarius.catalog import (
    LONG_TEXT,
    Ability,
    Spell,
    VirtueOrFlaw,
    read_pack,
    source_entries,
)
from armarius.commands import (
    AbilityDraft,
    Applied,
    DeleteHouseRule,
    Desk,
    Draft,
    ReplaceSource,
    SaveHouseRule,
    Seat,
    SingleWriter,
    SpellDraft,
    SwitchSource,
    draft_of,
)
from armarius.port import Told
from armarius.records import AbilityXp, Character, SagaSource, SourceEntry, TakenEntry
from armarius.seats import DESKTOP
from armarius.store import SagaReader, SagaStore

MIST = SpellDraft(
    name="The Wandering Mist",
    technique="creo",
    form="auram",
    requisites=("mentem",),
    level=25,
    range="Touch",
    duration="Until sunrise",
    target="Group",
    page=4,
    text="Mist " * 200,
    summary="Mist rises.",
)
SIGHT = AbilityDraft(
    name="Mist Sight",
    type="supernatural",
    needs_experience=True,
    realm="faerie",
    virtue="major",
)


def own(path: Path, at: int = 0) -> SagaSource:
    with SagaReader.open(path) as saga:
        return saga.saga_sources()[at]


def written(source: SagaSource, entry_id: str) -> Mapping[str, Any]:
    return json.loads(kept(source, entry_id).entry)


def kept(source: SagaSource, entry_id: str) -> SourceEntry:
    return next(entry for entry in source.entries if entry.id == entry_id)


def save(writer: SingleWriter, draft: Draft, source_id: str = "") -> None:
    done = answer(writer, SaveHouseRule(actor=Desk(), source_id=source_id, draft=draft))
    assert isinstance(done, Applied), done


def edit(source: SagaSource, entry_id: str, draft: Draft) -> SaveHouseRule:
    return SaveHouseRule(
        actor=Desk(),
        source_id=source.id,
        entry_id=entry_id,
        instead_of=kept(source, entry_id).entry,
        draft=draft,
    )


def delete(path: Path, entry_id: str) -> DeleteHouseRule:
    source = own(path)
    return DeleteHouseRule(
        actor=Desk(),
        source_id=source.id,
        entry_id=entry_id,
        instead_of=kept(source, entry_id).entry,
    )


def test_the_first_house_rule_makes_its_source_with_it_in_one_change(path: Path):
    with writer_on(path) as writer:
        broken = replace(MIST, requisites=("auram",))
        refused = SaveHouseRule(actor=Desk(), source_id="", draft=broken)
        assert_refused_unchanged(writer, path, refused)

        save(writer, NIGHT_LORE)
        source = own(path)
        assert (source.prefix, source.abbreviation, source.title) == (
            "house_rules",
            "HR",
            "House Rules",
        )
        assert source.in_play
        assert [(e.id, e.delivered) for e in source.entries] == [
            ("house_rules:ab_night_lore", None)
        ]
        lore = played(writer, path).get("house_rules:ab_night_lore")
        assert isinstance(lore, Ability)
        assert (lore.citation.printed, lore.verified) == ("House Rules", False)

        again = SaveHouseRule(actor=Desk(), source_id="", draft=NIGHT_LORE)
        assert_refused_unchanged(writer, path, again, match="has a source now")
        for draft in (NIGHT_LORE, MIST, replace(NIGHT_LORE, name="夜")):
            save(writer, draft, source.id)
        catalog = played(writer, path)
    assert [entry.id for entry in own(path).entries][1:] == [
        "house_rules:ab_night_lore_2",
        "house_rules:sp_the_wandering_mist",
        "house_rules:ab_ability",
    ]
    mist = catalog.get("house_rules:sp_the_wandering_mist")
    assert isinstance(mist, Spell)
    assert (mist.duration, mist.citation.page) == ("Until sunrise", 4)
    assert draft_of(mist) == replace(MIST, text=MIST.text.strip())


@pytest.mark.parametrize("name", ["Mist Sight", "Sight of {place}"])
def test_a_supernatural_ability_comes_with_the_virtue_that_gives_it(
    path: Path, name: str
):
    with writer_on(path) as writer:
        save(writer, replace(SIGHT, name=name))
        catalog = played(writer, path)
        wrong = replace(NIGHT_LORE, virtue="minor")
        only = SaveHouseRule(actor=Desk(), source_id=own(path).id, draft=wrong)
        assert_refused_unchanged(writer, path, only, match="Only a Supernatural")
    ability, virtue = (catalog.get(entry.id) for entry in own(path).entries)
    assert isinstance(ability, Ability) and isinstance(virtue, VirtueOrFlaw)
    assert virtue.name == ability.name == name
    assert (virtue.kind, virtue.size, virtue.category) == (
        "virtue",
        "major",
        "supernatural",
    )
    assert virtue.realm == ability.realm == "faerie"
    [given] = virtue.grants.abilities
    assert (given.id, given.chosen) == (ability.id, ability.blank)
    assert [blank.name for blank in virtue.blanks] == [
        ability.blank
    ] * ability.has_blank


def test_an_edit_leaves_what_its_form_does_not_ask_as_the_pack_wrote_it(
    tmp_path: Path, path: Path
):
    theirs = {
        **FEN_LORE,
        "type": "supernatural",
        "takes_specialization": False,
        "may_penetrate": True,
        "opened_by_penetrating": True,
        "house": None,
    }
    with writer_on(path) as writer:
        bring_in(writer, pack(tmp_path, theirs))
        source = own(path)
        lore = played(writer, path).get("practice:fen_lore")
        assert isinstance(lore, Ability)
        draft = draft_of(lore)
        assert isinstance(draft, AbilityDraft)
        assert isinstance(answer(writer, edit(source, lore.id, draft)), Applied)
        assert own(path) == source

        louder = replace(draft, page=None, text="Mist " * 200, summary="Mist.")
        assert isinstance(answer(writer, edit(source, lore.id, louder)), Applied)
        now = kept(own(path), lore.id)
        assert now.delivered == kept(source, lore.id).entry
        expected = {**theirs, "text": louder.text.strip(), "summary": "Mist."}
        del expected["page"], expected["house"]
        paired = edit(own(path), lore.id, replace(louder, virtue="minor"))
        assert_refused_unchanged(writer, path, paired, match="with a new Ability")
        assert json.loads(now.entry) == expected

        stale = edit(source, lore.id, draft)
        assert_refused_unchanged(writer, path, stale, match="Look it over again.")

        short = replace(louder, type="general", realm=None, text="M" * LONG_TEXT)
        assert isinstance(answer(writer, edit(own(path), lore.id, short)), Applied)
        after = written(own(path), lore.id)
        assert after.keys().isdisjoint({"summary", "realm", "may_penetrate"})
        assert after["takes_specialization"] is False

        spell = edit(own(path), lore.id, MIST)
        assert_refused_unchanged(writer, path, spell, match="another kind")


def test_an_edit_that_would_not_fit_who_has_it_is_refused(path: Path):
    with writer_on(path) as writer:
        save(writer, replace(NIGHT_LORE, name="Night Lore: {night}"))
    source = own(path)
    [lore] = source.entries
    with SagaStore.open(path) as saga, saga.write() as tx:
        xp = AbilityXp(id=lore.id, detail="Midsummer", xp=5)
        tx.put(Character(id="alys", name="Alys", abilities=(xp,)))
    with writer_on(path) as writer:
        plain = edit(source, lore.id, NIGHT_LORE)
        assert_refused_unchanged(writer, path, plain, match="no longer fit.\n\n• Alys")
        dark = replace(NIGHT_LORE, name="Dark Lore: {night}")
        assert isinstance(answer(writer, edit(source, lore.id, dark)), Applied)


def test_a_house_rule_in_use_is_not_deleted_and_names_only_who_may_be_known(
    tmp_path: Path, path: Path
):
    marsh = TakenEntry(id="practice:marsh_born", copy_id="m")
    holding(path, marsh)
    with SagaStore.open(path) as saga, saga.write() as tx:
        hob = Character(id="hob", name="Hob", virtues_and_flaws=(marsh,))
        tx.put(replace(hob, storyguide_id="ana"))
    with writer_on(path) as writer:
        source_id = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        held = delete(path, marsh.id)
        assert_refused_unchanged(
            writer,
            path,
            held,
            match="Marsh-Born can't be deleted while a character has it.\n\n• Alys\n"
            "• A character another storyguide runs\n\nTake it off them first.",
        )
        writer.admit("ana", "storyguide")
        by_ana = replace(held, actor=Seat("ana"))
        assert_refused_unchanged(writer, path, by_ana, match="• Alys\n• Hob\n")

        save(writer, SIGHT, source_id)
        sight = delete(path, "practice:ab_mist_sight")
        off = SwitchSource(actor=Desk(), source_id=source_id, in_play=False)
        assert isinstance(answer(writer, off), Applied)
        assert_refused_unchanged(
            writer,
            path,
            sight,
            match="The Ability Mist Sight can't be deleted while another entry uses "
            "it.\n\n• Virtue: Mist Sight\n\nDelete or change that one first.",
        )
        for command in (delete(path, "practice:vf_mist_sight"), sight):
            assert isinstance(answer(writer, command), Applied)
        assert_refused_unchanged(writer, path, sight, match="no longer has")
        assert own(path).deleted_ids == ()

        assert isinstance(answer(writer, delete(path, "practice:fen_lore")), Applied)
        assert own(path).deleted_ids == ("practice:fen_lore",)


def test_a_house_rule_this_version_cannot_read_is_deleted_but_not_edited(
    tmp_path: Path, path: Path
):
    others: list[dict[str, Any]] = [
        {**FEN_LORE, "id": f"practice:lore_{n}", "name": f"Lore {n}"} for n in "ab"
    ]
    with writer_on(path) as writer:
        bring_in(writer, pack(tmp_path, MARSH_BORN, *others))
    for other in others:
        uses = {"grants": {"abilities": [{"id": "practice:marsh_born"}]}}
        damage(path, other["id"], {**other, "tidal": 3, **uses})
    with writer_on(path) as writer:
        source = own(path)
        torn = edit(source, "practice:lore_a", NIGHT_LORE)
        refused = assert_refused_unchanged(writer, path, torn, match="Lore a can't be")
        assert "tidal" not in refused.words
        save(writer, NIGHT_LORE, source.id)
        used = delete(path, "practice:marsh_born")
        assert_refused_unchanged(writer, path, used, match="• Ability: Lore a\n")
        for other in others:
            assert "practice:marsh_born" not in played(writer, path)
            gone = delete(path, other["id"])
            assert isinstance(answer(writer, gone), Applied)
        assert "practice:marsh_born" in played(writer, path)
        assert "practice:ab_night_lore" in played(writer, path)


def test_a_source_disabled_while_it_cannot_be_read_is_not_put_in_play(
    tmp_path: Path, path: Path
):
    with writer_on(path) as writer:
        source_id = bring_in(writer, pack(tmp_path, FEN_LORE))
        off = SwitchSource(actor=Desk(), source_id=source_id, in_play=False)
        assert isinstance(answer(writer, off), Applied)
    damage(path, "practice:fen_lore", {**FEN_LORE, "tidal": 3})
    with writer_on(path) as writer:
        assert_refused_unchanged(writer, path, replace(off, in_play=True))


@pytest.mark.parametrize("changing", [False, True])
def test_a_pack_does_not_take_the_place_of_what_was_written_here(
    tmp_path: Path, path: Path, changing: bool
):
    with writer_on(path) as writer:
        source_id = bring_in(writer, pack(tmp_path, FEN_LORE))
        if changing:
            ours = edit(own(path), "practice:fen_lore", NIGHT_LORE)
            assert isinstance(answer(writer, ours), Applied)
        else:
            save(writer, NIGHT_LORE, source_id)
        source = own(path)
        folder = pack(tmp_path / "newer", FEN_LORE, MARSH_BORN)
        with SagaReader.open(path) as saga:
            catalog = writer.catalog_for(saga)
            told = port.bring_in(folder, saga, DESKTOP, lambda: catalog)
        assert isinstance(told, Told)
        said = "Its name belongs to Practice Pack, which has House rules written or"
        assert said in told.words
        replacing = ReplaceSource(
            actor=Desk(),
            source_id=source_id,
            instead_of=source.entries,
            entries=source_entries(read_pack(folder)),
            keeping=(),
        )
        assert_refused_unchanged(writer, path, replacing, match=said)


def test_a_house_rule_deleted_and_written_again_is_deleted_no_longer(
    tmp_path: Path, path: Path
):
    theirs: dict[str, Any] = {**FEN_LORE, "id": "practice:ab_night_lore"}
    with writer_on(path) as writer:
        source_id = bring_in(writer, pack(tmp_path, theirs, MARSH_BORN))
        gone = delete(path, theirs["id"])
        assert isinstance(answer(writer, gone), Applied)
        assert own(path).deleted_ids == (theirs["id"],)
        save(writer, NIGHT_LORE, source_id)
        assert_refused_unchanged(writer, path, gone, match="Look it over again.")
    assert own(path).deleted_ids == ()
    assert kept(own(path), theirs["id"]).delivered is None
