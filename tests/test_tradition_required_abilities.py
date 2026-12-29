"""Saving, round-tripping, editing, held-member warning, and deletion guards
for required Abilities on full magical traditions."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from conftest import assert_refused_unchanged, writer_on
from sources_kit import (
    FEN_LORE,
    PACK_TRADITION,
    answer,
    bring_in,
    pack,
    played,
    put_magi,
    set_tradition,
)

from armarius.catalog import EntryRef, GivenAbility, MagicalTradition
from armarius.commands import (
    Applied,
    ChooseHouse,
    DeleteHouseRule,
    Desk,
    RecordsRead,
    SaveHouseRule,
    SeenEntry,
    TraditionDraft,
    TraditionGiftDraft,
    draft_of,
    draft_rules_changed,
    unexposed_tradition_parts,
)
from armarius.records import AbilityXp, Character, Chosen, SagaSource, SourceEntry
from armarius.rules import NO_AURA, RuleContext, check_tradition
from armarius.store import SagaReader, SagaStore

FEN_GIFTS = (
    TraditionGiftDraft(slot="minor_virtue", entry=EntryRef(id="vf_subtle_magic")),
    TraditionGiftDraft(
        slot="major_virtue", entry=EntryRef(id="vf_whistle_up_the_wind")
    ),
    TraditionGiftDraft(
        slot="major_flaw",
        entry=EntryRef(
            id="vf_deficient_technique",
            choices=(Chosen(blank="technique", value="perdo"),),
        ),
    ),
)

FEN_WARDENS = TraditionDraft(
    name="Fen-Wardens",
    text="Magi who keep the mist-bound causeways.",
    founder="Aeldred",
    house_gifts=FEN_GIFTS,
    required_entries=(EntryRef(id="vf_animal_ken"),),
    required_abilities=(
        GivenAbility(id="ab_area_lore", detail="the Fens"),
        GivenAbility(id="ab_animal_handling"),
    ),
)


def _sources(path: Path) -> tuple[SagaSource, ...]:
    with SagaReader.open(path) as saga:
        return saga.saga_sources()


def _entry(source: SagaSource, entry_id: str) -> SourceEntry:
    return next(e for e in source.entries if e.id == entry_id)


def _counter(path: Path) -> int:
    with SagaReader.open(path) as saga:
        return saga.change_counter


def _version(path: Path, cid: str) -> int:
    with SagaReader.open(path) as saga:
        return saga.get(Character, cid).version


def test_required_abilities_round_trip_pack_preservation_and_validation(
    tmp_path: Path, path: Path
) -> None:
    """Authoring a tradition with required Abilities (plain and with detail)
    round-trips through draft_of; invalid required Abilities refuse atomically;
    editing a pack tradition edits required Abilities while preserving
    unexposed required slots and clears empty required objects."""
    with writer_on(path) as writer:
        for bad_abilities in (
            (GivenAbility(id="ab_no_such_ability"),),
            (GivenAbility(id="vf_animal_ken"),),
            (GivenAbility(id="ab_area_lore"),),
            (GivenAbility(id="ab_animal_handling", detail="hounds"),),
            (
                GivenAbility(id="ab_area_lore", detail="the Fens"),
                GivenAbility(id="ab_area_lore", detail="The Fens"),
            ),
            (GivenAbility(id="ab_area_lore", chosen="region"),),
        ):
            assert_refused_unchanged(
                writer,
                path,
                SaveHouseRule(
                    actor=Desk(),
                    source_id="",
                    draft=replace(FEN_WARDENS, required_abilities=bad_abilities),
                ),
            )
        assert _sources(path) == ()

        done = answer(
            writer, SaveHouseRule(actor=Desk(), source_id="", draft=FEN_WARDENS)
        )
        assert isinstance(done, Applied), done
        [hr] = _sources(path)
        trad_id = hr.entries[0].id
        trad = played(writer, path).get(trad_id)
        assert isinstance(trad, MagicalTradition)
        assert draft_of(trad) == FEN_WARDENS
        assert unexposed_tradition_parts(trad) == ()

        # Clearing all required entries and Abilities drops the empty required key.
        cleared = replace(FEN_WARDENS, required_entries=(), required_abilities=())
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(
                    actor=Desk(),
                    source_id=hr.id,
                    entry_id=trad_id,
                    instead_of=_entry(hr, trad_id).entry,
                    draft=cleared,
                ),
            ),
            Applied,
        )
        assert "required" not in json.loads(_entry(_sources(path)[0], trad_id).entry)

        # Pack tradition with both unexposed slots and required Abilities.
        pp_id = bring_in(writer, pack(tmp_path, PACK_TRADITION, FEN_LORE))
        pack_trad = played(writer, path).get("practice:pack_wardens")
        assert isinstance(pack_trad, MagicalTradition)
        parts = unexposed_tradition_parts(pack_trad)
        assert "required choices" in parts
        assert "required Abilities" not in parts
        pack_draft = draft_of(pack_trad)
        assert isinstance(pack_draft, TraditionDraft)
        assert pack_draft.required_abilities == (GivenAbility(id="ab_animal_handling"),)

        # Editing required_abilities on the pack tradition preserves slots and
        # ties the tradition to a custom source Ability so deletion refuses.
        pp_src = next(s for s in _sources(path) if s.id == pp_id)
        updated_draft = replace(
            pack_draft,
            required_abilities=(
                GivenAbility(id="ab_animal_handling"),
                GivenAbility(id="practice:fen_lore"),
            ),
        )
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(
                    actor=Desk(),
                    source_id=pp_id,
                    entry_id=pack_trad.id,
                    instead_of=_entry(pp_src, pack_trad.id).entry,
                    draft=updated_draft,
                ),
            ),
            Applied,
        )
        pp_after = next(s for s in _sources(path) if s.id == pp_id)
        raw = json.loads(_entry(pp_after, pack_trad.id).entry)
        assert raw["required"]["slots"][0]["key"] == "focus"
        assert raw["required"]["abilities"] == [
            {"id": "ab_animal_handling"},
            {"id": "practice:fen_lore"},
        ]

        # A Saga-source Ability required by a tradition cannot be deleted until
        # the tradition no longer requires it.
        fen_entry = _entry(pp_after, "practice:fen_lore")
        assert_refused_unchanged(
            writer,
            path,
            DeleteHouseRule(
                actor=Desk(),
                source_id=pp_id,
                entry_id="practice:fen_lore",
                instead_of=SeenEntry.of(fen_entry),
            ),
            match="while another entry uses it",
        )


def test_required_abilities_held_member_warning_and_creation_check(
    path: Path,
) -> None:
    """Changing required Abilities on a held tradition warns with
    disclosure-safe member names; confirmed edits mark In Creation members
    missing the Ability with ✘ and pass once they reach score 1; casing-only
    detail fixes save without warning."""
    put_magi(path)
    with writer_on(path) as writer:
        base = replace(FEN_WARDENS, required_abilities=())
        assert isinstance(
            answer(writer, SaveHouseRule(actor=Desk(), source_id="", draft=base)),
            Applied,
        )
        trad_id = _sources(path)[0].entries[0].id
        assert isinstance(
            answer(
                writer,
                ChooseHouse(
                    actor=Desk(),
                    read=RecordsRead({"ch-ana": _version(path, "ch-ana")}),
                    character_id="ch-ana",
                    house="house_ex_miscellanea",
                    tradition_id=trad_id,
                ),
            ),
            Applied,
        )

    set_tradition(path, trad_id, "ch-ben", "ch-hidden")
    with writer_on(path) as writer:
        src = _sources(path)[0]
        added_ab = replace(
            base,
            required_abilities=(GivenAbility(id="ab_area_lore", detail="the Fens"),),
        )
        assert draft_rules_changed(base, added_ab)
        refused = assert_refused_unchanged(
            writer,
            path,
            SaveHouseRule(
                actor=Desk(),
                source_id=src.id,
                entry_id=trad_id,
                instead_of=_entry(src, trad_id).entry,
                draft=added_ab,
                confirm_at=None,
            ),
        )
        assert "Ana" in refused.words and "Ben" in refused.words
        assert "A character another storyguide runs" in refused.words
        assert "Secret Magus" not in refused.words

        assert isinstance(
            answer(
                writer,
                SaveHouseRule(
                    actor=Desk(),
                    source_id=src.id,
                    entry_id=trad_id,
                    instead_of=_entry(src, trad_id).entry,
                    draft=added_ab,
                    confirm_at=_counter(path),
                ),
            ),
            Applied,
        )

        # Casing-only change in detail does not change the rule, so saves directly.
        recased = replace(
            added_ab,
            required_abilities=(GivenAbility(id="ab_area_lore", detail="The Fens"),),
        )
        assert not draft_rules_changed(added_ab, recased)
        src2 = _sources(path)[0]
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(
                    actor=Desk(),
                    source_id=src2.id,
                    entry_id=trad_id,
                    instead_of=_entry(src2, trad_id).entry,
                    draft=recased,
                    confirm_at=None,
                ),
            ),
            Applied,
        )

        cat = played(writer, path)
        with SagaReader.open(path) as saga:
            info = saga.info()
            ana = saga.get(Character, "ch-ana").record
        missing = check_tradition(
            RuleContext(saga=info, character=ana, place=NO_AURA, catalog=cat)
        )
        assert missing is not None and missing.mark == "✘"
        assert "Ability" in missing.words

    with SagaStore.open(path) as saga, saga.write() as tx:
        ana = saga.get(Character, "ch-ana").record
        tx.put(
            replace(
                ana,
                abilities=(AbilityXp(id="ab_area_lore", detail="the Fens", xp=5),),
            )
        )
    with writer_on(path) as writer:
        cat = played(writer, path)
        with SagaReader.open(path) as saga:
            passed = check_tradition(
                RuleContext(
                    saga=saga.info(),
                    character=saga.get(Character, "ch-ana").record,
                    place=NO_AURA,
                    catalog=cat,
                )
            )
        assert passed is not None and passed.mark == "✔"
