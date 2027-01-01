"""Moving House rules between Saga sources (`MoveHouseRules`)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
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
    put_magi,
)

from armarius import port
from armarius.catalog import (
    Catalog,
    VirtueOrFlaw,
    read_pack,
    source_entries,
    sources,
)
from armarius.commands import (
    AbilityDraft,
    AddEmptySource,
    AdvanceSeason,
    Applied,
    Command,
    DeleteHouseRule,
    Desk,
    MoveHouseRules,
    MovingEntry,
    NeedsConfirmation,
    RecordsRead,
    ReplaceSource,
    SaveHouseRule,
    SaveTraditionAndJoin,
    Seat,
    SeenEntry,
    SourceSnapshot,
    SwitchSource,
    TraditionDraft,
    UndoAdvance,
    WholeSaga,
    draft_of,
)
from armarius.commands import writer as writing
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


def test_move_house_rules_reprefixes_tracks_deleted_ids_and_undoes_atomically(
    tmp_path: Path, path: Path
):
    """Moving pack-delivered and local House rules re-prefixes IDs, updates
    book when matching old title, clears delivered, adds the old IDs to
    original deleted_ids, and reverses cleanly on Undo Advance."""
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
                        instead_of=SeenEntry.of(fen),
                    ),
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id=night.id,
                        instead_of=SeenEntry.of(night),
                    ),
                ),
            ),
        )
        assert isinstance(done, Applied), done

        after = _sources(path)
        assert [e.id for e in after["Practice Pack"].entries] == ["practice:marsh_born"]
        assert after["Practice Pack"].deleted_ids == (fen.id, night.id)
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

        warned = answer(writer, UndoAdvance(actor=Desk()))
        assert isinstance(warned, NeedsConfirmation)
        assert isinstance(
            answer(writer, UndoAdvance(actor=Desk(), confirm_at=warned.change_counter)),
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
                        instead_of=SeenEntry.of(restless),
                    ),
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id=marsh_entry.id,
                        instead_of=SeenEntry.of(marsh_entry),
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
                        instead_of=SeenEntry.of(restless),
                    ),
                    MovingEntry(
                        from_source_id=pp_id,
                        entry_id=fen.id,
                        instead_of=SeenEntry.of(fen),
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
                        instead_of=SeenEntry.of(restless),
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
                        instead_of=SeenEntry.of(
                            _entry(pp_now, "practice:ab_shared_slug")
                        ),
                    ),
                    MovingEntry(
                        from_source_id=hv_id,
                        entry_id="hv:ab_shared_slug",
                        instead_of=SeenEntry.of(_entry(hv_now, "hv:ab_shared_slug")),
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
                        instead_of=SeenEntry.of(fen_house),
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
                        instead_of=SeenEntry(entry='{"stale": true}', delivered=True),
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
                        instead_of=SeenEntry.of(restless),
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
                        instead_of=SeenEntry.of(restless),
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
                        instead_of=SeenEntry.of(_entry(pp, "practice:self_ref")),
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
                    instead_of=SeenEntry.of(_entry(hr_before, "hr:fen_lore")),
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
                        instead_of=SeenEntry.of(_entry(pp, f"practice:{long_slug}")),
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
                        instead_of=SeenEntry.of(_entry(dis, "disabled_src:needs_fen")),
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
                            instead_of=SeenEntry.of(_entry(pp, "practice:fen_lore")),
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
                        instead_of=SeenEntry.of(_entry(pp_dmg, "practice:marsh_born")),
                    ),
                ),
            ),
            match="can't read all of it",
        )
        assert "tidal" not in refused.words


def test_each_house_rule_write_builds_the_catalog_once(
    path: Path, monkeypatch: pytest.MonkeyPatch
):
    built: list[None] = []
    build = sources.saga_catalog

    def counted(books: Catalog, every: Sequence[SagaSource]) -> Catalog:
        built.append(None)
        return build(books, every)

    def once(command: Command) -> None:
        built.clear()
        assert isinstance(answer(writer, command), Applied)
        assert len(built) == 1

    put_magi(path)
    with writer_on(path) as writer:
        for title in ("Ours", "Theirs"):
            added = AddEmptySource(actor=Desk(), abbreviation=title, title=title)
            assert isinstance(answer(writer, added), Applied)
        ours, theirs = _sources(path)["Ours"], _sources(path)["Theirs"]
        monkeypatch.setattr(sources, "saga_catalog", counted)
        monkeypatch.setattr(writing, "saga_catalog", counted)
        # A catalog taken apart to be built again would be a second one.
        monkeypatch.setattr(Catalog, "without", counted)
        once(SaveHouseRule(actor=Desk(), source_id=ours.id, draft=NIGHT_LORE))
        (entry,) = _sources(path)["Ours"].entries
        once(
            SaveHouseRule(
                actor=Desk(),
                source_id=ours.id,
                entry_id=entry.id,
                instead_of=entry.entry,
                draft=replace(NIGHT_LORE, text="Owls."),
            )
        )
        (entry,) = _sources(path)["Ours"].entries
        moving = MovingEntry(
            from_source_id=ours.id,
            entry_id=entry.id,
            instead_of=SeenEntry.of(entry),
        )
        once(
            MoveHouseRules(
                actor=Desk(),
                to_source_id=theirs.id,
                instead_of_dest=("Theirs", True),
                moving=(moving,),
            )
        )
        (entry,) = _sources(path)["Theirs"].entries
        once(
            DeleteHouseRule(
                actor=Desk(),
                source_id=theirs.id,
                entry_id=entry.id,
                instead_of=SeenEntry.of(entry),
            )
        )
        with SagaReader.open(path) as saga:
            version = saga.get(Character, "ch-ana").version
        once(
            SaveTraditionAndJoin(
                actor=Desk(),
                read=RecordsRead({"ch-ana": version}),
                character_id="ch-ana",
                source_id=ours.id,
                draft=TraditionDraft(
                    name="Mist-Walkers", text="A hedge tradition.", founder="Unknown"
                ),
            )
        )
