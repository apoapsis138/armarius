"""Three-way Content pack updates (`ReplaceSource`) and moving House rules
between Saga sources (`MoveHouseRules`)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from conftest import assert_refused_unchanged, writer_on
from sources_kit import (
    CITED,
    FEN_LORE,
    MARSH_BORN,
    NIGHT_LORE,
    answer,
    bring_in,
    holding,
    pack,
    played,
)

from armarius import port
from armarius.catalog import (
    Ability,
    VirtueOrFlaw,
    read_pack,
    source_entries,
)
from armarius.commands import (
    AbilityDraft,
    AddEmptySource,
    AdvanceSeason,
    Applied,
    DeleteHouseRule,
    Desk,
    EditSource,
    MoveHouseRules,
    NeedsConfirmation,
    ReplaceSource,
    SaveHouseRule,
    Seat,
    UndoSeason,
    WholeSaga,
    draft_of,
)
from armarius.records import Character, SagaSource, SourceEntry, TakenEntry
from armarius.seats import DESKTOP
from armarius.store import SagaReader, SagaStore

RESTLESS: dict[str, Any] = {
    **MARSH_BORN,
    "id": "practice:restless",
    "name": "Restless Feet",
    "kind": "flaw",
    "text": "You wander.",
}
BOG_LORE: dict[str, Any] = {
    **FEN_LORE,
    "id": "practice:bog_lore",
    "name": "Bog Lore",
    "text": "Paths across deep bogs.",
}
REED_WALKER: dict[str, Any] = {
    **MARSH_BORN,
    "id": "practice:reed_walker",
    "name": "Reed-Walker",
    "text": "Quiet in the reeds.",
}


def _sources(path: Path) -> dict[str, SagaSource]:
    with SagaReader.open(path) as saga:
        return {source.title: source for source in saga.saga_sources()}


def _entry(source: SagaSource, entry_id: str) -> SourceEntry:
    return next(e for e in source.entries if e.id == entry_id)


def _json(entry: SourceEntry) -> dict[str, Any]:
    return json.loads(entry.entry)


def test_three_way_pack_update_covers_all_six_merge_cases(tmp_path: Path, path: Path):
    """Untouched updates, kept local edits, new vs stayed deleted,
    gone-from-pack clearing delivered, and local-only untouched."""
    with writer_on(path) as writer:
        src_id = bring_in(
            writer, pack(tmp_path, MARSH_BORN, FEN_LORE, RESTLESS, REED_WALKER)
        )
        src = _sources(path)["Practice Pack"]
        assert isinstance(
            answer(
                writer,
                DeleteHouseRule(
                    actor=Desk(),
                    source_id=src_id,
                    entry_id="practice:reed_walker",
                    instead_of=_entry(src, "practice:reed_walker").entry,
                ),
            ),
            Applied,
        )
        src = _sources(path)["Practice Pack"]
        fen_edit = AbilityDraft(
            name="Fen Lore",
            type="general",
            needs_experience=False,
            specialties=("reeds", "skiffs"),
            page=1,
            text="Local fen notes.",
        )
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(
                    actor=Desk(),
                    source_id=src_id,
                    entry_id="practice:fen_lore",
                    instead_of=_entry(src, "practice:fen_lore").entry,
                    draft=fen_edit,
                ),
            ),
            Applied,
        )
        assert isinstance(
            answer(
                writer, SaveHouseRule(actor=Desk(), source_id=src_id, draft=NIGHT_LORE)
            ),
            Applied,
        )
        v2_marsh = {**MARSH_BORN, "text": "Pack v2 fen text."}
        v2_entries = source_entries(
            read_pack(pack(tmp_path / "v2", v2_marsh, FEN_LORE, REED_WALKER, BOG_LORE))
        )
        src = _sources(path)["Practice Pack"]
        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=src.entries,
                    instead_of_deleted=src.deleted_ids,
                    instead_of_title=src.title,
                    entries=v2_entries,
                ),
            ),
            Applied,
        )
        after = _sources(path)["Practice Pack"]
        assert {e.id for e in after.entries} == {
            "practice:marsh_born",
            "practice:fen_lore",
            "practice:restless",
            "practice:ab_night_lore",
            "practice:bog_lore",
        }
        assert after.deleted_ids == ("practice:reed_walker",)
        marsh = _entry(after, "practice:marsh_born")
        assert _json(marsh)["text"] == "Pack v2 fen text."
        assert marsh.delivered is not None
        assert json.loads(marsh.delivered)["text"] == "Pack v2 fen text."
        assert _json(_entry(after, "practice:fen_lore"))["text"] == "Local fen notes."
        assert _entry(after, "practice:restless").delivered is None
        assert _entry(after, "practice:ab_night_lore").delivered is None
        assert _entry(after, "practice:bog_lore").delivered is not None


def test_three_way_conflict_choices_advance_delivered_either_way(
    tmp_path: Path, path: Path
):
    """Conflicting edits require an explicit Keep saga's or Take pack's choice
    and advance delivered either way so the same conflict is not re-asked."""
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        src = _sources(path)["Practice Pack"]
        fen_edit = AbilityDraft(
            name="Fen Lore",
            type="general",
            needs_experience=False,
            specialties=("reeds", "skiffs"),
            page=1,
            text="Local fen notes.",
        )
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(
                    actor=Desk(),
                    source_id=src_id,
                    entry_id="practice:fen_lore",
                    instead_of=_entry(src, "practice:fen_lore").entry,
                    draft=fen_edit,
                ),
            ),
            Applied,
        )
        v2_fen = {**FEN_LORE, "text": "Pack v2 fen notes."}
        v2_entries = source_entries(
            read_pack(pack(tmp_path / "v2", MARSH_BORN, v2_fen))
        )
        src = _sources(path)["Practice Pack"]
        assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=src.entries,
                instead_of_deleted=src.deleted_ids,
                instead_of_title=src.title,
                entries=v2_entries,
                choices=(),
            ),
        )
        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=src.entries,
                    instead_of_deleted=src.deleted_ids,
                    instead_of_title=src.title,
                    entries=v2_entries,
                    choices=(("practice:fen_lore", "saga"),),
                ),
            ),
            Applied,
        )
        after_v2 = _sources(path)["Practice Pack"]
        fen_v2 = _entry(after_v2, "practice:fen_lore")
        assert _json(fen_v2)["text"] == "Local fen notes."
        assert fen_v2.delivered is not None
        assert json.loads(fen_v2.delivered)["text"] == "Pack v2 fen notes."

        # Re-importing v2 has no conflict because delivered already matches v2.
        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=after_v2.entries,
                    instead_of_deleted=after_v2.deleted_ids,
                    instead_of_title=after_v2.title,
                    entries=v2_entries,
                    choices=(),
                ),
            ),
            Applied,
        )

        # Pack v3 changes Fen Lore again -> Conflict, choose Take pack's.
        v3_fen = {**FEN_LORE, "text": "Pack v3 fen notes."}
        v3_entries = source_entries(
            read_pack(pack(tmp_path / "v3", MARSH_BORN, v3_fen))
        )
        after_v2 = _sources(path)["Practice Pack"]
        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=after_v2.entries,
                    instead_of_deleted=after_v2.deleted_ids,
                    instead_of_title=after_v2.title,
                    entries=v3_entries,
                    choices=(("practice:fen_lore", "pack"),),
                ),
            ),
            Applied,
        )
        fen_v3 = _entry(_sources(path)["Practice Pack"], "practice:fen_lore")
        assert _json(fen_v3)["text"] == "Pack v3 fen notes."
        loaded = played(writer, path).get("practice:fen_lore")
        assert isinstance(loaded, Ability) and loaded.text == "Pack v3 fen notes."


def test_renamed_source_book_does_not_cause_false_conflict_on_pack_update(
    tmp_path: Path, path: Path
):
    """After EditSource renames a source, untouched entries whose book followed
    source.title still register as untouched and keep source.title on update."""
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        assert isinstance(
            answer(
                writer,
                EditSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=("PP", "Practice Pack"),
                    abbreviation="UR",
                    title="Usk Rules",
                ),
            ),
            Applied,
        )
        src = _sources(path)["Usk Rules"]
        assert _json(_entry(src, "practice:marsh_born"))["book"] == "Usk Rules"

        v2_entries = source_entries(
            read_pack(
                pack(
                    tmp_path / "v2",
                    {
                        **MARSH_BORN,
                        "book": "Practice Pack 2e",
                        "text": "Updated fen blessing.",
                    },
                    FEN_LORE,
                )
            )
        )
        # Strip delivered on incoming entries to verify replacement stamps delivered=inc.entry.
        unmarked = tuple(replace(e, delivered=None) for e in v2_entries)
        # No conflict choice needed because book-only match to source.title is untouched!
        done = answer(
            writer,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=src.entries,
                instead_of_deleted=src.deleted_ids,
                instead_of_title=src.title,
                entries=unmarked,
                choices=(),
            ),
        )
        assert isinstance(done, Applied), done
        after = _sources(path)["Usk Rules"]
        marsh = _entry(after, "practice:marsh_born")
        assert _json(marsh)["text"] == "Updated fen blessing."
        assert _json(marsh)["book"] == "Usk Rules"
        assert marsh.delivered is not None
        assert json.loads(marsh.delivered)["book"] == "Practice Pack 2e"
        loaded = played(writer, path).get("practice:marsh_born")
        assert isinstance(loaded, VirtueOrFlaw) and loaded.citation.book == "Usk Rules"

        # Duplicate incoming IDs and wrong-prefix incoming IDs are refused as Refusal.
        assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=after.entries,
                instead_of_deleted=after.deleted_ids,
                instead_of_title=after.title,
                entries=(v2_entries[0], v2_entries[0]),
            ),
            match="same entry id twice",
        )
        wrong_prefix = SourceEntry(
            id="other:marsh_born",
            entry=json.dumps({**MARSH_BORN, "id": "other:marsh_born"}),
        )
        assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=after.entries,
                instead_of_deleted=after.deleted_ids,
                instead_of_title=after.title,
                entries=(wrong_prefix,),
            ),
            match="must start with practice:",
        )


def test_replace_refuses_local_collision_unfit_conflict_and_stale_source(
    tmp_path: Path, path: Path
):
    """Refuses local-entry ID collision (including re-introduced gone-from-pack
    entries), unfit Take pack's on a held conflict (disclosure-safe), and
    concurrent source edits while Replace is open."""
    marsh = TakenEntry(id="practice:marsh_born", copy_id="m1")
    holding(path, marsh)
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(
            Character(
                id="hob",
                name="Hob",
                storyguide_id="ana",
                virtues_and_flaws=(marsh,),
            )
        )
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        # Save a local entry whose ID will collide with a new pack entry.
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(actor=Desk(), source_id=src_id, draft=NIGHT_LORE),
            ),
            Applied,
        )
        src = _sources(path)["Practice Pack"]
        colliding = {**FEN_LORE, "id": "practice:ab_night_lore", "name": "Night Lore"}
        v_collide = source_entries(
            read_pack(pack(tmp_path / "col", MARSH_BORN, FEN_LORE, colliding))
        )
        assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=src.entries,
                instead_of_deleted=src.deleted_ids,
                instead_of_title=src.title,
                entries=v_collide,
            ),
            match="already a House rule written in Practice Pack",
        )

        # Edit Marsh-Born text locally, then pack changes Marsh-Born to a Flaw ->
        # Conflict: Take pack's is refused as unfit (naming only readable holders),
        # while Keep saga's succeeds!
        src = _sources(path)["Practice Pack"]
        marsh_entry = _entry(src, "practice:marsh_born")
        marsh_loaded = played(writer, path).get("practice:marsh_born")
        assert isinstance(marsh_loaded, VirtueOrFlaw)
        marsh_draft = replace(draft_of(marsh_loaded), text="Saga edited Marsh-Born.")
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(
                    actor=Desk(),
                    source_id=src_id,
                    entry_id=marsh_entry.id,
                    instead_of=marsh_entry.entry,
                    draft=marsh_draft,
                ),
            ),
            Applied,
        )
        src = _sources(path)["Practice Pack"]
        unfit_marsh = {**MARSH_BORN, "kind": "flaw", "text": "Pack turned flaw."}
        v_unfit = source_entries(
            read_pack(pack(tmp_path / "unfit", unfit_marsh, FEN_LORE))
        )
        refused = assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=src.entries,
                instead_of_deleted=src.deleted_ids,
                instead_of_title=src.title,
                entries=v_unfit,
                choices=(("practice:marsh_born", "pack"),),
            ),
        )
        assert "Alys: Marsh-Born" in refused.words
        assert "A character another storyguide runs" in refused.words
        assert "Hob" not in refused.words

        # Stale check: title or deleted_ids changed concurrently while dialog open.
        assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=src.entries,
                instead_of_deleted=("practice:phantom",),
                instead_of_title=src.title,
                entries=v_unfit,
                choices=(("practice:marsh_born", "saga"),),
            ),
            match="has changed since",
        )
        assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=src.entries,
                instead_of_deleted=src.deleted_ids,
                instead_of_title="Old Title",
                entries=v_unfit,
                choices=(("practice:marsh_born", "saga"),),
            ),
            match="has changed since",
        )

        # Keep saga's on the unfit conflict succeeds and advances delivered!
        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=src.entries,
                    instead_of_deleted=src.deleted_ids,
                    instead_of_title=src.title,
                    entries=v_unfit,
                    choices=(("practice:marsh_born", "saga"),),
                ),
            ),
            Applied,
        )

        # Gone-from-pack entry re-introduced in a later pack collides cleanly.
        src = _sources(path)["Practice Pack"]
        v_drop_fen = source_entries(read_pack(pack(tmp_path / "drop", unfit_marsh)))
        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=src.entries,
                    instead_of_deleted=src.deleted_ids,
                    instead_of_title=src.title,
                    entries=v_drop_fen,
                ),
            ),
            Applied,
        )
        src = _sources(path)["Practice Pack"]
        assert _entry(src, "practice:fen_lore").delivered is None
        v_reintro = source_entries(
            read_pack(pack(tmp_path / "reintro", unfit_marsh, FEN_LORE))
        )
        assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=src.entries,
                instead_of_deleted=src.deleted_ids,
                instead_of_title=src.title,
                entries=v_reintro,
            ),
            match="already a House rule written in Practice Pack",
        )


def test_move_house_rules_reprefixes_tracks_deleted_ids_and_undoes_atomically(
    tmp_path: Path, path: Path
):
    """Moving pack-delivered and local House rules re-prefixes IDs, updates
    book when matching old title, clears delivered, adds only pack-delivered
    old IDs to original deleted_ids, and reverses cleanly on Season Undo."""
    with writer_on(path) as writer:
        pp_id = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        assert isinstance(
            answer(
                writer, SaveHouseRule(actor=Desk(), source_id=pp_id, draft=NIGHT_LORE)
            ),
            Applied,
        )
        assert isinstance(
            answer(
                writer,
                AddEmptySource(
                    actor=Desk(), abbreviation="HR", title="Our House Rules"
                ),
            ),
            Applied,
        )
        hr_id = _sources(path)["Our House Rules"].id
        with SagaReader.open(path) as saga:
            counter = saga.change_counter
        assert isinstance(
            answer(writer, AdvanceSeason(actor=Desk(), read=WholeSaga(counter))),
            Applied,
        )
        before_move = _sources(path)
        pp = before_move["Practice Pack"]
        fen = _entry(pp, "practice:fen_lore")
        night = _entry(pp, "practice:ab_night_lore")

        done = answer(
            writer,
            MoveHouseRules(
                actor=Desk(),
                to_source_id=hr_id,
                instead_of_dest=("Our House Rules", True),
                moving=(
                    (pp_id, fen.id, fen.entry),
                    (pp_id, night.id, night.entry),
                ),
            ),
        )
        assert isinstance(done, Applied), done

        after = _sources(path)
        assert [e.id for e in after["Practice Pack"].entries] == ["practice:marsh_born"]
        # Pack-delivered fen_lore recorded in deleted_ids; local ab_night_lore NOT recorded!
        assert after["Practice Pack"].deleted_ids == ("practice:fen_lore",)
        hr = after["Our House Rules"]
        assert [e.id for e in hr.entries] == [
            "our_house_rules:fen_lore",
            "our_house_rules:ab_night_lore",
        ]
        for moved in hr.entries:
            assert moved.delivered is None
            assert _json(moved)["id"] == moved.id
            assert _json(moved)["book"] == "Our House Rules"
        cat = played(writer, path)
        assert "our_house_rules:fen_lore" in cat and "practice:fen_lore" not in cat

        # Season Undo puts both sources, entries, and deleted_ids back atomically.
        warned = answer(writer, UndoSeason(actor=Desk()))
        assert isinstance(warned, NeedsConfirmation)
        assert isinstance(
            answer(writer, UndoSeason(actor=Desk(), confirm_at=warned.change_counter)),
            Applied,
        )
        restored = _sources(path)
        assert restored == before_move
        assert "practice:fen_lore" in played(writer, path)
        assert "our_house_rules:fen_lore" not in played(writer, path)


def test_move_house_rules_refuses_held_referenced_colliding_and_stale_atomically(
    tmp_path: Path, path: Path
):
    """Any held, referenced, destination-colliding, batch-colliding, or stale
    entry in a MoveHouseRules batch refuses the entire batch atomically and
    names only readable holders."""
    marsh = TakenEntry(id="practice:marsh_born", copy_id="m1")
    holding(path, marsh)
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(
            Character(
                id="hob",
                name="Hob",
                storyguide_id="ana",
                virtues_and_flaws=(marsh,),
            )
        )
    grants_fen = {
        **MARSH_BORN,
        "id": "practice:fen_gift",
        "name": "Fen Gift",
        "grants": {"abilities": [{"id": "practice:fen_lore"}]},
    }
    house_entry = {**CITED, "id": "practice:fen_house", "kind": "house", "name": "Fen"}
    with writer_on(path) as writer:
        pp_id = bring_in(
            writer,
            pack(tmp_path, MARSH_BORN, FEN_LORE, RESTLESS, grants_fen, house_entry),
        )
        hr_id = bring_in(
            writer,
            pack(
                tmp_path,
                {**RESTLESS, "id": "hr:restless"},
                name="hr",
            ),
            "HR",
            "Our House Rules",
        )
        hv_id = bring_in(
            writer,
            pack(
                tmp_path,
                {**BOG_LORE, "id": "hv:shared_slug"},
                name="hv",
            ),
            "HV",
            "The Vale",
        )
        pp = _sources(path)["Practice Pack"]
        restless = _entry(pp, "practice:restless")
        marsh_entry = _entry(pp, "practice:marsh_born")
        fen = _entry(pp, "practice:fen_lore")
        fen_house = _entry(pp, "practice:fen_house")

        # 1. Held entry (even combined with a valid entry) refuses atomically,
        #    naming only readable holder Alys and collapsing hidden Hob.
        refused = assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Desk(),
                to_source_id=hv_id,
                instead_of_dest=("The Vale", True),
                moving=(
                    (pp_id, restless.id, restless.entry),
                    (pp_id, marsh_entry.id, marsh_entry.entry),
                ),
            ),
        )
        assert "Alys" in refused.words
        assert "A character another storyguide runs" in refused.words
        assert "Hob" not in refused.words

        # 2. Referenced entry refuses atomically (nothing moved).
        refused = assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Desk(),
                to_source_id=hv_id,
                instead_of_dest=("The Vale", True),
                moving=(
                    (pp_id, restless.id, restless.entry),
                    (pp_id, fen.id, fen.entry),
                ),
            ),
        )
        assert "Fen Gift" in refused.words

        # 3. Destination ID collision refuses atomically (nothing moved).
        assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Desk(),
                to_source_id=hr_id,
                instead_of_dest=("Our House Rules", True),
                moving=((pp_id, restless.id, restless.entry),),
            ),
            match="already has an entry with that id",
        )

        # 4. Two entries in one batch collapsing to the same destination ID refuse atomically.
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(
                    actor=Desk(),
                    source_id=pp_id,
                    draft=AbilityDraft(
                        name="Shared Slug",
                        type="general",
                        needs_experience=False,
                    ),
                ),
            ),
            Applied,
        )
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(
                    actor=Desk(),
                    source_id=hv_id,
                    draft=AbilityDraft(
                        name="Shared Slug",
                        type="general",
                        needs_experience=False,
                    ),
                ),
            ),
            Applied,
        )
        pp_now = _sources(path)["Practice Pack"]
        hv_now = _sources(path)["The Vale"]
        assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Desk(),
                to_source_id=hr_id,
                instead_of_dest=("Our House Rules", True),
                moving=(
                    (
                        pp_id,
                        "practice:ab_shared_slug",
                        _entry(pp_now, "practice:ab_shared_slug").entry,
                    ),
                    (
                        hv_id,
                        "hv:ab_shared_slug",
                        _entry(hv_now, "hv:ab_shared_slug").entry,
                    ),
                ),
            ),
            match="same id",
        )

        # 5. Structural non-House-rule entry refuses.
        assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Desk(),
                to_source_id=hr_id,
                instead_of_dest=("Our House Rules", True),
                moving=((pp_id, fen_house.id, fen_house.entry),),
            ),
            match="can't be moved",
        )

        # 6. Stale entry JSON and stale destination state refuse.
        assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Desk(),
                to_source_id=hv_id,
                instead_of_dest=("The Vale", True),
                moving=((pp_id, restless.id, '{"stale": true}'),),
            ),
            match="has changed since",
        )
        assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Desk(),
                to_source_id=hv_id,
                instead_of_dest=("The Vale", False),
                moving=((pp_id, restless.id, restless.entry),),
            ),
            match="has changed since",
        )

        # 7. Player seat refused.
        writer.admit("ana", "player")
        assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Seat("ana"),
                to_source_id=hv_id,
                instead_of_dest=("The Vale", True),
                moving=((pp_id, restless.id, restless.entry),),
            ),
            reason="not permitted",
        )


def test_bring_in_opens_conflict_box_when_take_packs_is_needed_and_move_refuses_self_ref(
    tmp_path: Path, path: Path
):
    """When Keep saga's would fail catalog checks on a conflict but Take pack's
    passes, bring_in still opens the Replace dialog; moving a self-referencing
    entry refuses rather than leaving a dangling id."""
    reed: dict[str, Any] = {
        **MARSH_BORN,
        "id": "practice:reed",
        "name": "Reed",
        "grants": {"abilities": [{"id": "practice:fen_lore"}]},
    }
    self_ref: dict[str, Any] = {
        **MARSH_BORN,
        "id": "practice:self_ref",
        "name": "Self Ref",
        "modifiers": [
            {"total": "creation_xp", "target": "practice:self_ref", "amount": 5}
        ],
    }
    with writer_on(path) as writer:
        pp_id = bring_in(writer, pack(tmp_path, reed, FEN_LORE, self_ref))
        assert isinstance(
            answer(
                writer,
                AddEmptySource(
                    actor=Desk(), abbreviation="HR", title="Our House Rules"
                ),
            ),
            Applied,
        )
        hr_id = _sources(path)["Our House Rules"].id
        pp = _sources(path)["Practice Pack"]
        assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Desk(),
                to_source_id=hr_id,
                instead_of_dest=("Our House Rules", True),
                moving=(
                    (pp_id, "practice:self_ref", _entry(pp, "practice:self_ref").entry),
                ),
            ),
            match="refers to itself",
        )
        # Edit Reed's text locally; pack v2 adds a blank to Fen Lore and updates Reed's grant.
        reed_loaded = played(writer, path).get("practice:reed")
        assert isinstance(reed_loaded, VirtueOrFlaw)
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(
                    actor=Desk(),
                    source_id=pp_id,
                    entry_id="practice:reed",
                    instead_of=_entry(pp, "practice:reed").entry,
                    draft=replace(draft_of(reed_loaded), text="Saga edited Reed."),
                ),
            ),
            Applied,
        )
        v2_fen = {**FEN_LORE, "name": "Fen Lore: {fen}"}
        v2_reed = {
            **reed,
            "grants": {"abilities": [{"id": "practice:fen_lore", "detail": "Reeds"}]},
        }
        v2_folder = pack(tmp_path / "v2", v2_reed, v2_fen, self_ref)
        catalog = played(writer, path)
        with SagaReader.open(path) as saga:
            act = port.bring_in(v2_folder, saga, DESKTOP, lambda: catalog)
        assert isinstance(act, port.Act)
        pp_now = _sources(path)["Practice Pack"]
        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=pp_id,
                    instead_of=pp_now.entries,
                    instead_of_deleted=pp_now.deleted_ids,
                    instead_of_title=pp_now.title,
                    entries=source_entries(read_pack(v2_folder)),
                    choices=(("practice:reed", "pack"),),
                ),
            ),
            Applied,
        )
