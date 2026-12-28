"""Full magical tradition authoring, editing, warn-then-apply, deleting,
moving, three-way pack updates, and atomic quick-to-full saving."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged, writer_on
from sources_kit import CITED, MARSH_BORN, answer, bring_in, damage, pack, played

from armarius.catalog import (
    LONG_TEXT,
    EntryRef,
    MagicalTradition,
    read_pack,
    replacement,
    source_entries,
)
from armarius.commands import (
    AddEmptySource,
    AdvanceSeason,
    Applied,
    ChooseHouse,
    ChooseTradition,
    DeleteHouseRule,
    Desk,
    JoinHouse,
    MoveHouseRules,
    MovingEntry,
    NeedsConfirmation,
    RecordsRead,
    RemoveSource,
    ReplaceSource,
    SaveHouseRule,
    SaveTraditionAndJoin,
    Seat,
    SingleWriter,
    SourceSnapshot,
    SwitchSource,
    SwitchTradition,
    TraditionDraft,
    TraditionGiftDraft,
    UndoSeason,
    WholeSaga,
    draft_of,
    unexposed_tradition_parts,
)
from armarius.records import Character, Chosen, SagaSource, SourceEntry
from armarius.remote.protocol import WireProtocolError, decode_client_message
from armarius.rules import (
    NO_AURA,
    Pick,
    RuleContext,
    belongs_to_tradition,
    check_tradition,
    is_tradition_offered,
)
from armarius.store import SagaReader, SagaStore

FEN_WARDENS_GIFTS = (
    TraditionGiftDraft(slot="minor_virtue", entry=EntryRef(id="vf_subtle_magic")),
    TraditionGiftDraft(
        slot="major_virtue",
        entry=EntryRef(id="vf_whistle_up_the_wind"),
        or_similar="a fen weather Virtue",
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
    founder="Aeldred of the Reeds",
    history="Gathered into House Ex Miscellanea after the flood of 982.",
    year_founded="982",
    culture="Fenland",
    favored_tribunals="Stonehenge",
    house_gifts=FEN_WARDENS_GIFTS,
    required_entries=(EntryRef(id="vf_animal_ken"),),
    suggested=(EntryRef(id="vf_second_sight"),),
)

MIST_WALKERS = TraditionDraft(
    name="Mist-Walkers",
    text="A hedge tradition outside House Ex Miscellanea.",
    founder="Unknown",
)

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


def _sources(path: Path) -> tuple[SagaSource, ...]:
    with SagaReader.open(path) as saga:
        return saga.saga_sources()


def _entry(source: SagaSource, entry_id: str) -> SourceEntry:
    return next(e for e in source.entries if e.id == entry_id)


def _save(writer: SingleWriter, draft: TraditionDraft, source_id: str = "") -> Applied:
    done = answer(writer, SaveHouseRule(actor=Desk(), source_id=source_id, draft=draft))
    assert isinstance(done, Applied), done
    return done


def _edit(
    source: SagaSource,
    entry_id: str,
    draft: TraditionDraft,
    *,
    confirm_at: int | None = None,
) -> SaveHouseRule:
    return SaveHouseRule(
        actor=Desk(),
        source_id=source.id,
        entry_id=entry_id,
        instead_of=_entry(source, entry_id).entry,
        draft=draft,
        confirm_at=confirm_at,
    )


def _counter(path: Path) -> int:
    with SagaReader.open(path) as saga:
        return saga.change_counter


def _put_magi(path: Path) -> None:
    magi = (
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
            type="magus",
            play_state="In Creation",
            known=False,
            storyguide_id="other_sg",
            year_of_birth=1195,
        ),
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        for magus in magi:
            tx.put(magus)


def _set_tradition(path: Path, tradition_id: str | None, *cids: str) -> None:
    with SagaStore.open(path) as saga, saga.write() as tx:
        for cid in cids:
            ch = saga.get(Character, cid).record
            tx.put(
                replace(
                    ch,
                    house="house_ex_miscellanea" if tradition_id else ch.house,
                    tradition_id=tradition_id,
                )
            )


def _version(path: Path, cid: str) -> int:
    with SagaReader.open(path) as saga:
        return saga.get(Character, cid).version


def test_tradition_authoring_atomic_hr_source_unpaged_citation_and_validation(
    path: Path,
) -> None:
    """First full tradition in an empty saga atomically creates House Rules
    (HR) with an unpaged citation; malformed drafts leave zero sources behind;
    both Ex Miscellanea and non-House traditions round-trip through draft_of."""
    with writer_on(path) as writer:
        for bad in (
            replace(FEN_WARDENS, house_gifts=FEN_WARDENS_GIFTS[:2]),
            replace(
                FEN_WARDENS,
                house_gifts=(
                    TraditionGiftDraft(
                        slot="minor_virtue", entry=EntryRef(id="vf_summon_animals")
                    ),
                    FEN_WARDENS_GIFTS[1],
                    FEN_WARDENS_GIFTS[2],
                ),
            ),
            replace(FEN_WARDENS, text="M" * (LONG_TEXT + 10), summary=""),
        ):
            assert_refused_unchanged(
                writer, path, SaveHouseRule(actor=Desk(), source_id="", draft=bad)
            )
        assert _sources(path) == ()

        _save(writer, FEN_WARDENS)
        [source] = _sources(path)
        assert (source.prefix, source.abbreviation, source.title, source.in_play) == (
            "house_rules",
            "HR",
            "House Rules",
            True,
        )
        [kept] = source.entries
        assert (kept.id, kept.delivered) == ("house_rules:tradition_fen_wardens", None)
        trad = played(writer, path).get(kept.id)
        assert isinstance(trad, MagicalTradition)
        assert (trad.citation.printed, trad.citation.page, trad.verified) == (
            "House Rules",
            None,
            False,
        )
        assert draft_of(trad) == FEN_WARDENS

        assert_refused_unchanged(
            writer,
            path,
            SaveHouseRule(actor=Desk(), source_id="", draft=MIST_WALKERS),
            match="has a source now",
        )
        _save(writer, MIST_WALKERS, source.id)
        non_house = played(writer, path).get("house_rules:tradition_mist_walkers")
        assert isinstance(non_house, MagicalTradition)
        assert non_house.house_gifts == ()
        assert draft_of(non_house) == MIST_WALKERS


def test_tradition_edit_keeps_id_on_rename_clears_summary_and_preserves_unexposed_pack_fields(
    tmp_path: Path, path: Path
) -> None:
    """Renaming keeps permanent id and member links; shortening text <= 750
    clears summary; editing a pack-authored tradition preserves unexposed
    required slots/abilities untouched; stale or unreadable edits refuse."""
    _put_magi(path)
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, PACK_TRADITION))
        trad = played(writer, path).get("practice:pack_wardens")
        assert isinstance(trad, MagicalTradition)
        parts = unexposed_tradition_parts(trad)
        assert {"required choices", "required Abilities"} <= set(parts)

        focus = Pick(
            choice="focus",
            entry=EntryRef(
                id="vf_minor_magical_focus",
                choices=(Chosen(blank="focus", value="hounds"),),
            ),
        )
        joined = answer(
            writer,
            ChooseHouse(
                actor=Desk(),
                read=RecordsRead({"ch-ana": _version(path, "ch-ana")}),
                character_id="ch-ana",
                house="house_ex_miscellanea",
                tradition_id=trad.id,
                tradition_picks=(focus,),
            ),
        )
        assert isinstance(joined, Applied), joined

        before_src = _sources(path)[0]
        before_entry = _entry(before_src, trad.id)
        draft = draft_of(trad)
        assert isinstance(draft, TraditionDraft)
        long_draft = replace(
            draft,
            name="Fen Pack Wardens",
            text="W" * (LONG_TEXT + 50),
            summary="Short warden summary.",
            year_founded="1040",
        )
        assert isinstance(
            answer(writer, _edit(before_src, trad.id, long_draft)), Applied
        )
        assert_refused_unchanged(
            writer, path, _edit(before_src, trad.id, draft), match="Look it over again"
        )

        now_src = _sources(path)[0]
        assert _entry(now_src, trad.id).delivered == before_entry.entry
        short_draft = replace(long_draft, text="Short again.", summary="Stale summary.")
        assert isinstance(answer(writer, _edit(now_src, trad.id, short_draft)), Applied)
        stored_json = json.loads(_entry(_sources(path)[0], trad.id).entry)
        assert "summary" not in stored_json
        assert stored_json["required"]["slots"][0]["key"] == "focus"
        assert stored_json["required"]["abilities"] == [{"id": "ab_animal_handling"}]
        reloaded = played(writer, path).get(trad.id)
        assert isinstance(reloaded, MagicalTradition)
        assert (reloaded.name, reloaded.year_founded) == ("Fen Pack Wardens", "1040")
        with SagaReader.open(path) as saga:
            assert belongs_to_tradition(saga.get(Character, "ch-ana").record, trad.id)

        damage(path, trad.id, {**stored_json, "future_mystery_flag": "secret_value"})
    with writer_on(path) as writer:
        damaged_src = _sources(path)[0]
        refused = assert_refused_unchanged(
            writer,
            path,
            _edit(damaged_src, trad.id, short_draft),
            match="can't read all of it",
        )
        assert "secret_value" not in refused.words
        assert "future_mystery_flag" not in refused.words
        assert src_id == damaged_src.id


def test_held_tradition_warn_then_apply_and_disclosure_safe_member_refusals(
    path: Path,
) -> None:
    """Prose/metadata/suggested edits on a held tradition save without
    confirmation. Changing House-three or required entries requires
    confirmation, naming only readable members and collapsing hidden members to
    'A character another storyguide runs'. Confirmed edits apply without
    rewriting existing members' sheets, mark In Creation members ✘, leave In
    Play members untouched, and give new members the updated entries."""
    _put_magi(path)
    with writer_on(path) as writer:
        _save(writer, FEN_WARDENS)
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

    _set_tradition(path, trad_id, "ch-ben", "ch-hidden")
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(
            Character(
                id="ch-new",
                name="New Magus",
                owner="new",
                type="magus",
                play_state="In Creation",
                known=True,
                year_of_birth=1195,
            )
        )

    with writer_on(path) as writer:
        prose_only = replace(
            FEN_WARDENS,
            name="Fen-Wardens of the Marsh",
            founder="Aeldred the Elder",
            history="Updated chronicle.",
            culture="East Anglian Fens",
            suggested=(EntryRef(id="vf_second_sight"), EntryRef(id="vf_keen_vision")),
        )
        assert isinstance(
            answer(writer, _edit(_sources(path)[0], trad_id, prose_only)), Applied
        )

        changed_rules = replace(
            prose_only,
            house_gifts=(
                TraditionGiftDraft(
                    slot="minor_virtue", entry=EntryRef(id="vf_quiet_magic")
                ),
                FEN_WARDENS_GIFTS[1],
                FEN_WARDENS_GIFTS[2],
            ),
            required_entries=(
                EntryRef(id="vf_animal_ken"),
                EntryRef(id="vf_wilderness_sense"),
            ),
        )
        with SagaReader.open(path) as saga:
            ana_before = saga.get(Character, "ch-ana").record
            ben_before = saga.get(Character, "ch-ben").record

        src = _sources(path)[0]
        stale_confirm_at = _counter(path)
        refused = assert_refused_unchanged(
            writer, path, _edit(src, trad_id, changed_rules, confirm_at=None)
        )
        assert "Ana" in refused.words and "Ben" in refused.words
        assert "A character another storyguide runs" in refused.words
        assert "Secret Magus" not in refused.words

        # A new member joining after confirm_at invalidates the stale confirmation.
        assert isinstance(
            answer(
                writer,
                ChooseHouse(
                    actor=Desk(),
                    read=RecordsRead({"ch-new": _version(path, "ch-new")}),
                    character_id="ch-new",
                    house="house_ex_miscellanea",
                    tradition_id=trad_id,
                ),
            ),
            Applied,
        )
        stale_refused = assert_refused_unchanged(
            writer,
            path,
            _edit(src, trad_id, changed_rules, confirm_at=stale_confirm_at),
            match="have changed since",
        )
        assert "New Magus" in stale_refused.words
        assert "Secret Magus" not in stale_refused.words

        # Leave tradition on ch-new so we also test fresh join after the confirmed edit.
        assert isinstance(
            answer(
                writer,
                ChooseTradition(
                    actor=Desk(),
                    read=RecordsRead({"ch-new": _version(path, "ch-new")}),
                    character_id="ch-new",
                    tradition_id=None,
                ),
            ),
            Applied,
        )

        assert isinstance(
            answer(
                writer, _edit(src, trad_id, changed_rules, confirm_at=_counter(path))
            ),
            Applied,
        )
        cat = played(writer, path)
        with SagaReader.open(path) as saga:
            info = saga.info()
            ana_after = saga.get(Character, "ch-ana").record
            ben_after = saga.get(Character, "ch-ben").record
        assert ana_after == ana_before and ben_after == ben_before

        check = check_tradition(
            RuleContext(saga=info, character=ana_after, place=NO_AURA, catalog=cat)
        )
        assert check is not None and check.mark == "✘"

        joined_new = answer(
            writer,
            ChooseHouse(
                actor=Desk(),
                read=RecordsRead({"ch-new": _version(path, "ch-new")}),
                character_id="ch-new",
                house="house_ex_miscellanea",
                tradition_id=trad_id,
            ),
        )
        assert isinstance(joined_new, Applied), joined_new
        with SagaReader.open(path) as saga:
            new_ids = {
                t.id for t in saga.get(Character, "ch-new").record.virtues_and_flaws
            }
        assert {"vf_quiet_magic", "vf_wilderness_sense"} <= new_ids
        assert "vf_subtle_magic" not in new_ids


def test_tradition_delete_refuses_members_disclosure_safely_tracks_deleted_ids_and_scrubs_unoffered(
    tmp_path: Path, path: Path
) -> None:
    """Deleting a tradition with members is refused naming only readable
    members plus 'A character another storyguide runs'. Deleting an unheld
    pack-delivered tradition records its id in deleted_ids and removes its id
    from SagaInfo.unoffered_traditions; removing a source also counts
    tradition members."""
    _put_magi(path)
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, PACK_TRADITION, MARSH_BORN))
        trad_id = "practice:pack_wardens"
        assert isinstance(
            answer(
                writer,
                SwitchTradition(actor=Desk(), tradition_id=trad_id, offered=False),
            ),
            Applied,
        )
        with SagaReader.open(path) as saga:
            assert not is_tradition_offered(saga.info(), trad_id)

    _set_tradition(path, trad_id, "ch-ana", "ch-hidden")
    with writer_on(path) as writer:
        kept = _entry(_sources(path)[0], trad_id)
        for cmd in (
            DeleteHouseRule(
                actor=Desk(), source_id=src_id, entry_id=trad_id, instead_of=kept.entry
            ),
            RemoveSource(actor=Desk(), source_id=src_id),
        ):
            refused = assert_refused_unchanged(writer, path, cmd)
            assert "Ana" in refused.words
            assert "A character another storyguide runs" in refused.words
            assert "Secret Magus" not in refused.words

    _set_tradition(path, None, "ch-ana", "ch-hidden")
    with writer_on(path) as writer:
        kept = _entry(_sources(path)[0], trad_id)
        # Mismatched was_delivered refuses as stale without deleting.
        assert_refused_unchanged(
            writer,
            path,
            DeleteHouseRule(
                actor=Desk(),
                source_id=src_id,
                entry_id=trad_id,
                instead_of=kept.entry,
                was_delivered=False,
            ),
            match="Look it over again",
        )
        done = answer(
            writer,
            DeleteHouseRule(
                actor=Desk(),
                source_id=src_id,
                entry_id=trad_id,
                instead_of=kept.entry,
                was_delivered=True,
            ),
        )
        assert isinstance(done, Applied), done
        after_src = _sources(path)[0]
        assert trad_id not in {e.id for e in after_src.entries}
        assert trad_id in after_src.deleted_ids
        with SagaReader.open(path) as saga:
            assert trad_id not in saga.info().unoffered_traditions


def test_move_tradition_reprefixes_carries_unoffered_state_refuses_members_and_undoes(
    tmp_path: Path, path: Path
) -> None:
    """Moving an unheld saga tradition via MoveHouseRules re-prefixes its id,
    carries switched-off state in SagaInfo.unoffered_traditions from old id to
    new id, reverses atomically on Season Undo, and refuses moving a held
    tradition disclosure-safely."""
    _put_magi(path)
    with writer_on(path) as writer:
        pp_id = bring_in(writer, pack(tmp_path, PACK_TRADITION, MARSH_BORN))
        assert isinstance(
            answer(
                writer,
                AddEmptySource(
                    actor=Desk(), abbreviation="HR", title="Our House Rules"
                ),
            ),
            Applied,
        )
        hr_id = next(s.id for s in _sources(path) if s.title == "Our House Rules")
        old_id, new_id = "practice:pack_wardens", "our_house_rules:pack_wardens"
        assert isinstance(
            answer(
                writer,
                SwitchTradition(actor=Desk(), tradition_id=old_id, offered=False),
            ),
            Applied,
        )
        with SagaReader.open(path) as saga:
            counter = saga.change_counter
        assert isinstance(
            answer(writer, AdvanceSeason(actor=Desk(), read=WholeSaga(counter))),
            Applied,
        )

        pp = next(s for s in _sources(path) if s.id == pp_id)
        kept = _entry(pp, old_id)
        move_cmd = MoveHouseRules(
            actor=Desk(),
            to_source_id=hr_id,
            instead_of_dest=("Our House Rules", True),
            moving=(
                MovingEntry(
                    from_source_id=pp_id, entry_id=old_id, instead_of=kept.entry
                ),
            ),
        )
        assert isinstance(answer(writer, move_cmd), Applied)
        after_pp = next(s for s in _sources(path) if s.id == pp_id)
        after_hr = next(s for s in _sources(path) if s.id == hr_id)
        assert old_id in after_pp.deleted_ids
        assert [e.id for e in after_hr.entries] == [new_id]
        assert after_hr.entries[0].delivered is None
        with SagaReader.open(path) as saga:
            assert new_id in saga.info().unoffered_traditions
            assert old_id not in saga.info().unoffered_traditions

        warned = answer(writer, UndoSeason(actor=Desk()))
        assert isinstance(warned, NeedsConfirmation)
        assert isinstance(
            answer(writer, UndoSeason(actor=Desk(), confirm_at=warned.change_counter)),
            Applied,
        )
        with SagaReader.open(path) as saga:
            assert old_id in saga.info().unoffered_traditions
            assert new_id not in saga.info().unoffered_traditions

    _set_tradition(path, old_id, "ch-ana", "ch-hidden")
    with writer_on(path) as writer:
        refused = assert_refused_unchanged(writer, path, move_cmd)
        assert "Ana" in refused.words
        assert "A character another storyguide runs" in refused.words
        assert "Secret Magus" not in refused.words


def test_three_way_pack_update_handles_magical_tradition_edits_conflicts_and_unfit(
    tmp_path: Path, path: Path
) -> None:
    """Three-way ReplaceSource keeps in-app tradition edits when pack is
    unchanged, surfaces readable tradition field diffs on conflicts, applies
    unheld 'pack' choices, and refuses unfit 'pack' choices on held traditions
    disclosure-safely."""
    _put_magi(path)
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, PACK_TRADITION))
        trad_id = "practice:pack_wardens"
        trad = played(writer, path).get(trad_id)
        assert isinstance(trad, MagicalTradition)
        draft = draft_of(trad)
        assert isinstance(draft, TraditionDraft)
        assert isinstance(
            answer(
                writer,
                _edit(
                    _sources(path)[0],
                    trad_id,
                    replace(draft, founder="Saga Founder", history="Saga history."),
                ),
            ),
            Applied,
        )

        v2_trad = {
            **PACK_TRADITION,
            "founder": "Pack Founder",
            "house_gifts": [
                {"slot": "minor_virtue", "entry": {"id": "vf_quiet_magic"}},
                {"slot": "major_virtue", "entry": {"id": "vf_summon_animals"}},
                {"slot": "major_flaw", "entry": {"id": "vf_study_requirement"}},
            ],
        }
        v2_entries = source_entries(read_pack(pack(tmp_path / "v2", v2_trad)))
        source = _sources(path)[0]
        plan = replacement(source, v2_entries, {})
        assert len(plan.conflicts) == 1
        assert {"Founder", "House entries"} <= {
            d.field for d in plan.conflicts[0].diffs
        }

        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=SourceSnapshot.of(source),
                    entries=v2_entries,
                    choices=((trad_id, "saga"),),
                ),
            ),
            Applied,
        )
        after = played(writer, path).get(trad_id)
        assert isinstance(after, MagicalTradition) and after.founder == "Saga Founder"

    _set_tradition(path, trad_id, "ch-ana", "ch-hidden")
    with writer_on(path) as writer:
        v3_trad = {
            **v2_trad,
            "founder": "Pack Founder v3",
            "required": {
                **PACK_TRADITION["required"],
                "entries": [{"id": "vf_animal_ken"}, {"id": "vf_second_sight"}],
            },
        }
        v3_entries = source_entries(read_pack(pack(tmp_path / "v3", v3_trad)))
        source = _sources(path)[0]
        refused = assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=SourceSnapshot.of(source),
                entries=v3_entries,
                choices=((trad_id, "pack"),),
            ),
        )
        assert "Ana" in refused.words
        assert "A character another storyguide runs" in refused.words
        assert "Secret Magus" not in refused.words


def test_save_tradition_and_join_atomic_house_and_outsider_and_rollback(
    path: Path,
) -> None:
    """SaveTraditionAndJoin atomically creates default HR (when empty), saves
    the tradition, and joins the character (clearing tradition_name) for both
    Edit House and Choose Tradition flows; any stale read, disabled source, or
    invalid draft rolls back both source creation and character changes."""
    _put_magi(path)
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(
            replace(saga.get(Character, "ch-ana").record, tradition_name="Fen-Wardens")
        )
        tx.put(
            replace(
                saga.get(Character, "ch-ben").record,
                house="house_ex_miscellanea",
                tradition_name="Old Hedge",
            )
        )

    with writer_on(path) as writer:
        v_ana = _version(path, "ch-ana")
        assert_refused_unchanged(
            writer,
            path,
            SaveTraditionAndJoin(
                actor=Desk(),
                read=RecordsRead({"ch-ana": 999}),
                character_id="ch-ana",
                source_id="",
                draft=FEN_WARDENS,
                with_house=JoinHouse(house="house_ex_miscellanea"),
            ),
            reason="stale",
        )
        assert_refused_unchanged(
            writer,
            path,
            SaveTraditionAndJoin(
                actor=Desk(),
                read=RecordsRead({"ch-ana": v_ana}),
                character_id="ch-ana",
                source_id="",
                draft=replace(FEN_WARDENS, house_gifts=FEN_WARDENS_GIFTS[:1]),
                with_house=JoinHouse(house="house_ex_miscellanea"),
            ),
        )
        assert_refused_unchanged(
            writer,
            path,
            SaveTraditionAndJoin(
                actor=Desk(),
                read=RecordsRead({"ch-ana": v_ana}),
                character_id="ch-ana",
                source_id="",
                draft=FEN_WARDENS,
                with_house=JoinHouse(house="house_ex_miscellanea"),
                house_picks=(
                    Pick(
                        choice="minor_virtue",
                        entry=EntryRef(id="vf_quiet_magic"),
                    ),
                ),
            ),
            match="defines no House entries",
        )
        assert _sources(path) == ()

        done = answer(
            writer,
            SaveTraditionAndJoin(
                actor=Desk(),
                read=RecordsRead({"ch-ana": v_ana}),
                character_id="ch-ana",
                source_id="",
                draft=FEN_WARDENS,
                with_house=JoinHouse(house="house_ex_miscellanea"),
            ),
        )
        assert isinstance(done, Applied), done
        [hr] = _sources(path)
        trad_id = hr.entries[0].id
        with SagaReader.open(path) as saga:
            ana = saga.get(Character, "ch-ana").record
        assert (ana.house, ana.tradition_id, ana.tradition_name) == (
            "house_ex_miscellanea",
            trad_id,
            "",
        )
        assert {
            "vf_subtle_magic",
            "vf_whistle_up_the_wind",
            "vf_deficient_technique",
            "vf_animal_ken",
        } <= {t.id for t in ana.virtues_and_flaws}

        assert isinstance(
            answer(
                writer,
                AddEmptySource(actor=Desk(), abbreviation="OFF", title="Disabled"),
            ),
            Applied,
        )
        off_id = next(s.id for s in _sources(path) if s.abbreviation == "OFF")
        assert isinstance(
            answer(writer, SwitchSource(actor=Desk(), source_id=off_id, in_play=False)),
            Applied,
        )
        v_ben = _version(path, "ch-ben")
        assert_refused_unchanged(
            writer,
            path,
            SaveTraditionAndJoin(
                actor=Desk(),
                read=RecordsRead({"ch-ben": v_ben}),
                character_id="ch-ben",
                source_id=off_id,
                draft=MIST_WALKERS,
            ),
            match="in play",
        )
        done_ben = answer(
            writer,
            SaveTraditionAndJoin(
                actor=Desk(),
                read=RecordsRead({"ch-ben": v_ben}),
                character_id="ch-ben",
                source_id=hr.id,
                draft=MIST_WALKERS,
            ),
        )
        assert isinstance(done_ben, Applied), done_ben
        with SagaReader.open(path) as saga:
            ben = saga.get(Character, "ch-ben").record
        assert (ben.tradition_id, ben.tradition_name) == (
            "house_rules:tradition_mist_walkers",
            "",
        )


def test_only_permitted_storyguide_may_author_edit_delete_move_or_join_tradition(
    path: Path,
) -> None:
    """Players cannot author, edit, delete, move, or SaveTraditionAndJoin;
    another storyguide cannot SaveTraditionAndJoin on a character they do not
    run (known or hidden, refused identically to an absent character); and no
    wire message carries these Commands."""
    _put_magi(path)
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(
            Character(
                id="ch-other-known",
                name="Known Other",
                owner="other",
                type="magus",
                play_state="In Creation",
                known=True,
                storyguide_id="other_sg",
                year_of_birth=1195,
            )
        )

    with writer_on(path) as writer:
        _save(writer, FEN_WARDENS)
        assert isinstance(
            answer(
                writer, AddEmptySource(actor=Desk(), abbreviation="HR2", title="Second")
            ),
            Applied,
        )
        hr, hr2 = _sources(path)
        kept = hr.entries[0]
        writer.admit("ana", "player")
        writer.admit("sg1", "storyguide")

        for cmd in (
            SaveHouseRule(actor=Seat("ana"), source_id=hr.id, draft=MIST_WALKERS),
            SaveHouseRule(
                actor=Seat("ana"),
                source_id=hr.id,
                entry_id=kept.id,
                instead_of=kept.entry,
                draft=replace(FEN_WARDENS, founder="Tampered"),
            ),
            DeleteHouseRule(
                actor=Seat("ana"),
                source_id=hr.id,
                entry_id=kept.id,
                instead_of=kept.entry,
            ),
            MoveHouseRules(
                actor=Seat("ana"),
                to_source_id=hr2.id,
                instead_of_dest=(hr2.title, hr2.in_play),
                moving=(
                    MovingEntry(
                        from_source_id=hr.id, entry_id=kept.id, instead_of=kept.entry
                    ),
                ),
            ),
            SaveTraditionAndJoin(
                actor=Seat("ana"),
                read=RecordsRead({"ch-ana": _version(path, "ch-ana")}),
                character_id="ch-ana",
                source_id=hr.id,
                draft=MIST_WALKERS,
                with_house=JoinHouse(house="house_ex_miscellanea"),
            ),
        ):
            assert_refused_unchanged(writer, path, cmd, reason="not permitted")

        ref_hidden = assert_refused_unchanged(
            writer,
            path,
            SaveTraditionAndJoin(
                actor=Seat("sg1"),
                read=RecordsRead({"ch-hidden": _version(path, "ch-hidden")}),
                character_id="ch-hidden",
                source_id=hr.id,
                draft=MIST_WALKERS,
            ),
            reason="not permitted",
        )
        ref_absent = assert_refused_unchanged(
            writer,
            path,
            SaveTraditionAndJoin(
                actor=Seat("sg1"),
                read=RecordsRead({"ch-missing": 1}),
                character_id="ch-missing",
                source_id=hr.id,
                draft=MIST_WALKERS,
            ),
            reason="not permitted",
        )
        assert ref_hidden.words == ref_absent.words

        assert_refused_unchanged(
            writer,
            path,
            SaveTraditionAndJoin(
                actor=Seat("sg1"),
                read=RecordsRead({"ch-other-known": _version(path, "ch-other-known")}),
                character_id="ch-other-known",
                source_id=hr.id,
                draft=MIST_WALKERS,
            ),
            reason="not permitted",
        )

    for msg_type in ("save_house_rule", "save_tradition_and_join", "delete_house_rule"):
        with pytest.raises(WireProtocolError):
            decode_client_message(
                json.dumps({"type": msg_type, "request_id": "r1"}).encode("utf-8")
            )
