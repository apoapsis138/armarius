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
    damage,
    holding,
    pack,
    played,
)

from armarius import port
from armarius.catalog import (
    Ability,
    VirtueOrFlaw,
    is_house_rule,
    read_pack,
    replacement,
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
    MovingEntry,
    NeedsConfirmation,
    ReplaceSource,
    SaveHouseRule,
    Seat,
    SourceSnapshot,
    SwitchSource,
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
                    instead_of=SourceSnapshot.of(src),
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
                instead_of=SourceSnapshot.of(src),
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
                    instead_of=SourceSnapshot.of(src),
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

        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=SourceSnapshot.of(after_v2),
                    entries=v2_entries,
                    choices=(),
                ),
            ),
            Applied,
        )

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
                    instead_of=SourceSnapshot.of(after_v2),
                    entries=v3_entries,
                    choices=(("practice:fen_lore", "pack"),),
                ),
            ),
            Applied,
        )
        fen_v3 = _entry(_sources(path)["Practice Pack"], "practice:fen_lore")
        assert _json(fen_v3)["text"] == "Pack v3 fen notes."
        assert fen_v3.delivered is not None
        assert json.loads(fen_v3.delivered)["text"] == "Pack v3 fen notes."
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
        unmarked = tuple(replace(e, delivered=None) for e in v2_entries)
        done = answer(
            writer,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=SourceSnapshot.of(src),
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

        assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=SourceSnapshot.of(after),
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
                instead_of=SourceSnapshot.of(after),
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
                instead_of=SourceSnapshot.of(src),
                entries=v_collide,
            ),
            match="already a House rule written in Practice Pack",
        )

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
                instead_of=SourceSnapshot.of(src),
                entries=v_unfit,
                choices=(("practice:marsh_born", "pack"),),
            ),
        )
        assert "Alys: Marsh-Born" in refused.words
        assert "A character another storyguide runs" in refused.words
        assert "Hob" not in refused.words

        for stale in (
            replace(SourceSnapshot.of(src), deleted_ids=("practice:phantom",)),
            replace(SourceSnapshot.of(src), title="Old Title"),
        ):
            assert_refused_unchanged(
                writer,
                path,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=stale,
                    entries=v_unfit,
                    choices=(("practice:marsh_born", "saga"),),
                ),
                match="has changed since",
            )

        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=SourceSnapshot.of(src),
                    entries=v_unfit,
                    choices=(("practice:marsh_born", "saga"),),
                ),
            ),
            Applied,
        )
        after_keep = _entry(_sources(path)["Practice Pack"], "practice:marsh_born")
        assert after_keep.delivered is not None
        assert json.loads(after_keep.delivered)["text"] == "Pack turned flaw."

        src = _sources(path)["Practice Pack"]
        v_drop_fen = source_entries(read_pack(pack(tmp_path / "drop", unfit_marsh)))
        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=SourceSnapshot.of(src),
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
                instead_of=SourceSnapshot.of(src),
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
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id=fen.id,
                        instead_of=fen.entry,
                    ),
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id=night.id,
                        instead_of=night.entry,
                    ),
                ),
            ),
        )
        assert isinstance(done, Applied), done

        after = _sources(path)
        assert [e.id for e in after["Practice Pack"].entries] == ["practice:marsh_born"]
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

        # Mix a movable entry with a held one to prove atomic refusal and
        # disclosure filtering (Alys readable, Hob run by another storyguide).
        refused = assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Desk(),
                to_source_id=hv_id,
                instead_of_dest=("The Vale", True),
                moving=(
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id=restless.id,
                        instead_of=restless.entry,
                    ),
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id=marsh_entry.id,
                        instead_of=marsh_entry.entry,
                    ),
                ),
            ),
        )
        assert "Alys" in refused.words
        assert "A character another storyguide runs" in refused.words
        assert "Hob" not in refused.words

        refused = assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Desk(),
                to_source_id=hv_id,
                instead_of_dest=("The Vale", True),
                moving=(
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id=restless.id,
                        instead_of=restless.entry,
                    ),
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id=fen.id,
                        instead_of=fen.entry,
                    ),
                ),
            ),
        )
        assert "Fen Gift" in refused.words

        assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Desk(),
                to_source_id=hr_id,
                instead_of_dest=("Our House Rules", True),
                moving=(
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id=restless.id,
                        instead_of=restless.entry,
                    ),
                ),
            ),
            match="already has an entry with that id",
        )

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
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id="practice:ab_shared_slug",
                        instead_of=_entry(pp_now, "practice:ab_shared_slug").entry,
                    ),
                    MovingEntry(
                        from_source_id=hv_id,
                        entry_id="hv:ab_shared_slug",
                        instead_of=_entry(hv_now, "hv:ab_shared_slug").entry,
                    ),
                ),
            ),
            match="same id",
        )

        assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Desk(),
                to_source_id=hr_id,
                instead_of_dest=("Our House Rules", True),
                moving=(
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id=fen_house.id,
                        instead_of=fen_house.entry,
                    ),
                ),
            ),
            match="can't be moved",
        )

        assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Desk(),
                to_source_id=hv_id,
                instead_of_dest=("The Vale", True),
                moving=(
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id=restless.id,
                        instead_of='{"stale": true}',
                    ),
                ),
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
                moving=(
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id=restless.id,
                        instead_of=restless.entry,
                    ),
                ),
            ),
            match="has changed since",
        )

        writer.admit("ana", "player")
        assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Seat("ana"),
                to_source_id=hv_id,
                instead_of_dest=("The Vale", True),
                moving=(
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id=restless.id,
                        instead_of=restless.entry,
                    ),
                ),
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
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id="practice:self_ref",
                        instead_of=_entry(pp, "practice:self_ref").entry,
                    ),
                ),
            ),
            match="refers to itself",
        )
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
                    instead_of=SourceSnapshot.of(pp_now),
                    entries=source_entries(read_pack(v2_folder)),
                    choices=(("practice:reed", "pack"),),
                ),
            ),
            Applied,
        )


def test_pack_metadata_only_long_diffs_matched_edits_and_empty_update(
    tmp_path: Path, path: Path
):
    """Book/verified-only pack changes on an edited rule stay kept_edited,
    long shared prefixes window around their first difference, matching saga
    edits show under Already matches pack, and an empty update lists rules as
    Gone from pack."""
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        src = _sources(path)["Practice Pack"]
        marsh_loaded = played(writer, path).get("practice:marsh_born")
        assert isinstance(marsh_loaded, VirtueOrFlaw)
        shared_prefix = "Raised among the deep reed beds of the northern fens " * 3
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(
                    actor=Desk(),
                    source_id=src_id,
                    entry_id="practice:marsh_born",
                    instead_of=_entry(src, "practice:marsh_born").entry,
                    draft=replace(
                        draft_of(marsh_loaded), text=f"{shared_prefix}local ending."
                    ),
                ),
            ),
            Applied,
        )
        src = _sources(path)["Practice Pack"]

        meta_only = source_entries(
            read_pack(
                pack(
                    tmp_path / "meta",
                    {**MARSH_BORN, "book": "Practice Pack 2e", "verified": True},
                    FEN_LORE,
                )
            )
        )
        now_meta = replacement(src, meta_only, {})
        assert not now_meta.conflicts
        assert [e.id for e in now_meta.kept_edited] == ["practice:marsh_born"]

        long_pack = source_entries(
            read_pack(
                pack(
                    tmp_path / "long",
                    {**MARSH_BORN, "text": f"{shared_prefix}pack ending."},
                    FEN_LORE,
                )
            )
        )
        now_long = replacement(src, long_pack, {})
        assert len(now_long.conflicts) == 1
        [diff] = now_long.conflicts[0].diffs
        assert diff.saga != diff.pack
        assert "local ending" in diff.saga and "pack ending" in diff.pack

        matched_folder = pack(
            tmp_path / "matched",
            {**MARSH_BORN, "text": f"{shared_prefix}local ending."},
            FEN_LORE,
        )
        catalog = played(writer, path)
        with SagaReader.open(path) as saga:
            act = port.bring_in(matched_folder, saga, DESKTOP, lambda: catalog)
            assert isinstance(act, port.Act)
            req = act.form.request(saga, DESKTOP, catalog)
        assert req is not None
        asked = req.asks({})
        assert any(p.title == "Already matches pack" for p in asked.passages)

        empty_existing = pack(tmp_path / "empty_existing")
        with SagaReader.open(path) as saga:
            act_empty = port.bring_in(empty_existing, saga, DESKTOP, lambda: catalog)
            assert isinstance(act_empty, port.Act)
            req_empty = act_empty.form.request(saga, DESKTOP, catalog)
        assert req_empty is not None
        assert any(p.title == "Gone from pack" for p in req_empty.asks({}).passages)

        empty_new = pack(tmp_path / "empty_new", name="brand_new")
        with SagaReader.open(path) as saga:
            told_new = port.bring_in(empty_new, saga, DESKTOP, lambda: catalog)
        assert (
            isinstance(told_new, port.Told) and "holds no House rules" in told_new.words
        )


def test_pack_newline_diff_verified_match_and_malformed_kind(
    tmp_path: Path, path: Path
):
    """Whitespace-only conflict diffs stay visibly distinct, a matched edit
    with verified=True does not trigger a conflict on the next update, and a
    malformed non-string kind is safely rejected by is_house_rule."""
    shared_prefix = "Raised among the deep reed beds of the northern fens " * 3
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        src = _sources(path)["Practice Pack"]
        marsh_loaded = played(writer, path).get("practice:marsh_born")
        assert isinstance(marsh_loaded, VirtueOrFlaw)
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(
                    actor=Desk(),
                    source_id=src_id,
                    entry_id="practice:marsh_born",
                    instead_of=_entry(src, "practice:marsh_born").entry,
                    draft=replace(
                        draft_of(marsh_loaded), text=f"{shared_prefix}local ending."
                    ),
                ),
            ),
            Applied,
        )
        src = _sources(path)["Practice Pack"]
        newline_pack = source_entries(
            read_pack(
                pack(
                    tmp_path / "newline",
                    {**MARSH_BORN, "text": f"{shared_prefix}local\n\nending."},
                    FEN_LORE,
                )
            )
        )
        now_nl = replacement(src, newline_pack, {})
        assert len(now_nl.conflicts) == 1
        [nl_diff] = now_nl.conflicts[0].diffs
        assert nl_diff.saga != nl_diff.pack and "\\n\\n" in nl_diff.pack

        v2_matched = source_entries(
            read_pack(
                pack(
                    tmp_path / "matched_v",
                    {
                        **MARSH_BORN,
                        "text": f"{shared_prefix}local ending.",
                        "verified": True,
                    },
                    FEN_LORE,
                )
            )
        )
        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=SourceSnapshot.of(src),
                    entries=v2_matched,
                ),
            ),
            Applied,
        )
        src_v2 = _sources(path)["Practice Pack"]
        v3_entries = source_entries(
            read_pack(
                pack(
                    tmp_path / "v3_after_match",
                    {**MARSH_BORN, "text": "Pack v3 text.", "verified": True},
                    FEN_LORE,
                )
            )
        )
        now_v3 = replacement(src_v2, v3_entries, {})
        assert not now_v3.conflicts
        assert [e.id for e in now_v3.updated] == ["practice:marsh_born"]

        bad_kind = SourceEntry(
            id="practice:bad_kind", entry='{"id": "practice:bad_kind", "kind": []}'
        )
        assert not is_house_rule(bad_kind)


def test_replace_refuses_stale_abbreviation_and_invalid_conflict_choices(
    tmp_path: Path, path: Path
):
    """Changing only a source's abbreviation invalidates a queued ReplaceSource,
    and duplicate, unknown, or non-conflicting conflict choices are refused."""
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        src_before = _sources(path)["Practice Pack"]
        assert isinstance(
            answer(
                writer,
                EditSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=("PP", "Practice Pack"),
                    abbreviation="P2",
                    title="Practice Pack",
                ),
            ),
            Applied,
        )
        v2 = source_entries(
            read_pack(
                pack(tmp_path / "v2", {**MARSH_BORN, "text": "Updated."}, FEN_LORE)
            )
        )
        assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=SourceSnapshot.of(src_before),
                entries=v2,
            ),
            match="has changed since",
        )
        src_now = _sources(path)["Practice Pack"]
        for bad_choices in (
            (("practice:marsh_born", "saga"), ("practice:marsh_born", "pack")),
            (("practice:unknown", "saga"),),
            (("practice:marsh_born", "saga"),),
        ):
            assert_refused_unchanged(
                writer,
                path,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=SourceSnapshot.of(src_now),
                    entries=v2,
                    choices=bad_choices,
                ),
            )


def test_move_drops_destination_deleted_id_and_refuses_unreadable_overlong_and_unfit_catalog(
    tmp_path: Path, path: Path
):
    """Moving into a source whose deleted_ids holds the new id drops it; moving
    an unreadable entry, an over-200-char re-prefixed id, or an entry whose
    target depends on a disabled source into an in-play source is refused."""
    long_prefix = "long_" + "a" * 55
    long_slug = "b" * 150
    long_entry = {**FEN_LORE, "id": f"practice:{long_slug}", "name": "Long Lore"}
    needs_disabled = {
        **MARSH_BORN,
        "id": "disabled_src:needs_fen",
        "name": "Needs Fen",
        "grants": {"abilities": [{"id": "disabled_src:hidden_lore"}]},
    }
    hidden_lore = {**FEN_LORE, "id": "disabled_src:hidden_lore", "name": "Hidden Lore"}
    with writer_on(path) as writer:
        pp_id = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE, long_entry))
        long_dest_id = bring_in(
            writer,
            pack(
                tmp_path,
                {**RESTLESS, "id": f"{long_prefix}:restless"},
                name=long_prefix,
            ),
            "LD",
            "Long Dest",
        )
        dis_id = bring_in(
            writer,
            pack(tmp_path, hidden_lore, needs_disabled, name="disabled_src"),
            "DS",
            "Disabled Source",
        )
        assert isinstance(
            answer(writer, SwitchSource(actor=Desk(), source_id=dis_id, in_play=False)),
            Applied,
        )
        hr_id = bring_in(
            writer,
            pack(tmp_path, {**FEN_LORE, "id": "hr:fen_lore"}, name="hr"),
            "HR",
            "House Rules",
        )
        hr_before = _sources(path)["House Rules"]
        assert isinstance(
            answer(
                writer,
                DeleteHouseRule(
                    actor=Desk(),
                    source_id=hr_id,
                    entry_id="hr:fen_lore",
                    instead_of=_entry(hr_before, "hr:fen_lore").entry,
                ),
            ),
            Applied,
        )
        assert _sources(path)["House Rules"].deleted_ids == ("hr:fen_lore",)

        pp = _sources(path)["Practice Pack"]
        assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Desk(),
                to_source_id=long_dest_id,
                instead_of_dest=("Long Dest", True),
                moving=(
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id=f"practice:{long_slug}",
                        instead_of=_entry(pp, f"practice:{long_slug}").entry,
                    ),
                ),
            ),
            match="can't be moved to Long Dest",
        )

        dis = _sources(path)["Disabled Source"]
        assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Desk(),
                to_source_id=pp_id,
                instead_of_dest=("Practice Pack", True),
                moving=(
                    MovingEntry(
                        from_source_id=dis_id,
                        entry_id="disabled_src:needs_fen",
                        instead_of=_entry(dis, "disabled_src:needs_fen").entry,
                    ),
                ),
            ),
            match="disabled",
        )

        assert isinstance(
            answer(
                writer,
                MoveHouseRules(
                    actor=Desk(),
                    to_source_id=hr_id,
                    instead_of_dest=("House Rules", True),
                    moving=(
                        MovingEntry(
                            from_source_id=pp_id,
                            entry_id="practice:fen_lore",
                            instead_of=_entry(pp, "practice:fen_lore").entry,
                        ),
                    ),
                ),
            ),
            Applied,
        )
        hr_after = _sources(path)["House Rules"]
        assert hr_after.deleted_ids == ()
        assert "hr:fen_lore" in {e.id for e in hr_after.entries}

    damage(path, "practice:marsh_born", {**MARSH_BORN, "tidal": 3})
    with writer_on(path) as writer:
        pp_dmg = _sources(path)["Practice Pack"]
        refused = assert_refused_unchanged(
            writer,
            path,
            MoveHouseRules(
                actor=Desk(),
                to_source_id=hr_id,
                instead_of_dest=("House Rules", True),
                moving=(
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id="practice:marsh_born",
                        instead_of=_entry(pp_dmg, "practice:marsh_born").entry,
                    ),
                ),
            ),
            match="can't read all of it",
        )
        assert "tidal" not in refused.words
